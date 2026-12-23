# Ma'lumotlar bazasi sxemasi

Koddan avtomatik yaratilgan (`python tools/hujjat.py`). 40 ta jadval, PostgreSQL. Migratsiyalar: `backend/alembic/versions`.

Biznes jadvallarining hammasida `org_id` bor va har so'rov shu bilan cheklanadi. Vaqt `timestamptz` (UTC), pul `numeric`.


## audit_logs

Faqat qo'shiladi: UPDATE/DELETE migratsiyadagi trigger bilan taqiqlangan.

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | BIGINT | ha |  |
| `org_id` | UUID |  |  |
| `user_id` | UUID |  |  |
| `actor` | VARCHAR(200) | ha |  |
| `channel` | VARCHAR(20) | ha |  |
| `action` | VARCHAR(60) | ha |  |
| `entity_type` | VARCHAR(40) | ha |  |
| `entity_id` | VARCHAR(64) |  |  |
| `summary` | VARCHAR(400) | ha |  |
| `changes` | JSONB | ha |  |
| `ip` | VARCHAR(64) |  |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

## login_attempts

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | BIGINT | ha |  |
| `key` | VARCHAR(300) | ha |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

## organizations

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `name` | VARCHAR(200) | ha |  |
| `slug` | VARCHAR(80) | ha |  |
| `tax_id` | VARCHAR(20) |  |  |
| `address` | VARCHAR(300) |  |  |
| `phone` | VARCHAR(40) |  |  |
| `is_demo` | BOOLEAN | ha |  |
| `settings` | JSONB | ha |  |
| `event_counter` | INTEGER | ha |  |
| `finance_counter` | INTEGER | ha |  |
| `report_counter` | INTEGER | ha |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `slug`

## users

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `email` | VARCHAR(254) | ha |  |
| `full_name` | VARCHAR(150) | ha |  |
| `password_hash` | VARCHAR(255) | ha |  |
| `is_active` | BOOLEAN | ha |  |
| `must_change_password` | BOOLEAN | ha |  |
| `language` | VARCHAR(2) |  |  |
| `last_login_at` | TIMESTAMP WITH TIME ZONE |  |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `email`

## api_keys

Qurilma/bot kalitlari. Faqat SHA-256 xeshi saqlanadi; kalit bir marta ko'rsatiladi.

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `name` | VARCHAR(100) | ha |  |
| `scope` | VARCHAR(20) | ha |  |
| `prefix` | VARCHAR(16) | ha |  |
| `key_hash` | VARCHAR(64) | ha |  |
| `created_by` | UUID |  | → `users.id` (SET NULL) |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `last_used_at` | TIMESTAMP WITH TIME ZONE |  |  |
| `revoked_at` | TIMESTAMP WITH TIME ZONE |  |  |

Takrorlanmas: `key_hash`

## document_imports

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `filename` | VARCHAR(200) | ha |  |
| `source` | VARCHAR(20) | ha |  |
| `rows_total` | INTEGER | ha |  |
| `created_count` | INTEGER | ha |  |
| `skipped_count` | INTEGER | ha |  |
| `errors` | JSONB | ha |  |
| `created_by` | UUID |  | → `users.id` (SET NULL) |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

## integrations

Tashqi tizimning HAQIQATDA tekshirilgan holati.

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `kind` | VARCHAR(20) | ha |  |
| `ok` | BOOLEAN | ha |  |
| `details` | JSONB | ha |  |
| `last_seen_at` | TIMESTAMP WITH TIME ZONE |  |  |
| `last_success_at` | TIMESTAMP WITH TIME ZONE |  |  |
| `last_error` | VARCHAR(300) |  |  |
| `last_error_at` | TIMESTAMP WITH TIME ZONE |  |  |

Takrorlanmas: `org_id, kind`

