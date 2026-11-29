-- Cảnh báo vận hành được LƯU LẠI (sự kiện biển số không khớp).
-- Cảnh báo "xe lưu bãi quá lâu" và "bãi/khu gần đầy" được tính trực tiếp từ dữ liệu, không lưu bảng.
CREATE TABLE IF NOT EXISTS operation_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,                       -- plate_ocr_corrected | plate_invalid_format | plate_near_registered
    severity TEXT NOT NULL DEFAULT 'warning' CHECK(severity IN ('info', 'warning', 'critical')),
    direction TEXT CHECK(direction IN ('entry', 'exit')),
    record_id INTEGER,                        -- parking_records.id của lượt vừa ghi nhận
    plate_number TEXT,                        -- biển số đã xác nhận
    detected_plate TEXT,                      -- biển số OCR đọc được
    expected_plate TEXT,                      -- biển số tham chiếu (xe đã đăng ký gần giống...)
    gate_name TEXT,
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'acknowledged')),
    created_at TEXT NOT NULL,
    created_by TEXT,
    acknowledged_at TEXT,
    acknowledged_by TEXT,
    ack_note TEXT
);

CREATE INDEX IF NOT EXISTS idx_operation_alerts_status ON operation_alerts(status, created_at);
CREATE INDEX IF NOT EXISTS idx_operation_alerts_record ON operation_alerts(record_id);
