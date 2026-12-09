# TÀI LIỆU THIẾT KẾ HỆ THỐNG (SYSTEM DESIGN – MẪU 03)
## Đề tài: Hệ thống Quản lý Bãi đỗ xe Thông minh tích hợp AI (Smart Parking – `du_an_TH1`)

- **Học phần:** Thực hành 1 (`INF302`) – Viện Công nghệ Thông tin, Trường Đại học Sư phạm Hà Nội 2
- **Phụ trách tài liệu:** Dũng (`koko-nut123` – Nhánh `dung`)
- **Đối chiếu trực tiếp lược đồ SQL:** `SQL/schema.sql`, `SQL/operation_alerts.sql`, `SQL/support_ai.sql`

---

## 1. Kiến trúc tổng thể và lựa chọn công nghệ (Mục 3.1)

### 1.1. Sơ đồ kiến trúc phân tầng cục bộ (4 tầng)

```mermaid
flowchart TB
    subgraph Presentation["Tầng 1: Giao diện Web & Thiết bị (Browser / Cabin / Gate)"]
        UI_Admin["Giao diện Quản trị KiotViet-style<br/>(index, parking, pricing, invoices, statistics, settings, accounts)"]
        UI_Gate["Màn hình Làn Cổng & Cabin trực<br/>(gate.html, cabin_parking.html, gate.js, cabin.js, alerts.js)"]
        UI_User["Cổng Khách hàng & Widget Hỗ trợ<br/>(user_home.html, _support_widget.html, support.js)"]
    end

    subgraph Controller["Tầng 2: Điều phối Web & Kiểm soát Truy cập (Flask)"]
        AppPy["app.py<br/>Session Auth, RBAC theo cổng, Proxy Camera IP, Routes ERP & Gate"]
        SupportBP["py/support_chat.py<br/>Blueprint /api/support/*, X-Support-CSRF, Same-Origin, Rate Limit"]
    end

    subgraph DomainAI["Tầng 3: Nghiệp vụ ERP & Hai Mô-đun AI Cục bộ (100% Offline)"]
        VisionAI["Mô-đun AI Thị giác Biển số<br/>plate_yolo.py -> plate_preprocess.py -> plate_recognition.py -> plate_utils.py"]
        AlertSvc["Cảnh báo & Camera IP<br/>parking_alerts.py, ip_camera.py"]
        ERPSvc["Nghiệp vụ Quản trị ERP<br/>parking_fees.py, parking_invoices.py, invoice_periods.py,<br/>parking_customers.py, parking_employees.py, parking_permissions.py, export_stats.py"]
        ChatAI["Mô-đun Trợ lý AI Nội bộ<br/>support_ai.py, support_model.py (TF-IDF v1), support_knowledge.py,<br/>support_live.py, support_pricing.py, support_feedback.py"]
    end

    subgraph DataLayer["Tầng 4: Lưu trữ Cục bộ & Tài nguyên Tĩnh"]
        SQLiteRW["SQLite Giao dịch Ghi/Đọc (database.py)<br/>timeout=15s, BEGIN IMMEDIATE"]
        SQLiteRO["Kết nối SQLite Chỉ đọc<br/>PRAGMA query_only = ON (cho Chatbot Live Lookup)"]
        Assets["Tài nguyên & Mô hình Cục bộ<br/>assets/support_knowledge.json, assets/fonts/DejaVuSans*.ttf,<br/>cache/yolo/, cache/easyocr_models/, data/validation/*.json"]
    end

    UI_Admin --> AppPy
    UI_Gate --> AppPy
    UI_User --> AppPy
    UI_Admin --> SupportBP
    UI_Gate --> SupportBP
    UI_User --> SupportBP

    AppPy --> VisionAI
    AppPy --> AlertSvc
    AppPy --> ERPSvc
    SupportBP --> ChatAI
    ChatAI --> ERPSvc

    VisionAI --> Assets
    ERPSvc --> Assets
    ChatAI --> Assets

    AppPy --> SQLiteRW
    AlertSvc --> SQLiteRW
    ERPSvc --> SQLiteRW
    ChatAI --> SQLiteRO
    SupportBP --> SQLiteRW
```

### 1.2. Lý giải lựa chọn công nghệ

