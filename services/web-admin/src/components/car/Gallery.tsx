import { useEffect, useState, type ReactNode } from "react";
import { MediaImage } from "../Media";
import { CarPhoto } from "../CarPhoto";
import PhotoSwap from "../PhotoSwap";
import { api } from "../../lib/api";
import { INSPECTION_ANGLES } from "../../lib/inspection";
import { shortDate } from "../../lib/carStatus";
import type { CarOverview, PhotoInspection } from "../../lib/types";

interface Shot {
  key: string;
  label: string;
  kind: "car-photo" | "inspection";
  refId: number;
  angle?: string;
  rev?: string | null;
}

function mediaUrl(s: Shot): string {
  const q = new URLSearchParams();
  if (s.angle) q.set("angle", s.angle);
  if (s.rev) q.set("v", s.rev);
  const query = q.toString();
  return `/api/media/${s.kind}/${s.refId}${query ? `?${query}` : ""}`;
}

// Основное фото машины и снимки выбранного осмотра: большое фото и лента миниатюр.
// jump — осмотр выбрали вручную: сразу показать его снимки, а не фото машины.
// Значок камеры поверх — замена основного фото (право «Машины»).
export default function Gallery({
  car,
  inspection,
  jump,
  canEdit,
  onPhotoChanged,
}: {
  car: CarOverview;
  inspection: PhotoInspection | null;
  jump: boolean;
  canEdit: boolean;
  onPhotoChanged: () => void;
}) {
  const shots: Shot[] = [];
  if (car.has_photo) shots.push({ key: "car", label: "Основное фото машины", kind: "car-photo", refId: car.id, rev: car.photo_rev });
  if (inspection) {
    for (const a of INSPECTION_ANGLES) {
      if (!inspection[a.field]) continue; // у старых осмотров нет боков
      shots.push({
        key: a.key,
        label: `Осмотр ${shortDate(inspection.created_at)} · ${a.label}`,
        kind: "inspection",
        refId: inspection.id,
        angle: a.key,
      });
    }
  }
  const [picked, setPicked] = useState(0);
  useEffect(() => setPicked(jump && car.has_photo ? 1 : 0), [inspection?.id, jump, car.has_photo]);

  const swap = (children: ReactNode) => (
    <PhotoSwap
      can={canEdit}
      label={car.has_photo ? "Заменить основное фото машины" : "Загрузить фото машины"}
      upload={(file) => api.upload(`/cars/${car.id}/photo`, file)}
      onDone={() => {
        setPicked(0); // показать новое основное фото
        onPhotoChanged();
      }}
    >
      {children}
    </PhotoSwap>
  );

  if (!shots.length) {
    return swap(
      <div className="gallery-main">
        <CarPhoto id={car.id} plate={car.plate} hasPhoto={false} />
      </div>,
    );
  }
  const main = shots[Math.min(picked, shots.length - 1)];
  return (
    <div className="gallery">
      {swap(
        <a className="gallery-main" href={mediaUrl(main)} target="_blank" rel="noopener noreferrer" title="Открыть в полном размере">
          <MediaImage
            key={mediaUrl(main)}
            kind={main.kind}
            refId={main.refId}
            angle={main.angle}
            rev={main.rev}
            alt={main.label}
            className="gallery-img"
            fallback={<div className="gallery-empty">Снимок не загрузился</div>}
          />
          <span className="gallery-cap">{main.label}</span>
        </a>,
      )}
      {shots.length > 1 && (
        <div className="gallery-thumbs">
          {shots.map((s, i) => (
            <button
              key={s.key}
              type="button"
              className={`gallery-thumb${s === main ? " on" : ""}`}
              aria-label={s.label}
              aria-pressed={s === main}
              onClick={() => setPicked(i)}
            >
              <MediaImage kind={s.kind} refId={s.refId} angle={s.angle} rev={s.rev} alt="" className="gallery-thumb-img" />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
