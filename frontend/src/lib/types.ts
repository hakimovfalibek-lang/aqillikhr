export type Id = string;
export interface Me {
  user: { id: Id; email: string; full_name: string; must_change_password: boolean; language: "uz" | "ru" | "en"; language_chosen: boolean };
  org: { id: Id; name: string; is_demo: boolean };
  role: string; role_label: string; permissions: string[]; csrf_token: string;
  organizations: { id: Id; name: string; is_demo: boolean; role_label: string }[];
}
export interface Page<T> { total: number; page: number; page_size: number; items: T[] }
export interface EventBrief {
  id: Id; number: number; title: string; description: string; severity: string; status: string; is_incident: boolean; camera: string; zone: string | null; warehouse: string | null;
  occurred_at: string; recon_status: string; assignee: string | null; is_demo: boolean; evidence: string[];
  category: string; source: string; is_simulated: boolean; object_type: string | null; track_id: number | null; media: { key: string; at: number; frame: number; boxes: Box[] } | null; detections: Box[];
}
export interface Box { track: number | null; label: string; confidence: number | null; box: [number, number, number, number] }
export interface CameraZone { id: Id; name: string; polygon: [number, number][]; objects: ("person" | "vehicle")[]; direction: string; schedule: string; severity: string; cooldown_seconds: number; is_active: boolean }
export interface Cue { id: string; type: "person" | "vehicle" | "zone"; t: number; track: number; object: string; confidence: number; box: Box["box"]; zone_id: Id | null; zone: string | null; direction: string | null }
export interface EventCard {
  id: Id; number: number; category: string; title: string; description: string; severity: string; status: string; is_incident: boolean; camera_id: Id | null; camera: string; zone: string | null; occurred_at: string; source: string;
  is_simulated: boolean; object_type: string | null; track_id: number | null; zone_id: Id | null; confidence: number | null; detections: Box[]; media: { key: string; at: number; frame: number; boxes: Box[] } | null; image_id: Id | null; duplicate?: boolean;
}
export interface AiState { key: string; title: string; kind: "real" | "demo" | "info"; state: string; text: string; model: string | null; last_inference_at?: string | null; fps?: number | null; inference_ms?: number | null }
export interface Metric { value: number; hours: number[] }
export interface Monitoring { server_time: string; alerts: EventCard[]; ai: AiState[]; insights: Record<"people" | "safety" | "zone" | "vehicles", Metric> & { open_incidents: { value: number } } }
export interface SiteAlert { id: number; kind: string; severity: string; title: string; body: string; link: string; event_id: Id | null; is_demo: boolean; created_at: string; read: boolean }
export interface AlertPage extends Page<SiteAlert> { unread: number; kinds: Record<string, string> }
export interface TimelineItem { kind: string; at: string; title: string; severity: string; event_id: Id | null; camera: string | null; simulated: boolean }
export interface Candidate { document_id: Id; number: string; doc_type: string; doc_date: string; has_time: boolean; quantity: string; responsible: string | null; criteria: Record<string, "match" | "mismatch" | "unknown"> }
export interface EventFull extends EventBrief {
  received_at: string; rule_hits: { rule: string; severity: string; text: string }[]; version: number; confirmed_kind: string | null; ai_confidence: number | null; ai_model: string | null;
  person_count: number | null; direction: string | null; object_count: string | null; product_code: string | null; assigned_to: Id | null; employee: { id: Id; name: string } | null;
  zone_rule: Pick<CameraZone, "id" | "name" | "polygon" | "objects" | "severity"> | null;
  recon: { status: string; at: string | null; summary?: string; missing?: string[]; candidates?: Candidate[]; window_minutes?: number };
  document: { id: Id; number: string; doc_type: string; doc_date: string } | null;
  evidence_items: { id: Id; kind: string; mime: string; size: number; sha256: string; is_demo: boolean; purged: boolean; duration: string | null }[]; evidence_restricted: boolean;
  on_duty: { employee_id: Id; name: string; position: string | null; check_in_at: string; check_out_at: string | null; verification: string }[];
  transitions: string[];
  history: { id: number; action: string; from: string | null; to: string | null; note: string | null; channel: string; user: string | null; at: string }[];
  notifications: { id: Id; recipient: string; status: string; attempts: number; delivered_at: string | null; last_error: string | null }[];
}
export interface Camera {
  id: Id; code: string; name: string; zone: string | null; zone_type: string; is_active: boolean; warehouse_id: Id | null; warehouse: string | null; state: string; last_heartbeat_at: string | null;
  measured_fps: number | null; last_error: string | null; last_error_at: string | null; snapshot_at: string | null; last_event_at: string | null; event_count: number;
  source: "real" | "demo"; mode: string; detect_person: boolean; detect_vehicle: boolean; min_confidence: number; last_inference_at: string | null; zones: CameraZone[]; media: { key: string; duration: number; model: string } | null;
  vision: { model?: string | null; classes?: string[]; inference_ms?: number | null; width?: number | null; height?: number | null; source?: string | null };
}
export interface Warehouse { id: Id; code: string; name: string; address: string | null; work_start: string; work_end: string; work_days: number[]; is_active: boolean }
export interface Shift { id: Id; name: string; start_time: string; end_time: string; break_minutes: number; grace_minutes: number; work_days: number[]; is_active: boolean }
export interface Employee {
  id: Id; code: string; full_name: string; position: string | null; department: string | null; phone: string | null; status: string; hired_on: string | null; warehouse_id: Id | null; warehouse: string | null;
  shift_id: Id | null; finance_unit_id: Id | null; shift: string | null; hourly_rate?: string | null; pay_mode?: string | null; daily_rate?: string | null; monthly_salary?: string | null; converted?: boolean; days?: WorkDays; month_pay?: string;
}
export interface WorkDays { days_worked: string; full_days: number; half_days: number; norm_days: number; pending_days: string }
export interface PayLine { mode: string; rate: string; salary: string | null; norm: number | null; month: string | null; days: string }
export interface MonthCalendar {
  month: string; days: { date: string; state: string; minutes: number; late_minutes: number; in: string | null; out: string | null }[]; summary: WorkDays; absent: number; late: number; full_day_minutes: number; half_day_minutes: number;
  pay?: { lines: PayLine[]; base: string; bonus: string; deduction: string; total: string; missing_rate: boolean };
}
export interface EmployeeFull extends Employee {
  month?: { days: number; regular_minutes: number; overtime_minutes: number; late_count: number };
  rates?: { effective_from: string; hourly_rate: string | null; pay_mode: string; daily_rate: string; monthly_salary: string | null; converted: boolean }[];
  biometrics?: { consent: { granted_at: string; document_ref: string } | null; template: { created_at: string; expires_at: string; model: string } | null };
}
export interface Attendance {
  id: Id; employee_id: Id; employee: string; employee_code: string; position: string | null; shift: string | null; work_date: string; check_in_at: string; check_out_at: string | null;
  check_in_method: string; check_out_method: string | null; verification: string; late_minutes: number; regular_minutes: number; overtime_minutes: number; note: string | null; corrections: number; missing_checkout: boolean;
}
export interface BoardRow { employee_id: Id; employee: string; code: string; position: string | null; shift: string | null; state: string; record: Attendance | null }
export interface Doc {
  id: Id; doc_type: string; number: string; doc_date: string; has_time: boolean; status: string; source: string; warehouse: string | null; responsible: string | null; counterparty: string | null; line_count: number;
  total_quantity: string; first_product: string | null; lines?: { product_code: string | null; product_name: string; quantity: string; unit: string }[]; events?: { id: Id; number: number; title: string; status: string }[];
}
export interface ImportResult {
  source: string; rows: number; created: number; new: number; existing: number; error_count: number; errors: { row: number; message?: string; text?: string; error?: string }[];
  preview: { doc_type: string; number: string; doc_date: string; has_time: boolean; status: string; warehouse: string | null; responsible: string | null; exists: boolean; lines: number; quantity: string }[];
}
export interface Period { id: Id; name: string; start_date: string; end_date: string; status: string; overtime_multiplier: string; method: string; employees: number; total: string; calculated_at: string | null; finalized_at: string | null }
export interface PeriodFull extends Period {
  warnings: { code: string; blocking: boolean; text: string }[];
  records: { employee_id: Id; employee_code: string; employee_name: string; position: string | null; days_worked: string; full_days: number; half_days: number; norm_days: number; regular_minutes: number; overtime_minutes: number; rates: { rate: string }[]; base_amount: string; overtime_amount: string; bonus_amount: string; deduction_amount: string; total_amount: string }[];
  adjustments: { id: Id; employee_id: Id; employee: string | null; kind: string; amount: string; reason: string; created_at: string }[];
}
export interface FaceStatus { ready: boolean; demo: boolean; provider?: string | null; recognition?: boolean; liveness?: boolean; message?: string }
export interface FaceResult { outcome: string; message: string; liveness: number | null; action?: "in" | "out"; employee?: string; at?: string; late_minutes?: number; demo?: boolean }
export interface Integrations {
  telegram: { state: string; username: string | null; last_seen_at: string | null; last_success_at: string | null; last_error: string | null; last_error_at: string | null; queue: Record<string, number>; rejected: number; rejected_reason: string | null;
    recipients: { id: Id; name: string; source: string; min_severity: string | null; is_active: boolean; is_blocked: boolean; allowed: boolean; mine: boolean; linked: boolean; language: string;
      camera_ids: Id[] | null; categories: string[] | null; quiet_start: string | null; quiet_end: string | null; quiet_critical: boolean; reports: boolean }[]; pause_seconds: number; alert_kinds: string[] };
  onec: { configured: boolean; ok: boolean; details: { documents?: string[] }; last_success_at: string | null; last_error: string | null; last_error_at: string | null };
  faceid: FaceStatus;
  keys: { id: Id; name: string; scope: string; prefix: string; created_at: string; last_used_at: string | null }[];
}
export interface Dashboard {
  generated_at: string; is_demo: boolean; employees?: { total: number };
  month_pay?: { month: string; total: string; days: string; pending_days: string; no_rate: number };
  attendance?: { working_now: number; today: number; absent: number; waiting: number; late: number; pending: number; missing_checkout?: number; on_duty: { id: Id; name: string; position: string | null; since: string; late_minutes: number }[] };
  cameras?: { total: number; online: number; failures: number; never: number; demo: number; items: { id: Id; name: string; code: string; zone: string | null; state: string; last_heartbeat_at: string | null; last_error: string | null; mode: string; video: boolean; detection: string[] }[] };
  surveillance?: { people: number; vehicles: number; zone: number; safety: number }; timeline?: TimelineItem[]; recon?: Record<string, number>;
  finance?: { date_from: string; date_to: string; totals: FinSums; previous: FinSums; comparable: boolean; pending: number; exposure: { count: number; amount: string } };
  actions?: { id: number; event_id: Id; number: number; title: string; action: string; to: string | null; note: string | null; user: string | null; at: string }[];
  incidents?: { total: number; today: number; unresolved: number; critical_open: number; confirmed_discrepancies: number; trend: { date: string; total: number; critical: number }[]; highlights: EventCard[];
    recent: { id: Id; number: number; title: string; severity: string; status: string; camera: string; occurred_at: string }[] };
  day?: { warehouses: { id: Id; name: string; work_start: string; work_end: string; open_today: boolean }[]; events: { id: Id; number: number; at: string; severity: string; title: string; warehouse_id: Id | null }[] };
  movements?: { document_id: Id; doc_type: string; number: string; doc_date: string; product: string; quantity: string; unit: string; warehouse: string | null }[];
  payroll?: { id: Id; name: string; status: string; employees: number; total: string } | null;
  alerts: { failed_notifications: number; delayed_notifications: number; bot: "offline" | "telegram_error" | null; rejected_events: number };
}
export interface Org { id: Id; name: string; tax_id: string | null; address: string | null; phone: string | null; is_demo: boolean; settings: Record<string, string | number | boolean> }
export interface OrgUser { id: Id; email: string; full_name: string; role: string; role_label: string; is_active: boolean; last_login_at: string | null; must_change_password: boolean }
export interface AuditRow { id: number; actor: string; channel: string; action: string; entity_type: string; entity_id: string | null; summary: string; changes: unknown; ip: string | null; created_at: string }

