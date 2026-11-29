import { Link } from "react-router-dom";
import { DriverSelfie, ToneLine } from "./CarPhoto";
import { inspectionDue, lastInspection, lastPayment, paymentDue, shortDate } from "../lib/carStatus";
import type { DriverOverview } from "../lib/types";

// Карточка водителя: раздел «Водители» и карусель на дашборде.
export default function DriverCard({ d }: { d: DriverOverview }) {
  // Подписи общие с машинами: для оплаты «субъект» — сам водитель, для фотоконтроля
  // осмотр нужен только водителю с машиной.
  const pay = { ...d, driver_id: d.id };
  const photo = { ...d, driver_id: d.car_id ? d.id : null };
  return (
    <article className="car-card">
      <Link to={`/drivers/${d.id}`} className="car-photo selfie" tabIndex={-1}>
        <DriverSelfie id={d.id} name={d.full_name} hasSelfie={d.has_selfie} rev={d.selfie_rev} />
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
