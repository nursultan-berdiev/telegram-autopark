import { describe, expect, it } from "vitest";
import { parseInline, parseMarkdown, plainText } from "./markdown";

describe("разбор ответа ассистента", () => {
  it("строки абзаца разделяются переносом, пустая строка — новый абзац", () => {
    expect(parseMarkdown("раз\nдва\n\nтри")).toEqual([
      { t: "p", c: [{ t: "text", v: "раз" }, { t: "br" }, { t: "text", v: "два" }] },
      { t: "p", c: [{ t: "text", v: "три" }] },
    ]);
  });

  it("жирный, код, ссылка; подчёркивания внутри слов — не курсив", () => {
    expect(parseInline("**Бакыт** должен `1 500` сом, file_id_x")).toEqual([
      { t: "b", c: [{ t: "text", v: "Бакыт" }] },
      { t: "text", v: " должен " },
      { t: "code", v: "1 500" },
      { t: "text", v: " сом, file_id_x" },
    ]);
    expect(parseInline("см. [карту](https://example.kg/map).")).toEqual([
      { t: "text", v: "см. " },
      { t: "a", href: "https://example.kg/map", c: [{ t: "text", v: "карту" }] },
      { t: "text", v: "." },
    ]);
  });

  it("javascript:-ссылки не становятся ссылками", () => {
    const out = parseInline("[жми](javascript:alert(1))");
    expect(out.some((n) => n.t === "a")).toBe(false);
  });

  it("HTML остаётся текстом", () => {
    expect(parseMarkdown("<b>x</b>")).toEqual([{ t: "p", c: [{ t: "text", v: "<b>x</b>" }] }]);
  });

  it("списки: маркеры, нумерация с пустыми строками между пунктами, вложенность", () => {
    const blocks = parseMarkdown("Должники:\n- Бакыт\n  - 1 500 сом\n• Нурлан\n\n1. первый\n\n2. второй");
    expect(blocks.map((b) => b.t)).toEqual(["p", "ul", "ol"]);
    const ul = blocks[1] as Extract<(typeof blocks)[number], { t: "ul" }>;
    expect(ul.items.map((i) => i.level)).toEqual([0, 1, 0]);
    const ol = blocks[2] as Extract<(typeof blocks)[number], { t: "ol" }>;
    expect(ol.start).toBe(1);
    expect(ol.items).toHaveLength(2);
  });

  it("таблица с выравниванием и неполными строками", () => {
    const [table] = parseMarkdown("| Машина | Долг |\n|:--|--:|\n| 01KG456ABC | 1 500 |\n| 01KG789BCD |");
    expect(table).toMatchObject({
      t: "table",
      align: ["left", "right"],
      head: [[{ t: "text", v: "Машина" }], [{ t: "text", v: "Долг" }]],
    });
    if (table.t !== "table") throw new Error("ожидалась таблица");
    expect(table.rows).toHaveLength(2);
    expect(table.rows[1][1]).toEqual([]);
  });

  it("блок кода и заголовок", () => {
    expect(parseMarkdown("## Итог\n```\na | b\n```")).toEqual([
      { t: "h", level: 2, c: [{ t: "text", v: "Итог" }] },
      { t: "code", v: "a | b" },
    ]);
  });

  it("превью без разметки", () => {
    expect(plainText("**В парке 6 машин.** Долги:\n| Водитель | Долг |\n|---|---|\n| EVO | 43 200 |")).toBe(
      "В парке 6 машин. Долги: Водитель · Долг; EVO · 43 200",
    );
  });
});