| Thành phần | Công nghệ sử dụng | Lý do lựa chọn phù hợp quy mô bãi xe vừa và nhỏ |
|---|---|---|
| **Web Backend** | `Python 3.10+` & `Flask 3.x` | Gọn nhẹ, khởi động tức thì trên máy trạm cổng bảo vệ, dễ đóng gói cùng thư viện thị giác máy tính Python mà không cần tách microservice phức tạp. |
| **Cơ sở dữ liệu** | `SQLite 3` (`sqlite3` chuẩn) | Không cần cài đặt DBMS rời; hỗ trợ giao dịch `BEGIN IMMEDIATE` chống xung đột khi làn vào và làn ra ghi đồng thời, đồng thời hỗ trợ `PRAGMA query_only = ON` để cô lập tuyệt đối quyền truy vấn của Chatbot. |
| **AI Nhận diện biển số** | `Ultralytics YOLO` + `OpenCV` + `EasyOCR` | Kết hợp phát hiện khung biển số bằng YOLO/contour hình học với nhận dạng ký tự đa góc nghiêng; chạy hoàn toàn trên CPU máy cục bộ, kết hợp bộ luật hậu xử lý biển số Việt Nam (`plate_utils.py`). |
| **AI Chatbot nội bộ** | `TF-IDF v1` thuần Python (`support_model.py`) | Gồm đặc trưng từ đơn, cặp từ (bigram) và 3-gram ký tự tiếng Việt; không dùng `pickle` hay gọi API LLM ngoài, thời gian huấn luyện < 1 giây, kiểm soát chặt ngưỡng tin cậy và độ chênh lệch top-2 (`near-tie`). |
| **Xuất báo cáo & Hóa đơn** | `openpyxl` + `ReportLab` + `DejaVuSans` | Sinh trực tiếp báo cáo Excel đa sheet và PDF chuẩn tiếng Việt có dấu trên mọi hệ điều hành, kèm cơ chế chống CSV/Excel Formula Injection. |
| **Giao diện & Kiểm thử UI** | `HTML5 / CSS3 / Vanilla JS` + `node:test` | Không phụ thuộc bước build bundler nặng; hỗ trợ `<dialog>`, luồng `MJPEG` trực tiếp, bộ lọc giờ `HH:MM:SS` và kiểm thử DOM/trạng thái nhanh bằng `node --test`. |

---

## 2. Thiết kế cơ sở dữ liệu – ERD & Chuẩn hóa 3NF (Mục 3.2)

### 2.1. Sơ đồ Thực thể – Liên kết (ERD đối chiếu từ `SQL/*.sql`)

