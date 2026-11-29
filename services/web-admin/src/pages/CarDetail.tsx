import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useApi } from "../lib/hooks";
import { api } from "../lib/api";
import { useCan } from "../lib/auth";
import { EditTools, Field, InlineError, LockNote, Row, useInline } from "../components/Inline";
import { dayStr, expiry, FUEL_TYPES, optionLabel, toInput, toPatch, TRANSMISSIONS, withEmpty, type Kind } from "../lib/fields";
import { ActionButton, Async, Card, fmtDate } from "../components/ui";
import { ToneLine } from "../components/CarPhoto";
import Collapsible from "../components/Collapsible";
import DocumentList from "../components/DocumentList";
import Automations from "../components/car/Automations";
import EngineCommands from "../components/car/EngineCommands";
import FinesTab from "../components/car/FinesTab";
import Gallery from "../components/car/Gallery";
import InspectionPanel from "../components/car/InspectionPanel";
import MaintenanceCard from "../components/car/MaintenanceCard";
import PaymentsTab from "../components/car/PaymentsTab";
import TrackerCard from "../components/car/TrackerCard";
import { engine, lastPayment, paymentDue, type Line } from "../lib/carStatus";
import type { Car, CarOverview, CarState, Command, CommandResult, Maintenance, PhotoInspection } from "../lib/types";

function trackerLine(s: CarState | null): Line {
  if (!s) return { text: "—", tone: "muted" };
  const link = s.online ? "на связи" : "нет связи";
  return { text: s.last_ts ? `${link} · точка ${fmtDate(s.last_ts)}` : link, tone: s.online ? "ok" : "muted" };
}

function finesLine(c: CarOverview): Line {
  return c.unpaid_fines > 0
    ? { text: `неоплаченных: ${c.unpaid_fines}`, tone: "bad" }
    : { text: "неоплаченных нет", tone: "ok" };
}

function serviceLine(items: Maintenance[] | null): Line {
  if (!items) return { text: "—", tone: "muted" };
  if (!items.length) return { text: "не настроено", tone: "muted" };
  const late = items.filter((m) => m.over_km != null && Number(m.over_km) > 0);
  if (late.length) return { text: `просрочено: ${late.map((m) => m.type).join(", ")}`, tone: "bad" };
  return { text: "в норме", tone: "ok" };
}

// Шапка машины: номер и марка правятся прямо здесь — карандаш, поля, галочка.
function CarHead({
  c,
  onSaved,
  onDeleted,
  sendCommand,
  refreshEngine,
}: {
  c: CarOverview;
  onSaved: () => void;
  onDeleted: () => void;
  sendCommand: (type: "engine_block" | "engine_unblock") => Promise<string>;
  refreshEngine: () => void;
}) {
  const canCars = useCan("cars");
  const canEngine = useCan("engine");
  const ed = useInline({ plate: c.plate, model: c.model ?? "" }, async (changed) => {
    await api.patch(`/cars/${c.id}`, changed);
    onSaved();
  });
  return (
    <>
      <div className={`car-page-head${ed.editing ? " editing" : ""}`}>
        <h1>
          <Field ed={ed} name="plate" view={c.plate} placeholder="Госномер" className="inline-h1" autoFocus />
        </h1>
        <span className="car-model">
          <Field ed={ed} name="model" view={c.model ?? "марка не указана"} placeholder="Марка и модель" />
        </span>
        <EditTools ed={ed} can={canCars} label="Изменить номер и марку" />
        {c.open_alerts > 0 && !ed.editing && (
          <Link className="chip warn" to="/journals?tab=alerts">
            Алерты: {c.open_alerts}
          </Link>
        )}
        <div className="actions-row">
          {canEngine && (
            <>
              <ActionButton
                label="Заблокировать двигатель"
                confirm="Заблокировать двигатель? На едущей машине блокировка взведётся и сработает на ближайшей безопасной остановке."
                danger
                onAction={() => sendCommand("engine_block")}
                onDone={refreshEngine}
              />
              <ActionButton
                label="Разблокировать"
                confirm="Разблокировать двигатель?"
                onAction={() => sendCommand("engine_unblock")}
                onDone={refreshEngine}
              />
            </>
          )}
          {canCars && c.status === "free" && (
            <ActionButton
              icon="trash"
              label="Удалить машину"
              confirm="Удалить машину? Доступно только для свободной машины без истории."
              danger
              onAction={() => api.del(`/cars/${c.id}`)}
              onDone={onDeleted}
            />
          )}
        </div>
      </div>
      {ed.editing && <p className="muted hint inline-hint">Позицию, пробег и связь ведёт Traccar — их здесь не правят. Имя устройства в самом Traccar не меняется.</p>}
      <InlineError ed={ed} />
    </>
  );
}

