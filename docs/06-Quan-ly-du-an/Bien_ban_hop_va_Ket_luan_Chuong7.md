# CHƯƠNG 7 (KẾT LUẬN) & PHỤ LỤC D (BIÊN BẢN HỌP TIÊU BIỂU)
## Đề tài: Hệ thống Quản lý Bãi đỗ xe Thông minh tích hợp AI (`Smart Parking – du_an_TH1`)

- **Học phần:** Thực hành 1 (`INF302`) – Viện Công nghệ Thông tin, Trường Đại học Sư phạm Hà Nội 2
- **Người tổng hợp:** Bi / Bia (`247480201060-png` – Nhánh `bia`, TV6)

---

## 1. Đối chiếu kết quả đạt được với mục tiêu SMART (Mục 7.1)

| Tiêu chí SMART | Mục tiêu đặt ra (Chương 1) | Kết quả thực tế & minh chứng trong kho mã | Đánh giá |
|---|---|---|---|
| **Specific** | Hoàn thành đủ 3 phân hệ: Cổng/Cabin + AI Biển số; Quản trị ERP; Trợ lý AI nội bộ + Cổng khách hàng | Đủ các module `app.py`, `py/plate_*.py`, `py/ip_camera.py`, `py/parking_*.py`, `py/support_*.py`, `templates/html/*`, `SQL/*.sql` | **Đạt** |
| **Measurable** | `>= 30` test cases hệ thống & bảo mật; bộ test tự động ổn định; Chatbot đạt `100%` bộ kiểm thử sự thật/riêng tư với `0%` rò rỉ | **36** Test Cases (Phụ lục B), **237** bài Python `unittest`, **43** bài Node UI (`node --test`), `evaluate_chatbot.py`: `21/21` (Tập #1) và `12/12` (Tập #2), `Macro-F1 = 100.0%`, `0` câu rò rỉ | **Đạt** |
| **Achievable** | Chạy cục bộ bằng Python + SQLite không cần GPU rời hay API đám mây | Đã xác minh chạy hoàn toàn offline trên CPU cục bộ (kiểm thử chặn socket mạng trong `test_support_settings.py`) | **Đạt** |
| **Relevant** | Phù hợp nghiệp vụ bãi xe Việt Nam (biển 1/2 dòng, đa khung giờ/âm lịch, phân quyền cổng, bảo mật PII) | Hỗ trợ chuẩn hóa biển số VN, dự phòng nhập tay bắt buộc lý do, tính phí qua đêm/trần 24h, lịch âm/dương, chống Formula Injection và ẩn mật khẩu RTSP | **Đạt** |
| **Time-bound** | Quản lý tiến độ theo nhánh cá nhân, PR và review chéo của 6 thành viên, chốt báo cáo & tag `v1.0` trong tháng 12/2026 | Đã thiết lập đủ 6 tài khoản collaborator, 6 nhánh cố định (`tung`, `hieu`, `an`, `dung`, `minh`, `bia`), hoàn tất các đợt PR có review chéo bằng merge commit | **Đang chốt nộp** |

---

## 2. Hạn chế và hướng phát triển (Mục 7.2)

### 2.1. Hạn chế hiện tại
- **Điều kiện ảnh khó:** Ảnh chụp ngược sáng mạnh, chói đèn pha, mưa đêm hoặc biển số mờ/gãy nặng vẫn cần nhân viên xác nhận hoặc dùng chế độ dự phòng nhập tay.
- **Chưa tích hợp phần cứng vật lý:** Hệ thống chưa điều khiển trực tiếp barie điện (relay PLC/RS485/GPIO) hoặc cảm biến vòng từ theo từng ô đỗ.
- **Cấu hình VietQR demo bị khóa:** Để tránh lộ tài khoản ngân hàng cá nhân trên bản nộp demo, phần lưu cấu hình và nút `Chuyển khoản VietQR` đang để trạng thái khóa `disabled`.
- **Dữ liệu kiểm thử mô phỏng:** Kiểm thử tự động Camera IP dùng `_FakeCapture` và ảnh tổng hợp OpenCV; chưa đo thực nghiệm trên tập ảnh thực tế quy mô lớn tại bãi xe cố định.

### 2.2. Hướng phát triển
- Thu thập tập ảnh biển số thực tế (đã ẩn thông tin nhạy cảm) để huấn luyện tinh chỉnh mô hình YOLOv8 riêng cho bãi xe triển khai.
- Tích hợp mạch điều khiển barie vật lý qua giao thức nối tiếp/HTTP nội bộ và nhận diện tự động trạng thái ô trống từ camera toàn cảnh.
- Mở rộng đối soát thanh toán VietQR qua webhook ngân hàng trong môi trường sản xuất (khi có tài khoản doanh nghiệp riêng).
- Bổ sung báo cáo tổng hợp chi phí/doanh thu theo ca trực và giao diện di động chuyên biệt cho nhân viên tuần bãi.

---

## 3. Bài học làm việc nhóm và quản lý dự án (Mục 7.3)

- **Phân tách phạm vi module rõ ràng giảm xung đột Git:** 3 thành viên lập trình (`tung`, `hieu`, `an`) làm việc trên 3 cụm mã độc lập; 3 thành viên tài liệu/QA/QLDA (`dung`, `minh`, `bia`) làm việc trên từng thư mục con riêng trong `docs/` (`01-SRS/`, `02-Design/`, `03-Testing/`, `05-Slide-Demo/`, `06-Quan-ly-du-an/`).
- **Review chéo ghim đúng HEAD và giữ lịch sử bằng merge commit:** Không dùng `squash` hay `force-push`, bảo toàn đầy đủ đóng góp cá nhân của cả 6 thành viên trên nhánh `main` và GitHub Insights.
- **Tự động hóa kiểm tra trước khi chốt merge:** Luôn chạy bộ kiểm thử bị ảnh hưởng trên commit cuối cùng trước khi approve/merge, giúp bắt sớm lỗi `TypeError`, tham số API thiếu và tài liệu lỗi thời so với mã nguồn.

---

## Phụ lục D. Biên bản họp nhóm tiêu biểu

### Biên bản họp #01 — Khởi động & Phân công nhóm 6 thành viên
- **Thời gian:** Giai đoạn đầu kỳ (theo kế hoạch `Phan_cong_nhom_6_nguoi_INF302_v2.docx`)
- **Thành phần:** Đủ 6 thành viên — Phan Việt Tùng (`tung`, Nhóm trưởng), Phạm Hải Hiệu (`hieu`), Trần Ngọc An (`an`), Nguyễn Minh Dũng (`dung`), Nguyễn Quang Minh (`minh`), Bi (`bia`).
- **Nội dung thống nhất:**
  1. Chia 3 dev độc lập (Core/AI Biển số & Cổng; Quản trị ERP/Phí/Hóa đơn/Nhân sự; Chatbot TF-IDF & Cổng User) và 3 thành viên tài liệu/QA/QLDA (`docs/01-SRS/` đến `docs/06-Quan-ly-du-an/`).
  2. Quy định Git bắt buộc: mỗi thành viên dùng đúng nhánh cố định, đúng email GitHub cá nhân, mở PR vào `main`, ít nhất 1 thành viên khác review trước khi merge bằng `Create a merge commit`.
  3. Quy tắc an toàn: tuyệt đối không đưa API key, mật khẩu thật, thông tin ngân hàng cá nhân hay Phiếu đánh giá chéo Mẫu 09 vào repo.

### Biên bản họp #02 — Rà soát đợt PR #10–#13 & Cập nhật mô-đun cốt lõi (09/12/2026)
- **Kết quả đạt được:**
  - Hợp nhất PR `#10` (`tung` – sửa `parking.js`, kiểm tra cổng TCP & ẩn mật khẩu URL camera IP, tham số ngày SQLite 3.13, benchmark OCR).
  - Hợp nhất PR `#11` (`hieu` – chống Formula Injection xuất nhân sự/bảng lương, căn cột Excel, thêm `test_employees_and_permissions.py`).
  - Hợp nhất PR `#12` (`dung` – đặc tả SRS Mẫu 02, Thiết kế Mẫu 03, cập nhật FAQ tiếng Việt).
  - Hợp nhất PR `#13` (`an` – chuẩn hóa cosine unigram TF-IDF nâng Tập #1 lên `21/21`, thêm `Macro-F1`, bảng chỗ trống theo khu trên `/user`).
- **Tồn đọng chuyển tiếp:** Đăng nhập và bổ sung phần QA của Minh (`minh`), quyền collaborator và hồ sơ QLDA/Slide của Bi (`bia`).

### Biên bản họp #03 — Rà soát QA, Cấp quyền TV6 & Khóa cấu hình demo (11–22/12/2026)
- **Kết quả đạt được:**
  - Hoàn tất PR `#15` (`tung`, HEAD `83a0563`): khóa `disabled` cấu hình VietQR tại `/settings?section=payment` & làn ra Cabin; gỡ nút `Đưa vào làn ra` trên cabin 2 làn; đủ 5 thành viên còn lại review/comment đúng HEAD trước khi merge vào `main` (`a04f1f5`).
  - Đang chờ rà soát & hợp nhất các PR còn mở: `#14` (`dung`), `#16` (`hieu`), `#17` (`an`), `#18` (`minh`) cùng PR tài liệu TV6 của `bia`.
  - Xác nhận đủ 6 tài khoản collaborator (`tunghoclm` = `admin`; 5 thành viên còn lại = `write`) sẵn sàng chốt bản nộp `v1.0`.

> **Ghi chú:** File Excel quản lý dự án (Sheet 01–07) và bản PDF Slide/Báo cáo tổng kết sẽ được bổ sung hoàn chỉnh khi chốt số liệu GitHub cuối kỳ trước khi gắn tag `v1.0`.