```mermaid
erDiagram
    users ||--o{ user_vehicles : "so_huu (user_id)"
    users ||--o{ employee_attendance : "cham_cong (user_id)"
    users ||--o{ support_threads : "chu_hoi_thoai / nhan_vien"
    users ||--o{ support_messages : "gui_tin (sender_id)"
    users ||--o{ support_ai_turns : "hoi_AI (user_id)"
    users ||--o{ support_ai_feedback : "gop_y_AI (user_id)"

    vehicle_types ||--o{ prices : "ap_gia (vehicle_type_id)"
    price_periods ||--o{ prices : "khung_gio (period_id)"
    vehicle_types ||--o{ parking_areas : "gioi_han_loai (vehicle_type_id)"
    vehicle_types ||--o{ user_vehicles : "phan_loai (vehicle_type_id)"
    vehicle_types ||--o{ parking_records : "loai_xe_gui (vehicle_type_id)"

    parking_slots ||--o{ parking_records : "vi_tri_do (slot_name)"
    parking_records ||--o{ operation_alerts : "phat_sinh_canh_bao (record_id)"
    user_vehicles ||--o{ ticket_payments : "thu_tien_ve_thang (user_vehicle_id)"

    support_threads ||--o{ support_messages : "chua_tin_nhan (thread_id)"
    support_ai_turns ||--o{ support_ai_feedback : "danh_gia_luot (turn_id)"
    support_ai_knowledge ||--o{ support_ai_feedback : "gan_chu_de (target_knowledge_id)"
    support_ai_models ||--o| support_ai_state : "active_model"
    support_ai_models ||--o{ support_ai_candidates : "base / promoted_model_id"

    users {
        INTEGER id PK
        TEXT username UK
        TEXT fullname
        TEXT password
        TEXT role "admin | manager | user"
        TEXT status "active | locked"
        TEXT employee_code
        TEXT work_branch
        TEXT salary_type
        INTEGER salary_amount
        TEXT permissions_json
    }

    parking_areas {
        INTEGER id PK
        TEXT name UK
        INTEGER vehicle_type_id FK
        TEXT wheel_group "2w | 4w | NULL"
        TEXT note
    }

    parking_slots {
        TEXT slot_name PK
        TEXT area
        TEXT status "available | occupied | maintenance"
        TEXT plate_number
        TEXT maintenance_reason
    }

    parking_zones {
        INTEGER id PK
        TEXT name UK
        TEXT zone_type "gate_inout | gate_in | gate_out | area"
        TEXT area_names
        TEXT vehicle_type_ids
        TEXT operating_hours
        TEXT status
    }

    parking_records {
        INTEGER id PK
        TEXT plate_number
        TEXT slot_name FK
        INTEGER vehicle_type_id FK
        TEXT vehicle_type_name "Snapshot ten loai xe"
        DATETIME entry_time
        DATETIME exit_time
        INTEGER fee
        TEXT payment_method "cash | card | transfer"
        TEXT entry_gate
        TEXT exit_gate
        TEXT status "IN | OUT | DELETED"
    }

    vehicle_types {
        INTEGER id PK
        TEXT name UK
        INTEGER free_minutes
        INTEGER first_block_hours
        INTEGER first_block_amount
        INTEGER next_hour_amount
        INTEGER monthly_price
        INTEGER grace_minutes
        INTEGER daily_cap
        TEXT wheel_group
    }

    price_periods {
        INTEGER id PK
        TEXT name UK
        TEXT kind "time | day"
        TEXT start_value
        TEXT end_value
    }

    prices {
        INTEGER id PK
        INTEGER vehicle_type_id FK
        INTEGER period_id FK
        INTEGER amount
        TEXT ticket_type "turn | month"
    }

    user_vehicles {
        INTEGER id PK
        INTEGER user_id FK
        TEXT plate_number
        TEXT plate_key UK
        INTEGER vehicle_type_id FK
        TEXT ticket_type "turn | month"
        TEXT start_on
        TEXT expires_on
        INTEGER months
        INTEGER paid_amount
    }

    ticket_payments {
        INTEGER id PK
        INTEGER user_vehicle_id FK
        TEXT plate_number "Snapshot bien so"
        INTEGER amount
        INTEGER months
        TEXT payment_method
        TEXT paid_on
    }

    operation_alerts {
        INTEGER id PK
        TEXT kind
        TEXT severity "info | warning | critical"
        TEXT direction "entry | exit"
        INTEGER record_id FK
        TEXT plate_number
        TEXT detected_plate
        TEXT expected_plate
        TEXT gate_name
        TEXT status "open | acknowledged"
    }

    employee_attendance {
        INTEGER id PK
        INTEGER user_id FK
        TEXT work_date
        TEXT shift_name
        TEXT zone_name
        TEXT check_in
        TEXT check_out
        TEXT status "working | completed | late | leave"
    }

    support_ai_knowledge {
        INTEGER id PK
        TEXT title
        TEXT questions "JSON array"
        TEXT answer
        INTEGER enabled
    }

    support_ai_models {
        INTEGER id PK
        INTEGER revision
        INTEGER document_count
        INTEGER sample_count
        TEXT fingerprint
        TEXT payload "JSON TF-IDF weights"
    }

    support_ai_candidates {
        INTEGER id PK
        INTEGER base_model_id
        TEXT data_fingerprint
        REAL loo_accuracy
        REAL intent_eval_rate
        REAL fact_eval_rate
        INTEGER regressions
        TEXT status "candidate | promoted | rejected"
    }
```

### 2.2. Tổng hợp các bảng dữ liệu và đánh giá chuẩn hóa 3NF

Hệ thống gồm **18 bảng dữ liệu** chia thành 3 nhóm rõ rệt:
1. **Nhóm Vận hành Bãi xe & ERP (`SQL/schema.sql`, `SQL/operation_alerts.sql`):** `users`, `parking_areas`, `parking_slots`, `parking_zones`, `parking_records`, `vehicle_types`, `price_periods`, `prices`, `user_vehicles`, `ticket_payments`, `employee_attendance`, `settings`, `operation_alerts`.
2. **Nhóm Hộp thư Hỗ trợ người thật (`SQL/schema.sql`):** `support_threads`, `support_messages`.
3. **Nhóm Trợ lý AI Nội bộ & Huấn luyện có kiểm soát (`SQL/schema.sql`, `SQL/support_ai.sql`):** `support_ai_turns`, `support_ai_knowledge`, `support_ai_models`, `support_ai_state` (ràng buộc đơn dòng `CHECK(id=1)`), `support_ai_feedback`, `support_ai_candidates`.

