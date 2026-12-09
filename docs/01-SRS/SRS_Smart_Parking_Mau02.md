# ĐẶC TẢ YÊU CẦU PHẦN MỀM (SRS – MẪU 02)
## Đề tài: Hệ thống Quản lý Bãi đỗ xe Thông minh tích hợp AI (Smart Parking – `du_an_TH1`)

- **Học phần:** Thực hành 1 (`INF302`) – Viện Công nghệ Thông tin, Trường Đại học Sư phạm Hà Nội 2
- **Phụ trách tài liệu:** Dũng (`koko-nut123` – Nhánh `dung`)
- **Phạm vi đối chiếu mã nguồn:** `app.py`, `py/*`, `SQL/*.sql`, `templates/html/*`, `static/js/*`, `tests/*`

---

## 1. Giới thiệu, khảo sát và phạm vi hệ thống (Chương 1)

### 1.1. Bối cảnh và bài toán thực tế
Tại các bãi gửi xe trường đại học, khu chung cư, bệnh viện và tòa nhà văn phòng quy mô vừa và nhỏ (từ 50 đến vài trăm chỗ đỗ), phương thức ghi vé giấy hoặc thẻ từ đơn lẻ thường gặp 4 hạn chế lớn:
1. **Ùn tắc giờ cao điểm:** Nhân viên phải ghi tay biển số và tự nhẩm tiền gửi xe theo nhiều khung giờ (sáng, chiều, tối, qua đêm).
2. **Thất thoát và sai lệch đối soát:** Khó kiểm soát xe lưu bãi quá hạn, vé tháng hết hạn hoặc sai khác giữa tiền mặt và chuyển khoản ngân hàng.
3. **Phụ thuộc phần cứng chuyên dụng đắt tiền:** Nhiều phần mềm thương mại đòi hỏi máy chủ riêng, đầu đọc thẻ RFID cố định hoặc thuê bao đám mây trả phí hàng tháng.
4. **Rủi ro quyền riêng tư khi tích hợp AI:** Việc gửi hình ảnh biển số hoặc hội thoại hỗ trợ khách hàng lên các API LLM/OCR đám mây bên ngoài tiềm ẩn nguy cơ lộ dữ liệu cá nhân.

**Smart Parking (`du_an_TH1`)** giải quyết trực tiếp các vấn đề trên bằng kiến trúc web cục bộ (**Python Flask + SQLite**), tích hợp **02 mô-đun AI chạy 100% offline**: nhận diện biển số xe Việt Nam (**YOLO + EasyOCR** có chế độ dự phòng nhập tay) và Trợ lý AI hỗ trợ nội bộ (**TF-IDF tiếng Việt** kết hợp tra cứu SQLite chỉ đọc `PRAGMA query_only = ON`).

### 1.2. Khảo sát và so sánh giải pháp hiện có (Bảng 1.1)

| Tiêu chí so sánh | Vé giấy / Sổ tay truyền thống | Hệ thống bãi xe thương mại (Thẻ từ RFID + Barrier công nghiệp) | Giải pháp Camera Cloud AI (SaaS OCR/LLM bên thứ ba) | **Smart Parking (`du_an_TH1`)** |
|---|---|---|---|---|
| **Chi phí triển khai** | Rất thấp, tốn nhân công trực | Cao (đầu đọc thẻ, thẻ từ, tủ điều khiển, phí bản quyền) | Trung bình ban đầu, phát sinh phí API theo lượt quét/chat | **Thấp** (chạy trên PC/Laptop phổ thông, tận dụng Webcam hoặc điện thoại IP Webcam) |
| **Nhận diện biển số** | Không hỗ trợ | Có trên gói cao cấp | Phụ thuộc đường truyền Internet | **100% cục bộ** (`YOLO` + `EasyOCR`), hỗ trợ cả biển 1 dòng ô tô và 2 dòng xe máy VN |
| **Dự phòng khi lỗi camera / ảnh mờ** | Ghi tay hoàn toàn | Phải cấp thẻ phụ thủ công | Bị gián đoạn khi mất mạng | **Chế độ cổng thủ công có kiểm soát** (bắt buộc nhập lý do & ghi log cảnh báo đối soát) |
| **Thanh toán & Hóa đơn** | Thu tiền mặt, không có phiếu in chuẩn | Thường chỉ hỗ trợ tiền mặt/thẻ nội bộ | Tùy nhà cung cấp | **Tích hợp VietQR động**, in phiếu thu nhiệt/A5, xuất Excel/CSV/PDF chống Formula Injection |
| **Hỗ trợ tra cứu chỗ trống & phí** | Hỏi trực tiếp bảo vệ | Bảng LED cố định tại cổng | Chatbot gọi API LLM ngoài (rủi ro lộ dữ liệu) | **Chatbot TF-IDF nội bộ 100% offline** + hộp thư chat trực tiếp với nhân viên trực |
| **Quản trị nhân sự ca trực** | Chấm công giấy | Ít tích hợp sẵn bảng lương | Không tích hợp | **Tích hợp chấm công ca ngày/đêm, phân quyền chi tiết theo cổng & xuất bảng lương** |