## memberships

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `user_id` | UUID | ha | → `users.id` (CASCADE) |
| `role` | VARCHAR(20) | ha |  |
| `is_active` | BOOLEAN | ha |  |
| `report_units` | JSONB | ha |  |
| `report_access` | BOOLEAN |  |  |
| `report_kinds` | JSONB |  |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `org_id, user_id`

## payroll_periods

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `name` | VARCHAR(100) | ha |  |
| `start_date` | DATE | ha |  |
| `end_date` | DATE | ha |  |
| `status` | VARCHAR(20) | ha |  |
| `method` | VARCHAR(20) | ha |  |
| `overtime_multiplier` | NUMERIC(5, 2) | ha |  |
| `warnings` | JSONB | ha |  |
| `calculated_at` | TIMESTAMP WITH TIME ZONE |  |  |
| `finalized_at` | TIMESTAMP WITH TIME ZONE |  |  |
| `finalized_by` | UUID |  | → `users.id` (SET NULL) |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `org_id, start_date, end_date`

## report_schedules

Avtomatik hisobot jadvali. next_run_at bazada: server o'chib yonsa ham navbat yo'qolmaydi.

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `kind` | VARCHAR(20) | ha |  |
| `enabled` | BOOLEAN | ha |  |
| `hour` | INTEGER | ha |  |
| `minute` | INTEGER | ha |  |
| `weekday` | INTEGER | ha |  |
| `month_day` | INTEGER | ha |  |
| `telegram` | BOOLEAN | ha |  |
| `attach_pdf` | BOOLEAN | ha |  |
| `attach_xlsx` | BOOLEAN | ha |  |
| `next_run_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `last_run_at` | TIMESTAMP WITH TIME ZONE |  |  |

Takrorlanmas: `org_id, kind`

## shifts

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `name` | VARCHAR(80) | ha |  |
| `start_time` | TIME WITHOUT TIME ZONE | ha |  |
| `end_time` | TIME WITHOUT TIME ZONE | ha |  |
| `break_minutes` | INTEGER | ha |  |
| `grace_minutes` | INTEGER | ha |  |
| `work_days` | INTEGER[] | ha |  |
| `is_active` | BOOLEAN | ha |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `org_id, name`

## telegram_link_codes

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `code_hash` (PK) | VARCHAR(64) | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `user_id` | UUID | ha | → `users.id` (CASCADE) |
| `expires_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `used_at` | TIMESTAMP WITH TIME ZONE |  |  |

## telegram_recipients

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `chat_id` | BIGINT | ha |  |
| `user_id` | UUID |  | → `users.id` (CASCADE) |
| `display_name` | VARCHAR(150) | ha |  |
| `source` | VARCHAR(20) | ha |  |
| `min_severity` | VARCHAR(20) | ha |  |
| `is_active` | BOOLEAN | ha |  |
| `is_blocked` | BOOLEAN | ha |  |
| `camera_ids` | JSONB |  |  |
| `categories` | JSONB |  |  |
| `quiet_start` | TIME WITHOUT TIME ZONE |  |  |
| `quiet_end` | TIME WITHOUT TIME ZONE |  |  |
| `quiet_critical` | BOOLEAN | ha |  |
| `reports` | BOOLEAN | ha |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `org_id, chat_id`

