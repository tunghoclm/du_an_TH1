# TỪ ĐIỂN CƠ SỞ DỮ LIỆU CHUẨN 3NF (DATABASE DICTIONARY – MẪU 03)
## Hệ thống Quản lý Bãi đỗ xe Thông minh (`Smart Parking – du_an_TH1`)

- **Phụ trách:** Dũng (`koko-nut123` – Nhánh `dung`)
- **Nguồn đối chiếu trực tiếp:** `SQL/schema.sql`, `SQL/operation_alerts.sql`, `SQL/support_ai.sql`
- **Hệ quản trị:** SQLite 3 (giao dịch ghi đồng bộ dùng `BEGIN IMMEDIATE`, `timeout=15s`; tra cứu trực tiếp của Trợ lý AI dùng `PRAGMA query_only = ON`).

---

## 1. Nhóm bảng Vận hành Bãi xe & ERP (`SQL/schema.sql`)

### 1.1. `parking_records` — Nhật ký lượt xe vào/ra
| Cột | Kiểu | Ràng buộc | Mô tả nghiệp vụ |
|---|---|---|---|
| `id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` | Mã lượt gửi (cũng dùng sinh mã hóa đơn `HD000001`). |
| `plate_number` | `TEXT` | `NOT NULL` | Biển số đã chuẩn hóa viết hoa (VD: `51F-12345`, `29-L131332`). |
| `slot_name` | `TEXT` | FK logic -> `parking_slots.slot_name` | Vị trí ô đỗ được gán (VD: `A01`). |
| `vehicle_type_id` | `INTEGER` | FK logic -> `vehicle_types.id` | Mã loại xe tại thời điểm gửi. |
| `vehicle_type_name` | `TEXT` | — | Snapshot tên loại xe để giữ lịch sử hóa đơn khi đổi/xóa loại xe. |
| `note` | `TEXT` | — | Ghi chú vận hành (lý do nhập tay dự phòng, chuyển ô, xóa lượt). |
| `entry_time` | `DATETIME` | `NOT NULL` | Thời điểm xe vào (`ISO-8601`). |
| `exit_time` | `DATETIME` | — | Thời điểm xe ra (`NULL` nếu đang gửi). |
| `entry_image`, `exit_image` | `TEXT` | — | Tên file ảnh lưu tại `static/in/` và `static/out/`. |
| `fee` | `INTEGER` | — | Phí gửi xe thực thu (VNĐ), bất biến sau khi chốt ra. |
| `payment_method` | `TEXT` | `CHECK(IN ('cash','card','transfer'))` | Phương thức thanh toán (`NULL` nếu miễn phí / chưa thu). |
| `entry_gate`, `exit_gate` | `TEXT` | — | Tên cổng lúc vào và lúc ra. |
| `status` | `TEXT` | `NOT NULL DEFAULT 'IN'` | `IN` (đang gửi), `OUT` (đã ra), `DELETED` (xóa khỏi ô có lý do). |

- **Chỉ mục:** `idx_plate_status(plate_number, status)`.

### 1.2. `parking_areas`, `parking_slots`, `parking_zones`
- **`parking_areas`**: `id` (PK), `name` (`UNIQUE COLLATE NOCASE`), `vehicle_type_id`, `wheel_group` (`'2w' | '4w' | NULL`), `note`.
- **`parking_slots`**: `slot_name` (PK), `area` (`NOT NULL`), `status` (`'available' | 'occupied' | 'maintenance'`), `plate_number`, `maintenance_reason`.
- **`parking_zones`**: `id` (PK), `name` (`UNIQUE COLLATE NOCASE`), `zone_type` (`'gate_inout' | 'gate_in' | 'gate_out' | 'area'`), `location`, `area_names`, `vehicle_type_id`, `vehicle_type_ids`, `capacity`, `operating_hours` (`DEFAULT '24/7'`), `status` (`'active' | 'inactive'`), `note`, `created_at`.

### 1.3. `vehicle_types`, `price_periods`, `prices`
- **`vehicle_types`**: `id` (PK), `name` (`UNIQUE NOT NULL`), `free_minutes`, `first_block_hours`, `first_block_amount`, `next_hour_amount`, `monthly_price`, `grace_minutes` (`CHECK >= 0`), `daily_cap` (`CHECK >= 0`), `wheel_group` (`DEFAULT '2w'`).
- **`price_periods`**: `id` (PK), `name` (`UNIQUE NOT NULL`), `kind` (`'time' | 'day'`), `start_value`, `end_value`.
- **`prices`**: `id` (PK), `vehicle_type_id`, `period_id`, `amount` (VNĐ), `ticket_type` (`'turn' | 'month'`), `UNIQUE(vehicle_type_id, period_id)`.

