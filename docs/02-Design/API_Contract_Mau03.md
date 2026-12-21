# ĐẶC TẢ HỢP ĐỒNG REST API (API CONTRACT – MẪU 03)
## Hệ thống Quản lý Bãi đỗ xe Thông minh (`Smart Parking – du_an_TH1`)

- **Phụ trách:** Dũng (`koko-nut123` – Nhánh `dung`)
- **Đối chiếu trực tiếp mã nguồn:** `app.py`, `py/support_chat.py`, `py/parking_alerts.py`, `py/ip_camera.py`

---

## 1. Quy ước xác thực, bảo mật và mã trạng thái HTTP

- **Phiên làm việc (Session Cookie):** Mọi route quản trị và API yêu cầu đăng nhập qua `/login`; trạng thái tài khoản (`active`/`locked`) và vai trò (`admin`/`manager`/`user`) được kiểm tra trực tiếp trên SQLite ở mỗi request.
- **Bảo vệ CSRF & Same-Origin trên `/api/support/*`:** Mọi request `POST` tới `/api/support/*` bắt buộc gửi header `X-Support-CSRF` (lấy từ `GET /api/support/bootstrap`) và cùng `Origin`/`Host`.
- **Mã phản hồi chuẩn:**
  - `200 OK`: xử lý thành công (JSON hoặc HTML/File tải xuống).
  - `302 Found`: chuyển hướng sau thao tác form hoặc yêu cầu đăng nhập.
  - `400 Bad Request`: dữ liệu đầu vào sai định dạng, vượt giới hạn, trùng câu hỏi hoặc vi phạm cổng kiểm định ứng viên AI.
  - `401 Unauthorized`: chưa đăng nhập hoặc tài khoản vừa bị khóa.
  - `403 Forbidden`: thiếu quyền RBAC/admin hoặc sai/thiếu token `X-Support-CSRF` / sai `Origin`.
  - `404 Not Found`: không tìm thấy bản ghi hoặc không thuộc quyền sở hữu người dùng.
  - `409 Conflict`: xung đột trạng thái (ví dụ sửa góp ý AI đã được quản trị viên duyệt).
  - `429 Too Many Requests`: vượt giới hạn tần suất gửi tin nhắn/góp ý hỗ trợ.
  - `503 Service Unavailable`: Trợ lý AI đang bị quản trị viên tạm tắt (chat người thật vẫn hoạt động bình thường).

---

## 2. Hợp đồng API Phân hệ Cổng, Camera IP & Cảnh báo vận hành

### 2.1. `POST /gate/live-ocr`
- **Quyền:** `gate.view` / `gate.ocr` (`admin`, `manager`).
- **Đầu vào (`multipart/form-data`):** `image` (khung hình JPEG), `direction` (`entry` | `exit`), `mode` (`scan` | `capture`).
- **Đầu ra (`200 JSON`):**
  ```json
  {
    "plate": "51F-12345",
    "token": "abc123def456",
    "confidence": 0.953,
    "engine": "easyocr-rows",
    "elapsed_ms": 175,
    "box": [100, 200, 600, 250],
    "can_confirm": true
  }
  ```

### 2.2. `POST /api/camera/test`, `GET /gate/camera-snapshot/<slot>`, `GET /gate/camera-stream/<slot>`
- **Quyền:** Nhân viên trực cổng / `admin`.
- **Đầu vào (`POST /api/camera/test` JSON):** `{"url": "192.168.1.15:8080"}`.
- **Đầu ra (`200 JSON`):**
  ```json
  {
    "ok": true,
    "message": "Kết nối thành công (1280×720).",
    "normalized_url": "http://192.168.1.15:8080/video",
    "display_url": "http://192.168.1.15:8080/video"
  }
  ```
- **Lưu ý bảo mật:** `display_url` tự động ẩn mật khẩu nhúng (`rtsp://user:***@host:554/...`); cổng TCP ngoài `1..65535` bị từ chối với `ok: false`.

### 2.3. `GET /api/alerts`, `POST /api/alerts/<id>/ack`, `POST /api/alerts/settings`
- **Quyền:** Nhân viên (`manager`/`admin`) cho `GET` và `/ack`; chỉ `admin` cho `/settings`.
- **Đầu ra `GET /api/alerts` (`200 JSON`):**
  ```json
  {
    "generated_at": "2026-12-11T20:00:00",
    "settings": {"long_stay_hours": 24, "capacity_percent": 85, "plate_mismatch_enabled": true},
    "counts": {"total": 2, "critical": 1, "warning": 1, "info": 0, "long_stay": 1, "capacity": 1, "plate_mismatch": 0},
    "alerts": []
  }
  ```
