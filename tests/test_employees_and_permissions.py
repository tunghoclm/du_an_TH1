"""Kiểm thử nghiệp vụ nhân sự, chấm công, bảng lương, xuất báo cáo an toàn và phân quyền theo cổng."""
import csv
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
import unittest

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'py'))
import parking_employees
import parking_permissions


def _staff_row(uid=10, username='nv_cong_a', fullname='Nguyễn Văn Trực', role='manager',
               status='active', salary_type='shift', salary_amount=250000,
               allowance_enabled=1, allowance_amount=300000,
               deduction_enabled=1, deduction_amount=50000,
               work_branch='Cổng A, Cổng chính', permissions_json=None, **extra):
    base = {
        'id': uid,
        'username': username,
        'fullname': fullname,
        'role': role,
        'status': status,
        'employee_code': '',
        'attendance_code': f'CC{uid:03d}',
        'phone': '0900000100',
        'id_card': '001200000100',
        'department': 'Bảo vệ / Trực cổng',
        'position': 'Nhân viên trực cổng',
        'work_branch': work_branch,
        'pay_branch': 'Cổng chính',
        'salary_type': salary_type,
        'salary_amount': salary_amount,
        'allowance_enabled': allowance_enabled,
        'allowance_amount': allowance_amount,
        'deduction_enabled': deduction_enabled,
        'deduction_amount': deduction_amount,
        'deduction_note': 'Trừ đồng phục',
        'customer_note': '',
        'bank_account': '100020003000',
        'bank_name': 'VCB',
        'bank_holder': 'NGUYEN VAN TRUC',
        'permissions_json': permissions_json,
    }
    base.update(extra)
    return base


