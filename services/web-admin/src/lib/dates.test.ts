import { describe, expect, it } from "vitest";
import { dayText, daysFrom, duration, whenText } from "./dates";

const NOW = new Date(2026, 10, 15, 12, 0); // 15 ноября 2026, 12:00 по часам браузера

describe("читаемые даты", () => {
  it("сегодня, вчера, завтра и дата без года в текущем году", () => {
    expect(whenText(new Date(2026, 10, 15, 9, 5).toISOString(), NOW)).toBe("сегодня, 09:05");
    expect(dayText(new Date(2026, 10, 14, 23, 0).toISOString(), NOW)).toBe("вчера");
    expect(dayText("2026-11-16", NOW)).toBe("завтра");
    expect(dayText("2026-11-02", NOW)).toBe("2 ноября");
    expect(dayText("2025-12-31", NOW)).toBe("31 декабря 2025");
    expect(whenText(null, NOW)).toBe("—");
  });

  it("дни до срока по календарю", () => {
    expect(daysFrom("2026-11-20", NOW)).toBe(5);
    expect(daysFrom("2026-11-15", NOW)).toBe(0);
    expect(daysFrom("2026-11-10", NOW)).toBe(-5);
  });

  it("длительность прогона", () => {
    expect(duration("2026-11-15T10:00:00Z", "2026-11-15T10:00:07Z")).toBe("7 с");
    expect(duration("2026-11-15T10:00:00Z", "2026-11-15T10:02:05Z")).toBe("2 мин 5 с");
    expect(duration("2026-11-15T10:00:00Z", null)).toBe("—");
  });
});