- **Đầu vào `POST /api/alerts/<id>/ack` (`JSON`):** `{"note": "Đã đối chiếu biển số thực tế"}` (tối đa 500 ký tự).

---

## 3. Hợp đồng API Phân hệ ERP (Thống kê, Hóa đơn, Nhân sự)

| Endpoint | Phương thức | Quyền | Tham số chính | Phản hồi |
|---|---|---|---|---|
| `/api/dashboard` | `GET` | Nhân viên (`dashboard.view`) | `gate` (tên cổng hoặc `all`) | JSON KPI bãi đỗ, doanh thu ngày, `hourly_traffic` 24 khung giờ |
| `/api/statistics/hourly` | `GET` | `reports.view` | `range`, `from`, `to`, `gate` | JSON mảng 24 giờ `{hour, label, entries, exits, total}` |
| `/invoices/export` | `GET` | Đã đăng nhập (`user` chỉ xuất xe mình) | `q`, `range`, `from`, `to`, `time_from`, `time_to`, `payment_method`, `ids` | File `.xlsx` (`spreadsheetml`), chống Formula Injection |
| `/statistics/export/<fmt>` | `GET` | `reports.export` | `fmt` (`xlsx` \| `pdf`), `range`, `from`, `to`, `gate` | File `.xlsx` (4 sheet) hoặc `.pdf` (`DejaVuSans`) |
| `/accounts/export` | `GET` | `staff.export` | `fmt` (`csv` \| `xlsx` \| `pdf`), bộ lọc cổng/trạng thái | File danh sách nhân viên chống Formula Injection |
| `/accounts/payroll/export` | `GET` | `payroll.export` | `fmt` (`xlsx` \| `csv` \| `pdf`), `month` (`YYYY-MM`) | File bảng lương tổng hợp 16 cột |

---

## 4. Hợp đồng API Trợ lý AI Nội bộ & Hộp thư Hỗ trợ (`/api/support/*`)

| Endpoint | Phương thức | Quyền | Payload / Tham số | Phản hồi chính |
|---|---|---|---|---|
| `/api/support/bootstrap` | `GET` | Mọi tài khoản `active` | — | `{csrf_token, ai: {enabled, label}, staff: [...], unread_count}` |
| `/api/support/ai/history` | `GET` | Mọi tài khoản `active` | — | `{messages: [...]}` (chỉ lịch sử riêng của `session['user_id']`) |
| `/api/support/ai/messages` | `POST` | Mọi tài khoản `active` + CSRF | `{"text": "...", "client_id": "uuid"}` | `200 {messages: [...]}` (idempotent theo `client_id`, `503` nếu AI tắt) |
| `/api/support/ai/feedback` | `POST` | Mọi tài khoản `active` + CSRF | `{"turn_id": 12, "rating": "helpful"|"unhelpful", "note": "..."}` | `200 {feedback}` đã tự động ẩn PII (`pii_redacted`) |
| `/api/support/ai/feedback` | `GET` | Chỉ `admin` | `status` (`pending`\|`approved`\|`rejected`), `limit` (`1..300`) | `200 {items, counts}` (`400` nếu `status`/`limit` không hợp lệ) |
| `/api/support/ai/feedback/<id>/review` | `POST` | Chỉ `admin` + CSRF | `{"action": "approve"|"reject", "knowledge_id": 2, "question": "..."}` | `200 {feedback, knowledge_updated, settings}` (chặn nếu còn placeholder PII) |
| `/api/support/ai/knowledge` | `GET` / `POST` | Chỉ `admin` (+ CSRF khi `POST`) | `{id?, title, questions[], answer, enabled}` | Danh sách hoặc lưu mục kiến thức (1–12 câu hỏi, <= 200 ký tự/câu) |
| `/api/support/ai/candidates/train` | `POST` | Chỉ `admin` + CSRF | `{"force": false}` | Tạo ứng viên, trả `report` (LOO, `macro_f1`, 2 tập độc lập, `passed_gate`) |
| `/api/support/ai/candidates/<id>/promote` | `POST` | Chỉ `admin` + CSRF | `{}` | Kích hoạt `active_model` mới (`400` nếu ứng viên chưa vượt cổng kiểm định) |
| `/api/support/threads` | `GET` / `POST` | Mọi tài khoản `active` | `{"agent_id": 2}` | Danh sách hoặc tạo luồng chat 1-1 riêng với nhân viên hỗ trợ |