class EmployeeAndPermissionTests(unittest.TestCase):
    def test_payroll_modes_overnight_shift_and_leave_exclusion(self):
        shift_emp = parking_employees.enrich_employee(_staff_row(uid=11, salary_type='shift', salary_amount=250000))
        hour_emp = parking_employees.enrich_employee(_staff_row(
            uid=12, username='nv_gio', salary_type='hour', salary_amount=40000,
            allowance_enabled=0, deduction_enabled=0,
        ))
        attendance = [
            {'user_id': 11, 'work_date': '2026-12-01', 'shift_name': 'Ca ngày',
             'check_in': '2026-12-01T07:00:00', 'check_out': '2026-12-01T15:00:00', 'status': 'completed'},
            {'user_id': 11, 'work_date': '2026-12-02', 'shift_name': 'Ca đêm',
             'check_in': '22:00', 'check_out': '06:00', 'status': 'completed'},
            {'user_id': 11, 'work_date': '2026-12-03', 'shift_name': 'Nghỉ phép',
             'check_in': '', 'check_out': '', 'status': 'leave'},
            {'user_id': 12, 'work_date': '2026-12-01', 'shift_name': 'Ca gãy',
             'check_in': '08:00', 'check_out': '12:30', 'status': 'completed'},
            {'user_id': 12, 'work_date': '2026-11-30', 'shift_name': 'Tháng trước',
             'check_in': '08:00', 'check_out': '17:00', 'status': 'completed'},
        ]
        parking_employees.attach_attendance([shift_emp, hour_emp], attendance, month='2026-12')

        self.assertEqual(shift_emp['shift_count'], 3)
        self.assertEqual(shift_emp['worked_shifts'], 2)
        self.assertEqual(shift_emp['worked_minutes'], 960)
        self.assertEqual(shift_emp['worked_hours_label'], '16h 00p')
        self.assertEqual(shift_emp['base_earned'], 500000)
        self.assertEqual(shift_emp['net_salary'], 500000 + 300000 - 50000)

        self.assertEqual(hour_emp['worked_shifts'], 1)
        self.assertEqual(hour_emp['worked_minutes'], 270)
        self.assertEqual(hour_emp['net_salary'], 180000)

        totals = parking_employees.payroll_totals([shift_emp, hour_emp])
        self.assertEqual(totals['count'], 2)
        self.assertEqual(totals['worked_shifts'], 3)
        self.assertEqual(totals['net_salary'], 750000 + 180000)

    def test_employee_context_gate_alias_filtering_sorting_and_pagination(self):
        rows = [
            _staff_row(uid=1, username='admin', fullname='Quản Trị', role='admin',
                       work_branch='Bãi xe trung tâm', salary_amount=10000000),
            _staff_row(uid=2, username='nv_a', fullname='Trần Cổng A', role='manager',
                       work_branch='Cổng A', salary_amount=6000000),
            _staff_row(uid=3, username='nv_khoa', fullname='Lê Đã Nghỉ', role='manager',
                       status='locked', work_branch='Cổng B', salary_amount=5000000),
        ]
        ctx_central = parking_employees.employee_context(
            rows, {'work_branch': 'Cổng chính', 'status': 'active'}, active_gates=['Cổng A', 'Cổng B']
        )
        self.assertEqual([e['username'] for e in ctx_central['employees']], ['admin'])

        ctx_sorted = parking_employees.employee_context(
            rows, {'status': 'active', 'sort': 'salary', 'direction': 'asc'}, active_gates=['Cổng A', 'Cổng B']
        )
        self.assertEqual([e['username'] for e in ctx_sorted['employees']], ['nv_a', 'admin'])
        self.assertIn('status=active', ctx_sorted['query_string'](page=1))

    def test_csv_and_xlsx_exports_escape_formula_injection_and_align_payroll_columns(self):
        unsafe = parking_employees.enrich_employee(_staff_row(
            uid=21,
            fullname='=CMD|" /C calc"!A0',
            attendance_code='+CC021',
            customer_note='-2+5@evil',
            deduction_note='@SUM(1,2)',
            bank_holder='  =HYPERLINK("http://evil.test")',
        ))

        emp_csv = parking_employees.export_employees([unsafe]).decode('utf-8-sig')
        emp_csv_rows = list(csv.reader(StringIO(emp_csv)))
        self.assertTrue(emp_csv_rows[1][1].startswith("'+CC021"))
        self.assertTrue(emp_csv_rows[1][2].startswith("'=CMD"))
        self.assertTrue(emp_csv_rows[1][13].startswith("'-2+5"))

        emp_xlsx, _, ext = parking_employees.export_employees_file([unsafe], fmt='xlsx')
        self.assertEqual(ext, 'xlsx')
        wb_emp = openpyxl.load_workbook(BytesIO(emp_xlsx))
        ws_emp = wb_emp.active
        self.assertTrue(str(ws_emp['C5'].value).startswith("'=CMD"))
        self.assertTrue(str(ws_emp['N5'].value).startswith("'-2+5"))
        wb_emp.close()

        pay_csv, _, _ = parking_employees.export_payroll([unsafe], fmt='csv', month='2026-12')
        pay_csv_rows = list(csv.reader(StringIO(pay_csv.decode('utf-8-sig'))))
        self.assertTrue(pay_csv_rows[2][3].startswith("'=CMD"))
        self.assertTrue(pay_csv_rows[2][11].startswith("'@SUM"))
        self.assertTrue(pay_csv_rows[2][15].startswith("'  =HYPERLINK"))

        pay_xlsx, _, _ = parking_employees.export_payroll([unsafe], fmt='xlsx', month='2026-12')
        wb_pay = openpyxl.load_workbook(BytesIO(pay_xlsx))
        ws_pay = wb_pay.active
        self.assertEqual(ws_pay.max_column, 16)
        self.assertTrue(str(ws_pay['D5'].value).startswith("'=CMD"))
        self.assertTrue(str(ws_pay['L5'].value).startswith("'@SUM"))
        self.assertTrue(str(ws_pay['P5'].value).startswith("'  =HYPERLINK"))
        self.assertGreaterEqual(ws_pay.column_dimensions['I'].width, 15)
        wb_pay.close()

    def test_pdf_exports_render_vietnamese_and_escape_markup_characters(self):
        emp = parking_employees.enrich_employee(_staff_row(
            uid=25, fullname='Phạm <Hiếu> & Cộng sự', bank_name='MB & VietQR'
        ))
        emp_pdf, emp_mime, _ = parking_employees.export_employees_file([emp], fmt='pdf', generated_by='Admin <A>')
        pay_pdf, pay_mime, _ = parking_employees.export_payroll([emp], fmt='pdf', month='2026-12', generated_by='Admin <A>')
        self.assertEqual(emp_mime, 'application/pdf')
        self.assertEqual(pay_mime, 'application/pdf')
        self.assertTrue(emp_pdf.startswith(b'%PDF-'))
        self.assertTrue(pay_pdf.startswith(b'%PDF-'))

    def test_permissions_sanitize_gate_scope_and_summary(self):
        raw_payload = json.dumps({
            'gates': {
                'Cổng A': {'role_preset': 'Tùy chỉnh', 'perms': ['gate.view', 'gate.entry', 'unknown.perm']},
                'Cổng B': {'role_preset': '', 'perms': ['invoices.view']},
            },
            'other': {'view_shared_info': 1, 'manage_other_staff_eod': 0},
        })
        clean, gates = parking_permissions.sanitize_permissions(raw_payload)
        self.assertEqual(gates, ['Cổng A', 'Cổng B'])
        self.assertEqual(clean['gates']['Cổng A']['perms'], ['gate.entry', 'gate.view'])

        staff = _staff_row(uid=30, role='manager', work_branch='Cổng A, Cổng B', permissions_json=json.dumps(clean))
        self.assertTrue(parking_permissions.user_has_permission(staff, 'gate.entry', gate_name='Cổng A'))
        self.assertFalse(parking_permissions.user_has_permission(staff, 'gate.entry', gate_name='Cổng B'))
        self.assertTrue(parking_permissions.user_has_permission(staff, 'invoices.view', gate_name='Cổng B'))
        self.assertEqual(parking_permissions.user_allowed_gates(staff), ['Cổng A', 'Cổng B'])

        summary = parking_permissions.summarize_permissions(clean, ['Cổng chính', 'Cổng A', 'Cổng B'])
        self.assertEqual(summary['assigned_count'], 2)
        self.assertEqual(summary['total_gates'], 3)

        customer = _staff_row(uid=31, role='user', permissions_json=json.dumps(clean))
        self.assertEqual(parking_permissions.user_permission_set(customer), set())
        self.assertEqual(parking_permissions.user_allowed_gates(customer), [])


if __name__ == '__main__':
    unittest.main()
