import { describe, expect, it } from "vitest";
import { mismatches, readFields } from "./driverDocs";
import type { Driver, DriverDocument } from "./types";

const doc = (kind: string, recognized: Record<string, unknown>, status = "done") =>
  ({ id: 1, driver_id: 1, kind, status, recognized, file_rev: "r", error: null, recognized_at: null, source: "bot", uploaded_by: null, created_at: null, updated_at: null }) as DriverDocument;

const driver = { full_name: "Асанов Бакыт", inn: "21205199000012", passport_number: "ID1234567", passport_issued_by: null, birth_date: null } as unknown as Driver;

describe("что прочитал ИИ", () => {
  it("лицевая сторона важнее оборота, нераспознанные не в счёт", () => {
    const docs = [doc("passport_back", { readable: true, issued_by: "МКК 211041", document_number: "XX" }), doc("passport_front", { readable: true, document_number: "ID1234567" }), doc("license_front", { document_number: "L1" }, "pending")];
    expect(readFields(docs, "passport")).toEqual({ issued_by: "МКК 211041", document_number: "ID1234567" });
    expect(readFields(docs, "license")).toEqual({});
  });
  it("расхождения: регистр и пробелы не считаются, даты — по-русски", () => {
    const docs = [doc("passport_front", { readable: true, document_number: "id 123 4567", full_name: "Асанов Бакыт Маратович", birth_date: "1990-05-12" })];
    const diff = mismatches(driver, docs, "passport");
    expect(diff.map((m) => m.field)).toEqual(["full_name", "birth_date"]);
    expect(diff[1]).toMatchObject({ read: "1990-05-12", readText: "12.05.1990", currentText: "" });
  });
});
