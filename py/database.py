"""
database.py
Lớp thao tác dữ liệu (Data Access Layer) cho hệ thống bãi đỗ xe thông minh.
Sử dụng SQLite - phù hợp cho demo, không cần cài đặt server DB riêng.

Bao gồm:
 - Lịch sử xe vào/ra (parking_records)
 - Sơ đồ vị trí đỗ xe theo khu A/B/C (parking_slots)
 - Người dùng hệ thống, đăng nhập (users)
 - Các hàm thống kê cho trang Thống kê
"""

import sqlite3
import os
from datetime import date, datetime, timedelta

import glob
from contextlib import contextmanager
from config import DB_PATH, SQL_DIR
from plate_utils import plate_key

DEFAULT_AREAS = ['A', 'B', 'C']
SLOTS_PER_AREA = 6
PAYMENT_METHODS = {'cash': 'Tiền mặt', 'card': 'Thẻ', 'transfer': 'Chuyển khoản'}


def get_connection():
    # timeout: khi làn vào và làn ra cùng ghi (BEGIN IMMEDIATE), yêu cầu sau chờ tới lượt
    # thay vì lỗi "database is locked".
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row  # cho phép truy cập cột theo tên
    return conn


def init_db():
    """Khởi tạo database theo file schema.sql, seed dữ liệu mẫu (vị trí đỗ, tài khoản)."""
    conn = get_connection()

    # Đọc TẤT CẢ file .sql trong thư mục SQL/ (tên file nào cũng được: schema.sql, cschema.sql, ...)
    sql_files = sorted(glob.glob(os.path.join(SQL_DIR, '*.sql')))
    if not sql_files:
        raise RuntimeError(f"Không tìm thấy file .sql nào trong thư mục: {SQL_DIR}")
    for path in sql_files:
        with open(path, 'r', encoding='utf-8-sig') as f:
            conn.executescript(f.read())

    # Kiểm tra các bảng bắt buộc đã được tạo chưa
    existing = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    required = {'parking_records', 'parking_slots', 'parking_areas', 'users', 'settings',
                'price_periods', 'vehicle_types', 'prices', 'user_vehicles'}
    missing = required - existing
    if missing:
        raise RuntimeError(
            "Database thiếu bảng: " + ", ".join(sorted(missing)) + "\n"
            "Các file SQL đã đọc: " + ", ".join(os.path.basename(p) for p in sql_files) + "\n"
            "Hãy kiểm tra nội dung các file trong thư mục SQL/ (phải chứa lệnh CREATE TABLE cho các bảng trên).")

    # Migration nhẹ: nếu bảng parking_records cũ (từ bản trước) chưa có cột slot_name
    for col_sql in ("ALTER TABLE vehicle_types ADD COLUMN free_minutes INTEGER NOT NULL DEFAULT 0",
                    "ALTER TABLE vehicle_types ADD COLUMN first_block_hours INTEGER NOT NULL DEFAULT 0",
                    "ALTER TABLE vehicle_types ADD COLUMN first_block_amount INTEGER NOT NULL DEFAULT 0",
                    "ALTER TABLE vehicle_types ADD COLUMN next_hour_amount INTEGER NOT NULL DEFAULT 0",
                    "ALTER TABLE vehicle_types ADD COLUMN monthly_price INTEGER",
                    "ALTER TABLE vehicle_types ADD COLUMN grace_minutes INTEGER NOT NULL DEFAULT 0",
                    "ALTER TABLE vehicle_types ADD COLUMN daily_cap INTEGER NOT NULL DEFAULT 0",
                    "ALTER TABLE vehicle_types ADD COLUMN wheel_group TEXT NOT NULL DEFAULT '2w'",
                    "ALTER TABLE parking_records ADD COLUMN slot_name TEXT",
                    "ALTER TABLE parking_slots ADD COLUMN maintenance_reason TEXT",
                    "ALTER TABLE parking_records ADD COLUMN vehicle_type_id INTEGER",
                    "ALTER TABLE parking_records ADD COLUMN vehicle_type_name TEXT",
                    "ALTER TABLE parking_records ADD COLUMN note TEXT",
                    "ALTER TABLE parking_records ADD COLUMN payment_method TEXT CHECK(payment_method IN ('cash','card','transfer'))",
                    "ALTER TABLE parking_records ADD COLUMN entry_gate TEXT",
                    "ALTER TABLE parking_records ADD COLUMN exit_gate TEXT",
                    "ALTER TABLE user_vehicles ADD COLUMN start_on TEXT",
                    "ALTER TABLE user_vehicles ADD COLUMN months INTEGER",
                    "ALTER TABLE user_vehicles ADD COLUMN paid_amount INTEGER",
                    "ALTER TABLE users ADD COLUMN password_changes INTEGER NOT NULL DEFAULT 0",
                    "ALTER TABLE users ADD COLUMN phone TEXT",
                    "ALTER TABLE users ADD COLUMN email TEXT",
                    "ALTER TABLE users ADD COLUMN address TEXT",
                    "ALTER TABLE users ADD COLUMN customer_note TEXT",
                    "ALTER TABLE users ADD COLUMN created_at TEXT",
                    "ALTER TABLE users ADD COLUMN plate_changes INTEGER NOT NULL DEFAULT 0",
                    "ALTER TABLE users ADD COLUMN employee_code TEXT",
                    "ALTER TABLE users ADD COLUMN attendance_code TEXT",
                    "ALTER TABLE users ADD COLUMN department TEXT",
                    "ALTER TABLE users ADD COLUMN position TEXT",
                    "ALTER TABLE users ADD COLUMN work_branch TEXT",
                    "ALTER TABLE users ADD COLUMN pay_branch TEXT",
                    "ALTER TABLE users ADD COLUMN start_date TEXT",
                    "ALTER TABLE users ADD COLUMN id_card TEXT",
                    "ALTER TABLE users ADD COLUMN gender TEXT",
                    "ALTER TABLE users ADD COLUMN dob TEXT",
                    "ALTER TABLE users ADD COLUMN bank_account TEXT",
                    "ALTER TABLE users ADD COLUMN bank_name TEXT",
                    "ALTER TABLE users ADD COLUMN bank_holder TEXT",
                    "ALTER TABLE users ADD COLUMN salary_type TEXT",
                    "ALTER TABLE users ADD COLUMN salary_amount INTEGER NOT NULL DEFAULT 0",
                    "ALTER TABLE users ADD COLUMN salary_template TEXT",
                    "ALTER TABLE users ADD COLUMN bonus_enabled INTEGER NOT NULL DEFAULT 0",
                    "ALTER TABLE users ADD COLUMN commission_enabled INTEGER NOT NULL DEFAULT 0",
                    "ALTER TABLE users ADD COLUMN allowance_enabled INTEGER NOT NULL DEFAULT 0",
                    "ALTER TABLE users ADD COLUMN allowance_amount INTEGER NOT NULL DEFAULT 0",
                    "ALTER TABLE users ADD COLUMN deduction_enabled INTEGER NOT NULL DEFAULT 0",
                    "ALTER TABLE users ADD COLUMN deduction_amount INTEGER NOT NULL DEFAULT 0",
                    "ALTER TABLE users ADD COLUMN deduction_note TEXT",
                    "ALTER TABLE users ADD COLUMN avatar TEXT DEFAULT ''",
                    "ALTER TABLE users ADD COLUMN province TEXT DEFAULT ''",
                    "ALTER TABLE users ADD COLUMN district TEXT DEFAULT ''",
                    "ALTER TABLE users ADD COLUMN ward TEXT DEFAULT ''",
                    "ALTER TABLE users ADD COLUMN permissions_json TEXT",
                    "ALTER TABLE parking_zones ADD COLUMN operating_hours TEXT DEFAULT '24/7'",
                    "ALTER TABLE parking_zones ADD COLUMN area_names TEXT",
                    "ALTER TABLE parking_zones ADD COLUMN vehicle_type_ids TEXT",
                    "ALTER TABLE parking_areas ADD COLUMN note TEXT",
                    "ALTER TABLE parking_areas ADD COLUMN wheel_group TEXT",
                    "ALTER TABLE ticket_payments ADD COLUMN payment_method TEXT DEFAULT 'cash'"):
        try:
            conn.execute(col_sql)
        except sqlite3.OperationalError:
            pass  # cột đã tồn tại

    conn.commit()

    conn.execute('CREATE INDEX IF NOT EXISTS idx_record_slot_status ON parking_records(slot_name,status)')
    conn.execute(
        "UPDATE vehicle_types SET wheel_group = '4w' "
        "WHERE wheel_group = '2w' AND (LOWER(name) LIKE '%ô tô%' OR LOWER(name) LIKE '%o to%' "
        "OR LOWER(name) LIKE '%xe tải%' OR LOWER(name) LIKE '%4 bánh%')"
    )

    # Dữ liệu cũ: chưa có nhật ký thu tiền vé tháng -> lập từ các vé tháng đã đăng ký
    cur0 = conn.cursor()
    cur0.execute("SELECT COUNT(*) AS c FROM ticket_payments")
    if cur0.fetchone()['c'] == 0:
        conn.execute(
            "INSERT INTO ticket_payments (user_vehicle_id, plate_number, amount, months, paid_on, created_at) "
            "SELECT id, plate_number, paid_amount, months, COALESCE(start_on, substr(created_at, 1, 10)), created_at "
            "FROM user_vehicles WHERE ticket_type = 'month' AND paid_amount > 0")
        conn.commit()

    # Seed 18 vị trí đỗ (A01..A06, B01..B06, C01..C06) nếu bảng đang trống
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) AS c FROM parking_slots")
    initialized = conn.execute("SELECT 1 FROM settings WHERE key='parking_layout_initialized'").fetchone()
    if cur.fetchone()['c'] == 0 and conn.execute('SELECT COUNT(*) FROM parking_areas').fetchone()[0] == 0 and not initialized:
        rows = []
        for area in DEFAULT_AREAS:
            for i in range(1, SLOTS_PER_AREA + 1):
                rows.append((f"{area}{i:02d}", area))
        conn.executemany(
            "INSERT INTO parking_slots (slot_name, area, status) VALUES (?, ?, 'available')",
            rows
        )
    conn.execute('INSERT OR IGNORE INTO parking_areas (name) SELECT DISTINCT area FROM parking_slots')
    conn.execute("INSERT OR IGNORE INTO settings(key,value) VALUES ('parking_layout_initialized','1')")
    conn.commit()

    # Seed tài khoản mặc định nếu bảng users đang trống
    cur.execute("SELECT COUNT(*) AS c FROM users")
    if cur.fetchone()['c'] == 0:
        default_users = [
            ('admin', 'Quản trị viên', '123456', 'admin', 'active'),
            ('nhanvien01', 'Nhân Viên 01', '123456', 'manager', 'active'),
        ]
        conn.executemany(
            "INSERT INTO users (username, fullname, password, role, status) VALUES (?, ?, ?, ?, ?)",
            default_users
        )
        conn.commit()

    # Seed cài đặt mặc định: chế độ chọn vị trí đỗ xe = 'manual' (tự mình chọn)
    cur.execute("SELECT COUNT(*) AS c FROM settings WHERE key = 'entry_mode'")
    if cur.fetchone()['c'] == 0:
        conn.execute("INSERT INTO settings (key, value) VALUES ('entry_mode', 'manual')")
        conn.commit()

    # Bảng Lịch làm việc & Bảng tính lương nhân viên
    conn.execute("""
        CREATE TABLE IF NOT EXISTS employee_schedules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            work_date TEXT NOT NULL,
            shift_name TEXT NOT NULL DEFAULT 'Ca sáng',
            gate_name TEXT NOT NULL DEFAULT 'Cổng chính',
            note TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS employee_paysheets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            pay_cycle TEXT NOT NULL DEFAULT 'Hàng tháng',
            work_period TEXT NOT NULL,
            pay_branch TEXT NOT NULL DEFAULT 'Cổng chính',
            total_salary INTEGER NOT NULL DEFAULT 0,
            paid_amount INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'draft',
            note TEXT DEFAULT '',
            created_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()

    conn.close()
    seed_pricing()
    # Seed and train the small offline assistant once; later starts retain admin edits.
    import support_knowledge
    support_knowledge.initialize()


# ============================================================
# LỊCH SỬ XE VÀO / RA
# ============================================================

def add_entry_record(plate_number: str, entry_image: str, slot_name: str = None,
                     vehicle_type_id: int = None, vehicle_type_name: str = None,
                     note: str = None) -> int:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO parking_records
               (plate_number, entry_time, entry_image, slot_name, vehicle_type_id, vehicle_type_name, note, status)
           VALUES (?, ?, ?, ?, ?, ?, ?, 'IN')""",
        (plate_number, datetime.now().isoformat(timespec='seconds'), entry_image, slot_name,
         vehicle_type_id, vehicle_type_name, note or None)
    )
    conn.commit()
    record_id = cur.lastrowid
    conn.close()
    return record_id


