# NHẬT KÝ SỬ DỤNG CÔNG CỤ AI (MẪU 06) & CHƯƠNG 6
## Đề tài: Hệ thống Quản lý Bãi đỗ xe Thông minh tích hợp AI (`Smart Parking – du_an_TH1`)

- **Học phần:** Thực hành 1 (`INF302`) – Viện Công nghệ Thông tin, Trường Đại học Sư phạm Hà Nội 2
- **Người tổng hợp:** Bi / Bia (`247480201060-png` – Nhánh `bia`, TV6)
- **Phạm vi đối chiếu:** toàn bộ tài liệu kỹ thuật, mã nguồn và lịch sử Pull Request trên `tunghoclm/du_an_TH1`.

---

## 1. Bảng tổng hợp sử dụng AI qua các giai đoạn (Mục 6.1)

| Giai đoạn | Hạng mục có AI hỗ trợ | Nội dung AI gợi ý | Phần nhóm tự kiểm tra & chỉnh sửa | Cách kiểm chứng thực tế |
|---|---|---|---|---|
| **1. Khảo sát & Phân tích yêu cầu (SRS)** | Chuẩn hóa bảng so sánh giải pháp, danh sách `FR01`–`FR18`, `NFR01`–`NFR05` và ma trận truy vết (`docs/01-SRS/SRS_Smart_Parking_Mau02.md`) | Gợi ý khung cấu trúc Mẫu 02, cách diễn đạt tiêu chí SMART và biểu đồ Use Case dạng Mermaid | Đối chiếu lại từng yêu cầu với code thật (`app.py`, `py/*`), loại bỏ mô tả tính năng chưa làm (như webhook ngân hàng, barie PLC) và đưa vào mục Out-of-scope | Review chéo PR `#12` bởi Trần Ngọc An (`Anday10`) và Phan Việt Tùng (`tunghoclm`) |
| **2. Thiết kế hệ thống & CSDL** | Rà soát ERD 18 bảng, phân tích chuẩn hóa 3NF, Sequence Diagram và đặc tả hợp đồng REST API (`docs/02-Design/*.md`) | Gợi ý phát hiện các cột snapshot lịch sử (`parking_records.vehicle_type_name`, `ticket_payments.plate_number`) và sơ đồ tuần tự | Kiểm tra từng tên bảng, cột, chỉ mục `idx_*` trực tiếp từ `SQL/schema.sql`, `SQL/operation_alerts.sql`, `SQL/support_ai.sql`; xác nhận rõ `PRAGMA query_only = ON` cho Chatbot | Review chéo PR `#14` trên HEAD `7189b62` |
| **3. Phát triển, Sửa lỗi & Kiểm thử tự động** | Hỗ trợ rà soát lỗi biên, sinh khung unit test (`test_employees_and_permissions.py`, mở rộng `test_ip_camera.py`, `test_operation_alerts.py`, `test_support_feedback_and_eval.py`) | Gợi ý ca kiểm thử giá trị biên (cổng TCP `0`/`70000`, Formula Injection có khoảng trắng đầu, `Bearer` token trong PII scrubber, ca đêm `22:00→06:00`) | Nhóm chạy trực tiếp trên máy cục bộ, sửa fixture khi lệch tham số hàm (ví dụ `_park()`, `_insert_record()`, nối query param `limit` trong `support_chat.py`) | Chạy `python -m unittest discover -s tests -v`, `node --test`, `python py/evaluate_chatbot.py` |
| **4. Tài liệu QA & Hồ sơ QLDA** | Tổng hợp bảng 36 Test Cases (Phụ lục B), Bug Log (`BUG-01`–`BUG-05`), dàn ý Slide 18 trang và kịch bản Video Demo | Gợi ý cách gom nhóm ca kiểm thử theo phân vùng tương đương / giá trị biên và cấu trúc trình bày rõ ràng | Đối chiếu toàn bộ số liệu test chạy thật (237 Python `unittest`, 43 Node tests, `21/21` & `12/12` Chatbot eval) và kiểm tra link nội bộ trong repo | Rà soát trên nhánh `minh` (PR `#18`) và nhánh `bia` |

---

## 2. Bài học kinh nghiệm và kiểm soát sai sót của AI (Mục 6.2)

