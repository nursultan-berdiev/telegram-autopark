// Фото документов водителя и то, что из них прочитал ИИ.
import { dayStr } from "./fields";
import type { Driver, DriverDocument } from "./types";

export type DocGroup = "passport" | "license";

export const SIDES: Record<DocGroup, { kind: string; label: string }[]> = {
  passport: [
    { kind: "passport_front", label: "Лицевая" },
    { kind: "passport_back", label: "Оборот" },
  ],
  license: [
    { kind: "license_front", label: "Лицевая" },
    { kind: "license_back", label: "Оборот" },
  ],
};

// Поле с фото → поле анкеты (то же, что FIELD_MAP в core-api) и подпись.
const MAP: Record<DocGroup, [string, keyof Driver, string][]> = {
  passport: [
    ["document_number", "passport_number", "Серия и номер"],
    ["issued_by", "passport_issued_by", "Кем выдан"],
    ["issued_on", "passport_issued_on", "Дата выдачи"],
    ["expires_on", "passport_expires_on", "Действителен до"],
    ["full_name", "full_name", "ФИО"],
    ["birth_date", "birth_date", "Дата рождения"],
    ["personal_number", "inn", "ИНН / ПИН"],
  ],
  license: [
    ["document_number", "license_number", "Номер"],
    ["categories", "license_categories", "Категории"],
    ["issued_on", "license_issued_on", "Выдано"],
    ["expires_on", "license_expires_on", "Действует до"],
    ["full_name", "full_name", "ФИО"],
    ["birth_date", "birth_date", "Дата рождения"],
  ],
};

export interface Mismatch {
  field: keyof Driver;
  label: string;
  read: string; // как прочитал ИИ (для PATCH)
  readText: string; // для показа
  currentText: string;
}

const norm = (v: unknown) => String(v ?? "").toUpperCase().replace(/[\s\-.,]/g, "").replace(/Ё/g, "Е");
const show = (field: string, v: string) => (field.endsWith("_on") || field === "birth_date" ? dayStr(v) : v);

// Прочитанное по обеим сторонам документа: лицевая важнее оборота.
export function readFields(docs: DriverDocument[], group: DocGroup): Record<string, string> {
  const out: Record<string, string> = {};
  for (const side of [...SIDES[group]].reverse()) {
    const doc = docs.find((d) => d.kind === side.kind && d.status === "done");
    Object.assign(out, Object.fromEntries(Object.entries(doc?.recognized ?? {}).filter(([k, v]) => k !== "readable" && typeof v === "string")));
  }
  return out;
}

// Где прочитанное расходится с анкетой (пустые поля сервер уже заполнил сам).
export function mismatches(driver: Driver, docs: DriverDocument[], group: DocGroup): Mismatch[] {
  const read = readFields(docs, group);
  const out: Mismatch[] = [];
  for (const [src, field, label] of MAP[group]) {
    const value = read[src];
    if (!value || norm(value) === norm(driver[field])) continue;
    const current = driver[field];
    out.push({ field, label, read: value, readText: show(String(field), value), currentText: current ? show(String(field), String(current)) : "" });
  }
  return out;
}

export const STATUS_TEXT: Record<string, string> = {
  pending: "ИИ читает…",
  done: "прочитано ИИ",
  unreadable: "ИИ не смог прочитать",
  failed: "не удалось распознать",
};
