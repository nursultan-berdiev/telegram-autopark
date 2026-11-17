import { describe, expect, it } from "vitest";
import { dayStr, expiry, FUEL_TYPES, optionLabel, toInput, toPatch, withEmpty } from "./fields";

describe("toPatch", () => {
  it("пустое стирает поле, текст обрезается", () => {
    expect(toPatch({ vin: "  ", color: " белый " })).toEqual({ vin: null, color: "белый" });
  });
  it("целые и суммы уходят числами/строкой с точкой", () => {
    expect(toPatch({ year: "2019", amount: "1 500,5" }, { year: "number", amount: "decimal" })).toEqual({ year: 2019, amount: "1500.5" });
  });
  it("неверное число — ошибка с подписью поля", () => {
    expect(() => toPatch({ year: "19a" }, { year: "number" }, { year: "Год выпуска" })).toThrow("Год выпуска");
    expect(() => toPatch({ amount: "1.234" }, { amount: "decimal" })).toThrow();
  });
});

describe("даты и сроки", () => {
  it("dayStr", () => {
    expect(dayStr("2026-03-01")).toBe("01.03.2026");
    expect(dayStr(null)).toBe("");
  });
  it("expiry: истёк, скоро, в порядке", () => {
    const now = new Date(2026, 10, 17);
    expect(expiry("2026-11-01", now)?.tone).toBe("bad");
    expect(expiry("2026-12-01", now)).toEqual({ text: "до 01.12.2026 · осталось 14 дн.", tone: "warn" });
    expect(expiry("2027-06-01", now)?.tone).toBe("ok");
    expect(expiry(null, now)).toBeNull();
  });
});

describe("списки", () => {
  it("подпись по значению и пустая строка", () => {
    expect(optionLabel(FUEL_TYPES, "gas_methane")).toBe("газ (метан)");
    expect(optionLabel(FUEL_TYPES, null)).toBe("");
    expect(withEmpty(FUEL_TYPES)[0]).toEqual({ value: "", label: "не указано" });
    expect(toInput(null)).toBe("");
    expect(toInput(2019)).toBe("2019");
  });
});
