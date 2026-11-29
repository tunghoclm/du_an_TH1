# Yêu cầu giao diện — Cảnh báo vận hành (dành cho Gemini Hydrogen)

> Backend đã xong và đã kiểm thử (`py/parking_alerts.py`, các route `/api/alerts*` trong `app.py`,
> `SQL/operation_alerts.sql`, `tests/test_operation_alerts.py`). **Chỉ làm phần giao diện**:
> không sửa `py/`, `SQL/`, `tests/test_operation_alerts.py`, và không đổi hợp đồng API bên dưới.

## 1. Mục tiêu

Cho nhân viên/quản trị thấy ngay các cảnh báo vận hành:

| Loại (`type`) | Ý nghĩa | Tự hết? |
|---|---|---|
| `long_stay` | Xe đang gửi quá N giờ (mặc định 24). `critical` khi ≥ 2N giờ | Có, khi xe ra |
| `capacity` | Toàn bãi / từng khu lấp đầy ≥ ngưỡng (mặc định 85%). `critical` khi hết chỗ | Có |
| `plate_mismatch` | Biển số không khớp (xem `kind`) | `slot_record_mismatch` tự hết; sự kiện tại cổng cần bấm **Đã xử lý** |

`kind` của `plate_mismatch`:
- `plate_ocr_corrected` — OCR đọc `detected_plate` nhưng nhân viên xác nhận `plate`.
- `plate_invalid_format` — biển đã xác nhận sai định dạng VN.
- `plate_near_registered` — biển chưa đăng ký, lệch 1 ký tự với xe đã đăng ký `expected_plate`.
- `slot_record_mismatch` — dữ liệu ô đỗ và lượt gửi đang mở không khớp (luôn `critical`).

## 2. Hợp đồng API (đã có, chỉ dùng)

Tất cả cần đăng nhập vai trò `admin` hoặc `manager`; user thường bị redirect 302. Phạm vi dữ liệu đã được backend lọc theo cổng đang chọn/phân quyền.

### `GET /api/alerts`
```json
{
  "ok": true,
  "generated_at": "2026-11-27T09:15:00",
  "can_configure": true,
  "settings": {"long_stay_hours": 24, "capacity_percent": 85, "plate_mismatch_enabled": true},
  "counts": {"total": 3, "critical": 1, "warning": 2, "info": 0,
             "long_stay": 1, "capacity": 1, "plate_mismatch": 1},
  "alerts": [
    {"id": "capacity:area:A", "type": "capacity", "severity": "critical",
     "title": "Khu A đã đầy", "message": "...", "area": "A", "occupied": 5, "usable": 5,
     "free": 0, "maintenance": 1, "percent": 100.0, "threshold": 85, "acknowledgeable": false},
    {"id": "long_stay:12", "type": "long_stay", "severity": "warning",
     "title": "Xe lưu bãi quá lâu", "message": "...", "plate": "51F-22222", "record_id": 12,
     "slot": "A02", "area": "A", "gate": "Cổng chính", "vehicle_type": "Ô tô",
     "since": "2026-11-26T03:00:00", "duration_hours": 30.2, "acknowledgeable": false},
    {"id": "plate:7", "event_id": 7, "type": "plate_mismatch", "kind": "plate_ocr_corrected",
     "severity": "warning", "title": "...", "message": "...", "plate": "51F-12346",
     "detected_plate": "51F-12345", "expected_plate": null, "direction": "entry",
     "record_id": 15, "gate": "Cổng chính", "since": "2026-11-27T09:00:00",
     "status": "open", "acknowledgeable": true}
  ]
}
```
`alerts` đã sắp theo mức độ (critical → warning → info). `id` là duy nhất và ổn định → dùng làm key render/diff.

### `GET /api/alerts/plate-events?status=open|acknowledged|all&limit=50`
`{"ok": true, "events": [ ...cùng cấu trúc phần tử plate:* ở trên, thêm acknowledged_at, acknowledged_by, ack_note ]}`

### `POST /api/alerts/<event_id>/ack`
Body JSON `{"note": "tối đa 500 ký tự, tùy chọn"}` → `{"ok": true}`; lỗi `400/404` → `{"ok": false, "error": "..."}`.
Chỉ gọi cho phần tử có `acknowledgeable: true`, dùng `event_id` (số), **không** dùng `id` dạng chuỗi.

### `GET /api/alerts/settings` → `{"ok": true, "settings": {...}, "limits": {"long_stay_hours": [1, 720], "capacity_percent": [50, 100]}}`
### `POST /api/alerts/settings` (chỉ admin; manager nhận 403)
Body JSON, trường nào bỏ trống thì giữ nguyên: `{"long_stay_hours": 6, "capacity_percent": 90, "plate_mismatch_enabled": false}`
→ `{"ok": true, "settings": {...}}`; sai giá trị → `400 {"ok": false, "error": "..."}`.

## 3. Việc cần làm

