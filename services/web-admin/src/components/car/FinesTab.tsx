import { useApi } from "../../lib/hooks";
import { api } from "../../lib/api";
import { Link } from "react-router-dom";
import { money } from "../../lib/carStatus";
import { fineTitle, payNow } from "../../lib/fines";
import { NewFine } from "../NewFine";
import { useFleetNames } from "../../pages/Fines";
import { ActionButton, Async, fmtDate } from "../ui";
import type { Fine } from "../../lib/types";

export default function FinesTab({ carId }: { carId: string }) {
  const fines = useApi<Fine[]>(`/cars/${carId}/fines`);
  const { driverById } = useFleetNames();
  return (
    <>
      <div className="tab-tools">
        <NewFine carId={carId} drivers={[...driverById.values()]} onCreated={fines.reload} />
      </div>
      <Async loading={fines.loading} error={fines.error} data={fines.data} empty="Штрафов нет">
      {(rows) => (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Нарушение</th><th>Сумма</th><th>Выписан</th><th>Статус</th><th>Оплачен</th><th></th></tr></thead>
            <tbody>
              {rows.map((f) => (
                <tr key={f.id} className={f.paid_at ? "" : "overdue"}>
                  <td><Link to={`/fines/${f.id}`}>{fineTitle(f)}</Link></td>
                  <td>{money(payNow(f))}</td>
                  <td>{fmtDate(f.issued_at)}</td>
                  <td>{f.status === "paid" ? "оплачен" : "не оплачен"}</td>
                  <td>{f.paid_at ? fmtDate(f.paid_at) : "нет"}</td>
                  <td className="row-actions">
                    {!f.paid_at && (
                      <ActionButton perm="fines" icon="paid" label="Отметить оплаченным" onAction={() => api.post(`/fines/${f.id}/pay`)} onDone={fines.reload} />
                    )}
                    <ActionButton perm="fines"
                      icon="trash"
                      label="Удалить штраф"
                      confirm="Удалить штраф?"
                      danger
                      onAction={() => api.del(`/fines/${f.id}`)}
                      onDone={fines.reload}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      </Async>
    </>
  );
}