### 2.1. Tình huống AI hỗ trợ hiệu quả
- **Phát hiện lỗ hổng nhỏ ở biên:** Kiểm tra `export_stats.py` và `parking_employees.py` cho thấy một số ô văn bản có khoảng trắng đầu trước `=`, `+`, `-`, `@` vẫn có thể bị bảng tính hiểu nhầm là công thức; đồng thời `support_feedback.py` chưa bắt chuỗi `Bearer <token>` hoặc `mật khẩu mới là ...`.
- **Chuẩn hóa tài liệu kỹ thuật nhất quán với mã nguồn:** Chuyển đổi lược đồ SQL và route Flask thành ERD Mermaid, từ điển CSDL 18 bảng và bảng đặc tả 36 test cases dễ đối chiếu.

### 2.2. Tình huống AI đề xuất chưa sát và cách nhóm phát hiện
1. **Nhầm đường dẫn kho tri thức Chatbot:** Tài liệu cũ ghi `data/support_knowledge.json`, trong khi mã nguồn thực tế (`py/support_knowledge.py`, `py/train_chatbot.py`) đọc `assets/support_knowledge.json`. Nhóm đã đối chiếu trực tiếp mã nguồn để sửa đúng trong `SKILL.md`, SRS và FAQ.
2. **Gọi sai chữ ký hàm helper trong test:** Khi bổ sung unit test mới cho `test_operation_alerts.py` (`_park(..., entry_time=...)`) và `test_hourly_statistics.py` (`_insert_record(..., fee=...)`), bộ test báo `TypeError` ngay ở lần chạy đầu; nhóm đọc lại helper thật trong file test và sửa đúng cách gọi (`_set_entry_time`).
3. **Giả định API `/api/support/ai/feedback` đã đọc tham số `limit`:** Khi kiểm thử `GET /api/support/ai/feedback?limit=notanumber`, kết quả trả `200` thay vì `400` vì `support_chat.py` chưa chuyển tiếp `request.args.get('limit')` sang `support_feedback.list_feedback`. Nhờ chạy test thực tế, nhóm phát hiện và nối đúng luồng.

---

## 3. Tuân thủ bảo mật và bản quyền (Mục 6.3)

### 3.1. Nguyên tắc bảo mật dữ liệu
- **Không gửi dữ liệu nhạy cảm lên dịch vụ AI bên ngoài:** Không đưa khóa bí mật (`FLASK_SECRET_KEY`, `PLATE_API_TOKEN`), mật khẩu thật, số điện thoại, email, tài khoản ngân hàng cá nhân hay biển số khách hàng thật vào prompt, mã nguồn, kho tri thức `assets/support_knowledge.json` hoặc bộ kiểm thử.
- **Vận hành nội bộ 100% offline:** Cả mô-đun nhận diện biển số (YOLO/EasyOCR) và Trợ lý AI hỗ trợ nội bộ (`tfidf-v1` + `PRAGMA query_only = ON`) đều chạy cục bộ trên máy chủ Smart Parking, không có SDK/HTTP gọi API LLM bên ngoài.
- **Tách riêng tệp nhạy cảm và Phiếu đánh giá chéo:** Tệp `.env` và `cache/secrets/` nằm trong `.gitignore`; Phiếu đánh giá chéo lần 2 (Mẫu 09) do từng thành viên tự nộp riêng qua LMS, **tuyệt đối không** đưa vào kho mã nguồn.

### 3.2. Giấy phép các thư viện mã nguồn mở chính

| Thư viện / Công cụ | Vai trò trong dự án | Giấy phép |
|---|---|---|
| **Flask** | Web framework & routing backend | BSD-3-Clause |
| **SQLite 3** (`sqlite3` Python) | Cơ sở dữ liệu nhúng cục bộ | Public Domain |
| **OpenCV (`opencv-python`)** | Tiền xử lý ảnh, cắt vùng biển số & đọc luồng Camera IP | Apache-2.0 |
| **EasyOCR** | Nhận dạng ký tự biển số cục bộ (CRAFT + CRNN) | Apache-2.0 |
| **Ultralytics YOLO** | Phát hiện vùng biển số (`plate_yolov8n.pt`, tùy chọn) | AGPL-3.0 (lưu ý tuân thủ khi phân phối thương mại) |
| **openpyxl / ReportLab** | Xuất báo cáo Excel (`.xlsx`) và PDF (`.pdf`) | MIT / BSD-style |
| **DejaVu Fonts** | Font tiếng Việt đóng gói tại `assets/fonts/` | Bitstream Vera / Arev (`LICENSE.txt`) |
