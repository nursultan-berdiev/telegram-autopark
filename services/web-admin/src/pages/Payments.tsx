import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "../lib/hooks";
import { ErrorBox, Loading } from "../components/ui";
import { DataTable, EmptyState, FilterBar, SearchField, Segmented, ToneChip, matches, type Col } from "../components/listing";
import { money } from "../lib/carStatus";
import { whenText } from "../lib/dates";
import type { Label } from "../lib/labels";
import type { PaymentAdmin } from "../lib/types";

type Show = "all" | "pending" | "edited";

export function paymentState(p: Pick<PaymentAdmin, "needs_recalc" | "original_amount" | "receipt_kind">): Label {
  if (p.needs_recalc) return { text: "ждёт пересчёта", tone: "warn" };
  if (p.original_amount != null) return { text: "исправлена", tone: "muted" };
  return { text: p.receipt_kind === "cash" ? "наличные" : "учтена", tone: "ok" };
}

// Сумма оплаты; у исправленной рядом зачёркнута исходная.
export function PaymentSum({ p }: { p: Pick<PaymentAdmin, "amount" | "original_amount"> }) {
  return (
    <span className="pay-sum">
      <b>{money(p.amount)}</b>
      {p.original_amount != null && Number(p.original_amount) !== Number(p.amount) && <s className="muted line-sub">{money(p.original_amount)}</s>}
    </span>
  );
}

// «Оплаты»: все оплаты парка; открыть — сверить с чеком и при ошибке исправить.
export default function Payments() {
  const [params, setParams] = useSearchParams();
  const show: Show = params.get("show") === "pending" ? "pending" : params.get("show") === "edited" ? "edited" : "all";
  const q = params.get("q") ?? "";
  const driver = params.get("driver");
  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };
  const list = useApi<PaymentAdmin[]>(`/payments?limit=500${driver ? `&driver_id=${driver}` : ""}`);
  const all = list.data ?? [];
  const pending = all.filter((p) => p.needs_recalc);
  const edited = all.filter((p) => p.original_amount != null);
  const rows = (show === "pending" ? pending : show === "edited" ? edited : all).filter((p) => matches(q, p.driver_name, p.car_plate, p.amount));
  const driverName = driver ? all[0]?.driver_name : null;

  const cols: Col<PaymentAdmin>[] = [
    {
      key: "sum",
      label: "Оплата",
      primary: true,
      render: (p) => (
        <Link to={`/payments/${p.id}`} className="pay-link">
          <PaymentSum p={p} />
          <span className="muted line-sub">{whenText(p.paid_at ?? p.created_at)}</span>
        </Link>
      ),
    },
    { key: "driver", label: "Водитель", render: (p) => <Link to={`/drivers/${p.driver_id}`}>{p.driver_name ?? `водитель ${p.driver_id}`}</Link> },
    { key: "car", label: "Машина", render: (p) => (p.car_id ? <Link to={`/cars/${p.car_id}`}>{p.car_plate}</Link> : <span className="muted">—</span>) },
    {
      key: "ai",
      label: "Распознал ИИ",
      align: "right",
      render: (p) =>
        p.recognized_amount == null ? (
          <span className="muted">—</span>
        ) : (
          <span className={Number(p.recognized_amount) !== Number(p.amount) ? "tone-warn" : "muted"}>{money(p.recognized_amount)}</span>
        ),
    },
    { key: "state", label: "Статус", render: (p) => <ToneChip label={paymentState(p)} /> },
    {
      key: "open",
      label: "",
      render: (p) => (
        <Link to={`/payments/${p.id}`} className="btn-soft btn-sm">
          {p.receipt_kind === "cash" ? "Открыть" : "Сверить с чеком"}
        </Link>
      ),
    },
  ];

  return (
    <>
      <div className="cars-head">
        <h1>
          Оплаты {driverName ? <span className="muted dash-count">· {driverName}</span> : list.data && <span className="muted dash-count">{all.length}</span>}
        </h1>
        {driver && (
          <Link className="btn-soft" to="/payments">
            Все водители
          </Link>
        )}
      </div>
      {pending.length > 0 && show !== "pending" && (
        <div className="recalc-banner">
          <div>
            <b>Исправленных оплат не пересчитано: {pending.length}</b>
            <div className="line-sub">Откройте оплату или страницу водителя и нажмите «Пересчитать» — график, просрочка и блокировка обновятся.</div>
          </div>
          <button type="button" onClick={() => set("show", "pending")}>
            Показать
          </button>
        </div>
      )}
      <FilterBar>
        <Segmented
          label="Какие оплаты"
          value={show}
          onChange={(v) => set("show", v === "all" ? "" : v)}
          options={[
            { key: "all", label: "Все", count: all.length },
            { key: "pending", label: "Ждут пересчёта", count: pending.length },
            { key: "edited", label: "Исправленные", count: edited.length },
          ]}
        />
        <SearchField value={q} onChange={(v) => set("q", v)} placeholder="Водитель, номер или сумма" />
      </FilterBar>
      {list.data == null ? (
        list.loading ? <Loading /> : <ErrorBox error={list.error ?? "не загрузилось"} />
      ) : rows.length ? (
        <DataTable rows={rows} cols={cols} rowKey={(p) => p.id} rowClass={(p) => (p.needs_recalc ? "row-warn" : undefined)} />
      ) : (
        <EmptyState
          title={show === "pending" ? "Всё пересчитано" : q ? "Ничего не нашлось" : "Оплат пока нет"}
          text={show === "pending" ? "Исправленных оплат, ждущих пересчёта, нет." : undefined}
          icon={show === "pending" ? "✓" : "○"}
        />
      )}
    </>
  );
}
