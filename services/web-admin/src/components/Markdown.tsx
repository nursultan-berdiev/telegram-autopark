import type { ReactNode } from "react";
import { parseMarkdown, type Block, type Inline, type ListItem } from "../lib/markdown";

function inline(nodes: Inline[]): ReactNode[] {
  return nodes.map((n, i) => {
    switch (n.t) {
      case "text":
        return n.v;
      case "br":
        return <br key={i} />;
      case "b":
        return <strong key={i}>{inline(n.c)}</strong>;
      case "i":
        return <em key={i}>{inline(n.c)}</em>;
      case "code":
        return <code key={i}>{n.v}</code>;
      case "a":
        return (
          <a key={i} href={n.href} target="_blank" rel="noopener noreferrer">
            {inline(n.c)}
          </a>
        );
    }
  });
}

function items(list: ListItem[]) {
  return list.map((it, i) => (
    <li key={i} className={it.level ? `md-l${it.level}` : undefined}>
      {inline(it.c)}
    </li>
  ));
}

function block(b: Block, i: number): ReactNode {
  switch (b.t) {
    case "p":
      return <p key={i}>{inline(b.c)}</p>;
    case "h":
      return (
        <div key={i} className={`md-h md-h${Math.min(b.level, 3)}`} role="heading" aria-level={b.level}>
          {inline(b.c)}
        </div>
      );
    case "ul":
      return <ul key={i}>{items(b.items)}</ul>;
    case "ol":
      return (
        <ol key={i} start={b.start}>
          {items(b.items)}
        </ol>
      );
    case "code":
      return (
        <pre key={i}>
          <code>{b.v}</code>
        </pre>
      );
    case "quote":
      return <blockquote key={i}>{inline(b.c)}</blockquote>;
    case "hr":
      return <hr key={i} />;
    case "table":
      return (
        <div key={i} className="md-table">
          <table>
            <thead>
              <tr>
                {b.head.map((c, n) => (
                  <th key={n} style={b.align[n] ? { textAlign: b.align[n]! } : undefined}>
                    {inline(c)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {b.rows.map((row, r) => (
                <tr key={r}>
                  {row.map((c, n) => (
                    <td key={n} style={b.align[n] ? { textAlign: b.align[n]! } : undefined}>
                      {inline(c)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
  }
}

export default function Markdown({ text }: { text: string }) {
  return <div className="md">{parseMarkdown(text).map(block)}</div>;
}
