# KẾ HOẠCH VÀ BÁO CÁO KIỂM THỬ HỆ THỐNG (MẪU 04)
## Đề tài: Hệ thống Quản lý Bãi đỗ xe Thông minh tích hợp AI (`Smart Parking – du_an_TH1`)

- **Học phần:** Thực hành 1 (`INF302`) – Viện Công nghệ Thông tin, Trường Đại học Sư phạm Hà Nội 2
- **Người phụ trách QA:** Nguyễn Quang Minh (`247480201056-cyber` / `minhhoccode` – Nhánh `minh`)
- **Ngày cập nhật kết quả xác minh:** 12/12/2026 (đối chiếu trên `main` @ `b21d6c9`)

---

## 1. Kế hoạch và phương pháp thiết kế kiểm thử (Mục 5.1)

### 1.1. Mục tiêu và phạm vi kiểm thử
Kiểm chứng toàn diện 03 phân hệ chức năng (`FR01`–`FR18`) và các yêu cầu phi chức năng (`NFR01`–`NFR05`) trên môi trường SQLite cô lập cục bộ, đảm bảo không có hồi quy trước khi hợp nhất nhánh thành viên vào `main`:
1. **Phân hệ 1 (Cổng, Cabin, AI Biển số & Cảnh báo vận hành):** Chuẩn hóa biển số VN, tiền xử lý ảnh/tọa độ khung nhận diện, kết nối proxy Camera IP, chế độ dự phòng nhập tay có lý do, cảnh báo lưu bãi/gần đầy/lệch biển số.
2. **Phân hệ 2 (Quản trị ERP):** Sơ đồ bãi đỗ & bảo trì, tính phí đa khung giờ/block/trần 24h/ân hạn, khách hàng & vé tháng, hóa đơn & lọc giây `HH:MM:SS`, nhân sự/chấm công/bảng lương/phân quyền theo cổng, thống kê 24h & xuất Excel/PDF/CSV.
3. **Phân hệ 3 (Trợ lý AI Nội bộ & Cổng Khách hàng):** Suy luận TF-IDF 100% offline, nối ngữ cảnh nhiều lượt, tra cứu chỗ trống & ước tính phí bằng `PRAGMA query_only = ON`, lọc PII trong góp ý, cổng kiểm định ứng viên độc lập và hộp thư hỗ trợ 1-1.

### 1.2. Kỹ thuật thiết kế ca kiểm thử
- **Phân vùng tương đương (Equivalence Partitioning):** Phân nhóm biển số hợp lệ (ô tô 1 dòng, xe máy 2 dòng, series 2 chữ) và không hợp lệ; vai trò `admin` / `manager` (theo cổng) / `user` / tài khoản `locked`; câu hỏi Chatbot trong phạm vi, ngoài phạm vi và prompt injection.
- **Phân tích giá trị biên (Boundary Value Analysis):** Mốc chuyển khung giờ (`12:59` → `13:00:00`), phút miễn phí đầu (`free_minutes`), phút ân hạn (`grace_minutes`), trần phí 24 giờ (`daily_cap`), cổng TCP Camera IP (`0`, `1`, `65535`, `70000`), giới hạn ký tự ghi chú (`500` / `2.000`), ngưỡng tin cậy Chatbot (`0.35`–`0.95`) và giới hạn phân trang (`20/50/100`).
- **Kiểm thử cô lập & tái lập (Isolated Reproducible Testing):** Mọi bài kiểm thử tự động tạo file SQLite tạm và thư mục ảnh tạm riêng, chặn socket mạng khi kiểm thử AI, không ghi đè dữ liệu vận hành trong `cache/parking.db`.

---

## 2. Kết quả thực thi kiểm thử tự động & hệ thống (Mục 5.2)

### 2.1. Tổng hợp kết quả chạy kiểm thử thực tế trên `main` (`b21d6c9`)