**Phân tích mức độ chuẩn hóa 3NF & các quyết định lưu Snapshot có chủ đích:**
- **Đạt 1NF & 2NF:** Toàn bộ bảng đều có khóa chính đơn nguyên tử (`id` hoặc `slot_name`). Bảng liên kết nhiều-nhiều giữa Loại xe và Khung giờ được tách thành bảng `prices` có ràng buộc `UNIQUE(vehicle_type_id, period_id)`, loại bỏ hoàn toàn phụ thuộc hàm bộ phận.
- **Đạt 3NF trên các thực thể danh mục và giao dịch cốt lõi:** Thông tin loại xe (`vehicle_types`), khung thời gian (`price_periods`), hồ sơ chủ xe (`users`), phương tiện đăng ký (`user_vehicles`), luồng chat (`support_threads` / `support_messages`) và phiên bản mô hình AI (`support_ai_models` / `support_ai_candidates`) được tách độc lập, không có phụ thuộc bắc cầu giữa các thuộc tính không khóa.
- **Các cột Snapshot lịch sử có chủ đích (Controlled Historical Snapshots):**
  - `parking_records.vehicle_type_name` và `parking_records.fee`: Lưu cứng tên loại xe và số tiền thực thu tại thời điểm giao dịch để khi quản trị viên đổi biểu phí hoặc xóa loại xe cũ trong tương lai, hóa đơn lịch sử (`parking_invoices.py`) tuyệt đối không bị tính lại sai lệch.
  - `ticket_payments.plate_number`: Giữ lại biển số tại thời điểm thu tiền vé tháng để báo cáo doanh thu không bị mất dấu vết khi khách hàng hủy xe hoặc xóa tài khoản.
- **Chỉ mục hiệu năng (Indexes):** Đã đánh chỉ mục đúng các truy vấn nóng: `idx_plate_status(plate_number, status)`, `idx_emp_attendance_user(user_id, work_date)`, `idx_operation_alerts_status(status, created_at)`, `idx_operation_alerts_record(record_id)`, `idx_support_messages_thread(thread_id, id)`, `idx_support_ai_user(user_id, id)`, `idx_support_ai_feedback_status(status, id DESC)`.

---

## 3. Thiết kế chi tiết luồng nghiệp vụ và REST API (Mục 3.3)

### 3.1. Sơ đồ tuần tự (Sequence Diagrams)

#### Luồng 1: Nhận diện biển số xe vào & Cảnh báo đối soát tại Cổng (`/gate` / `/entry`)

```mermaid
sequenceDiagram
    actor Staff as Nhân viên trực cổng
    participant UI as gate.js / cabin.js
    participant App as Flask (app.py)
    participant OCR as plate_recognition.py
    participant Alert as parking_alerts.py
    participant DB as SQLite (database.py)

    Staff->>UI: Bật Camera / Chụp khung hình xe vào
    UI->>App: POST /gate/live-ocr (frame JPEG, direction=entry)
    App->>OCR: recognize_plate_live(tmp_path, details=True)
    OCR-->>App: (plate, annotated_img, bbox, confidence, elapsed_ms)
    App->>Alert: save_ocr_reading(TMP_DIR, token, detected_plate)
    App->>DB: Tra cứu xe đang gửi (status='IN') & vé tháng (user_vehicles)
    DB-->>App: Trạng thái hợp lệ + gợi ý loại xe & ô trống
    App-->>UI: JSON {plate, token, preview_url, confidence, suggested_slot}

    Staff->>UI: Kiểm tra/chỉnh biển số (nếu cần) & Bấm "Xác nhận xe vào"
    UI->>App: POST /entry (action=confirm, token, plate_number, slot_name, vehicle_type_id)
    App->>Alert: read_ocr_reading(TMP_DIR, token)
    App->>DB: BEGIN IMMEDIATE -> Kiểm tra trùng IN & khóa ô đỗ -> INSERT parking_records
    DB-->>App: record_id (COMMIT)
    App->>Alert: record_plate_issues('entry', confirmed_plate, record_id, detected_plate)
    Alert->>DB: INSERT operation_alerts (nếu sửa tay OCR / lệch 1 ký tự xe đăng ký)
    App-->>UI: Xác nhận thành công & cập nhật sơ đồ ô đỗ
```

#### Luồng 2: Xe ra, tính phí đa khung giờ, sinh mã VietQR & In phiếu thu (`/exit`)

