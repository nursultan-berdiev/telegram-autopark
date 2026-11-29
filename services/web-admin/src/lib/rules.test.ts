import { describe, expect, it } from "vitest";
import { buildParams, paramsText, paramsToForm } from "./rules";
import { argsToText, minutesToSeconds, parseArgs } from "./periodic";

describe("правила: params", () => {
  it("подставляет дефолты сервера", () => {
    expect(paramsToForm("fines_count", {})).toEqual({ count: "3", window_days: "" });
  });
  it("собирает числа и пропускает необязательное пустое", () => {
    expect(buildParams("fines_count", { count: "2", window_days: "" })).toEqual({ count: 2 });
    expect(buildParams("overdue_payment", { min_days: "3", min_debt: "500,5" })).toEqual({ min_days: 3, min_debt: 500.5 });
  });
  it("отвергает плохой ввод", () => {
    expect(() => buildParams("fines_count", { count: "0", window_days: "" })).toThrow();
    expect(() => buildParams("fines_count", { count: "1.5", window_days: "" })).toThrow();
    expect(() => buildParams("maintenance_km", { grace_km: "-1" })).toThrow();
    expect(() => buildParams("overdue_payment", { min_days: "", min_debt: "0" })).toThrow();
  });
  it("описывает словами", () => {
    expect(paramsText({ type: "fines_count", params: { count: 5, window_days: 30 } })).toBe("от 5 неоплаченных за 30 дн.");
    expect(paramsText({ type: "overdue_payment", params: {} })).toBe("просрочка от 1 дн.");
  });
});

describe("расписания: args и период", () => {
  it("пусто → null, объект разбирается", () => {
    expect(parseArgs("  ")).toBeNull();
    expect(parseArgs('{"a":1}')).toEqual({ a: 1 });
  });
  it("не объект или битый JSON — ошибка", () => {
    expect(() => parseArgs("{a")).toThrow();
    expect(() => parseArgs("[1]")).toThrow();
    expect(() => parseArgs("5")).toThrow();
  });
  it("args в текст и обратно", () => {
    expect(argsToText(null)).toBe("");
    expect(argsToText({ a: 1 })).toBe('{"a":1}');
  });
  it("минуты → секунды", () => {
    expect(minutesToSeconds("15")).toBe(900);
    expect(() => minutesToSeconds("0")).toThrow();
    expect(() => minutesToSeconds("1.5")).toThrow();
  });
});
