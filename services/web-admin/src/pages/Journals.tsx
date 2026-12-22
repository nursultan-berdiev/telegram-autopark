import { useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "../lib/hooks";
import { useAuth } from "../lib/auth";
import { ErrorBox, Loading } from "../components/ui";
import { DataTable, EmptyState, FilterBar, SearchField, Segmented, SelectField, ToneChip, matches, type Col } from "../components/listing";
import { duration, whenText } from "../lib/dates";
import { pickTab, withTab } from "../lib/tabs";
import {
  ALERT_STATUS,
  ALERT_TYPE,
  OUTBOUND_KIND,
  SEVERITY,
  auditAction,
  auditDetail,
  auditResult,
  outboundState,
  runState,
  taskTitle,
} from "../lib/labels";
import type { Alert, AuditRow, CarOverview, Driver, OutboundRow, TaskRun } from "../lib/types";

// Ключи вкладок не менять: на ?tab=alerts ведут колокольчик и страница машины.
const TABS = [
  { key: "audit", label: "Действия" },
  { key: "alerts", label: "Алерты" },
  { key: "outbound", label: "Сообщения" },
  { key: "task-runs", label: "Фоновые задачи" },
] as const;

function Rows<T>({
  api,
  filtered,
  emptyTitle,
  emptyText,
  children,
}: {
  api: { data: T[] | null; loading: boolean; error: string | null };
  filtered: T[];
  emptyTitle: string;
  emptyText?: string;
  children: (rows: T[]) => ReactNode;
}) {
  if (api.data == null) return api.loading ? <Loading /> : api.error ? <ErrorBox error={api.error} /> : null;
  if (api.data.length === 0) return <EmptyState title={emptyTitle} text={emptyText} />;
  if (filtered.length === 0) return <EmptyState title="Ничего не нашлось" text="Под фильтр не попала ни одна запись." icon="⌕" />;
  return (
    <>
      {api.error && <ErrorBox error={api.error} />}
      {children(filtered)}
    </>
  );
}

function Who({ tg, me }: { tg: number | null; me?: number }) {
  if (tg == null) return <span className="muted">система</span>;
  return <span>{tg === me ? "вы" : `админ · tg ${tg}`}</span>;
}

function Audit() {
  const { me } = useAuth();
  const [source, setSource] = useState<"all" | "web" | "bot">("all");
  const [result, setResult] = useState<"all" | "fail">("all");
  const [q, setQ] = useState("");
  const api = useApi<AuditRow[]>(`/audit?limit=300${source === "all" ? "" : `&source=${source}`}`);
  const rows = (api.data ?? [])
    .filter((r) => result === "all" || r.status_code >= 400)
    .filter((r) => matches(q, auditAction(r.method, r.path), r.actor_tg_user_id));
  const cols: Col<AuditRow>[] = [
    {
      key: "what",
      label: "Действие",
      primary: true,
      render: (r) => {
        const detail = auditDetail(r.params);
        const driver = r.params?.driver_id;
        return (
          <span className="cell-two">
            {auditAction(r.method, r.path)}
            {detail && (
              <span className="muted line-sub">
                {driver != null && <Link to={`/drivers/${driver}`}>водитель {String(driver)}</Link>} {detail}
              </span>
            )}
          </span>
        );
      },
    },
    { key: "when", label: "Когда", className: "nowrap", render: (r) => whenText(r.created_at) },
    { key: "who", label: "Кто", render: (r) => <Who tg={r.actor_tg_user_id} me={me?.tg_user_id} /> },
    { key: "src", label: "Откуда", render: (r) => <span className="chip">{r.source === "bot" ? "бот" : "админка"}</span> },
    { key: "res", label: "Результат", render: (r) => <ToneChip label={auditResult(r.status_code)} /> },
  ];
  return (
    <>
      <FilterBar>
        <Segmented
          label="Откуда"
          value={source}
          onChange={setSource}
          options={[
            { key: "all", label: "Все" },
            { key: "web", label: "Админка" },
            { key: "bot", label: "Бот" },
          ]}
        />
        <Segmented
          label="Результат"
          value={result}
          onChange={setResult}
          options={[
            { key: "all", label: "Любой результат" },
            { key: "fail", label: "Только отказы" },
          ]}
        />
        <SearchField value={q} onChange={setQ} placeholder="Действие или tg" />
      </FilterBar>
      <Rows api={api} filtered={rows} emptyTitle="Действий пока не было" emptyText="Сюда пишется каждое изменение из админки и бота.">
        {(list) => <DataTable rows={list} cols={cols} rowKey={(r) => r.id} rowClass={(r) => (r.status_code >= 500 ? "row-bad" : undefined)} />}
      </Rows>
    </>
  );
}

function Alerts() {
  const [status, setStatus] = useState<"open" | "acknowledged" | "resolved" | "all">("open");
  const [q, setQ] = useState("");
  const api = useApi<Alert[]>(`/alerts?status=${status === "all" ? "" : status}`);
  const cars = useApi<CarOverview[]>("/cars/overview");
  const plate = new Map((cars.data ?? []).map((c) => [c.id, c.plate]));
  const rows = (api.data ?? [])
    .filter((a) => matches(q, ALERT_TYPE[a.type] ?? a.type, plate.get(a.car_id)))
    .sort((a, b) => (b.triggered_at ?? "").localeCompare(a.triggered_at ?? ""));
  const cols: Col<Alert>[] = [
    { key: "what", label: "Что случилось", primary: true, render: (a) => ALERT_TYPE[a.type] ?? a.type },
    { key: "car", label: "Машина", render: (a) => <Link to={`/cars/${a.car_id}`}>{plate.get(a.car_id) ?? `машина ${a.car_id}`}</Link> },
    { key: "when", label: "Когда", className: "nowrap", render: (a) => whenText(a.triggered_at) },
    { key: "sev", label: "Важность", render: (a) => <ToneChip label={SEVERITY[a.severity] ?? { text: a.severity, tone: "muted" }} /> },
    { key: "status", label: "Статус", render: (a) => <ToneChip label={ALERT_STATUS[a.status] ?? { text: a.status, tone: "muted" }} /> },
  ];
  return (
    <>
      <FilterBar>
        <Segmented
          label="Какие алерты"
          value={status}
          onChange={setStatus}
          options={[
            { key: "open", label: "Открытые" },
            { key: "acknowledged", label: "Принятые" },
            { key: "resolved", label: "Закрытые" },
            { key: "all", label: "Все" },
          ]}
        />
        <SearchField value={q} onChange={setQ} placeholder="Номер машины или тип" />
      </FilterBar>
      <Rows api={api} filtered={rows} emptyTitle={status === "open" ? "Открытых алертов нет" : "Алертов нет"} emptyText={status === "open" ? "Всё спокойно." : undefined}>
        {(list) => <DataTable rows={list} cols={cols} rowKey={(a) => a.id} rowClass={(a) => (a.severity === "critical" && a.status === "open" ? "row-bad" : undefined)} />}
      </Rows>
    </>
  );
}

function Outbound() {
  const { me } = useAuth();
  const [state, setState] = useState<"all" | "queued" | "failed">("all");
  const [kind, setKind] = useState("all");
  const [q, setQ] = useState("");
  const api = useApi<OutboundRow[]>(`/outbound-messages?limit=300${kind === "all" ? "" : `&kind=${kind}`}`);
  const working = useApi<Driver[]>("/drivers?active=true");
  const fired = useApi<Driver[]>("/drivers?active=false");
  const byTg = new Map([...(working.data ?? []), ...(fired.data ?? [])].map((d) => [d.tg_user_id, d]));
  const rows = (api.data ?? [])
    .filter((m) => (state === "queued" ? !m.sent_at && !m.failed_at && !m.cancelled_at : state === "failed" ? Boolean(m.failed_at) : true))
    .filter((m) => matches(q, byTg.get(m.recipient_tg_user_id)?.full_name, m.recipient_tg_user_id, m.text));
  const cols: Col<OutboundRow>[] = [
    {
      key: "kind",
      label: "Сообщение",
      primary: true,
      render: (m) => (
        <details className="msg-text">
          <summary>{OUTBOUND_KIND[m.kind] ?? m.kind}</summary>
          <div>{m.text}</div>
        </details>
      ),
    },
    {
      key: "to",
      label: "Кому",
      render: (m) => {
        const d = byTg.get(m.recipient_tg_user_id);
        if (d) return <Link to={`/drivers/${d.id}`}>{d.full_name}</Link>;
        return <Who tg={m.recipient_tg_user_id} me={me?.tg_user_id} />;
      },
    },
    { key: "when", label: "Когда", className: "nowrap", render: (m) => whenText(m.sent_at ?? m.created_at) },
    {
      key: "state",
      label: "Статус",
      render: (m) => (
        <>
          <ToneChip label={outboundState(m)} />
          {m.attempts > 1 && <span className="muted line-sub"> {m.attempts} попыт.</span>}
        </>
      ),
    },
  ];
  const kinds = [{ key: "all", label: "Все типы" }, ...Object.entries(OUTBOUND_KIND).map(([key, label]) => ({ key, label }))];
  return (
    <>
      <FilterBar>
        <Segmented
          label="Статус отправки"
          value={state}
          onChange={setState}
          options={[
            { key: "all", label: "Все" },
            { key: "queued", label: "В очереди" },
            { key: "failed", label: "Не доставлено" },
          ]}
        />
        <SelectField label="Тип сообщения" value={kind} onChange={setKind} options={kinds} />
        <SearchField value={q} onChange={setQ} placeholder="Получатель или текст" />
      </FilterBar>
      <Rows api={api} filtered={rows} emptyTitle="Сообщений пока не было" emptyText="Здесь видно всё, что бот отправил водителям и админам.">
        {(list) => <DataTable rows={list} cols={cols} rowKey={(m) => m.id} rowClass={(m) => (m.failed_at ? "row-bad" : undefined)} />}
      </Rows>
    </>
  );
}

function TaskRuns() {
  const [show, setShow] = useState<"all" | "fail">("all");
  const api = useApi<TaskRun[]>("/task-runs?limit=150");
  const catalog = useApi<Record<string, string>>("/periodic-tasks/catalog");
  const rows = (api.data ?? []).filter((r) => show === "all" || r.status !== "ok");
  const cols: Col<TaskRun>[] = [
    {
      key: "task",
      label: "Задача",
      primary: true,
      render: (r) => (
        <span className="cell-two">
          {taskTitle(r.task, catalog.data)}
          {r.detail && <span className="muted line-sub">{r.detail}</span>}
        </span>
      ),
    },
    { key: "when", label: "Начало", className: "nowrap", render: (r) => whenText(r.started_at) },
    { key: "dur", label: "Длилась", className: "nowrap", render: (r) => (r.finished_at ? duration(r.started_at, r.finished_at) : "…") },
    { key: "how", label: "Запуск", render: (r) => <span className="muted">{r.requested_by ? "вручную" : "по расписанию"}</span> },
    { key: "state", label: "Итог", render: (r) => <ToneChip label={runState(r)} /> },
  ];
  return (
    <>
      <FilterBar>
        <Segmented
          label="Какие прогоны"
          value={show}
          onChange={setShow}
          options={[
            { key: "all", label: "Все" },
            { key: "fail", label: "С ошибками" },
          ]}
        />
      </FilterBar>
      <Rows api={api} filtered={rows} emptyTitle="Фоновые задачи ещё не запускались">
        {(list) => <DataTable rows={list} cols={cols} rowKey={(r) => r.id} rowClass={(r) => (r.status === "failed" ? "row-bad" : undefined)} />}
      </Rows>
    </>
  );
}

export default function Journals() {
  // Вкладка — из адреса (?tab=): колокольчик ведёт на уже открытую страницу, и
  // переключиться она должна без перемонтирования.
  const [params, setParams] = useSearchParams();
  const tab = pickTab(params.get("tab"), TABS.map((t) => t.key), "audit");
  return (
    <>
      <div className="cars-head">
        <h1>Журналы</h1>
      </div>
      <div className="page-tabs">
        <Segmented label="Журнал" value={tab} onChange={(t) => setParams(withTab(params, t), { replace: true })} options={TABS} />
      </div>
      {tab === "audit" && <Audit />}
      {tab === "alerts" && <Alerts />}
      {tab === "outbound" && <Outbound />}
      {tab === "task-runs" && <TaskRuns />}
    </>
  );
}
