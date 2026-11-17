// Фото сторон паспорта/прав в блоке документа: открыть, заменить или добавить
// значком камеры, распознать заново. Ниже — где ИИ прочитал иначе, чем в анкете.
import { useState } from "react";
import { api } from "../../lib/api";
import { useCan } from "../../lib/auth";
import { mismatches, SIDES, STATUS_TEXT, type DocGroup, type Mismatch } from "../../lib/driverDocs";
import type { Driver, DriverDocument } from "../../lib/types";
import { IconButton } from "../icons";
import { MediaImage } from "../Media";
import PhotoSwap from "../PhotoSwap";

const TITLE: Record<DocGroup, string> = { passport: "паспорт", license: "права" };
const TONE: Record<string, string> = { pending: "muted", done: "ok", unreadable: "warn", failed: "bad" };

export function DocPhotos({ driverId, group, docs, onChanged }: { driverId: number; group: DocGroup; docs: DriverDocument[]; onChanged: () => void }) {
  const can = useCan("drivers");
  const [err, setErr] = useState<string | null>(null);
  const again = async (kind: string) => {
    setErr(null);
    try {
      await api.post(`/drivers/${driverId}/documents/${kind}/recognize`);
      onChanged();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  };
  return (
    <>
      <div className="doc-photos">
        {SIDES[group].map((side) => {
          const doc = docs.find((d) => d.kind === side.kind);
          const what = `${TITLE[group]}, ${side.label.toLowerCase()} сторона`;
          return (
            <div className="doc-photo" key={side.kind}>
              <PhotoSwap
                className="doc-photo-frame"
                can={can}
                label={doc ? `Заменить фото: ${what}` : `Добавить фото: ${what}`}
                upload={(file) => api.upload(`/drivers/${driverId}/documents/${side.kind}`, file)}
                onDone={onChanged}
              >
                {doc ? (
                  <a href={`/api/media/driver-document/${doc.id}?v=${doc.file_rev ?? ""}`} target="_blank" rel="noopener noreferrer" title="Открыть в полном размере">
                    <MediaImage kind="driver-document" refId={doc.id} rev={doc.file_rev} alt={what} className="doc-photo-img" fallback={<div className="doc-photo-empty">не загрузилось</div>} />
                  </a>
                ) : (
                  <div className="doc-photo-empty">фото нет</div>
                )}
              </PhotoSwap>
              <div className="doc-photo-cap">
                <span>{side.label}</span>
                {doc && <span className={`tone-${TONE[doc.status] ?? "muted"}`}>{STATUS_TEXT[doc.status] ?? doc.status}</span>}
                {doc && can && doc.status !== "pending" && (
                  <IconButton icon="refresh" label={`Распознать заново: ${what}`} onClick={() => void again(side.kind)} />
                )}
              </div>
              {doc?.error && doc.status !== "pending" && <div className="muted line-sub doc-photo-err">{doc.error}</div>}
            </div>
          );
        })}
      </div>
      {err && <div className="error inline-err">{err}</div>}
    </>
  );
}

// Расхождения прочитанного с анкетой: пустые поля сервер заполнил сам, а здесь —
// то, что уже было заполнено иначе. Подставить — значком в строке.
export function ReadByAi({ driver, group, docs, onApplied }: { driver: Driver; group: DocGroup; docs: DriverDocument[]; onApplied: () => void }) {
  const can = useCan("drivers");
  const [err, setErr] = useState<string | null>(null);
  const diff = mismatches(driver, docs, group);
  if (!diff.length) return null;
  const apply = async (m: Mismatch) => {
    setErr(null);
    try {
      await api.patch(`/drivers/${driver.id}`, { [m.field]: m.read });
      onApplied();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  };
  return (
    <div className="ai-read">
      <div className="ai-read-head">С фото ИИ прочитал иначе — проверьте:</div>
      {diff.map((m) => (
        <div className="ai-read-row" key={String(m.field)}>
          <span className="muted">{m.label}</span>
          <span>
            <b>{m.readText}</b>
            <span className="muted"> · в анкете: {m.currentText || "пусто"}</span>
          </span>
          {can && <IconButton icon="check" label={`Подставить «${m.readText}»`} onClick={() => void apply(m)} />}
        </div>
      ))}
      {err && <div className="error inline-err">{err}</div>}
    </div>
  );
}
