import { useState, type ReactNode } from "react";
import { api } from "../lib/api";
import { Icon } from "./icons";
import { useCan } from "../lib/auth";
import { money } from "../lib/carStatus";
import { whenText } from "../lib/dates";
import type { RecalcResult, ScheduleChange, ScheduleState } from "../lib/types";

function stateLine(s: ScheduleState | null): string {
  if (!s) return "графика нет";
  if (s.is_overdue) return s.overdue_days > 0 ? `просрочка ${s.overdue_days} дн., долг ${money(s.debt_now)}` : `срок сегодня, к оплате ${money(s.debt_now)}`;
  const left = Number(s.remaining_current);
  return left > 0 ? `в срок · к ${whenText(s.next_due_date)} внести ${money(s.remaining_current)}` : `в срок · следующий платёж ${whenText(s.next_due_date)}`;
}

const tone = (s: ScheduleState | null) => (s?.is_overdue ? "tone-bad" : "tone-ok");

// Итог денежного действия: было → стало и что с двигателем.
export function ChangeOutcome({ title, r, children }: { title: string; r: ScheduleChange; children?: ReactNode }) {
  return (
    <div className="recalc-result" role="status">
      <div className="recalc-title">{title}</div>
      <dl className="facts-list recalc-facts">
        <dt>Было</dt>
        <dd className={tone(r.before)}>{stateLine(r.before)}</dd>
        <dt>Стало</dt>
        <dd className={tone(r.after)}>{stateLine(r.after)}</dd>
        <dt>Двигатель</dt>
        <dd>{r.engine_text}</dd>
      </dl>
      {children}
    </div>
  );
}

export function RecalcOutcome({ r }: { r: RecalcResult }) {
  return (
    <ChangeOutcome title="Пересчитано" r={r}>
      <div className="muted line-sub">
        {r.applied ? `Учтено правок в графике: ${r.applied} (${Number(r.delta) > 0 ? "+" : ""}${money(r.delta)}).` : "Правок для текущего графика не было."}
        {r.outside ? ` Оплаты до текущих условий графика (${r.outside}) на него не влияют.` : ""}
      </div>
    </ChangeOutcome>
  );
}

// Плашка «правка ждёт пересчёта» + кнопка. Без права «Оплаты» — только текст.
export function RecalcPanel({ driverId, pending, onDone }: { driverId: number; pending: number; onDone?: (r: RecalcResult) => void }) {
  const can = useCan("payments");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [result, setResult] = useState<RecalcResult | null>(null);
  const run = async () => {
    setBusy(true);
    setErr(null);
    try {
      const r = await api.post<RecalcResult>(`/drivers/${driverId}/recalculate`);
      setResult(r);
      onDone?.(r);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  if (result) return <RecalcOutcome r={result} />;
  if (!pending) return null;
  return (
    <div className="recalc-banner" role="alert">
      <div>
        <b>{pending === 1 ? "Сумма исправлена, но график ещё не пересчитан — нажмите «Пересчитать»" : `Исправленных оплат не пересчитано: ${pending}`}</b>
        <div className="line-sub">График водителя, просрочка и решение по блокировке двигателя пока считаются по старой сумме.</div>
      </div>
      {can ? (
        <button type="button" className="active btn-with-icon" disabled={busy} onClick={run} title="Применить правку к графику, просрочке и блокировке">
          <Icon name="refresh" size={16} /> {busy ? "Пересчитываю…" : "Пересчитать"}
        </button>
      ) : (
        <span className="muted line-sub">Пересчитать может пользователь с правом «Оплаты и графики».</span>
      )}
      {err && <span className="error">{err}</span>}
    </div>
  );
}
