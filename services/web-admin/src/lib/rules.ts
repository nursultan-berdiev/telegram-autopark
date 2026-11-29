import type { Rule } from "./types";

export const RULE_TYPES = [
  { value: "overdue_payment", label: "Просрочка платежа" },
  { value: "fines_count", label: "Неоплаченные штрафы" },
  { value: "maintenance_km", label: "Пора на ТО по пробегу" },
];

export const SEVERITIES = [
  { value: "info", label: "info" },
  { value: "warning", label: "предупреждение" },
  { value: "critical", label: "критично" },
];

interface ParamDef {
  key: string;
  label: string;
  integer: boolean;
  min: number;
  // Пусто допустимо: параметр необязателен (на сервере берётся дефолт).
  optional?: boolean;
  def: string;
}

// Ключи и дефолты — те же, что читает app/rules/evaluators.py.
export const PARAMS: Record<string, ParamDef[]> = {
  overdue_payment: [
    { key: "min_days", label: "дней просрочки от", integer: true, min: 1, def: "1" },
    { key: "min_debt", label: "долг от, сом", integer: false, min: 0, def: "0" },
  ],
  fines_count: [
    { key: "count", label: "штрафов от", integer: true, min: 1, def: "3" },
    { key: "window_days", label: "за последние, дн.", integer: true, min: 1, optional: true, def: "" },
  ],
  maintenance_km: [{ key: "grace_km", label: "допуск перепробега, км", integer: false, min: 0, def: "0" }],
};

export function typeLabel(type: string): string {
  return RULE_TYPES.find((t) => t.value === type)?.label ?? type;
}

export function paramDefs(type: string): ParamDef[] {
  return PARAMS[type] ?? [];
}

// Параметры правила → строки для полей ввода (с дефолтами сервера).
export function paramsToForm(type: string, params: Record<string, unknown> | null | undefined): Record<string, string> {
  const out: Record<string, string> = {};
  for (const d of paramDefs(type)) {
    const v = params?.[d.key];
    out[d.key] = v == null || v === "" ? d.def : String(v);
  }
  return out;
}

// Строки формы → params для API; ошибка ввода — исключение с понятным текстом.
export function buildParams(type: string, form: Record<string, string>): Record<string, number> {
  const out: Record<string, number> = {};
  for (const d of paramDefs(type)) {
    const raw = (form[d.key] ?? "").trim().replace(",", ".");
    if (!raw) {
      if (d.optional) continue;
      throw new Error(`${d.label}: укажите число`);
    }
    if (!/^\d+(\.\d+)?$/.test(raw) || (d.integer && !/^\d+$/.test(raw))) {
      throw new Error(`${d.label}: нужно ${d.integer ? "целое " : ""}число`);
    }
    const n = Number(raw);
    if (n < d.min) throw new Error(`${d.label}: не меньше ${d.min}`);
    out[d.key] = n;
  }
  return out;
}

// Параметры человеческими словами: «от 3 дн., долг от 500 сом».
export function paramsText(rule: Pick<Rule, "type" | "params">): string {
  const f = paramsToForm(rule.type, rule.params);
  switch (rule.type) {
    case "overdue_payment":
      return `просрочка от ${f.min_days} дн.${Number(f.min_debt) > 0 ? `, долг от ${f.min_debt} сом` : ""}`;
    case "fines_count":
      return `от ${f.count} неоплаченных${f.window_days ? ` за ${f.window_days} дн.` : ""}`;
    case "maintenance_km":
      return Number(f.grace_km) > 0 ? `перепробег от ${f.grace_km} км` : "как только пробег превышен";
    default:
      return JSON.stringify(rule.params);
  }
}
