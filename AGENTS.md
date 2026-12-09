# Smart Parking (`du_an_TH1`) — Agent Instructions

## 1. Quy tắc chung trong kho mã

1. Xác minh thư mục gốc hiện tại trước khi sửa mã; kiểm tra `git status --short --branch` và giữ nguyên mọi thay đổi sẵn có của người dùng. Không dùng `git reset --hard`, `git clean` hay xóa dữ liệu chạy thử trong `cache/`.
2. Đối chiếu trực tiếp với mã nguồn và `tests/` trước khi kết luận, vì một số ghi chú trong `README.md` có thể cũ hơn giao diện hiện tại (ví dụ: trang HTML `/settings` đã chuyển sang bố cục KiotViet không còn render tab `section=ai`; việc quản trị và huấn luyện AI đi qua `/api/support/ai/*` và CLI `py/train_chatbot.py`).
3. Không đưa khóa bí mật (`PLATE_API_TOKEN`, `FLASK_SECRET_KEY`, mật khẩu, thông tin cá nhân thật) vào mã nguồn, log, kho kiến thức chatbot, bộ kiểm thử hoặc nội dung hội thoại.
4. Trợ lý AI hỗ trợ nội bộ chạy **100% cục bộ** bằng Python thuần + SQLite chỉ đọc cho số liệu tổng hợp. Tuyệt đối không gắn thêm SDK/HTTP gọi API LLM bên ngoài hoặc đọc biến môi trường nhà cung cấp AI cũ (`GEMINI_API_KEY`, `SUPPORT_AI_*`).
5. Mọi thao tác ghi SQLite dùng giao dịch rõ ràng (`BEGIN IMMEDIATE` khi cần đồng bộ), còn các truy vấn tra cứu trực tiếp của chatbot phải bật `PRAGMA query_only=ON`.

## 2. Phân tách phạm vi công việc

- Khi yêu cầu chỉ liên quan đến **Trợ lý AI nội bộ / hộp thư Hỗ trợ**, kích hoạt và tuân thủ skill `.agents/skills/smart-parking-chatbot/SKILL.md`; không tự ý kéo theo thay đổi ở YOLO/EasyOCR, camera cổng `/gate`, bảng lương nhân viên hay hóa đơn trừ khi người dùng yêu cầu.
- Khi người dùng nói **"chỉ chỗ"**, **"cách làm"**, **"để tôi làm"**: chỉ rõ đường dẫn file, hàm, câu lệnh và không tự sửa file.
- Khi người dùng yêu cầu **"làm"**, **"áp dụng"**, **"train"**, **"train tiếp"**: thực thi trực tiếp quy trình cục bộ, kiểm tra kết quả thật và báo cáo ngắn gọn bằng tiếng Việt (số mục, số mẫu duy nhất, fingerprint, kết quả đánh giá độc lập, trạng thái mô hình đang chạy).

## 3. Lệnh kiểm thử nhanh

- Kiểm thử riêng phần Hỗ trợ & Chatbot AI:
  ```powershell
  python -m unittest discover -s tests -p "test_support*.py" -v
  ```
- Đánh giá độc lập chất lượng chatbot (không ghi vào dữ liệu vận hành):
  ```powershell
  python py/evaluate_chatbot.py
  ```
- Huấn luyện / kiểm tra ứng viên chatbot từ CLI:
  ```powershell
  python py/train_chatbot.py --eval-only
  python py/train_chatbot.py
  ```
- Kiểm thử toàn bộ dự án:
  ```powershell
  python -m unittest discover -s tests -v
  node --test tests/gate_camera.test.js tests/parking_ui.test.js tests/history_filter.test.js
  ```