def find_open_record(plate_number: str):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """SELECT * FROM parking_records
           WHERE REPLACE(REPLACE(REPLACE(UPPER(plate_number), '-', ''), '.', ''), ' ', '') = ?
             AND status = 'IN'
           ORDER BY entry_time DESC LIMIT 1""",
        (plate_key(plate_number),)
    )
    row = cur.fetchone()
    conn.close()
    return row


def close_record(record_id: int, exit_image: str, fee: int, note: str = None,
                 payment_method: str = None, exit_gate: str = None):
    """Đóng lượt gửi xe. Nếu có ghi chú lúc ra thì nối thêm vào ghi chú lúc vào (nếu có)."""
    if payment_method is not None and payment_method not in PAYMENT_METHODS:
        raise ValueError('Phương thức thanh toán không hợp lệ.')
    with _parking_transaction() as conn:
        record = conn.execute('SELECT * FROM parking_records WHERE id=?', (record_id,)).fetchone()
        if record is None or record['status'] != 'IN':
            raise ValueError('Lượt gửi đã được xử lý hoặc đã xóa. Hãy tải lại trang.')
        if record['slot_name']:
            slot = conn.execute('SELECT * FROM parking_slots WHERE slot_name=?', (record['slot_name'],)).fetchone()
            if slot is None:
                raise ValueError('Không tìm thấy ô đang giữ xe.')
            _slot_record(conn, slot, record_id)
        conn.execute(
        """UPDATE parking_records
           SET exit_time = ?, exit_image = ?, fee = ?, payment_method = ?, exit_gate = ?, status = 'OUT',
               note = CASE
                        WHEN ? IS NULL THEN note
                        WHEN note IS NULL OR note = '' THEN 'Ra: ' || ?
                        ELSE note || ' | Ra: ' || ?
                      END
           WHERE id = ?""",
        (datetime.now().isoformat(timespec='seconds'), exit_image, fee,
         payment_method if fee > 0 else None, exit_gate or None,
         note or None, note, note, record_id)
        )
        if record['slot_name']:
            conn.execute("UPDATE parking_slots SET status='available',plate_number=NULL WHERE slot_name=?", (record['slot_name'],))
        return record['slot_name']


def get_open_records():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM parking_records WHERE status = 'IN' ORDER BY entry_time DESC")
    rows = cur.fetchall()
    conn.close()
    return rows


def get_all_records():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM parking_records ORDER BY entry_time DESC")
    rows = cur.fetchall()
    conn.close()
    return rows


def count_open(gate_name: str = None) -> int:
    conn = get_connection()
    cur = conn.cursor()
    if gate_name:
        cur.execute("SELECT COUNT(*) AS c FROM parking_records WHERE status = 'IN' AND entry_gate = ?", (gate_name,))
    else:
        cur.execute("SELECT COUNT(*) AS c FROM parking_records WHERE status = 'IN'")
    n = cur.fetchone()['c']
    conn.close()
    return n


# ============================================================
# SƠ ĐỒ VỊ TRÍ ĐỖ XE
# ============================================================


@contextmanager
def _parking_transaction():
    conn = get_connection()
    try:
        conn.execute('BEGIN IMMEDIATE')
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def get_areas():
    return _fetch(
        "SELECT a.*, "
        "CASE WHEN a.wheel_group = '2w' THEN 'Xe 2 bánh' "
        "     WHEN a.wheel_group = '4w' THEN 'Xe 4 bánh' "
        "     ELSE v.name END AS vehicle_type_name "
        "FROM parking_areas a "
        "LEFT JOIN vehicle_types v ON v.id = a.vehicle_type_id ORDER BY a.id")


def save_area(area_id, name, vehicle_type_id=None, slot_count=0, note='', wheel_group=None):
    name = (name or '').strip()
    note_val = (note or '').strip()[:255]
    wg = wheel_group if wheel_group in ('2w', '4w') else None
    if wg is not None:
        vehicle_type_id = None
    if not name or len(name) > 60 or any(ord(c) < 32 for c in name):
        raise ValueError('Tên khu phải có từ 1 đến 60 ký tự.')
    with _parking_transaction() as conn:
        if vehicle_type_id is not None and not conn.execute('SELECT id FROM vehicle_types WHERE id=?', (vehicle_type_id,)).fetchone():
            raise ValueError('Loại xe không hợp lệ.')
        if conn.execute('SELECT id FROM parking_areas WHERE name=? COLLATE NOCASE AND id != ?',
                        (name, area_id or 0)).fetchone():
            raise ValueError('Tên khu đã tồn tại.')
        if area_id:
            area = conn.execute('SELECT * FROM parking_areas WHERE id=?', (area_id,)).fetchone()
            if area is None:
                raise ValueError('Không tìm thấy khu.')
            if wg is not None:
                occupied = conn.execute("SELECT * FROM parking_slots WHERE area=? AND status='occupied'", (area['name'],)).fetchall()
                for slot in occupied:
                    record = _slot_record(conn, slot)
                    vt = conn.execute('SELECT wheel_group FROM vehicle_types WHERE id=?', (record['vehicle_type_id'],)).fetchone()
                    if vt is None or (vt['wheel_group'] or '2w') != wg:
                        raise ValueError('Khu còn xe thuộc nhóm bánh khác. Hãy xử lý các xe đó trước khi đổi phân khu.')
            elif vehicle_type_id is not None:
                occupied = conn.execute("SELECT * FROM parking_slots WHERE area=? AND status='occupied'", (area['name'],)).fetchall()
                for slot in occupied:
                    record = _slot_record(conn, slot)
                    if record['vehicle_type_id'] != vehicle_type_id:
                        raise ValueError('Khu còn xe thuộc loại khác. Hãy xử lý các xe đó trước khi đổi phân khu.')
            conn.execute('UPDATE parking_areas SET name=?, vehicle_type_id=?, wheel_group=?, note=? WHERE id=?',
                         (name, vehicle_type_id, wg, note_val, area_id))
            conn.execute('UPDATE parking_slots SET area=? WHERE area=?', (name, area['name']))
            return area_id
        if not isinstance(slot_count, int) or not 0 <= slot_count <= 1000:
            raise ValueError('Số lượng ô phải là số nguyên từ 1 đến 1000.')
        new_id = conn.execute('INSERT INTO parking_areas (name,vehicle_type_id,wheel_group,note) VALUES (?,?,?,?)',
                              (name, vehicle_type_id, wg, note_val)).lastrowid
        import re
        import unicodedata
        ascii_name = unicodedata.normalize('NFKD', name.replace('đ', 'D').replace('Đ', 'D')).encode('ascii', 'ignore').decode().upper()
        prefix = re.sub(r'[^A-Z0-9_-]', '', ascii_name)[:28].strip('_-') or f'K{new_id}'
        names = [f'{prefix}{i:02d}' for i in range(1, slot_count + 1)]
        existing = {r[0] for r in conn.execute('SELECT slot_name FROM parking_slots')}
        duplicate = next((n for n in names if n in existing), None)
        if duplicate:
            raise ValueError(f'Tên ô {duplicate} đã tồn tại. Hãy chọn tên khu khác.')
        conn.executemany("INSERT INTO parking_slots(slot_name,area,status) VALUES (?,?,'available')", [(n, name) for n in names])
        return new_id


def delete_area(area_id):
    with _parking_transaction() as conn:
        area = conn.execute('SELECT * FROM parking_areas WHERE id=?', (area_id,)).fetchone()
        if area is None:
            raise ValueError('Không tìm thấy khu.')
        occupied = conn.execute("SELECT 1 FROM parking_slots s WHERE s.area=? AND (s.status='occupied' OR "
                                "EXISTS (SELECT 1 FROM parking_records r WHERE r.slot_name=s.slot_name AND r.status='IN'))",
                                (area['name'],)).fetchone()
        if occupied:
            raise ValueError('Khu còn xe đang gửi. Hãy xử lý xe trước khi xóa khu.')
        conn.execute('DELETE FROM parking_slots WHERE area=?', (area['name'],))
        conn.execute('DELETE FROM parking_areas WHERE id=?', (area_id,))


