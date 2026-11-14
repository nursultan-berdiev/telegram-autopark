import type { ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../lib/api";
import { useApi } from "../lib/hooks";
import { ActionButton, Card, ErrorBox, Loading } from "../components/ui";
import { CarPhoto, DriverSelfie } from "../components/CarPhoto";
import { ToneChip } from "../components/listing";
import { money } from "../lib/carStatus";
import { dayText, whenText } from "../lib/dates";
import { discountLine, fineStatus, fineTitle, fullIfDiscounted, paidByText, payNow } from "../lib/fines";
import { FINE_SOURCE, PROTOCOL_KIND } from "../lib/labels";
import type { CarOverview, DriverOverview, Fine, FineLive } from "../lib/types";
import { useFleetNames } from "./Fines";

function Fact({ label, children }: { label: string; children: ReactNode }) {
  if (children == null || children === "" || children === false) return null;
  return (
    <>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </>
  );
}

function CarBlock({ f, car }: { f: Fine; car?: CarOverview }) {
  const plate = car?.plate ?? f.car_plate ?? `машина ${f.car_id}`;
  return (
    <Card>
      <Link to={`/cars/${f.car_id}`} className="fine-photo" title="Открыть страницу машины">
        <CarPhoto id={f.car_id} plate={plate} hasPhoto={Boolean(car?.has_photo)} />
      </Link>
      <div className="fine-car-line">
        <div>
          <div className="car-plate">{plate}</div>
          <div className="car-model">{car?.model ?? "марка не указана"}</div>
        </div>
        <Link className="btn-soft" to={`/cars/${f.car_id}`}>
          Страница машины
        </Link>
      </div>
    </Card>
  );
}

function DriverBlock({ f, driver }: { f: Fine; driver?: DriverOverview }) {
  return (
    <Card title="Водитель на момент нарушения">
      {f.driver_id == null ? (
        <div className="muted">Не определён: в момент нарушения за машиной не было водителя по нашим данным.</div>
      ) : !driver ? (
        <Loading />
      ) : (
        <Link to={`/drivers/${driver.id}`} className="fine-driver-link">
          <span className="fine-driver-ava">
            <DriverSelfie id={driver.id} name={driver.full_name} hasSelfie={driver.has_selfie} />
          </span>
          <span>
            <b>{driver.full_name}</b>
            <span className="muted line-sub">
              {driver.active ? (driver.car_plate ? `сейчас на ${driver.car_plate}` : "сейчас без машины") : "уволен"}
              {driver.phone ? ` · ${driver.phone}` : ""}
            </span>
          </span>
          <span className="fine-go" aria-hidden="true">
            ›
          </span>
        </Link>
      )}
    </Card>
  );
}

function MoneyBlock({ f, onChanged, onDeleted }: { f: Fine; onChanged: () => void; onDeleted: () => void }) {
  const full = fullIfDiscounted(f);
  const discount = discountLine(f);
  return (
    <Card>
      <div className="fine-money">
        <div>
          <div className="muted line-sub">{f.status === "paid" ? "Сумма штрафа" : "К оплате сейчас"}</div>
          <div className="fine-amount">
            {money(payNow(f))}
            {full && <s className="muted">{money(full)}</s>}
          </div>
          {discount && <div className={`tone-${discount.tone}`}>{discount.text}</div>}
        </div>
        <ToneChip label={fineStatus(f)} />
      </div>
      {f.status === "paid" && (
        <div className="muted fine-paid">
          Оплачен {whenText(f.paid_at)}
          {f.paid_by ? ` · ${paidByText(f.paid_by)}` : ""}
        </div>
      )}
      <div className="actions-row">
        {f.status !== "paid" && (
          <ActionButton label="Отметить оплаченным" confirm="Отметить штраф оплаченным?" onAction={() => api.post(`/fines/${f.id}/pay`)} onDone={onChanged} />
        )}
        <ActionButton label="Удалить" confirm="Удалить штраф из базы?" danger onAction={() => api.del(`/fines/${f.id}`)} onDone={onDeleted} />
      </div>
    </Card>
  );
}

// Сверка с tolom.kg — только здесь, при открытии страницы; списки в сервис не ходят.
function LiveBlock({ f, live, ourModel }: { f: Fine; live: ReturnType<typeof useApi<FineLive>>; ourModel: string | null }) {
  const d = live.data;
  const registry = d ? [d.vehicle_brand, d.vehicle_model].filter(Boolean).join(" ") : "";
  // Марку в реестре и у нас пишут по-разному (HYUNDAI SONATA / Hyundai Sonata) —
  // сравниваем по модели без регистра.
  const modelDiffers =
    Boolean(d?.vehicle_model && ourModel) && !ourModel!.toLowerCase().includes(d!.vehicle_model!.toLowerCase());
  const diff = (a: string | null, b: string | null) => a != null && b != null && Number(a) !== Number(b);
  return (
    <Card title="Сейчас в tolom.kg">
      {live.loading && !d ? (
        <div className="muted">Сверяю с tolom.kg…</div>
      ) : live.error ? (
        <div className="tone-warn">Сверка не удалась: {live.error}</div>
      ) : !d ? null : d.state === "unavailable" ? (
        <div className="muted">{d.reason}</div>
      ) : d.state === "error" || d.state === "unknown" ? (
        <div className="tone-warn">{d.reason ?? "Ответ сервиса не удалось разобрать."}</div>
      ) : (
        <>
          {d.state === "listed" ? (
            <div className="live-state">
              <ToneChip label={{ text: "числится неоплаченным", tone: "bad" }} />
              {f.status === "paid" && <span className="tone-warn line-sub">у нас отмечен оплаченным</span>}
            </div>
          ) : (
            <div className="live-state">
              <ToneChip label={{ text: "в сервисе его больше нет", tone: "ok" }} />
              <span className="muted line-sub">обычно это значит, что штраф оплачен; база обновится при следующей проверке</span>
            </div>
          )}
          <dl className="facts-list fine-facts live-facts">
            {d.state === "listed" && (
              <>
                <Fact label="К оплате">
                  {money(d.amount_to_pay ?? d.amount)}
                  {diff(d.amount_to_pay, f.amount_to_pay) && <span className="tone-warn line-sub"> · у нас {money(f.amount_to_pay)}</span>}
                </Fact>
                <Fact label="Полная сумма">{d.amount != null && money(d.amount)}</Fact>
                <Fact label="Скидка">
                  {d.discount_days_left != null &&
                    (d.delivery_date ? `ещё ${d.discount_days_left} дн.` : `${d.discount_days_left} дн. с момента вручения`)}
                </Fact>
                <Fact label="Вручено">{d.delivery_date ? dayText(d.delivery_date) : "ещё не вручено"}</Fact>
                <Fact label="Место">{!f.place && d.place}</Fact>
              </>
            )}
            <Fact label="По реестру">
              {registry}
              {d.vehicle_year ? `, ${d.vehicle_year} г.` : ""}
              {d.vehicle_color ? `, ${d.vehicle_color}` : ""}
              {modelDiffers && <div className="tone-warn line-sub">у нас записано «{ourModel}» — проверьте марку в карточке машины</div>}
            </Fact>
          </dl>
          <p className="muted line-sub live-note">
            Проверено {whenText(d.checked_at)}. Фото и видео фиксации tolom.kg не отдаёт.
          </p>
        </>
      )}
    </Card>
  );
}

export default function FineDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const fine = useApi<Fine>(`/fines/${id}`);
  const live = useApi<FineLive>(`/fines/${id}/live`);
  const { carById, driverById } = useFleetNames();
  const f = fine.data;

  if (!f) {
    return (
      <>
        <Link to="/fines" className="back-link">
          ‹ Все штрафы
        </Link>
        {fine.loading ? <Loading /> : <ErrorBox error={fine.error ?? "штраф не найден"} />}
      </>
    );
  }
  const car = carById.get(f.car_id);
  const driver = f.driver_id != null ? driverById.get(f.driver_id) : undefined;
  // Чего нет в базе (старые записи, протоколы ERPN без названия) — из сверки с tolom.kg.
  const listed = live.data?.state === "listed" ? live.data : null;
  const place = f.place ?? listed?.place ?? null;
  const article = f.article ?? listed?.article ?? null;
  const what = f.violation_title ?? listed?.violation_title ?? null;
  const title = fineTitle({ violation_title: what, article });

  return (
    <>
      <Link to="/fines" className="back-link">
        ‹ Все штрафы
      </Link>
      <div className="fine-head">
        <h1>{title}</h1>
        <div className="muted">
          {whenText(f.issued_at)}
          {f.external_ref && f.source !== "manual" ? ` · постановление № ${f.external_ref}` : ""}
        </div>
      </div>
      <div className="fine-layout">
        <div className="fine-col">
          <CarBlock f={f} car={car} />
          <DriverBlock f={f} driver={driver} />
        </div>
        <div className="fine-col">
          <MoneyBlock f={f} onChanged={fine.reload} onDeleted={() => nav("/fines", { replace: true })} />
          <Card title="Нарушение">
            <dl className="facts-list fine-facts">
              <Fact label="Что">
                {what ?? "—"}
                {!f.violation_title && what && <span className="muted line-sub"> · по данным tolom.kg</span>}
              </Fact>
              <Fact label="Статья">
                {article}
                {!f.article && article && <span className="muted line-sub"> · по данным tolom.kg</span>}
              </Fact>
              <Fact label="Когда">{whenText(f.issued_at)}</Fact>
              <Fact label="Где">
                {place ?? <span className="muted">место не указано</span>}
                {!f.place && place && <span className="muted line-sub"> · по данным tolom.kg</span>}
              </Fact>
              <Fact label="Как выявлено">{f.protocol_kind ? PROTOCOL_KIND[f.protocol_kind] ?? f.protocol_kind : null}</Fact>
              <Fact label="Постановление">{f.source !== "manual" ? f.external_ref : null}</Fact>
              <Fact label="Код оплаты">{f.payment_code}</Fact>
              <Fact label="Вручено">{f.delivery_date ? dayText(f.delivery_date) : f.source === "tolom" ? "ещё не вручено" : null}</Fact>
              <Fact label="Источник">{FINE_SOURCE[f.source] ?? f.source}</Fact>
              <Fact label="Сверка">{f.last_seen_at ? `последний раз видели ${whenText(f.last_seen_at)}` : null}</Fact>
              <Fact label="Примечание">{f.note}</Fact>
            </dl>
          </Card>
          <LiveBlock f={f} live={live} ourModel={car?.model ?? null} />
        </div>
      </div>
    </>
  );
}
