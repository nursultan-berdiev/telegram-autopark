import { describe, expect, it } from "vitest";
import { addDays, debtDays, parkDate, scheduleBody, workingDay } from "./schedule";

describe("scheduleBody", () => {
  it("срок — 22:00 по Бишкеку, интервал только у «каждые N дней»", () => {
    expect(scheduleBody({ period: "daily", interval_days: "7", amount: "1800", next_due_date: "2026-11-20" })).toEqual({
      period: "daily",
      interval_days: null,
      amount: "1800",
      next_due_date: "2026-11-20T22:00:00+06:00",
    });
    expect(scheduleBody({ period: "custom", interval_days: "3", amount: "5000", next_due_date: "2026-11-20" }).interval_days).toBe(3);
  });
  it("проверки до отправки", () => {
    expect(() => scheduleBody({ period: "daily", interval_days: "", amount: "0", next_due_date: "2026-11-20" })).toThrow("больше нуля");
    expect(() => scheduleBody({ period: "custom", interval_days: "0", amount: "10", next_due_date: "2026-11-20" })).toThrow("Интервал");
    expect(() => scheduleBody({ period: "daily", interval_days: "", amount: "10", next_due_date: "" })).toThrow("дату");
  });
  it("parkDate — дата в поясе парка, а не UTC", () => {
    // 20:30 UTC 19.11 = 02:30 по Бишкеку уже 20.11
    expect(parkDate(new Date("2026-11-19T20:30:00Z"))).toBe("2026-11-20");
  });
  it("срок на воскресенье уезжает на понедельник, счёт дней — через границу месяца", () => {
    expect(workingDay("2026-12-27")).toBe("2026-12-28");
    expect(workingDay("2026-12-26")).toBe("2026-12-26");
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
  });
  it("за какие дни долг: длинный список сворачивается", () => {
    expect(debtDays(["2026-12-18", "2026-12-21"])).toBe("18.12, 21.12");
    expect(debtDays(Array.from({ length: 9 }, (_, i) => `2026-12-0${i + 1}`))).toBe("01.12, 02.12, 03.12, 04.12, 05.12… всего 9");
  });
});
