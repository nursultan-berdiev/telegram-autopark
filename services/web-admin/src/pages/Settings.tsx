import { useSearchParams } from "react-router-dom";
import Periodic from "./Periodic";
import Rules from "./Rules";
import Documents from "./Documents";
import Access from "./Access";
import { useAuth } from "../lib/auth";
import { pickTab, withTab } from "../lib/tabs";

// То, что не относится к конкретной машине: автоматизации по всему парку и
// общие документы. Вкладка — из URL (?tab=), как в журналах: старые адреса
// /periodic и /documents перенаправляют сюда на нужную вкладку.
const ALL_TABS = [
  { key: "automations", label: "Автоматизации" },
  { key: "rules", label: "Правила" },
  { key: "documents", label: "Общие документы" },
  { key: "access", label: "Доступ" },
] as const;

export default function Settings() {
  const { me } = useAuth();
  const [params, setParams] = useSearchParams();
  // «Доступ» видит только владелец: остальным он не нужен и сервер их не пустит.
  const TABS = ALL_TABS.filter((t) => t.key !== "access" || me?.is_owner);
  const tab = pickTab(params.get("tab"), TABS.map((t) => t.key), "automations");

  return (
    <>
      <h1>Настройки</h1>
      <div className="tabs" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            id={`settings-tab-${t.key}`}
            aria-controls="settings-tabpanel"
            aria-selected={tab === t.key}
            className={tab === t.key ? "active" : ""}
            onClick={() => setParams(withTab(params, t.key), { replace: true })}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id="settings-tabpanel" aria-labelledby={`settings-tab-${tab}`}>
        {tab === "automations" ? <Periodic /> : tab === "rules" ? <Rules /> : tab === "documents" ? <Documents /> : <Access />}
      </div>
    </>
  );
}
