"""
parking_alerts.py
Cảnh báo vận hành cho bãi đỗ xe:

 1. long_stay      — xe đang gửi (status='IN') quá N giờ (mặc định 24 giờ).
 2. capacity       — toàn bãi hoặc từng khu có tỷ lệ lấp đầy ≥ ngưỡng (mặc định 85%).
                     Tỷ lệ = ô có xe / ô sử dụng được (tổng ô − ô bảo trì).
 3. plate_mismatch — biển số không khớp:
      * plate_ocr_corrected   : biển OCR đọc được khác biển nhân viên xác nhận (đã sửa tay).
      * plate_invalid_format  : biển đã xác nhận không đúng định dạng biển số Việt Nam.
      * plate_near_registered : biển xe vào chưa đăng ký nhưng lệch đúng 1 ký tự với 1 xe đã đăng ký.
      * slot_record_mismatch  : dữ liệu ô đỗ và lượt gửi đang mở không khớp (tính trực tiếp).

Loại 1, 2 và slot_record_mismatch được tính trực tiếp nên tự hết khi tình trạng được xử lý.
Các sự kiện biển số tại cổng được lưu ở bảng operation_alerts và cần nhân viên "Đã xem/xử lý".
"""

import os
from datetime import datetime, timedelta

import database
from plate_utils import plate_key, is_valid_plate_format

# ------------------------------------------------------------------
# Cấu hình
# ------------------------------------------------------------------
SETTING_LONG_STAY_HOURS = 'alert_long_stay_hours'
SETTING_CAPACITY_PERCENT = 'alert_capacity_percent'
SETTING_PLATE_MISMATCH = 'alert_plate_mismatch_enabled'

DEFAULT_LONG_STAY_HOURS = 24
DEFAULT_CAPACITY_PERCENT = 85
LONG_STAY_HOURS_RANGE = (1, 720)        # 1 giờ .. 30 ngày
CAPACITY_PERCENT_RANGE = (50, 100)

PLATE_KINDS = {
    'plate_ocr_corrected': 'Biển số đã sửa tay khác kết quả nhận diện',
    'plate_invalid_format': 'Biển số không đúng định dạng',
    'plate_near_registered': 'Biển số gần giống xe đã đăng ký',
}
SEVERITY_ORDER = {'critical': 0, 'warning': 1, 'info': 2}
OCR_SIDECAR_SUFFIX = '_ann.ocr'         # bắt đầu bằng "<token>_ann" -> drop_tmp/cleanup_tmp tự dọn
MAX_NOTE_LEN = 500


def _clamp_int(value, default, lo, hi):
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return number if lo <= number <= hi else default


def get_alert_settings():
    return {
        'long_stay_hours': _clamp_int(database.get_setting(SETTING_LONG_STAY_HOURS),
                                      DEFAULT_LONG_STAY_HOURS, *LONG_STAY_HOURS_RANGE),
        'capacity_percent': _clamp_int(database.get_setting(SETTING_CAPACITY_PERCENT),
                                       DEFAULT_CAPACITY_PERCENT, *CAPACITY_PERCENT_RANGE),
        'plate_mismatch_enabled': database.get_setting(SETTING_PLATE_MISMATCH, '1') != '0',
    }


def save_alert_settings(long_stay_hours=None, capacity_percent=None, plate_mismatch_enabled=None):
    """Kiểm tra và lưu cấu hình. Tham số None = giữ nguyên. Sai giá trị -> ValueError."""
    updates = {}
    if long_stay_hours is not None:
        lo, hi = LONG_STAY_HOURS_RANGE
        value = _clamp_int(long_stay_hours, None, lo, hi)
        if value is None:
            raise ValueError(f'Số giờ lưu bãi phải là số nguyên từ {lo} đến {hi}.')
        updates[SETTING_LONG_STAY_HOURS] = str(value)
    if capacity_percent is not None:
        lo, hi = CAPACITY_PERCENT_RANGE
        value = _clamp_int(capacity_percent, None, lo, hi)
        if value is None:
            raise ValueError(f'Ngưỡng gần đầy phải là số nguyên từ {lo} đến {hi} (%).')
        updates[SETTING_CAPACITY_PERCENT] = str(value)
    if plate_mismatch_enabled is not None:
        if isinstance(plate_mismatch_enabled, str):
            enabled = plate_mismatch_enabled.strip().lower() in ('1', 'true', 'on', 'yes')
        else:
            enabled = bool(plate_mismatch_enabled)
        updates[SETTING_PLATE_MISMATCH] = '1' if enabled else '0'
    if updates:
        conn = database.get_connection()
        try:
            conn.execute('BEGIN IMMEDIATE')
            conn.executemany('INSERT INTO settings(key, value) VALUES (?, ?) '
                             'ON CONFLICT(key) DO UPDATE SET value = excluded.value',
                             list(updates.items()))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    return get_alert_settings()


