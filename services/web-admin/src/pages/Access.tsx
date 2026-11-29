import { useState } from "react";
import { api } from "../lib/api";
import { useApi } from "../lib/hooks";
import { useAuth } from "../lib/auth";
import { ErrorBox, Loading } from "../components/ui";
import { EmptyState } from "../components/listing";
import { Icon, IconButton } from "../components/icons";
import { whenText } from "../lib/dates";
import type { AccessSection, AdminUser, AdminUsers, Section } from "../lib/types";

interface Draft {
  tg: string;
  name: string;
  permissions: Section[];
  active: boolean;
}

function toggle(list: Section[], key: Section): Section[] {
  return list.includes(key) ? list.filter((k) => k !== key) : [...list, key];
}

// Права метками: в обычном виде — выданные, в режиме правки — все, нажатием вкл/выкл.
function RightsChips({ sections, value, editing, onToggle }: { sections: AccessSection[]; value: Section[]; editing: boolean; onToggle: (k: Section) => void }) {
  if (!editing) {
    const granted = sections.filter((s) => value.includes(s.key));
    return (
      <div className="access-rights">
        <span className="chip">просмотр</span>
        {granted.length ? (
          granted.map((s) => (
            <span key={s.key} className={`chip ${s.key === "engine" ? "bad" : "ok"}`} title={s.hint}>
              {s.label}
            </span>
          ))
        ) : (
          <span className="muted line-sub">правок нет — только смотрит</span>
        )}
      </div>
    );
  }
  return (
    <div className="access-rights" role="group" aria-label="Права на правку">
      <span className="chip">просмотр</span>
      {sections.map((s) => {
        const on = value.includes(s.key);
        return (
          <button
            key={s.key}
            type="button"
            className={`right-chip${on ? " on" : ""}${s.key === "engine" ? " danger" : ""}`}
            aria-pressed={on}
            title={s.hint}
            onClick={() => onToggle(s.key)}
          >
            {on && <Icon name="check" size={14} />}
            {s.label}
          </button>
        );
      })}
    </div>
  );
}

