// Правка на месте: карандаш в шапке блока — и поля этого же блока становятся
// редактируемыми; галочка сохраняет, крестик (или Esc) отменяет.
import { useState, type ReactNode } from "react";
import { Icon, IconButton } from "./icons";

export interface Inline {
  editing: boolean;
  busy: boolean;
  err: string | null;
  start: () => void;
  cancel: () => void;
  submit: () => void;
  value: (key: string) => string;
  set: (key: string, v: string) => void;
}

export function useInline(initial: Record<string, string>, save: (changed: Record<string, string>) => Promise<unknown>): Inline {
  const [editing, setEditing] = useState(false);
  const [values, setValues] = useState<Record<string, string>>(initial);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const submit = async () => {
    const changed = Object.fromEntries(Object.entries(values).filter(([k, v]) => v !== initial[k]));
    if (!Object.keys(changed).length) {
      setEditing(false);
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      await save(changed);
      setEditing(false);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  return {
    editing,
    busy,
    err,
    start: () => {
      setValues(initial);
      setErr(null);
      setEditing(true);
    },
    cancel: () => {
      setEditing(false);
      setErr(null);
    },
    submit: () => void submit(),
    value: (key) => values[key] ?? "",
    set: (key, v) => setValues((s) => ({ ...s, [key]: v })),
  };
}

// Карандаш в обычном виде; галочка и крестик — в режиме правки.
export function EditTools({ ed, can = true, label = "Редактировать" }: { ed: Inline; can?: boolean; label?: string }) {
  if (!can) return null;
  if (!ed.editing) return <IconButton icon="edit" label={label} onClick={ed.start} />;
  return (
    <span className="edit-tools">
      <IconButton icon="check" label="Сохранить (Enter)" tone="primary" onClick={ed.submit} disabled={ed.busy} />
      <IconButton icon="close" label="Отменить (Esc)" onClick={ed.cancel} disabled={ed.busy} />
    </span>
  );
}

type FieldType = "text" | "decimal" | "number" | "date" | "datetime-local" | "textarea" | "select";

// Значение в обычном виде, поле ввода — в режиме правки. Enter сохраняет, Esc отменяет.
export function Field({
  ed,
  name,
  view,
  type = "text",
  options,
  placeholder,
  autoFocus,
  className,
}: {
  ed: Inline;
  name: string;
  view: ReactNode;
  type?: FieldType;
  options?: { value: string; label: string }[];
  placeholder?: string;
  autoFocus?: boolean;
  className?: string;
}) {
  if (!ed.editing) return <>{view}</>;
  const keys = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") ed.cancel();
    if (e.key === "Enter" && type !== "textarea") {
      e.preventDefault();
      ed.submit();
    }
  };
  const common = {
    className: `inline-input${className ? ` ${className}` : ""}`,
    value: ed.value(name),
    onKeyDown: keys,
    autoFocus,
    disabled: ed.busy,
    "aria-label": placeholder ?? name,
  };
  if (type === "select") {
    return (
      <select {...common} onChange={(e) => ed.set(name, e.target.value)}>
        {options?.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    );
  }
  if (type === "textarea") {
    return <textarea {...common} rows={2} placeholder={placeholder} onChange={(e) => ed.set(name, e.target.value)} />;
  }
  return (
    <input
      {...common}
      type={type === "datetime-local" || type === "date" ? type : "text"}
      inputMode={type === "decimal" ? "decimal" : type === "number" ? "numeric" : undefined}
      placeholder={placeholder}
      onChange={(e) => ed.set(name, e.target.value)}
    />
  );
}

// Поле, которое не правится (Traccar, tolom.kg): в режиме правки — с замком и причиной.
export function Locked({ ed, reason, children }: { ed: Inline; reason: string; children: ReactNode }) {
  if (!ed.editing) return <>{children}</>;
  return (
    <span className="locked-inline" title={reason}>
      {children}
      <span className="lock-mark" aria-label={reason}>
        <Icon name="lock" size={14} />
      </span>
    </span>
  );
}

// Пустое значение в обычном виде — видно, что поле есть, но не заполнено.
export function orEmpty(v: ReactNode): ReactNode {
  return v == null || v === "" ? <span className="tone-muted">не указано</span> : v;
}

// Строка «подпись — значение» в <dl>: поле правится, если блок в режиме правки,
// либо показывает замок с причиной (lock), если его здесь не правят.
export function Row({
  ed,
  label,
  name,
  view,
  lock,
  type,
  options,
  placeholder,
  autoFocus,
}: {
  ed: Inline;
  label: string;
  name?: string;
  view: ReactNode;
  lock?: string;
  type?: FieldType;
  options?: { value: string; label: string }[];
  placeholder?: string;
  autoFocus?: boolean;
}) {
  return (
    <>
      <dt>{label}</dt>
      <dd>
        {lock || !name ? (
          <Locked ed={ed} reason={lock ?? "Не правится"}>
            {orEmpty(view)}
          </Locked>
        ) : (
          <Field ed={ed} name={name} view={orEmpty(view)} type={type} options={options} placeholder={placeholder ?? label} autoFocus={autoFocus} />
        )}
      </dd>
    </>
  );
}

// Замок в шапке блока, который здесь не правится целиком (Traccar, tolom.kg).
export function LockNote({ reason }: { reason: string }) {
  return (
    <span className="lock-mark" title={reason} aria-label={reason}>
      <Icon name="lock" size={14} />
    </span>
  );
}

export function InlineError({ ed }: { ed: Inline }) {
  return ed.err ? <div className="error inline-err">{ed.err}</div> : null;
}

// datetime-local хочет «YYYY-MM-DDTHH:mm» в местном времени браузера.
export function toLocalInput(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
