import { useState, type ReactNode } from "react";

// Картинка из медиа-прокси core-api (/api/media/{kind}/{ref}). Кука-сессия
// уходит автоматически (same-origin). Нет файла (404) или это не картинка —
// показываем fallback, не ломая вёрстку; при смене ref сбрасываем ошибку.
export function MediaImage({
  kind,
  refId,
  angle,
  rev,
  alt,
  className,
  fallback,
}: {
  kind: "car-photo" | "driver-selfie" | "driver-document" | "document" | "inspection" | "payment-receipt";
  refId: number | string;
  angle?: string;
  // Метка версии файла: после замены фото адрес меняется и кэш браузера не мешает.
  rev?: string | null;
  alt: string;
  className?: string;
  fallback?: ReactNode;
}) {
  const params = new URLSearchParams();
  if (angle) params.set("angle", angle);
  if (rev) params.set("v", rev);
  const query = params.toString();
  const src = `/api/media/${kind}/${refId}${query ? `?${query}` : ""}`;
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  if (failedSrc === src) return <>{fallback ?? null}</>;
  return (
    <img
      className={className ?? "media-img"}
      src={src}
      alt={alt}
      loading="lazy"
      onError={() => setFailedSrc(src)}
    />
  );
}