// ---------- Moliyaviy tahlil (demo) ----------
export interface FinSums { revenue: string; expenses: string; payroll: string; losses: string; operating: string; net: string }
export interface FinUnit { id: Id; kind: "workshop" | "warehouse"; name: string; warehouse_id: Id | null; is_active: boolean }
export interface FinEntry {
  id: Id; number: number; code: string; kind: "income" | "expense"; category: string; category_label: string; description: string; amount: string; currency: string; entry_date: string; status: string; origin: string; version: number;
  created_at: string; created_by: string | null; decided_at: string | null; decided_by: string | null; decision_note: string | null; event_id: Id | null; payroll_period_id: Id | null; document_id: Id | null;
  units: { id: Id | null; name: string | null; kind: string | null; amount: string }[];
}
export interface FinBasis {
  event?: { id: Id; number: number; title: string; at: string; place: string | null }; conclusion?: string | null; note?: string; source?: "document" | "manual"; document?: { id: Id; number: string; doc_type: string } | null; product?: string | null;
  quantity?: string; unit_value?: string; proposed_by?: string; payroll?: { id: Id; name: string };
}
export interface FinEntryFull extends FinEntry { basis: FinBasis; actions: string[]; editable: boolean; can_open_event: boolean; history: { action: string; actor: string; at: string; note: string | null }[] }
export interface FinCat { category: string; label: string; amount: string; count: number }
export interface FinEntries extends Page<FinEntry> { amount: string; counts: Record<string, { count: number; amount: string }>; categories: FinCat[] }
export interface Exposure {
  id: Id; event_id: Id; event_number: number; event_title: string; event_status: string; occurred_at: string; document_id: Id | null; document: string | null; product: string | null; quantity: string; unit_value: string; amount: string;
  source: "document" | "manual"; note: string | null; created_by: string | null; created_at: string;
}
export interface FinPending { count: number; amount: string }
export interface FinOverview {
  date_from: string; date_to: string; previous_from: string; previous_to: string; currency: string; totals: FinSums; previous: FinSums; comparable: boolean; consolidated: FinSums; unallocated: FinSums;
  months: ({ month: string; in_range: boolean } & FinSums)[]; categories: { income: FinCat[]; expense: FinCat[] }; units: (FinUnit & FinSums & { previous_net: string })[];
  pending: { income: FinPending; expense: FinPending; losses: FinPending }; draft_payroll: { id: Id; name: string; total: string }[]; exposures: { count: number; amount: string; items: Exposure[] }; recent: FinEntry[];
}
export interface FinRow { current: FinSums; previous: FinSums; months: { month: string; net: string }[] }
export interface Profitability {
  date_from: string; date_to: string; previous_from: string; previous_to: string; comparable: boolean; units: (FinUnit & FinRow)[]; unallocated: FinRow; consolidated: { current: FinSums; previous: FinSums }; draft_payroll: { id: Id; name: string; total: string }[];
}
export interface DocLine { document_id: Id; number: string; doc_type: string; doc_date: string; line_id: Id; product: string; product_code: string | null; quantity: string; unit: string; unit_value: string | null }
export interface Impact {
  applicable: boolean; exposure: Exposure | null; suggestion: (DocLine & { amount: string; text: string }) | null; documents: DocLine[]; can_estimate: boolean; blocked: string | null; can_open_entry: boolean;
  proposals: { id: Id; code: string; status: string; amount: string; created_at: string; created_by: string | null; note: string | null; decided_at: string | null; decided_by: string | null; decision_note: string | null }[];
}