### 1.3. Mục tiêu theo tiêu chuẩn SMART
- **Specific (Cụ thể):** Xây dựng hoàn chỉnh 03 phân hệ: (1) Cổng/Cabin & AI nhận diện biển số + Cảnh báo vận hành; (2) Quản trị ERP Bãi đỗ, Vé tháng, Biểu phí khung giờ, Hóa đơn VietQR, Nhân sự & Thống kê; (3) Trợ lý AI nội bộ TF-IDF & Cổng người dùng.
- **Measurable (Đo lường được):** Đạt >= 30 test cases kiểm thử chức năng & bảo mật; bộ kiểm thử tự động vượt mốc > 220 unit tests Python + > 40 UI/JS tests Node; mô hình Chatbot đạt 100% bộ kiểm thử sự thật & quyền riêng tư (`support_facts_privacy.json`) với 0% rò rỉ dữ liệu đánh giá.
- **Achievable (Khả thi):** Triển khai bằng Python 3.10+ thuần và SQLite sẵn có, chạy ổn định trên máy cá nhân Windows/Linux không cần GPU rời.
- **Relevant (Thực tiễn):** Khớp quy định biển số xe Việt Nam, lịch âm/dương khi lọc hóa đơn, thanh toán chuyển khoản VietQR và mô hình phân quyền theo cổng của bãi xe Việt Nam.
- **Time-bound (Đúng hạn):** Hoàn thành mã nguồn, kiểm thử chéo qua nhánh riêng của 6 thành viên, hợp nhất bằng Pull Request có review trên GitHub và đóng gói báo cáo + tag `v1.0` trong học kỳ I (tháng 12/2026).

### 1.4. Phạm vi hệ thống (In-scope & Out-of-scope)

| Hạng mục Trong phạm vi (In-scope) | Hạng mục Ngoài phạm vi (Out-of-scope) |
|---|---|
| Nhận diện biển số từ ảnh tải lên, Webcam trình duyệt và luồng Camera IP (`HTTP MJPEG` / `RTSP`) qua proxy cục bộ | Điều khiển mạch điện relay PLC/Barrier phần cứng vật lý qua cổng RS485/COM |
| Ghi nhận lượt xe vào/ra theo cổng, gán ô đỗ tự động/thủ công, sơ đồ khu vực giới hạn nhóm xe 2 bánh / 4 bánh | Tự động phát hiện xe đỗ sai vạch kẻ bằng camera giám sát từng ô đỗ theo thời gian thực |
| Dự phòng xác nhận xe vào/ra thủ công kèm lý do bắt buộc và cảnh báo biển số lệch OCR / gần giống xe đăng ký | Gửi tin nhắn SMS/Zalo OTP hoặc cổng thanh toán Webhook ngân hàng tự động gạch nợ |
| Quản lý khách hàng, đăng ký/gia hạn vé tháng, tính phí vé lượt đa khung giờ (miễn phí đầu, ân hạn, trần 24h), tạo mã VietQR, in phiếu thu | Ứng dụng di động gốc (Native iOS/Android); hệ thống dùng giao diện Web đáp ứng (Responsive Web) |
| Quản lý nhân viên, phân quyền chi tiết theo từng cổng, lịch trực, chấm công, tính & xuất bảng lương CSV/XLSX/PDF | Tích hợp máy chấm công vân tay/khuôn mặt phần cứng chuyên dụng |
| Trợ lý AI hỗ trợ nội bộ chạy 100% offline (TF-IDF + tra cứu chỗ trống/ước tính phí `query_only=ON`) & chat nội bộ với nhân viên | Kết nối API LLM đám mây bên ngoài (`OpenAI`, `Gemini`, v.v.) — **cấm tuyệt đối theo quy tắc bảo mật dự án** |

