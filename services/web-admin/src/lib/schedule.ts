// Условия графика оплат водителя: тело PUT /drivers/{id}/schedule.

// Конвенция парка: дедлайн оплаты — 22:00 по Бишкеку.
const DUE_TIME_SUFFIX = "T22:00:00+06:00";
const PARK_TZ = "Asia/Bishkek";

export const PERIODS = [
  { value: "daily", label: "ежедневно" },
  { value: "weekly", label: "еженедельно" },
  { value: "monthly", label: "ежемесячно" },
  { value: "custom", label: "каждые N дней" },
];

// Календарная дата в поясе парка (YYYY-MM-DD). Через UTC нельзя: с 00:00 до
// 06:00 по Бишкеку toISOString() отдал бы вчерашнюю дату, и новый график сразу
// ушёл бы в просрочку.
export function parkDate(d: Date): string {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: PARK_TZ, year: "numeric", month: "2-digit", day: "2-digit" }).format(d);
}

export function scheduleBody(v: { period: string; interval_days: string; amount: string; next_due_date: string }) {
  if (!(Number(v.amount) > 0)) throw new Error("Сумма за период должна быть больше нуля");
  const custom = v.period === "custom";
  if (custom && !(Number(v.interval_days) >= 1)) throw new Error("Интервал — не меньше 1 дня");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(v.next_due_date)) throw new Error("Укажите дату следующего срока");
  return {
    period: v.period,
    interval_days: custom ? Number(v.interval_days) : null,
    amount: v.amount,
    next_due_date: `${v.next_due_date}${DUE_TIME_SUFFIX}`,
  };
}
