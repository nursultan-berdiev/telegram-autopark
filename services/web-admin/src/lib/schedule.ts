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

export function addDays(ymd: string, n: number): string {
  const d = new Date(`${ymd}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

// Воскресенье — выходной: срок, поставленный на него, сервер считает понедельником.
export function workingDay(ymd: string): string {
  return new Date(`${ymd}T00:00:00Z`).getUTCDay() === 0 ? addDays(ymd, 1) : ymd;
}

// «18.12, 19.12, 21.12»; длинный список — первые дни и сколько всего.
export function debtDays(dates: string[]): string {
  const short = (d: string) => `${d.slice(8, 10)}.${d.slice(5, 7)}`;
  if (dates.length <= 6) return dates.map(short).join(", ");
  return `${dates.slice(0, 5).map(short).join(", ")}… всего ${dates.length}`;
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