def rename_slot(slot_name, new_name, expected_status, expected_record_id, actor):
    import re
    new_name = (new_name or '').strip().upper()
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9_-]{0,31}', new_name):
        raise ValueError('Tên ô gồm tối đa 32 chữ cái không dấu, số, dấu - hoặc _.')
    with _parking_transaction() as conn:
        slot = conn.execute('SELECT * FROM parking_slots WHERE slot_name=?', (slot_name,)).fetchone()
        if slot is None or slot['status'] != expected_status:
            raise ValueError('Trạng thái ô đã thay đổi. Hãy tải lại trang.')
        record = None
        if slot['status'] == 'occupied':
            if not expected_record_id:
                raise ValueError('Thiếu thông tin xe. Hãy tải lại trang.')
            record = _slot_record(conn, slot, expected_record_id)
        elif conn.execute("SELECT 1 FROM parking_records WHERE slot_name=? AND status='IN'", (slot_name,)).fetchone():
            raise ValueError('Thông tin xe và ô chưa khớp. Hãy kiểm tra dữ liệu.')
        if new_name == slot_name:
            return
        if conn.execute('SELECT 1 FROM parking_slots WHERE slot_name=?', (new_name,)).fetchone():
            raise ValueError('Tên ô đỗ đã tồn tại.')
        conn.execute('UPDATE parking_slots SET slot_name=? WHERE slot_name=?', (new_name, slot_name))
        if record:
            note = _operation_note(record['note'], actor, f'Đã đổi tên ô {slot_name} thành {new_name}')
            conn.execute('UPDATE parking_records SET slot_name=?,note=? WHERE id=?', (new_name, note, record['id']))


def add_slot(area_id, slot_name):
    import re
    slot_name = (slot_name or '').strip().upper()
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9_-]{0,31}', slot_name):
        raise ValueError('Tên ô gồm tối đa 32 chữ cái không dấu, số, dấu - hoặc _.')
    with _parking_transaction() as conn:
        area = conn.execute('SELECT * FROM parking_areas WHERE id=?', (area_id,)).fetchone()
        if area is None:
            raise ValueError('Không tìm thấy khu.')
        if conn.execute('SELECT 1 FROM parking_slots WHERE slot_name=?', (slot_name,)).fetchone():
            raise ValueError('Tên ô đỗ đã tồn tại.')
        conn.execute("INSERT INTO parking_slots(slot_name,area,status) VALUES (?,?,'available')", (slot_name, area['name']))
    return slot_name


def delete_slot(slot_name):
    with _parking_transaction() as conn:
        slot = conn.execute('SELECT * FROM parking_slots WHERE slot_name=?', (slot_name,)).fetchone()
        if slot is None:
            raise ValueError('Không tìm thấy ô đỗ.')
        if slot['status'] == 'occupied' or conn.execute("SELECT 1 FROM parking_records WHERE slot_name=? AND status='IN'", (slot_name,)).fetchone():
            raise ValueError('Ô còn xe đang gửi, không thể xóa ô.')
        conn.execute('DELETE FROM parking_slots WHERE slot_name=?', (slot_name,))


def _slot_allows_vehicle(slot_row, vehicle_type_id, vt_wheel_map):
    if vehicle_type_id is None:
        return True
    wg = slot_row['allowed_wheel_group'] if 'allowed_wheel_group' in slot_row.keys() else None
    if wg in ('2w', '4w'):
        return vt_wheel_map.get(vehicle_type_id, '2w') == wg
    return slot_row['allowed_vehicle_type_id'] is None or slot_row['allowed_vehicle_type_id'] == vehicle_type_id


def get_available_slots_by_area(vehicle_type_id=None):
    areas = get_areas()
    vt_wheel_map = {t['id']: (t['wheel_group'] or '2w') for t in get_vehicle_types()}
    result = {a['name']: [] for a in areas}
    for row in get_all_slots():
        if row['status'] == 'available' and row['record_id'] is None and _slot_allows_vehicle(row, vehicle_type_id, vt_wheel_map):
            result.setdefault(row['area'], []).append(row)
    return result


def is_slot_available(slot_name, vehicle_type_id=None):
    rows = [s for s in get_all_slots() if s['slot_name'] == slot_name]
    vt_wheel_map = {t['id']: (t['wheel_group'] or '2w') for t in get_vehicle_types()}
    return bool(rows and rows[0]['status'] == 'available' and rows[0]['record_id'] is None and
                _slot_allows_vehicle(rows[0], vehicle_type_id, vt_wheel_map))


def get_all_slots():
    return _fetch(
        "SELECT s.*, a.id AS area_id, a.vehicle_type_id AS allowed_vehicle_type_id, "
        "a.wheel_group AS allowed_wheel_group, "
        "(SELECT r.id FROM parking_records r WHERE r.slot_name=s.slot_name AND r.status='IN' "
        "ORDER BY r.id DESC LIMIT 1) AS record_id "
        "FROM parking_slots s JOIN parking_areas a ON a.name=s.area ORDER BY a.id,s.slot_name")


def find_free_slot(area=None, vehicle_type_id=None):
    for area_name, slots in get_available_slots_by_area(vehicle_type_id).items():
        if slots and (area is None or area_name == area):
            return slots[0]['slot_name']
    return None


def import_parking_slots(rows: list):
    """Import danh sách ô đỗ từ Excel. Mỗi phần tử là dict:
    {slot_name, area_name, wheel_group, vehicle_type_id, status, note}.
    Trả về (added_count, updated_count, skipped_count)."""
    import re
    added = 0
    updated = 0
    skipped = 0
    with _parking_transaction() as conn:
        area_cache = {r['name'].strip().lower(): dict(r)
                      for r in conn.execute('SELECT * FROM parking_areas').fetchall()}
        slot_cache = {r['slot_name']: dict(r)
                      for r in conn.execute('SELECT * FROM parking_slots').fetchall()}
        for item in rows:
            slot_name = (item.get('slot_name') or '').strip().upper()
            area_name = (item.get('area_name') or '').strip()
            if not re.fullmatch(r'[A-Z0-9][A-Z0-9_-]{0,31}', slot_name) or not area_name or len(area_name) > 60:
                skipped += 1
                continue
            area_key = area_name.lower()
            if area_key not in area_cache:
                wg = item.get('wheel_group') if item.get('wheel_group') in ('2w', '4w') else None
                vt_id = None if wg else item.get('vehicle_type_id')
                new_aid = conn.execute(
                    'INSERT INTO parking_areas (name, vehicle_type_id, wheel_group, note) VALUES (?,?,?,?)',
                    (area_name, vt_id, wg, ''),
                ).lastrowid
                area_cache[area_key] = {'id': new_aid, 'name': area_name}
            canonical_area = area_cache[area_key]['name']
            status = item.get('status') if item.get('status') in ('available', 'maintenance') else 'available'
            reason = ((item.get('note') or '').strip()[:255] or 'Bảo trì') if status == 'maintenance' else None

            existing = slot_cache.get(slot_name)
            if existing is None:
                conn.execute(
                    'INSERT INTO parking_slots (slot_name, area, status, maintenance_reason) VALUES (?,?,?,?)',
                    (slot_name, canonical_area, status, reason),
                )
                slot_cache[slot_name] = {'slot_name': slot_name, 'area': canonical_area, 'status': status}
                added += 1
            elif existing['status'] == 'occupied':
                skipped += 1
            else:
                conn.execute(
                    'UPDATE parking_slots SET area=?, status=?, maintenance_reason=? WHERE slot_name=?',
                    (canonical_area, status, reason, slot_name),
                )
                updated += 1
    return added, updated, skipped


def occupy_slot(slot_name, plate_number):
    with _parking_transaction() as conn:
        changed = conn.execute(
            "UPDATE parking_slots SET status='occupied',plate_number=?,maintenance_reason=NULL "
            "WHERE slot_name=? AND status='available'", (plate_number, slot_name))
        if changed.rowcount != 1:
            raise ValueError('Ô đỗ không còn trống.')


def free_slot(slot_name):
    if slot_name:
        _exec("UPDATE parking_slots SET status='available',plate_number=NULL,maintenance_reason=NULL WHERE slot_name=?", (slot_name,))


def set_slot_maintenance(slot_name, in_maintenance, reason='', expected_status=None):
    reason = (reason or '').strip()
    if in_maintenance and (not reason or len(reason) > 500):
        raise ValueError('Vui lòng nhập lý do bảo trì, tối đa 500 ký tự.')
    with _parking_transaction() as conn:
        slot = conn.execute('SELECT * FROM parking_slots WHERE slot_name=?', (slot_name,)).fetchone()
        if slot is None:
            raise ValueError('Không tìm thấy ô đỗ.')
        if slot['status'] == 'occupied' or conn.execute("SELECT 1 FROM parking_records WHERE slot_name=? AND status='IN'", (slot_name,)).fetchone():
            raise ValueError('Ô đang có xe, không thể bảo trì.')
        if expected_status and slot['status'] != expected_status:
            raise ValueError('Trạng thái ô đã thay đổi. Hãy tải lại trang.')
        conn.execute('UPDATE parking_slots SET status=?,plate_number=NULL,maintenance_reason=? WHERE slot_name=?',
                     ('maintenance' if in_maintenance else 'available', reason if in_maintenance else None, slot_name))


def _slot_record(conn, slot, expected_record_id=None):
    rows = conn.execute("SELECT * FROM parking_records WHERE slot_name=? AND status='IN'", (slot['slot_name'],)).fetchall()
    if (slot['status'] != 'occupied' or len(rows) != 1 or
            plate_key(rows[0]['plate_number']) != plate_key(slot['plate_number'])):
        raise ValueError('Thông tin xe trong ô đã thay đổi hoặc không khớp lịch sử. Hãy tải lại trang.')
    record = rows[0]
    if expected_record_id is not None and record['id'] != expected_record_id:
        raise ValueError('Xe trong ô đã thay đổi. Hãy tải lại trang trước khi thao tác.')
    return record


def _operation_note(previous, actor, text):
    stamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    item = f'[{stamp}] {actor}: {text}'
    return (previous + ' | ' if previous else '') + item


def move_parked_vehicle(source_name, target_name, expected_record_id, actor):
    with _parking_transaction() as conn:
        source = conn.execute('SELECT * FROM parking_slots WHERE slot_name=?', (source_name,)).fetchone()
        target = conn.execute('SELECT * FROM parking_slots WHERE slot_name=?', (target_name,)).fetchone()
        if source is None or target is None:
            raise ValueError('Không tìm thấy ô nguồn hoặc ô đích.')
        record = _slot_record(conn, source, expected_record_id)
        if source_name == target_name or source['area'] != target['area']:
            raise ValueError('Chỉ được chuyển sang ô khác trong cùng khu.')
        if target['status'] != 'available' or conn.execute("SELECT 1 FROM parking_records WHERE slot_name=? AND status='IN'", (target_name,)).fetchone():
            raise ValueError('Ô đích không còn trống.')
        allowed = conn.execute('SELECT vehicle_type_id FROM parking_areas WHERE name=?', (target['area'],)).fetchone()
        if allowed['vehicle_type_id'] is not None and allowed['vehicle_type_id'] != record['vehicle_type_id']:
            raise ValueError('Loại xe không phù hợp với khu.')
        note = _operation_note(record['note'], actor,
                               f"Đã di chuyển xe từ ô {source_name} sang ô {target_name} (khu {source['area']})")
        conn.execute("UPDATE parking_slots SET status='available',plate_number=NULL WHERE slot_name=?", (source_name,))
        conn.execute("UPDATE parking_slots SET status='occupied',plate_number=?,maintenance_reason=NULL WHERE slot_name=?",
                     (record['plate_number'], target_name))
        conn.execute('UPDATE parking_records SET slot_name=?,note=? WHERE id=?', (target_name, note, record['id']))


