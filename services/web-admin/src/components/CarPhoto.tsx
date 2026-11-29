import { MediaImage } from "./Media";
import type { Line } from "../lib/carStatus";

function PhotoStub({ plate }: { plate: string }) {
  return (
    <div className="car-photo-stub" aria-label={`Фото ${plate} нет`}>
      <svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round">
        <path d="M5 11l1.5-4.5A2 2 0 0 1 8.4 5h7.2a2 2 0 0 1 1.9 1.5L19 11v5H5z" />
        <circle cx="7.5" cy="16" r="1.3" />
        <circle cx="16.5" cy="16" r="1.3" />
      </svg>
      <span>Фото нет</span>
    </div>
  );
}

// Фото машины или заглушка; растягивается на контейнер (position: relative).
export function CarPhoto({ id, plate, hasPhoto, rev }: { id: number; plate: string; hasPhoto: boolean; rev?: string | null }) {
  if (!hasPhoto) return <PhotoStub plate={plate} />;
  return (
    <MediaImage kind="car-photo" refId={id} rev={rev} alt={`Фото ${plate}`} className="car-photo-img" fallback={<PhotoStub plate={plate} />} />
  );
}

// Строка подписи с цветом из lib/carStatus.
export function ToneLine({ line, sub }: { line: Line | null; sub?: boolean }) {
  if (!line) return null;
  return <div className={`tone-${line.tone}${sub ? " line-sub" : ""}`}>{line.text}</div>;
}

function SelfieStub({ name }: { name: string }) {
  return (
    <div className="car-photo-stub" aria-label={`Селфи ${name} нет`}>
      <svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round">
        <circle cx="12" cy="8.5" r="3.5" />
        <path d="M5 20c.8-3.6 3.6-5.5 7-5.5s6.2 1.9 7 5.5" />
      </svg>
      <span>Селфи нет</span>
    </div>
  );
}

// Селфи водителя или заглушка; растягивается на контейнер (position: relative).
export function DriverSelfie({ id, name, hasSelfie, rev }: { id: number; name: string; hasSelfie: boolean; rev?: string | null }) {
  if (!hasSelfie) return <SelfieStub name={name} />;
  return (
    <MediaImage kind="driver-selfie" refId={id} rev={rev} alt={`Селфи ${name}`} className="car-photo-img selfie-img" fallback={<SelfieStub name={name} />} />
  );
}
