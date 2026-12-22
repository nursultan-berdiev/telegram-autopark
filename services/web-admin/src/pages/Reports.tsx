import { useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "../lib/hooks";
import { ErrorBox, Loading } from "../components/ui";
import { DataTable, EmptyState, FilterBar, SearchField, Segmented, ToneChip, matches, type Col } from "../components/listing";
import { money } from "../lib/carStatus";
import { daysFrom, whenText } from "../lib/dates";
import { pickTab, withTab } from "../lib/tabs";
import type { Label } from "../lib/labels";
import type { CarDriverRow, CarOverview, CarTotalRow, DriverTotalRow, UpcomingRow } from "../lib/types";

const TABS = [
  { key: "upcoming", label: "Кому платить" },
  { key: "cars-drivers", label: "Машины и водители" },
  { key: "by-driver", label: "Оплаты по водителям" },
  { key: "by-car", label: "Оплаты по машинам" },
] as const;

// Список отчёта: загрузка, ошибка, пусто и «ничего не нашлось» — одинаково на всех вкладках.
function Rows<T>({
  api,
  filtered,
  emptyTitle,
  query,
  children,
}: {
  api: { data: T[] | null; loading: boolean; error: string | null };
  filtered: T[];
  emptyTitle: string;
  query: string;
  children: (rows: T[]) => ReactNode;
}) {
  if (api.data == null) return api.loading ? <Loading /> : api.error ? <ErrorBox error={api.error} /> : null;
  if (api.data.length === 0) return <EmptyState title={emptyTitle} />;
  if (filtered.length === 0) return <EmptyState title="Ничего не нашлось" text={query ? `По запросу «${query}» строк нет.` : "Под фильтр не попала ни одна строка."} icon="⌕" />;
  return (
    <>
      {api.error && <ErrorBox error={api.error} />}
      {children(filtered)}
    </>
  );
}

function dueLabel(r: UpcomingRow, now = new Date()): Label {
  if (r.is_overdue) return r.overdue_days > 0 ? { text: `просрочка ${r.overdue_days} дн.`, tone: "bad" } : { text: "срок сегодня", tone: "warn" };
  const days = daysFrom(r.next_due_date, now);
  if (days === 0) return { text: "сегодня", tone: "warn" };
  if (days === 1) return { text: "завтра", tone: "warn" };
  return { text: "в срок", tone: "ok" };
}

function Upcoming() {
  const api = useApi<UpcomingRow[]>("/reports/upcoming");
  const [show, setShow] = useState<"all" | "overdue" | "soon">("all");
  const [q, setQ] = useState("");
  const all = api.data ?? [];
  const overdue = all.filter((r) => r.is_overdue);
  const soon = all.filter((r) => !r.is_overdue && (daysFrom(r.next_due_date) ?? 9) <= 1);
  const debt = overdue.reduce((s, r) => s + Number(r.debt_now), 0);
  const rows = (show === "overdue" ? overdue : show === "soon" ? soon : all).filter((r) => matches(q, r.driver_name, r.plate));
  const cols: Col<UpcomingRow>[] = [
    { key: "who", label: "Водитель", primary: true, render: (r) => <Link to={`/drivers/${r.driver_id}`}>{r.driver_name}</Link> },
    { key: "car", label: "Машина", render: (r) => r.plate ?? "—" },
    { key: "due", label: "Срок", render: (r) => whenText(r.next_due_date) },
    { key: "amount", label: "Платёж", align: "right", render: (r) => money(r.amount) },
    { key: "debt", label: "Долг", align: "right", render: (r) => (Number(r.debt_now) > 0 ? <b className="tone-bad">{money(r.debt_now)}</b> : <span className="muted">нет</span>) },
    { key: "state", label: "Состояние", render: (r) => <ToneChip label={dueLabel(r)} /> },
  ];
  return (
    <>
      <FilterBar>
        <Segmented
          label="Кого показать"
          value={show}
          onChange={setShow}
          options={[
            { key: "all", label: "Все", count: all.length },
            { key: "overdue", label: "Просрочили", count: overdue.length },
            { key: "soon", label: "Сегодня и завтра", count: soon.length },
          ]}
        />
        <SearchField value={q} onChange={setQ} placeholder="Водитель или номер" />
        {overdue.length > 0 && (
          <span className="filter-note">
            долг по просрочкам <b className="tone-bad">{money(debt)}</b>
          </span>
        )}
      </FilterBar>
      <Rows api={api} filtered={rows} query={q} emptyTitle="Активных графиков оплат нет">
        {(list) => <DataTable rows={list} cols={cols} rowKey={(r) => r.driver_id} rowClass={(r) => (r.is_overdue ? "row-bad" : undefined)} />}
      </Rows>
    </>
  );
}

function CarsDrivers() {
  const api = useApi<CarDriverRow[]>("/reports/cars-drivers");
  const cars = useApi<CarOverview[]>("/cars/overview");
  const carId = new Map((cars.data ?? []).map((c) => [c.plate, c.id]));
  const [show, setShow] = useState<"all" | "busy" | "free">("all");
  const [q, setQ] = useState("");
  const all = api.data ?? [];
  const free = all.filter((r) => r.status === "free");
  const rows = all
    .filter((r) => (show === "free" ? r.status === "free" : show === "busy" ? r.status !== "free" : true))
    .filter((r) => matches(q, r.plate, r.model, r.driver_name, r.driver_phone));
  const cols: Col<CarDriverRow>[] = [
    {
      key: "car",
      label: "Машина",
      primary: true,
      render: (r) => (
        <span className="cell-two">
          {carId.has(r.plate) ? <Link to={`/cars/${carId.get(r.plate)}`}><b>{r.plate}</b></Link> : <b>{r.plate}</b>}
          <span className="muted line-sub">{r.model ?? "марка не указана"}</span>
        </span>
      ),
    },
    { key: "status", label: "Статус", render: (r) => <ToneChip label={r.status === "free" ? { text: "свободна", tone: "warn" } : { text: "на линии", tone: "ok" }} /> },
    { key: "driver", label: "Водитель", render: (r) => r.driver_name ?? <span className="muted">—</span> },
    { key: "phone", label: "Телефон", render: (r) => (r.driver_phone ? <a href={`tel:${r.driver_phone}`}>{r.driver_phone}</a> : <span className="muted">—</span>) },
  ];
  return (
    <>
      <FilterBar>
        <Segmented
          label="Какие машины"
          value={show}
          onChange={setShow}
          options={[
            { key: "all", label: "Все", count: all.length },
            { key: "busy", label: "На линии", count: all.length - free.length },
            { key: "free", label: "Свободные", count: free.length },
          ]}
        />
        <SearchField value={q} onChange={setQ} placeholder="Номер, марка или водитель" />
      </FilterBar>
      <Rows api={api} filtered={rows} query={q} emptyTitle="Машин в парке нет">
        {(list) => <DataTable rows={list} cols={cols} rowKey={(r) => r.plate} />}
      </Rows>
    </>
  );
}

function Totals<T extends { payments_count: number; total: string }>({
  path,
  cols,
  rowKey,
  search,
  placeholder,
}: {
  path: string;
  cols: Col<T>[];
  rowKey: (r: T) => string | number;
  search: (r: T) => (string | null)[];
  placeholder: string;
}) {
  const api = useApi<T[]>(path);
  const [q, setQ] = useState("");
  const rows = [...(api.data ?? [])].filter((r) => matches(q, ...search(r))).sort((a, b) => Number(b.total) - Number(a.total));
  const count = rows.reduce((s, r) => s + r.payments_count, 0);
  const sum = rows.reduce((s, r) => s + Number(r.total), 0);
  return (
    <>
      <FilterBar>
        <SearchField value={q} onChange={setQ} placeholder={placeholder} />
        {rows.length > 0 && (
          <span className="filter-note">
            всего <b>{count}</b> оплат на <b>{money(sum)}</b>
          </span>
        )}
      </FilterBar>
      <Rows api={api} filtered={rows} query={q} emptyTitle="Оплат пока не было">
        {(list) => (
          <DataTable
            rows={list}
            cols={cols}
            rowKey={rowKey}
            foot={
              <tr>
                <td className="dt-primary">Итого</td>
                {cols.slice(1, -2).map((c) => (
                  <td key={c.key} />
                ))}
                <td className="num" data-label="Оплат">{count}</td>
                <td className="num" data-label="Сумма"><b>{money(sum)}</b></td>
              </tr>
            }
          />
        )}
      </Rows>
    </>
  );
}

const BY_DRIVER: Col<DriverTotalRow>[] = [
  { key: "who", label: "Водитель", primary: true, render: (r) => <Link to={`/drivers/${r.driver_id}`}>{r.driver_name}</Link> },
  {
    key: "car",
    label: "Машина",
    render: (r) => (
      <span>
        {r.car_id ? <Link to={`/cars/${r.car_id}`}>{r.car_plate}</Link> : <span className="muted">—</span>}
        {r.car_id && !r.is_current ? <span className="muted"> · раньше</span> : null}
      </span>
    ),
  },
  { key: "count", label: "Оплат", align: "right", render: (r) => r.payments_count },
  { key: "sum", label: "Сумма", align: "right", render: (r) => <b>{money(r.total)}</b> },
];

const BY_CAR: Col<CarTotalRow>[] = [
  { key: "car", label: "Машина", primary: true, render: (r) => <Link to={`/cars/${r.car_id}`}><b>{r.plate}</b></Link> },
  { key: "count", label: "Оплат", align: "right", render: (r) => r.payments_count },
  { key: "sum", label: "Сумма", align: "right", render: (r) => <b>{money(r.total)}</b> },
];

export default function Reports() {
  const [params, setParams] = useSearchParams();
  const tab = pickTab(params.get("tab"), TABS.map((t) => t.key), "upcoming");
  return (
    <>
      <div className="cars-head">
        <h1>Отчёты</h1>
      </div>
      <div className="page-tabs">
        <Segmented label="Отчёт" value={tab} onChange={(t) => setParams(withTab(params, t), { replace: true })} options={TABS} />
      </div>
      {tab === "upcoming" && <Upcoming />}
      {tab === "cars-drivers" && <CarsDrivers />}
      {tab === "by-driver" && (
        <Totals<DriverTotalRow> path="/reports/by-driver" cols={BY_DRIVER} rowKey={(r) => `${r.driver_id}-${r.car_id}`} search={(r) => [r.driver_name, r.car_plate]} placeholder="Водитель или номер" />
      )}
      {tab === "by-car" && <Totals<CarTotalRow> path="/reports/by-car" cols={BY_CAR} rowKey={(r) => r.car_id} search={(r) => [r.plate]} placeholder="Номер машины" />}
    </>
  );
}
