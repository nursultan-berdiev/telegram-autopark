import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useApi } from "../lib/hooks";
import { Async } from "../components/ui";
import CarCard from "../components/CarCard";
import AddCarForm from "../components/AddCarForm";
import type { CarOverview } from "../lib/types";
import { useCan } from "../lib/auth";

export default function Cars() {
  const overview = useApi<CarOverview[]>("/cars/overview");
  // ?add=1 — пришли с кнопки «Добавить машину» на дашборде: форма сразу открыта.
  const [params] = useSearchParams();
  const [adding, setAdding] = useState(params.get("add") === "1");
  const canCars = useCan("cars");

  return (
    <>
      <div className="cars-head">
        <h1>Машины</h1>
        {canCars && <button onClick={() => setAdding((a) => !a)}>{adding ? "Скрыть" : "+ Добавить машину"}</button>}
      </div>
      {adding && canCars && (
        <AddCarForm
          onAdded={() => {
            setAdding(false);
            overview.reload();
          }}
        />
      )}
      <Async loading={overview.loading} error={overview.error} data={overview.data} empty="Машин пока нет">
        {(cars) => (
          <div className="car-grid">
            {cars.map((c) => (
              <CarCard key={c.id} c={c} />
            ))}
          </div>
        )}
      </Async>
    </>
  );
}
