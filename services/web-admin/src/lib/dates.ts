// Читаемые даты для списков и журналов: «сегодня, 14:30», «вчера, 09:12»,
// «12 ноября, 10:00»; год — только если не текущий.

const TIME = new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" });
const DAY = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "long" });
const DAY_YEAR = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "long", year: "numeric" });

const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();

function parse(iso: string | null): Date | null {
  if (!iso) return null;
  // Голая дата (YYYY-MM-DD) — тот же календарный день в любом поясе браузера.
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function dayText(iso: string | null, now: Date = new Date()): string {
  const d = parse(iso);
  if (!d) return "—";
  const diff = Math.round((startOfDay(now) - startOfDay(d)) / 86_400_000);
  if (diff === 0) return "сегодня";
  if (diff === 1) return "вчера";
  if (diff === -1) return "завтра";
  return (d.getFullYear() === now.getFullYear() ? DAY : DAY_YEAR).format(d).replace(/ г\.$/, "");
}

export function whenText(iso: string | null, now: Date = new Date()): string {
  const d = parse(iso);
  if (!d) return "—";
  return `${dayText(iso, now)}, ${TIME.format(d)}`;
}

// «через 3 дн.» / «2 дн. назад» — для сроков.
export function daysFrom(iso: string | null, now: Date = new Date()): number | null {
  const d = parse(iso);
  if (!d) return null;
  return Math.round((startOfDay(d) - startOfDay(now)) / 86_400_000);
}

export function duration(startIso: string | null, endIso: string | null): string {
  const a = parse(startIso);
  const b = parse(endIso);
  if (!a || !b) return "—";
  const s = Math.max(0, Math.round((b.getTime() - a.getTime()) / 1000));
  if (s < 60) return `${s} с`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} мин${s % 60 ? ` ${s % 60} с` : ""}`;
  return `${Math.floor(m / 60)} ч ${m % 60} мин`;
}