---

## 2. Phân tích yêu cầu hệ thống (Chương 2)

### 2.1. Tác nhân hệ thống (Actors)
1. **Quản trị viên (`admin`):** Toàn quyền cấu hình thông tin bãi xe, cổng/làn xe, thiết bị Camera IP, tài khoản ngân hàng VietQR, biểu phí, sơ đồ khu/ô đỗ, hồ sơ nhân sự, phân quyền theo cổng, bảng lương, báo cáo thống kê và huấn luyện/phê duyệt tri thức Trợ lý AI nội bộ.
2. **Nhân viên vận hành (`manager` – phân quyền chi tiết theo cổng):** Trực màn hình Cổng/Cabin (`/gate`, `/cabin`, `/entry`, `/exit`), quét biển số hoặc nhập dự phòng thủ công, thu phí, in phiếu thu, xử lý cảnh báo vận hành, quản lý bảo trì ô đỗ, quản lý khách hàng/vé tháng và trả lời hộp thư hỗ trợ theo đúng tập quyền (`permissions_json`) và cổng được giao (`work_branch`).
3. **Khách hàng / Chủ phương tiện (`user`):** Đăng nhập cổng người dùng (`/user`), theo dõi phương tiện và thời hạn vé tháng của chính mình, xem/in hóa đơn gửi xe của xe đã đăng ký, đổi mật khẩu/biển số trong hạn mức cho phép, hỏi Trợ lý AI về số chỗ trống tổng hợp hoặc ước tính phí vé lượt và nhắn tin hỗ trợ với nhân viên trực.

### 2.2. Sơ đồ Use Case tổng quát

```mermaid
flowchart LR
    Admin["Quản trị viên (admin)"]
    Staff["Nhân viên vận hành (manager)"]
    Customer["Khách hàng (user)"]

    subgraph GateAI["Phân hệ 1: Cổng/Cabin & AI Biển số"]
        UC01["UC01: Nhận diện biển số & Xác nhận xe vào"]
        UC02["UC02: Nhận diện xe ra, tính phí & thanh toán VietQR"]
        UC03["UC03: Nhập biển số dự phòng thủ công (kèm lý do)"]
        UC04["UC04: Theo dõi & xác nhận xử lý cảnh báo vận hành"]
        UC05["UC05: Kết nối & kiểm tra luồng Camera IP"]
    end

    subgraph ERP["Phân hệ 2: Quản trị Bãi xe, Phí, Hóa đơn & Nhân sự"]
        UC06["UC06: Quản lý khu đỗ, ô đỗ, chuyển xe & bảo trì"]
        UC07["UC07: Thiết lập loại xe, khung giờ & chính sách giá"]
        UC08["UC08: Quản lý khách hàng & đăng ký/gia hạn vé tháng"]
        UC09["UC09: Tra cứu, in phiếu thu & xuất hóa đơn Excel/CSV"]
        UC10["UC10: Quản lý nhân viên, phân quyền cổng, chấm công & bảng lương"]
        UC11["UC11: Xem thống kê lưu lượng 24h & xuất báo cáo Excel/PDF"]
    end

    subgraph SupportAI["Phân hệ 3: Trợ lý AI Nội bộ & Cổng Người dùng"]
        UC12["UC12: Hỏi đáp Chatbot AI (FAQ, chỗ trống trực tiếp, ước tính phí)"]
        UC13["UC13: Góp ý câu trả lời AI & Chat trực tiếp với nhân viên"]
        UC14["UC14: Duyệt góp ý đã ẩn PII, huấn luyện & kích hoạt mô hình TF-IDF"]
        UC15["UC15: Tra cứu xe cá nhân, hạn vé tháng & lịch sử hóa đơn riêng"]
    end

    Staff --> UC01
    Staff --> UC02
    Staff --> UC03
    Staff --> UC04
    Staff --> UC06
    Staff --> UC08
    Staff --> UC09
    Staff --> UC13

    Admin --> UC05
    Admin --> UC06
    Admin --> UC07
    Admin --> UC10
    Admin --> UC11
    Admin --> UC14

    Customer --> UC09
    Customer --> UC12
    Customer --> UC13
    Customer --> UC15
```