# ------------------------------------------------------------------
# Ghi nhớ kết quả OCR theo token ảnh tạm (để so với biển số xác nhận)
# ------------------------------------------------------------------
def save_ocr_reading(tmp_dir, token, plate):
    if not token:
        return
    try:
        with open(os.path.join(tmp_dir, token + OCR_SIDECAR_SUFFIX), 'w', encoding='utf-8') as fh:
            fh.write((plate or '')[:32])
    except OSError:
        pass


def read_ocr_reading(tmp_dir, token):
    if not token:
        return None
    try:
        with open(os.path.join(tmp_dir, token + OCR_SIDECAR_SUFFIX), 'r', encoding='utf-8') as fh:
            return fh.read().strip() or None
    except OSError:
        return None


# ------------------------------------------------------------------
# Sự kiện biển số không khớp (lưu bảng)
# ------------------------------------------------------------------
def detect_plate_issues(confirmed_plate, detected_plate=None, near_registered_plate=None):
    """Trả về danh sách (kind, severity, detected, expected, message) — hàm thuần, không ghi DB."""
    issues = []
    confirmed_key = plate_key(confirmed_plate)
    detected_key = plate_key(detected_plate)
    if len(detected_key) >= 4 and detected_key != confirmed_key:
        issues.append(('plate_ocr_corrected', 'warning', detected_plate, None,
                       f'Nhận diện đọc "{detected_plate}" nhưng nhân viên xác nhận "{confirmed_plate}".'))
    if confirmed_plate and not is_valid_plate_format(confirmed_plate):
        issues.append(('plate_invalid_format', 'warning', detected_plate, None,
                       f'Biển số "{confirmed_plate}" không đúng định dạng biển số Việt Nam.'))
    if near_registered_plate and plate_key(near_registered_plate) != confirmed_key:
        issues.append(('plate_near_registered', 'warning', detected_plate, near_registered_plate,
                       f'Biển "{confirmed_plate}" chưa đăng ký nhưng chỉ lệch 1 ký tự với xe đã đăng ký '
                       f'"{near_registered_plate}".'))
    return issues


def record_plate_issues(direction, confirmed_plate, record_id=None, detected_plate=None,
                        near_registered_plate=None, gate_name=None, actor=None, now=None):
    """Lưu các sự kiện biển số không khớp của một lượt vào/ra. Trả về số sự kiện đã lưu."""
    if not get_alert_settings()['plate_mismatch_enabled']:
        return 0
    issues = detect_plate_issues(confirmed_plate, detected_plate, near_registered_plate)
    if not issues:
        return 0
    stamp = (now or datetime.now()).isoformat(timespec='seconds')
    conn = database.get_connection()
    try:
        conn.execute('BEGIN IMMEDIATE')
        conn.executemany(
            'INSERT INTO operation_alerts (kind, severity, direction, record_id, plate_number, detected_plate, '
            'expected_plate, gate_name, message, status, created_at, created_by) '
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)",
            [(kind, severity, direction if direction in ('entry', 'exit') else None, record_id,
              confirmed_plate, detected, expected, gate_name or None, message, stamp, actor or None)
             for kind, severity, detected, expected, message in issues])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return len(issues)


def acknowledge_alert(alert_id, actor, note='', now=None):
    """Đánh dấu đã xem/xử lý sự kiện biển số. ValueError nếu không tồn tại hoặc đã xử lý."""
    if isinstance(alert_id, bool):
        raise ValueError('Mã cảnh báo không hợp lệ.')
    try:
        alert_id = int(alert_id)
        if alert_id <= 0:
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError('Mã cảnh báo không hợp lệ.') from None
    note = (note or '').strip()
    if len(note) > MAX_NOTE_LEN:
        raise ValueError(f'Ghi chú xử lý tối đa {MAX_NOTE_LEN} ký tự.')
    stamp = (now or datetime.now()).isoformat(timespec='seconds')
    conn = database.get_connection()
    try:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT status FROM operation_alerts WHERE id = ?', (alert_id,)).fetchone()
        if row is None:
            raise ValueError('Không tìm thấy cảnh báo.')
        if row['status'] != 'open':
            raise ValueError('Cảnh báo đã được xử lý trước đó.')
        conn.execute("UPDATE operation_alerts SET status = 'acknowledged', acknowledged_at = ?, "
                     'acknowledged_by = ?, ack_note = ? WHERE id = ?',
                     (stamp, actor or None, note or None, alert_id))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_plate_events(status='open', limit=50, gate_names=None):
    """Danh sách sự kiện biển số (status: open | acknowledged | all). gate_names=None = mọi cổng."""
    limit = _clamp_int(limit, 50, 1, 500)
    sql = 'SELECT * FROM operation_alerts'
    where, params = [], []
    if status in ('open', 'acknowledged'):
        where.append('status = ?')
        params.append(status)
    if gate_names is not None:
        names = list(gate_names)
        if not names:
            return []
        where.append('(gate_name IS NULL OR gate_name IN (%s))' % ','.join('?' * len(names)))
        params.extend(names)
    if where:
        sql += ' WHERE ' + ' AND '.join(where)
    sql += ' ORDER BY created_at DESC, id DESC LIMIT ?'
    params.append(limit)
    return [_plate_event_dict(row) for row in _read(sql, params)]


