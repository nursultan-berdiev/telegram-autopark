import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "../lib/hooks";
import { useNavigate } from "react-router-dom";
import { NewFine } from "../components/NewFine";
import { ErrorBox, Loading } from "../components/ui";
import { CarPhoto } from "../components/CarPhoto";
import { EmptyState, FilterBar, SearchField, Segmented, ToneChip, matches } from "../components/listing";
import { money } from "../lib/carStatus";
import { whenText } from "../lib/dates";
import { discountLine, fineStatus, fineTitle, fullIfDiscounted, payNow } from "../lib/fines";
import type { CarOverview, DriverOverview, Fine } from "../lib/types";

type Show = "unpaid" | "all";

// Машины и водители для подписей: одним запросом на всех, без похода в сервис штрафов.
export function useFleetNames() {
  const cars = useApi<CarOverview[]>("/cars/overview");
  const working = useApi<DriverOverview[]>("/drivers/overview?active=true");
  const fired = useApi<DriverOverview[]>("/drivers/overview?active=false");
  const carById = new Map((cars.data ?? []).map((c) => [c.id, c]));
  const driverById = new Map([...(working.data ?? []), ...(fired.data ?? [])].map((d) => [d.id, d]));
  return { carById, driverById };
}

function FineRow({ f, car, driver }: { f: Fine; car?: CarOverview; driver?: DriverOverview }) {
  const plate = car?.plate ?? f.car_plate ?? `машина ${f.car_id}`;
  const full = fullIfDiscounted(f);
  const discount = discountLine(f);
  return (
    <Link to={`/fines/${f.id}`} className={`fine-row${f.status === "paid" ? " paid" : ""}`}>
      <div className="fine-thumb">
        <CarPhoto id={f.car_id} plate={plate} hasPhoto={Boolean(car?.has_photo)} />
      </div>
      <div className="fine-car">
        <b>{plate}</b>
        <span className="muted line-sub">{car?.model ?? ""}</span>
        <span className="line-sub fine-driver">{driver?.full_name ?? "водитель не указан"}</span>
      </div>
      <div className="fine-what">
        <div className="fine-title">{fineTitle(f)}</div>
        <div className="muted line-sub">
          {whenText(f.issued_at)}
          {f.article && f.violation_title ? ` · ${f.article}` : ""}
        </div>
      </div>
      <div className="fine-sum">
        <b>{money(payNow(f))}</b>
        {full && <s className="muted line-sub">{money(full)}</s>}
        {discount && <div className={`tone-${discount.tone} line-sub`}>{discount.text}</div>}
      </div>
      <div className="fine-status">
        <ToneChip label={fineStatus(f)} />
      </div>
      <span className="fine-go" aria-hidden="true">
        ›
      </span>
    </Link>
  );
}

export default function Fines() {
  // Фильтр и поиск — в адресе: «назад» со страницы штрафа возвращает тот же список.
  const [params, setParams] = useSearchParams();
  const show: Show = params.get("show") === "all" ? "all" : "unpaid";
  const q = params.get("q") ?? "";
  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };
  const fines = useApi<Fine[]>(`/fines?only_unpaid=${show === "unpaid"}&limit=500`);
  const { carById, driverById } = useFleetNames();
  const nav = useNavigate();

  const rows = [...(fines.data ?? [])]
    .filter((f) => matches(q, carById.get(f.car_id)?.plate ?? f.car_plate, f.driver_id != null ? driverById.get(f.driver_id)?.full_name : null))
    .sort((a, b) => (b.issued_at ?? "").localeCompare(a.issued_at ?? ""));
  const unpaid = (fines.data ?? []).filter((f) => f.status !== "paid");
  const toPay = unpaid.reduce((sum, f) => sum + Number(payNow(f) ?? 0), 0);

  return (
    <>
      <div className="cars-head">
        <h1>
          Штрафы {fines.data && <span className="muted dash-count">{fines.data.length}</span>}
        </h1>
        <NewFine cars={[...carById.values()]} drivers={[...driverById.values()]} onCreated={(f) => nav(`/fines/${f.id}`)} />
      </div>
      <FilterBar>
        <Segmented
          label="Какие штрафы"
          value={show}
          onChange={(v) => set("show", v === "all" ? "all" : "")}
          options={[
            { key: "unpaid", label: "Неоплаченные" },
            { key: "all", label: "Все" },
          ]}
        />
        <SearchField value={q} onChange={(v) => set("q", v)} placeholder="Номер машины или водитель" />
        {fines.data && unpaid.length > 0 && (
          <span className="filter-note">
            не оплачено <b>{unpaid.length}</b> на <b className="tone-bad">{money(toPay)}</b>
          </span>
        )}
      </FilterBar>
      {fines.data == null ? (
        fines.loading ? <Loading /> : fines.error ? <ErrorBox error={fines.error} /> : null
      ) : (
        <>
          {fines.error && <ErrorBox error={fines.error} />}
          {rows.length ? (
            <div className="fine-list">
              {rows.map((f) => (
                <FineRow key={f.id} f={f} car={carById.get(f.car_id)} driver={f.driver_id != null ? driverById.get(f.driver_id) : undefined} />
              ))}
            </div>
          ) : q ? (
            <EmptyState title="Ничего не нашлось" text={`По запросу «${q}» штрафов нет.`} icon="⌕" />
          ) : (
            <EmptyState
              title={show === "unpaid" ? "Неоплаченных штрафов нет" : "Штрафов пока нет"}
              text="Новые штрафы приходят из tolom.kg при плановой проверке парка."
              icon="✓"
            />
          )}
        </>
      )}
    </>
  );
}
