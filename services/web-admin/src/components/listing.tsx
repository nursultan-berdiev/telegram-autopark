// Общие детали списков (штрафы, отчёты, журналы): переключатель, поиск,
// пустое состояние, цветной статус и таблица, которая на телефоне становится
// карточками.
import type { ReactNode } from "react";
import type { Label } from "../lib/labels";

export interface SegOption<T extends string> {
  key: T;
  label: string;
  count?: number;
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: readonly SegOption<T>[];
  onChange: (v: T) => void;
  label: string;
}) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map((o) => (
        <button
          key={o.key}
          type="button"
          aria-pressed={value === o.key}
          className={value === o.key ? "active" : ""}
          onClick={() => onChange(o.key)}
        >
          {o.label}
          {o.count != null && <span className="seg-count">{o.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function SearchField({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder: string }) {
  return (
    <label className="search-field">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
        <circle cx="11" cy="11" r="7" />
        <path d="M20 20l-3.5-3.5" />
      </svg>
      <input type="search" value={value} placeholder={placeholder} aria-label={placeholder} onChange={(e) => onChange(e.target.value)} />
      {value && (
        <button type="button" className="search-clear" aria-label="Очистить поиск" onClick={() => onChange("")}>
          ×
        </button>
      )}
    </label>
  );
}

export function SelectField<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: readonly { key: T; label: string }[];
  onChange: (v: T) => void;
  label: string;
}) {
  return (
    <select className="select-field" value={value} aria-label={label} onChange={(e) => onChange(e.target.value as T)}>
      {options.map((o) => (
        <option key={o.key} value={o.key}>
          {o.label}
        </option>
      ))}
    </select>
  );
}

export function FilterBar({ children }: { children: ReactNode }) {
  return <div className="filter-bar">{children}</div>;
}

export function EmptyState({ title, text, icon = "○" }: { title: string; text?: string; icon?: string }) {
  return (
    <div className="empty-state">
      <div className="empty-icon" aria-hidden="true">
        {icon}
      </div>
      <div className="empty-title">{title}</div>
      {text && <div className="muted">{text}</div>}
    </div>
  );
}

export function ToneChip({ label }: { label: Label }) {
  return <span className={`chip ${label.tone}`}>{label.text}</span>;
}

export interface Col<T> {
  key: string;
  label: string;
  render: (row: T) => ReactNode;
  align?: "right";
  // Главная колонка — заголовок карточки на телефоне (без подписи).
  primary?: boolean;
  className?: string;
}

export function DataTable<T>({
  rows,
  cols,
  rowKey,
  rowClass,
  foot,
}: {
  rows: T[];
  cols: Col<T>[];
  rowKey: (row: T) => string | number;
  rowClass?: (row: T) => string | undefined;
  foot?: ReactNode;
}) {
  return (
    <div className="dt-wrap">
      <table className="dt">
        <thead>
          <tr>
            {cols.map((c) => (
              <th key={c.key} className={c.align === "right" ? "num" : undefined}>
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={rowKey(r)} className={rowClass?.(r)}>
              {cols.map((c) => (
                <td
                  key={c.key}
                  data-label={c.primary ? undefined : c.label}
                  className={[c.align === "right" ? "num" : "", c.primary ? "dt-primary" : "", c.className ?? ""].join(" ").trim() || undefined}
                >
                  {c.render(r)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
        {foot && <tfoot>{foot}</tfoot>}
      </table>
    </div>
  );
}

// Совпадение строки поиска с любым из полей, без учёта регистра и пробелов.
export function matches(query: string, ...fields: (string | number | null | undefined)[]): boolean {
  const q = query.toLowerCase().replace(/\s+/g, "");
  if (!q) return true;
  return fields.some((f) => f != null && String(f).toLowerCase().replace(/\s+/g, "").includes(q));
}