const CAR_KINDS: Record<string, Kind> = { year: "number", osago_until: "date" };
const CAR_LABELS: Record<string, string> = { year: "Год выпуска" };

// Паспорт машины: всё, что хранится о самой машине, правится прямо в блоке.
function CarPassport({ car, state, onSaved }: { car: Car; state: CarState | null; onSaved: () => void }) {
  const can = useCan("cars");
  const keys = ["year", "color", "vin", "sts_number", "registered_owner", "fuel_type", "transmission", "osago_until", "note"] as const;
  const ed = useInline(Object.fromEntries(keys.map((k) => [k, toInput(car[k])])), async (changed) => {
    await api.patch(`/cars/${car.id}`, toPatch(changed, CAR_KINDS, CAR_LABELS));
    onSaved();
  });
  const osago = expiry(car.osago_until);
  const traccar = "Ведёт Traccar по данным трекера — здесь не правится";
  return (
    <Card title="Паспорт машины" className={ed.editing ? "editing" : undefined} actions={<EditTools ed={ed} can={can} label="Изменить данные машины" />}>
      <dl className="facts-list">
        <Row ed={ed} label="Год выпуска" name="year" type="number" view={car.year} autoFocus />
        <Row ed={ed} label="Цвет" name="color" view={car.color} />
        <Row ed={ed} label="VIN / кузов" name="vin" view={car.vin} />
        <Row ed={ed} label="Техпаспорт №" name="sts_number" view={car.sts_number} />
        <Row ed={ed} label="Собственник по техпаспорту" name="registered_owner" view={car.registered_owner} />
        <Row ed={ed} label="Топливо" name="fuel_type" type="select" options={withEmpty(FUEL_TYPES)} view={optionLabel(FUEL_TYPES, car.fuel_type)} />
        <Row ed={ed} label="Коробка" name="transmission" type="select" options={withEmpty(TRANSMISSIONS)} view={optionLabel(TRANSMISSIONS, car.transmission)} />
        <Row ed={ed} label="ОСАГО до" name="osago_until" type="date" view={osago ? <span className={`tone-${osago.tone}`}>{osago.text}</span> : null} />
        <Row ed={ed} label="Заметка" name="note" type="textarea" view={car.note ? <span className="pre-line">{car.note}</span> : null} />
        <Row ed={ed} label="Статус" view={car.status === "free" ? "свободна" : "занята водителем"} lock="Следует за водителем: занимает приглашение, освобождает увольнение" />
        <Row ed={ed} label="Пробег" view={state?.odometer_km != null ? `${Math.round(Number(state.odometer_km)).toLocaleString("ru-RU")} км` : null} lock={traccar} />
        <Row ed={ed} label="Добавлена" view={dayStr(car.created_at)} lock="Дата добавления в систему — служебная" />
      </dl>
      <InlineError ed={ed} />
    </Card>
  );
}