def remove_parked_vehicle(slot_name, expected_record_id, reason, actor):
    reason = (reason or '').strip()
    if not reason or len(reason) > 500:
        raise ValueError('Vui lòng nhập lý do xóa xe, tối đa 500 ký tự.')
    with _parking_transaction() as conn:
        slot = conn.execute('SELECT * FROM parking_slots WHERE slot_name=?', (slot_name,)).fetchone()
        if slot is None:
            raise ValueError('Không tìm thấy ô đỗ.')
        record = _slot_record(conn, slot, expected_record_id)
        note = _operation_note(record['note'], actor, f'Đã xóa xe khỏi ô {slot_name} — Lý do: {reason}')
        conn.execute("UPDATE parking_records SET status='DELETED',exit_time=?,fee=NULL,note=? WHERE id=?",
                     (datetime.now().isoformat(timespec='seconds'), note, record['id']))
        conn.execute("UPDATE parking_slots SET status='available',plate_number=NULL,maintenance_reason=NULL WHERE slot_name=?", (slot_name,))


def create_parking_entry(plate, image, slot_name, vehicle_type_id, vehicle_type_name, note=None, entry_gate=None):
    with _parking_transaction() as conn:
        if not conn.execute('SELECT id FROM vehicle_types WHERE id=?', (vehicle_type_id,)).fetchone():
            raise ValueError('Loại xe đã bị thay đổi hoặc xóa. Hãy tải lại trang.')
        duplicate = conn.execute(
            "SELECT 1 FROM parking_records WHERE status='IN' AND "
            "REPLACE(REPLACE(REPLACE(UPPER(plate_number),'-',''),'.',''),' ','')=?", (plate_key(plate),)).fetchone()
        if duplicate:
            raise ValueError('Xe này đang gửi trong bãi.')
        sql = ("SELECT s.* FROM parking_slots s JOIN parking_areas a ON a.name=s.area "
               "WHERE s.status='available' AND (a.vehicle_type_id IS NULL OR a.vehicle_type_id=?) "
               "AND NOT EXISTS (SELECT 1 FROM parking_records r WHERE r.slot_name=s.slot_name AND r.status='IN') ")
        params = [vehicle_type_id]
        if slot_name:
            sql += 'AND s.slot_name=? '
            params.append(slot_name)
        slot = conn.execute(sql + 'ORDER BY a.id,s.slot_name LIMIT 1', params).fetchone()
        if slot is None:
            raise ValueError('Không còn ô trống phù hợp với loại xe đã chọn.')
        cur = conn.execute(
            "INSERT INTO parking_records(plate_number,entry_time,entry_image,slot_name,vehicle_type_id,vehicle_type_name,note,entry_gate,status) "
            "VALUES (?,?,?,?,?,?,?,?,'IN')",
            (plate, datetime.now().isoformat(timespec='seconds'), image, slot['slot_name'], vehicle_type_id, vehicle_type_name, note or None, entry_gate or None))
        conn.execute("UPDATE parking_slots SET status='occupied',plate_number=?,maintenance_reason=NULL WHERE slot_name=?",
                     (plate, slot['slot_name']))
        return cur.lastrowid, slot['slot_name']


def slot_counts():
    counts = {'available': 0, 'occupied': 0, 'maintenance': 0}
    for row in _fetch('SELECT status,COUNT(*) AS c FROM parking_slots GROUP BY status'):
        counts[row['status']] = row['c']
    counts['total'] = sum(counts.values())
    return counts


def area_stats():
    result = {}
    for row in _fetch('SELECT a.name AS area,s.status,COUNT(s.slot_name) AS c FROM parking_areas a '
                      'LEFT JOIN parking_slots s ON s.area=a.name GROUP BY a.id,s.status ORDER BY a.id'):
        data = result.setdefault(row['area'], dict(total=0, occupied=0, available=0, maintenance=0))
        if row['status']:
            data[row['status']] = row['c']
            data['total'] += row['c']
    for data in result.values():
        data['percent'] = round(data['occupied'] / data['total'] * 100, 1) if data['total'] else 0
    return result


# ============================================================
# NGƯỜI DÙNG / ĐĂNG NHẬP
# ============================================================

def verify_login(username: str, password: str):
    """Trả về user row nếu đăng nhập đúng và tài khoản đang active, ngược lại None."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM users WHERE username = ? AND password = ?",
        (username, password)
    )
    row = cur.fetchone()
    conn.close()
    if row and row['status'] == 'active':
        return row
    return None


def get_user_by_id(user_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return row


def get_all_users():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users ORDER BY id")
    rows = cur.fetchall()
    conn.close()
    return rows


def get_customer_users():
    """Lấy danh sách tất cả tài khoản khách hàng (chủ phương tiện)."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE role = 'user' ORDER BY id")
    rows = cur.fetchall()
    conn.close()
    return rows


def get_staff_users():
    """Lấy danh sách tài khoản nhân viên vận hành và quản trị viên."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE role IN ('admin', 'manager') ORDER BY id")
    rows = cur.fetchall()
    conn.close()
    return rows


def username_exists(username: str) -> bool:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM users WHERE username = ?", (username,))
    exists = cur.fetchone() is not None
    conn.close()
    return exists


def add_user(username: str, fullname: str, password: str, role: str) -> int:
    """Thêm tài khoản, trả về id của tài khoản mới."""
    conn = get_connection()
    cur = conn.execute(
        "INSERT INTO users (username, fullname, password, role, status, created_at) VALUES (?, ?, ?, ?, 'active', ?)",
        (username, fullname, password, role, datetime.now().isoformat(timespec='seconds'))
    )
    new_id = cur.lastrowid
    conn.commit()
    conn.close()
    return new_id


def update_user(user_id: int, fullname: str, role: str):
    conn = get_connection()
    conn.execute("UPDATE users SET fullname = ?, role = ? WHERE id = ?", (fullname, role, user_id))
    conn.commit()
    conn.close()


def update_user_account(user_id: int, username: str, role: str):
    conn = get_connection()
    conn.execute("UPDATE users SET username = ?, role = ? WHERE id = ?", (username, role, user_id))
    conn.commit()
    conn.close()


def save_user_permissions(user_id: int, permissions_json: str, work_branch: str = None):
    conn = get_connection()
    if work_branch is not None:
        conn.execute("UPDATE users SET permissions_json = ?, work_branch = ? WHERE id = ?",
                     (permissions_json, work_branch, user_id))
    else:
        conn.execute("UPDATE users SET permissions_json = ? WHERE id = ?", (permissions_json, user_id))
    conn.commit()
    conn.close()


def update_customer_profile(user_id, fullname, phone='', email='', address='', customer_note='',
                            dob='', gender='', province='', district='', ward='', username=None, avatar=None):
    sets = "fullname=?,phone=?,email=?,address=?,customer_note=?,dob=?,gender=?,province=?,district=?,ward=?"
    params = [fullname, phone, email, address, customer_note, dob, gender, province, district, ward]
    if username:
        sets += ",username=?"
        params.append(username)
    if avatar is not None:
        sets += ",avatar=?"
        params.append(avatar)
    params.append(user_id)
    _exec(f"UPDATE users SET {sets} WHERE id=? AND role='user'", tuple(params))


def update_employee_profile(user_id, **fields):
    """Cập nhật thông tin hồ sơ & thiết lập lương cho nhân viên (admin/manager)."""
    allowed = (
        'fullname', 'role', 'phone', 'email', 'address', 'customer_note', 'avatar',
        'employee_code', 'attendance_code', 'department', 'position',
        'work_branch', 'pay_branch', 'start_date', 'id_card', 'gender', 'dob',
        'bank_account', 'bank_name', 'bank_holder',
        'salary_type', 'salary_amount', 'salary_template',
        'bonus_enabled', 'commission_enabled', 'allowance_enabled',
        'allowance_amount', 'deduction_enabled', 'deduction_amount', 'deduction_note',
    )
    updates = [(k, fields[k]) for k in allowed if k in fields]
    if not updates:
        return
    set_clause = ', '.join(f"{col} = ?" for col, _ in updates)
    params = [val for _, val in updates] + [user_id]
    _exec(f"UPDATE users SET {set_clause} WHERE id = ? AND role IN ('admin', 'manager')", tuple(params))


def set_user_password(user_id: int, new_password: str):
    conn = get_connection()
    conn.execute("UPDATE users SET password = ? WHERE id = ?", (new_password, user_id))
    conn.commit()
    conn.close()


def change_own_password(user_id: int, new_password: str):
    """Người dùng tự đổi mật khẩu: lưu mật khẩu mới và tăng bộ đếm số lần đổi."""
    conn = get_connection()
    conn.execute("UPDATE users SET password = ?, password_changes = password_changes + 1 WHERE id = ?",
                 (new_password, user_id))
    conn.commit()
    conn.close()


def change_vehicle_plate(vehicle_id: int, user_id: int, plate_number: str, key: str):
    """Người dùng tự đổi biển số xe đã đăng ký: cập nhật biển số và tăng bộ đếm số lần đổi."""
    conn = get_connection()
    conn.execute("UPDATE user_vehicles SET plate_number = ?, plate_key = ? WHERE id = ? AND user_id = ?",
                 (plate_number, key, vehicle_id, user_id))
    conn.execute("UPDATE users SET plate_changes = plate_changes + 1 WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()


def toggle_user_status(user_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT status FROM users WHERE id = ?", (user_id,))
    row = cur.fetchone()
    if row:
        new_status = 'locked' if row['status'] == 'active' else 'active'
        conn.execute("UPDATE users SET status = ? WHERE id = ?", (new_status, user_id))
        conn.commit()
    conn.close()


def delete_user(user_id: int):
    conn = get_connection()
    conn.execute("DELETE FROM user_vehicles WHERE user_id = ?", (user_id,))
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()


# ============================================================
# XE & VÉ ĐĂNG KÝ CỦA NGƯỜI DÙNG
# ============================================================

def get_user_vehicles(user_id: int):
    conn = get_connection()
    rows = conn.execute(
        """SELECT v.*, t.name AS vehicle_type_name
           FROM user_vehicles v LEFT JOIN vehicle_types t ON t.id = v.vehicle_type_id
           WHERE v.user_id = ? ORDER BY v.id""", (user_id,)).fetchall()
    conn.close()
    return rows


def get_vehicles_grouped():
    """{user_id: [xe, ...]} cho toàn bộ tài khoản (dùng ở trang danh sách)."""
    conn = get_connection()
    rows = conn.execute(
        """SELECT v.*, t.name AS vehicle_type_name
           FROM user_vehicles v LEFT JOIN vehicle_types t ON t.id = v.vehicle_type_id
           ORDER BY v.id""").fetchall()
    conn.close()
    grouped = {}
    for r in rows:
        grouped.setdefault(r['user_id'], []).append(r)
    return grouped


def find_vehicle_owner(key: str):
    """Tài khoản đang đăng ký biển số này (theo plate_key), hoặc None."""
    conn = get_connection()
    row = conn.execute(
        """SELECT u.id, u.username, u.fullname FROM user_vehicles v
           JOIN users u ON u.id = v.user_id WHERE v.plate_key = ?""", (key,)).fetchone()
    conn.close()
    return row


def add_user_vehicle(user_id: int, plate_number: str, key: str, vehicle_type_id,
                     ticket_type: str, expires_on, start_on=None, months=None, paid_amount=None,
                     payment_method: str = 'cash'):
    pm = payment_method if payment_method in PAYMENT_METHODS else 'cash'
    conn = get_connection()
    now = datetime.now()
    cur = conn.execute(
        """INSERT INTO user_vehicles
           (user_id, plate_number, plate_key, vehicle_type_id, ticket_type, expires_on,
            start_on, months, paid_amount, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (user_id, plate_number, key, vehicle_type_id, ticket_type, expires_on,
         start_on, months, paid_amount, now.isoformat(timespec='seconds')))
    if ticket_type == 'month' and paid_amount:
        conn.execute(
            "INSERT INTO ticket_payments (user_vehicle_id, plate_number, amount, months, payment_method, paid_on, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (cur.lastrowid, plate_number, paid_amount, months, pm,
             now.strftime('%Y-%m-%d'), now.isoformat(timespec='seconds')))
    conn.commit()
    conn.close()


