// Типы ответов core-api — только поля, которые рисуем в SPA-скелете.

// Разделы прав (app/domain/access.SECTIONS): правка выдаётся по каждому отдельно.
export type Section = "cars" | "drivers" | "payments" | "fines" | "engine" | "announcements" | "settings" | "map";

export interface WhoAmI {
  tg_user_id: number;
  is_admin: boolean;
  name: string | null;
  is_owner: boolean;
  permissions: Section[];
}

// GET /admin-users — управление доступом (только владелец).
export interface AccessSection {
  key: Section;
  label: string;
  hint: string;
}
export interface AdminUser {
  tg_user_id: number;
  name: string | null;
  is_owner: boolean;
  active: boolean;
  permissions: Section[];
  created_at: string | null;
  updated_at: string | null;
}
export interface AdminUsers {
  sections: AccessSection[];
  users: AdminUser[];
}

export interface Car {
  id: number;
  plate: string;
  model: string | null;
  status: string;
  driver_id: number | null;
  driver_name: string | null;
  created_at: string | null;
  photo_rev: string | null;
  year: number | null;
  color: string | null;
  vin: string | null;
  sts_number: string | null;
  registered_owner: string | null;
  fuel_type: string | null;
  transmission: string | null;
  osago_until: string | null;
  note: string | null;
}

// GET /cars/overview — карточка машины на главной (contracts.CarOverviewDTO).
export interface CarOverview {
  id: number;
  plate: string;
  model: string | null;
  status: string;
  has_photo: boolean;
  photo_rev: string | null;
  driver_id: number | null;
  driver_name: string | null;
  last_payment_at: string | null;
  last_payment_amount: string | null; // Decimal приходит строкой
  next_payment_due: string | null;
  payment_overdue_days: number;
  payment_debt: string;
  online: boolean;
  engine_blocked: boolean;
  block_status: string | null;
  block_source: string | null;
  last_inspection_at: string | null;
  inspection_due_on: string | null; // YYYY-MM-DD, день по часам парка
  inspection_overdue_days: number;
  inspection_days_left: number | null; // до срока по календарю парка; <0 — просрочен
  unpaid_fines: number;
  open_alerts: number;
}

// GET /cars/{id}/payments — оплата в истории машины (contracts.CarPaymentDTO).
export interface CarPayment {
  id: number;
  driver_id: number;
  driver_name: string | null;
  amount: string;
  paid_at: string | null;
  receipt_kind: string;
  created_at: string | null;
}

// GET /drivers/overview — карточка водителя (contracts.DriverOverviewDTO).
export interface DriverOverview {
  id: number;
  full_name: string;
  phone: string | null;
  has_selfie: boolean;
  selfie_rev: string | null;
  active: boolean;
  hired_at: string | null;
  fired_at: string | null;
  car_id: number | null;
  car_plate: string | null;
  car_model: string | null;
  payments_count: number;
  total_paid: string;
  last_payment_at: string | null;
  last_payment_amount: string | null;
  schedule_amount: string | null;
  schedule_period: string | null;
  next_payment_due: string | null;
  payment_overdue_days: number;
  payment_debt: string;
  last_inspection_at: string | null;
  inspection_due_on: string | null;
  inspection_overdue_days: number;
  inspection_days_left: number | null;
  unpaid_fines: number;
}

// GET /drivers/{id}/payments (contracts.PaymentDTO).
export interface Payment {
  id: number;
  driver_id: number;
  car_id: number | null;
  amount: string;
  paid_at: string | null;
  receipt_kind: string;
  created_at: string | null;
  original_amount: string | null; // как было записано до правки
  needs_recalc: boolean; // правка суммы ждёт «Пересчитать»
  edited_at: string | null;
  edited_by: number | null;
  note: string | null; // зачем правили
  created_by: number | null; // кто записал наличные
}

// GET /payments, /payments/{id} — раздел «Оплаты» (contracts.PaymentAdminDTO).
export interface PaymentAdmin extends Payment {
  receipt_file_id: string | null;
  driver_name: string | null;
  car_plate: string | null;
  recognized_amount: string | null;
  recognized_paid_at: string | null;
  recognized_note: string | null;
  in_current_schedule: boolean | null; // нет — оплата до текущих условий графика
}

// GET /drivers/{id}/schedule → status (contracts.ScheduleStatusDTO).
export interface ScheduleState {
  next_due_date: string;
  amount: string;
  paid_in_period: string;
  remaining_current: string;
  overdue_periods: number;
  overdue_days: number;
  debt_now: string;
  is_overdue: boolean;
  summary: string;
  period_label: string;
  debt_dates: string[]; // за какие сроки долг
  clear_due_date: string; // куда встанет срок по «Долга нет»
}

// Перенос срока, наличные (contracts.ScheduleChangeDTO).
export interface ScheduleChange {
  before: ScheduleState | null;
  after: ScheduleState | null;
  engine: string;
  engine_text: string;
}