### 3.1 Chuông cảnh báo trên thanh điều hướng (`templates/html/_navigation.html`)
- Chỉ hiện với `admin`/`manager`. Icon chuông + badge số `counts.total`; badge đỏ nếu `counts.critical > 0`, cam nếu chỉ có warning, ẩn khi 0.
- Bấm mở dropdown/panel: liệt kê tối đa 10 cảnh báo (icon theo `type`, `title`, `message`, thời gian tương đối từ `since` nếu có), link **Xem tất cả** tới bảng ở mục 3.2.
- Nút **Đã xử lý** cho phần tử `acknowledgeable` (mở ô ghi chú ngắn tùy chọn → `POST ack` → bỏ khỏi danh sách, giảm badge).

### 3.2 Khối "Cảnh báo vận hành" trên trang Tổng quan (`templates/html/index.html`)
- Thẻ tóm tắt 3 ô: Lưu bãi quá lâu / Gần đầy / Biển số không khớp (số từ `counts`), bấm để lọc danh sách.
- Danh sách/bảng đầy đủ, bộ lọc theo `type` và `severity`.
  - `long_stay`: biển số, ô/khu, giờ vào, thời lượng (`duration_hours`), link tới `/history?q=<plate>` nếu trang lịch sử hỗ trợ tham số tìm kiếm (kiểm tra `static/js/history-filter.js` trước).
  - `capacity`: thanh tiến trình `percent` so với `threshold`, hiển thị `occupied/usable`, `free`, `maintenance`.
  - `plate_mismatch`: so sánh `detected_plate` → `plate` (hoặc `expected_plate`) nổi bật ký tự khác nhau; chiều vào/ra; cổng; nút **Đã xử lý**.
- Tab phụ "Đã xử lý" gọi `plate-events?status=acknowledged` (người xử lý, thời gian, ghi chú).

### 3.3 Cấu hình (chỉ khi `can_configure === true`)
Nút bánh răng trong khối 3.2 mở dialog: input số giờ (1–720), ngưỡng % (50–100), công tắc bật/tắt cảnh báo biển số. Validate phía client theo `limits`, vẫn hiển thị `error` từ server khi 400. Không thêm vào trang `/settings`.

### 3.4 Màn hình cổng (`templates/html/gate.html`, `static/js/gate.js`) — nhẹ
- Một dải nhỏ phía trên khu kết quả hiện cảnh báo `capacity` của khu thuộc cổng (lọc từ `/api/alerts`) để nhân viên biết khu sắp đầy. Không chặn luồng xác nhận vào/ra.

## 4. Kỹ thuật & ràng buộc
- File JS mới: `static/js/alerts.js` (vanilla JS, không thêm thư viện/CDN), CSS mới: `templates/css/alerts.css` (phục vụ qua route `/css/alerts.css`). Nạp ở `_layout.html` chỉ khi vai trò là admin/manager.
- Polling `GET /api/alerts` mỗi 60 giây; dừng khi tab ẩn (`document.visibilityState`), gọi lại ngay khi tab hiện. Một lần poll dùng chung cho chuông, khối Tổng quan và màn hình cổng (tránh gọi trùng).
- Lỗi mạng/401: giữ dữ liệu cũ, hiện trạng thái "mất kết nối" nhỏ, không alert() bật lên.
- Escape mọi chuỗi từ API trước khi chèn DOM (dùng `textContent`), không dùng `innerHTML` với dữ liệu thô.
- Gửi POST bằng `fetch(..., {method:'POST', headers:{'Content-Type':'application/json'}, credentials:'same-origin'})`.
- Bám phong cách hiện có (bố cục KiotViet, biến màu trong CSS hiện tại); tiếng Việt có dấu; responsive ≥ 360px; có `aria-live="polite"` cho vùng badge/danh sách.
- Màu mức độ: critical = đỏ, warning = cam, info = xanh dương xám.

## 5. Tiêu chí nghiệm thu
1. `python -m unittest discover -s tests -v` và `node --test tests/gate_camera.test.js tests/parking_ui.test.js tests/history_filter.test.js` vẫn xanh.
2. Đăng nhập admin, đỗ xe đầy một khu → badge đỏ và thẻ "Gần đầy" xuất hiện trong ≤ 60 giây.
3. Tại `/gate`, nhận diện ảnh rồi sửa biển số khác trước khi xác nhận → xuất hiện cảnh báo `plate_ocr_corrected`; bấm **Đã xử lý** kèm ghi chú → biến mất khỏi danh sách mở và hiện ở tab "Đã xử lý".
4. Đăng nhập manager: không thấy nút bánh răng; tài khoản user thường không thấy chuông.
5. Đổi ngưỡng giờ thành 1 → xe gửi > 1 giờ hiện cảnh báo `long_stay`.
6. (Nếu thêm) test Node cho hàm thuần trong `alerts.js` (ví dụ: tô ký tự khác nhau giữa hai biển số, sắp xếp/lọc) đặt ở `tests/alerts_ui.test.js`.
