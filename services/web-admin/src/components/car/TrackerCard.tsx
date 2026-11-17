import { useApi } from "../../lib/hooks";
import { api } from "../../lib/api";
import { ActionButton, Card, ErrorBox, Loading } from "../ui";
import type { Tracker } from "../../lib/types";
import { useCan } from "../../lib/auth";
import { EditTools, InlineError, Row, useInline } from "../Inline";
import { IconButton } from "../icons";

export default function TrackerCard({ carId }: { carId: string }) {
  const can = useCan("cars");
  // Трекер может быть не привязан (ответ null) — это НЕ «загрузка»; Async бы их
  // не различил, поэтому состояние рисуем вручную по loading/error.
  const { data, error, loading, reload } = useApi<Tracker | null>(`/cars/${carId}/tracker`);
  const ed = useInline({ provider: data?.provider ?? "traccar", external_id: data?.external_id ?? "" }, async () => {
    const externalId = ed.value("external_id").trim();
    if (!externalId) throw new Error("Укажите ID устройства");
    await api.put(`/cars/${carId}/tracker`, {
      provider: ed.value("provider").trim() || "traccar",
      external_id: externalId,
      // Бэкенд при PUT переписывает config целиком, а здесь он не правится —
      // пересылаем как был, иначе перепривязка обнулила бы настройки адаптера.
      config: data?.config ?? null,
    });
    reload();
  });
  const configText = data?.config && Object.keys(data.config).length ? JSON.stringify(data.config) : "";

  const actions = data ? <EditTools ed={ed} can={can} label="Изменить трекер" /> : can && !ed.editing ? <IconButton icon="plus" label="Привязать трекер" tone="primary" onClick={ed.start} /> : can ? <EditTools ed={ed} can={can} /> : undefined;

  return (
    <Card title="Трекер" actions={loading || error ? undefined : actions} className={ed.editing ? "editing" : undefined}>
      {loading ? (
        <Loading />
      ) : error ? (
        <ErrorBox error={error} />
      ) : data || ed.editing ? (
        <>
          <dl className="kv">
            <Row ed={ed} label="Провайдер" name="provider" view={data?.provider} autoFocus />
            <Row ed={ed} label="Устройство" name="external_id" view={data?.external_id} placeholder="IMEI / Traccar id" />
            {data && (
              <>
                <Row ed={ed} label="Настройки адаптера" view={configText} lock="Служебные настройки адаптера" />
                <Row ed={ed} label="Активен" view={data.active ? "да" : "нет"} lock="Служебные настройки адаптера" />
              </>
            )}
          </dl>
          <InlineError ed={ed} />
          {data && !ed.editing && (
            <div className="actions-row">
              <ActionButton perm="cars"
                icon="unlink"
                label="Отвязать трекер"
                confirm="Отвязать трекер от машины? База пробега ТО станет недостоверной до следующей отметки «выполнено»."
                danger
                onAction={() => api.del(`/cars/${carId}/tracker`)}
                onDone={reload}
              />
            </div>
          )}
        </>
      ) : (
        <p className="muted">Трекер не привязан.</p>
      )}
    </Card>
  );
}
