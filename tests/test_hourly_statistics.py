"""Kiểm tra thống kê lượt xe vào / ra theo từng giờ (00:00 - 23:00) thật từ SQLite.

Chạy: python -m unittest discover -s tests -p "test_hourly_statistics.py" -v
"""
from datetime import datetime, date
import unittest

import test_gate
import database
import export_stats


class HourlyStatisticsTests(unittest.TestCase):
    setUpClass = classmethod(test_gate.GateTests.setUpClass.__func__)
    tearDownClass = classmethod(test_gate.GateTests.tearDownClass.__func__)
    setUp = test_gate.GateTests.setUp

    def _insert_record(self, plate, entry_time, exit_time=None, entry_gate='Cổng chính', exit_gate=None, status='IN'):
        conn = database.get_connection()
        try:
            conn.execute(
                "INSERT INTO parking_records (plate_number, entry_time, exit_time, entry_gate, exit_gate, status) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (plate, entry_time, exit_time, entry_gate, exit_gate, status)
            )
            conn.commit()
        finally:
            conn.close()

    def test_empty_database_returns_24_hours_with_zeros(self):
        traffic = database.get_hourly_traffic('2026-11-27', '2026-11-27')
        self.assertEqual(len(traffic), 24)
        for h in range(24):
            self.assertEqual(traffic[h]['hour'], h)
            self.assertEqual(traffic[h]['label'], f'{h:02d}:00')
            self.assertEqual(traffic[h]['time_range'], f'{h:02d}:00 - {h:02d}:59')
            self.assertEqual(traffic[h]['entries'], 0)
            self.assertEqual(traffic[h]['exits'], 0)
            self.assertEqual(traffic[h]['total'], 0)

    def test_real_sqlite_hourly_counts_and_totals(self):
        d = '2026-11-27'
        # 2 xe vào lúc 08:15 và 08:45
        self._insert_record('51F-08001', f'{d}T08:15:00', entry_gate='Cổng chính')
        self._insert_record('51F-08002', f'{d}T08:45:00', entry_gate='Cổng chính')
        # 1 xe vào lúc 14:30, ra lúc 17:20
        self._insert_record('51F-14001', f'{d}T14:30:00', f'{d}T17:20:00',
                            entry_gate='Cổng chính', exit_gate='Cổng chính', status='OUT')
        # 1 xe vào ngày khác (2026-11-26)
        self._insert_record('51F-99999', '2026-11-26T08:30:00', entry_gate='Cổng chính')

        traffic = database.get_hourly_traffic(d, d)
        self.assertEqual(traffic[8]['entries'], 2)
        self.assertEqual(traffic[8]['exits'], 0)
        self.assertEqual(traffic[8]['total'], 2)

        self.assertEqual(traffic[14]['entries'], 1)
        self.assertEqual(traffic[14]['exits'], 0)
        self.assertEqual(traffic[14]['total'], 1)

        self.assertEqual(traffic[17]['entries'], 0)
        self.assertEqual(traffic[17]['exits'], 1)
        self.assertEqual(traffic[17]['total'], 1)

        total_entries = sum(h['entries'] for h in traffic)
        total_exits = sum(h['exits'] for h in traffic)
        self.assertEqual(total_entries, 3)
        self.assertEqual(total_exits, 1)

    def test_hourly_traffic_filter_by_gate(self):
        d = '2026-11-27'
        self._insert_record('51F-A1', f'{d}T09:00:00', entry_gate='Cổng A')
        self._insert_record('51F-B1', f'{d}T09:30:00', entry_gate='Cổng B')
        self._insert_record('51F-B2', f'{d}T09:40:00', f'{d}T10:15:00',
                            entry_gate='Cổng B', exit_gate='Cổng B', status='OUT')

        all_traffic = database.get_hourly_traffic(d, d)
        self.assertEqual(all_traffic[9]['entries'], 3)
        self.assertEqual(all_traffic[10]['exits'], 1)

        gate_a_traffic = database.get_hourly_traffic(d, d, gate_names=['Cổng A'])
        self.assertEqual(gate_a_traffic[9]['entries'], 1)
        self.assertEqual(gate_a_traffic[10]['exits'], 0)

        gate_b_traffic = database.get_hourly_traffic(d, d, gate_names=['Cổng B'])
        self.assertEqual(gate_b_traffic[9]['entries'], 2)
        self.assertEqual(gate_b_traffic[10]['exits'], 1)

    def test_get_statistics_includes_hourly_traffic(self):
        d = '2026-11-27'
        self._insert_record('51F-01', f'{d}T11:00:00', entry_gate='Cổng chính')
        stats = database.get_statistics(d, d)
        self.assertIn('hourly_traffic', stats)
        self.assertEqual(len(stats['hourly_traffic']), 24)
        self.assertEqual(stats['hourly_traffic'][11]['entries'], 1)

    def test_dashboard_api_returns_hourly_traffic(self):
        response = self.client.get('/api/dashboard?range=today')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertIn('hourly_traffic', data)
        self.assertEqual(len(data['hourly_traffic']), 24)

    def test_statistics_hourly_api(self):
        d = date.today().isoformat()
        self._insert_record('51F-15', f'{d}T15:20:00', entry_gate='Cổng chính')
        response = self.client.get('/api/statistics/hourly?range=today')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data['ok'])
        self.assertIn('hourly', data)
        self.assertEqual(len(data['hourly']), 24)
        self.assertEqual(data['hourly'][15]['entries'], 1)
        self.assertEqual(data['totals']['entries'], 1)

    def test_export_excel_contains_hourly_sheet(self):
        import openpyxl
        d = '2026-11-27'
        self._insert_record('51F-07', f'{d}T07:10:00', f'{d}T08:15:00',
                            entry_gate='Cổng chính', exit_gate='Cổng chính', status='OUT')
        stats = database.get_statistics(d, d)
        area_stats = database.area_stats()
        records = database.get_records_between(d, d)
        hourly = database.get_hourly_traffic(d, d)

        payload = export_stats.make_payload(
            stats, area_stats, records, 'ngày 27/11/2026', d, d, 'Admin', hourly_traffic=hourly
        )
        self.assertIn('hourly_traffic', payload)
        buf, mime, ext = export_stats.build('xlsx', payload)
        self.assertEqual(ext, 'xlsx')

        wb = openpyxl.load_workbook(buf)
        self.assertIn('Lưu lượng theo giờ', wb.sheetnames)
        ws = wb['Lưu lượng theo giờ']
        # Row 5 là header, Row 6..29 là 24 giờ (h=0..23)
        # Giờ 7 là row 6 + 7 = 13 (07:00 - 07:59): 1 xe vào
        self.assertEqual(ws.cell(row=13, column=2).value, '07:00 - 07:59')
        self.assertEqual(ws.cell(row=13, column=3).value, 1)
        # Giờ 8 là row 6 + 8 = 14 (08:00 - 08:59): 1 xe ra
        self.assertEqual(ws.cell(row=14, column=2).value, '08:00 - 08:59')
        self.assertEqual(ws.cell(row=14, column=4).value, 1)
        # Dòng tổng cộng ở row 30
        self.assertEqual(ws.cell(row=30, column=2).value, 'Tổng cộng')
        self.assertEqual(ws.cell(row=30, column=3).value, 1)
        self.assertEqual(ws.cell(row=30, column=4).value, 1)

    def test_export_pdf_includes_hourly_traffic(self):
        d = '2026-11-27'
        self._insert_record('51F-10', f'{d}T10:10:00', entry_gate='Cổng chính')
        stats = database.get_statistics(d, d)
        area_stats = database.area_stats()
        records = database.get_records_between(d, d)
        hourly = database.get_hourly_traffic(d, d)

        payload = export_stats.make_payload(
            stats, area_stats, records, 'ngày 27/11/2026', d, d, 'Admin', hourly_traffic=hourly
        )
        buf, mime, ext = export_stats.build('pdf', payload)
        self.assertEqual(ext, 'pdf')
        pdf_bytes = buf.getvalue()
        self.assertTrue(len(pdf_bytes) > 1000)
        self.assertTrue(pdf_bytes.startswith(b'%PDF'))

    def test_dashboard_and_statistics_pages_render_hourly_ui(self):
        dash = self.client.get('/')
        self.assertEqual(dash.status_code, 200)
        self.assertIn('id="kv-hourly-svg"', dash.text)

        stat_chart = self.client.get('/statistics?view=chart')
        self.assertEqual(stat_chart.status_code, 200)
        self.assertIn('id="kv-stat-hourly-svg"', stat_chart.text)

        stat_report = self.client.get('/statistics?view=report')
        self.assertEqual(stat_report.status_code, 200)
        self.assertIn('Lưu lượng xe theo giờ (00:00 – 23:00)', stat_report.text)

    def test_export_excel_neutralizes_leading_whitespace_formula_notes(self):
        import openpyxl
        d = '2026-12-10'
        self._insert_record('51F-88888', f'{d}T09:00:00', f'{d}T10:00:00')
        database._exec("UPDATE parking_records SET note=? WHERE plate_number='51F-88888'", ('  =CMD|" /C calc"!A0',))
        stats = database.get_statistics(d, d)
        payload = export_stats.make_payload(
            stats, database.area_stats(), database.get_records_between(d, d),
            'ngày 10/12/2026', d, d, 'Admin', hourly_traffic=database.get_hourly_traffic(d, d),
        )
        buf, _, ext = export_stats.build('xlsx', payload)
        self.assertEqual(ext, 'xlsx')
        wb = openpyxl.load_workbook(buf)
        ws = wb['Chi tiết lượt xe']
        notes = [row[-1] for row in ws.iter_rows(min_row=6, values_only=True) if row and row[-1]]
        wb.close()
        self.assertTrue(any(str(n).startswith("'  =CMD") for n in notes))

    def test_statistics_export_routes_xlsx_and_pdf(self):
        d = '2026-12-10'
        self._insert_record('51F-99999', f'{d}T08:15:00', f'{d}T09:45:00', entry_gate='Cổng chính')

        xlsx_res = self.client.get(f'/statistics/export/xlsx?range=custom&from={d}&to={d}')
        self.assertEqual(xlsx_res.status_code, 200)
        self.assertIn(f'thong-ke_{d}_{d}.xlsx', xlsx_res.headers.get('Content-Disposition', ''))
        self.assertTrue(xlsx_res.data.startswith(b'PK'))

        pdf_res = self.client.get(f'/statistics/export/pdf?range=custom&from={d}&to={d}')
        self.assertEqual(pdf_res.status_code, 200)
        self.assertIn(f'thong-ke_{d}_{d}.pdf', pdf_res.headers.get('Content-Disposition', ''))
        self.assertTrue(pdf_res.data.startswith(b'%PDF'))

        all_res = self.client.get('/statistics/export/xlsx?range=all')
        self.assertEqual(all_res.status_code, 200)
        self.assertIn('thong-ke_tat-ca_', all_res.headers.get('Content-Disposition', ''))


if __name__ == '__main__':
    unittest.main()
