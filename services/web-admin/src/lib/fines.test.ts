import { describe, expect, it } from "vitest";
import { buildFineCreate, discountLine, fineTitle, fullIfDiscounted, payNow } from "./fines";

const NOW = new Date(2026, 10, 15, 12, 0);
const base = { amount: "1000", amount_to_pay: "300", discount_until: "2026-11-20", status: "unpaid" };

describe("суммы штрафа", () => {
  it("пока скидка действует — платить со скидкой, полную показать зачёркнутой", () => {
    expect(payNow(base, NOW)).toBe("300");
    expect(fullIfDiscounted(base, NOW)).toBe("1000");
    expect(discountLine(base, NOW)).toEqual({ text: "скидка до 20 ноября · 5 дн.", tone: "ok" });
  });

  it("скидка истекла — полная сумма", () => {
    const f = { ...base, discount_until: "2026-11-10" };
    expect(payNow(f, NOW)).toBe("1000");
    expect(fullIfDiscounted(f, NOW)).toBeNull();
    expect(discountLine(f, NOW)?.text).toBe("скидка истекла 10 ноября");
  });

  it("не вручено — скидка есть, но без срока", () => {
    const f = { ...base, discount_until: null };
    expect(payNow(f, NOW)).toBe("300");
    expect(discountLine(f, NOW)?.text).toBe("скидка с вручения");
    expect(discountLine({ ...f, discount_days_left: 30 }, NOW)?.text).toBe("скидка 30 дн. с вручения");
  });

  it("без скидки и у оплаченного строки скидки нет", () => {
    expect(discountLine({ ...base, amount_to_pay: "1000" }, NOW)).toBeNull();
    expect(discountLine({ ...base, status: "paid" }, NOW)).toBeNull();
    expect(payNow({ ...base, amount_to_pay: null }, NOW)).toBe("1000");
  });

  it("название — нарушение, иначе статья", () => {
    expect(fineTitle({ violation_title: null, article: "Ст. 188" })).toBe("Ст. 188");
    expect(fineTitle({ violation_title: null, article: null })).toBe("Нарушение ПДД");
  });
});

describe("новый ручной штраф", () => {
  const empty = { driver_id: "", amount: "", issued_at: "", external_ref: "", note: "" };

  it("берёт только заполненное, сумму приводит к точке", () => {
    expect(buildFineCreate({ ...empty, amount: "1 500,5", external_ref: " ПС-1 ", driver_id: "7" })).toEqual({
      amount: "1500.5",
      driver_id: 7,
      external_ref: "ПС-1",
    });
  });

  it("дата уходит в ISO", () => {
    const body = buildFineCreate({ ...empty, amount: "100", issued_at: "2026-11-15T10:30" });
    expect(new Date(body.issued_at as string).getHours()).toBe(10);
  });

  it("без суммы или с мусором — понятная ошибка", () => {
    expect(() => buildFineCreate(empty)).toThrow("Сумма");
    expect(() => buildFineCreate({ ...empty, amount: "abc" })).toThrow("Сумма");
  });
});