### 1.4. `users`, `user_vehicles`, `ticket_payments`, `employee_attendance`, `settings`
- **`users`**: `id` (PK), `username` (`UNIQUE NOT NULL`), `fullname`, `password`, `role` (`'admin' | 'manager' | 'user'`), `status` (`'active' | 'locked'`), thông tin liên hệ (`phone`, `email`, `address`, `dob`, `gender`, `customer_note`), hồ sơ nhân sự (`employee_code`, `attendance_code`, `department`, `position`, `work_branch`, `pay_branch`, `start_date`, `id_card`, `bank_*`, `salary_*`, `allowance_*`, `deduction_*`, `permissions_json`), hạn mức tự đổi (`password_changes`, `plate_changes`, tối đa 3).
- **`user_vehicles`**: `id` (PK), `user_id` (`FK -> users.id`), `plate_number`, `plate_key` (`UNIQUE NOT NULL`), `vehicle_type_id`, `ticket_type` (`'turn' | 'month'`), `start_on`, `expires_on`, `months`, `paid_amount`, `created_at`.
- **`ticket_payments`**: `id` (PK), `user_vehicle_id`, `plate_number` (snapshot), `amount`, `months`, `payment_method` (`DEFAULT 'cash'`), `paid_on` (`YYYY-MM-DD`), `created_at`.
- **`employee_attendance`**: `id` (PK), `user_id` (`FK -> users.id`), `work_date`, `shift_name`, `zone_name`, `check_in`, `check_out`, `status` (`'working' | 'completed' | 'late' | 'leave'`), `note`. Chỉ mục: `idx_emp_attendance_user(user_id, work_date)`.
- **`settings`**: `key` (PK), `value` (`NOT NULL`) — lưu thông tin bãi xe, cấu hình VietQR, đường dẫn Camera IP và ngưỡng cảnh báo vận hành.

---

## 2. Nhóm bảng Cảnh báo vận hành (`SQL/operation_alerts.sql`)

### 2.1. `operation_alerts`
| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` | Mã sự kiện cảnh báo. |
| `kind` | `TEXT` | `NOT NULL` | `plate_ocr_corrected` \| `plate_invalid_format` \| `plate_near_registered`. |
| `severity` | `TEXT` | `CHECK(IN ('info','warning','critical'))` | Mức độ nghiêm trọng (mặc định `'warning'`). |
| `direction` | `TEXT` | `CHECK(IN ('entry','exit'))` | Chiều làn phát sinh cảnh báo. |
| `record_id` | `INTEGER` | FK logic -> `parking_records.id` | Lượt gửi liên quan. |
| `plate_number`, `detected_plate`, `expected_plate` | `TEXT` | — | Biển xác nhận, biển OCR đọc được và biển đăng ký gần giống. |
| `gate_name`, `message` | `TEXT` | `message NOT NULL` | Cổng phát sinh và thông điệp hiển thị. |
| `status` | `TEXT` | `CHECK(IN ('open','acknowledged'))` | Trạng thái xử lý cảnh báo. |
| `created_at`, `created_by`, `acknowledged_at`, `acknowledged_by`, `ack_note` | `TEXT` | `created_at NOT NULL` | Dấu vết người tạo và người xác nhận xử lý. |

- **Chỉ mục:** `idx_operation_alerts_status(status, created_at)`, `idx_operation_alerts_record(record_id)`.

---

## 3. Nhóm bảng Hỗ trợ & Trợ lý AI Nội bộ (`SQL/schema.sql`, `SQL/support_ai.sql`)

- **`support_threads`**: `id` (PK), `owner_id`, `agent_id`, `owner_read_id`, `agent_read_id`, `created_at`, `updated_at`, `UNIQUE(owner_id, agent_id)`, `CHECK(owner_id <> agent_id)`. Chỉ mục: `idx_support_threads_agent(agent_id, updated_at)`.
- **`support_messages`**: `id` (PK), `thread_id`, `sender_id`, `body`, `client_id`, `created_at`, `UNIQUE(thread_id, sender_id, client_id)`. Chỉ mục: `idx_support_messages_thread(thread_id, id)`.
- **`support_ai_turns`**: `id` (PK), `user_id`, `client_id`, `user_text`, `answer`, `state` (`CHECK(IN ('pending','done','error'))`), `created_at`, `finished_at`, `UNIQUE(user_id, client_id)`. Chỉ mục: `idx_support_ai_user(user_id, id)`.
- **`support_ai_knowledge`**: `id` (PK), `title`, `questions` (mảng JSON 1–12 câu), `answer`, `enabled` (`CHECK(IN (0,1))`), `updated_at`, `updated_by`.
- **`support_ai_models`**: `id` (PK), `trained_at`, `trained_by`, `revision`, `document_count`, `sample_count`, `fingerprint`, `payload` (JSON trọng số TF-IDF; chỉ giữ 5 bản gần nhất).
- **`support_ai_state`**: `id` (`PRIMARY KEY CHECK(id=1)`), `name`, `enabled`, `threshold` (`0.35..0.95`), `fallback`, `revision`, `active_model`.
- **`support_ai_feedback`**: `id` (PK), `turn_id`, `user_id`, `rating` (`'helpful' | 'unhelpful'`), `note`, `scrubbed_question`, `scrubbed_note`, `pii_redacted` (`0 | 1`), `status` (`'pending' | 'approved' | 'rejected'`), `target_knowledge_id`, `reviewed_by`, `reviewed_at`, `created_at`, `updated_at`, `UNIQUE(turn_id, user_id)`. Chỉ mục: `idx_support_ai_feedback_status(status, id DESC)`.
- **`support_ai_candidates`**: `id` (PK), `created_at`, `created_by`, `revision`, `base_model_id`, `document_count`, `sample_count`, `data_fingerprint`, `loo_accuracy`, `intent_eval_rate`, `fact_eval_rate`, `regressions`, `status` (`'candidate' | 'promoted' | 'rejected'`), `promoted_model_id`, `report_json`, `payload`. Chỉ mục: `idx_support_ai_candidates_created(id DESC)`.
