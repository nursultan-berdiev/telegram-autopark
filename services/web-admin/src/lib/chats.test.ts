import { describe, expect, it } from "vitest";
import { HISTORY_LIMIT, historyOf, newChat, parseStore, titleFrom, updateChat, type ChatMsg } from "./chats";

const msg = (role: ChatMsg["role"], text: string, failed?: boolean): ChatMsg => ({
  id: text,
  role,
  text,
  at: "2026-11-14T10:00:00Z",
  failed,
});

describe("чаты ассистента", () => {
  it("в историю модели идут только удачные вопросы и ответы, не больше предела", () => {
    const msgs = [msg("user", "q1"), msg("assistant", "a1"), msg("user", "q2", true), msg("error", "сбой")];
    expect(historyOf(msgs)).toEqual([
      { role: "user", text: "q1" },
      { role: "assistant", text: "a1" },
    ]);
    const long = Array.from({ length: 30 }, (_, n) => msg(n % 2 ? "assistant" : "user", `m${n}`));
    const h = historyOf(long);
    expect(h).toHaveLength(HISTORY_LIMIT);
    expect(h[h.length - 1].text).toBe("m29");
  });

  it("название чата — из первого вопроса, длинное обрезается", () => {
    expect(titleFrom("  Кто\nне оплатил?  ")).toBe("Кто не оплатил?");
    const t = titleFrom("а".repeat(100));
    expect(t.length).toBe(48);
    expect(t.endsWith("…")).toBe(true);
  });

  it("битое хранилище не роняет админку", () => {
    expect(parseStore("{не json")).toEqual({ chats: [], activeId: null });
    expect(parseStore(JSON.stringify({ chats: [{ id: 1 }], activeId: "x" }))).toEqual({ chats: [], activeId: null });
  });

  it("активный чат восстанавливается, неизвестный — первый из списка", () => {
    const a = { ...newChat(), id: "a", messages: [msg("user", "q")] };
    const b = { ...newChat(), id: "b", messages: [msg("user", "q")] };
    expect(parseStore(JSON.stringify({ chats: [a, b], activeId: "b" })).activeId).toBe("b");
    expect(parseStore(JSON.stringify({ chats: [a, b], activeId: "z" })).activeId).toBe("a");
  });

  it("изменённый чат поднимается наверх", () => {
    const a = { ...newChat(), id: "a" };
    const b = { ...newChat(), id: "b" };
    const s = updateChat({ chats: [a, b], activeId: "a" }, "b", (c) => ({ ...c, title: "B" }));
    expect(s.chats.map((c) => c.id)).toEqual(["b", "a"]);
    expect(s.chats[0].title).toBe("B");
  });
});