// POST /drivers/{id}/recalculate (contracts.RecalcResultDTO).
export interface RecalcResult extends ScheduleChange {
  applied: number;
  outside: number;
  delta: string;
}

// GET /reports/today-payments (contracts.TodayPaymentRow).
export interface TodayPayment {
  driver_id: number;
  driver_name: string;
  car_id: number | null;
  car_plate: string | null;
  due_at: string | null;
  amount_due: string | null;
  paid_today: string;
  debt_now: string;
  overdue_days: number;
  status: "paid" | "partial" | "unpaid";
}

export interface Driver {
  id: number;
  tg_user_id: number;
  full_name: string;
  phone: string | null;
  inn: string | null;
  car_id: number | null;
  car_plate: string | null;
  active: boolean;
  fired_at: string | null;
  created_at: string | null;
  selfie_rev: string | null;
  birth_date: string | null;
  address: string | null;
  emergency_contact: string | null;
  passport_number: string | null;
  passport_issued_by: string | null;
  passport_issued_on: string | null;
  passport_expires_on: string | null;
  license_number: string | null;
  license_categories: string | null;
  license_issued_on: string | null;
  license_expires_on: string | null;
  note: string | null;
}

// Сколько водитель заплатил за одну машину (contracts.DriverCarTotalDTO).
export interface DriverCarTotal {
  car_id: number | null;
  car_plate: string | null; // null — машину удалили
  is_current: boolean;
  payments_count: number;
  total: string;
}

export interface DriverStats {
  payments_count: number;
  total_paid: string;
  by_car: DriverCarTotal[]; // текущая машина первой
}

export interface DriverWithStats {
  driver: Driver;
  stats: DriverStats;
}

export interface Schedule {
  id: number;
  period: string;
  interval_days: number | null;
  amount: string;
  paid_in_period: string;
  next_due_date: string | null;
  active: boolean;
}

export interface ScheduleWithStatus {
  schedule: Schedule | null;
  status: ScheduleState | null; // null и у остановленного графика
}

// Соответствует CarStateDTO (libs/contracts/contracts/cars.py).
export interface CarState {
  car_id: number;
  tracker_id: number | null;
  last_ts: string | null;
  lat: number | null;
  lon: number | null;
  speed_knots: number | null;
  ignition: boolean | null;
  motion: boolean | null;
  odometer_km: string | null; // Decimal строкой
  engine_blocked: boolean;
  last_command: string | null;
  online: boolean;
}

// Соответствует TrackerDTO (libs/contracts/contracts/cars.py).
export interface Tracker {
  id: number;
  car_id: number;
  provider: string;
  external_id: string;
  config: Record<string, unknown> | null;
  active: boolean;
}

// Соответствует MaintenanceDTO (libs/contracts/contracts/fleet.py). Decimal → строка.
export interface Maintenance {
  id: number;
  car_id: number;
  type: string;
  interval_km: string;
  last_service_km: string;
  last_service_tracker_id: number | null;
  last_service_at: string | null;
  note: string | null;
  over_km: string | null;
}

export interface Command {
  id: number;
  type: string;
  status: string;
  requested_by: number | null;
  source: string | null;
  result: string | null;
  created_at: string | null;
}

// Соответствует FineDTO (libs/contracts/contracts/fleet.py).
export interface CommandResult {
  command: Command;
  ok: boolean;
  reason: string | null;
}

export interface Invitation {
  code: string;
  car_id: number;
  expires_at: string | null;
  ttl_label: string;
}

// Соответствует FineDTO (libs/contracts/contracts/fleet.py).
export interface Fine {
  id: number;
  car_id: number;
  driver_id: number | null;
  violation_title: string | null;
  amount: string | null;
  amount_to_pay: string | null; // со скидкой; пусто — источник скидку не знает
  discount_days_left: number | null;
  discount_until: string | null; // YYYY-MM-DD; пусто — постановление не вручено
  issued_at: string | null;
  status: string;
  paid_at: string | null;
  paid_by: string | null;
  source: string;
  external_ref: string | null; // номер постановления
  article: string | null;
  place: string | null;
  payment_code: string | null;
  protocol_kind: string | null; // bg — автофиксация, erpn — электронный протокол
  delivery_date: string | null;
  last_seen_at: string | null;
  last_seen_source: string | null;
  note: string | null;
  car_plate: string | null;
  created_at: string | null;
  created_by: number | null; // tg id админа, заведшего ручной штраф
  currency: string | null;
}

// GET /fines/{id}/live — штраф глазами tolom.kg сейчас (contracts.FineLiveDTO).
export interface FineLive {
  state: "listed" | "missing" | "unknown" | "unavailable" | "error";
  reason: string | null;
  checked_at: string | null;
  amount: string | null;
  amount_to_pay: string | null;
  discount_days_left: number | null;
  delivery_date: string | null;
  place: string | null;
  article: string | null;
  violation_title: string | null;
  protocol_kind: string | null;
  payment_code: string | null;
  vehicle_brand: string | null;
  vehicle_model: string | null;
  vehicle_year: string | null;
  vehicle_color: string | null;
}

