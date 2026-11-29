import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth, useCan } from "../lib/auth";
import SearchBox from "./SearchBox";
import Bell from "./Bell";
import ThemeMenu from "./ThemeMenu";
import AssistantWidget from "./AssistantWidget";

// Иконки — те же глифы, что в утверждённом макете (вариант 5).
const NAV = [
  { to: "/", label: "Дашборд", end: true, icon: "◱" },
  { to: "/cars", label: "Машины", icon: "▦" },
  { to: "/drivers", label: "Водители", icon: "◍" },
  { to: "/payments", label: "Оплаты", icon: "◈" },
  { to: "/fines", label: "Штрафы", icon: "◇" },
  { to: "/announcements", label: "Объявления", icon: "◎" },
  { to: "/reports", label: "Отчёты", icon: "▤" },
  { to: "/journals", label: "Журналы", icon: "≡" },
  { to: "/settings", label: "Настройки", icon: "◴" },
];

// Карта Traccar открывается в новой вкладке по короткоживущему токену автологина:
// отдельный сервис на своём домене, встраивать в iframe не нужно.
function MapLink({ onNavigate }: { onNavigate?: () => void }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(false);
  const open = async () => {
    onNavigate?.();
    setBusy(true);
    setErr(false);
    // Вкладку открываем СИНХРОННО в обработчике клика: Safari (и другие при
    // медленном ответе) блокируют popup, открытый уже после await.
    const tab = window.open("", "_blank");
    if (tab) tab.opener = null; // noopener вручную — имя окна не задаём
    try {
      const { url } = await api.post<{ url: string }>("/traccar/sso");
      if (tab) tab.location.href = url;
      else setErr(true); // popup заблокирован браузером
    } catch {
      setErr(true);
      if (tab) tab.close();
    } finally {
      setBusy(false);
    }
  };
  return (
    <button className="nav-map map" onClick={open} disabled={busy} title="Открыть карту Traccar">
      <span className="i">◉</span>
      {busy ? "Карта…" : err ? "Карта — ошибка" : "Карта ↗"}
    </button>
  );
}

export default function Layout() {
  const { me, logout } = useAuth();
  const [navOpen, setNavOpen] = useState(false);
  // В Traccar можно и слать команды трекеру — поэтому карта отдельным правом.
  const canMap = useCan("map");
  const closeNav = () => setNavOpen(false);

  return (
    <div className={`shell${navOpen ? " nav-open" : ""}`}>
      <aside className="sidebar">
        <div className="brand">
          <span className="m">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
              <path d="M5 11l1.5-4.5A2 2 0 0 1 8.4 5h7.2a2 2 0 0 1 1.9 1.5L19 11v5H5z" />
              <circle cx="7.5" cy="16" r="1.3" />
              <circle cx="16.5" cy="16" r="1.3" />
            </svg>
          </span>
          Автопарк
        </div>
        <nav className="nav">
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.end}
              onClick={closeNav}
              className={({ isActive }) => (isActive ? "on" : "")}
            >
              <span className="i">{n.icon}</span>
              {n.label}
            </NavLink>
          ))}
          {canMap && (
            <>
              <div className="sep" />
              <MapLink onNavigate={closeNav} />
            </>
          )}
        </nav>
        <div className="side-foot">
          <div className="av">А</div>
          <div className="who-wrap">
            <div className="who">{me?.name ?? (me?.is_owner ? "Владелец" : "Администратор")}</div>
            <div className="role">tg {me?.tg_user_id}</div>
          </div>
          <button className="link foot-logout" onClick={logout}>
            Выйти
          </button>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <button className="burger" aria-label="Открыть меню" onClick={() => setNavOpen(true)}>
            ☰
          </button>
          <SearchBox />
          <span className="sp" />
          <ThemeMenu />
          <Bell />
          <div className="av" title={`tg ${me?.tg_user_id}`}>
            А
          </div>
        </header>
        <div className="page">
          <Outlet />
        </div>
      </main>

      <div className="scrim" onClick={closeNav} />
      <AssistantWidget />
    </div>
  );
}
