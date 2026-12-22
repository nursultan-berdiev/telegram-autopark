// Человеческие подписи для журналов и штрафов вместо внутренних кодов.
import { money, type Tone } from "./carStatus";
import { dayText } from "./dates";

export interface Label {
  text: string;
  tone: Tone;
}

export const ALERT_TYPE: Record<string, string> = {
  overdue_payment: "Просрочка оплаты",
  fines_count: "Много штрафов",
  maintenance_km: "Пора на ТО",
  command_unconfirmed: "Команда двигателю не подтверждена",
  odometer_untrusted: "Пробег трекера под сомнением",
  new_fine: "Новый штраф",
  armed_block_fired: "Сработала взведённая блокировка",
  armed_block_failed: "Взвод блокировки не отправлен",
  overdue_block_fired: "Блокировка за неоплату",
  overdue_unblock: "Разблокировка: долга за аренду нет",
  overdue_unblock_failed: "Разблокировка без долга не прошла",
  fines_block_fired: "Блокировка за штрафы",
  fines_unblock: "Разблокировка: штрафы погашены",
  fines_unblock_failed: "Разблокировка за штрафы не прошла",
  photo_inspection_overdue: "Пропущен фотоконтроль",
  photo_block_fired: "Блокировка за фотоконтроль",
  photo_unblock: "Разблокировка: фотоконтроль пройден",
  photo_unblock_failed: "Разблокировка за фотоконтроль не прошла",
};

export const SEVERITY: Record<string, Label> = {
  critical: { text: "критично", tone: "bad" },
  warning: { text: "внимание", tone: "warn" },
  info: { text: "к сведению", tone: "muted" },
};

export const ALERT_STATUS: Record<string, Label> = {
  open: { text: "открыт", tone: "warn" },
  acknowledged: { text: "принят", tone: "muted" },
  resolved: { text: "закрыт", tone: "ok" },
};

export const OUTBOUND_KIND: Record<string, string> = {
  digest: "Дайджест админу",
  reminder: "Напоминание об оплате",
  photo_reminder: "Напоминание о фотоконтроле",
  block_notice: "Уведомление о блокировке",
  announcement: "Объявление",
  overdue_warning: "Предупреждение о сроке",
};

export function outboundState(m: { sent_at: string | null; failed_at: string | null; cancelled_at: string | null }): Label {
  if (m.sent_at) return { text: "доставлено", tone: "ok" };
  if (m.failed_at) return { text: "не доставлено", tone: "bad" };
  if (m.cancelled_at) return { text: "отменено", tone: "muted" };
  return { text: "в очереди", tone: "warn" };
}

export function runState(r: { status: string; finished_at: string | null }): Label {
  if (r.status === "failed") return { text: "ошибка", tone: "bad" };
  if (r.status === "refused") return { text: "отказ сервиса", tone: "warn" };
  if (!r.finished_at) return { text: "идёт", tone: "warn" };
  return { text: "успешно", tone: "ok" };
}

// Имя задачи без модуля, если её нет в каталоге: «app.tasks.ping.ping» → «ping».
export function taskTitle(task: string, catalog: Record<string, string> | null): string {
  return catalog?.[task] ?? task.split(".").pop() ?? task;
}

// Аудит пишет шаблон маршрута (/cars/{car_id}), а не сам адрес — по нему и подписываем.
const AUDIT_ACTIONS: Record<string, string> = {
  "POST /cars": "Добавлена машина",
  "DELETE /cars/{car_id}": "Удалена машина",
  "POST /cars/{car_id}/commands": "Команда двигателю",
  "POST /cars/{car_id}/commands/{command_id}/cancel": "Отмена команды двигателю",
  "PUT /cars/{car_id}/tracker": "Привязан трекер",
  "DELETE /cars/{car_id}/tracker": "Отвязан трекер",
  "PUT /cars/{car_id}/maintenance": "Изменён интервал ТО",
  "POST /cars/{car_id}/maintenance/{mtype}/done": "Отмечено ТО",
  "POST /cars/{car_id}/fines": "Добавлен штраф",
  "POST /fines/{fine_id}/pay": "Штраф отмечен оплаченным",
  "DELETE /fines/{fine_id}": "Удалён штраф",
  "POST /fines/check": "Запущена проверка штрафов",
  "POST /fines/import": "Импорт штрафов",
  "POST /invitations": "Приглашение водителю",
  "POST /drivers/register": "Регистрация водителя",
  "POST /drivers/{driver_id}/fire": "Водитель уволен",
  "PUT /drivers/{driver_id}/schedule": "Изменён график оплат",
  "POST /drivers/{driver_id}/schedule/postpone": "Срок оплаты отложен",
  "POST /drivers/{driver_id}/schedule/clear-debt": "Отмечено «Долга нет»",
  "POST /drivers/{driver_id}/payments/cash": "Записаны наличные",
  "PATCH /payments/{payment_id}": "Исправлена оплата",
  "DELETE /payments/{payment_id}": "Удалены наличные",
  "POST /announcements": "Отправлено объявление",
  "DELETE /announcements/{announcement_id}": "Удалено объявление",
  "POST /documents": "Загружен документ",
  "DELETE /documents/{document_id}": "Удалён документ",
  "POST /periodic-tasks": "Добавлена автоматизация",
  "PATCH /periodic-tasks/{task_id}": "Изменена автоматизация",
  "DELETE /periodic-tasks/{task_id}": "Удалена автоматизация",
  "POST /periodic-tasks/{task_id}/run": "Автоматизация запущена вручную",
  "POST /assistant/query": "Вопрос ИИ-ассистенту",
  "POST /traccar/sso": "Открыта карта",
  "POST /admin/login-link": "Запрошена ссылка входа в админку",
  "POST /web-logout": "Выход из админки",
  "POST /alerts/{alert_id}/ack": "Алерт принят",
  "POST /alerts/{alert_id}/resolve": "Алерт закрыт",
};

export function auditAction(method: string, path: string): string {
  return AUDIT_ACTIONS[`${method} ${path}`] ?? `${method} ${path}`;
}

// Суть денежных действий: сколько и что стало со сроком.
export function auditDetail(params: Record<string, unknown> | null): string | null {
  if (!params) return null;
  if (params.due_from && params.due_to) {
    const off = Number(params.written_off);
    return `срок ${dayText(String(params.due_from))} → ${dayText(String(params.due_to))}${off > 0 ? `, списано ${money(off)}` : ""}`;
  }
  return params.amount != null ? money(String(params.amount)) : null;
}

export function auditResult(code: number): Label {
  if (code < 400) return { text: "выполнено", tone: "ok" };
  if (code < 500) return { text: `отказ · ${code}`, tone: "warn" };
  return { text: `сбой · ${code}`, tone: "bad" };
}

// Откуда пришёл штраф и кто его закрыл.
export const FINE_SOURCE: Record<string, string> = {
  tolom: "tolom.kg",
  carcheck: "carcheck.gov.kg",
  manual: "добавлен вручную",
};

export const PROTOCOL_KIND: Record<string, string> = {
  bg: "автофиксация «Безопасный город»",
  erpn: "протокол из электронного реестра",
};
