import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useApi } from "../lib/hooks";
import { api } from "../lib/api";
import { Async, Card } from "../components/ui";
import DriverCard from "../components/DriverCard";
import type { Car, DriverOverview, Invitation } from "../lib/types";
import { useCan } from "../lib/auth";

function InviteDriver() {
  const freeCars = useApi<Car[]>("/cars?free=true");
  const [carId, setCarId] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [invite, setInvite] = useState<Invitation | null>(null);

  const create = async () => {
    if (!carId) return;
    setBusy(true);
    setErr(null);
    setInvite(null);
    try {
      const inv = await api.post<Invitation>("/invitations", { car_id: Number(carId) });
      setInvite(inv);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Новый водитель">
      <Async loading={freeCars.loading} error={freeCars.error} data={freeCars.data} empty="Свободных машин нет">
        {(cars) => (
          <div className="form-row">
            <select value={carId} onChange={(e) => setCarId(e.target.value)}>
              <option value="">— выберите свободную машину —</option>
              {cars.map((c) => (
                <option key={c.id} value={c.id}>{c.plate}{c.model ? ` (${c.model})` : ""}</option>
              ))}
            </select>
            <button disabled={busy || !carId} onClick={create}>{busy ? "…" : "Создать приглашение"}</button>
            {err && <span className="error">{err}</span>}
          </div>
        )}
      </Async>
      {invite && (
        <p className="invite">
          Код приглашения: <code>{invite.code}</code> (действует {invite.ttl_label}). Передайте водителю — он
          вводит код в боте при регистрации.
        </p>
      )}
    </Card>
  );
}

export default function Drivers() {
  const [active, setActive] = useState(true);
  // ?invite=1 — пришли с кнопки «Добавить водителя» на дашборде: форма сразу открыта.
  const [params] = useSearchParams();
  const [inviting, setInviting] = useState(params.get("invite") === "1");
  const canDrivers = useCan("drivers");
  const list = useApi<DriverOverview[]>(`/drivers/overview?active=${active}`);

  return (
    <>
      <div className="cars-head">
        <h1>Водители</h1>
        <div className="head-actions">
          <div className="seg" role="group" aria-label="Какие водители">
            <button type="button" aria-pressed={active} className={active ? "active" : ""} onClick={() => setActive(true)}>
              Работают
            </button>
            <button type="button" aria-pressed={!active} className={!active ? "active" : ""} onClick={() => setActive(false)}>
              Уволенные
            </button>
          </div>
          {canDrivers && (
            <button type="button" onClick={() => setInviting((v) => !v)}>
              {inviting ? "Скрыть" : "+ Пригласить водителя"}
            </button>
          )}
        </div>
      </div>
      {inviting && canDrivers && <InviteDriver />}
      <Async loading={list.loading} error={list.error} data={list.data} empty={active ? "Работающих водителей нет" : "Уволенных нет"}>
        {(rows) => (
          <div className="car-grid">
            {rows.map((d) => (
              <DriverCard key={d.id} d={d} />
            ))}
          </div>
        )}
      </Async>
    </>
  );
}
