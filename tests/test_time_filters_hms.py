"""Kiểm tra lọc thời gian thống nhất (giống Hóa đơn) và độ chính xác theo giờ/phút/giây trên Hóa đơn, Lịch sử và Báo cáo."""
from datetime import date, datetime
import unittest

import test_gate
import database
from invoice_periods import datetime_input, period_bounds


class TimeFilterSecondPrecisionTests(unittest.TestCase):
    setUpClass = classmethod(test_gate.GateTests.setUpClass.__func__)
    tearDownClass = classmethod(test_gate.GateTests.tearDownClass.__func__)
    setUp = test_gate.GateTests.setUp

    def _insert(self, plate, entry_time, exit_time=None, status='IN', fee=None):
        conn = database.get_connection()
        try:
            conn.execute(
                "INSERT INTO parking_records (plate_number, entry_time, exit_time, entry_gate, exit_gate, status, fee, payment_method) "
                "VALUES (?, ?, ?, 'Cổng chính', ?, ?, ?, 'cash')",
                (plate, entry_time, exit_time, 'Cổng chính' if exit_time else None, status, fee)
            )
            conn.commit()
        finally:
            conn.close()

    def test_period_bounds_and_datetime_input_support_seconds(self):
        start, end = period_bounds('custom', date(2026, 11, 27), '2026-11-27T08:15:30', '2026-11-27T08:15:45')
        self.assertEqual(start, datetime(2026, 11, 27, 8, 15, 30))
        self.assertEqual(end, datetime(2026, 11, 27, 8, 15, 46))
        self.assertEqual(datetime_input('2026-11-27', end=True, include_seconds=True), '2026-11-27T23:59:59')
        self.assertEqual(datetime_input('2026-11-27T08:15:30', include_seconds=True), '2026-11-27T08:15:30')

    def test_invoices_history_and_statistics_filter_by_second(self):
        d = date.today().isoformat()
        self._insert('51F-00010', f'{d}T08:15:10', f'{d}T09:00:10', status='OUT', fee=10000)
        self._insert('51F-00020', f'{d}T08:15:20', f'{d}T09:00:20', status='OUT', fee=20000)
        self._insert('51F-00030', f'{d}T08:15:30', f'{d}T09:00:30', status='OUT', fee=30000)

        # 1. Hóa đơn: lọc theo thời gian ra bãi [09:00:15, 09:00:25] -> chỉ khớp 51F-00020
        inv = self.client.get(f'/invoices?range=custom&from={d}T09:00:15&to={d}T09:00:25')
        self.assertEqual(inv.status_code, 200)
        self.assertIn('51F-00020', inv.text)
        self.assertNotIn('51F-00010', inv.text)
        self.assertNotIn('51F-00030', inv.text)
        self.assertIn('step="1"', inv.text)

        # 2. Lịch sử: lọc theo thời gian vào [08:15:15, 08:15:25] -> chỉ khớp 51F-00020
        hist = self.client.get(f'/history?range=custom&from={d}T08:15:15&to={d}T08:15:25&time_field=entry')
        self.assertEqual(hist.status_code, 200)
        self.assertIn('51F-00020', hist.text)
        self.assertNotIn('51F-00010', hist.text)
        self.assertNotIn('51F-00030', hist.text)
        self.assertIn('data-kv-time-filter', hist.text)
        self.assertIn('step="1"', hist.text)

        # 3. Báo cáo: lọc theo [09:00:15, 09:00:25] -> chỉ tính 1 lượt ra và 20.000 đ
        stat = self.client.get(f'/statistics?view=report&range=custom&from={d}T09:00:15&to={d}T09:00:25')
        self.assertEqual(stat.status_code, 200)
        self.assertIn('51F-00020', stat.text)
        self.assertNotIn('51F-00010', stat.text)
        self.assertNotIn('51F-00030', stat.text)
        self.assertIn('20.000 ₫', stat.text)
        self.assertIn('data-kv-time-filter', stat.text)

        # 4. Báo cáo preset giống Hóa đơn (VD: lunar_month, week, all)
        stat_preset = self.client.get('/statistics?range=week')
        self.assertEqual(stat_preset.status_code, 200)
        self.assertIn('Tuần này', stat_preset.text)

    def test_hms_time_from_to_combined_with_preset_on_all_three_pages(self):
        d = date.today().isoformat()
        self._insert('51F-11110', f'{d}T08:15:10', f'{d}T09:00:10', status='OUT', fee=10000)
        self._insert('51F-22220', f'{d}T08:15:20', f'{d}T09:00:20', status='OUT', fee=20000)
        self._insert('51F-33330', f'{d}T08:15:30', f'{d}T09:00:30', status='OUT', fee=30000)

        inv = self.client.get('/invoices?range=today&time_from=09:00:15&time_to=09:00:25')
        self.assertEqual(inv.status_code, 200)
        self.assertIn('51F-22220', inv.text)
        self.assertNotIn('51F-11110', inv.text)
        self.assertNotIn('51F-33330', inv.text)
        self.assertIn('Theo giờ / phút / giây', inv.text)

        hist = self.client.get('/history?range=today&time_from=08:15:15&time_to=08:15:25&time_field=entry')
        self.assertEqual(hist.status_code, 200)
        self.assertIn('51F-22220', hist.text)
        self.assertNotIn('51F-11110', hist.text)
        self.assertNotIn('51F-33330', hist.text)
        self.assertIn('Theo giờ / phút / giây', hist.text)

        stat = self.client.get('/statistics?view=report&range=today&time_from=09:00:15&time_to=09:00:25')
        self.assertEqual(stat.status_code, 200)
        self.assertIn('51F-22220', stat.text)
        self.assertNotIn('51F-11110', stat.text)
        self.assertNotIn('51F-33330', stat.text)
        self.assertIn('20.000 ₫', stat.text)
        self.assertIn('Theo giờ / phút / giây', stat.text)


if __name__ == '__main__':
    unittest.main()
