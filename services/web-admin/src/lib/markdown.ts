// Небольшой разбор Markdown для ответов ассистента: абзацы, заголовки, списки,
// таблицы, код, жирный/курсив, ссылки. Результат — дерево, которое рисует
// components/Markdown.tsx обычными React-элементами (никакого innerHTML:
// любой HTML в ответе остаётся текстом).

export type Inline =
  | { t: "text"; v: string }
  | { t: "b"; c: Inline[] }
  | { t: "i"; c: Inline[] }
  | { t: "code"; v: string }
  | { t: "a"; href: string; c: Inline[] }
  | { t: "br" };

export interface ListItem {
  level: number; // 0 — верхний уровень, 1+ — вложенные (по отступу)
  c: Inline[];
}

export type Align = "left" | "center" | "right" | null;

export type Block =
  | { t: "p"; c: Inline[] }
  | { t: "h"; level: number; c: Inline[] }
  | { t: "ul"; items: ListItem[] }
  | { t: "ol"; start: number; items: ListItem[] }
  | { t: "code"; v: string }
  | { t: "quote"; c: Inline[] }
  | { t: "table"; align: Align[]; head: Inline[][]; rows: Inline[][][] }
  | { t: "hr" };

const INLINE = new RegExp(
  [
    "(`[^`\\n]+`)", // 1 код
    "(\\*\\*[^\\n]+?\\*\\*|__[^_\\n]+?__)", // 2 жирный
    "(\\[[^\\]\\n]+\\]\\((https?:\\/\\/[^)\\s]+)\\))", // 3 ссылка [текст](url), 4 — url
    "(https?:\\/\\/[^\\s<>()]*[^\\s<>().,;:!?»\"'])", // 5 голый адрес без хвостовой пунктуации
    "(\\*[^*\\s](?:[^*\\n]*?[^*\\s])?\\*)", // 6 курсив *…*
    "((?<![\\p{L}\\p{N}_])_[^_\\s](?:[^_\\n]*?[^_\\s])?_(?![\\p{L}\\p{N}_]))", // 7 курсив _…_, но не file_id
  ].join("|"),
  "gu",
);

export function parseInline(src: string): Inline[] {
  const out: Inline[] = [];
  const push = (v: string) => {
    if (!v) return;
    const last = out[out.length - 1];
    if (last?.t === "text") last.v += v;
    else out.push({ t: "text", v });
  };
  let pos = 0;
  for (const m of src.matchAll(INLINE)) {
    const i = m.index ?? 0;
    push(src.slice(pos, i));
    pos = i + m[0].length;
    if (m[1]) out.push({ t: "code", v: m[1].slice(1, -1) });
    else if (m[2]) out.push({ t: "b", c: parseInline(m[2].slice(2, -2)) });
    else if (m[3]) {
      const label = m[3].slice(1, m[3].indexOf("]("));
      out.push({ t: "a", href: m[4], c: parseInline(label) });
    } else if (m[5]) out.push({ t: "a", href: m[5], c: [{ t: "text", v: m[5] }] });
    else if (m[6]) out.push({ t: "i", c: parseInline(m[6].slice(1, -1)) });
    else if (m[7]) out.push({ t: "i", c: parseInline(m[7].slice(1, -1)) });
  }
  push(src.slice(pos));
  return out;
}

// Строки абзаца — через перенос строки, как написал ассистент.
function inlineLines(lines: string[]): Inline[] {
  const out: Inline[] = [];
  lines.forEach((l, n) => {
    if (n) out.push({ t: "br" });
    out.push(...parseInline(l.trim()));
  });
  return out;
}

