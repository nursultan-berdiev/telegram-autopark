import { describe, expect, it } from "vitest";
import { docProblem, MAX_DOC_BYTES, titleFromFile } from "./documents";

describe("новый документ", () => {
  it("название из имени файла", () => {
    expect(titleFromFile("osago_2027-03.pdf")).toBe("osago 2027-03");
    expect(titleFromFile("Техпаспорт.jpeg")).toBe("Техпаспорт");
  });
  it("пустой и слишком большой файл отклоняются до загрузки", () => {
    expect(docProblem(new File([], "a.pdf"))).toMatch("пустой");
    const big = { size: MAX_DOC_BYTES + 1 } as File;
    expect(docProblem(big)).toMatch("20 МБ");
    expect(docProblem(new File(["x"], "a.pdf"))).toBeNull();
  });
});
