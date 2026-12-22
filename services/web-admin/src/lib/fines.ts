// Штраф на экране: что платить сейчас и что со скидкой. Чистые функции под тесты.
import type { Fine } from "./types";
import type { Label } from "./labels";
import { dayText, daysFrom } from "./dates";

type Money = Pick<Fine, "amount" | "amount_to_pay" | "discount_until" | "status"> & Partial<Pick<Fine, "discount_days_left">>;

export function fineTitle(f: Pick<Fine, "violation_title" | "article">): string {
  return f.violation_title || f.article || "Нарушение ПДД";
}

export function fineStatus(f: Pick<Fine, "status">): Label {
  return f.status === "paid" ? { text: "оплачен", tone: "ok" } : { text: "не оплачен", tone: "bad" };
}

function hasDiscount(f: Money): boolean {
  return f.amount_to_pay != null && f.amount != null && Number(f.amount_to_pay) < Number(f.amount);
}

function discountExpired(f: Money, now: Date): boolean {
  const left = daysFrom(f.discount_until, now);
  return left != null && left < 0;
}

// Сколько платить сегодня: со скидкой, пока она действует, иначе полная сумма.
export function payNow(f: Money, now: Date = new Date()): string | null {
  if (hasDiscount(f) && !discountExpired(f, now)) return f.amount_to_pay;
  return f.amount ?? f.amount_to_pay;
}

// Полная сумма, которую показываем зачёркнутой рядом со скидочной.
export function fullIfDiscounted(f: Money, now: Date = new Date()): string | null {
  return hasDiscount(f) && !discountExpired(f, now) ? f.amount : null;
}

// Скидка по-человечески. Срок идёт от вручения постановления: пока не вручено,
// предельной даты нет, и выдумывать её нельзя.
export function discountLine(f: Money, now: Date = new Date()): Label | null {
  if (f.status === "paid" || !hasDiscount(f)) return null;
  const left = daysFrom(f.discount_until, now);
  if (left == null) {
    const days = f.discount_days_left;
    return { text: days != null ? `скидка ${days} дн. с вручения` : "скидка с вручения", tone: "muted" };
  }
  if (left < 0) return { text: `скидка истекла ${dayText(f.discount_until, now)}`, tone: "muted" };
  if (left === 0) return { text: "скидка — последний день", tone: "bad" };
  return { text: `скидка до ${dayText(f.discount_until, now)} · ${left} дн.`, tone: left <= 3 ? "warn" : "ok" };
}

export function paidByText(paidBy: string | null): string {
  if (!paidBy) return "";
  if (paidBy === "admin") return "отмечен вручную";
  return `пропал из ${paidBy === "tolom" ? "tolom.kg" : paidBy} — оплачен`;
}

export interface NewFineForm {
  car_id?: string;
  driver_id: string;
  amount: string;
  issued_at: string; // datetime-local
  external_ref: string;
  note: string;
}

// Форма нового ручного штрафа → тело POST /cars/{id}/fines. Пустое не отправляем:
// водитель по умолчанию — кто ездил на машине в тот день (решает сервер), дата — сейчас.
export function buildFineCreate(v: NewFineForm): Record<string, string | number> {
  const amount = v.amount.trim().replace(/\s/g, "").replace(",", ".");
  if (!/^\d+(\.\d{1,2})?$/.test(amount)) throw new Error("Сумма: нужно число, например 1500 или 1500.50");
  const body: Record<string, string | number> = { amount };
  if (v.driver_id) body.driver_id = Number(v.driver_id);
  if (v.issued_at) {
    const d = new Date(v.issued_at);
    if (Number.isNaN(d.getTime())) throw new Error("Дата нарушения указана неверно");
    body.issued_at = d.toISOString();
  }
  if (v.external_ref.trim()) body.external_ref = v.external_ref.trim();
  if (v.note.trim()) body.note = v.note.trim();
  return body;
}
