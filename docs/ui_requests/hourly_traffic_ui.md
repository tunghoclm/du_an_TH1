# Yêu cầu giao diện — Thống kê lưu lượng xe vào / ra theo từng giờ (dành cho Gemini Hydrogen)

> **Phần backend đã hoàn thành 100% và đã kiểm thử tự động**:
> - Truy vấn SQLite thời gian thực: `database.get_hourly_traffic(start_date, end_date, gate_names)`.
> - Endpoint API Dashboard: `GET /api/dashboard` đã tích hợp `hourly_traffic`.
> - Dedicated API Thống kê: `GET /api/statistics/hourly`.
> - Xuất file Excel (.xlsx) đã có sheet `Lưu lượng theo giờ`.
> - Xuất file PDF (.pdf) đã có bảng 2 cột sáng / chiều `3. LƯU LƯỢNG XE THEO GIỜ (00:00 – 23:00)`.
>
> 👉 **Nhiệm vụ của bạn**: Chỉ thực hiện phần giao diện (Frontend) trên HTML/JS/CSS, không sửa file trong `py/` hay `SQL/`.

---

## 1. Cấu trúc dữ liệu & Hợp đồng API (Backend đã cung cấp)

Mỗi phần tử trong danh sách 24 giờ đại diện cho 1 khung giờ từ `00:00` đến `23:59`:

```json
[
  {
    "hour": 0,
    "label": "00:00",
    "time_range": "00:00 - 00:59",
    "entries": 2,
    "exits": 1,
    "total": 3
  },
  ...
  {
    "hour": 23,
    "label": "23:00",
    "time_range": "23:00 - 23:59",
    "entries": 0,
    "exits": 0,
    "total": 0
  }
]
```

### Các nguồn dữ liệu frontend có thể lấy:
1. **Trên trang Dashboard (`templates/html/index.html`)**:
   - Lúc render trang lần đầu: biến Jinja2 `hourly_traffic` (và `stats.hourly_traffic`).
   - Khi đổi kỳ ngày hoặc đổi cổng lọc: gọi AJAX `GET /api/dashboard?range=...&gates=...`. Response JSON trả về `data.hourly_traffic` gồm 24 phần tử.
2. **Trên trang Thống kê (`templates/html/statistics.html`)**:
   - Lúc render trang lần đầu: biến Jinja2 `hourly_traffic` (và `stats.hourly_traffic`).
   - Dedicated API: `GET /api/statistics/hourly?range=today|yesterday|7days|30days|custom&from=YYYY-MM-DD&to=YYYY-MM-DD&gate=...`
     Trả về:
     ```json
     {
       "ok": true,
       "range": "today",
       "label": "hôm nay",
       "date_from": "2026-11-27",
       "date_to": "2026-11-27",
       "gate": "Cổng chính",
       "hourly": [ ... 24 phần tử ... ],
       "totals": {
         "entries": 12,
         "exits": 8,
         "total": 20
       }
     }
     ```

---

## 2. Các việc cần làm phía giao diện

### 2.1 Cập nhật biểu đồ Lưu lượng xe trên Dashboard (`templates/html/index.html`)
- **Hiện trạng**: Biểu đồ SVG hiện tại (`Lưu lượng xe vào / ra`) đang dùng đường cong mẫu giả định với các mốc giờ thô (06:00, 09:00, 12:00, 17:00).
- **Yêu cầu nâng cấp**:
  - Dùng dữ liệu 24 giờ thật từ `hourly_traffic` (mảng 24 phần tử `hour` 0..23).
  - Trong hàm `refreshDashboard()` ở thẻ `<script>` của `index.html`:
    - Đọc `data.hourly_traffic`.
    - Tính giá trị max của `entries` và `exits` qua 24 giờ để scale trục Y.
    - Vẽ 2 đường xu hướng (hoặc biểu đồ cột kép / SVG path) biểu diễn lượt **Vào** (`#0070f4`) và lượt **Ra** (`#1ca7ec`) qua 24 khung giờ (`00h` đến `23h`).
    - Thêm tooltip đơn giản khi hover chuột vào từng cột/điểm giờ: hiện `Khung giờ (VD: 08:00 - 08:59): X vào · Y ra`.

### 2.2 Thêm khối hiển thị Lưu lượng theo giờ trên trang Thống kê (`templates/html/statistics.html`)
- Khi người dùng ở trang `/statistics`:
  - Thêm một phân đoạn hoặc bảng "Lưu lượng xe theo giờ (00:00 – 23:00)":
    - Có thể dạng bảng cuộn hoặc 2 cột bảng (Sáng 00h–11h bên trái, Chiều/Tối 12h–23h bên phải) tương tự như bản in PDF.
    - Mỗi dòng hiển thị: `Khung giờ`, `Lượt vào`, `Lượt ra`, `Tổng lượt`.
    - Dòng tổng cộng ở cuối bảng: hiển thị tổng số xe vào, ra và tổng lượt cả ngày (khớp với số liệu KPI của kỳ).
  - Có thanh tiến trình (progress bar nhỏ) hoặc màu nổi bật ở những khung giờ cao điểm (giờ có lượng xe đông nhất) để nhân viên dễ nhận biết.

---

## 3. Ràng buộc kỹ thuật & Thẩm mỹ
1. **Không dùng thư viện bên ngoài hay CDN** (giữ nguyên phong cách vanilla JS / CSS hiện hành của dự án).
2. **Bố cục chuẩn KiotViet**: Màu xanh chủ đạo `#0070f4`, màu phụ `#1ca7ec`, nền `#f4f7fc` / `#f8fafc`, bo góc 8-14px, font chữ `Inter`.
3. **An toàn bảo mật & Tiếng Việt**:
   - Sử dụng `textContent` khi chèn chuỗi động.
   - Định dạng số tiền/số lượt bằng dấu chấm phân cách hàng nghìn (ví dụ `1.250`).
4. **Responsive**: Hoạt động mượt mà trên cả desktop và màn hình di động (≥ 360px).