### 2.3. Danh sách Yêu cầu chức năng (`FR01` – `FR18`)

| Mã FR | Tên yêu cầu chức năng | Mô tả & Quy tắc nghiệp vụ cốt lõi | Phân hệ |
|---|---|---|---|
| `FR01` | Đăng nhập, phiên làm việc & điều hướng vai trò | Xác thực tài khoản `active`; khóa tài khoản `locked` ngay lập tức (kể cả phiên đang mở qua kiểm tra DB); điều hướng `admin`/`manager` vào quản trị hoặc cabin, `user` vào cổng khách hàng. | Core / User |
| `FR02` | Nhận diện biển số xe Việt Nam cục bộ | Phát hiện vùng biển bằng YOLO (`plate_yolo.py`) hoặc hình thái học (`plate_preprocess.py`), đọc ký tự bằng `EasyOCR`, chuẩn hóa biển xe máy 2 dòng (`29-L131332`) và ô tô (`51F-12345`), khớp khóa `plate_key` bỏ dấu phân cách. | AI Vision |
| `FR03` | Xác nhận lượt xe vào bãi (`/entry`, `/gate`) | Chỉ ghi nhận khi bấm xác nhận; chặn xe đang có trạng thái `IN` vào lại lần hai; kiểm tra tương thích nhóm bánh xe (`2w`/`4w`) hoặc loại xe riêng của khu đỗ; gán ô đỗ trống nguyên tử (`BEGIN IMMEDIATE`). | Cổng/Cabin |
| `FR04` | Xác nhận lượt xe ra, tính phí & VietQR (`/exit`) | Tính lại phí tại đúng thời điểm xác nhận ra; miễn phí lượt (`0 đ`) nếu xe có vé tháng còn hạn tại ngày gửi; lưu phương thức thanh toán (`cash`, `card`, `transfer`), sinh mã VietQR theo cấu hình ngân hàng và giải phóng ô đỗ. | Cổng/ERP |
| `FR05` | Chế độ dự phòng cổng thủ công | Khi camera hỏng hoặc ảnh quá mờ không có token OCR, cho phép nhân viên bật chế độ nhập tay nhưng **bắt buộc** nhập lý do dự phòng và biển số đã kiểm tra; ghi nhận vào ghi chú lượt gửi để hậu kiểm. | Cổng/Cabin |
| `FR06` | Proxy & kiểm tra Camera IP | Chuẩn hóa URL `http/https/rtsp`, kiểm tra giới hạn cổng TCP `1..65535`, ẩn mật khẩu nhúng khi hiển thị chẩn đoán, chụp ảnh tĩnh (`/gate/camera-snapshot/<slot>`) và phát luồng `multipart/x-mixed-replace` cùng origin. | AI Vision |
| `FR07` | Cảnh báo vận hành bãi xe | Cảnh báo trực tiếp xe gửi quá `N` giờ (mặc định 24h), khu vực/toàn bãi đạt ngưỡng lấp đầy (mặc định 85% trên tổng ô khả dụng trừ bảo trì), lệch trạng thái ô-lượt gửi; lưu bảng `operation_alerts` cho sự kiện sửa biển OCR, sai định dạng VN, hoặc biển lệch 1 ký tự với xe đã đăng ký. | Cổng/Alerts |
| `FR08` | Quản lý sơ đồ khu vực & ô đỗ (`/parking`) | Tạo khu mới sinh ô tuần tự, giới hạn loại xe/nhóm bánh xe (từ chối đổi giới hạn nếu đang có xe không tương thích đỗ bên trong), chuyển ô đỗ có ghi nhận người thực hiện, xóa lượt kèm lý do (không cộng doanh thu), bật/cập nhật/kết thúc bảo trì ô trống. | ERP |
| `FR09` | Quản lý loại xe & chính sách biểu phí (`/pricing`) | Hỗ trợ 2 cơ chế tính phí vé lượt: theo khung giờ trong ngày (kể cả khung qua nửa đêm, cộng dồn từng khung đi qua, khung không cấu hình dùng mức dự phòng `5.000 đ/giờ`) hoặc theo block giờ đầu + giờ tiếp theo; áp dụng phút miễn phí đầu, phút ân hạn và trần phí 24 giờ (`daily_cap`). | ERP |
| `FR10` | Quản lý khách hàng & vé tháng (`/customers`) | Hồ sơ khách hàng nhiều phương tiện; mỗi `plate_key` chỉ gắn tối đa 1 tài khoản; đăng ký/gia hạn vé tháng tự động ghi nhận dòng doanh thu vào `ticket_payments` (bảo toàn lịch sử doanh thu kể cả khi sau này hủy xe). | ERP |
| `FR11` | Hóa đơn gửi xe, lọc giây HMS & in phiếu (`/invoices`) | Chỉ xuất hiện cho lượt đã hoàn tất (`status='OUT'` có `exit_time` và `fee`); giữ nguyên số tiền đã thu (không tính lại theo bảng giá mới); lọc theo kỳ âm lịch/dương lịch và khung giờ đến từng giây (`HH:MM:SS`); khách hàng chỉ xem/in/xuất được xe của mình. | ERP |
| `FR12` | Quản lý nhân sự, phân quyền cổng & bảng lương (`/accounts`, `/employees/*`) | Hồ sơ nhân viên kiểu KiotViet; phân quyền chi tiết theo từng cổng (`parking_permissions.py`); chấm công ca ngày/ca đêm xuyên ngày; tự động tính lương theo tháng/ca/giờ/khoán + phụ cấp - giảm trừ (loại trừ ngày `leave`); xuất danh sách & bảng lương ra CSV/XLSX/PDF. | ERP |
| `FR13` | Thống kê doanh thu & lưu lượng 24 giờ (`/statistics`) | Thống kê tổng doanh thu (vé lượt + vé tháng), biểu đồ lưu lượng vào/ra theo 24 khung giờ lọc theo cổng và kỳ báo cáo; xuất file Excel 4 sheet và PDF tiếng Việt (`DejaVuSans`). | ERP |
| `FR14` | Hỏi đáp Trợ lý AI nội bộ nhiều lượt (`/api/support/ai/messages`) | Bộ phân loại `tfidf-v1` (từ đơn, bigram, ký tự trigram) chạy 100% cục bộ; hiểu câu có dấu/không dấu, nối ngữ cảnh nhiều lượt ("Còn xe vào thì sao?", "Giải thích rõ hơn", bổ sung loại xe/khu vực ở lượt sau) và từ chối câu hỏi ngoài phạm vi hoặc vượt ngưỡng mơ hồ. | AI Chatbot |
| `FR15` | Tra cứu chỗ trống & ước tính phí trực tiếp an toàn | Đếm ô trống thực tế (`status='available'` và không có lượt `IN` đang mở, loại trừ ô `maintenance`) kèm dấu thời gian `UTC+7`; từ chối đoán chỗ trống quá khứ/tương lai; ước tính phí vé lượt dùng chung thuật toán `calculate_turn_fee` với màn hình `/exit`, sử dụng kết nối SQLite `PRAGMA query_only = ON`. | AI Chatbot |
| `FR16` | Bảo vệ quyền riêng tư & chống Prompt Injection trên Chatbot | Không bao giờ đọc/tiết lộ biển số xe cụ thể đang đỗ ở ô nào, hồ sơ khách hàng, tổng doanh thu, tin nhắn nội bộ hay mật khẩu; từ chối mọi yêu cầu mở cổng, xóa ô đỗ hoặc sửa tài khoản từ khung chat. | AI Chatbot |
| `FR17` | Góp ý ẩn PII, huấn luyện ứng viên & đánh giá độc lập | Người dùng đánh giá `helpful`/`unhelpful` được tự động lọc SĐT, email, biển số, CCCD, mật khẩu (`scrub_pii`); hội thoại thô không tự nạp vào mô hình; quản trị viên duyệt góp ý và chạy `train_chatbot.py` đánh giá trên 2 tập độc lập trước khi kích hoạt mô hình mới. | AI Chatbot |
| `FR18` | Hộp thư hỗ trợ trực tiếp & Cổng khách hàng (`/user`) | Chat riêng 1-1 giữa người dùng và nhân viên đang hoạt động có chống gửi trùng theo `client_id`, phân trang và đánh dấu đã đọc; trang `/user` cho khách tự xem xe, hạn vé tháng và hóa đơn của mình. | User / Support |

