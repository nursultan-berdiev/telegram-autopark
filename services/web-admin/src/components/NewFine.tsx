// Новый ручной штраф прямо на странице: плюс в шапке раскрывает строку с полями,
// галочка создаёт, крестик (или Esc) закрывает.
import { useState } from "react";
import { api } from "../lib/api";
import { useCan } from "../lib/auth";
import { buildFineCreate, type NewFineForm } from "../lib/fines";
import { toLocalInput } from "./Inline";
import { IconButton } from "./icons";
import type { CarOverview, DriverOverview, Fine } from "../lib/types";

const blank = (carId: string): NewFineForm => ({
  car_id: carId,
  driver_id: "",
  amount: "",
  issued_at: toLocalInput(new Date().toISOString()),
  external_ref: "",
  note: "",
});

export function NewFine({
  carId,
  cars,
  drivers,
  onCreated,
}: {
  carId?: string; // на странице машины она фиксирована
  cars?: CarOverview[];
  drivers: DriverOverview[];
  onCreated: (f: Fine) => void;
}) {
  const can = useCan("fines");
  const [open, setOpen] = useState(false);
  const [v, setV] = useState<NewFineForm>(blank(carId ?? ""));
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  if (!can) return null;
  if (!open) return <IconButton icon="plus" label="Добавить штраф вручную" onClick={() => setOpen(true)} />;

  const set = (k: keyof NewFineForm) => (e: { target: { value: string } }) => setV((s) => ({ ...s, [k]: e.target.value }));
  const close = () => {
    setOpen(false);
    setErr(null);
    setV(blank(carId ?? ""));
  };
  const save = async () => {
    setErr(null);
    const car = carId ?? v.car_id;
    if (!car) {
      setErr("Выберите машину");
      return;
    }
    setBusy(true);
    try {
      const created = await api.post<Fine>(`/cars/${car}/fines`, buildFineCreate(v));
      close();
      onCreated(created);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  const keys = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") close();
    if (e.key === "Enter") {
      e.preventDefault();
      void save();
    }
  };
  const field = (k: keyof NewFineForm, placeholder: string, type = "text", extra?: object) => (
    <input className="inline-input" type={type} value={v[k] ?? ""} onChange={set(k)} onKeyDown={keys} placeholder={placeholder} aria-label={placeholder} disabled={busy} {...extra} />
  );
  return (
    <div className="new-fine editing" onKeyDown={(e) => e.key === "Escape" && close()}>
      <div className="new-fine-fields">
        {!carId && (
          <select className="inline-input" value={v.car_id} onChange={set("car_id")} aria-label="Машина" disabled={busy} autoFocus>
            <option value="">Машина…</option>
            {(cars ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.plate}
              </option>
            ))}
          </select>
        )}
        <select className="inline-input" value={v.driver_id} onChange={set("driver_id")} aria-label="Водитель" disabled={busy}>
          <option value="">Водитель — кто ездил в тот день</option>
          {drivers.map((d) => (
            <option key={d.id} value={d.id}>
              {d.full_name}
              {d.active ? "" : " (уволен)"}
            </option>
          ))}
        </select>
        {field("amount", "Сумма, сом", "text", { inputMode: "decimal", autoFocus: Boolean(carId) })}
        {field("issued_at", "Дата нарушения", "datetime-local")}
        {field("external_ref", "Номер постановления")}
        {field("note", "Примечание")}
      </div>
      <span className="edit-tools">
        <IconButton icon="check" label="Создать штраф (Enter)" tone="primary" onClick={() => void save()} disabled={busy} />
        <IconButton icon="close" label="Отменить (Esc)" onClick={close} disabled={busy} />
      </span>
      {err && <div className="error inline-err">{err}</div>}
    </div>
  );
}