```mermaid
sequenceDiagram
    actor Staff as Nhân viên trực cổng
    participant UI as gate.js / _gate_result.html
    participant App as Flask (app.py)
    participant Fee as parking_fees.py
    participant DB as SQLite (database.py)

    Staff->>UI: Quét biển số xe tại làn ra (/exit)
    UI->>App: POST /exit (action=recognize / live-ocr)
    App->>DB: Tìm lượt gửi đang mở (status='IN') + kiểm tra vé tháng còn hạn
    App->>Fee: calculate_turn_fee(vehicle_type_id, entry_time, preview_now)
    Fee-->>App: Phí tạm tính (áp dụng miễn phí đầu, khung giờ/block, trần 24h)
    App-->>UI: Hiển thị phí + Mã VietQR động + Chọn phương thức (Tiền mặt/Thẻ/Chuyển khoản)

    Staff->>UI: Chọn phương thức thanh toán & Bấm "Xác nhận & Thanh toán"
    UI->>App: POST /exit (action=confirm, payment_method, pay_and_print=1)
    App->>DB: BEGIN IMMEDIATE -> Xác minh lại bản ghi vẫn status='IN'
    App->>Fee: calculate_turn_fee(vehicle_type_id, entry_time, confirm_now)
    App->>DB: UPDATE parking_records (status='OUT', fee, payment_method) & Giải phóng parking_slots
    DB-->>App: COMMIT
    App-->>UI: Redirect /invoices/<record_id>/print (Phiếu thu gửi xe)
```

#### Luồng 3: Hỏi đáp Trợ lý AI nội bộ kết hợp SQLite chỉ đọc (`PRAGMA query_only = ON`)

```mermaid
sequenceDiagram
    actor User as Người dùng đăng nhập
    participant Widget as support.js
    participant API as support_chat.py
    participant Know as support_knowledge.py
    participant Live as support_live.py / support_pricing.py
    participant Model as support_model.py (TF-IDF)
    participant DBRO as SQLite (query_only=ON)

    User->>Widget: Nhập câu hỏi (VD: "Khu A còn mấy chỗ trống?")
    Widget->>API: POST /api/support/ai/messages (X-Support-CSRF, text, client_id)
    API->>API: Xác thực phiên DB active + CSRF + Rate Limit + Đặt chỗ client_id
    API->>Know: generate_reply(recent_turns, user_text)
    Know->>Live: Thử phân tích ý định chỗ trống / ước tính phí (kèm ngữ cảnh lượt trước)
    alt Câu hỏi tra cứu chỗ trống hoặc ước tính phí vé lượt
        Live->>DBRO: Mở kết nối riêng -> PRAGMA query_only = ON -> SELECT tổng hợp
        DBRO-->>Live: Số ô trống (loại trừ occupied & maintenance) / Cấu hình giá
        Live-->>Know: Câu trả lời chuẩn xác kèm mốc giờ UTC+7
    else Câu hỏi hướng dẫn chức năng / chính sách
        Know->>Model: Phân loại vector TF-IDF (word + bigram + char 3-gram)
        Model-->>Know: Chủ đề khớp trên ngưỡng threshold (hoặc fallback nếu mơ hồ/ngoài phạm vi)
    end
    Know-->>API: Nội dung trả lời cuối cùng
    API-->>Widget: JSON {messages} (lưu lịch sử riêng của chính user_id)
```

### 3.2. Danh sách các Endpoint Giao diện & REST API tiêu biểu

