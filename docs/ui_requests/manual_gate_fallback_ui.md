# Yêu cầu giao diện — Luồng nhập tay dự phòng tại `/entry`, `/exit` và `/lanes` (dành cho Gemini Hydrogen)

> **Backend đã hoàn thành và đã kiểm thử (`app.py`, `tests/test_manual_gate_fallback.py`)**.
> **Chỉ làm phần giao diện (HTML/CSS/JS)**: không sửa `py/`, `SQL/`, `app.py`, `tests/test_manual_gate_fallback.py`, và không thay đổi hợp đồng form/API bên dưới.

---

## 1. Mục tiêu

Khi camera mất kết nối, biển số bị mờ/lóa hoặc thiết bị tạm gián đoạn, nhân viên tại 3 màn hình:
- **`/entry`** (`templates/html/gate.html`, `static/js/gate.js`)
- **`/exit`** (`templates/html/gate.html`, `static/js/gate.js`)
- **`/lanes`** và **`/gate/lanes`** (`templates/html/gate_menu.html`)

có thể chuyển sang chế độ **Nhập tay dự phòng (không cần ảnh camera)**, nhập biển số để **Đối chiếu thủ công**, chọn/nhập **Lý do dự phòng (bắt buộc)** rồi bấm **Xác nhận Xe vào / Xe ra / Thanh toán & In**.

---

## 2. Hợp đồng Backend (đã có sẵn)

### 2.1 Biến Jinja2 đã truyền sẵn vào template
- Tại `gate.html` (`/entry`, `/exit`):
  - `manual_fallback` (`bool`): `True` khi đang ở chế độ nhập tay dự phòng không có ảnh.
  - `manual_reason` (`str`): lý do dự phòng vừa nhập (giữ lại khi reload / báo lỗi).
  - `manual_reasons` (`tuple[str]`): danh sách lý do gợi ý sẵn:
    1. `Camera mất kết nối / không có tín hiệu`
    2. `Biển số mờ, bùn đất hoặc lóa đèn`
    3. `Lỗi nhận diện OCR`
    4. `Mất điện / thiết bị tạm gián đoạn`
    5. `Lý do khác`
  - `source`: `'camera' | 'upload' | 'manual'`.
- Tại `gate_menu.html` (`/lanes` và `/gate/lanes`):
  - `manual_reasons`: cùng danh sách lý do gợi ý ở trên.
  - Route `/lanes` đã được map cùng view với `/gate/lanes`.

### 2.2 Tham số POST về `/entry` và `/exit` (dùng chung cho cả form thường lẫn inline AJAX `inline=1`)
1. **Bước 1 — Đối chiếu thủ công (không có ảnh)**:
   - `action`: `'manual_check'` (hoặc `'recognize'`)
   - `manual_fallback`: `'1'` (hoặc `source='manual'`)
   - `plate`: biển số xe (tối thiểu 4 ký tự)
   - `manual_reason`: lý do dự phòng (tùy chọn ở bước 1, sẽ được giữ lại)
   - `note`: ghi chú lượt vào/ra (tùy chọn)
   - `inline`: `'1'` (chỉ gửi từ `/lanes` / `/gate/lanes`)

2. **Bước 2 — Xác nhận ghi nhận (không có ảnh)**:
   - `action`: `'confirm'` (hoặc `'pay'` ở chiều ra)
   - `manual_fallback`: `'1'` (hoặc `source='manual'`)
   - `plate`: biển số xe
   - `checked_plate`: biển số đã đối chiếu từ Bước 1 (bắt buộc khớp `plate`, nếu sửa biển số phải đối chiếu lại)
   - `manual_reason`: **bắt buộc**, độ dài **3 – 300 ký tự**
   - Các trường chuẩn như luồng có ảnh: `vehicle_type_id`, `slot_name` (khi `entry_mode == 'manual'`), `payment_method`, `discount_value`, `discount_unit`, `note`.

### 2.3 Phản hồi JSON khi `inline=1` (dùng ở `/lanes` và `/gate/lanes`)
```json
{
  "ok": true,
  "message": "",
  "token": "",
  "plate": "30A-54321",
  "checked_plate": "30A-54321",
  "preview_url": "",
  "manual_fallback": true,
  "manual_reason": "Camera mất kết nối / không có tín hiệu",
  "requires_reason": true,
  "can_confirm": true,
  "html": "...(HTML render từ _gate_result.html)..."
}
```
Khi xác nhận thành công (`action='confirm'` hoặc `'pay'`), payload có thêm:
- `record_id`, `slot_name` (chiều vào), `print_invoice`, `invoice_print_url` (chiều ra), `manual_fallback_used: true`.

---

## 3. Việc cần làm phía giao diện