def add_ticket_payment(vehicle_id: int, plate_number: str, amount: int, months: int,
                       payment_method: str = 'cash'):
    """Ghi nhận 1 lần thu tiền vé tháng (thuê thêm tháng) vào doanh thu."""
    pm = payment_method if payment_method in PAYMENT_METHODS else 'cash'
    now = datetime.now()
    conn = get_connection()
    conn.execute(
        "INSERT INTO ticket_payments (user_vehicle_id, plate_number, amount, months, payment_method, paid_on, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (vehicle_id, plate_number, amount, months, pm,
         now.strftime('%Y-%m-%d'), now.isoformat(timespec='seconds')))
    conn.commit()
    conn.close()


def set_vehicle_month_ticket(vehicle_id: int, start_on: str, expires_on: str, months: int, paid_amount: int):
    """Đặt/gia hạn vé tháng cho xe đã đăng ký."""
    conn = get_connection()
    conn.execute(
        """UPDATE user_vehicles SET ticket_type='month', start_on=?, expires_on=?, months=?, paid_amount=?
           WHERE id=?""", (start_on, expires_on, months, paid_amount, vehicle_id))
    conn.commit()
    conn.close()


def get_registered_vehicle(key: str):
    """Xe đã đăng ký theo biển số (plate_key) kèm thông tin chủ tài khoản + loại xe, hoặc None."""
    conn = get_connection()
    row = conn.execute(
        """SELECT v.*, u.username, u.fullname, t.name AS vehicle_type_name
           FROM user_vehicles v
           JOIN users u ON u.id = v.user_id
           LEFT JOIN vehicle_types t ON t.id = v.vehicle_type_id
           WHERE v.plate_key = ?""", (key,)).fetchone()
    conn.close()
    return row


def get_registered_plates():
    """Toàn bộ biển số đã đăng ký (dùng để gợi ý khi OCR đọc lệch 1 ký tự)."""
    conn = get_connection()
    rows = conn.execute(
        """SELECT v.plate_key, v.plate_number, u.username
           FROM user_vehicles v JOIN users u ON u.id = v.user_id""").fetchall()
    conn.close()
    return rows


def get_user_vehicle(vehicle_id: int):
    conn = get_connection()
    row = conn.execute("SELECT * FROM user_vehicles WHERE id = ?", (vehicle_id,)).fetchone()
    conn.close()
    return row


def delete_user_vehicle(vehicle_id: int):
    conn = get_connection()
    conn.execute("DELETE FROM user_vehicles WHERE id = ?", (vehicle_id,))
    conn.commit()
    conn.close()


# ============================================================
# THỐNG KÊ
# ============================================================

def _norm_hms(val: str, is_end: bool = False) -> str:
    val = (val or '').strip()
    if len(val) == 5:
        return val + (':59' if is_end else ':00')
    return val[:8]


def _time_sql_condition(col: str, start_date=None, end_date=None, start_dt=None, end_dt=None,
                        all_time=False, time_from: str = '', time_to: str = ''):
    """Tạo điều kiện SQL lọc theo ngày (YYYY-MM-DD) hoặc khoảng [start_dt, end_dt) và khung giờ HH:MM:SS."""
    parts = []
    params = []
    if not all_time:
        if start_dt is not None and end_dt is not None:
            s = start_dt.isoformat(timespec='seconds') if isinstance(start_dt, datetime) else str(start_dt)
            e = end_dt.isoformat(timespec='seconds') if isinstance(end_dt, datetime) else str(end_dt)
            parts.append(f"({col} >= ? AND {col} < ?)")
            params.extend([s, e])
        else:
            parts.append(f"substr({col}, 1, 10) BETWEEN ? AND ?")
            params.extend([start_date, end_date])

    tf = _norm_hms(time_from, is_end=False) if time_from else ''
    tt = _norm_hms(time_to, is_end=True) if time_to else ''
    if tf and tt:
        if tf <= tt:
            parts.append(f"(substr({col}, 12, 8) >= ? AND substr({col}, 12, 8) <= ?)")
            params.extend([tf, tt])
        else:
            parts.append(f"(substr({col}, 12, 8) >= ? OR substr({col}, 12, 8) <= ?)")
            params.extend([tf, tt])
    elif tf:
        parts.append(f"substr({col}, 12, 8) >= ?")
        params.append(tf)
    elif tt:
        parts.append(f"substr({col}, 12, 8) <= ?")
        params.append(tt)

    if not parts:
        return "1=1", []
    return "(" + " AND ".join(parts) + ")", params


def get_records_between(start_date: str, end_date: str, gate_name: str = None,
                        start_dt=None, end_dt=None, all_time: bool = False,
                        time_from: str = '', time_to: str = ''):
    """Toàn bộ lượt xe có mặt (vào hoặc ra) trong khoảng thời gian đã chọn.
    Cùng công thức với câu đếm period_records trong get_statistics() để số liệu khớp nhau."""
    conn = get_connection()
    cur = conn.cursor()
    in_t, in_tp = _time_sql_condition('entry_time', start_date, end_date, start_dt, end_dt, all_time, time_from, time_to)
    out_t, out_tp = _time_sql_condition('exit_time', start_date, end_date, start_dt, end_dt, all_time, time_from, time_to)
    if gate_name:
        cur.execute(
            f"""SELECT * FROM parking_records
                WHERE ({in_t} AND entry_gate = ?)
                   OR (status IN ('OUT','DELETED') AND {out_t} AND exit_gate = ?)
                ORDER BY entry_time DESC""",
            in_tp + [gate_name] + out_tp + [gate_name]
        )
    else:
        cur.execute(
            f"""SELECT * FROM parking_records
                WHERE {in_t}
                   OR (status IN ('OUT','DELETED') AND {out_t})
                ORDER BY entry_time DESC""",
            in_tp + out_tp
        )
    rows = cur.fetchall()
    conn.close()
    return rows


def get_statistics(start_date: str = None, end_date: str = None, gate_name: str = None,
                   start_dt=None, end_dt=None, all_time: bool = False,
                   time_from: str = '', time_to: str = ''):
    """Thống kê doanh thu & lượt xe.
    - Nếu gate_name = None (Trung tâm): thống kê toàn bãi.
    - Nếu gate_name có giá trị: chỉ thống kê lượt vào/ra và doanh thu theo cổng đó."""
    today_str = datetime.now().strftime('%Y-%m-%d')
    start_date = start_date or today_str
    end_date = end_date or start_date

    in_t, in_tp = _time_sql_condition('entry_time', start_date, end_date, start_dt, end_dt, all_time, time_from, time_to)
    out_t, out_tp = _time_sql_condition('exit_time', start_date, end_date, start_dt, end_dt, all_time, time_from, time_to)
    paid_d_start = start_dt.date().isoformat() if isinstance(start_dt, datetime) else start_date
    paid_d_end = (end_dt - timedelta(seconds=1)).date().isoformat() if isinstance(end_dt, datetime) else end_date

    conn = get_connection()
    cur = conn.cursor()

    def one(sql, params=()):
        cur.execute(sql, params)
        return cur.fetchone()[0]

    if gate_name:
        parking_revenue = one(
            "SELECT COALESCE(SUM(fee), 0) FROM parking_records WHERE status = 'OUT' AND exit_gate = ?",
            (gate_name,))
        month_revenue = 0

        period_entries = one(
            f"SELECT COUNT(*) FROM parking_records WHERE {in_t} AND entry_gate = ?",
            in_tp + [gate_name])
        period_exits = one(
            f"SELECT COUNT(*) FROM parking_records WHERE status = 'OUT' AND {out_t} AND exit_gate = ?",
            out_tp + [gate_name])
        period_records = one(
            f"SELECT COUNT(*) FROM parking_records WHERE ({in_t} AND entry_gate = ?) "
            f"OR (status IN ('OUT','DELETED') AND {out_t} AND exit_gate = ?)",
            in_tp + [gate_name] + out_tp + [gate_name])
        period_parking_revenue = one(
            f"SELECT COALESCE(SUM(fee), 0) FROM parking_records WHERE status = 'OUT' AND {out_t} AND exit_gate = ?",
            out_tp + [gate_name])
        period_month_revenue = 0
    else:
        # ----- Toàn thời gian -----
        parking_revenue = one("SELECT COALESCE(SUM(fee), 0) FROM parking_records WHERE status = 'OUT'")
        month_revenue = one("SELECT COALESCE(SUM(amount), 0) FROM ticket_payments")

        # ----- Theo kỳ -----
        period_entries = one(f"SELECT COUNT(*) FROM parking_records WHERE {in_t}", in_tp)
        period_exits = one(f"SELECT COUNT(*) FROM parking_records WHERE status = 'OUT' AND {out_t}", out_tp)
        # Tổng lượt xe: lượt có xe vào HOẶC xe ra trong kỳ (mỗi lượt đếm 1 lần)
        period_records = one(
            f"SELECT COUNT(*) FROM parking_records WHERE {in_t} OR (status IN ('OUT','DELETED') AND {out_t})",
            in_tp + out_tp)
        period_parking_revenue = one(
            f"SELECT COALESCE(SUM(fee), 0) FROM parking_records WHERE status = 'OUT' AND {out_t}",
            out_tp)
        if all_time:
            period_month_revenue = month_revenue
        else:
            period_month_revenue = one(
                "SELECT COALESCE(SUM(amount), 0) FROM ticket_payments WHERE paid_on BETWEEN ? AND ?",
                (paid_d_start, paid_d_end))

    conn.close()

    return {
        'total_revenue': parking_revenue + month_revenue,
        'parking_revenue': parking_revenue,
        'month_revenue': month_revenue,
        'period_entries': period_entries,
        'period_exits': period_exits,
        'period_records': period_records,
        'period_revenue': period_parking_revenue + period_month_revenue,
        'period_parking_revenue': period_parking_revenue,
        'period_month_revenue': period_month_revenue,
        'hourly_traffic': get_hourly_traffic(
            start_date, end_date, [gate_name] if gate_name else None,
            start_dt=start_dt, end_dt=end_dt, all_time=all_time,
            time_from=time_from, time_to=time_to
        ),
    }