| Bộ kiểm thử | Lệnh thực thi | Số bài / Ca | Kết quả | Phạm vi & Ghi chú môi trường |
|---|---|---:|---|---|
| **Python `unittest` (20 module)** | `python -m unittest discover -s tests -v` | **237** | **237/237 Đạt** | SQLite tạm cô lập; Camera IP dùng `_FakeCapture`, OCR dùng khung ảnh tổng hợp OpenCV |
| **Node.js UI/DOM (`node:test`, 4 file)** | `node --test tests/gate_camera.test.js tests/parking_ui.test.js tests/history_filter.test.js tests/alerts_ui.test.js` | **43** | **43/43 Đạt** | DOM & `MediaDevices` giả lập (chạy trong `263 ms`) |
| **Đánh giá độc lập Chatbot #1 (Hội thoại)** | `python py/evaluate_chatbot.py --file assets/support_knowledge.json` | **21** | **21/21 Đạt (`100.0%`)** | `0` câu rò rỉ dữ liệu kiểm thử; `Macro-F1 = 100.0%` |
| **Đánh giá độc lập Chatbot #2 (Nghiệp vụ & Riêng tư)** | `python py/evaluate_chatbot.py --file assets/support_knowledge.json` | **12** | **12/12 Đạt (`100.0%`)** | `Macro-F1 = 100.0%`; kiểm chứng `PRAGMA query_only = ON`, mốc `UTC+7` & chặn prompt injection |
| **Đặc tả Test Cases hệ thống (Phụ lục B)** | Đối chiếu [Test_Cases_36_Phu_Luc_B.md](./Test_Cases_36_Phu_Luc_B.md) | **36** | **36/36 Đạt** | Bao phủ đủ 3 phân hệ và 4 hạng mục bảo mật cơ bản |

### 2.2. Phân bổ 237 bài Python `unittest` theo từng module

| Module kiểm thử | Số test | Phạm vi chính |
|---|---:|---|
| `test_gate.py` | 39 | Làn vào/ra, khóa OCR đồng bộ, VietQR, cài đặt cổng/thiết bị, phân quyền nhân viên |
| `test_parking_management.py` | 31 | CRUD khu/ô đỗ, giới hạn loại xe, chuyển xe, xóa lượt có lý do, bảo trì, nhập/xuất Excel |
| `test_parking_fees.py` | 21 | Tính phí đa khung giờ, qua đêm, chồng khung, ân hạn, miễn phí đầu, trần 24h, fallback |
| `test_support_chat.py` | 14 | Phiên chat 1-1, chống gửi trùng `client_id`, CSRF/Origin, rate limit, khóa tài khoản |
| `test_customers_and_accounts.py` | 12 | Phân quyền trang tài khoản, bảo vệ admin gốc, quản lý khách hàng & phương tiện |
| `test_invoices.py` | 12 | Phạm vi hóa đơn đã chốt, lọc biển số/phương thức thanh toán, in phiếu, xuất Excel an toàn |
| `test_plate_live.py` | 12 | Tọa độ khung camera, bypass CRAFT, chạy 100% cục bộ, chấm điểm `benchmark_plate.py` |
| `test_customers_directory.py` | 10 | Bộ lọc nhóm vé tháng, tìm kiếm liên hệ/biển số, chống XSS & formula injection |
| `test_operation_alerts.py` | 10 | Ngưỡng lưu bãi, tỷ lệ lấp đầy (trừ bảo trì), lệch ô–lượt gửi, sự kiện sửa biển OCR |
| `test_support_settings.py` | 10 | Chặn kết nối socket mạng ngoài, cô lập khóa AI cũ, huấn luyện nguyên tử, xuất/nhập JSON |
| `test_hourly_statistics.py` | 9 | Lưu lượng 24 giờ theo cổng, xuất Excel 4 sheet & PDF tiếng Việt |
| `test_plate_preprocess.py` | 9 | Phân dòng biển 1/2 dòng, xoay ảnh, lọc cửa sổ/nền sáng giả |
| `test_support_pricing.py` | 9 | Ước tính phí qua Chatbot nhiều lượt khớp hàm `/exit`, đọc `query_only=ON` |
| `test_support_availability.py` | 8 | Tra cứu chỗ trống hiện tại theo khu/loại xe, từ chối dự báo tương lai & thao tác sửa |
| `test_invoice_periods.py` | 7 | Kỳ báo cáo dương lịch & âm lịch (tháng nhuận, giao thừa Tết), ranh giới cuối ngày |
| `test_support_feedback_and_eval.py` | 7 | Lọc PII góp ý, duyệt admin, cổng chặn hồi quy ứng viên, `Macro-F1` & cổng khách hàng |
| `test_employees_and_permissions.py` | 5 | Tính lương đa chế độ, ca đêm, chống formula injection CSV/XLSX, PDF, phân quyền theo cổng |
| `test_manual_gate_fallback.py` | 5 | Bắt buộc lý do nhập tay dự phòng, chặn xác nhận khi thiếu cả token OCR lẫn cờ thủ công |
| `test_ip_camera.py` | 4 | Chuẩn hóa URL IP Webcam/RTSP, giới hạn cổng TCP `1..65535`, ẩn mật khẩu, snapshot/MJPEG |
| `test_time_filters_hms.py` | 3 | Lọc chi tiết đến giây `HH:MM:SS` trên Hóa đơn, Lịch sử và Thống kê |

---

## 3. Kiểm tra bảo mật cơ bản (Mục 5.3)

