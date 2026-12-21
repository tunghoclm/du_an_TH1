"""Kiểm tra tọa độ khung camera và ảnh xem trước, không nạp model OCR."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'py'))


class PlateLiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        easyocr = types.ModuleType('easyocr')
        easyocr.Reader = lambda *args, **kwargs: None
        torch_mod = types.ModuleType('torch')
        torch_mod.cuda = types.SimpleNamespace(is_available=lambda: False)
        spec = importlib.util.spec_from_file_location('live_recognition_test_module', ROOT / 'py/plate_recognition.py')
        cls.recognition = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'easyocr': easyocr, 'torch': torch_mod}):
            spec.loader.exec_module(cls.recognition)

    def test_live_coordinates_remain_in_original_frame_space(self):
        frame = np.zeros((1200, 1600, 3), dtype=np.uint8)
        rect = (100, 200, 600, 250)
        candidate = self.recognition._Cand('51F-12345', 0.95, frame, rect, ['51F-12345'])
        with patch.object(self.recognition, '_run', return_value=(candidate, frame, 200)) as ocr:
            plate, annotated, box, width, height = self.recognition.recognize_plate_live('frame.jpg')
        ocr.assert_called_once_with('frame.jpg', fast=True, camera=True)
        self.assertEqual((plate, box, width, height), ('51F-12345', rect, 1600, 1200))
        self.assertEqual(annotated.shape[:2], (675, 900))
        self.assertFalse(np.any(frame))  # vẽ khung không sửa ảnh gốc

    def test_uploaded_image_interface_still_returns_two_values(self):
        frame = np.zeros((80, 200, 3), dtype=np.uint8)
        with patch.object(self.recognition, '_recognize', return_value=('', frame, None, frame)):
            plate, annotated = self.recognition.recognize_plate_annotated('frame.jpg')
        self.assertEqual(plate, '')
        np.testing.assert_array_equal(annotated, frame)

    def test_live_details_include_confidence_engine_and_elapsed_time(self):
        p = self.recognition
        frame = np.zeros((80, 200, 3), np.uint8)
        cand = p._Cand('51F-12345', 0.9534, frame, (10, 20, 100, 40), ['51F12345'], 'easyocr-rows')
        with patch.object(p, '_run', return_value=(cand, frame, 175)):
            result = p.recognize_plate_live('frame.jpg', details=True)
        self.assertEqual(result[-1], dict(confidence=0.953, engine='easyocr-rows', elapsed_ms=175))

    def test_clear_rows_bypass_craft_detection(self):
        p = self.recognition
        frame = np.full((100, 400, 3), 240, np.uint8)
        reader = MagicMock()
        reader.recognize.return_value = [([[0, 0], [390, 0], [390, 90], [0, 90]], '51F12345', 0.95)]
        with patch.object(p, '_reader', reader), patch.object(p.plate_preprocess, 'text_rows', return_value=[[0, 390, 0, 90]]):
            result = p._read_crop(frame, (0, 0, 400, 100), fast=True)
        self.assertEqual(result.text, '51F-12345')
        self.assertEqual(result.engine, 'easyocr-rows')
        reader.readtext.assert_not_called()

    def test_crop_detector_cannot_replace_a_valid_row_read_with_invalid_text(self):
        p = self.recognition
        frame = np.full((100,400,3),240,np.uint8)
        reader = MagicMock()
        reader.recognize.return_value = [([[0,0],[390,0],[390,90],[0,90]],'18A12345',0.72)]
        with patch.object(p,'_reader',reader), patch.object(p.plate_preprocess,'text_rows',return_value=[[0,390,0,90]]), \
                patch.object(p,'ocr_read',return_value=('garbage',0.99,['garbage'])):
            result = p._read_crop(frame,(0,0,400,100),fast=True)
        self.assertEqual(result.text,'18A-12345')
        self.assertEqual(result.conf,0.72)

    def test_empty_live_scene_does_not_invoke_full_frame_ocr(self):
        p = self.recognition
        with patch.object(p,'_use_yolo',return_value=False), patch.object(p,'_reader') as reader:
            result = p._local(np.full((720,1280,3),100,np.uint8),fast=True)
        self.assertEqual(result.text,'')
        reader.readtext.assert_not_called()
        reader.recognize.assert_not_called()

    def test_capture_uses_accurate_profile_with_camera_privacy_flag(self):
        p = self.recognition
        frame = np.zeros((80,200,3),np.uint8)
        candidate = p._Cand('18A-12345',0.95,frame,(10,10,100,40),['18A12345'])
        with patch.object(p,'_run',return_value=(candidate,frame,100)) as run:
            p.recognize_plate_live('capture.jpg',accurate=True)
        run.assert_called_once_with('capture.jpg',fast=False,camera=True)

    def test_live_bounds_crop_attempts_instead_of_full_frame_retries(self):
        p = self.recognition
        frame = np.zeros((720, 1280, 3), np.uint8)
        rect = (100, 100, 200, 80)
        uncertain = p._Cand('?', 0.2, frame, rect, ['?'])
        with patch.object(p, '_use_yolo', return_value=True), \
                patch.object(p.plate_yolo, 'detect_best', return_value=rect), \
                patch.object(p.plate_preprocess, 'rectify_detected', return_value=None), \
                patch.object(p.plate_preprocess, 'recovery_variants', return_value=iter([('a', frame), ('b', frame), ('c', frame)])), \
                patch.object(p, '_read_crop', return_value=uncertain) as crop_read, \
                patch.object(p, 'ocr_read') as full_read:
            p._local(frame, fast=True)
        self.assertEqual(crop_read.call_count, 3)
        full_read.assert_not_called()

    def test_recovery_can_replace_incomplete_detection_and_keep_original_coordinates(self):
        p = self.recognition
        frame = np.zeros((2160, 3840, 3), np.uint8)
        rect = (200, 300, 200, 100)
        recovered_rect = (590, 890, 650, 420)
        uncertain = p._Cand('15P', 0.3, frame, None, ['15P'])
        correct = p._Cand('15-P103737', 0.96, frame, recovered_rect, ['15P1', '03737'])
        with patch.object(p, '_use_yolo', return_value=True), \
                patch.object(p.plate_yolo, 'detect_best', return_value=rect), \
                patch.object(p.plate_preprocess, 'rectify_detected', return_value=(frame, recovered_rect)), \
                patch.object(p, '_read_crop', side_effect=[uncertain, correct]):
            result = p._local(frame, fast=True)
        self.assertEqual(result.rect, recovered_rect)
        self.assertEqual(result.text, '15-P103737')

    def test_partial_row_detection_falls_back_to_complete_border(self):
        p = self.recognition
        frame = np.zeros((720, 1280, 3), np.uint8)
        row_rect, plate_rect = (400, 400, 220, 50), (400, 220, 420, 280)
        partial = p._Cand('03737', 0.99, frame, row_rect, ['03737'])
        complete = p._Cand('15-P103737', 0.98, frame, plate_rect, ['15P1', '03737'])
        with patch.object(p, '_use_yolo', return_value=True), \
                patch.object(p.plate_yolo, 'detect_best', return_value=row_rect), \
                patch.object(p, '_contour_rect', return_value=plate_rect), \
                patch.object(p, '_read_crop', side_effect=[partial, complete]):
            result = p._local(frame, fast=True)
        self.assertEqual(result.text, '15-P103737')
        self.assertEqual(result.rect, plate_rect)

    def test_run_executes_purely_locally_without_cloud_adapter(self):
        p = self.recognition
        self.assertFalse(hasattr(p, 'plate_api'))
        self.assertFalse(hasattr(p, '_recognize_api'))
        frame = np.zeros((80, 200, 3), np.uint8)
        local_cand = p._Cand('51F-12345', 0.91, frame, (5, 5, 100, 40), ['51F12345'])
        with patch.object(p.cv2, 'imread', return_value=frame), \
                patch.object(p, '_local', return_value=local_cand) as local_fn:
            result, out_img, elapsed_ms = p._run('frame.jpg', fast=False, camera=False)
        local_fn.assert_called_once_with(frame, False)
        self.assertEqual(result.text, '51F-12345')
        self.assertIs(out_img, frame)
        self.assertGreaterEqual(elapsed_ms, 0)

    def test_benchmark_char_similarity_and_profile_summary(self):
        spec = importlib.util.spec_from_file_location('benchmark_plate_test_mod', ROOT / 'tests/benchmark_plate.py')
        bench = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'plate_recognition': self.recognition}):
            spec.loader.exec_module(bench)
        self.assertEqual(bench.char_similarity('51F-123.45', '51F12345'), 1.0)
        self.assertEqual(bench.char_similarity('51F-12348', '51F12345'), round(7 / 8, 4))
        self.assertEqual(bench.char_similarity('', '51F12345'), 0.0)
        summary = bench.summarize_results([
            {'case': 'clear', 'profile': 'live', 'ms': 110, 'detected': True, 'correct': True, 'char_accuracy': 1.0},
            {'case': 'glare', 'profile': 'live', 'ms': 150, 'detected': True, 'correct': False, 'char_accuracy': 0.875},
            {'case': 'blur', 'profile': 'live', 'ms': 130, 'detected': False, 'correct': False, 'char_accuracy': 0.0},
        ])
        self.assertEqual(summary['live']['cases'], 3)
        self.assertAlmostEqual(summary['live']['detection_rate'], round(2 / 3, 4))
        self.assertAlmostEqual(summary['live']['exact_accuracy'], round(1 / 3, 4))
        self.assertAlmostEqual(summary['live']['char_accuracy'], round(1.875 / 3, 4))
        self.assertEqual(summary['live']['median_ms'], 130.0)

    def test_plate_utils_normalization_validation_and_ocr_confusion_fixes(self):
        import plate_utils

        self.assertEqual(plate_utils.normalize_plate('29-L1 313.32'), '29-L131332')
        self.assertEqual(plate_utils.normalize_plate('51F.123.45'), '51F-12345')
        self.assertEqual(plate_utils.normalize_plate('29-AA12345'), '29AA-12345')
        self.assertTrue(plate_utils.is_valid_plate_format('29-L131332'))
        self.assertTrue(plate_utils.is_valid_plate_format('29AA-12345'))
        self.assertFalse(plate_utils.is_valid_plate_format('INVALID'))
        self.assertEqual(plate_utils.fix_ocr_plate('Z9-L1313B2'), '29-L131382')
        self.assertEqual(plate_utils.fix_ocr_plate('51F-12O4S'), '51F-12045')
        self.assertEqual(plate_utils.assemble_plate(['29-L1', '313.32']), '29-L131332')


if __name__ == '__main__':
    unittest.main()