def _gate_sql_condition(col: str, gate_names: list):
    """Tạo điều kiện SQL lọc theo danh sách cổng (hỗ trợ 'Cổng chính' = NULL/''/'Trung tâm'/'Cổng chính')."""
    include_central = any(g in gate_names for g in ('Cổng chính', 'Tất cả các cổng', 'Trung tâm'))
    specific = [g for g in gate_names if g not in ('Cổng chính', 'Tất cả các cổng', 'Trung tâm')]
    parts = []
    params = []
    if specific:
        placeholders = ','.join('?' for _ in specific)
        parts.append(f"{col} IN ({placeholders})")
        params.extend(specific)
    if include_central:
        parts.append(f"({col} IS NULL OR {col} = '' OR {col} IN ('Cổng chính', 'Trung tâm', 'Tất cả các cổng'))")
    if not parts:
        return "1=0", []
    return "(" + " OR ".join(parts) + ")", params


def get_statistics_for_gates(start_date: str = None, end_date: str = None, gate_names=None,
                             start_dt=None, end_dt=None, all_time: bool = False,
                             time_from: str = '', time_to: str = ''):
    """Thống kê doanh thu & lượt xe theo danh sách cổng được chọn (None = tất cả cổng)."""
    if gate_names is None:
        return get_statistics(start_date, end_date, gate_name=None,
                              start_dt=start_dt, end_dt=end_dt, all_time=all_time,
                              time_from=time_from, time_to=time_to)
    if not gate_names:
        return {
            'parking_revenue': 0, 'month_revenue': 0, 'total_revenue': 0,
            'period_entries': 0, 'period_exits': 0, 'period_records': 0,
            'period_parking_revenue': 0, 'period_month_revenue': 0, 'period_revenue': 0,
            'hourly_traffic': get_hourly_traffic(start_date, end_date, gate_names=[]),
        }
    today_str = datetime.now().strftime('%Y-%m-%d')
    start_date = start_date or today_str
    end_date = end_date or start_date

    in_t, in_tp = _time_sql_condition('entry_time', start_date, end_date, start_dt, end_dt, all_time, time_from, time_to)
    out_t, out_tp = _time_sql_condition('exit_time', start_date, end_date, start_dt, end_dt, all_time, time_from, time_to)
    paid_d_start = start_dt.date().isoformat() if isinstance(start_dt, datetime) else start_date
    paid_d_end = (end_dt - timedelta(seconds=1)).date().isoformat() if isinstance(end_dt, datetime) else end_date

    conn = get_connection()
    cur = conn.cursor()

    def one(sql, params=()):
        cur.execute(sql, params)
        return cur.fetchone()[0]

    in_cond, in_params = _gate_sql_condition('entry_gate', gate_names)
    out_cond, out_params = _gate_sql_condition('exit_gate', gate_names)

    parking_revenue = one(
        f"SELECT COALESCE(SUM(fee), 0) FROM parking_records WHERE status = 'OUT' AND {out_cond}",
        out_params
    )
    period_entries = one(
        f"SELECT COUNT(*) FROM parking_records WHERE {in_t} AND {in_cond}",
        in_tp + in_params
    )
    period_exits = one(
        f"SELECT COUNT(*) FROM parking_records WHERE status = 'OUT' AND {out_t} AND {out_cond}",
        out_tp + out_params
    )
    period_records = one(
        f"SELECT COUNT(*) FROM parking_records WHERE ({in_t} AND {in_cond}) "
        f"OR (status IN ('OUT','DELETED') AND {out_t} AND {out_cond})",
        in_tp + in_params + out_tp + out_params
    )
    period_parking_revenue = one(
        f"SELECT COALESCE(SUM(fee), 0) FROM parking_records WHERE status = 'OUT' "
        f"AND {out_t} AND {out_cond}",
        out_tp + out_params
    )

    if any(g in gate_names for g in ('Cổng chính', 'Tất cả các cổng', 'Trung tâm')):
        month_revenue = one("SELECT COALESCE(SUM(amount), 0) FROM ticket_payments")
        if all_time:
            period_month_revenue = month_revenue
        else:
            period_month_revenue = one(
                "SELECT COALESCE(SUM(amount), 0) FROM ticket_payments WHERE paid_on BETWEEN ? AND ?",
                (paid_d_start, paid_d_end)
            )
    else:
        month_revenue = 0
        period_month_revenue = 0

    conn.close()
    return {
        'parking_revenue': parking_revenue,
        'month_revenue': month_revenue,
        'total_revenue': parking_revenue + month_revenue,
        'period_entries': period_entries,
        'period_exits': period_exits,
        'period_records': period_records,
        'period_parking_revenue': period_parking_revenue,
        'period_month_revenue': period_month_revenue,
        'period_revenue': period_parking_revenue + period_month_revenue,
        'hourly_traffic': get_hourly_traffic(
            start_date, end_date, gate_names=gate_names,
            start_dt=start_dt, end_dt=end_dt, all_time=all_time,
            time_from=time_from, time_to=time_to
        ),
    }


def get_hourly_traffic(start_date: str = None, end_date: str = None, gate_names=None,
                       start_dt=None, end_dt=None, all_time: bool = False,
                       time_from: str = '', time_to: str = ''):
    """Thống kê lượt xe vào / ra theo từng giờ trong ngày (00:00 - 23:00) thật từ SQLite.

    start_date: 'YYYY-MM-DD' (mặc định hôm nay)
    end_date:   'YYYY-MM-DD' (mặc định start_date)
    gate_names: danh sách tên cổng hoặc None (toàn bãi)
    """
    today_str = datetime.now().strftime('%Y-%m-%d')
    start_date = start_date or today_str
    end_date = end_date or start_date

    if isinstance(gate_names, str):
        gate_names = [gate_names]

    traffic = [
        {
            'hour': h,
            'label': f'{h:02d}:00',
            'time_range': f'{h:02d}:00 - {h:02d}:59',
            'entries': 0,
            'exits': 0,
            'total': 0,
        }
        for h in range(24)
    ]

    if gate_names is not None and not gate_names:
        return traffic

    in_t, in_tp = _time_sql_condition('entry_time', start_date, end_date, start_dt, end_dt, all_time, time_from, time_to)
    out_t, out_tp = _time_sql_condition('exit_time', start_date, end_date, start_dt, end_dt, all_time, time_from, time_to)

    conn = get_connection()
    cur = conn.cursor()

    if gate_names is not None:
        in_cond, in_params = _gate_sql_condition('entry_gate', gate_names)
        out_cond, out_params = _gate_sql_condition('exit_gate', gate_names)
    else:
        in_cond, in_params = "1=1", []
        out_cond, out_params = "1=1", []

    in_sql = (
        "SELECT CAST(substr(entry_time, 12, 2) AS INTEGER) AS h, COUNT(*) AS cnt "
        "FROM parking_records "
        f"WHERE {in_t} AND {in_cond} "
        "GROUP BY h"
    )
    for row in cur.execute(in_sql, in_tp + in_params).fetchall():
        h = row['h']
        if h is not None and 0 <= h < 24:
            traffic[h]['entries'] = row['cnt']

    out_sql = (
        "SELECT CAST(substr(exit_time, 12, 2) AS INTEGER) AS h, COUNT(*) AS cnt "
        "FROM parking_records "
        f"WHERE status = 'OUT' AND {out_t} AND {out_cond} "
        "GROUP BY h"
    )
    for row in cur.execute(out_sql, out_tp + out_params).fetchall():
        h = row['h']
        if h is not None and 0 <= h < 24:
            traffic[h]['exits'] = row['cnt']

    conn.close()

    for item in traffic:
        item['total'] = item['entries'] + item['exits']

    return traffic


def get_recent_records_for_gates(gate_names=None, limit: int = 8):
    """Lấy danh sách lượt xe gần đây theo danh sách cổng được chọn (None = tất cả cổng)."""
    if gate_names is not None and not gate_names:
        return []
    conn = get_connection()
    if gate_names is None:
        rows = conn.execute(
            "SELECT * FROM parking_records ORDER BY entry_time DESC LIMIT ?", (limit,)
        ).fetchall()
    else:
        in_cond, in_params = _gate_sql_condition('entry_gate', gate_names)
        out_cond, out_params = _gate_sql_condition('exit_gate', gate_names)
        rows = conn.execute(
            f"SELECT * FROM parking_records WHERE {in_cond} OR {out_cond} ORDER BY entry_time DESC LIMIT ?",
            in_params + out_params + [limit]
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ============================================================
# CÀI ĐẶT HỆ THỐNG
# ============================================================

def get_setting(key: str, default: str = None) -> str:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = cur.fetchone()
    conn.close()
    return row['value'] if row else default


def set_setting(key: str, value: str):
    conn = get_connection()
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value)
    )
    conn.commit()
    conn.close()