## user_sessions

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `token_hash` (PK) | VARCHAR(64) | ha |  |
| `user_id` | UUID | ha | → `users.id` (CASCADE) |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `csrf_token` | VARCHAR(64) | ha |  |
| `ip` | VARCHAR(64) |  |  |
| `user_agent` | VARCHAR(300) |  |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `last_seen_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | ha |  |

## warehouses

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `code` | VARCHAR(40) | ha |  |
| `name` | VARCHAR(150) | ha |  |
| `address` | VARCHAR(300) |  |  |
| `work_start` | TIME WITHOUT TIME ZONE | ha |  |
| `work_end` | TIME WITHOUT TIME ZONE | ha |  |
| `work_days` | INTEGER[] | ha |  |
| `is_active` | BOOLEAN | ha |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `org_id, code`

## cameras

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `warehouse_id` | UUID |  | → `warehouses.id` (RESTRICT) |
| `code` | VARCHAR(40) | ha |  |
| `name` | VARCHAR(50) | ha |  |
| `zone` | VARCHAR(120) |  |  |
| `zone_type` | VARCHAR(20) | ha |  |
| `is_active` | BOOLEAN | ha |  |
| `last_heartbeat_at` | TIMESTAMP WITH TIME ZONE |  |  |
| `last_frame_at` | TIMESTAMP WITH TIME ZONE |  |  |
| `capture_ok` | BOOLEAN |  |  |
| `reported_fps` | NUMERIC(6, 2) |  |  |
| `last_error` | VARCHAR(300) |  |  |
| `last_error_at` | TIMESTAMP WITH TIME ZONE |  |  |
| `snapshot_path` | VARCHAR(200) |  |  |
| `snapshot_at` | TIMESTAMP WITH TIME ZONE |  |  |
| `source` | VARCHAR(10) | ha |  |
| `demo_media` | VARCHAR(40) |  |  |
| `detect_person` | BOOLEAN | ha |  |
| `detect_vehicle` | BOOLEAN | ha |  |
| `min_confidence` | NUMERIC(3, 2) | ha |  |
| `vision` | JSONB | ha |  |
| `last_inference_at` | TIMESTAMP WITH TIME ZONE |  |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `org_id, name`; `org_id, code`

## finance_units

Moliyaviy hisobot birligi (cost center): sex yoki ombor.

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `kind` | VARCHAR(20) | ha |  |
| `name` | VARCHAR(150) | ha |  |
| `warehouse_id` | UUID |  | → `warehouses.id` (CASCADE) |
| `is_active` | BOOLEAN | ha |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `warehouse_id`; `org_id, name (shartli)`

## camera_zones

Kamera kadridagi ko'pburchak. Nuqtalar kadrga nisbatan 0..1.

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `camera_id` | UUID | ha | → `cameras.id` (CASCADE) |
| `name` | VARCHAR(80) | ha |  |
| `polygon` | JSONB | ha |  |
| `objects` | JSONB | ha |  |
| `direction` | VARCHAR(10) | ha |  |
| `schedule` | VARCHAR(20) | ha |  |
| `severity` | VARCHAR(20) | ha |  |
| `cooldown_seconds` | INTEGER | ha |  |
| `is_active` | BOOLEAN | ha |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `camera_id, name`

## employees

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `warehouse_id` | UUID |  | → `warehouses.id` (RESTRICT) |
| `shift_id` | UUID |  | → `shifts.id` (RESTRICT) |
| `finance_unit_id` | UUID |  | → `finance_units.id` (SET NULL) |
| `code` | VARCHAR(40) | ha |  |
| `full_name` | VARCHAR(150) | ha |  |
| `position` | VARCHAR(100) |  |  |
| `department` | VARCHAR(100) |  |  |
| `phone` | VARCHAR(40) |  |  |
| `status` | VARCHAR(20) | ha |  |
| `hired_on` | DATE |  |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `org_id, code`

## attendance_records

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `employee_id` | UUID | ha | → `employees.id` (RESTRICT) |
| `warehouse_id` | UUID |  | → `warehouses.id` (RESTRICT) |
| `shift_id` | UUID |  | → `shifts.id` (RESTRICT) |
| `work_date` | DATE | ha |  |
| `check_in_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `check_out_at` | TIMESTAMP WITH TIME ZONE |  |  |
| `check_in_method` | VARCHAR(20) | ha |  |
| `check_out_method` | VARCHAR(20) |  |  |
| `verification` | VARCHAR(20) | ha |  |
| `verified_by` | UUID |  | → `users.id` (SET NULL) |
| `verified_at` | TIMESTAMP WITH TIME ZONE |  |  |
| `late_minutes` | INTEGER | ha |  |
| `regular_minutes` | INTEGER | ha |  |
| `overtime_minutes` | INTEGER | ha |  |
| `note` | VARCHAR(500) |  |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `employee_id, work_date (shartli)`