### 2.4. Đặc tả chi tiết 04 Use Case trọng tâm

#### UC01 – Nhận diện biển số & Xác nhận xe vào bãi
- **Tác nhân chính:** Nhân viên vận hành (`manager` có quyền `gate.entry`) hoặc Quản trị viên (`admin`).
- **Điều kiện tiên quyết:** Người dùng đã đăng nhập; bãi còn ít nhất 01 ô đỗ `available` phù hợp nhóm xe tại cổng đang trực.
- **Luồng sự kiện chính:**
  1. Nhân viên mở `/gate` hoặc `/entry`, chọn nguồn ảnh (Webcam trực tiếp, Camera IP hoặc Tải ảnh).
  2. Hệ thống quét khung hình qua `recognize_plate_live` / `recognize_plate_annotated`, chuẩn hóa biển số Việt Nam, lưu kết quả OCR gốc theo token tạm (`save_ocr_reading`) và hiển thị khung bao biển số.
  3. Hệ thống tự động đối chiếu biển số với `user_vehicles` (nhận diện khách vé tháng và loại xe đã đăng ký) và gợi ý ô đỗ trống hợp lệ.
  4. Nhân viên kiểm tra biển số, chọn loại xe/ô đỗ và bấm **Xác nhận xe vào**.
  5. Hệ thống mở giao dịch `BEGIN IMMEDIATE`, kiểm tra lại xe chưa ở trạng thái `IN` và ô chưa bị chiếm, lưu bản ghi `parking_records`, cập nhật `parking_slots.status = 'occupied'` và ghi `operation_alerts` nếu nhân viên có sửa tay biển số hoặc biển lệch 1 ký tự với xe đã đăng ký.