def _plate_event_dict(row):
    row = dict(row)
    return {
        'id': f"plate:{row['id']}",
        'event_id': row['id'],
        'type': 'plate_mismatch',
        'kind': row['kind'],
        'severity': row['severity'],
        'title': PLATE_KINDS.get(row['kind'], 'Biển số không khớp'),
        'message': row['message'],
        'plate': row['plate_number'],
        'detected_plate': row['detected_plate'],
        'expected_plate': row['expected_plate'],
        'direction': row['direction'],
        'record_id': row['record_id'],
        'gate': row['gate_name'],
        'since': row['created_at'],
        'status': row['status'],
        'acknowledged_at': row['acknowledged_at'],
        'acknowledged_by': row['acknowledged_by'],
        'ack_note': row['ack_note'],
        'acknowledgeable': row['status'] == 'open',
    }


# ------------------------------------------------------------------
# Cảnh báo tính trực tiếp
# ------------------------------------------------------------------
def _read(sql, params=()):
    conn = database.get_connection()
    try:
        conn.execute('PRAGMA query_only = ON')
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def _format_hours(hours):
    days, rem = divmod(int(hours), 24)
    return f'{days} ngày {rem} giờ' if days else f'{rem} giờ'


def long_stay_alerts(threshold_hours, now=None, allowed_areas=None):
    now = now or datetime.now()
    cutoff = (now - timedelta(hours=threshold_hours)).isoformat(timespec='seconds')
    rows = _read(
        "SELECT r.id, r.plate_number, r.entry_time, r.slot_name, r.vehicle_type_name, r.entry_gate, s.area "
        "FROM parking_records r LEFT JOIN parking_slots s ON s.slot_name = r.slot_name "
        "WHERE r.status = 'IN' AND r.entry_time <= ? ORDER BY r.entry_time", (cutoff,))
    alerts = []
    for row in rows:
        if allowed_areas is not None and row['area'] not in allowed_areas:
            continue
        try:
            entered = datetime.fromisoformat(row['entry_time'])
        except (TypeError, ValueError):
            continue
        hours = (now - entered).total_seconds() / 3600
        alerts.append({
            'id': f"long_stay:{row['id']}",
            'type': 'long_stay',
            'severity': 'critical' if hours >= 2 * threshold_hours else 'warning',
            'title': 'Xe lưu bãi quá lâu',
            'message': (f"Xe {row['plate_number']} đã gửi {_format_hours(hours)} "
                        f"(ngưỡng {threshold_hours} giờ) tại ô {row['slot_name'] or '?'}."),
            'plate': row['plate_number'],
            'record_id': row['id'],
            'slot': row['slot_name'],
            'area': row['area'],
            'gate': row['entry_gate'],
            'vehicle_type': row['vehicle_type_name'],
            'since': row['entry_time'],
            'duration_hours': round(hours, 1),
            'acknowledgeable': False,
        })
    return alerts


def _capacity_alert(alert_id, label, area, stats, threshold):
    usable = stats['total'] - stats['maintenance']
    if usable <= 0:
        return None
    percent = round(stats['occupied'] / usable * 100, 1)
    if percent < threshold:
        return None
    free = max(usable - stats['occupied'], 0)
    return {
        'id': alert_id,
        'type': 'capacity',
        'severity': 'critical' if free == 0 else 'warning',
        'title': f'{label} đã đầy' if free == 0 else f'{label} gần đầy',
        'message': (f"{label}: {stats['occupied']}/{usable} ô có xe ({percent}%), "
                    f"còn {free} ô trống (ngưỡng {threshold}%)."),
        'area': area,
        'occupied': stats['occupied'],
        'usable': usable,
        'free': free,
        'maintenance': stats['maintenance'],
        'percent': percent,
        'threshold': threshold,
        'acknowledgeable': False,
    }


