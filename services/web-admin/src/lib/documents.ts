// Новый документ из админки: проверки до загрузки и название по имени файла.

// Больше 20 МБ бот потом не скачает из Telegram — открыть документ будет нельзя.
export const MAX_DOC_BYTES = 20 * 1024 * 1024;

export function docProblem(file: File): string | null {
  if (!file.size) return "Файл пустой";
  if (file.size > MAX_DOC_BYTES) return "Файл больше 20 МБ — Telegram такое боту не отдаст";
  return null;
}

// «osago_2027-03.pdf» → «osago 2027-03»: стартовое название, админ поправит.
export function titleFromFile(name: string): string {
  return name.replace(/\.[^.]+$/, "").replace(/[_]+/g, " ").trim().slice(0, 128);
}