- **Luồng ngoại lệ:**
  - *E1 (Camera lỗi / ảnh mờ không đọc được):* Nhân viên chuyển sang **Nhập thủ công**, bắt buộc điền lý do dự phòng (`FR05`) trước khi xác nhận.
  - *E2 (Xe đang gửi trong bãi):* Hệ thống từ chối tạo lượt mới và thông báo xe đang ở trạng thái `IN`.

#### UC02 – Nhận diện xe ra, tính phí đa khung giờ & Thanh toán VietQR
- **Tác nhân chính:** Nhân viên vận hành (`gate.exit`) hoặc Quản trị viên.
- **Điều kiện tiên quyết:** Phương tiện đang có lượt gửi mở (`status = 'IN'`) trong `parking_records`.
- **Luồng sự kiện chính:**
  1. Nhân viên quét biển số hoặc tra cứu lượt xe tại làn ra (`/exit` hoặc `/gate`).
  2. Hệ thống nạp lượt gửi đang mở, kiểm tra hiệu lực vé tháng trên `user_vehicles`, gọi `parking_fees.calculate_turn_fee(vehicle_type_id, entry_time, now)` để hiển thị số tiền tạm tính và sinh mã QR chuyển khoản VietQR (nếu phí > 0 và đã cấu hình ngân hàng).
  3. Nhân viên chọn phương thức thanh toán (`Tiền mặt`, `Thẻ`, `Chuyển khoản`) và bấm **Xác nhận xe ra** (hoặc **Xác nhận & In hóa đơn**).
  4. Hệ thống mở giao dịch `BEGIN IMMEDIATE`, kiểm tra lại lượt gửi vẫn đang `IN`, tính chốt lại phí tại thời điểm xác nhận (phòng trường hợp vừa bước sang khung giờ mới), cập nhật `status = 'OUT'`, `exit_time`, `fee`, `payment_method`, giải phóng ô đỗ về `available` và chuyển sang trang in phiếu thu `/invoices/<id>/print` nếu được chọn.

