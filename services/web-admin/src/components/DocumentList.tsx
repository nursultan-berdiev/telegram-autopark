import { useRef, useState, type ReactNode } from "react";
import { useApi } from "../lib/hooks";
import { api } from "../lib/api";
import { ActionButton, Async, Card, fmtDate } from "./ui";
import { MediaImage } from "./Media";
import type { Document } from "../lib/types";
import { useCan } from "../lib/auth";
import { EditTools, Field, InlineError, Locked, useInline } from "./Inline";
import { IconButton } from "./icons";
import { docProblem, titleFromFile } from "../lib/documents";

function fmtSize(bytes: number | null): string {
  if (bytes == null) return "";
  if (bytes < 1024) return `${bytes} Б`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} КБ`;
  return `${(bytes / 1024 / 1024).toFixed(1)} МБ`;
}

// Эскиз показываем только для того, что медиа-прокси отдаёт inline-картинкой
// (jpeg/png/gif): фото из Telegram или файл-документ с картиночным расширением.
// Иначе (PDF и прочее) не тянем байты зря — рисуем иконку «файл».
function isImage(d: Document): boolean {
  if (d.file_kind === "photo") return true;
  return /\.(jpe?g|png|gif)$/i.test(d.file_name ?? "");
}

// Значок «открыть в новой вкладке»: в наборе icons.tsx его нет.
function OpenIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M14 4h6v6M20 4l-9 9M18 14v5H5V6h5" />
    </svg>
  );
}

// Название правится на месте; файл, тип, размер и автор приходят из бота и не меняются.
function DocItem({ d, section, onChanged }: { d: Document; section: "cars" | "settings"; onChanged: () => void }) {
  const can = useCan(section);
  const href = `/api/media/document/${d.id}`;
  const ed = useInline({ title: d.title }, async (changed) => {
    const title = changed.title.trim();
    if (!title) throw new Error("название не может быть пустым");
    await api.patch(`/documents/${d.id}`, { title });
    onChanged();
  });
  return (
    <div className={`doc${ed.editing ? " editing" : ""}`}>
      {isImage(d) ? (
        <MediaImage kind="document" refId={d.id} alt={d.title} className="doc-thumb" fallback={<span className="doc-ico">файл</span>} />
      ) : (
        <span className="doc-ico">файл</span>
      )}
      <div className="doc-main">
        <div className="doc-title">
          <Field ed={ed} name="title" view={d.title} placeholder="Название документа" autoFocus />
        </div>
        <Locked ed={ed} reason="Файл не правится — чтобы заменить, загрузите новый документ и удалите старый">
          <div className="doc-sub">
            {d.file_name ?? (d.file_kind === "photo" ? "фото" : "файл")}
            {d.file_size ? ` · ${fmtSize(d.file_size)}` : ""} · {fmtDate(d.created_at)} · загрузил {d.created_by}
          </div>
        </Locked>
        <InlineError ed={ed} />
      </div>
      <div className="doc-actions">
        <EditTools ed={ed} can={can} label="Изменить название" />
        {!ed.editing && (
          <>
            <a className="icon-btn" href={href} target="_blank" rel="noopener noreferrer" title="Открыть" aria-label="Открыть">
              <OpenIcon />
            </a>
            <ActionButton perm={section} icon="trash" label="Удалить документ" confirm="Удалить документ?" danger onAction={() => api.del(`/documents/${d.id}`)} onDone={onChanged} />
          </>
        )}
      </div>
    </div>
  );
}

// Новый документ прямо в списке: файл (выбрать или перетащить) и название.
// Файл уходит в Telegram тем же путём, что фото машины.
function NewDoc({ carId, onDone, onClose }: { carId: number | null; onDone: () => void; onClose: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [over, setOver] = useState(false);

  const pick = (f: File | undefined) => {
    if (!f) return;
    const problem = docProblem(f);
    setErr(problem);
    if (problem) return;
    setFile(f);
    if (!title.trim()) setTitle(titleFromFile(f.name));
  };
  const save = async () => {
    if (!file) return setErr("Выберите файл");
    if (!title.trim()) return setErr("Укажите название");
    setBusy(true);
    setErr(null);
    try {
      await api.upload("/documents/upload", file, "POST", { title: title.trim(), ...(carId != null ? { car_id: String(carId) } : {}) });
      onDone();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  const keys = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") onClose();
    if (e.key === "Enter") {
      e.preventDefault();
      void save();
    }
  };
  return (
    <div
      className={`doc doc-new editing${over ? " drop" : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        pick(e.dataTransfer.files?.[0]);
      }}
    >
      <button type="button" className="doc-ico doc-pick" onClick={() => input.current?.click()} disabled={busy} title="Выбрать файл">
        {file ? "файл ✓" : "＋ файл"}
      </button>
      <div className="doc-main">
        <input className="inline-input" value={title} onChange={(e) => setTitle(e.target.value)} onKeyDown={keys} placeholder="Название, например ОСАГО до 01.03.2027" autoFocus disabled={busy} aria-label="Название документа" />
        <div className="doc-sub">
          {file ? `${file.name} · ${Math.max(1, Math.round(file.size / 1024))} КБ` : "Перетащите файл сюда или нажмите «＋ файл». Фото, PDF и другие файлы до 20 МБ."}
          {busy && " · загружаю…"}
        </div>
        {err && <div className="error inline-err">{err}</div>}
      </div>
      <div className="doc-actions">
        <span className="edit-tools">
          <IconButton icon="check" label="Загрузить (Enter)" tone="primary" onClick={() => void save()} disabled={busy || !file} />
          <IconButton icon="close" label="Отменить (Esc)" onClick={onClose} disabled={busy} />
        </span>
      </div>
      <input ref={input} type="file" hidden onChange={(e) => {
        const f = e.target.files?.[0];
        e.target.value = "";
        pick(f);
      }} />
    </div>
  );
}

// Блок документов: общие документы парка (carId=null) или документы машины.
// «＋» в шапке — новый документ прямо в списке. Право: документы машины —
// раздел «Машины», общие — «Настройки».
export default function DocumentList({ carId, title, hint }: { carId: number | null; title: string; hint?: ReactNode }) {
  const path = carId != null ? `/cars/${carId}/documents` : "/documents/common";
  const section = carId != null ? "cars" : "settings";
  const can = useCan(section);
  const [adding, setAdding] = useState(false);
  const { data, error, loading, reload } = useApi<Document[]>(path);
  return (
    <Card title={title} actions={can && !adding ? <IconButton icon="plus" label="Добавить документ" tone="primary" onClick={() => setAdding(true)} /> : undefined}>
      {adding && (
        <div className="doc-list" style={{ marginBottom: 8 }}>
          <NewDoc
            carId={carId}
            onClose={() => setAdding(false)}
            onDone={() => {
              setAdding(false);
              reload();
            }}
          />
        </div>
      )}
      <Async loading={loading} error={error} data={data} empty={adding ? "" : "Документов нет"}>
        {(rows) => (
          <div className="doc-list">
            {rows.map((d) => (
              <DocItem key={d.id} d={d} section={section} onChanged={reload} />
            ))}
          </div>
        )}
      </Async>
      {hint}
    </Card>
  );
}
