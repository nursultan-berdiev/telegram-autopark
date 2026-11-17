import { useEffect, useRef, useState } from "react";
import { useApi } from "../../lib/hooks";
import { api } from "../../lib/api";
import { ActionButton, Async, Card, fmtDate } from "../ui";
import type { Maintenance } from "../../lib/types";
import { useCan } from "../../lib/auth";
import { EditTools, Field, InlineError, Locked, orEmpty, useInline } from "../Inline";
import { IconButton } from "../icons";

const int = (v: string) => String(Math.trunc(Number(v)));

// Строка ТО. m=null — черновик новой строки: сразу в режиме правки.
function MaintRow({ carId, m, onChanged, onClose }: { carId: string; m: Maintenance | null; onChanged: () => void; onClose?: () => void }) {
  const can = useCan("cars");
  const initial: Record<string, string> = {
    // «new» гарантирует отличие от исходного: без него useInline не отправил бы нетронутую новую строку.
    new: "0",
    type: m?.type ?? "",
    interval_km: m ? int(m.interval_km) : "10000",
    last_service_km: m ? int(m.last_service_km) : "",
    note: m?.note ?? "",
  };
  const ed = useInline(initial, async () => {
    const type = ed.value("type").trim();
    if (!type) throw new Error("Укажите тип ТО");
    const interval = ed.value("interval_km").trim();
    // Целое положительное: Number(">0") пропустил бы "1e3"/"1.5"/"0x10".
    if (!/^\d+$/.test(interval) || Number(interval) <= 0) throw new Error("Интервал — целое число км больше нуля");
    const last = ed.value("last_service_km").trim();
    if (last && !/^\d+$/.test(last)) throw new Error("Последнее ТО — целое число км");
    // Всегда шлём текущее «последнее ТО»: null бэкенд трактует как текущий одометр,
    // и база ТО сбросилась бы «на сейчас» — просрочка пропала бы без «Выполнено».
    // Для существующей строки пустое поле — это текущее значение, не сброс.
    const lastKm = last || (m ? int(m.last_service_km) : null);
    await api.put(`/cars/${carId}/maintenance`, {
      type,
      interval_km: interval,
      last_service_km: lastKm,
      note: ed.value("note").trim() || null,
    });
    onChanged();
  });

  const started = useRef(false);
  useEffect(() => {
    if (!m && !started.current) {
      started.current = true;
      ed.start();
      ed.set("new", "1");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const seenEditing = useRef(false);
  useEffect(() => {
    // Черновик убираем, когда правка закончилась (отмена или сохранение), а не на первом рендере.
    if (ed.editing) seenEditing.current = true;
    else if (!m && seenEditing.current) onClose?.();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ed.editing]);

  return (
    <tr className={ed.editing ? "editing" : undefined}>
      <td>
        {m ? (
          <Locked ed={ed} reason="Тип — ключ записи; для другого типа добавьте новую строку">
            {m.type}
          </Locked>
        ) : (
          <Field ed={ed} name="type" view="" placeholder="Тип ТО, например oil" autoFocus />
        )}
      </td>
      <td>
        <Field ed={ed} name="interval_km" view={m?.interval_km} type="number" placeholder="Интервал, км" />
      </td>
      <td>
        <Field ed={ed} name="last_service_km" view={m?.last_service_km} type="number" placeholder={m ? "Последнее ТО, км" : "тек. пробег"} />
      </td>
      <td className={m && m.over_km != null && Number(m.over_km) > 0 ? "overdue" : ""}>{m ? m.over_km ?? "—" : ""}</td>
      <td>
        <Locked ed={ed} reason="Ставится кнопкой «ТО выполнено»">
          {m ? fmtDate(m.last_service_at) : ""}
        </Locked>
      </td>
      <td className="wrap">
        <Field ed={ed} name="note" view={orEmpty(m?.note)} placeholder="Заметка" />
        <InlineError ed={ed} />
      </td>
      <td>
        <div className="row-actions">
          <EditTools ed={ed} can={can} label="Изменить ТО" />
          {m && !ed.editing && (
            <>
              <ActionButton perm="cars"
                icon="check"
                label="ТО выполнено"
                confirm="Отметить ТО выполненным сейчас (по текущему пробегу)?"
                onAction={() => api.post(`/cars/${carId}/maintenance/${encodeURIComponent(m.type)}/done`)}
                onDone={onChanged}
              />
              <ActionButton perm="cars" icon="trash" label="Удалить ТО" confirm={`Удалить ТО «${m.type}»?`} danger onAction={() => api.del(`/cars/${carId}/maintenance/${encodeURIComponent(m.type)}`)} onDone={onChanged} />
            </>
          )}
        </div>
      </td>
    </tr>
  );
}

export default function MaintenanceCard({ carId }: { carId: string }) {
  const can = useCan("cars");
  const { data, error, loading, reload } = useApi<Maintenance[]>(`/cars/${carId}/maintenance`);
  const [adding, setAdding] = useState(false);

  const table = (rows: Maintenance[]) => (
    <table>
      <thead>
        <tr><th>Тип</th><th>Интервал, км</th><th>Последнее, км</th><th>Сверх, км</th><th>Когда</th><th>Заметка</th><th></th></tr>
      </thead>
      <tbody>
        {rows.map((m) => (
          <MaintRow key={m.id} carId={carId} m={m} onChanged={reload} />
        ))}
        {adding && (
          <MaintRow
            carId={carId}
            m={null}
            onChanged={() => {
              setAdding(false);
              reload();
            }}
            onClose={() => setAdding(false)}
          />
        )}
      </tbody>
    </table>
  );

  return (
    <Card title="ТО" actions={can && !adding ? <IconButton icon="plus" label="Добавить ТО" tone="primary" onClick={() => setAdding(true)} /> : undefined}>
      {adding && data ? (
        table(data)
      ) : (
        <Async loading={loading} error={error} data={data} empty="ТО не настроено">
          {table}
        </Async>
      )}
    </Card>
  );
}
