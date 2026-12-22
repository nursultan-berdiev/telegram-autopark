import { useEffect, useRef } from "react";
import { Link, useParams } from "react-router-dom";
import { useApi } from "../lib/hooks";
import { fineTitle, payNow } from "../lib/fines";
import { RecalcPanel } from "../components/Recalc";
import { ToneChip } from "../components/listing";
import { PaymentSum, paymentState } from "./Payments";
import { api } from "../lib/api";
import { ActionButton, Async, Card, fmtDate } from "../components/ui";
import { CarPhoto } from "../components/CarPhoto";
import { MediaImage } from "../components/Media";
import Collapsible from "../components/Collapsible";
import { Identity, License, Passport } from "../components/driver/Profile";
import { PaymentCard, PhotoCard } from "../components/driver/Payment";
import { LockNote } from "../components/Inline";
import { INSPECTION_ANGLES } from "../lib/inspection";
import { money, shortDate } from "../lib/carStatus";
import type {
  CarOverview,
  DriverCarTotal,
  DriverDocument,
  DriverOverview,
  DriverWithStats,
  Fine,
  OutboundRow,
  Payment,
  PhotoInspection,
  ScheduleWithStatus,
} from "../lib/types";

function FinesList({ driverId }: { driverId: number }) {
  const rows = useApi<Fine[]>(`/fines?driver_id=${driverId}&only_unpaid=true`);
  return (
    <Async loading={rows.loading} error={rows.error} data={rows.data} empty="Неоплаченных штрафов нет">
      {(list) => (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Нарушение</th><th>Сумма</th><th>Выписан</th></tr></thead>
            <tbody>
              {list.map((f) => (
                <tr key={f.id} className="overdue">
                  <td><Link to={`/fines/${f.id}`}>{fineTitle(f)}</Link></td>
                  <td>{money(payNow(f))}</td>
                  <td>{fmtDate(f.issued_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Async>
  );
}

function PaymentsTable({ list }: { list: Payment[] }) {
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>Когда оплачено</th><th>Сумма</th><th>Статус</th><th>Записана</th><th></th></tr></thead>
        <tbody>
          {list.map((p) => (
            <tr key={p.id}>
              <td>{fmtDate(p.paid_at ?? p.created_at)}</td>
              <td><PaymentSum p={p} /></td>
              <td><ToneChip label={paymentState(p)} /></td>
              <td className="muted">{fmtDate(p.created_at)}</td>
              <td><Link to={`/payments/${p.id}`}>{p.receipt_kind === "cash" ? "Открыть" : "Сверить с чеком"}</Link></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// Оплаты по каждой машине отдельно: вернувшийся водитель платит уже за другую.
function PaymentsList({ driverId, byCar }: { driverId: number; byCar: DriverCarTotal[] }) {
  const rows = useApi<Payment[]>(`/drivers/${driverId}/payments`);
  const pending = (rows.data ?? []).filter((p) => p.needs_recalc).length;
  return (
    <>
      <RecalcPanel driverId={driverId} pending={pending} onDone={rows.reload} />
      <Async loading={rows.loading} error={rows.error} data={rows.data} empty="Оплат не было">
        {(list) => (
          <>
            {byCar.map((c) => {
              const mine = list.filter((p) => p.car_id === c.car_id);
              return (
                <section key={c.car_id ?? "none"} className="pay-group">
                  <h3>
                    {c.car_plate ?? "Машина удалена"}
                    <span className="muted"> · {c.is_current ? "сейчас" : "раньше"} · {money(c.total)}, оплат: {c.payments_count}</span>
                  </h3>
                  {mine.length > 0 ? <PaymentsTable list={mine} /> : <p className="muted">За эту машину оплат ещё не было.</p>}
                </section>
              );
            })}
          </>
        )}
      </Async>
    </>
  );
}

function InspectionRows({ list }: { list: PhotoInspection[] }) {
  return (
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

// Пока ИИ читает фото документов — перечитываем список; когда дочитал, обновляем
// анкету: пустые поля сервер заполнил распознанным. Не дольше ~3 минут.
function useDocsPolling(list: DriverDocument[] | null, reloadDocs: () => void, reloadDriver: () => void) {
  const pending = (list ?? []).some((d) => d.status === "pending");
  const was = useRef(false);
  const tries = useRef(0);
  useEffect(() => {
    if (pending && tries.current < 60) {
      was.current = true;
      tries.current += 1;
      const t = setTimeout(reloadDocs, 3000);
      return () => clearTimeout(t);
    }
    if (!pending) tries.current = 0;
    if (!pending && was.current) {
      was.current = false;
      reloadDriver();
    }
  }, [pending, list, reloadDocs, reloadDriver]);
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
  // Осмотры прежних машин отдельно: иначе они выглядят осмотрами нынешней.
  const here = d?.car_id ? list.filter((i) => i.car_id === d.car_id) : list;
  const past = list.filter((i) => !here.includes(i));
  const latest = here[0] ?? null;
  const byCar = detail.data?.stats.by_car ?? [];

  const reload = () => {
    detail.reload();
    overview.reload();
  };
  const docs = useApi<DriverDocument[]>(`/drivers/${id}/documents`);
  useDocsPolling(docs.data, docs.reload, detail.reload);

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
                {detail.data && (
                  <>
                    <Identity drv={drv} driver={detail.data.driver} onSaved={reload} />
                    <Passport driver={detail.data.driver} docs={docs.data ?? []} onSaved={reload} onDocsChanged={docs.reload} />
                    <License driver={detail.data.driver} docs={docs.data ?? []} onSaved={reload} onDocsChanged={docs.reload} />
                  </>
                )}
                <Card title="Машина" actions={<LockNote reason="Машина закрепляется приглашением и освобождается увольнением. Пересадка на другую машину — отдельный сценарий (блокировки), пока через увольнение и новое приглашение." />}>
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
                <PaymentCard drv={drv} schedule={schedule.data} byCar={byCar} onSaved={() => {
                  schedule.reload();
                  reload();
                }} />
                <PhotoCard drv={drv} onSaved={reload}>
                  {latest && (
                    <Link to={`/photo-inspections/${latest.id}`} className="insp-strip" title="Открыть альбом последнего осмотра">
                      {INSPECTION_ANGLES.filter((a) => latest[a.field]).map((a) => (
                        <MediaImage key={a.key} kind="inspection" refId={latest.id} angle={a.key} alt={a.label} className="insp-strip-img" />
                      ))}
                    </Link>
                  )}
                  {here.length > 0 && <InspectionRows list={here} />}
                  {past.length > 0 && (
                    <details className="insp-past">
                      <summary>На прежних машинах: {past.length}</summary>
                      <InspectionRows list={past} />
                    </details>
                  )}
                </PhotoCard>
              </div>
            </div>

            <div className="collapsibles">
              <Collapsible title={drv.unpaid_fines > 0 ? `Штрафы · неоплаченных ${drv.unpaid_fines}` : "Штрафы"}>
                <FinesList driverId={drv.id} />
              </Collapsible>
              <Collapsible title={`История оплат · ${drv.payments_count}`}>
                <PaymentsList key={drv.payments_count} driverId={drv.id} byCar={byCar} />
              </Collapsible>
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
