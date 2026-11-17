// Общее для правки на месте: значения полей в строки для формы и обратно в тело PATCH.

export type Kind = "text" | "date" | "number" | "decimal";

// Значение из API → строка для поля ввода (null → "").
export function toInput(v: unknown): string {
  return v == null ? "" : String(v);
}

// Изменённые поля формы → тело PATCH: пустая строка стирает поле (null),
// числа уходят числами. Неверное число — ошибка с подписью поля.
export function toPatch(
  changed: Record<string, string>,
  kinds: Record<string, Kind> = {},
  labels: Record<string, string> = {},
): Record<string, string | number | null> {
  const out: Record<string, string | number | null> = {};
  for (const [key, raw] of Object.entries(changed)) {
    const v = raw.trim();
    const kind = kinds[key] ?? "text";
    if (!v) {
      out[key] = null;
    } else if (kind === "number") {
      if (!/^\d+$/.test(v)) throw new Error(`${labels[key] ?? key}: нужно целое число`);
      out[key] = Number(v);
    } else if (kind === "decimal") {
      const norm = v.replace(/\s/g, "").replace(",", ".");
      if (!/^\d+(\.\d{1,2})?$/.test(norm)) throw new Error(`${labels[key] ?? key}: нужна сумма, например 1500 или 1500.50`);
      out[key] = norm;
    } else {
      out[key] = v;
    }
  }
  return out;
}

const DAY = new Intl.DateTimeFormat("ru-RU", { day: "2-digit", month: "2-digit", year: "numeric" });

// «2026-03-01» → «01.03.2026»; пусто → "".
export function dayStr(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  return Number.isNaN(d.getTime()) ? "" : DAY.format(d);
}

// Срок документа: истёк, скоро (30 дней) или в порядке.
export function expiry(iso: string | null | undefined, now: Date = new Date()): { text: string; tone: "ok" | "warn" | "bad" } | null {
  if (!iso) return null;
  const d = new Date(`${iso.slice(0, 10)}T00:00:00`);
  if (Number.isNaN(d.getTime())) return null;
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const days = Math.round((d.getTime() - today.getTime()) / 86_400_000);
  if (days < 0) return { text: `истёк ${dayStr(iso)}`, tone: "bad" };
  if (days <= 30) return { text: `до ${dayStr(iso)} · осталось ${days} дн.`, tone: "warn" };
  return { text: `до ${dayStr(iso)}`, tone: "ok" };
}

export const FUEL_TYPES = [
  { value: "petrol", label: "бензин" },
  { value: "gas_propane", label: "газ (пропан)" },
  { value: "gas_methane", label: "газ (метан)" },
  { value: "petrol_gas", label: "бензин + газ" },
  { value: "diesel", label: "дизель" },
  { value: "hybrid", label: "гибрид" },
  { value: "electric", label: "электро" },
];

export const TRANSMISSIONS = [
  { value: "automatic", label: "автомат" },
  { value: "manual", label: "механика" },
  { value: "robot", label: "робот" },
  { value: "cvt", label: "вариатор" },
];

// Для select: первая строка — «не указано» (стереть значение).
export function withEmpty(options: { value: string; label: string }[]): { value: string; label: string }[] {
  return [{ value: "", label: "не указано" }, ...options];
}

export function optionLabel(options: { value: string; label: string }[], value: string | null | undefined): string {
  if (!value) return "";
  return options.find((o) => o.value === value)?.label ?? value;
}
