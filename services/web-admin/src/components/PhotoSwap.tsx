// Замена фото на месте: значок камеры поверх снимка (или перетащить файл на снимок).
// Файл уходит тем же путём, что фото, присланное боту, — в Telegram, по file_id.
import { useRef, useState, type ReactNode } from "react";
import { IconButton } from "./icons";

const MAX_BYTES = 10 * 1024 * 1024; // предел sendPhoto в Telegram
const ACCEPT = "image/jpeg,image/png,image/webp";

export function photoProblem(file: File): string | null {
  if (!ACCEPT.split(",").includes(file.type)) return "Нужна картинка JPEG, PNG или WebP";
  if (file.size > MAX_BYTES) return "Фото больше 10 МБ — Telegram такое не примет";
  return null;
}

export default function PhotoSwap({
  can,
  label,
  upload,
  onDone,
  children,
  className,
}: {
  can: boolean;
  label: string;
  upload: (file: File) => Promise<unknown>;
  onDone: () => void;
  children: ReactNode;
  className?: string;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [over, setOver] = useState(false);

  const send = async (file: File | undefined) => {
    if (!file) return;
    const problem = photoProblem(file);
    if (problem) {
      setErr(problem);
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      await upload(file);
      onDone();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const drop = can
    ? {
        onDragOver: (e: React.DragEvent) => {
          e.preventDefault();
          setOver(true);
        },
        onDragLeave: () => setOver(false),
        onDrop: (e: React.DragEvent) => {
          e.preventDefault();
          setOver(false);
          void send(e.dataTransfer.files?.[0]);
        },
      }
    : {};

  return (
    <div className={`photo-swap${over ? " drop" : ""}${className ? ` ${className}` : ""}`} {...drop}>
      {children}
      {can && (
        <span className="photo-swap-btn">
          <IconButton icon="camera" label={label} onClick={() => input.current?.click()} disabled={busy} />
        </span>
      )}
      {busy && <div className="photo-swap-busy">Загружаю…</div>}
      {err && <div className="photo-swap-err" role="alert">{err}</div>}
      <input
        ref={input}
        type="file"
        accept={ACCEPT}
        hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = ""; // тот же файл ещё раз — снова событие
          void send(file);
        }}
      />
    </div>
  );
}
