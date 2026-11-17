import { Link, useParams } from "react-router-dom";
import { useApi } from "../lib/hooks";
import { fineTitle, payNow } from "../lib/fines";
import { RecalcPanel } from "../components/Recalc";
import { EditTools, Field, InlineError, Locked, useInline } from "../components/Inline";
import { useCan } from "../lib/auth";
import { ToneChip } from "../components/listing";
import { PaymentSum, paymentState } from "./Payments";
import { api } from "../lib/api";
import { ActionButton, Async, Card, fmtDate } from "../components/ui";
import { CarPhoto, DriverSelfie, ToneLine } from "../components/CarPhoto";
import { MediaImage } from "../components/Media";
import Collapsible from "../components/Collapsible";
import ScheduleForm from "../components/driver/ScheduleForm";
import { INSPECTION_ANGLES } from "../lib/inspection";
import { inspectionDue, lastInspection, lastPayment, money, paymentDue, shortDate } from "../lib/carStatus";
import type {
  CarOverview,
  Driver,
  DriverOverview,
  DriverWithStats,
  Fine,
  OutboundRow,
  Payment,
  PhotoInspection,
  ScheduleWithStatus,
} from "../lib/types";

function FinesList({ driverId }: { driverId: number }) {
  const rows = useApi<Fine[]>(`/fines?driver_id=${driverId}&only_unpaid=false`);
  return (
    <Async loading={rows.loading} error={rows.error} data={rows.data} empty="Штрафов нет">
      {(list) => (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Нарушение</th><th>Сумма</th><th>Выписан</th><th>Статус</th><th>Оплачен</th></tr></thead>
            <tbody>
              {list.map((f) => (
                <tr key={f.id} className={f.paid_at ? "" : "overdue"}>
                  <td><Link to={`/fines/${f.id}`}>{fineTitle(f)}</Link></td>
                  <td>{money(payNow(f))}</td>
                  <td>{fmtDate(f.issued_at)}</td>
                  <td>{f.status === "paid" ? "оплачен" : "не оплачен"}</td>
                  <td>{f.paid_at ? fmtDate(f.paid_at) : "нет"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Async>
  );
}

function PaymentsList({ driverId }: { driverId: number }) {
  const rows = useApi<Payment[]>(`/drivers/${driverId}/payments`);
  const pending = (rows.data ?? []).filter((p) => p.needs_recalc).length;
  return (
    <>
      <RecalcPanel driverId={driverId} pending={pending} onDone={rows.reload} />
      <Async loading={rows.loading} error={rows.error} data={rows.data} empty="Оплат не было">
        {(list) => (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Когда оплачено</th><th>Сумма</th><th>Статус</th><th>Чек принят</th><th></th></tr></thead>
              <tbody>
                {list.map((p) => (
                  <tr key={p.id}>
                    <td>{fmtDate(p.paid_at ?? p.created_at)}</td>
                    <td><PaymentSum p={p} /></td>
                    <td><ToneChip label={paymentState(p)} /></td>
                    <td className="muted">{fmtDate(p.created_at)}</td>
                    <td><Link to={`/payments/${p.id}`}>Сверить с чеком</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Async>
    </>
  );
}

function BotMessages({ tgUserId }: { tgUserId: number }) {
  const rows = useApi<OutboundRow[]>(`/outbound-messages?recipient=${tgUserId}&limit=100`);
  const state = (m: OutboundRow) =>
    m.sent_at ? "доставлено" : m.failed_at ? "не доставлено" : m.cancelled_at ? "отменено" : "в очереди";
  return (
    <Async loading={rows.loading} error={rows.error} data={rows.data} empty="Бот ему ничего не отправлял">
      {(list) => (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Когда</th><th>Сообщение</th><th>Статус</th></tr></thead>
            <tbody>
              {list.map((m) => (
                <tr key={m.id}>
                  <td className="nowrap">{fmtDate(m.created_at)}</td>
                  <td className="wrap">{m.text}</td>
                  <td className={m.failed_at ? "tone-bad" : "muted"}>{state(m)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Async>
  );
}

// Карточка с фото: ФИО, телефон и ИНН правятся прямо в ней.
function DriverIdentity({ drv, driver, onSaved }: { drv: DriverOverview; driver: Driver | null; onSaved: () => void }) {
  const can = useCan("drivers");
  const ed = useInline({ full_name: drv.full_name, phone: driver?.phone ?? "", inn: driver?.inn ?? "" }, async (changed) => {
    await api.patch(`/drivers/${drv.id}`, changed);
    onSaved();
  });
  return (
    <Card title="Личные данные" className={ed.editing ? "editing" : undefined} actions={<EditTools ed={ed} can={can} label="Изменить данные водителя" />}>
      <div className="driver-id">
        <div className="driver-selfie">
          <DriverSelfie id={drv.id} name={drv.full_name} hasSelfie={drv.has_selfie} />
        </div>
        <dl className="facts-list">
          {ed.editing && (
            <>
              <dt>ФИО</dt>
              <dd>
                <Field ed={ed} name="full_name" view={drv.full_name} placeholder="ФИО" autoFocus />
              </dd>
            </>
          )}
          <dt>Телефон</dt>
          <dd>
            <Field ed={ed} name="phone" placeholder="Телефон" view={drv.phone ? <a href={`tel:${drv.phone}`}>{drv.phone}</a> : "—"} />
          </dd>
          <dt>ИНН</dt>
          <dd>
            <Field ed={ed} name="inn" placeholder="ИНН" view={driver?.inn || "—"} />
          </dd>
          <dt>Telegram ID</dt>
          <dd>
            <Locked ed={ed} reason="Это личность водителя в боте — не меняется">
              {driver?.tg_user_id ?? "—"}
            </Locked>
          </dd>
          <dt>В парке</dt>
          <dd>
            с {fmtDate(drv.hired_at)}
            {drv.fired_at && <div className="tone-muted line-sub">уволен {fmtDate(drv.fired_at)}</div>}
          </dd>
        </dl>
      </div>
      <InlineError ed={ed} />
    </Card>
  );
}

export default function DriverDetail() {
  const { id } = useParams();
  const detail = useApi<DriverWithStats>(`/drivers/${id}`);
  const active = detail.data?.driver.active;
  // Карточка — из того же обзора, что список: подписи совпадают один в один.
  const overview = useApi<DriverOverview[]>(active == null ? null : `/drivers/overview?active=${active}`);
  const cars = useApi<CarOverview[]>("/cars/overview");
  const schedule = useApi<ScheduleWithStatus>(`/drivers/${id}/schedule`);
  const inspections = useApi<PhotoInspection[]>(`/drivers/${id}/photo-inspections?limit=50`);
  const d = overview.data?.find((x) => String(x.id) === id) ?? null;
  const car = d?.car_id ? (cars.data?.find((c) => c.id === d.car_id) ?? null) : null;
  const list = inspections.data ?? [];
  const latest = list[0] ?? null;

  const reload = () => {
    detail.reload();
    overview.reload();
  };
  const canPayments = useCan("payments");

  return (
    <>
      <p className="back">
        <Link to="/drivers">← К водителям</Link>
      </p>
      <Async loading={detail.loading || overview.loading} error={detail.error ?? overview.error} data={d} empty="Водитель не найден">
        {(drv) => (
          <>
            <div className="car-page-head">
              <h1>{drv.full_name}</h1>
              {drv.active ? (
                <span className="chip">работает с {shortDate(drv.hired_at)}</span>
              ) : (
                <span className="chip bad">уволен {shortDate(drv.fired_at)}</span>
              )}
              {drv.unpaid_fines > 0 && <span className="chip bad">Штрафы: {drv.unpaid_fines}</span>}
              {drv.active && (
                <div className="actions-row">
                  <ActionButton perm="drivers"
                    label="Уволить водителя"
                    confirm="Уволить водителя? Он открепится от машины."
                    danger
                    onAction={() => api.post(`/drivers/${id}/fire`)}
                    onDone={reload}
                  />
                </div>
              )}
            </div>

            <div className="car-layout">
              <div className="car-col">
                <DriverIdentity drv={drv} driver={detail.data?.driver ?? null} onSaved={reload} />
                <Card title="Машина">
                  {drv.car_id ? (
                    <Link to={`/cars/${drv.car_id}`} className="driver-car">
                      <span className="driver-car-photo">
                        <CarPhoto id={drv.car_id} plate={drv.car_plate ?? ""} hasPhoto={car?.has_photo ?? false} />
                      </span>
                      <span>
                        <b>{drv.car_plate}</b>
                        <span className="muted"> · {drv.car_model ?? "марка не указана"}</span>
                        <span className="line-sub muted"> Документы машины и её осмотры — на странице машины</span>
                      </span>
                    </Link>
                  ) : (
                    <p className="muted" style={{ margin: 0 }}>
                      {drv.active ? "Машина не закреплена." : "Уволен — машина освобождена."}
                    </p>
                  )}
                </Card>
              </div>

              <div className="car-col">
                <Card title="Оплата">
                  <dl className="facts-list">
                    <dt>График</dt>
                    <dd>
                      {drv.schedule_amount ? (
                        `${money(drv.schedule_amount)} · ${drv.schedule_period}`
                      ) : (
                        <span className="tone-muted">не задан</span>
                      )}
                    </dd>
                    {drv.schedule_amount && (
                      <>
                        <dt>Состояние</dt>
                        <dd>
                          <ToneLine line={drv.active ? paymentDue({ ...drv, driver_id: drv.id }) : { text: "уволен", tone: "muted" }} />
                        </dd>
                      </>
                    )}
                    <dt>Последняя</dt>
                    <dd>
                      <ToneLine line={lastPayment(drv)} />
                    </dd>
                    <dt>Всего</dt>
                    <dd>
                      {money(drv.total_paid)}
                      <span className="muted"> · оплат: {drv.payments_count}</span>
                    </dd>
                  </dl>
                </Card>
                <Card title="Фотоконтроль">
                  <dl className="facts-list">
                    <dt>Последний</dt>
                    <dd>
                      <ToneLine line={lastInspection(drv)} />
                    </dd>
                    <dt>Следующий</dt>
                    <dd>
                      <ToneLine
                        line={inspectionDue({ ...drv, driver_id: drv.car_id ? drv.id : null }, undefined, drv.active ? "нет машины" : "уволен")}
                      />
                    </dd>
                  </dl>
                  {latest && (
                    <Link to={`/photo-inspections/${latest.id}`} className="insp-strip" title="Открыть альбом последнего осмотра">
                      {INSPECTION_ANGLES.filter((a) => latest[a.field]).map((a) => (
                        <MediaImage key={a.key} kind="inspection" refId={latest.id} angle={a.key} alt={a.label} className="insp-strip-img" />
                      ))}
                    </Link>
                  )}
                  {list.length > 0 && (
                    <div className="insp-history">
                      {list.map((i) => (
                        <div key={i.id} className="insp-row">
                          <Link className="insp-row-pick" to={`/photo-inspections/${i.id}`}>
                            <b>{fmtDate(i.created_at)}</b>
                            <span className="muted"> · {i.car_plate ?? "машина удалена"}</span>
                            {i.has_issues && <span className="chip bad insp-issues">замечания</span>}
                          </Link>
                        </div>
                      ))}
                    </div>
                  )}
                </Card>
              </div>
            </div>

            <div className="collapsibles">
              <Collapsible title={drv.unpaid_fines > 0 ? `Штрафы · неоплаченных ${drv.unpaid_fines}` : "Штрафы"}>
                <FinesList driverId={drv.id} />
              </Collapsible>
              <Collapsible title={`История оплат · ${drv.payments_count}`}>
                <PaymentsList driverId={drv.id} />
              </Collapsible>
              {drv.active && canPayments && (
                <Collapsible title="Изменить график платежей">
                  <Async loading={schedule.loading} error={schedule.error} data={schedule.data}>
                    {(s) => (
                      <ScheduleForm
                        driverId={id!}
                        current={s.schedule}
                        onSaved={() => {
                          schedule.reload();
                          overview.reload();
                        }}
                      />
                    )}
                  </Async>
                </Collapsible>
              )}
              {detail.data && (
                <Collapsible title="Сообщения от бота">
                  <BotMessages tgUserId={detail.data.driver.tg_user_id} />
                </Collapsible>
              )}
            </div>
          </>
        )}
      </Async>
    </>
  );
}