#### UC08 – Đăng ký / Gia hạn vé tháng cho khách hàng
- **Tác nhân chính:** Nhân viên vận hành (`monthly.create`, `monthly.renew`) hoặc Quản trị viên.
- **Luồng sự kiện chính:**
  1. Nhân viên mở `/customers`, chọn hồ sơ khách hàng (hoặc tạo mới) và mở mục quản lý phương tiện.
  2. Nhập biển số, loại xe, hình thức `Vé tháng` và số tháng đăng ký/gia hạn.
  3. Hệ thống chuẩn hóa `plate_key`, kiểm tra biển số chưa thuộc tài khoản khác, tra đơn giá vé tháng từ `find_month_price`.
  4. Hệ thống lưu/cập nhật hạn vé `expires_on` trên `user_vehicles` (nếu vé cũ còn hạn thì cộng nối tiếp từ ngày hết hạn cũ) và đồng thời ghi bản ghi thu tiền độc lập vào `ticket_payments`.

#### UC12 – Hỏi đáp Trợ lý AI nội bộ (Tra cứu chỗ trống & Ước tính phí nhiều lượt)
- **Tác nhân chính:** Mọi tài khoản đã đăng nhập (`admin`, `manager`, `user`).
- **Luồng sự kiện chính:**
  1. Người dùng mở widget Hỗ trợ, gửi câu hỏi kèm `client_id` chống trùng lặp và token `X-Support-CSRF`.
  2. `support_knowledge.answer` kiểm tra theo thứ tự ưu tiên: (a) bộ giải quyết chỗ trống trực tiếp (`support_live.py`); (b) bộ ước tính phí vé lượt (`support_pricing.py`); (c) mô hình phân loại ý định `tfidf-v1` (`support_model.py`) kết hợp nối ngữ cảnh lượt trước.
  3. Nếu hỏi chỗ trống hợp lệ ở thời điểm hiện tại, hệ thống mở SQLite với `PRAGMA query_only = ON`, tổng hợp số ô trống thực tế theo khu/loại xe và trả lời kèm mốc giờ `UTC+7` + lưu ý không tính ô bảo trì.
  4. Nếu câu hỏi thiếu thông tin (ví dụ hỏi phí `"Gửi từ 8h đến 17h hết bao nhiêu?"` chưa nêu loại xe), trợ lý hỏi làm rõ loại xe; khi người dùng đáp `"Xe máy"` ở lượt kế tiếp, trợ lý ghép ngữ cảnh và trả về phí chính xác.

### 2.5. Yêu cầu phi chức năng (NFR)

| Mã NFR | Nhóm chất lượng | Chỉ tiêu kỹ thuật & Cơ chế đảm bảo trong mã nguồn |
|---|---|---|
| `NFR01` | Hiệu năng nhận diện & phản hồi | Khung quét trực tiếp (`recognize_plate_live`) thu nhỏ ảnh lớn và ưu tiên đọc dòng ký tự trực tiếp để phản hồi nhanh ở mức vài trăm mili-giây trên CPU; khóa đồng bộ OCR không làm treo luồng HTTP khác và tự dọn file tạm. |
| `NFR02` | Toàn vẹn giao dịch đồng thời | SQLite đặt `timeout=15s`; mọi thao tác ghi tranh chấp (gán ô đỗ, chốt xe ra, chuyển ô, xóa khu, lưu cảnh báo, huấn luyện AI) bắt buộc dùng giao dịch `BEGIN IMMEDIATE` và `rollback` nguyên tử khi vi phạm ràng buộc. |
| `NFR03` | Cô lập mạng & An toàn AI | Quá trình suy luận và huấn luyện Chatbot chạy **0 kết nối mạng ngoài** (được kiểm chứng tự động bằng mock chặn `socket.socket.connect` trong `test_support_settings.py`); mọi kết nối đọc dữ liệu trực tiếp của Chatbot bật `PRAGMA query_only = ON`. |
| `NFR04` | Bảo mật ứng dụng Web & Xuất file | Kiểm tra vai trò trực tiếp từ DB trên mỗi request; bảo vệ API hỗ trợ bằng `X-Support-CSRF`, kiểm tra `Origin` và giới hạn tốc độ (rate limit); chống XSS trong template/in phiếu và bọc tiền tố `'` chống CSV/Excel Formula Injection (`=`, `+`, `-`, `@`) khi xuất Hóa đơn, Thống kê, Nhân sự và Bảng lương. |
| `NFR05` | Khả chuyển & Dễ triển khai | Dùng font Unicode `DejaVuSans.ttf` đóng gói sẵn trong `assets/fonts/` để xuất PDF tiếng Việt đồng nhất trên cả Windows, macOS và Linux; cấu hình nhạy cảm tách riêng qua `.env` / `.env.example`. |

