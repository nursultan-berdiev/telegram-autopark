// Долг водителя руками, прямо в блоке «Оплата»: «Отложить», «Долга нет», наличные.
import { useState, type FormEvent } from "react";
import { api } from "../../lib/api";
import { useCan } from "../../lib/auth";
import { money } from "../../lib/carStatus";
import { dayText } from "../../lib/dates";
import { addDays, debtDays, parkDate, workingDay } from "../../lib/schedule";
import type { DriverOverview, ScheduleChange, ScheduleState } from "../../lib/types";
import { Icon, IconButton } from "../icons";
import { toLocalInput } from "../Inline";
import { ChangeOutcome } from "../Recalc";

type Mode = "postpone" | "clear" | "cash";

const TITLE: Record<Mode, string> = { postpone: "Срок отложен", clear: "Долг списан", cash: "Наличные записаны" };

function Preview({ s, to }: { s: ScheduleState; to: string }) {
  const paid = Number(s.paid_in_period);
  return (
    <div className="line-sub">
      Срок: {dayText(parkDate(new Date(s.next_due_date)))} → <b>{dayText(workingDay(to))}, до 22:00</b>.{" "}
      {s.is_overdue ? (
        <>
          Спишется <b>{money(s.debt_now)}</b> за {debtDays(s.debt_dates)}.
        </>
      ) : (
        "За дни до нового срока аренда не начисляется."
      )}
      {paid > 0 && ` Внесённые ${money(s.paid_in_period)} останутся.`}
    </div>
  );
}

// state=null — графика нет или водитель уволен: переносить нечего, наличные записать можно.
export function DebtActions({ drv, state: s, onDone }: { drv: DriverOverview; state: ScheduleState | null; onDone: () => void }) {
  const can = useCan("payments");
  const [mode, setMode] = useState<Mode | null>(null);
  const [date, setDate] = useState("");
  const [cash, setCash] = useState({ amount: "", paid_at: "", note: "" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [result, setResult] = useState<{ mode: Mode; r: ScheduleChange } | null>(null);
  if (!can) return null;

  const today = parkDate(new Date());
  const due = s ? parkDate(new Date(s.next_due_date)) : today;
  // Перенести можно только вперёд; у просрочки ближайший день — сегодня.
  const first = s?.is_overdue ? today : addDays(due, 1);
  const next = workingDay(addDays(due > today ? due : today, 1));
  const quick = [next, workingDay(addDays(next, 1))];

  const open = (m: Mode) => {
    setMode(m);
    setErr(null);
    setResult(null);
    setDate(quick[0]);
    setCash({ amount: s ? String(Number(s.is_overdue ? s.debt_now : s.remaining_current)) : "", paid_at: toLocalInput(new Date().toISOString()), note: "" });
  };
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!mode || busy) return;
    setBusy(true);
    setErr(null);
    try {
      let r: ScheduleChange;
      if (mode === "cash") {
        const amount = Number(cash.amount.replace(/\s/g, "").replace(",", "."));
        if (!(amount > 0)) throw new Error("Сумма должна быть больше нуля");
        r = await api.post<ScheduleChange>(`/drivers/${drv.id}/payments/cash`, {
          amount: amount.toFixed(2),
          paid_at: cash.paid_at ? new Date(cash.paid_at).toISOString() : null,
          note: cash.note.trim() || null,
        });
      } else {
        if (mode === "postpone" && !date) throw new Error("Укажите дату");
        r = await (mode === "clear"
          ? api.post<ScheduleChange>(`/drivers/${drv.id}/schedule/clear-debt`)
          : api.post<ScheduleChange>(`/drivers/${drv.id}/schedule/postpone`, { due_on: date }));
      }
      setResult({ mode, r });
      setMode(null);
      onDone();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : String(e2));
    } finally {
      setBusy(false);
    }
  };

  if (!mode) {
    return (
      <>
        {result && <ChangeOutcome title={TITLE[result.mode]} r={result.r} />}
        <div className="actions-row">
          {s && (
            <button type="button" className="btn-with-icon" onClick={() => open("postpone")} title="Перенести срок, не начисляя пропущенные дни">
              <Icon name="clock" size={16} /> Отложить
            </button>
          )}
          {s?.is_overdue && (
            <button type="button" className="btn-with-icon" onClick={() => open("clear")} title="Списать долг за прошедшие дни">
              <Icon name="paid" size={16} /> Долга нет
            </button>
          )}
          <button type="button" className="btn-with-icon" onClick={() => open("cash")} title="Записать оплату наличными">
            <Icon name="cash" size={16} /> Наличные
          </button>
        </div>
      </>
    );
  }
  return (
    <form className="new-fine editing debt-form" onSubmit={submit} onKeyDown={(e) => e.key === "Escape" && setMode(null)}>
      <div className="new-fine-fields">
        {mode === "postpone" && s && (
          <>
            {quick.map((d) => (
              <button key={d} type="button" className={d === date ? "active" : undefined} onClick={() => setDate(d)}>
                {dayText(d)}
              </button>
            ))}
            <input className="inline-input" type="date" value={date} min={first} onChange={(e) => setDate(e.target.value)} aria-label="Новый срок" disabled={busy} />
            {date && <Preview s={s} to={date} />}
          </>
        )}
        {mode === "clear" && s && <Preview s={s} to={parkDate(new Date(s.clear_due_date))} />}
        {mode === "cash" && (
          <>
            <input className="inline-input" inputMode="decimal" value={cash.amount} onChange={(e) => setCash({ ...cash, amount: e.target.value })} placeholder="Сумма, сом" aria-label="Сумма, сом" disabled={busy} autoFocus />
            <input className="inline-input" type="datetime-local" value={cash.paid_at} onChange={(e) => setCash({ ...cash, paid_at: e.target.value })} aria-label="Когда отдал" disabled={busy} />
            <input className="inline-input" value={cash.note} onChange={(e) => setCash({ ...cash, note: e.target.value })} placeholder="Комментарий" aria-label="Комментарий" disabled={busy} />
            <div className="line-sub">Засчитается так же, как оплата по чеку{drv.car_plate ? `, за ${drv.car_plate}` : ""}.</div>
          </>
        )}
      </div>
      <span className="edit-tools">
        <button type="submit" className="icon-btn primary" aria-label="Подтвердить (Enter)" title="Подтвердить (Enter)" disabled={busy}>
          <Icon name="check" />
        </button>
        <IconButton icon="close" label="Отменить (Esc)" onClick={() => setMode(null)} disabled={busy} />
      </span>
      {err && <div className="error inline-err">{err}</div>}
    </form>
  );
}