// ---------- AI hisobotlar ----------
export interface RepChange { diff: string; diff_text: string; abs_text: string; pct: string | null; pct_text: string | null; direction: "up" | "down" | "same"; good: boolean | null }
export interface RepMetric { key: string; label: string; group: string; unit: "count" | "money" | "hours" | "text"; kpi: boolean; state: boolean; value: string | number | null; text: string; previous_text: string | null; change: RepChange | null }
export interface RepEvidence { metric: string; label: string; current: string; previous: string | null; diff: string | null; pct: string | null; direction: string | null; period: string; previous_period: string | null; refs: { type: string; id: Id; label: string }[]; link: string | null }
export interface RepObservation { metric: string; severity: string; text: string; evidence: RepEvidence; group: string; engine: string }
export interface RepIncident { id: Id; number: number; at: string; category: string; severity: string; status: string; recon: string; camera: string; zone: string | null; title: string; simulated: boolean; incident: boolean; unit: string }
export interface RepFinance {
  comparable: boolean; units: ({ id: Id; name: string; kind: "workshop" | "warehouse"; previous_net: string } & FinSums)[]; unallocated: FinSums & { previous_net: string }; categories: { income: FinCat[]; expense: FinCat[] }; months: ({ month: string } & FinSums)[];
  exposures: { event: number; event_id: Id; title: string; amount: string }[]; draft_payroll: { id: Id; name: string; total: string }[]; entries_total: number;
}
export interface RepBody {
  id: Id; code: string; kind: string; kind_label: string; title: string; org: string; is_demo: boolean; period: { start: string; end: string; label: string }; previous: { start: string; end: string; label: string }; generated_at: string;
  groups: { key: string; label: string }[]; scope: { role: string; units: string[]; text: string }; engine: { kind: "rules" | "ai" | "mixed"; text: string; model?: string }; summary: { group: string; text: string }[]; metrics: RepMetric[]; observations: RepObservation[];
  recommendations: { text: string; because: string; link: string | null; group: string }[]; gaps: string[]; source: { digest: string; collected_at: string; checks: number; counts: Record<string, number> };
  series: { x: string[]; hourly: boolean; incidents?: number[]; zone?: number[]; people?: number[]; vehicles?: number[]; present?: number[]; late?: number[] };
  incidents?: RepIncident[]; cameras?: { id: Id; name: string; state: string; last: string | null }[]; event?: { id: Id; number: number; title: string; description: string; at: string; camera: string; zone: string | null; place: string | null; simulated: boolean; rules: string[]; recon_summary: string | null; exposure?: string | null };
  discrepancies?: { id: Id; number: number; at: string; product: string | null; observed: string | null; document: string | null; documented: string | null; diff: string | null; recon: string }[];
  attendance?: { code: string; name: string; position: string | null; days: number; late: number; absent: number; overtime_minutes: number }[]; units?: { id: Id; name: string; kind: string; metrics: Record<string, string> }[]; unit_columns?: { key: string; label: string }[];
  finance?: RepFinance; payroll?: { periods: { id: Id; name: string; status: string; total: string }[] };
}
export interface RepCard {
  id: Id; code: string; kind: string; kind_label: string; title: string; status: string; trigger: string; is_demo: boolean; period_start: string; period_end: string; created_at: string; generated_at: string | null; headline: string | null; engine: string | null; alerts: number; suppressed: number;
  channels: Record<string, Record<string, number>>; last_error: string | null; attempts: number; version: number;
}
export interface RepDelivery { id: Id; channel: string; status: string; detail: string | null; recipient: string | null; attempts: number; at: string; can_retry: boolean }
export interface RepFull extends RepCard { report: RepBody | null; deliveries: RepDelivery[]; versions: { id: Id; code: string; created_at: string; status: string }[]; creator: string | null }
export interface RepSummary { latest: Record<string, RepCard>; next: { kind: string; kind_label: string; next_run_at: string }[]; active: number; failed: number; telegram_linked: boolean; kinds: { key: string; label: string }[]; groups: string[]; ai: boolean }
export interface RepSchedule { kind: string; kind_label: string; enabled: boolean; hour: number; minute: number; weekday: number; month_day: number; telegram: boolean; attach_pdf: boolean; attach_xlsx: boolean; next_run_at: string; last_run_at: string | null }
export interface RepRules { alert_zone: boolean; alert_critical: boolean; alert_camera: boolean; alert_safety_count: number; alert_discrepancy_qty: number; alert_cooldown_minutes: number; ai_external: boolean }
export interface RepPerson { user_id: Id; name: string; role: string; role_label: string; access: boolean | null; receives: boolean; groups: string[]; units: Id[]; kinds: string[] | null; available_kinds: string[]; scopable: boolean; telegram: string }
export interface RepSettings { schedules: RepSchedule[]; rules: RepRules; people: RepPerson[]; units: { id: Id; name: string; kind: string }[]; kinds: { key: string; label: string }[]; ai: { configured: boolean; enabled: boolean; model: string | null }; worker: boolean }
