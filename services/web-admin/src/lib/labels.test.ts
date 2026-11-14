import { describe, expect, it } from "vitest";
import { auditAction, auditResult, outboundState, runState, taskTitle } from "./labels";

describe("подписи журналов", () => {
  it("действие аудита по шаблону маршрута, незнакомое — как есть", () => {
    expect(auditAction("POST", "/cars/{car_id}/commands")).toBe("Команда двигателю");
    expect(auditAction("GET", "/x/{id}")).toBe("GET /x/{id}");
  });

  it("результат по коду ответа", () => {
    expect(auditResult(201).tone).toBe("ok");
    expect(auditResult(403)).toEqual({ text: "отказ · 403", tone: "warn" });
    expect(auditResult(502).tone).toBe("bad");
  });

  it("состояние отправки и прогона", () => {
    expect(outboundState({ sent_at: "x", failed_at: null, cancelled_at: null }).text).toBe("доставлено");
    expect(outboundState({ sent_at: null, failed_at: null, cancelled_at: null }).text).toBe("в очереди");
    expect(runState({ status: "ok", finished_at: null }).text).toBe("идёт");
    expect(runState({ status: "failed", finished_at: "x" }).tone).toBe("bad");
  });

  it("название задачи из каталога, иначе короткое имя", () => {
    expect(taskTitle("app.tasks.ping.ping", { "app.tasks.ping.ping": "Пробник" })).toBe("Пробник");
    expect(taskTitle("app.tasks.x.run_it", null)).toBe("run_it");
  });
});