def get_parking_zones(status: str = '', q: str = ''):
    conn = get_connection()
    sql = """
        SELECT z.*, vt.name AS vehicle_type_name
        FROM parking_zones z
        LEFT JOIN vehicle_types vt ON vt.id = z.vehicle_type_id
        WHERE 1=1
    """
    params = []
    if status in ('active', 'inactive'):
        sql += " AND z.status = ?"
        params.append(status)
    if q:
        sql += " AND (LOWER(z.name) LIKE ? OR LOWER(COALESCE(z.location, '')) LIKE ?)"
        like = f"%{q.lower()}%"
        params.extend([like, like])
    sql += " ORDER BY z.id ASC"
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return rows


def save_parking_zone(zone_id, name: str, zone_type: str = 'gate_inout', location: str = '',
                      vehicle_type_id=None, capacity: int = 0, status: str = 'active', note: str = '',
                      operating_hours: str = '24/7', area_names: str = '', vehicle_type_ids: str = ''):
    conn = get_connection()
    hours = (operating_hours or '24/7').strip() or '24/7'
    areas_csv = ','.join(a.strip() for a in (area_names or '').split(',') if a.strip())
    vt_ids_list = [x.strip() for x in (vehicle_type_ids or '').split(',') if x.strip().isdigit()]
    if not vt_ids_list and vehicle_type_id:
        vt_ids_list = [str(vehicle_type_id)]
    vt_ids_csv = ','.join(dict.fromkeys(vt_ids_list))
    single_vt_id = int(vt_ids_list[0]) if len(vt_ids_list) == 1 else None
    if zone_id:
        conn.execute(
            """UPDATE parking_zones
               SET name = ?, zone_type = ?, location = ?, area_names = ?, vehicle_type_id = ?, vehicle_type_ids = ?,
                   capacity = ?, operating_hours = ?, status = ?, note = ?
               WHERE id = ?""",
            (name, zone_type, location, areas_csv, single_vt_id, vt_ids_csv, capacity, hours, status, note, zone_id)
        )
    else:
        conn.execute(
            """INSERT INTO parking_zones
                   (name, zone_type, location, area_names, vehicle_type_id, vehicle_type_ids, capacity, operating_hours, status, note, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (name, zone_type, location, areas_csv, single_vt_id, vt_ids_csv, capacity, hours, status, note,
             datetime.now().isoformat(timespec='seconds'))
        )
    conn.commit()
    conn.close()


def toggle_parking_zone(zone_id: int):
    conn = get_connection()
    row = conn.execute("SELECT status FROM parking_zones WHERE id = ?", (zone_id,)).fetchone()
    if row:
        new_status = 'inactive' if row['status'] == 'active' else 'active'
        conn.execute("UPDATE parking_zones SET status = ? WHERE id = ?", (new_status, zone_id))
        conn.commit()
    conn.close()


def delete_parking_zone(zone_id: int):
    _exec("DELETE FROM parking_zones WHERE id = ?", (zone_id,))


# ============================================================
# CHẤM CÔNG NHÂN VIÊN (VÀO CA / TAN CA)
# ============================================================

def get_open_attendance(user_id: int):
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM employee_attendance WHERE user_id = ? AND check_out IS NULL AND status = 'working' ORDER BY id DESC LIMIT 1",
        (user_id,)
    ).fetchone()
    conn.close()
    return row


def clock_in_employee(user_id: int, shift_name: str = 'Ca ngày', zone_name: str = '', note: str = ''):
    existing = get_open_attendance(user_id)
    if existing:
        return existing['id']
    now = datetime.now()
    conn = get_connection()
    cur = conn.execute(
        """INSERT INTO employee_attendance (user_id, work_date, shift_name, zone_name, check_in, status, note)
           VALUES (?, ?, ?, ?, ?, 'working', ?)""",
        (user_id, now.date().isoformat(), shift_name or 'Ca ngày', zone_name or '',
         now.isoformat(timespec='seconds'), note or '')
    )
    new_id = cur.lastrowid
    conn.commit()
    conn.close()
    return new_id


def clock_out_employee(user_id: int, note: str = ''):
    existing = get_open_attendance(user_id)
    if not existing:
        return False
    now_iso = datetime.now().isoformat(timespec='seconds')
    final_note = note or (existing['note'] or '')
    _exec(
        "UPDATE employee_attendance SET check_out = ?, status = 'completed', note = ? WHERE id = ?",
        (now_iso, final_note, existing['id'])
    )
    return True


def add_manual_attendance(user_id: int, work_date: str, shift_name: str = 'Ca ngày',
                          status: str = 'completed', check_in: str = '', check_out: str = '',
                          zone_name: str = '', note: str = ''):
    conn = get_connection()
    conn.execute(
        """INSERT INTO employee_attendance (user_id, work_date, shift_name, zone_name, check_in, check_out, status, note)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (user_id, work_date, shift_name or 'Ca ngày', zone_name or '',
         check_in or None, check_out or None, status or 'completed', note or '')
    )
    conn.commit()
    conn.close()


def update_employee_attendance(att_id: int, shift_name: str, zone_name: str,
                               check_in: str, check_out: str, status: str, note: str = ''):
    conn = get_connection()
    conn.execute(
        """UPDATE employee_attendance
           SET shift_name = ?, zone_name = ?, check_in = ?, check_out = ?, status = ?, note = ?
           WHERE id = ?""",
        (shift_name or 'Ca sáng', zone_name or '', check_in or None, check_out or None, status or 'completed', note or '', att_id)
    )
    conn.commit()
    conn.close()


def delete_employee_attendance(att_id: int):
    conn = get_connection()
    conn.execute("DELETE FROM employee_attendance WHERE id = ?", (att_id,))
    conn.commit()
    conn.close()


def get_employee_attendance(user_id: int = None, limit: int = 100):
    conn = get_connection()
    sql = """
        SELECT a.*, u.fullname, u.username, u.employee_code, u.attendance_code
        FROM employee_attendance a
        JOIN users u ON u.id = a.user_id
    """
    params = []
    if user_id is not None:
        sql += " WHERE a.user_id = ?"
        params.append(user_id)
    sql += " ORDER BY a.work_date DESC, a.id DESC LIMIT ?"
    params.append(limit)
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return rows


def get_employee_schedules(start_date: str = '', end_date: str = '', gate_name: str = ''):
    conn = get_connection()
    sql = """
        SELECT s.*, u.fullname, u.username, u.employee_code
        FROM employee_schedules s
        JOIN users u ON u.id = s.user_id
        WHERE 1=1
    """
    params = []
    if start_date:
        sql += " AND s.work_date >= ?"
        params.append(start_date)
    if end_date:
        sql += " AND s.work_date <= ?"
        params.append(end_date)
    if gate_name:
        sql += " AND LOWER(s.gate_name) = ?"
        params.append(gate_name.strip().lower())
    sql += " ORDER BY s.work_date ASC, s.id ASC"
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    return rows


