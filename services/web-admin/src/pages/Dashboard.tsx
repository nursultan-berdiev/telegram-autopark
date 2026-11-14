import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useApi } from "../lib/hooks";
import { Async, Card } from "../components/ui";
import CarCard from "../components/CarCard";
import DriverCard from "../components/DriverCard";
import { money, shortDate } from "../lib/carStatus";
import { fineTitle, payNow } from "../lib/fines";
import type { CarOverview, DriverOverview, Fine, PhotoStatus, TodayPayment } from "../lib/types";

// Ряд карточек со стрелками: каждое нажатие сдвигает на одну карточку.
function Carousel({ title, count, action, children }: { title: string; count?: number; action: ReactNode; children: ReactNode }) {
  const track = useRef<HTMLDivElement>(null);
  const [edge, setEdge] = useState({ start: true, end: true });
  const measure = () => {
    const el = track.current;
    if (!el) return;
    setEdge({ start: el.scrollLeft <= 1, end: el.scrollLeft + el.clientWidth >= el.scrollWidth - 1 });
  };
  useEffect(() => {
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [children]);
  const step = (dir: 1 | -1) => {
    const el = track.current;
    if (!el) return;
    const card = el.firstElementChild as HTMLElement | null;
    const gap = parseFloat(getComputedStyle(el).columnGap) || 16;
    el.scrollBy({ left: dir * ((card?.offsetWidth ?? 300) + gap), behavior: "smooth" });
  };
  return (
    <section className="dash-block">
      <div className="dash-block-head">
        <h2>
          {title}
          {count != null && <span className="muted dash-count">{count}</span>}
        </h2>
        {action}
        <div className="carousel-nav">
          <button type="button" aria-label={`${title}: назад`} disabled={edge.start} onClick={() => step(-1)}>
            ‹
          </button>
          <button type="button" aria-label={`${title}: вперёд`} disabled={edge.end} onClick={() => step(1)}>
            ›
          </button>
        </div>
      </div>
      <div className="carousel" ref={track} onScroll={measure}>
        {children}
      </div>
    </section>
  );
}

function FinesPanel({ plates }: { plates: Map<number, string> }) {
  const fines = useApi<Fine[]>("/fines?only_unpaid=true&limit=100");
  return (
    <>
      <Async loading={fines.loading} error={fines.error} data={fines.data} empty="Неоплаченных штрафов нет">
        {(rows) => (
          <ul className="side-list">
            {rows.map((f) => (
              <li key={f.id}>
                <Link to={`/fines/${f.id}`} className="side-item side-link" title="Открыть штраф">
                  <div className="side-item-top">
                    <b>{plates.get(f.car_id) ?? f.car_plate ?? `машина ${f.car_id}`}</b>
                    <b className="tone-bad">{money(payNow(f))}</b>
                  </div>
                  <div className="muted side-sub">
                    {shortDate(f.issued_at)} · {fineTitle(f)}
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Async>
    </>
  );
}

function todayLine(r: TodayPayment): { text: string; tone: string } {
  if (r.status === "paid") return { text: `оплатил ${money(r.paid_today)}`, tone: "ok" };
  if (r.status === "partial") return { text: `внёс ${money(r.paid_today)}, долг ${money(r.debt_now)}`, tone: "warn" };
  if (r.overdue_days > 0) return { text: `не оплатил · просрочка ${r.overdue_days} дн., долг ${money(r.debt_now)}`, tone: "bad" };
  const at = r.due_at ? new Date(r.due_at).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" }) : "";
  return { text: `не оплатил · срок сегодня${at ? ` до ${at}` : ""}`, tone: "warn" };
}

function TodayPanel() {
  const rows = useApi<TodayPayment[]>("/reports/today-payments");
  const paid = rows.data?.filter((r) => r.status === "paid").length ?? 0;
  return (
    <>
      <Async loading={rows.loading} error={rows.error} data={rows.data} empty="Сегодня платить никому не нужно">
        {(list) => (
          <>
            <div className="muted side-sub side-caption">
              оплатили {paid} из {list.length}
            </div>
            <ul className="side-list">
              {list.map((r) => {
                const line = todayLine(r);
                return (
                  <li key={r.driver_id} className="side-item">
                    <div className="side-item-top">
                      <Link to={`/drivers/${r.driver_id}`}>{r.driver_name}</Link>
                      <span className="muted side-sub">{r.car_plate ?? ""}</span>
                    </div>
                    <div className={`tone-${line.tone} side-sub`}>{line.text}</div>
                  </li>
                );
              })}
            </ul>
          </>
        )}
      </Async>
    </>
  );
}

function dueText(s: PhotoStatus): { text: string; tone: string } {
  if (s.days_left == null) return { text: `до ${shortDate(s.next_due_on)}`, tone: "muted" };
  if (s.days_left <= 0) return { text: "сегодня", tone: "warn" };
  if (s.days_left === 1) return { text: "завтра", tone: "warn" };
  return { text: `до ${shortDate(s.next_due_on)}`, tone: "muted" };
}

function PhotoPanel() {
  const status = useApi<PhotoStatus[]>("/photo-inspections/status");
  return (
    <>
      <Async loading={status.loading} error={status.error} data={status.data} empty="Водителей с машинами нет">
        {(all) => {
          const late = all.filter((s) => s.overdue_days > 0).sort((a, b) => b.overdue_days - a.overdue_days);
          const next = all
            .filter((s) => s.overdue_days === 0)
            .sort((a, b) => (a.days_left ?? 0) - (b.days_left ?? 0) || a.next_due_on.localeCompare(b.next_due_on));
          return (
            <>
              <div className="side-section">Не отправили{late.length ? ` · ${late.length}` : ""}</div>
              {late.length ? (
                <ul className="side-list">
                  {late.map((s) => (
                    <li key={s.driver_id} className="side-item">
                      <div className="side-item-top">
                        <Link to={`/drivers/${s.driver_id}`}>{s.driver_name}</Link>
                        <span className="muted side-sub">{s.car_plate}</span>
                      </div>
                      <div className="tone-bad side-sub">просрочен на {s.overdue_days} дн.</div>
                    </li>
                  ))}
                </ul>
              ) : (
                <div className="tone-ok side-sub">все отправили вовремя</div>
              )}
              <div className="side-section">Следующие по графику</div>
              {next.length ? (
                <ul className="side-list">
                  {next.map((s) => {
                    const due = dueText(s);
                    return (
                      <li key={s.driver_id} className="side-item">
                        <div className="side-item-top">
                          <Link to={`/drivers/${s.driver_id}`}>{s.driver_name}</Link>
                          <span className="muted side-sub">{s.car_plate}</span>
                        </div>
                        <div className={`tone-${due.tone} side-sub`}>{due.text}</div>
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <div className="muted side-sub">в ближайшие дни никого</div>
              )}
            </>
          );
        }}
      </Async>
    </>
  );
}

const SIDE_TABS = [
  { key: "fines", label: "Неоплаченные штрафы" },
  { key: "today", label: "Оплаты на сегодня" },
  { key: "photo", label: "Отчёты (фотоконтроль)" },
] as const;
type SideTab = (typeof SIDE_TABS)[number]["key"];

// Правая часть: три списка табами, по умолчанию — штрафы.
function SideTabs({ plates }: { plates: Map<number, string> }) {
  const [tab, setTab] = useState<SideTab>("fines");
  return (
    <Card>
      <div className="tabs side-tabs" role="tablist">
        {SIDE_TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            id={`side-tab-${t.key}`}
            aria-controls="side-tabpanel"
            aria-selected={tab === t.key}
            className={tab === t.key ? "active" : ""}
            onClick={() => setTab(t.key)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id="side-tabpanel" aria-labelledby={`side-tab-${tab}`}>
        {tab === "fines" && <FinesPanel plates={plates} />}
        {tab === "today" && <TodayPanel />}
        {tab === "photo" && <PhotoPanel />}
      </div>
    </Card>
  );
}

// Главная: слева карусели машин и водителей — ровно по три карточки в ряд,
// справа на всю оставшуюся ширину — табы: штрафы, оплаты на сегодня, отчёты.
// На узком экране правая часть уходит под левую.
export default function Dashboard() {
  const cars = useApi<CarOverview[]>("/cars/overview");
  const drivers = useApi<DriverOverview[]>("/drivers/overview?active=true");
  const plates = new Map((cars.data ?? []).map((c) => [c.id, c.plate]));

  return (
    <div className="dash-grid">
      <div className="dash-main">
        <Carousel
          title="Машины"
          count={cars.data?.length}
          action={
            <Link className="btn-soft" to="/cars?add=1">
              + Добавить машину
            </Link>
          }
        >
          {cars.loading && !cars.data ? <div className="muted">Загрузка…</div> : null}
          {cars.error && <div className="error">Ошибка: {cars.error}</div>}
          {cars.data?.map((c) => <CarCard key={c.id} c={c} />)}
        </Carousel>
        <Carousel
          title="Водители"
          count={drivers.data?.length}
          action={
            <Link className="btn-soft" to="/drivers?invite=1">
              + Добавить водителя
            </Link>
          }
        >
          {drivers.loading && !drivers.data ? <div className="muted">Загрузка…</div> : null}
          {drivers.error && <div className="error">Ошибка: {drivers.error}</div>}
          {drivers.data?.map((d) => <DriverCard key={d.id} d={d} />)}
        </Carousel>
      </div>
      <aside className="dash-side">
        <SideTabs plates={plates} />
      </aside>
    </div>
  );
}