def capacity_alerts(threshold_percent, allowed_areas=None):
    stats = database.area_stats()
    if allowed_areas is not None:
        stats = {name: data for name, data in stats.items() if name in allowed_areas}
    alerts = []
    total = {'total': 0, 'occupied': 0, 'maintenance': 0}
    for name, data in stats.items():
        for key in total:
            total[key] += data.get(key, 0)
        alert = _capacity_alert(f'capacity:area:{name}', f'Khu {name}', name, data, threshold_percent)
        if alert:
            alerts.append(alert)
    if len(stats) > 1:
        lot = _capacity_alert('capacity:lot', 'Toàn bãi', None, total, threshold_percent)
        if lot:
            alerts.insert(0, lot)
    return alerts


def slot_record_mismatch_alerts(allowed_areas=None):
    """Ô đang 'occupied' nhưng không có lượt gửi mở / lượt gửi mở trỏ tới ô trống / biển số khác nhau."""
    rows = _read(
        "SELECT s.slot_name, s.area, s.status AS slot_status, s.plate_number AS slot_plate, "
        "r.id AS record_id, r.plate_number AS record_plate "
        "FROM parking_slots s LEFT JOIN parking_records r ON r.slot_name = s.slot_name AND r.status = 'IN' "
        "WHERE s.status = 'occupied' OR r.id IS NOT NULL ORDER BY s.slot_name")
    by_slot = {}
    for row in rows:
        by_slot.setdefault(row['slot_name'], []).append(row)
    alerts = []
    for slot_name, items in by_slot.items():
        first = items[0]
        if allowed_areas is not None and first['area'] not in allowed_areas:
            continue
        records = [r for r in items if r['record_id'] is not None]
        if first['slot_status'] != 'occupied':
            reason = f"có lượt gửi mở ({records[0]['record_plate']}) nhưng ô không ở trạng thái có xe"
        elif not records:
            reason = f"ô ghi có xe {first['slot_plate'] or '?'} nhưng không có lượt gửi đang mở"
        elif len(records) > 1:
            reason = f'có {len(records)} lượt gửi đang mở cùng trỏ vào ô'
        elif plate_key(records[0]['record_plate']) != plate_key(first['slot_plate']):
            reason = (f"ô ghi biển {first['slot_plate'] or '?'} nhưng lượt gửi là "
                      f"{records[0]['record_plate']}")
        else:
            continue
        alerts.append({
            'id': f'slot_mismatch:{slot_name}',
            'type': 'plate_mismatch',
            'kind': 'slot_record_mismatch',
            'severity': 'critical',
            'title': 'Biển số ô đỗ không khớp lượt gửi',
            'message': f'Ô {slot_name}: {reason}.',
            'slot': slot_name,
            'area': first['area'],
            'plate': first['slot_plate'] or (records[0]['record_plate'] if records else None),
            'record_id': records[0]['record_id'] if records else None,
            'acknowledgeable': False,
        })
    return alerts


def _alert_sort_key(alert):
    severity_rank = SEVERITY_ORDER.get(alert.get('severity'), 9)
    alert_type = alert.get('type') or ''
    if alert_type == 'capacity':
        tie = (0, -float(alert.get('percent') or 0.0), alert.get('id') or '')
    elif alert_type == 'long_stay':
        tie = (1, -float(alert.get('duration_hours') or 0.0), alert.get('id') or '')
    else:
        since = alert.get('since') or ''
        tie = (2, 0.0, '' if not since else since)
    return (severity_rank, alert_type, tie[0], tie[1], tie[2])


def collect_alerts(now=None, allowed_areas=None, allowed_gates=None, plate_limit=50):
    """Tổng hợp mọi cảnh báo đang mở.
    allowed_areas / allowed_gates: tập tên khu / cổng thuộc phạm vi người xem (None = toàn bộ)."""
    now = now or datetime.now()
    settings = get_alert_settings()
    alerts = []
    alerts += capacity_alerts(settings['capacity_percent'], allowed_areas)
    alerts += long_stay_alerts(settings['long_stay_hours'], now, allowed_areas)
    if settings['plate_mismatch_enabled']:
        alerts += slot_record_mismatch_alerts(allowed_areas)
        alerts += get_plate_events('open', plate_limit, allowed_gates)
    alerts.sort(key=_alert_sort_key)
    counts = {'total': len(alerts), 'critical': 0, 'warning': 0, 'info': 0,
              'long_stay': 0, 'capacity': 0, 'plate_mismatch': 0}
    for alert in alerts:
        counts[alert['severity']] = counts.get(alert['severity'], 0) + 1
        counts[alert['type']] = counts.get(alert['type'], 0) + 1
    return {
        'generated_at': now.isoformat(timespec='seconds'),
        'settings': settings,
        'counts': counts,
        'alerts': alerts,
    }
