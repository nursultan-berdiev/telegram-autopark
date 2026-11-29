import type { PeriodicTask } from "./types";

export function scheduleText(t: PeriodicTask): string {
  if (t.crontab) return `crontab: ${t.crontab}`;
  const s = t.interval_seconds;
  if (s == null) return "—";
  if (s % 3600 === 0) return `каждые ${s / 3600} ч`;
  if (s % 60 === 0) return `каждые ${s / 60} мин`;
  return `каждые ${s} с`;
}

// args расписания: JSON-объект в textarea. Пусто → null; не объект → ошибка до отправки.
export function parseArgs(text: string): Record<string, unknown> | null {
  const t = text.trim();
  if (!t) return null;
  let v: unknown;
  try {
    v = JSON.parse(t);
  } catch {
    throw new Error("args: невалидный JSON");
  }
  if (v === null || typeof v !== "object" || Array.isArray(v)) throw new Error("args: нужен JSON-объект, например {\"key\": 1}");
  return v as Record<string, unknown>;
}

export function argsToText(args: Record<string, unknown> | null): string {
  return args && Object.keys(args).length ? JSON.stringify(args) : "";
}

// Интервал в минутах (целое ≥ 1) → секунды для API.
export function minutesToSeconds(text: string): number {
  const m = Number(text.trim());
  if (!/^\d+$/.test(text.trim()) || m < 1) throw new Error("период — целое число минут");
  return m * 60;
}