## employee_rates

Stavka tarixi: davr o'rtasida stavka o'zgarsa, har kun o'z stavkasi bilan hisoblanadi.

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `employee_id` | UUID | ha | → `employees.id` (CASCADE) |
| `effective_from` | DATE | ha |  |
| `pay_mode` | VARCHAR(20) | ha |  |
| `daily_rate` | NUMERIC(14, 2) |  |  |
| `monthly_salary` | NUMERIC(14, 2) |  |  |
| `hourly_rate` | NUMERIC(14, 2) |  |  |
| `converted` | BOOLEAN | ha |  |
| `created_by` | UUID |  | → `users.id` (SET NULL) |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `employee_id, effective_from`

## face_consents

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `employee_id` | UUID | ha | → `employees.id` (CASCADE) |
| `document_ref` | VARCHAR(200) | ha |  |
| `recorded_by` | UUID |  | → `users.id` (SET NULL) |
| `granted_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `revoked_at` | TIMESTAMP WITH TIME ZONE |  |  |

## face_templates

Rasm saqlanmaydi — faqat shifrlangan 128 o'lchamli vektor.

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `employee_id` | UUID | ha | → `employees.id` (CASCADE) |
| `embedding` | BYTEA | ha |  |
| `model` | VARCHAR(80) | ha |  |
| `created_by` | UUID |  | → `users.id` (SET NULL) |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `employee_id`

## inventory_documents

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `warehouse_id` | UUID |  | → `warehouses.id` (RESTRICT) |
| `employee_id` | UUID |  | → `employees.id` (SET NULL) |
| `responsible_name` | VARCHAR(150) |  |  |
| `counterparty` | VARCHAR(200) |  |  |
| `doc_type` | VARCHAR(20) | ha |  |
| `number` | VARCHAR(60) | ha |  |
| `doc_date` | TIMESTAMP WITH TIME ZONE | ha |  |
| `has_time` | BOOLEAN | ha |  |
| `status` | VARCHAR(20) | ha |  |
| `source` | VARCHAR(20) | ha |  |
| `external_id` | VARCHAR(100) |  |  |
| `created_by` | UUID |  | → `users.id` (SET NULL) |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `org_id, doc_type, number, doc_date`

## payroll_adjustments

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `period_id` | UUID | ha | → `payroll_periods.id` (CASCADE) |
| `employee_id` | UUID | ha | → `employees.id` (RESTRICT) |
| `kind` | VARCHAR(20) | ha |  |
| `amount` | NUMERIC(16, 2) | ha |  |
| `reason` | VARCHAR(300) | ha |  |
| `created_by` | UUID |  | → `users.id` (SET NULL) |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

## payroll_records

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `period_id` | UUID | ha | → `payroll_periods.id` (CASCADE) |
| `employee_id` | UUID | ha | → `employees.id` (RESTRICT) |
| `employee_code` | VARCHAR(40) | ha |  |
| `employee_name` | VARCHAR(150) | ha |  |
| `position` | VARCHAR(100) |  |  |
| `days_worked` | NUMERIC(6, 1) | ha |  |
| `full_days` | INTEGER | ha |  |
| `half_days` | INTEGER | ha |  |
| `norm_days` | INTEGER | ha |  |
| `regular_minutes` | INTEGER | ha |  |
| `overtime_minutes` | INTEGER | ha |  |
| `rates` | JSONB | ha |  |
| `base_amount` | NUMERIC(16, 2) | ha |  |
| `overtime_amount` | NUMERIC(16, 2) | ha |  |
| `bonus_amount` | NUMERIC(16, 2) | ha |  |
| `deduction_amount` | NUMERIC(16, 2) | ha |  |
| `total_amount` | NUMERIC(16, 2) | ha |  |

Takrorlanmas: `period_id, employee_id`

## attendance_corrections

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `attendance_id` | UUID | ha | → `attendance_records.id` (CASCADE) |
| `before` | JSONB | ha |  |
| `after` | JSONB | ha |  |
| `reason` | VARCHAR(500) | ha |  |
| `user_id` | UUID |  | → `users.id` (SET NULL) |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

## document_lines

O'tkazilgan (posted) hujjat qatorlari — ombor harakati (inventory movement).

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `document_id` | UUID | ha | → `inventory_documents.id` (CASCADE) |
| `line_no` | INTEGER | ha |  |
| `product_code` | VARCHAR(80) |  |  |
| `product_name` | VARCHAR(200) | ha |  |
| `quantity` | NUMERIC(14, 3) | ha |  |
| `unit` | VARCHAR(20) | ha |  |
| `unit_value` | NUMERIC(16, 2) |  |  |

## events

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `number` | INTEGER | ha |  |
| `camera_id` | UUID |  | → `cameras.id` (SET NULL) |
| `camera_label` | VARCHAR(80) | ha |  |
| `warehouse_id` | UUID |  | → `warehouses.id` (SET NULL) |
| `zone` | VARCHAR(120) |  |  |
| `occurred_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `received_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `source` | VARCHAR(20) | ha |  |
| `category` | VARCHAR(40) | ha |  |
| `title` | VARCHAR(200) | ha |  |
| `description` | TEXT | ha |  |
| `severity` | VARCHAR(20) | ha |  |
| `is_incident` | BOOLEAN | ha |  |
| `rule_hits` | JSONB | ha |  |
| `ai_confidence` | NUMERIC(5, 4) |  |  |
| `ai_model` | VARCHAR(80) |  |  |
| `person_count` | INTEGER |  |  |
| `direction` | VARCHAR(20) |  |  |
| `object_count` | NUMERIC(14, 3) |  |  |
| `product_code` | VARCHAR(80) |  |  |
| `employee_id` | UUID |  | → `employees.id` (SET NULL) |
| `object_type` | VARCHAR(20) |  |  |
| `track_id` | INTEGER |  |  |
| `zone_id` | UUID |  | → `camera_zones.id` (SET NULL) |
| `detections` | JSONB | ha |  |
| `media_key` | VARCHAR(40) |  |  |
| `media_at` | NUMERIC(8, 2) |  |  |
| `is_simulated` | BOOLEAN | ha |  |
| `status` | VARCHAR(20) | ha |  |
| `confirmed_kind` | VARCHAR(30) |  |  |
| `assigned_to` | UUID |  | → `users.id` (SET NULL) |
| `recon_status` | VARCHAR(20) | ha |  |
| `recon_details` | JSONB | ha |  |
| `recon_at` | TIMESTAMP WITH TIME ZONE |  |  |
| `document_id` | UUID |  | → `inventory_documents.id` (SET NULL) |
| `idempotency_key` | VARCHAR(128) | ha |  |
| `version` | INTEGER | ha |  |

Takrorlanmas: `org_id, number`; `org_id, idempotency_key`

## face_attempts

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `employee_id` | UUID |  | → `employees.id` (SET NULL) |
| `outcome` | VARCHAR(30) | ha |  |
| `provider` | VARCHAR(80) | ha |  |
| `liveness_score` | NUMERIC(6, 4) |  |  |
| `match_distance` | NUMERIC(6, 4) |  |  |
| `is_demo` | BOOLEAN | ha |  |
| `attendance_id` | UUID |  | → `attendance_records.id` (SET NULL) |
| `created_by` | UUID |  | → `users.id` (SET NULL) |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

## alerts

Sayt ichidagi bildirishnoma. Telegram yetkazish holati bilan bog'liq emas (notifications jadvali).

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | BIGINT | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `kind` | VARCHAR(20) | ha |  |
| `severity` | VARCHAR(20) | ha |  |
| `title` | VARCHAR(200) | ha |  |
| `body` | VARCHAR(400) | ha |  |
| `link` | VARCHAR(200) | ha |  |
| `permission` | VARCHAR(40) | ha |  |
| `event_id` | UUID |  | → `events.id` (CASCADE) |
| `is_demo` | BOOLEAN | ha |  |
| `dedupe_key` | VARCHAR(200) | ha |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `org_id, dedupe_key`

## event_evidence

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `event_id` | UUID | ha | → `events.id` (CASCADE) |
| `kind` | VARCHAR(10) | ha |  |
| `path` | VARCHAR(200) | ha |  |
| `mime` | VARCHAR(50) | ha |  |
| `size` | INTEGER | ha |  |
| `sha256` | VARCHAR(64) | ha |  |
| `is_demo` | BOOLEAN | ha |  |
| `duration` | NUMERIC(8, 1) |  |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `purged_at` | TIMESTAMP WITH TIME ZONE |  |  |

## event_history

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | BIGINT | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `event_id` | UUID | ha | → `events.id` (CASCADE) |
| `action` | VARCHAR(30) | ha |  |
| `from_status` | VARCHAR(20) |  |  |
| `to_status` | VARCHAR(20) |  |  |
| `note` | TEXT |  |  |
| `channel` | VARCHAR(20) | ha |  |
| `user_id` | UUID |  | → `users.id` (SET NULL) |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

## finance_entries

Daromad yoki xarajat yozuvi (faqat demo). Hisobga faqat status='approved' kiradi. Tasdiqlangan yozuv o'chirilmaydi: storno qilinadi.

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `number` | INTEGER | ha |  |
| `kind` | VARCHAR(10) | ha |  |
| `category` | VARCHAR(30) | ha |  |
| `description` | VARCHAR(300) | ha |  |
| `amount` | NUMERIC(16, 2) | ha |  |
| `currency` | VARCHAR(3) | ha |  |
| `entry_date` | DATE | ha |  |
| `status` | VARCHAR(20) | ha |  |
| `origin` | VARCHAR(20) | ha |  |
| `payroll_period_id` | UUID |  | → `payroll_periods.id` (RESTRICT) |
| `event_id` | UUID |  | → `events.id` (RESTRICT) |
| `document_id` | UUID |  | → `inventory_documents.id` (SET NULL) |
| `basis` | JSONB | ha |  |
| `created_by` | UUID |  | → `users.id` (SET NULL) |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `decided_by` | UUID |  | → `users.id` (SET NULL) |
| `decided_at` | TIMESTAMP WITH TIME ZONE |  |  |
| `decision_note` | VARCHAR(500) |  |  |
| `version` | INTEGER | ha |  |

Takrorlanmas: `org_id, number`; `payroll_period_id (shartli)`; `event_id (shartli)`

## loss_exposures

Ehtimoliy moliyaviy xavf: hodisa bo'yicha baho. Xarajat EMAS, moliyaviy natijaga ta'sir qilmaydi.

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `event_id` | UUID | ha | → `events.id` (CASCADE) |
| `document_id` | UUID |  | → `inventory_documents.id` (SET NULL) |
| `product` | VARCHAR(200) |  |  |
| `quantity` | NUMERIC(14, 3) | ha |  |
| `unit_value` | NUMERIC(16, 2) | ha |  |
| `amount` | NUMERIC(16, 2) | ha |  |
| `source` | VARCHAR(20) | ha |  |
| `note` | VARCHAR(500) |  |  |
| `created_by` | UUID |  | → `users.id` (SET NULL) |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `event_id`

## reports

Biznes hisoboti. `data` va `narrative` bir marta yoziladi, keyin o'zgarmaydi (bazada trigger): hamma kanal shu nusxadan chiqadi.

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `number` | INTEGER | ha |  |
| `kind` | VARCHAR(20) | ha |  |
| `trigger` | VARCHAR(20) | ha |  |
| `dedupe_key` | VARCHAR(200) | ha |  |
| `period_start` | TIMESTAMP WITH TIME ZONE | ha |  |
| `period_end` | TIMESTAMP WITH TIME ZONE | ha |  |
| `status` | VARCHAR(20) | ha |  |
| `attempts` | INTEGER | ha |  |
| `next_attempt_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `lease_until` | TIMESTAMP WITH TIME ZONE |  |  |
| `last_error` | VARCHAR(500) |  |  |
| `data` | JSONB |  |  |
| `narrative` | JSONB |  |  |
| `digest` | VARCHAR(64) |  |  |
| `is_demo` | BOOLEAN | ha |  |
| `notify` | BOOLEAN | ha |  |
| `event_id` | UUID |  | → `events.id` (CASCADE) |
| `rule` | VARCHAR(20) |  |  |
| `suppressed` | INTEGER | ha |  |
| `replaces_id` | UUID |  | → `reports.id` (SET NULL) |
| `created_by` | UUID |  | → `users.id` (SET NULL) |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `generated_at` | TIMESTAMP WITH TIME ZONE |  |  |
| `validated_at` | TIMESTAMP WITH TIME ZONE |  |  |

