import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../lib/api";
import { useApi } from "../lib/hooks";
import { useCan } from "../lib/auth";
import { ActionButton, Card, ErrorBox, Loading } from "../components/ui";
import { MediaImage } from "../components/Media";
import { ToneChip } from "../components/listing";
import { RecalcPanel } from "../components/Recalc";
import { EditTools, Field, InlineError, Row, toLocalInput, useInline } from "../components/Inline";
import { money } from "../lib/carStatus";
import { whenText } from "../lib/dates";
import type { PaymentAdmin } from "../lib/types";
import { PaymentSum, paymentState } from "./Payments";

function Receipt({ p }: { p: PaymentAdmin }) {
  const src = `/api/media/payment-receipt/${p.id}`;
  if (p.receipt_kind === "cash") return <div className="receipt-empty muted">Наличные: чека нет, оплату записали в админке.</div>;
  if (!p.receipt_file_id) return <div className="receipt-empty muted">Чек не приложен — оплата внесена без фото.</div>;
  if (p.receipt_kind === "document") {
    return (
      <a className="btn-soft" href={src} target="_blank" rel="noopener noreferrer">
        Открыть чек (документ)
      </a>
    );
  }
  return (
    <a href={src} target="_blank" rel="noopener noreferrer" className="receipt-frame" title="Открыть в полном размере">
      <MediaImage kind="payment-receipt" refId={p.id} alt="Чек оплаты" className="receipt-img" fallback={<div className="receipt-empty muted">Чек не загрузился — Telegram не отдал файл.</div>} />
    </a>
  );
}

// «Сверка с чеком»: записанная сумма рядом с распознанной; карандаш — и сумма
// с датой правятся прямо здесь.
function Reconcile({ p, onSaved }: { p: PaymentAdmin; onSaved: (p: PaymentAdmin) => void }) {
  const can = useCan("payments");
  const cash = p.receipt_kind === "cash";
  const aiDiffers = p.recognized_amount != null && Number(p.recognized_amount) !== Number(p.amount);
  const ed = useInline({ amount: String(Number(p.amount)), paid_at: toLocalInput(p.paid_at), note: p.note ?? "" }, async (changed) => {
    const body: Record<string, unknown> = {};
    if ("amount" in changed) {
      const value = Number(changed.amount.replace(",", "."));
      if (!Number.isFinite(value) || value <= 0) throw new Error("сумма должна быть больше нуля");
      body.amount = value.toFixed(2);
    }
    if ("paid_at" in changed) body.paid_at = changed.paid_at ? new Date(changed.paid_at).toISOString() : null;
    if ("note" in changed) body.note = changed.note.trim() || null;
    onSaved(await api.patch<PaymentAdmin>(`/payments/${p.id}`, body));
  });
  return (
    <Card title={cash ? "Наличные" : "Сверка с чеком"} className={ed.editing ? "editing" : undefined} actions={<EditTools ed={ed} can={can} label="Исправить сумму, дату или комментарий" />}>
      <dl className="facts-list fine-facts">
        <dt>Записано</dt>
        <dd>
          <Field ed={ed} name="amount" type="decimal" placeholder="Сумма, сом" autoFocus view={<PaymentSum p={p} />} />
        </dd>
        {!cash && (
          <Row
            ed={ed}
            label="Распознал ИИ"
            lock="Результат распознавания чека — как его прочитал ИИ, не правится"
            view={
              <span className={aiDiffers ? "tone-warn" : undefined}>
                {p.recognized_amount != null ? money(p.recognized_amount) : null}
                {aiDiffers && <span className="line-sub"> · отличается от записанной суммы</span>}
              </span>
            }
          />
        )}
        <Row ed={ed} label={cash ? "Когда отдал" : "Дата по чеку"} name="paid_at" type="datetime-local" view={whenText(p.paid_at ?? p.recognized_paid_at)} />
        {p.recognized_note && <Row ed={ed} label="Заметка ИИ" lock="Заметка ИИ при распознавании чека" view={p.recognized_note} />}
        <Row
          ed={ed}
          label="Водитель"
          lock="Перенос оплаты на другого водителя сломал бы два графика — не поддерживается"
          view={<Link to={`/drivers/${p.driver_id}`}>{p.driver_name}</Link>}
        />
        <Row
          ed={ed}
          label="Машина"
          lock="Перенос оплаты на другого водителя сломал бы два графика — не поддерживается"
          view={p.car_id != null ? <Link to={`/cars/${p.car_id}`}>{p.car_plate}</Link> : null}
        />
        {cash ? (
          <Row ed={ed} label="Записал" lock="Ставится автоматически" view={p.created_by ? `tg ${p.created_by}` : null} />
        ) : (
          <Row ed={ed} label="Чек" lock="Чек прислал водитель — подменять его нельзя" view={p.receipt_file_id ? (p.receipt_kind === "document" ? "документ" : "фото") : null} />
        )}
        <Row ed={ed} label="Записана" lock="Служебная дата" view={whenText(p.created_at)} />
        <Row
          ed={ed}
          label="Было → стало"
          lock="История правки: ведётся автоматически"
          view={
            p.original_amount != null ? (
              <>
                было {money(p.original_amount)} → стало {money(p.amount)}
                <span className="muted line-sub"> · {whenText(p.edited_at)}{p.edited_by ? `, tg ${p.edited_by}` : ""}</span>
              </>
            ) : (
              <span className="tone-muted">сумму не исправляли</span>
            )
          }
        />
        <Row ed={ed} label={cash ? "Комментарий" : "Комментарий к правке"} name="note" type="textarea" placeholder={cash ? undefined : "Например: ИИ прочитал 1800 вместо 180"} view={p.note} />
      </dl>
      {ed.editing && <p className="muted hint inline-hint">Изменили сумму — после сохранения нажмите «Пересчитать» вверху страницы: он обновит график, просрочку и блокировку. Комментарий и дата пересчёта не требуют.</p>}
      {p.in_current_schedule === false && <p className="muted hint">Оплата внесена до текущих условий графика — её правка график не меняет.</p>}
      <InlineError ed={ed} />
    </Card>
  );
}