### 3.1 Màn hình `/entry` và `/exit` (`templates/html/gate.html`, `static/js/gate.js`)
1. **Chuyển chế độ nguồn dữ liệu**:
   - Bên cạnh tab `Camera` và `Tải ảnh`, thêm tab/nút **Nhập tay dự phòng** (`data-source="manual"`).
   - Thêm `<input type="hidden" name="manual_fallback" id="manual-fallback-input" value="{{ '1' if manual_fallback else '0' }}">`.
   - Khi chuyển sang chế độ **Nhập tay dự phòng**:
     - Tắt luồng camera nếu đang chạy; xóa `token` tạm (nếu muốn chuyển hẳn sang không ảnh).
     - Hiện banner cảnh báo nhẹ (màu cam/hổ phách): *"Chế độ nhập tay dự phòng (không có ảnh camera) — bắt buộc ghi rõ lý do"*.
     - Cho phép bấm nút **Đối chiếu** (`#recognize-button`, luôn hiện khi đang ở chế độ `manual`, không bị ẩn vì `hasPreview === false`).
     - Hiện khung **Lý do nhập tay dự phòng (bắt buộc)** gồm:
       - Các chip/select chọn nhanh từ `manual_reasons` (khi chọn sẽ điền vào ô `input[name="manual_reason"]`, riêng *"Lý do khác"* thì focus vào ô nhập để nhân viên gõ).
       - Ô `<input type="text" id="manual-reason" name="manual_reason" maxlength="300" placeholder="Nhập lý do không có ảnh camera...">`.
2. **Ràng buộc nút Xác nhận trong `static/js/gate.js`**:
   - Khi đang ở chế độ `manual`:
     - Không chặn nút `#recognize-button` khi chưa có ảnh (`hasPreview = false`).
     - Nút `#confirm-button` (và `#pay-button` ở chiều ra) chỉ bật khi:
       - Đã đối chiếu thành công (`canConfirm === true` và `plate` khớp `checked_plate`), **VÀ**
       - `manual_reason.trim().length >= 3`.
     - Nếu nhân viên sửa `plate` sau khi đối chiếu -> khóa lại nút xác nhận và nhắc bấm **Đối chiếu** lại.
   - **Quan trọng (không làm gãy test cũ)**:
     - Giữ nguyên hành vi mặc định khi `source` là `camera` hoặc `upload` (các test trong `tests/gate_camera.test.js` và `tests/test_gate.py` phải vẫn xanh 100%, đặc biệt `GET /exit?plate=51F-12345` vẫn phải giữ `#confirm-button` ở trạng thái `disabled`).

### 3.2 Màn hình 2 làn `/lanes` & `/gate/lanes` (`templates/html/gate_menu.html`)
1. Trên mỗi làn (`data-lane-form="entry"` và `data-lane-form="exit"`):
   - Thêm nút bật/tắt **Nhập tay dự phòng** nhỏ gọn ngay khu điều khiển của từng làn (cùng với `<input type="hidden" name="manual_fallback" value="0" data-lane-manual="{{ direction }}">`).
   - Khi bật chế độ nhập tay trên một làn:
     - Hiện nút **Đối chiếu thủ công** (gửi POST inline `inline=1&action=manual_check&manual_fallback=1&plate=...&manual_reason=...` về `/entry` hoặc `/exit`).
     - Hiện khung chọn/nhập **Lý do nhập tay dự phòng** (`name="manual_reason"`, có gợi ý từ `manual_reasons`).
     - Sau khi nhận JSON `ok: true, can_confirm: true`: đổ `payload.html` vào vùng kết quả của làn, lưu `checked_plate`, và bật nút **Xác nhận Xe vào** / **Xác nhận Xe ra** / **Thanh toán & In** khi `manual_reason` đủ ≥ 3 ký tự.
     - Sau khi xác nhận thành công (`manual_fallback_used: true`): hiển thị thông báo thành công inline, reset ô nhập & lý do của làn đó để sẵn sàng cho lượt tiếp theo (và mở in hóa đơn nếu `action=pay`).

### 3.3 Hiển thị kết quả đối chiếu (`templates/html/_gate_result.html`)
- Nếu `manual_fallback` là `True`, hiển thị một nhãn/badge nhỏ *"Đối chiếu thủ công (không có ảnh)"* trong khối kết quả để nhân viên dễ phân biệt với lượt có ảnh camera.

---

## 4. Ràng buộc kỹ thuật & Tiêu chí nghiệm thu
- Vanilla JS, không thêm thư viện/CDN ngoài; bám phong cách KiotViet/Cabin hiện tại; tiếng Việt có dấu.
- Chạy kiểm thử toàn bộ không được có lỗi mới:
  1. `python -m unittest discover -s tests -p "test_gate.py" -v` — xanh 100%.
  2. `python -m unittest discover -s tests -p "test_manual_gate_fallback.py" -v` — xanh 100%.
  3. `node --test tests/gate_camera.test.js` — xanh 100%.
- Kiểm tra thủ công:
  - Mở `/entry`, bật *Nhập tay dự phòng*, gõ biển số → bấm *Đối chiếu* → nhập lý do → bấm *Xác nhận xe vào* → xe vào bãi thành công, `/history` hiển thị ghi chú `[Nhập tay dự phòng - <user>: <lý do>]`.
  - Mở `/exit` và `/lanes`, thực hiện tương tự cho cả làn vào và làn ra (bao gồm *Thanh toán & In*).
