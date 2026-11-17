import { useApi } from "../lib/hooks";
import { api } from "../lib/api";
import { ActionButton, Async, fmtDate } from "./ui";
import { MediaImage } from "./Media";
import type { Document } from "../lib/types";
import { useCan } from "../lib/auth";
import { EditTools, Field, InlineError, Locked, useInline } from "./Inline";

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
function DocItem({ d, onChanged }: { d: Document; onChanged: () => void }) {
  const can = useCan("settings");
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
        <Locked ed={ed} reason="Файл загружается через бота">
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
            <ActionButton perm="settings" icon="trash" label="Удалить документ" confirm="Удалить документ?" danger onAction={() => api.del(`/documents/${d.id}`)} onDone={onChanged} />
          </>
        )}
      </div>
    </div>
  );
}

// Список документов из любого источника (общие парка или конкретной машины).
// Загрузка — через бота; здесь просмотр, переименование и удаление.
export default function DocumentList({ path }: { path: string }) {
  const { data, error, loading, reload } = useApi<Document[]>(path);
  return (
    <Async loading={loading} error={error} data={data} empty="Документов нет">
      {(rows) => (
        <div className="doc-list">
          {rows.map((d) => (
            <DocItem key={d.id} d={d} onChanged={reload} />
          ))}
        </div>
      )}
    </Async>
  );
}