const FENCE = /^\s*(```|~~~)/;
const HEADING = /^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/;
const HR = /^\s{0,3}([-*_])(\s*\1){2,}\s*$/;
const UL = /^(\s*)[-*•+]\s+(.*)$/;
const OL = /^(\s*)(\d{1,9})[.)]\s+(.*)$/;
const QUOTE = /^\s{0,3}>\s?(.*)$/;
const TABLE_SEP = /^\s*\|?\s*:?-{1,}:?\s*(\|\s*:?-{1,}:?\s*)+\|?\s*$|^\s*\|\s*:?-{1,}:?\s*\|\s*$/;

function cells(line: string): string[] {
  let s = line.trim();
  if (s.startsWith("|")) s = s.slice(1);
  if (s.endsWith("|") && !s.endsWith("\\|")) s = s.slice(0, -1);
  return s.split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, "|"));
}

function alignOf(cell: string): Align {
  const l = cell.startsWith(":");
  const r = cell.endsWith(":");
  return l && r ? "center" : r ? "right" : l ? "left" : null;
}

const level = (indent: string) => Math.min(3, Math.floor(indent.replace(/\t/g, "  ").length / 2));

export function parseMarkdown(src: string): Block[] {
  const lines = src.replace(/\r\n?/g, "\n").split("\n");
  const blocks: Block[] = [];
  let para: string[] = [];
  const flush = () => {
    if (para.length) blocks.push({ t: "p", c: inlineLines(para) });
    para = [];
  };
  // Списки, разорванные пустой строкой («1. …\n\n2. …»), склеиваем обратно.
  const addItem = (kind: "ul" | "ol", item: ListItem, start: number) => {
    const last = blocks[blocks.length - 1];
    if (last && last.t === kind && !para.length) last.items.push(item);
    else {
      flush();
      blocks.push(kind === "ul" ? { t: "ul", items: [item] } : { t: "ol", start, items: [item] });
    }
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (!line.trim()) {
      flush();
      continue;
    }
    if (FENCE.test(line)) {
      flush();
      const fence = line.trim().slice(0, 3);
      const body: string[] = [];
      while (++i < lines.length && !lines[i].trim().startsWith(fence)) body.push(lines[i]);
      blocks.push({ t: "code", v: body.join("\n") });
      continue;
    }
    if (line.includes("|") && i + 1 < lines.length && TABLE_SEP.test(lines[i + 1])) {
      flush();
      const head = cells(line);
      const align = cells(lines[i + 1]).map(alignOf);
      const rows: Inline[][][] = [];
      i += 1;
      while (i + 1 < lines.length && lines[i + 1].includes("|") && lines[i + 1].trim()) {
        const row = cells(lines[++i]);
        rows.push(head.map((_, n) => parseInline(row[n] ?? "")));
      }
      blocks.push({ t: "table", align: head.map((_, n) => align[n] ?? null), head: head.map(parseInline), rows });
      continue;
    }
    const h = HEADING.exec(line);
    if (h) {
      flush();
      blocks.push({ t: "h", level: h[1].length, c: parseInline(h[2]) });
      continue;
    }
    if (HR.test(line)) {
      flush();
      blocks.push({ t: "hr" });
      continue;
    }
    const ul = UL.exec(line);
    if (ul) {
      addItem("ul", { level: level(ul[1]), c: parseInline(ul[2]) }, 1);
      continue;
    }
    const ol = OL.exec(line);
    if (ol) {
      addItem("ol", { level: level(ol[1]), c: parseInline(ol[3]) }, Number(ol[2]));
      continue;
    }
    const q = QUOTE.exec(line);
    if (q) {
      flush();
      const last = blocks[blocks.length - 1];
      if (last?.t === "quote" && lines[i - 1]?.trim()) last.c.push({ t: "br" }, ...parseInline(q[1]));
      else blocks.push({ t: "quote", c: parseInline(q[1]) });
      continue;
    }
    // Строка с отступом сразу под пунктом списка — продолжение этого пункта.
    const last = blocks[blocks.length - 1];
    if (!para.length && /^\s+\S/.test(line) && (last?.t === "ul" || last?.t === "ol") && lines[i - 1]?.trim()) {
      last.items[last.items.length - 1].c.push({ t: "br" }, ...parseInline(line.trim()));
      continue;
    }
    para.push(line);
  }
  flush();
  return blocks;
}

// Ответ одной строкой без разметки — для превью в списке чатов.
export function plainText(src: string): string {
  const flat = (nodes: Inline[]): string =>
    nodes.map((n) => (n.t === "text" || n.t === "code" ? n.v : n.t === "br" ? " " : flat(n.c))).join("");
  const parts = parseMarkdown(src).map((b) => {
    switch (b.t) {
      case "p":
      case "h":
      case "quote":
        return flat(b.c);
      case "ul":
      case "ol":
        return b.items.map((i) => flat(i.c)).join("; ");
      case "table":
        return [b.head, ...b.rows].map((r) => r.map(flat).join(" · ")).join("; ");
      case "code":
        return b.v;
      case "hr":
        return "";
    }
  });
  return parts.filter(Boolean).join(" ").replace(/\s+/g, " ").trim();
}
