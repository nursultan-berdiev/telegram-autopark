import { useState } from "react";
import { api } from "../lib/api";
import { useApi } from "../lib/hooks";
import { ActionButton, Async, Card, fmtDate } from "../components/ui";
import { scheduleText } from "../lib/periodic";
import type { PeriodicTask } from "../lib/types";
import { useCan } from "../lib/auth";
import { EditTools, Field, InlineError, useInline } from "../components/Inline";
import { IconButton } from "../components/icons";

type PeriodType = "interval" | "crontab";

function NewTask({ catalog, onDone, onClose }: { catalog: Record<string, string>; onDone: () => void; onClose: () => void }) {
  const [name, setName] = useState("");
  const [task, setTask] = useState("");
  const [period, setPeriod] = useState<PeriodType>("interval");
  // Не interval: имя затеняло бы глобальный window.setInterval.
  const [intervalSeconds, setIntervalSeconds] = useState("3600");
  const [crontab, setCrontab] = useState("0 9 * * *");
  const [enabled, setEnabled] = useState(true);

  // Сервер (validate_period) отвергает интервал < 60 и дробный — гейтим так же,
  // чтобы кнопка не была активна на заведомо отказном вводе.
  const n = Number(intervalSeconds);
  const intervalOk = period === "interval" && Number.isInteger(n) && n >= 60;
  const crontabOk = period === "crontab" && crontab.trim().length > 0;
  const canCreate = name.trim().length > 0 && task.length > 0 && (intervalOk || crontabOk);

  const create = async () => {
    await api.post<PeriodicTask>("/periodic-tasks", {
      name: name.trim(),
      task,
      enabled,
      ...(period === "interval"
        ? { interval_seconds: Number(intervalSeconds) }
        : { crontab: crontab.trim() }),
    });
    setName("");
    setTask("");
    return "Расписание создано";
  };

  return (
    <Card title="Новое расписание" className="editing" actions={<IconButton icon="close" label="Закрыть" onClick={onClose} />}>
      <div className="task-form">
        <label>Название</label>
        <input className="field" value={name} onChange={(e) => setName(e.target.value)} />

        <label>Задача</label>
        <select className="field" value={task} onChange={(e) => setTask(e.target.value)}>
          <option value="">— выберите —</option>
          {Object.entries(catalog).map(([key, label]) => (
            <option key={key} value={key}>{label}</option>
          ))}
        </select>

        <label>Период</label>
        <div className="period-row">
          <label className="radio">
            <input
              type="radio"
              checked={period === "interval"}
              onChange={() => setPeriod("interval")}
            />{" "}
            интервал, с
          </label>
          <input
            className="field field-sm"
            type="number"
            min={60}
            step={1}
            value={intervalSeconds}
            disabled={period !== "interval"}
            onChange={(e) => setIntervalSeconds(e.target.value)}
          />
          <label className="radio">
            <input
              type="radio"
              checked={period === "crontab"}
              onChange={() => setPeriod("crontab")}
            />{" "}
            crontab
          </label>
          <input
            className="field field-sm"
            value={crontab}
            disabled={period !== "crontab"}
            onChange={(e) => setCrontab(e.target.value)}
          />
        </div>

        <label>Включить</label>
        <label className="radio">
          <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />{" "}
          запускать по расписанию
        </label>
      </div>
      <div className="actions-row">
        {canCreate ? (
          <ActionButton perm="settings" label="Создать" onAction={create} onDone={onDone} />
        ) : (
          <button disabled>Создать</button>
        )}
      </div>
    </Card>
  );
}