| Hạng mục bảo mật | Tiêu chí kiểm chứng | Minh chứng kiểm thử tự động | Trạng thái |
|---|---|---|---|
| **1. Phân quyền RBAC & Trạng thái tài khoản** | `user` bị chặn trang quản trị/nhân sự/cảnh báo/AI admin (`302`/`403`); nhân viên chỉ thao tác đúng cổng & quyền `permissions_json`; tài khoản `locked` bị thu hồi quyền ngay trên request kế tiếp. | `test_customers_and_accounts.py`, `test_employees_and_permissions.py`, `test_operation_alerts.py`, `test_support_settings.py` | **Đạt** |
| **2. Chống XSS & Formula Injection khi xuất file** | Dữ liệu ghi chú/tên chứa `<script>` được escape HTML khi hiển thị & in phiếu; mọi chuỗi bắt đầu bằng `=`, `+`, `-`, `@` (kể cả có khoảng trắng đầu) được bọc tiền tố `'` khi xuất CSV/Excel Hóa đơn, Khách hàng, Nhân sự, Bảng lương và Thống kê. | `test_invoices.py`, `test_customers_directory.py`, `test_employees_and_permissions.py`, `test_hourly_statistics.py` | **Đạt** |
| **3. Bảo vệ CSRF, Same-Origin & Cô lập Chatbot AI** | API `/api/support/*` bắt buộc `X-Support-CSRF` + kiểm tra `Origin`; mọi truy vấn trực tiếp của Chatbot bật `PRAGMA query_only = ON`; kiểm thử chặn toàn bộ `socket.socket.connect` xác nhận 0 kết nối mạng ngoài; chặn prompt injection & yêu cầu mở cổng/xóa ô. | `test_support_chat.py`, `test_support_settings.py`, `test_support_availability.py`, `data/validation/support_facts_privacy.json` | **Đạt** |
| **4. Quản lý bí mật & Ẩn thông tin nhạy cảm** | Khóa phiên khai báo qua `.env.example` (`FLASK_SECRET_KEY`), `.env` nằm trong `.gitignore`; `redact_ip_camera_url` ẩn mật khẩu RTSP khi hiển thị chẩn đoán; `scrub_pii` ẩn SĐT, email, biển số, CCCD, mật khẩu/token trước khi lưu góp ý AI. | `.gitignore`, `.env.example`, `test_ip_camera.py`, `test_support_feedback_and_eval.py` | **Đạt** |

---

## 4. Nhật ký lỗi đã phát hiện và khắc phục (Bug Log)

| Mã lỗi | Mô tả lỗi phát hiện | Thành viên khắc phục | Tham chiếu PR / Commit | Trạng thái |
|---|---|---|---|---|
| `BUG-01` | `static/js/parking.js` ném `TypeError: undefined is not iterable` khi mở hộp thoại sửa khu vực nếu `specSel.options` chưa khởi tạo (`tests/parking_ui.test.js:89` thất bại). | Phan Việt Tùng (`tung`) | PR `#10` (`d37a2d7`) | Đã đóng (43/43 Node test đạt) |
| `BUG-02` | `py/ip_camera.py` chấp nhận cổng TCP vượt `65535` (VD `:99999`) và trả URL chứa mật khẩu RTSP thô; `py/database.py` phát `DeprecationWarning` adapter `datetime` trên Python 3.13. | Phan Việt Tùng (`tung`) | PR `#10` (`8befbf2`) | Đã đóng |
| `BUG-03` | Xuất CSV/Excel danh sách nhân sự và bảng lương trong `py/parking_employees.py` chưa chống Formula Injection; mảng độ rộng cột Excel bảng lương lệch 18/16 cột làm hẹp cột `Lương theo công`. | Phạm Hải Hiệu (`hieu`) | PR `#11` (`a1deb6c`) | Đã đóng |
| `BUG-04` | `_topic_vector` trong `py/support_model.py` chỉ dùng unigram nhưng chấm cosine với vector câu hỏi đã chuẩn hóa L2 gồm cả bigram/trigram, làm tụt điểm 2 ca câu hỏi đa mệnh đề (`19/21`). | Trần Ngọc An (`an`) | PR `#13` (`492459c`) | Đã đóng (Tập #1 đạt `21/21`) |
| `BUG-05` | Tài liệu `README.md` còn ghi chú cũ rằng `/settings` chứa tab `Trợ lý AI` HTML và Excel thống kê có 3 sheet (thực tế đã chuyển sang `/api/support/ai/*` + CLI và 4 sheet). | Nguyễn Quang Minh (`minh`) | Nhánh `minh` (đợt hiện tại) | Đang xử lý |