// Оплата: чек рядом с тем, что записано и что распознал ИИ; при ошибке — правка и «Пересчитать».
export default function PaymentDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const one = useApi<PaymentAdmin>(`/payments/${id}`);
  const [saved, setSaved] = useState<PaymentAdmin | null>(null);
  const p = saved ?? one.data;

  if (!p) {
    return (
      <>
        <Link to="/payments" className="back-link">
          ‹ Все оплаты
        </Link>
        {one.loading ? <Loading /> : <ErrorBox error={one.error ?? "оплата не найдена"} />}
      </>
    );
  }

  return (
    <>
      <Link to="/payments" className="back-link">
        ‹ Все оплаты
      </Link>
      <div className="fine-head">
        <h1 className="pay-title">
          Оплата <PaymentSum p={p} /> <ToneChip label={paymentState(p)} />
        </h1>
        <div className="muted">
          <Link to={`/drivers/${p.driver_id}`}>{p.driver_name}</Link>
          {p.car_plate ? (
            <>
              {" · "}
              <Link to={`/cars/${p.car_id}`}>{p.car_plate}</Link>
            </>
          ) : null}
          {" · записана "}
          {whenText(p.created_at)}
        </div>
        {p.receipt_kind === "cash" && (
          <div className="actions-row">
            <ActionButton
              perm="payments"
              icon="trash"
              label="Удалить наличные"
              confirm={`Удалить оплату ${money(p.amount)}? Сумма вернётся в долг, и при просрочке включится блокировка.`}
              danger
              onAction={() => api.del(`/payments/${p.id}`)}
              onDone={() => nav(`/drivers/${p.driver_id}`)}
            />
          </div>
        )}
      </div>

      <RecalcPanel
        key={p.edited_at ?? "plain"}
        driverId={p.driver_id}
        pending={p.needs_recalc ? 1 : 0}
        onDone={() => setSaved({ ...p, needs_recalc: false })}
      />

      <div className="fine-layout">
        <Card title="Чек">
          <Receipt p={p} />
        </Card>
        <div className="fine-col">
          <Reconcile p={p} onSaved={setSaved} />
          <Link className="btn-soft" to={`/payments?driver=${p.driver_id}`}>
            Все оплаты водителя
          </Link>
        </div>
      </div>
    </>
  );
}