Takrorlanmas: `org_id, dedupe_key`; `org_id, number`

## alert_reads

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `alert_id` (PK) | BIGINT | ha | → `alerts.id` (CASCADE) |
| `user_id` (PK) | UUID | ha | → `users.id` (CASCADE) |
| `read_at` | TIMESTAMP WITH TIME ZONE | ha |  |

## finance_lines

Yozuvning bo'linmalarga to'g'ridan-to'g'ri taqsimoti. Qatorlar yig'indisi yozuv summasiga teng; unit_id bo'sh = taqsimlanmagan.

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `entry_id` | UUID | ha | → `finance_entries.id` (CASCADE) |
| `unit_id` | UUID |  | → `finance_units.id` (RESTRICT) |
| `amount` | NUMERIC(16, 2) | ha |  |

## notifications

Telegram uchun outbox. Bot navbatdan oladi (lease) va natijani qaytaradi.

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `event_id` | UUID |  | → `events.id` (CASCADE) |
| `recipient_id` | UUID |  | → `telegram_recipients.id` (SET NULL) |
| `kind` | VARCHAR(20) | ha |  |
| `report_id` | UUID |  | → `reports.id` (CASCADE) |
| `dedupe_key` | VARCHAR(200) | ha |  |
| `body` | TEXT | ha |  |
| `status` | VARCHAR(20) | ha |  |
| `attempts` | INTEGER | ha |  |
| `next_attempt_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `lease_until` | TIMESTAMP WITH TIME ZONE |  |  |
| `last_error` | VARCHAR(300) |  |  |
| `telegram_message_id` | BIGINT |  |  |
| `repeats` | INTEGER | ha |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `delivered_at` | TIMESTAMP WITH TIME ZONE |  |  |

Takrorlanmas: `org_id, dedupe_key`

## report_deliveries

Har kanal alohida kuzatiladi: birining xatosi boshqasiga ta'sir qilmaydi. Telegram qatori holatini bot navbatidan (notifications) oladi.

| Ustun | Turi | Majburiy | Bog'lanish |
|---|---|---|---|
| `id` (PK) | UUID | ha |  |
| `org_id` | UUID | ha | → `organizations.id` (CASCADE) |
| `report_id` | UUID | ha | → `reports.id` (CASCADE) |
| `channel` | VARCHAR(10) | ha |  |
| `user_id` | UUID |  | → `users.id` (CASCADE) |
| `status` | VARCHAR(20) | ha |  |
| `notification_id` | UUID |  | → `notifications.id` (SET NULL) |
| `detail` | VARCHAR(300) |  |  |
| `attempts` | INTEGER | ha |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | ha |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | ha |  |

Takrorlanmas: `report_id, channel, coalesce(user_id, '00000000-0000-0000-0000-000000000000'::uuid)`