def add_employee_schedule(user_id: int, work_date: str, shift_name: str, gate_name: str, note: str = ''):
    conn = get_connection()
    cur = conn.execute(
        """INSERT INTO employee_schedules (user_id, work_date, shift_name, gate_name, note)
           VALUES (?, ?, ?, ?, ?)""",
        (user_id, work_date, shift_name or 'Ca sáng', gate_name or 'Cổng chính', note or '')
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return new_id


def update_employee_schedule(schedule_id: int, user_id: int, work_date: str, shift_name: str, gate_name: str, note: str = ''):
    conn = get_connection()
    conn.execute(
        """UPDATE employee_schedules
           SET user_id = ?, work_date = ?, shift_name = ?, gate_name = ?, note = ?
           WHERE id = ?""",
        (user_id, work_date, shift_name or 'Ca sáng', gate_name or 'Cổng chính', note or '', schedule_id)
    )
    conn.commit()
    conn.close()


def delete_employee_schedule(schedule_id: int):
    conn = get_connection()
    conn.execute("DELETE FROM employee_schedules WHERE id = ?", (schedule_id,))
    conn.commit()
    conn.close()


def get_employee_paysheets(status_list=None, pay_branch: str = '', q: str = ''):
    conn = get_connection()
    sql = "SELECT * FROM employee_paysheets WHERE 1=1"
    params = []
    if status_list:
        placeholders = ','.join('?' for _ in status_list)
        sql += f" AND status IN ({placeholders})"
        params.extend(status_list)
    if pay_branch:
        sql += " AND LOWER(pay_branch) = ?"
        params.append(pay_branch.strip().lower())
    if q:
        like = f"%{q.strip().lower()}%"
        sql += " AND (LOWER(code) LIKE ? OR LOWER(name) LIKE ?)"
        params.extend([like, like])
    sql += " ORDER BY id DESC"
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    return rows


def create_employee_paysheet(name: str, pay_cycle: str, work_period: str, pay_branch: str,
                             total_salary: int, status: str = 'provisional',
                             note: str = '', created_by: str = ''):
    conn = get_connection()
    row = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 AS next_id FROM employee_paysheets").fetchone()
    code = f"BL{int(row['next_id']):06d}"
    cur = conn.execute(
        """INSERT INTO employee_paysheets
           (code, name, pay_cycle, work_period, pay_branch, total_salary, paid_amount, status, note, created_by)
           VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?)""",
        (code, name, pay_cycle or 'Hàng tháng', work_period, pay_branch or 'Cổng chính',
         int(total_salary or 0), status or 'provisional', note or '', created_by or '')
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return new_id, code


def update_employee_paysheet_status(paysheet_id: int, status: str, paid_amount: int = None):
    conn = get_connection()
    if paid_amount is not None:
        conn.execute(
            "UPDATE employee_paysheets SET status = ?, paid_amount = ? WHERE id = ?",
            (status, int(paid_amount), paysheet_id)
        )
    else:
        conn.execute("UPDATE employee_paysheets SET status = ? WHERE id = ?", (status, paysheet_id))
    conn.commit()
    conn.close()


# ----- Cài đặt riêng của từng người dùng -----
# Lưu trong bảng settings với khóa dạng "user:<id>:<key>".
# Nếu người dùng chưa chọn, dùng giá trị mặc định chung (khóa không có tiền tố).

def get_user_setting(user_id: int, key: str, default: str = None) -> str:
    fallback = get_setting(key, default)
    return get_setting(f"user:{user_id}:{key}", fallback)


def set_user_setting(user_id: int, key: str, value: str):
    set_setting(f"user:{user_id}:{key}", value)


# ============================================================
# BẢNG GIÁ XE (khung thời gian / loại xe / giá)
# ============================================================

TICKET_LABELS = {'turn': 'Lượt', 'month': 'Tháng'}


def seed_pricing():
    """Seed dữ liệu mẫu cho bảng giá nếu cả 3 bảng đang trống."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT (SELECT COUNT(*) FROM price_periods) + (SELECT COUNT(*) FROM vehicle_types) "
                "+ (SELECT COUNT(*) FROM prices) AS c")
    if cur.fetchone()['c'] == 0:
        periods = [('Đêm', 'time', '00:00', '04:59'), ('Tháng', 'day', '01', '30'),
                   ('Tối', 'time', '17:00', '23:59'), ('Chiều', 'time', '13:00', '16:59'),
                   ('Sáng', 'time', '05:00', '12:59')]
        types = [
            ('Xe máy điện', 15, 15, 20000, 100000),
            ('Xe đạp điện', 15, 15, 10000, 50000),
            ('Xe máy', 15, 15, 20000, 100000),
            ('Ô tô', 15, 15, 120000, 1200000),
        ]
        conn.executemany("INSERT INTO price_periods (name, kind, start_value, end_value) VALUES (?,?,?,?)", periods)
        conn.executemany(
            "INSERT INTO vehicle_types (name, free_minutes, grace_minutes, daily_cap, monthly_price) VALUES (?,?,?,?,?)",
            types
        )
        prices = [
            # Xe máy điện
            ('Xe máy điện', 'Sáng', 5000, 'turn'),
            ('Xe máy điện', 'Chiều', 5000, 'turn'),
            ('Xe máy điện', 'Tối', 5000, 'turn'),
            ('Xe máy điện', 'Đêm', 10000, 'turn'),
            ('Xe máy điện', 'Tháng', 100000, 'month'),
            # Xe đạp điện
            ('Xe đạp điện', 'Sáng', 2000, 'turn'),
            ('Xe đạp điện', 'Chiều', 2000, 'turn'),
            ('Xe đạp điện', 'Tối', 3000, 'turn'),
            ('Xe đạp điện', 'Đêm', 5000, 'turn'),
            ('Xe đạp điện', 'Tháng', 50000, 'month'),
            # Xe máy
            ('Xe máy', 'Sáng', 5000, 'turn'),
            ('Xe máy', 'Chiều', 5000, 'turn'),
            ('Xe máy', 'Tối', 5000, 'turn'),
            ('Xe máy', 'Đêm', 10000, 'turn'),
            ('Xe máy', 'Tháng', 100000, 'month'),
            # Ô tô
            ('Ô tô', 'Sáng', 25000, 'turn'),
            ('Ô tô', 'Chiều', 25000, 'turn'),
            ('Ô tô', 'Tối', 30000, 'turn'),
            ('Ô tô', 'Đêm', 50000, 'turn'),
            ('Ô tô', 'Tháng', 1200000, 'month'),
        ]
        for t, p, amt, tk in prices:
            conn.execute(
                "INSERT INTO prices (vehicle_type_id, period_id, amount, ticket_type) VALUES "
                "((SELECT id FROM vehicle_types WHERE name = ?), (SELECT id FROM price_periods WHERE name = ?), ?, ?)",
                (t, p, amt, tk))
        conn.commit()
    conn.close()


def _adapt_params(params):
    if isinstance(params, dict):
        return {k: (v.isoformat() if isinstance(v, (datetime, date)) else v) for k, v in params.items()}
    return tuple(v.isoformat() if isinstance(v, (datetime, date)) else v for v in params)


def _fetch(sql, params=()):
    conn = get_connection()
    rows = conn.execute(sql, _adapt_params(params)).fetchall()
    conn.close()
    return rows


def _exec(sql, params=()):
    conn = get_connection()
    cur = conn.execute(sql, _adapt_params(params))
    conn.commit()
    last = cur.lastrowid
    conn.close()
    return last


# ----- Khung thời gian -----

def get_periods():
    return _fetch("SELECT * FROM price_periods ORDER BY id")


def period_name_taken(name: str, exclude_id: int = None) -> bool:
    rows = _fetch("SELECT id FROM price_periods WHERE LOWER(name) = LOWER(?) AND id != ?",
                  (name, exclude_id or 0))
    return len(rows) > 0


def save_period(period_id, name, kind, start_value, end_value):
    if period_id:
        _exec("UPDATE price_periods SET name=?, kind=?, start_value=?, end_value=? WHERE id=?",
              (name, kind, start_value, end_value, period_id))
    else:
        _exec("INSERT INTO price_periods (name, kind, start_value, end_value) VALUES (?,?,?,?)",
              (name, kind, start_value, end_value))


def delete_period(period_id: int):
    _exec("DELETE FROM prices WHERE period_id = ?", (period_id,))
    _exec("DELETE FROM price_periods WHERE id = ?", (period_id,))


# ----- Loại xe -----

def get_vehicle_types():
    return _fetch("SELECT * FROM vehicle_types ORDER BY id")


def vehicle_type_name_taken(name: str, exclude_id: int = None) -> bool:
    rows = _fetch("SELECT id FROM vehicle_types WHERE LOWER(name) = LOWER(?) AND id != ?",
                  (name, exclude_id or 0))
    return len(rows) > 0


def save_vehicle_type(type_id, name, grace_minutes=0, daily_cap=0,
                      free_minutes=0, first_block_hours=0, first_block_amount=0,
                      next_hour_amount=0, monthly_price=None, wheel_group='2w'):
    wg = wheel_group if wheel_group in ('2w', '4w', 'other') else '2w'
    values = (name, grace_minutes, daily_cap, free_minutes, first_block_hours,
              first_block_amount, next_hour_amount, monthly_price, wg)
    if type_id:
        _exec("UPDATE vehicle_types SET name=?, grace_minutes=?, daily_cap=?, free_minutes=?, "
              "first_block_hours=?, first_block_amount=?, next_hour_amount=?, monthly_price=?, wheel_group=? WHERE id=?",
              values + (type_id,))
    else:
        _exec("INSERT INTO vehicle_types (name, grace_minutes, daily_cap, free_minutes, "
              "first_block_hours, first_block_amount, next_hour_amount, monthly_price, wheel_group) "
              "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", values)


def delete_vehicle_type(type_id: int):
    _exec("DELETE FROM prices WHERE vehicle_type_id = ?", (type_id,))
    _exec("DELETE FROM vehicle_types WHERE id = ?", (type_id,))


# ----- Giá (loại xe + thời gian) -----

def get_prices():
    return _fetch(
        "SELECT p.id, p.vehicle_type_id, p.period_id, p.amount, p.ticket_type, "
        "       v.name AS vehicle_name, t.name AS period_name, "
        "       t.start_value, t.end_value, t.kind "
        "FROM prices p "
        "JOIN vehicle_types v ON v.id = p.vehicle_type_id "
        "JOIN price_periods t ON t.id = p.period_id "
        "ORDER BY v.id, t.id")


def price_exists(vehicle_type_id: int, period_id: int, exclude_id: int = None) -> bool:
    rows = _fetch("SELECT id FROM prices WHERE vehicle_type_id=? AND period_id=? AND id != ?",
                  (vehicle_type_id, period_id, exclude_id or 0))
    return len(rows) > 0


def save_price(price_id, vehicle_type_id, period_id, amount, ticket_type):
    if price_id:
        _exec("UPDATE prices SET vehicle_type_id=?, period_id=?, amount=?, ticket_type=? WHERE id=?",
              (vehicle_type_id, period_id, amount, ticket_type, price_id))
    else:
        _exec("INSERT INTO prices (vehicle_type_id, period_id, amount, ticket_type) VALUES (?,?,?,?)",
              (vehicle_type_id, period_id, amount, ticket_type))


def delete_price(price_id: int):
    _exec("DELETE FROM prices WHERE id = ?", (price_id,))


def find_month_price(vehicle_type_id, on_date):
    """Giá vé THÁNG (1 tháng) của loại xe trong Bảng giá.
    Ưu tiên khung 'theo ngày' chứa ngày `on_date.day`; nếu không có thì lấy giá tháng đầu tiên của loại xe.
    Trả về dict {amount, period_name} hoặc None nếu bảng giá chưa có giá tháng cho loại xe."""
    if not vehicle_type_id:
        return None
    policy = _fetch('SELECT monthly_price FROM vehicle_types WHERE id=?', (vehicle_type_id,))
    if policy and policy[0]['monthly_price'] is not None:
        return {'amount': policy[0]['monthly_price'], 'period_name': 'Monthly'}
    rows = _fetch(
        "SELECT p.amount, t.name AS period_name, t.start_value, t.end_value "
        "FROM prices p JOIN price_periods t ON t.id = p.period_id "
        "WHERE p.vehicle_type_id = ? AND p.ticket_type = 'month' ORDER BY t.id", (vehicle_type_id,))
    if not rows:
        return None
    for r in rows:
        try:
            if int(r['start_value']) <= on_date.day <= int(r['end_value']):
                return {'amount': r['amount'], 'period_name': r['period_name']}
        except ValueError:
            pass
    return {'amount': rows[0]['amount'], 'period_name': rows[0]['period_name']}


# ----- Tra giá theo loại xe + khung thời gian -----

def _hhmm_to_minutes(value: str) -> int:
    h, m = value.split(':')
    return int(h) * 60 + int(m)


def _minute_in_range(minute: int, start: int, end: int) -> bool:
    """Khoảng [start, end] tính cả hai đầu; nếu start > end thì là khoảng qua nửa đêm (vd 22:00-03:00)."""
    if start <= end:
        return start <= minute <= end
    return minute >= start or minute <= end


def get_turn_prices(vehicle_type_id):
    """All time-window turn prices in the same priority order used at entry."""
    if not vehicle_type_id:
        return []
    return _fetch(
        "SELECT t.id AS period_id, p.amount, t.name AS period_name, "
        "t.start_value AS start, t.end_value AS end "
        "FROM prices p JOIN price_periods t ON t.id = p.period_id "
        "WHERE p.vehicle_type_id = ? AND p.ticket_type = 'turn' AND t.kind = 'time' "
        "ORDER BY t.id", (vehicle_type_id,))


def find_turn_price(vehicle_type_id: int, when: datetime):
    """Tìm giá vé LƯỢT của loại xe tại thời điểm `when` (so khớp theo phút, bỏ qua giây).
    Trả về dict {amount, period_name, start, end} hoặc None nếu chưa có giá phù hợp.
    Nếu nhiều khung chồng lên nhau thì lấy khung được tạo trước."""
    if not vehicle_type_id:
        return None
    policy = _fetch('SELECT first_block_hours, first_block_amount FROM vehicle_types WHERE id=?', (vehicle_type_id,))
    if policy and policy[0]['first_block_hours'] > 0:
        return {'amount': policy[0]['first_block_amount'], 'period_name': 'Block',
                'start': '00:00', 'end': '23:59'}
    minute = when.hour * 60 + when.minute
    rows = get_turn_prices(vehicle_type_id)
    for r in rows:
        if _minute_in_range(minute, _hhmm_to_minutes(r['start']), _hhmm_to_minutes(r['end'])):
            return {'amount': r['amount'], 'period_name': r['period_name'],
                    'start': r['start'], 'end': r['end']}
    return None
