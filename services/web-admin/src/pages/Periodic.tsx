import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { useApi } from "../lib/hooks";
import { ActionButton, Async, Card, fmtDate } from "../components/ui";
import { argsToText, minutesToSeconds, parseArgs, scheduleText } from "../lib/periodic";
import type { PeriodicTask } from "../lib/types";
import { useCan } from "../lib/auth";
import { EditTools, Field, InlineError, useInline } from "../components/Inline";
import { IconButton } from "../components/icons";

const PERIOD_TYPES = [
  { value: "interval", label: "интервал, мин" },
  { value: "crontab", label: "crontab" },
];

// Строка расписания: всё, что хранится и меняется, правится на месте. Служебные
// колонки (последний запуск, прогонов) не правятся. t=null — черновик новой строки.
function TaskRow({
  t,
  catalog,
  onChanged,
  onClose,
}: {
  t: PeriodicTask | null;
  catalog: Record<string, string>;
  onChanged: () => void;
  onClose?: () => void;
}) {
  const can = useCan("settings");
  const cron = t ? t.crontab != null : false;
  const initial: Record<string, string> = {
    // «new» гарантирует отличие от исходного: без него useInline не отправил бы нетронутую новую строку.
    new: "0",
    name: t?.name ?? "",
    task: t?.task ?? "",
    ptype: cron ? "crontab" : "interval",
    interval: t?.interval_seconds != null ? String(Math.round(t.interval_seconds / 60)) : "60",
    crontab: t?.crontab ?? "0 9 * * *",
    args: argsToText(t?.args ?? null),
  };
  const ed = useInline(initial, async () => {
    const name = ed.value("name").trim();
    if (!name) throw new Error("укажите название");
    const task = ed.value("task");
    if (!task) throw new Error("выберите задачу");
    const args = parseArgs(ed.value("args"));
    const ptype = ed.value("ptype");
    const body: Record<string, unknown> = { name, task, args };
    const periodChanged = !t || ptype !== initial.ptype || ed.value(ptype) !== initial[ptype];
    // Ровно один способ задать период: второй обнуляем явно, иначе сервер откажет.
    if (periodChanged) {
      if (ptype === "interval") {
        body.interval_seconds = minutesToSeconds(ed.value("interval"));
        body.crontab = null;
      } else {
        const c = ed.value("crontab").trim();
        if (!c) throw new Error("укажите crontab");
        body.crontab = c;
        body.interval_seconds = null;
      }
    }
    if (t) await api.patch(`/periodic-tasks/${t.id}`, body);
    else await api.post("/periodic-tasks", { ...body, enabled: true });
    onChanged();
  });

  const started = useRef(false);
  useEffect(() => {
    if (!t && !started.current) {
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
    else if (!t && seenEditing.current) onClose?.();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ed.editing]);

  const [toggling, setToggling] = useState(false);
  const toggle = async () => {
    if (!t) return;
    setToggling(true);
    try {
      await api.patch(`/periodic-tasks/${t.id}`, { enabled: !t.enabled });
      onChanged();
    } finally {
      setToggling(false);
    }
  };
  const taskOptions = [{ value: "", label: "— выберите —" }, ...Object.entries(catalog).map(([value, label]) => ({ value, label }))];
  const ptype = ed.value("ptype");
  return (
    <tr className={ed.editing ? "editing" : undefined}>
      <td>
        <Field ed={ed} name="name" view={t?.name} placeholder="Название" autoFocus />
      </td>
      <td>
        <Field ed={ed} name="task" view={t ? catalog[t.task] ?? t.task : ""} type="select" options={taskOptions} />
        {ed.editing ? (
          <Field ed={ed} name="args" view={null} type="textarea" placeholder='args: JSON-объект, например {"key": 1}' />
        ) : (
          t?.args && Object.keys(t.args).length > 0 && <div className="muted line-sub">{argsToText(t.args)}</div>
        )}
      </td>
      <td>
        {ed.editing ? (
          <div className="period-edit">
            <Field ed={ed} name="ptype" view={null} type="select" options={PERIOD_TYPES} />
            <Field ed={ed} name={ptype} view={null} placeholder={ptype === "crontab" ? "мин час день месяц день_недели" : "каждые N минут"} />
          </div>
        ) : (
          t && scheduleText(t)
        )}
        <InlineError ed={ed} />
      </td>
      <td>
        {t && (
          <label className="switch-line" title={t.enabled ? "Выключить" : "Включить"}>
            <input type="checkbox" className="switch" checked={t.enabled} disabled={!can || toggling} onChange={toggle} />
            <span className="muted line-sub">{t.enabled ? "вкл" : "выкл"}</span>
          </label>
        )}
      </td>
      <td>{t ? fmtDate(t.last_run_at) : ""}</td>
      <td>{t?.total_run_count}</td>
      <td>
        <div className="row-actions">
          <EditTools ed={ed} can={can} label="Изменить расписание" />
          {t && !ed.editing && (
            <>
              <ActionButton
                perm="settings"
                icon="play"
                label="Запустить сейчас"
                confirm="Поставить задачу в очередь сейчас?"
                onAction={async () => {
                  await api.post(`/periodic-tasks/${t.id}/run`);
                  return "в очереди";
                }}
              />
              <ActionButton perm="settings" icon="trash" label="Удалить расписание" confirm="Удалить расписание?" danger onAction={() => api.del(`/periodic-tasks/${t.id}`)} onDone={onChanged} />
            </>
          )}
        </div>
      </td>
    </tr>
  );
}

// Вкладка «Автоматизации» в настройках: задачи по всему парку, не по машине.
export default function Periodic() {
  const can = useCan("settings");
  const tasks = useApi<PeriodicTask[]>("/periodic-tasks");
  const catalog = useApi<Record<string, string>>("/periodic-tasks/catalog");
  const labels = catalog.data ?? {};
  const [adding, setAdding] = useState(false);

  const table = (rows: PeriodicTask[]) => (
    <table>
      <thead>
        <tr>
          <th>Название</th><th>Задача</th><th>Период</th><th>Статус</th>
          <th>Последний запуск</th><th>Прогонов</th><th></th>
        </tr>
      </thead>
      <tbody>
        {rows.map((t) => (
          <TaskRow key={t.id} t={t} catalog={labels} onChanged={tasks.reload} />
        ))}
        {adding && (
          <TaskRow
            t={null}
            catalog={labels}
            onChanged={() => {
              setAdding(false);
              tasks.reload();
            }}
            onClose={() => setAdding(false)}
          />
        )}
      </tbody>
    </table>
  );

  return (
    <Card
      title="Расписания"
      actions={can && !adding && catalog.data ? <IconButton icon="plus" label="Новое расписание" tone="primary" onClick={() => setAdding(true)} /> : undefined}
    >
      {adding && tasks.data ? (
        table(tasks.data)
      ) : (
        <Async loading={tasks.loading} error={tasks.error} data={tasks.data} empty="Расписаний нет">
          {table}
        </Async>
      )}
    </Card>
  );
}
