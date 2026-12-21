"""Cảnh báo vận hành: xe lưu bãi quá lâu, bãi/khu gần đầy, biển số không khớp.

Dùng DB và thư mục ảnh tạm riêng của test_gate (không nạp OCR, không đụng dữ liệu thật).
"""
from datetime import datetime, timedelta
import unittest

import test_gate
import database
import parking_alerts


class OperationAlertTests(unittest.TestCase):
    setUpClass = classmethod(test_gate.GateTests.setUpClass.__func__)
    tearDownClass = classmethod(test_gate.GateTests.tearDownClass.__func__)
    setUp = test_gate.GateTests.setUp
    recognize = test_gate.GateTests.recognize
    confirm = test_gate.GateTests.confirm

    def _set_entry_time(self, plate, when):
        conn = database.get_connection()
        try:
            conn.execute("UPDATE parking_records SET entry_time=? WHERE plate_number=? AND status='IN'",
                         (when.isoformat(timespec='seconds'), plate))
            conn.commit()
        finally:
            conn.close()

    def _park(self, plate, slot):
        database.create_parking_entry(plate, 'x.jpg', slot, self.type_id, 'Xe kiểm thử')

    def alerts(self):
        response = self.client.get('/api/alerts')
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    # ---------- cấu hình ----------
    def test_settings_defaults_validation_and_admin_only(self):
        self.assertEqual(parking_alerts.get_alert_settings(),
                         {'long_stay_hours': 24, 'capacity_percent': 85, 'plate_mismatch_enabled': True})
        for bad in ({'long_stay_hours': 0}, {'long_stay_hours': 'abc'}, {'capacity_percent': 101},
                    {'capacity_percent': 49}):
            with self.subTest(bad=bad):
                response = self.client.post('/api/alerts/settings', json=bad)
                self.assertEqual(response.status_code, 400)
        response = self.client.post('/api/alerts/settings',
                                    json={'long_stay_hours': 6, 'capacity_percent': 90})
        self.assertEqual(response.get_json()['settings']['long_stay_hours'], 6)
        self.assertEqual(parking_alerts.get_alert_settings()['capacity_percent'], 90)
        with self.client.session_transaction() as session:
            session['role'] = 'manager'
        self.assertEqual(self.client.post('/api/alerts/settings', json={'long_stay_hours': 2}).status_code, 403)
        self.assertEqual(parking_alerts.get_alert_settings()['long_stay_hours'], 6)

    # ---------- xe lưu bãi quá lâu ----------
    def test_long_stay_threshold_and_severity(self):
        now = datetime.now()
        self._park('51F-11111', 'A01')
        self._park('51F-22222', 'A02')
        self._park('51F-33333', 'A03')
        self._set_entry_time('51F-11111', now - timedelta(hours=2))
        self._set_entry_time('51F-22222', now - timedelta(hours=30))
        self._set_entry_time('51F-33333', now - timedelta(hours=50))
        items = {a['plate']: a for a in parking_alerts.long_stay_alerts(24, now)}
        self.assertNotIn('51F-11111', items)
        self.assertEqual(items['51F-22222']['severity'], 'warning')
        self.assertEqual(items['51F-33333']['severity'], 'critical')
        self.assertEqual(items['51F-22222']['area'], 'A')
        self.assertEqual(parking_alerts.long_stay_alerts(24, now, allowed_areas={'B'}), [])
        data = self.alerts()
        self.assertEqual(data['counts']['long_stay'], 2)

    # ---------- bãi / khu gần đầy ----------
    def test_capacity_per_area_ignores_maintenance_slots(self):
        # Khu A có 6 ô: 1 bảo trì, 4 có xe -> 4/5 = 80% (< 85%)
        database.set_slot_maintenance('A06', True, 'Sửa vạch kẻ')
        for i, slot in enumerate(('A01', 'A02', 'A03', 'A04')):
            self._park(f'51F-4000{i}', slot)
        self.assertEqual(parking_alerts.capacity_alerts(85), [])
        self._park('51F-40009', 'A05')                    # 5/5 = 100% -> đầy
        alerts = {a['id']: a for a in parking_alerts.capacity_alerts(85)}
        self.assertEqual(alerts['capacity:area:A']['severity'], 'critical')
        self.assertEqual(alerts['capacity:area:A']['free'], 0)
        self.assertNotIn('capacity:lot', alerts)          # toàn bãi 5/17 còn thấp
        self.assertEqual(parking_alerts.capacity_alerts(85, allowed_areas={'B', 'C'}), [])

    def test_capacity_warning_at_threshold(self):
        for i, slot in enumerate(('B01', 'B02', 'B03', 'B04', 'B05')):
            self._park(f'51F-5000{i}', slot)              # 5/6 = 83.3%
        self.assertEqual(parking_alerts.capacity_alerts(85), [])
        alerts = {a['id']: a for a in parking_alerts.capacity_alerts(80)}
        self.assertEqual(alerts['capacity:area:B']['severity'], 'warning')
        self.assertEqual(alerts['capacity:area:B']['percent'], 83.3)

    # ---------- biển số không khớp ----------
    def test_detect_plate_issues_pure(self):
        kinds = lambda *a: [i[0] for i in parking_alerts.detect_plate_issues(*a)]
        self.assertEqual(kinds('51F-12345', '51F-12345'), [])
        self.assertEqual(kinds('51F-12345', '51F12345'), [])          # khác định dạng, cùng khóa
        self.assertEqual(kinds('51F-12345', '51F-1234'), ['plate_ocr_corrected'])
        self.assertEqual(kinds('51F-12345', 'AB'), [])                # OCR không đọc được -> không tính
        self.assertEqual(kinds('ABCD-1', None), ['plate_invalid_format'])
        self.assertEqual(kinds('51F-12346', None, '51F-12345'), ['plate_near_registered'])

    def test_gate_logs_ocr_correction_and_staff_can_acknowledge(self):
        _, token = self.recognize('/entry', plate='51F-12345')
        response = self.confirm('/entry', token, plate='51F-12346')   # nhân viên sửa tay
        self.assertEqual(response.status_code, 302)
        events = parking_alerts.get_plate_events('open')
        self.assertEqual([e['kind'] for e in events], ['plate_ocr_corrected'])
        self.assertEqual(events[0]['detected_plate'], '51F-12345')
        self.assertEqual(events[0]['plate'], '51F-12346')
        self.assertEqual(events[0]['direction'], 'entry')
        self.assertIsNotNone(events[0]['record_id'])
        self.assertEqual(self.alerts()['counts']['plate_mismatch'], 1)

        with self.client.session_transaction() as session:
            session['role'] = 'manager'
        response = self.client.post(f"/api/alerts/{events[0]['event_id']}/ack", json={'note': 'Đã kiểm tra'})
        self.assertEqual(response.get_json(), {'ok': True})
        self.assertEqual(parking_alerts.get_plate_events('open'), [])
        done = parking_alerts.get_plate_events('acknowledged')[0]
        self.assertEqual((done['acknowledged_by'], done['ack_note']), ('admin', 'Đã kiểm tra'))
        again = self.client.post(f"/api/alerts/{events[0]['event_id']}/ack", json={})
        self.assertEqual(again.status_code, 400)

    def test_matching_plate_creates_no_event_and_exit_is_checked(self):
        _, token = self.recognize('/entry', plate='51F-12345')
        self.confirm('/entry', token)
        self.assertEqual(parking_alerts.get_plate_events('all'), [])
        _, token = self.recognize('/exit', plate='51F-12845')        # OCR ra đọc lệch
        self.confirm('/exit', token, plate='51F-12345')
        events = parking_alerts.get_plate_events('open')
        self.assertEqual([(e['kind'], e['direction']) for e in events], [('plate_ocr_corrected', 'exit')])

    def test_disabled_plate_alerts_are_not_logged(self):
        parking_alerts.save_alert_settings(plate_mismatch_enabled=False)
        _, token = self.recognize('/entry', plate='51F-12345')
        self.confirm('/entry', token, plate='51F-12346')
        self.assertEqual(parking_alerts.get_plate_events('all'), [])

    def test_slot_record_mismatch_is_detected_live(self):
        self._park('51F-77777', 'C01')
        self.assertEqual(parking_alerts.slot_record_mismatch_alerts(), [])
        conn = database.get_connection()
        try:
            conn.execute("UPDATE parking_slots SET plate_number='99A-99999' WHERE slot_name='C01'")
            conn.execute("UPDATE parking_slots SET status='occupied', plate_number='30A-1234' WHERE slot_name='C02'")
            conn.commit()
        finally:
            conn.close()
        alerts = {a['slot']: a for a in parking_alerts.slot_record_mismatch_alerts()}
        self.assertEqual(set(alerts), {'C01', 'C02'})
        self.assertTrue(all(a['severity'] == 'critical' for a in alerts.values()))

    def test_api_requires_staff(self):
        with self.client.session_transaction() as session:
            session['role'] = 'user'
        self.assertEqual(self.client.get('/api/alerts').status_code, 302)

    def test_acknowledge_rejects_invalid_alert_ids_and_collect_sorts_by_urgency(self):
        for bad_id in (True, False, 0, -5, 'abc', None):
            with self.assertRaises(ValueError):
                parking_alerts.acknowledge_alert(bad_id, 'admin')

        now = datetime(2026, 12, 11, 18, 0, 0)
        self._park('30A-11111', 'A01')
        self._set_entry_time('30A-11111', now - timedelta(hours=26))
        self._park('30A-22222', 'A02')
        self._set_entry_time('30A-22222', now - timedelta(hours=35))
        data = parking_alerts.collect_alerts(now=now)
        long_stays = [a for a in data['alerts'] if a['type'] == 'long_stay']
        self.assertEqual([a['plate'] for a in long_stays], ['30A-22222', '30A-11111'])


if __name__ == '__main__':
    unittest.main()
