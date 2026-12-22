// Оплата и фотоконтроль на странице водителя: условия графика и срок осмотра
// правятся на месте, расчётные строки (долг, итоги) — с замком.
import type { ReactNode } from "react";
import { api } from "../../lib/api";
import { useCan } from "../../lib/auth";
import { inspectionDue, lastInspection, lastPayment, money, paymentDue } from "../../lib/carStatus";
import { dayStr, toPatch } from "../../lib/fields";
import { addDays, debtDays, parkDate, PERIODS, scheduleBody, workingDay } from "../../lib/schedule";
import type { DriverCarTotal, DriverOverview, ScheduleWithStatus } from "../../lib/types";
import { ToneLine } from "../CarPhoto";
import { EditTools, InlineError, Row, useInline } from "../Inline";
import { Card } from "../ui";
import { DebtActions } from "./Debt";

const COMPUTED = "Считается из оплат — меняется оплатами и «Пересчитать»";

export function PaymentCard({
  drv,
  schedule,
  byCar,
  onSaved,
}: {
  drv: DriverOverview;
  schedule: ScheduleWithStatus | null;
  byCar: DriverCarTotal[];
  onSaved: () => void;
}) {
  const can = useCan("payments") && drv.active;
  // График, остановленный увольнением, вернувшемуся водителю не показываем: нужен новый.
  const s = schedule?.schedule && (schedule.schedule.active || !drv.active) ? schedule.schedule : null;
  const state = schedule?.status ?? null;
  const current = {
    period: s?.period ?? "daily",
    interval_days: String(s?.interval_days ?? 7),
    amount: s?.amount ?? "",
    // В день, когда взял машину, не платит: первый срок — следующий рабочий день.
    next_due_date: s?.next_due_date ? parkDate(new Date(s.next_due_date)) : workingDay(addDays(parkDate(new Date()), 1)),
  };
  const ed = useInline(current, async (changed) => {
    // Сервер принимает условия целиком: недостающее берём из текущих.
    const merged = { ...current, ...changed };
    const { amount } = toPatch({ amount: merged.amount }, { amount: "decimal" }, { amount: "Сумма" });
    await api.put(`/drivers/${drv.id}/schedule`, scheduleBody({ ...merged, amount: String(amount ?? "") }));
    onSaved();
  });
  const custom = (ed.editing ? ed.value("period") : s?.period) === "custom";
  const periodLabel = PERIODS.find((p) => p.value === s?.period)?.label ?? s?.period;
  const paid = s ? Number(s.paid_in_period) : 0;
  return (
    <Card title="Оплата" className={ed.editing ? "editing" : undefined} actions={<EditTools ed={ed} can={can} label={s ? "Изменить условия графика" : "Задать график"} />}>
      <dl className="facts-list">
        <Row ed={ed} label="Период" name="period" type="select" options={PERIODS} view={s ? periodLabel : null} />
        {custom && <Row ed={ed} label="Интервал, дней" name="interval_days" type="number" view={s?.interval_days} />}
        <Row ed={ed} label="Сумма за период" name="amount" type="decimal" placeholder="1800" view={s ? money(s.amount) : null} />
        <Row ed={ed} label="Следующий срок" name="next_due_date" type="date" view={s?.next_due_date ? `${dayStr(state?.next_due_date ?? s.next_due_date)}, до 22:00` : null} />
        {s && (
          <>
            <Row ed={ed} label="Внесено в период" view={money(s.paid_in_period)} lock={COMPUTED} />
            <Row
              ed={ed}
              label="Состояние"
              view={<ToneLine line={drv.active ? paymentDue({ ...drv, driver_id: drv.id }) : { text: "уволен", tone: "muted" }} />}
              lock={COMPUTED}
            />
          </>
        )}
        {state?.is_overdue && <Row ed={ed} label="Долг за" view={debtDays(state.debt_dates)} lock={COMPUTED} />}
        <Row ed={ed} label="Последняя" view={<ToneLine line={lastPayment(drv)} />} lock={COMPUTED} />
        {byCar.length > 1 &&
          byCar.map((c) => (
            <Row
              key={c.car_id ?? "none"}
              ed={ed}
              label={c.car_plate ?? "Удалённая"}
              view={<>{money(c.total)}<span className="muted"> · оплат: {c.payments_count}{c.is_current ? "" : " · раньше"}</span></>}
              lock={COMPUTED}
            />
          ))}
        <Row ed={ed} label="Всего" view={<>{money(drv.total_paid)}<span className="muted"> · оплат: {drv.payments_count}</span></>} lock={COMPUTED} />
      </dl>
      {ed.editing && s && (
        <p className="muted hint inline-hint">
          Поменяли только срок — внесённое сохранится. Новый период или сумма начинают график заново
          {paid > 0 ? `: внесённые в текущий период ${money(s.paid_in_period)} обнулятся` : ""}. Правка одной оплаты — на странице оплаты.
        </p>
      )}
      {!drv.active && <p className="muted hint">Водитель уволен — график остановлен.</p>}
      <InlineError ed={ed} />
      {!ed.editing && <DebtActions drv={drv} state={drv.active ? state : null} onDone={onSaved} />}
    </Card>
  );
}

export function PhotoCard({ drv, onSaved, children }: { drv: DriverOverview; onSaved: () => void; children?: ReactNode }) {
  const can = useCan("drivers") && drv.active && drv.car_id != null;
  const ed = useInline({ next_due_on: drv.inspection_due_on ?? "" }, async (changed) => {
    if (!changed.next_due_on) throw new Error("Укажите дату");
    await api.put(`/drivers/${drv.id}/photo-schedule`, { next_due_on: changed.next_due_on });
    onSaved();
  });
  return (
    <Card title="Фотоконтроль" className={ed.editing ? "editing" : undefined} actions={<EditTools ed={ed} can={can} label="Перенести срок фотоконтроля" />}>
      <dl className="facts-list">
        <Row ed={ed} label="Последний" view={<ToneLine line={lastInspection(drv)} />} lock="Ставится, когда водитель сдаёт осмотр в боте" />
        <Row
          ed={ed}
          label="Следующий"
          name="next_due_on"
          type="date"
          view={<ToneLine line={inspectionDue({ ...drv, driver_id: drv.car_id ? drv.id : null }, undefined, drv.active ? "нет машины" : "уволен")} />}
        />
      </dl>
      {ed.editing && <p className="muted hint inline-hint">Сдать осмотр нужно до конца выбранного дня. Раньше сегодняшнего перенести нельзя.</p>}
      <InlineError ed={ed} />
      {children}
    </Card>
  );
}
