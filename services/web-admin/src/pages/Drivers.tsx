import { useState } from "react";
import { Link } from "react-router-dom";
import { useApi } from "../lib/hooks";
import { api } from "../lib/api";
import { Async, Card } from "../components/ui";
import { DriverSelfie, ToneLine } from "../components/CarPhoto";
import { inspectionDue, lastInspection, lastPayment, paymentDue, shortDate } from "../lib/carStatus";
import type { Car, DriverOverview, Invitation } from "../lib/types";

function InviteDriver() {
  const freeCars = useApi<Car[]>("/cars?free=true");
  const [carId, setCarId] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [invite, setInvite] = useState<Invitation | null>(null);

  const create = async () => {
    if (!carId) return;
    setBusy(true);
    setErr(null);
    setInvite(null);
    try {
      const inv = await api.post<Invitation>("/invitations", { car_id: Number(carId) });
      setInvite(inv);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Новый водитель">
      <Async loading={freeCars.loading} error={freeCars.error} data={freeCars.data} empty="Свободных машин нет">
        {(cars) => (
          <div className="form-row">
            <select value={carId} onChange={(e) => setCarId(e.target.value)}>
              <option value="">— выберите свободную машину —</option>
              {cars.map((c) => (
                <option key={c.id} value={c.id}>{c.plate}{c.model ? ` (${c.model})` : ""}</option>
              ))}
            </select>
            <button disabled={busy || !carId} onClick={create}>{busy ? "…" : "Создать приглашение"}</button>
            {err && <span className="error">{err}</span>}
          </div>
        )}
      </Async>
      {invite && (
        <p className="invite">
          Код приглашения: <code>{invite.code}</code> (действует {invite.ttl_label}). Передайте водителю — он
          вводит код в боте при регистрации.
        </p>
      )}
    </Card>
  );
}

function DriverCard({ d }: { d: DriverOverview }) {
  // Подписи общие с машинами: для оплаты «субъект» — сам водитель, для фотоконтроля
  // осмотр нужен только водителю с машиной.
  const pay = { ...d, driver_id: d.id };
  const photo = { ...d, driver_id: d.car_id ? d.id : null };
  return (
    <article className="car-card">
      <Link to={`/drivers/${d.id}`} className="car-photo selfie" tabIndex={-1}>
        <DriverSelfie id={d.id} name={d.full_name} hasSelfie={d.has_selfie} />
      </Link>
      <div className="car-body">
        <div className="car-head">
          <div className="car-title">
            <div className="driver-name">{d.full_name}</div>
            <div className="car-model">{d.phone ? <a href={`tel:${d.phone}`}>{d.phone}</a> : "телефон не указан"}</div>
          </div>
          <div className="car-badges">
            {!d.active && <span className="chip">уволен {shortDate(d.fired_at)}</span>}
            {d.unpaid_fines > 0 && <span className="chip bad">Штрафы: {d.unpaid_fines}</span>}
          </div>
        </div>
        <dl className="car-facts">
          <dt>Машина</dt>
          <dd>
            {d.car_id ? (
              <>
                <Link to={`/cars/${d.car_id}`}>{d.car_plate}</Link>
                {d.car_model && <span className="muted"> · {d.car_model}</span>}
              </>
            ) : (
              <span className="tone-muted">без машины</span>
            )}
          </dd>
          <dt>Оплата</dt>
          <dd>
            <ToneLine line={lastPayment(d)} />
            <ToneLine line={d.active ? paymentDue(pay) : null} sub />
          </dd>
          <dt>Фотоконтроль</dt>
          <dd>
            <ToneLine line={lastInspection(d)} />
            <ToneLine line={inspectionDue(photo, undefined, d.active ? "нет машины" : "уволен")} sub />
          </dd>
          <dt>В парке</dt>
          <dd className="tone-muted">с {shortDate(d.hired_at)}</dd>
        </dl>
        <Link className="btn-soft car-more" to={`/drivers/${d.id}`}>
          Подробнее
        </Link>
      </div>
    </article>
  );
}

export default function Drivers() {
  const [active, setActive] = useState(true);
  const [inviting, setInviting] = useState(false);
  const list = useApi<DriverOverview[]>(`/drivers/overview?active=${active}`);

  return (
    <>
      <div className="cars-head">
        <h1>Водители</h1>
        <div className="head-actions">
          <div className="seg" role="group" aria-label="Какие водители">
            <button type="button" aria-pressed={active} className={active ? "active" : ""} onClick={() => setActive(true)}>
              Работают
            </button>
            <button type="button" aria-pressed={!active} className={!active ? "active" : ""} onClick={() => setActive(false)}>
              Уволенные
            </button>
          </div>
          <button type="button" onClick={() => setInviting((v) => !v)}>
            {inviting ? "Скрыть" : "+ Пригласить водителя"}
          </button>
        </div>
      </div>
      {inviting && <InviteDriver />}
      <Async loading={list.loading} error={list.error} data={list.data} empty={active ? "Работающих водителей нет" : "Уволенных нет"}>
        {(rows) => (
          <div className="car-grid">
            {rows.map((d) => (
              <DriverCard key={d.id} d={d} />
            ))}
          </div>
        )}
      </Async>
    </>
  );
}