function UserCard({ u, sections, me, onSaved }: { u: AdminUser; sections: AccessSection[]; me?: number; onSaved: (d: AdminUsers) => void }) {
  const [edit, setEdit] = useState<Draft | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const run = async (fn: () => Promise<AdminUsers>) => {
    setBusy(true);
    setErr(null);
    try {
      onSaved(await fn());
      setEdit(null);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  const start = () => setEdit({ tg: String(u.tg_user_id), name: u.name ?? "", permissions: u.permissions, active: u.active });
  const save = () =>
    edit &&
    run(() =>
      api.put<AdminUsers>(`/admin-users/${u.tg_user_id}`, {
        tg_user_id: u.tg_user_id,
        name: edit.name.trim() || null,
        permissions: edit.permissions,
        active: edit.active,
      }),
    );
  const remove = () => {
    if (!window.confirm(`Убрать доступ у «${u.name ?? u.tg_user_id}»? Войти в админку и в бот как админ он больше не сможет.`)) return;
    run(() => api.del<AdminUsers>(`/admin-users/${u.tg_user_id}`));
  };
  const keys = (e: React.KeyboardEvent) => {
    if (e.key === "Enter") save();
    if (e.key === "Escape") setEdit(null);
  };

  return (
    <div className={`access-card${u.active ? "" : " off"}${edit ? " editing" : ""}`}>
      <div className="access-head">
        <div className="access-who">
          {edit ? (
            <input className="inline-input" value={edit.name} maxLength={128} autoFocus placeholder="Как подписать: например, Бухгалтер Айгуль" onKeyDown={keys} onChange={(e) => setEdit({ ...edit, name: e.target.value })} />
          ) : (
            <b>{u.name ?? (u.is_owner ? "Владелец" : "Без имени")}</b>
          )}
          <span className="muted line-sub">
            tg {u.tg_user_id}
            {u.tg_user_id === me ? " · это вы" : ""}
            {u.updated_at && !u.is_owner && !edit ? ` · изменено ${whenText(u.updated_at)}` : ""}
          </span>
        </div>
        <div className="access-badges">
          {u.is_owner ? <span className="chip ok">владелец · все права</span> : !u.active && !edit ? <span className="chip muted">доступ выключен</span> : null}
        </div>
        <div className="card-actions">
          {edit ? (
            <>
              <IconButton icon="check" label="Сохранить (Enter)" tone="primary" onClick={save} disabled={busy} />
              <IconButton icon="close" label="Отменить (Esc)" onClick={() => setEdit(null)} disabled={busy} />
            </>
          ) : (
            <>
              <IconButton icon="edit" label={u.is_owner ? "Изменить подпись" : "Изменить права"} onClick={start} />
              {!u.is_owner && <IconButton icon="trash" label="Убрать доступ" tone="danger" onClick={remove} disabled={busy} />}
            </>
          )}
        </div>
      </div>
      {!u.is_owner && (
        <RightsChips
          sections={sections}
          value={edit ? edit.permissions : u.permissions}
          editing={Boolean(edit)}
          onToggle={(k) => edit && setEdit({ ...edit, permissions: toggle(edit.permissions, k) })}
        />
      )}
      {edit && !u.is_owner && (
        <label className="switch-line">
          <input type="checkbox" className="switch" checked={edit.active} onChange={(e) => setEdit({ ...edit, active: e.target.checked })} />
          {edit.active ? "Доступ включён" : "Доступ выключен — войти не сможет, права сохранятся"}
        </label>
      )}
      {err && <div className="error inline-err">{err}</div>}
    </div>
  );
}

function AddUser({ sections, onSaved, onClose }: { sections: AccessSection[]; onSaved: (d: AdminUsers) => void; onClose: () => void }) {
  const [d, setD] = useState<Draft>({ tg: "", name: "", permissions: [], active: true });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const tg = Number(d.tg.trim());
  const valid = Number.isInteger(tg) && tg > 0;
  const submit = async () => {
    if (!valid) return;
    setBusy(true);
    setErr(null);
    try {
      onSaved(await api.post<AdminUsers>("/admin-users", { tg_user_id: tg, name: d.name.trim() || null, permissions: d.permissions, active: true }));
      onClose();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  const keys = (e: React.KeyboardEvent) => {
    if (e.key === "Enter") void submit();
    if (e.key === "Escape") onClose();
  };
  return (
    <div className="access-card editing">
      <div className="access-head">
        <div className="access-who access-new">
          <input className="inline-input" value={d.name} maxLength={128} autoFocus placeholder="Как подписать: например, Оператор Бакыт" onKeyDown={keys} onChange={(e) => setD({ ...d, name: e.target.value })} />
          <input className="inline-input tg-input" inputMode="numeric" value={d.tg} placeholder="Telegram ID" onKeyDown={keys} onChange={(e) => setD({ ...d, tg: e.target.value.replace(/[^\d]/g, "") })} />
        </div>
        <div className="card-actions">
          <IconButton icon="check" label="Добавить (Enter)" tone="primary" onClick={() => void submit()} disabled={busy || !valid} />
          <IconButton icon="close" label="Отменить (Esc)" onClick={onClose} disabled={busy} />
        </div>
      </div>
      <RightsChips sections={sections} value={d.permissions} editing onToggle={(k) => setD({ ...d, permissions: toggle(d.permissions, k) })} />
      <p className="muted hint">Telegram ID человек узнаёт у бота @userinfobot. Входит в админку кнопкой «Админка» в боте.</p>
      {err && <div className="error inline-err">{err}</div>}
    </div>
  );
}

// «Доступ»: кто входит в админку и что может менять. Только владелец.
export default function Access() {
  const { me } = useAuth();
  const list = useApi<AdminUsers>(me?.is_owner ? "/admin-users" : null);
  const [data, setData] = useState<AdminUsers | null>(null);
  const [adding, setAdding] = useState(false);
  const shown = data ?? list.data;

  if (!me?.is_owner) return <EmptyState title="Доступом управляет только владелец" icon="🔒" />;
  if (!shown) return list.loading ? <Loading /> : <ErrorBox error={list.error ?? "не загрузилось"} />;
  return (
    <div className="access">
      <p className="muted access-intro">
        Каждый в списке видит всю админку. Править — только в отмеченных разделах; блокировка двигателя — отдельное право.
        Бот соблюдает те же права: проверяет сервер.
      </p>
      <div className="list-head">
        <h2>Пользователи</h2>
        {!adding && <IconButton icon="plus" label="Добавить пользователя" tone="primary" onClick={() => setAdding(true)} />}
      </div>
      <div className="access-list">
        {adding && <AddUser sections={shown.sections} onSaved={setData} onClose={() => setAdding(false)} />}
        {shown.users.map((u) => (
          <UserCard key={u.tg_user_id} u={u} sections={shown.sections} me={me.tg_user_id} onSaved={setData} />
        ))}
      </div>
    </div>
  );
}