// GET /reports/by-driver и /reports/by-car (contracts.DriverTotalRow / CarTotalRow).
export interface DriverTotalRow {
  driver_id: number;
  driver_name: string;
  car_id: number | null;
  car_plate: string | null;
  is_current: boolean;
  payments_count: number;
  total: string;
}
export interface CarTotalRow {
  car_id: number;
  plate: string;
  payments_count: number;
  total: string;
}

// Соответствует CarDriverRow (libs/contracts/contracts/reports.py).
export interface CarDriverRow {
  plate: string;
  model: string | null;
  status: string;
  driver_name: string | null;
  driver_phone: string | null;
}

export interface UpcomingRow {
  driver_id: number;
  driver_name: string;
  plate: string | null;
  next_due_date: string | null;
  amount: string;
  debt_now: string;
  is_overdue: boolean;
  overdue_days: number;
  summary: string;
}

export interface Alert {
  id: number;
  car_id: number;
  type: string;
  severity: string;
  status: string;
  triggered_at: string | null;
  payload: Record<string, unknown> | null;
}

export interface AuditRow {
  id: number;
  actor_tg_user_id: number | null;
  source: string;
  method: string;
  path: string;
  status_code: number;
  params: Record<string, unknown> | null;
  created_at: string | null;
}

export interface OutboundRow {
  id: number;
  recipient_tg_user_id: number;
  kind: string;
  text: string;
  attempts: number;
  created_at: string | null;
  sent_at: string | null;
  failed_at: string | null;
  cancelled_at: string | null;
}

export interface TaskRun {
  id: number;
  task: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  detail: string | null;
  requested_by: number | null;
}

// Соответствует AnnouncementDTO (libs/contracts/contracts/announcements.py).
export interface Announcement {
  id: number;
  text: string;
  created_by: number;
  recipients: number;
  created_at: string | null;
}

// Соответствует PeriodicTaskDTO (libs/contracts/contracts/fleet.py).
export interface PeriodicTask {
  id: number;
  name: string;
  task: string;
  interval_seconds: number | null;
  crontab: string | null;
  args: Record<string, unknown> | null;
  enabled: boolean;
  last_run_at: string | null;
  total_run_count: number;
  created_at: string | null;
}

// Соответствует DocumentDTO (libs/contracts/contracts/documents.py).
// file_kind: "photo" (фото из Telegram = jpeg) | "document" (файл: может быть
// картинкой или PDF). car_id=null — общий документ парка.
export interface Document {
  id: number;
  car_id: number | null;
  title: string;
  file_id: string;
  file_kind: string;
  file_name: string | null;
  file_size: number | null;
  created_by: number;
  created_at: string | null;
}

// Соответствует PhotoStatusDTO (libs/contracts/contracts/photo.py).
// next_due_on — локальная дата парка (YYYY-MM-DD); overdue_days 0 — не просрочен.
export interface PhotoStatus {
  driver_id: number;
  driver_name: string;
  car_id: number;
  car_plate: string;
  next_due_on: string;
  overdue_days: number;
  last_inspection_id: number | null;
  last_inspection_at: string | null;
  days_left: number | null; // до срока по календарю парка; <0 — просрочен
}

// Соответствует PhotoInspectionDTO. Боков (left/right) может не быть у старых
// осмотров — тогда null (показывать нечего).
export interface PhotoInspection {
  id: number;
  driver_id: number;
  driver_name: string | null;
  car_id: number | null;
  car_plate: string | null;
  front_file_id: string;
  left_file_id: string | null;
  rear_file_id: string;
  right_file_id: string | null;
  interior_front_file_id: string;
  interior_rear_file_id: string;
  has_issues: boolean;
  comment: string | null;
  created_at: string | null;
}

// Соответствует AssistantTurn (libs/contracts/contracts/reports.py).
export interface AssistantTurn {
  role: "user" | "assistant";
  text: string;
}

// Соответствует AssistantAnswer (libs/contracts/contracts/reports.py).
export interface AssistantAnswer {
  answer: string;
}

// Соответствует RuleDTO (libs/contracts/contracts/alerts.py).
export interface Rule {
  id: number;
  car_id: number | null;
  type: string;
  params: Record<string, unknown>;
  enabled: boolean;
  severity: string;
}

// Соответствует DriverDocumentDTO: фото стороны паспорта/прав и что прочитал ИИ.
export interface DriverDocument {
  id: number;
  driver_id: number;
  kind: string;
  file_rev: string | null;
  status: "pending" | "done" | "unreadable" | "failed" | string;
  recognized: Record<string, unknown> | null;
  error: string | null;
  recognized_at: string | null;
  source: string;
  uploaded_by: number | null;
  created_at: string | null;
  updated_at: string | null;
}