| Nhóm | Phương thức & Đường dẫn | Quyền truy cập | Chức năng xử lý chính |
|---|---|---|---|
| **Xác thực & Cổng User** | `GET/POST /login`, `GET /logout`, `GET /user` | Công khai / Đã đăng nhập | Đăng nhập, hủy phiên, trang tổng quan phương tiện & vé tháng của khách hàng. |
| **Cổng, Cabin & OCR** | `GET /gate`, `GET /cabin`, `GET/POST /entry`, `GET/POST /exit` | `gate.view`, `gate.entry`, `gate.exit` | Giao diện trực 2 làn vào/ra, cabin độc lập, nhận diện ảnh tải lên, dự phòng thủ công và chốt lượt gửi. |
| **Quét Live & Camera IP** | `POST /gate/live-ocr`, `POST /api/camera/test`, `GET /gate/camera-snapshot/<slot>`, `GET /gate/camera-stream/<slot>` | Nhân viên trực cổng / `settings.edit` | Nhận diện khung hình trực tiếp có khóa đồng bộ, kiểm tra kết nối Camera IP (ẩn mật khẩu nhúng) và phát MJPEG proxy. |
| **Cảnh báo vận hành** | `GET /api/alerts`, `POST /api/alerts/<id>/ack`, `POST /api/alerts/settings` | Nhân viên (`manager`) / `admin` | Lấy danh sách cảnh báo trực tiếp + sự kiện lệch biển số, đánh dấu đã xử lý kèm ghi chú, lưu ngưỡng cảnh báo. |
| **Sơ đồ Bãi đỗ** | `GET /parking`, `POST /parking/areas/save`, `POST /parking/<slot>/move`, `POST /parking/<slot>/maintenance`, `GET /parking/export` | `parking.view`, `parking.edit`, `parking.maintenance` | Quản lý khu đỗ theo nhóm bánh xe, chuyển ô, bảo trì ô đỗ, xuất/nhập cấu hình Excel. |
| **Bảng giá, Khách & Hóa đơn** | `GET/POST /pricing`, `GET/POST /customers`, `GET /invoices`, `GET /invoices/export`, `GET /invoices/<id>/print` | Theo quyền RBAC (`user` chỉ xem hóa đơn xe mình) | Cấu hình biểu phí khung giờ/block, quản lý vé tháng, lọc hóa đơn âm/dương lịch + `HH:MM:SS`, in phiếu & xuất Excel. |
| **Nhân sự & Thống kê** | `GET/POST /accounts`, `GET /accounts/export`, `GET /accounts/payroll/export`, `GET/POST /employees/payroll`, `GET /statistics`, `GET /statistics/export/<fmt>` | `admin` / `staff.*`, `payroll.*`, `reports.*` | Quản lý nhân viên, phân quyền chi tiết theo cổng, chấm công ca, xuất bảng lương & báo cáo thống kê 24h (XLSX/PDF/CSV). |
| **Hỗ trợ & Chatbot AI** | `GET /api/support/bootstrap`, `POST /api/support/threads`, `POST /api/support/ai/messages`, `POST /api/support/ai/feedback` | Mọi tài khoản `active` (+ `X-Support-CSRF`) | Khởi tạo widget, chat 1-1 với nhân viên trực, hỏi đáp Chatbot cục bộ và gửi góp ý tự động lọc PII. |
| **Quản trị Huấn luyện AI** | `GET/POST /api/support/ai/settings`, `GET/POST /api/support/ai/knowledge`, `POST /api/support/ai/train`, `GET /api/support/ai/candidates` | Chỉ `admin` (+ `X-Support-CSRF`) | Quản trị kho tri thức JSON/SQLite, huấn luyện mô hình ứng viên TF-IDF, đối chiếu bộ kiểm thử độc lập và kích hoạt. |

### 3.3. Sơ đồ điều hướng màn hình theo vai trò

```mermaid
flowchart TD
    Login["/login (Đăng nhập)"] -->|role = admin / manager| Home["/ (Tổng quan Dashboard 24h & Cảnh báo)"]
    Login -->|role = user| UserPortal["/user (Cổng Khách hàng: Xe, Vé tháng, Hóa đơn riêng)"]

    Home --> Gate["/gate & /cabin (Làn Vào / Làn Ra, Live OCR, Dự phòng thủ công)"]
    Home --> Parking["/parking (Sơ đồ Khu & Ô đỗ, Chuyển xe, Bảo trì)"]
    Home --> Pricing["/pricing (Loại xe, Khung giờ & Chính sách phí)"]
    Home --> Customers["/customers (Khách hàng & Đăng ký/Gia hạn Vé tháng)"]
    Home --> History["/history & /invoices (Lịch sử HMS, Hóa đơn, In phiếu, Xuất Excel)"]
    Home --> Stats["/statistics (Báo cáo Doanh thu & Lưu lượng 24h -> Excel/PDF)"]
    Home --> Staff["/accounts & /employees/* (Nhân viên, Phân quyền cổng, Lịch trực, Bảng lương)"]
    Home --> Settings["/settings (Thông tin bãi, Cổng/Làn, Thiết bị Camera IP, VietQR)"]

    Home -.->|Mọi trang sau đăng nhập| SupportWidget["Widget Hỗ trợ nổi (_support_widget.html)<br/>Chat AI TF-IDF cục bộ & Chat trực tiếp với nhân viên"]
    UserPortal -.-> SupportWidget
```