export default function CarDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  // Шапка и факты — та же карточка, что на главной: подписи совпадают один в один.
  const overview = useApi<CarOverview[]>("/cars/overview");
  const details = useApi<Car>(`/cars/${id}`);
  const state = useApi<CarState>(`/cars/${id}/state`);
  const commands = useApi<Command[]>(`/cars/${id}/commands`);
  const inspections = useApi<PhotoInspection[]>(`/cars/${id}/photo-inspections?limit=200`);
  const maintenance = useApi<Maintenance[]>(`/cars/${id}/maintenance`);
  const [picked, setPicked] = useState<number | null>(null);
  const canCars = useCan("cars");
  const car = overview.data?.find((c) => String(c.id) === id) ?? null;
  const list = inspections.data ?? [];
  const shown = list.find((i) => i.id === picked) ?? list[0] ?? null;

  const refreshEngine = () => {
    overview.reload();
    state.reload();
    commands.reload();
  };

  // Возвращает строку-инфо (показывается у кнопки) или бросает ошибку.
  const sendCommand = async (type: "engine_block" | "engine_unblock") => {
    const res = await api.post<CommandResult>(`/cars/${id}/commands`, {
      type,
      arm_if_unsafe: type === "engine_block",
    });
    if (res.ok) return "Команда отправлена";
    const st = res.command.status;
    if (st === "armed") return "Взведено — сработает на безопасной остановке";
    if (st === "sent" || st === "acked" || st === "unconfirmed") return "Команда уже в работе";
    // Отказ гейта (blocked_by_safety) и т.п. — реальная неудача.
    throw new Error(res.reason ?? "команда не выполнена");
  };

  return (
    <>
      <p className="back">
        <Link to="/cars">← К машинам</Link>
      </p>
      <Async loading={overview.loading} error={overview.error} data={car} empty="Машина не найдена">
        {(c) => (
          <>
            <CarHead
              c={c}
              onSaved={() => {
                overview.reload();
                details.reload();
              }}
              onDeleted={() => navigate("/cars")}
              sendCommand={sendCommand}
              refreshEngine={refreshEngine}
            />

            <div className="car-layout">
              <div className="car-col">
                <Card>
                  <Gallery car={c} inspection={shown} jump={picked != null} canEdit={canCars} onPhotoChanged={overview.reload} />
                </Card>
                <InspectionPanel car={c} list={list} selectedId={shown?.id ?? null} onSelect={setPicked} />
              </div>
              <div className="car-col">
                <Card title="Коротко о машине">
                  <dl className="facts-list">
                    <dt>Водитель</dt>
                    <dd>
                      {c.driver_id ? (
                        <Link to={`/drivers/${c.driver_id}`}>{c.driver_name ?? "водитель без имени"}</Link>
                      ) : (
                        <span className="tone-muted">свободна</span>
                      )}
                    </dd>
                    <dt>Оплата</dt>
                    <dd>
                      <ToneLine line={lastPayment(c)} />
                      <ToneLine line={paymentDue(c)} sub />
                    </dd>
                    <dt>Двигатель</dt>
                    <dd>
                      <ToneLine line={engine(c)} />
                    </dd>
                    <dt>Трекер</dt>
                    <dd>
                      <ToneLine line={trackerLine(state.data)} />
                    </dd>
                    <dt>Штрафы</dt>
                    <dd>
                      <ToneLine line={finesLine(c)} />
                    </dd>
                    <dt>ТО</dt>
                    <dd>
                      <ToneLine line={serviceLine(maintenance.data)} />
                    </dd>
                  </dl>
                </Card>
                {details.data && (
                  <CarPassport
                    car={details.data}
                    state={state.data}
                    onSaved={() => {
                      details.reload();
                      overview.reload();
                    }}
                  />
                )}
                <DocumentList
                  carId={c.id}
                  title="Документы машины"
                  hint={<p className="muted hint">Водитель машины видит их в боте. Общие документы парка — в «Настройках».</p>}
                />
              </div>
            </div>

            <div className="collapsibles">
              <Collapsible title={c.unpaid_fines > 0 ? `Штрафы · неоплаченных ${c.unpaid_fines}` : "Штрафы"}>
                <FinesTab carId={id!} />
              </Collapsible>
              <Collapsible title="Оплаты">
                <PaymentsTab carId={id!} />
              </Collapsible>
              <Collapsible title="ТО и автоматизации">
                <MaintenanceCard carId={id!} />
                <Automations car={c} />
              </Collapsible>
              <Collapsible title="Трекер и команды двигателя">
                <Card title="Где машина" actions={<LockNote reason="Связь, зажигание и координаты присылает трекер через Traccar — здесь не правятся" />}>
                  <Async loading={state.loading} error={state.error} data={state.data}>
                    {(s) => (
                      <dl className="kv">
                        <dt>На связи</dt><dd>{s.online ? "да" : "нет"}</dd>
                        <dt>Зажигание</dt><dd>{s.ignition == null ? "—" : s.ignition ? "вкл" : "выкл"}</dd>
                        <dt>Координаты</dt>
                        <dd>{s.lat != null && s.lon != null ? `${s.lat.toFixed(5)}, ${s.lon.toFixed(5)}` : "—"}</dd>
                        <dt>Последняя точка</dt><dd>{fmtDate(s.last_ts)}</dd>
                      </dl>
                    )}
                  </Async>
                </Card>
                <TrackerCard carId={id!} />
                <EngineCommands carId={id!} commands={commands} onChanged={refreshEngine} />
              </Collapsible>
            </div>
          </>
        )}
      </Async>
    </>
  );
}
