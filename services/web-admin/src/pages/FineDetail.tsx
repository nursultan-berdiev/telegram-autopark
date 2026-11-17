import type { ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../lib/api";
import { useApi } from "../lib/hooks";
import { ActionButton, Card, ErrorBox, Loading } from "../components/ui";
import { CarPhoto, DriverSelfie } from "../components/CarPhoto";
import { ToneChip } from "../components/listing";
import { EditTools, Field, InlineError, Row, toLocalInput, useInline, LockNote } from "../components/Inline";
import { optionLabel, toPatch, withEmpty } from "../lib/fields";
import { useCan } from "../lib/auth";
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

const SYNCED = ["tolom", "carcheck"];
const lockReason = (f: Fine) => `Ведёт ${FINE_SOURCE[f.source] ?? f.source} — перезапишется при следующей проверке`;

function DriverBlock({ f, driver, drivers, onSaved }: { f: Fine; driver?: DriverOverview; drivers: Map<number, DriverOverview>; onSaved: () => void }) {
  const can = useCan("fines");
  const ed = useInline({ driver_id: f.driver_id != null ? String(f.driver_id) : "" }, async (changed) => {
    await api.patch(`/fines/${f.id}`, { driver_id: changed.driver_id ? Number(changed.driver_id) : null });
    onSaved();
  });
  const options = [
    { value: "", label: "не указан" },
    ...[...drivers.values()]
      .sort((a, b) => Number(b.active) - Number(a.active) || a.full_name.localeCompare(b.full_name))
      .map((d) => ({ value: String(d.id), label: `${d.full_name}${d.active ? "" : " (уволен)"}` })),
  ];
  return (
    <Card title="Водитель на момент нарушения" className={ed.editing ? "editing" : undefined} actions={<EditTools ed={ed} can={can} label="Изменить водителя" />}>
      {ed.editing ? (
        <Field ed={ed} name="driver_id" type="select" options={options} view={null} autoFocus />
      ) : f.driver_id == null ? (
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
      <InlineError ed={ed} />
    </Card>
  );
}

const num = (v: string | null) => (v != null ? String(Number(v)) : "");

function MoneyBlock({ f, onChanged, onDeleted }: { f: Fine; onChanged: () => void; onDeleted: () => void }) {
  const can = useCan("fines");
  const synced = SYNCED.includes(f.source);
  const full = fullIfDiscounted(f);
  const discount = discountLine(f);
  // Суммы правятся только у ручного штрафа: у tolom.kg их ведёт сервис.
  const ed = useInline({ amount: num(f.amount), amount_to_pay: num(f.amount_to_pay) }, async (changed) => {
    const body = Object.fromEntries(Object.entries(changed).map(([k, v]) => [k, v.trim() ? v.replace(",", ".") : null]));
    await api.patch(`/fines/${f.id}`, body);
    onChanged();
  });
  const tools = (
    <>
      {synced ? <LockNote reason={`Суммы и скидку ведёт ${f.source === "carcheck" ? "carcheck.gov.kg" : "tolom.kg"} — перезапишутся при следующей проверке`} /> : <EditTools ed={ed} can={can} label="Изменить суммы" />}
      {!ed.editing && (
        <ActionButton perm="fines" icon="trash" label="Удалить штраф" confirm="Удалить штраф из базы?" danger onAction={() => api.del(`/fines/${f.id}`)} onDone={onDeleted} />
      )}
    </>
  );
  return (
    <Card title="Сумма" className={ed.editing ? "editing" : undefined} actions={tools}>
      <div className="fine-money">
        <div>
          <div className="muted line-sub">{ed.editing ? "Сумма штрафа и со скидкой" : f.status === "paid" ? "Сумма штрафа" : "К оплате сейчас"}</div>
          {ed.editing ? (
            <div className="inline-pair">
              <Field ed={ed} name="amount" type="decimal" view={null} placeholder="Сумма" autoFocus />
              <Field ed={ed} name="amount_to_pay" type="decimal" view={null} placeholder="Со скидкой (если есть)" />
            </div>
          ) : (
            <div className="fine-amount">
              {money(payNow(f))}
              {full && <s className="muted">{money(full)}</s>}
            </div>
          )}
          {discount && !ed.editing && <div className={`tone-${discount.tone}`}>{discount.text}</div>}
        </div>
        <ToneChip label={fineStatus(f)} />
      </div>
      {f.status === "paid" && (
        <div className="muted fine-paid">
          Оплачен {whenText(f.paid_at)}
          {f.paid_by ? ` · ${paidByText(f.paid_by)}` : ""}
        </div>
      )}
      {f.status !== "paid" && !ed.editing && (
        <div className="actions-row">
          <ActionButton perm="fines" label="Отметить оплаченным" confirm="Отметить штраф оплаченным?" onAction={() => api.post(`/fines/${f.id}/pay`)} onDone={onChanged} />
        </div>
      )}
      <InlineError ed={ed} />
    </Card>
  );
}

// «Нарушение»: что, где, когда — правится на месте; у штрафа из tolom.kg — только примечание.
function ViolationBlock({ f, live, car, onSaved }: { f: Fine; live: FineLive | null; car?: CarOverview; onSaved: () => void }) {
  const can = useCan("fines");
  const synced = SYNCED.includes(f.source);
  const reason = synced ? lockReason(f) : undefined;
  const listed = live?.state === "listed" ? live : null;
  const place = f.place ?? listed?.place ?? null;
  const article = f.article ?? listed?.article ?? null;
  const what = f.violation_title ?? listed?.violation_title ?? null;
  const fromLive = <span className="muted line-sub"> · по данным tolom.kg</span>;
  const ed = useInline(
    {
      violation_title: f.violation_title ?? "",
      article: f.article ?? "",
      issued_at: toLocalInput(f.issued_at),
      place: f.place ?? "",
      external_ref: f.external_ref ?? "",
      payment_code: f.payment_code ?? "",
      protocol_kind: f.protocol_kind ?? "",
      delivery_date: f.delivery_date ?? "",
      discount_until: f.discount_until ?? "",
      currency: f.currency ?? "",
      note: f.note ?? "",
    },
    async (changed) => {
      const body: Record<string, unknown> = toPatch(changed);
      if ("issued_at" in changed) body.issued_at = changed.issued_at ? new Date(changed.issued_at).toISOString() : null;
      await api.patch(`/fines/${f.id}`, body);
      onSaved();
    },
  );
  const kinds = withEmpty(Object.entries(PROTOCOL_KIND).map(([value, label]) => ({ value, label })));
  const plate = car?.plate ?? f.car_plate ?? `машина ${f.car_id}`;
  return (
    <Card title="Нарушение" className={ed.editing ? "editing" : undefined} actions={<EditTools ed={ed} can={can} label="Изменить нарушение" />}>
      <dl className="facts-list fine-facts">
        <Row ed={ed} label="Что" name="violation_title" lock={reason} view={<>{what}{!f.violation_title && what && fromLive}</>} />
        <Row ed={ed} label="Статья" name="article" lock={reason} view={<>{article}{!f.article && article && fromLive}</>} />
        <Row ed={ed} label="Когда" name="issued_at" type="datetime-local" lock={reason} view={whenText(f.issued_at)} />
        <Row ed={ed} label="Где" name="place" lock={reason} view={<>{place}{!f.place && place && fromLive}</>} />
        <Row ed={ed} label="Как выявлено" name="protocol_kind" type="select" options={kinds} lock={reason} view={optionLabel(kinds, f.protocol_kind)} />
        <Row ed={ed} label="Постановление" name="external_ref" lock={reason} view={f.external_ref} />
        <Row ed={ed} label="Код оплаты" name="payment_code" lock={reason} view={f.payment_code} />
        <Row ed={ed} label="Вручено" name="delivery_date" type="date" lock={reason} view={f.delivery_date ? dayText(f.delivery_date) : f.source === "tolom" ? "ещё не вручено" : null} />
        <Row ed={ed} label="Скидка до" name="discount_until" type="date" lock={reason} view={f.discount_until ? dayText(f.discount_until) : null} />
        <Row ed={ed} label="Скидка, дней осталось" lock="Считает сервис от даты вручения" view={f.discount_days_left != null ? `${f.discount_days_left} дн.` : null} />
        <Row ed={ed} label="Валюта" name="currency" lock={reason} view={f.currency} />
        <Row ed={ed} label="Машина" lock="Штраф выписан на номер машины — перенос на другую не поддерживается" view={plate} />
        <Row ed={ed} label="Источник" lock="Задаётся при заведении штрафа" view={FINE_SOURCE[f.source] ?? f.source} />
        <Row ed={ed} label="Сверка" lock="Время ставит плановая проверка" view={f.last_seen_at ? `последний раз видели ${whenText(f.last_seen_at)}${f.last_seen_source ? ` · ${FINE_SOURCE[f.last_seen_source] ?? f.last_seen_source}` : ""}` : null} />
        <Row ed={ed} label="Заведён" lock="Служебная дата" view={f.created_at ? `${whenText(f.created_at)}${f.created_by ? ` · tg ${f.created_by}` : ""}` : null} />
        <Row
          ed={ed}
          label="Оплачен"
          lock="Меняется действием «Отметить оплаченным»"
          view={f.status === "paid" ? `${whenText(f.paid_at)}${f.paid_by ? ` · ${paidByText(f.paid_by)}` : ""}` : "нет"}
        />
        <Row ed={ed} label="Примечание" name="note" type="textarea" placeholder="Например: водитель признал, оплатит до пятницы" view={f.note} />
      </dl>
      {ed.editing && synced && <p className="muted hint inline-hint">Штраф пришёл из tolom.kg: здесь правится только примечание, остальное ведёт сервис.</p>}
      <InlineError ed={ed} />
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
  const title = fineTitle({ violation_title: f.violation_title ?? listed?.violation_title ?? null, article: f.article ?? listed?.article ?? null });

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
          <DriverBlock f={f} driver={driver} drivers={driverById} onSaved={fine.reload} />
        </div>
        <div className="fine-col">
          <MoneyBlock f={f} onChanged={fine.reload} onDeleted={() => nav("/fines", { replace: true })} />
          <ViolationBlock f={f} live={live.data} car={car} onSaved={fine.reload} />
          <LiveBlock f={f} live={live} ourModel={car?.model ?? null} />
        </div>
      </div>
    </>
  );
}