// Строка расписания: название и период правятся на месте; запуск, вкл/выкл и
// удаление — значками.
function TaskRow({ t, label, onChanged }: { t: PeriodicTask; label: string; onChanged: () => void }) {
  const can = useCan("settings");
  const cron = t.crontab != null;
  const ed = useInline(
    { name: t.name, period: cron ? t.crontab ?? "" : t.interval_seconds != null ? String(Math.round(t.interval_seconds / 60)) : "" },
    async (changed) => {
      const body: Record<string, unknown> = {};
      if ("name" in changed) body.name = changed.name.trim();
      if ("period" in changed) {
        if (cron) body.crontab = changed.period.trim();
        else {
          const minutes = Number(changed.period);
          if (!Number.isInteger(minutes) || minutes < 1) throw new Error("период — целое число минут");
          body.interval_seconds = minutes * 60;
        }
      }
      await api.patch(`/periodic-tasks/${t.id}`, body);
      onChanged();
    },
  );
  const [toggling, setToggling] = useState(false);
  const toggle = async () => {
    setToggling(true);
    try {
      await api.patch(`/periodic-tasks/${t.id}`, { enabled: !t.enabled });
      onChanged();
    } finally {
      setToggling(false);
    }
  };
  return (
    <tr className={ed.editing ? "editing" : undefined}>
      <td>
        <Field ed={ed} name="name" view={t.name} placeholder="Название" autoFocus />
      </td>
      <td>{label}</td>
      <td>
        <Field ed={ed} name="period" view={scheduleText(t)} placeholder={cron ? "мин час день месяц день_недели" : "каждые N минут"} />
        <InlineError ed={ed} />
      </td>
      <td>
        <label className="switch-line" title={t.enabled ? "Выключить" : "Включить"}>
          <input type="checkbox" className="switch" checked={t.enabled} disabled={!can || toggling} onChange={toggle} />
          <span className="muted line-sub">{t.enabled ? "вкл" : "выкл"}</span>
        </label>
      </td>
      <td>{fmtDate(t.last_run_at)}</td>
      <td>{t.total_run_count}</td>
      <td>
        <div className="row-actions">
        <EditTools ed={ed} can={can} label="Изменить название и период" />
        {!ed.editing && (
          <>
            <ActionButton
              perm="settings"
              icon="play"
              label="Запустить сейчас"
              confirm="Поставить задачу в очередь сейчас?"
              onAction={async () => {
                await api.post(`/periodic-tasks/${t.id}/run`);
                return "в очереди";
              }}
            />
            <ActionButton perm="settings" icon="trash" label="Удалить расписание" confirm="Удалить расписание?" danger onAction={() => api.del(`/periodic-tasks/${t.id}`)} onDone={onChanged} />
          </>
        )}
        </div>
      </td>
    </tr>
  );
}

// Вкладка «Автоматизации» в настройках: задачи по всему парку, не по машине.
export default function Periodic() {
  const can = useCan("settings");
  const tasks = useApi<PeriodicTask[]>("/periodic-tasks");
  const catalog = useApi<Record<string, string>>("/periodic-tasks/catalog");
  const labels = catalog.data ?? {};
  const [adding, setAdding] = useState(false);

  return (
    <>
      {catalog.data && can && adding && (
        <NewTask
          catalog={catalog.data}
          onDone={() => {
            setAdding(false);
            tasks.reload();
          }}
          onClose={() => setAdding(false)}
        />
      )}

      <Card
        title="Расписания"
        actions={can && !adding ? <IconButton icon="plus" label="Новое расписание" tone="primary" onClick={() => setAdding(true)} /> : undefined}
      >
        <Async loading={tasks.loading} error={tasks.error} data={tasks.data} empty="Расписаний нет">
          {(rows) => (
            <table>
              <thead>
                <tr>
                  <th>Название</th><th>Задача</th><th>Период</th><th>Статус</th>
                  <th>Последний запуск</th><th>Прогонов</th><th></th>
                </tr>
              </thead>
              <tbody>
                {rows.map((t) => (
                  <TaskRow key={t.id} t={t} label={labels[t.task] ?? t.task} onChanged={tasks.reload} />
                ))}
              </tbody>
            </table>
          )}
        </Async>
      </Card>
    </>
  );
}
