"""Kiểm thử luồng nhập tay dự phòng (không có ảnh camera, bắt buộc lý do) tại /entry, /exit và /lanes.

Chạy: python -m unittest discover -s tests -p "test_manual_gate_fallback.py" -v
"""
import unittest

import test_gate
import database


class ManualGateFallbackTests(unittest.TestCase):
    setUpClass = classmethod(test_gate.GateTests.setUpClass.__func__)
    tearDownClass = classmethod(test_gate.GateTests.tearDownClass.__func__)
    setUp = test_gate.GateTests.setUp

    def test_lanes_alias_route_works_and_requires_staff(self):
        res = self.client.get('/lanes')
        self.assertEqual(res.status_code, 200)
        self.assertIn('data-lane-form="entry"', res.text)
        self.assertIn('data-lane-form="exit"', res.text)

        with self.client.session_transaction() as sess:
            sess['role'] = 'user'
        self.assertEqual(self.client.get('/lanes').status_code, 302)

    def test_manual_entry_requires_reason_and_checked_plate(self):
        # Bước 1: đối chiếu thủ công không có ảnh
        res_check = self.client.post('/entry', data={
            'action': 'manual_check',
            'source': 'manual',
            'manual_fallback': '1',
            'plate': '51F-99988',
            'manual_reason': 'Camera mất kết nối',
        })
        self.assertEqual(res_check.status_code, 200)
        self.assertIn('51F-99988', res_check.text)
        self.assertEqual(database.count_open(), 0)

        # Bước 2a: xác nhận thiếu lý do -> bị từ chối
        for bad_reason in ('', '  ', 'ab', 'x' * 301):
            with self.subTest(reason=bad_reason):
                res_bad = self.client.post('/entry', data={
                    'action': 'confirm',
                    'source': 'manual',
                    'manual_fallback': '1',
                    'plate': '51F-99988',
                    'checked_plate': '51F-99988',
                    'manual_reason': bad_reason,
                    'slot_name': 'A01',
                    'vehicle_type_id': str(self.type_id),
                })
                self.assertEqual(res_bad.status_code, 200)
                self.assertIn('lý do nhập tay dự phòng', res_bad.text)
                self.assertEqual(database.count_open(), 0)

        # Bước 2b: xác nhận sai checked_plate -> bị từ chối
        res_mismatch = self.client.post('/entry', data={
            'action': 'confirm',
            'source': 'manual',
            'manual_fallback': '1',
            'plate': '51F-99988',
            'checked_plate': '51F-11111',
            'manual_reason': 'Camera mất kết nối',
            'slot_name': 'A01',
            'vehicle_type_id': str(self.type_id),
        })
        self.assertEqual(res_mismatch.status_code, 200)
        self.assertEqual(database.count_open(), 0)

        # Bước 2c: xác nhận hợp lệ -> ghi nhận xe vào không có ảnh, lưu tag lý do vào note
        res_ok = self.client.post('/entry', data={
            'action': 'confirm',
            'source': 'manual',
            'manual_fallback': '1',
            'plate': '51F-99988',
            'checked_plate': '51F-99988',
            'manual_reason': 'Camera mất kết nối',
            'note': 'Khách báo vào gấp',
            'slot_name': 'A01',
            'vehicle_type_id': str(self.type_id),
        })
        self.assertEqual(res_ok.status_code, 302)
        rec = database.find_open_record('51F-99988')
        self.assertIsNotNone(rec)
        self.assertIsNone(rec['entry_image'])
        self.assertIn('Nhập tay dự phòng', rec['note'])
        self.assertIn('Camera mất kết nối', rec['note'])
        self.assertIn('Khách báo vào gấp', rec['note'])

    def test_manual_exit_records_fee_and_reason_without_image(self):
        database.create_parking_entry('51F-77766', 'in_old.jpg', 'A01', self.type_id, 'Xe kiểm thử')

        # Đối chiếu thủ công xe ra
        res_check = self.client.post('/exit', data={
            'action': 'recognize',
            'source': 'manual',
            'manual_fallback': '1',
            'plate': '51F-77766',
        })
        self.assertEqual(res_check.status_code, 200)
        self.assertIn('7.000', res_check.text)

        # Xác nhận xe ra không có ảnh kèm lý do
        res_ok = self.client.post('/exit', data={
            'action': 'confirm',
            'source': 'manual',
            'manual_fallback': '1',
            'plate': '51F-77766',
            'checked_plate': '51F-77766',
            'manual_reason': 'Biển số mờ do mưa',
            'payment_method': 'cash',
        })
        self.assertEqual(res_ok.status_code, 302)
        self.assertIsNone(database.find_open_record('51F-77766'))
        rec = database.get_all_records()[0]
        self.assertEqual(rec['status'], 'OUT')
        self.assertIsNone(rec['exit_image'])
        self.assertEqual(rec['fee'], 7000)
        self.assertIn('Nhập tay dự phòng', rec['note'])
        self.assertIn('Biển số mờ do mưa', rec['note'])

    def test_inline_lanes_manual_fallback_entry_and_exit_json(self):
        # 1. Inline đối chiếu làn vào (dùng cho /lanes và /gate/lanes)
        check_in = self.client.post('/entry', data={
            'inline': '1',
            'action': 'manual_check',
            'manual_fallback': '1',
            'plate': '30A-54321',
            'manual_reason': 'Mất tín hiệu cam làn vào',
        })
        self.assertEqual(check_in.status_code, 200)
        p_in = check_in.get_json()
        self.assertTrue(p_in['ok'])
        self.assertTrue(p_in['manual_fallback'])
        self.assertTrue(p_in['requires_reason'])
        self.assertTrue(p_in['can_confirm'])
        self.assertEqual(p_in['checked_plate'], '30A-54321')

        # 2. Inline xác nhận làn vào thiếu lý do -> ok=False
        bad_in = self.client.post('/entry', data={
            'inline': '1',
            'action': 'confirm',
            'manual_fallback': '1',
            'plate': '30A-54321',
            'checked_plate': '30A-54321',
            'manual_reason': '',
            'slot_name': 'A02',
            'vehicle_type_id': str(self.type_id),
        })
        self.assertFalse(bad_in.get_json()['ok'])
        self.assertEqual(database.count_open(), 0)

        # 3. Inline xác nhận làn vào đủ lý do -> ok=True
        ok_in = self.client.post('/entry', data={
            'inline': '1',
            'action': 'confirm',
            'manual_fallback': '1',
            'plate': '30A-54321',
            'checked_plate': '30A-54321',
            'manual_reason': 'Mất tín hiệu cam làn vào',
            'slot_name': 'A02',
            'vehicle_type_id': str(self.type_id),
        })
        res_in_json = ok_in.get_json()
        self.assertTrue(res_in_json['ok'])
        self.assertTrue(res_in_json['manual_fallback_used'])
        self.assertIsNotNone(res_in_json['record_id'])

        # 4. Inline đối chiếu & thanh toán làn ra không có ảnh
        check_out = self.client.post('/exit', data={
            'inline': '1',
            'action': 'manual_check',
            'manual_fallback': '1',
            'plate': '30A-54321',
        })
        p_out = check_out.get_json()
        self.assertTrue(p_out['ok'])
        self.assertTrue(p_out['can_confirm'])

        ok_out = self.client.post('/exit', data={
            'inline': '1',
            'action': 'pay',
            'manual_fallback': '1',
            'plate': '30A-54321',
            'checked_plate': '30A-54321',
            'manual_reason': 'Camera làn ra bị lóa',
            'payment_method': 'transfer',
        })
        res_out_json = ok_out.get_json()
        self.assertTrue(res_out_json['ok'])
        self.assertTrue(res_out_json['manual_fallback_used'])
        self.assertEqual(res_out_json['print_invoice'], res_out_json['record_id'])
        self.assertIsNone(database.find_open_record('30A-54321'))

    def test_confirm_without_token_and_without_manual_flag_still_rejected(self):
        res = self.client.post('/entry', data={
            'inline': '1',
            'action': 'confirm',
            'plate': '51F-12345',
            'checked_plate': '51F-12345',
            'manual_reason': 'Có lý do nhưng không bật cờ nhập tay',
            'slot_name': 'A01',
            'vehicle_type_id': str(self.type_id),
        })
        data = res.get_json()
        self.assertFalse(data['ok'])
        self.assertIn('Chưa có ảnh', data['message'])
        self.assertEqual(database.count_open(), 0)


if __name__ == '__main__':
    unittest.main()
