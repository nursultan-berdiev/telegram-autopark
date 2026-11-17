import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { useApi } from "../lib/hooks";
import { ActionButton, Async, Card } from "../components/ui";
import { useCan } from "../lib/auth";
import { EditTools, Field, InlineError, useInline } from "../components/Inline";
import { IconButton } from "../components/icons";
import { PARAMS, RULE_TYPES, SEVERITIES, buildParams, paramDefs, paramsText, paramsToForm, typeLabel } from "../lib/rules";
import type { CarOverview, Rule } from "../lib/types";

const ENABLED = [
  { value: "1", label: "включено" },
  { value: "0", label: "выключено" },
];

function sevLabel(s: string): string {
  return SEVERITIES.find((x) => x.value === s)?.label ?? s;
}

// Строка правила. rule=null — черновик новой строки: сразу в режиме правки.
function RuleRow({
  rule,
  cars,
  onChanged,
  onClose,
}: {
  rule: Rule | null;
  cars: CarOverview[];
  onChanged: () => void;
  onClose?: () => void;
}) {
  const can = useCan("settings");
  const type0 = rule?.type ?? RULE_TYPES[0].value;
  const initial: Record<string, string> = {
    // «new» гарантирует отличие от исходного: без него useInline не отправил бы нетронутую новую строку.
    new: "0",
    type: type0,
    car_id: rule?.car_id != null ? String(rule.car_id) : "",
    severity: rule?.severity ?? "warning",
    enabled: rule && !rule.enabled ? "0" : "1",
    ...paramsToForm(type0, rule?.params),
  };
  const ed = useInline(initial, async () => {
    const type = ed.value("type");
    const form: Record<string, string> = {};
    for (const d of paramDefs(type)) form[d.key] = ed.value(d.key);
    const body = {
      type,
      car_id: ed.value("car_id") ? Number(ed.value("car_id")) : null,
      severity: ed.value("severity"),
      enabled: ed.value("enabled") === "1",
      params: buildParams(type, form),
    };
    if (rule) await api.put(`/rules/${rule.id}`, body);
    else await api.post("/rules", body);
    onChanged();
  });

  const started = useRef(false);
  useEffect(() => {
    if (!rule && !started.current) {
      started.current = true;
      ed.start();
      ed.set("new", "1");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const seenEditing = useRef(false);
  useEffect(() => {
    // Черновик убираем, когда правка закончилась (отмена или сохранение), а не на первом рендере.
    if (ed.editing) seenEditing.current = true;
    else if (!rule && seenEditing.current) onClose?.();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ed.editing]);

  const [toggling, setToggling] = useState(false);
  const toggle = async () => {
    if (!rule) return;
    setToggling(true);
    try {
      await api.put(`/rules/${rule.id}`, {
        type: rule.type,
        car_id: rule.car_id,
        severity: rule.severity,
        params: rule.params,
        enabled: !rule.enabled,
      });
      onChanged();
    } finally {
      setToggling(false);
    }
  };

  const type = ed.editing ? ed.value("type") : type0;
  const car = rule?.car_id != null ? cars.find((c) => c.id === rule.car_id) : null;
  const carOptions = [{ value: "", label: "все машины" }, ...cars.map((c) => ({ value: String(c.id), label: c.plate }))];

  return (
    <tr className={ed.editing ? "editing" : undefined}>
      <td>
        <Field ed={ed} name="type" view={typeLabel(type0)} type="select" options={RULE_TYPES} />
      </td>
      <td>
        <Field ed={ed} name="car_id" view={rule?.car_id == null ? "все машины" : car?.plate ?? `машина ${rule.car_id}`} type="select" options={carOptions} />
      </td>
      <td>
        {ed.editing ? (
          <div className="rule-params">
            {(PARAMS[type] ?? []).map((d) => (
              <label key={d.key}>
                <span className="muted">{d.label}</span>
                <Field ed={ed} name={d.key} view={null} type="decimal" placeholder={d.label} />
              </label>
            ))}
          </div>
        ) : (
          rule && paramsText(rule)
        )}
        <InlineError ed={ed} />
      </td>
      <td>
        <Field ed={ed} name="severity" view={rule ? sevLabel(rule.severity) : ""} type="select" options={SEVERITIES} />
      </td>
      <td>
        {ed.editing ? (
          <Field ed={ed} name="enabled" view={null} type="select" options={ENABLED} />
        ) : (
          rule && (
            <label className="switch-line" title={rule.enabled ? "Выключить" : "Включить"}>
              <input type="checkbox" className="switch" checked={rule.enabled} disabled={!can || toggling} onChange={toggle} />
              <span className="muted line-sub">{rule.enabled ? "вкл" : "выкл"}</span>
            </label>
          )
        )}
      </td>
      <td>
        <div className="row-actions">
          <EditTools ed={ed} can={can} label="Изменить правило" />
          {rule && !ed.editing && (
            <ActionButton perm="settings" icon="trash" label="Удалить правило" confirm="Удалить правило?" danger onAction={() => api.del(`/rules/${rule.id}`)} onDone={onChanged} />
          )}
        </div>
      </td>
    </tr>
  );
}

// Вкладка «Правила» в настройках: когда движок заводит алерты.
export default function Rules() {
  const can = useCan("settings");
  const rules = useApi<Rule[]>("/rules");
  const cars = useApi<CarOverview[]>("/cars/overview");
  const [adding, setAdding] = useState(false);

  const table = (rows: Rule[]) => (
    <table>
      <thead>
        <tr><th>Тип</th><th>Область</th><th>Условие</th><th>Важность</th><th>Статус</th><th></th></tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <RuleRow key={r.id} rule={r} cars={cars.data ?? []} onChanged={rules.reload} />
        ))}
        {adding && (
          <RuleRow
            rule={null}
            cars={cars.data ?? []}
            onChanged={() => {
              setAdding(false);
              rules.reload();
            }}
            onClose={() => setAdding(false)}
          />
        )}
      </tbody>
    </table>
  );

  return (
    <Card title="Правила алертов" actions={can && !adding ? <IconButton icon="plus" label="Новое правило" tone="primary" onClick={() => setAdding(true)} /> : undefined}>
      {adding && rules.data ? (
        table(rules.data)
      ) : (
        <Async loading={rules.loading} error={rules.error} data={rules.data} empty="Правил нет">
          {table}
        </Async>
      )}
    </Card>
  );
}