### 2.6. Ma trận truy vết yêu cầu (`FR` → Mã nguồn → Kiểm thử tự động)

| Mã FR | Module mã nguồn chính | Bộ kiểm thử tự động xác minh |
|---|---|---|
| `FR01` | `app.py`, `py/database.py` | `tests/test_customers_and_accounts.py`, `tests/test_support_settings.py` |
| `FR02` | `py/plate_yolo.py`, `py/plate_preprocess.py`, `py/plate_recognition.py`, `py/plate_utils.py` | `tests/test_plate_preprocess.py`, `tests/test_plate_live.py`, `tests/benchmark_plate.py` |
| `FR03` | `app.py`, `py/database.py`, `static/js/gate.js`, `static/js/cabin.js` | `tests/test_gate.py`, `tests/gate_camera.test.js` |
| `FR04` | `app.py`, `py/parking_fees.py`, `py/database.py` | `tests/test_gate.py`, `tests/test_parking_fees.py`, `tests/test_invoices.py` |
| `FR05` | `app.py`, `templates/html/gate.html`, `static/js/gate.js` | `tests/test_manual_gate_fallback.py` |
| `FR06` | `py/ip_camera.py`, `app.py` | `tests/test_ip_camera.py` |
| `FR07` | `py/parking_alerts.py`, `SQL/operation_alerts.sql`, `static/js/alerts.js` | `tests/test_operation_alerts.py`, `tests/alerts_ui.test.js` |
| `FR08` | `app.py`, `py/database.py`, `static/js/parking.js` | `tests/test_parking_management.py`, `tests/parking_ui.test.js` |
| `FR09` | `py/parking_fees.py`, `py/database.py`, `templates/html/pricing.html` | `tests/test_parking_fees.py`, `tests/test_gate.py` |
| `FR10` | `py/parking_customers.py`, `py/database.py`, `static/js/customers.js` | `tests/test_customers_and_accounts.py`, `tests/test_customers_directory.py` |
| `FR11` | `py/parking_invoices.py`, `py/invoice_periods.py`, `static/js/invoices.js` | `tests/test_invoices.py`, `tests/test_invoice_periods.py`, `tests/test_time_filters_hms.py` |
| `FR12` | `py/parking_employees.py`, `py/parking_permissions.py`, `static/js/employees*.js` | `tests/test_employees_and_permissions.py`, `tests/test_gate.py` |
| `FR13` | `py/export_stats.py`, `py/database.py`, `templates/html/statistics.html` | `tests/test_hourly_statistics.py`, `tests/history_filter.test.js` |
| `FR14` | `py/support_model.py`, `py/support_knowledge.py`, `py/support_ai.py` | `tests/test_support_chat.py`, `tests/test_support_feedback_and_eval.py`, `py/evaluate_chatbot.py` |
| `FR15` | `py/support_live.py`, `py/support_pricing.py` | `tests/test_support_availability.py`, `tests/test_support_pricing.py` |
| `FR16` | `py/support_knowledge.py`, `py/support_config.py`, `py/support_chat.py` | `tests/test_support_settings.py`, `data/validation/support_facts_privacy.json` |
| `FR17` | `py/support_feedback.py`, `py/train_chatbot.py`, `py/evaluate_chatbot.py` | `tests/test_support_feedback_and_eval.py` |
| `FR18` | `py/support_chat.py`, `static/js/support.js`, `templates/html/user_home.html` | `tests/test_support_chat.py`, `tests/test_customers_and_accounts.py` |
