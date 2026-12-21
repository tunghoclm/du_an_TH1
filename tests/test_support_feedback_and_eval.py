"""Tests for Xanh Non-inspired chatbot mechanisms in Smart Parking:
1. Multi-turn context continuity & near-tie clarification
2. Privacy-scrubbed, admin-reviewed feedback learning
3. Two independent held-out validation suites & candidate evaluation gate
"""
import unittest
from uuid import uuid4

import test_gate
import database
import evaluate_chatbot
import support_feedback
import support_knowledge


class SupportFeedbackAndEvalTests(unittest.TestCase):
    setUpClass = classmethod(test_gate.GateTests.setUpClass.__func__)
    tearDownClass = classmethod(test_gate.GateTests.tearDownClass.__func__)

    def setUp(self):
        test_gate.GateTests.setUp(self)
        self.customer_id = database.add_user('fb-customer', 'Khách Góp Ý', 'secret-customer-pass', 'user')
        self.other_id = database.add_user('fb-other', 'Khách Khác', 'secret-other-pass', 'user')
        self.customer = self.actor(self.customer_id)
        self.other = self.actor(self.other_id)
        self.staff = self.actor(2)
        self.tokens = {}

    def actor(self, user_id):
        client = self.app.test_client()
        person = database.get_user_by_id(user_id)
        with client.session_transaction() as session:
            session.update(user_id=user_id, role=person['role'], username=person['username'])
        return client

    def post(self, client, path, data):
        if id(client) not in self.tokens:
            self.tokens[id(client)] = client.get('/api/support/bootstrap').json['csrf_token']
        return client.post('/api/support' + path, json=data, headers={'X-Support-CSRF': self.tokens[id(client)]})

    def ask_ai(self, client, text):
        res = self.post(client, '/ai/messages', {'text': text, 'client_id': str(uuid4())})
        self.assertEqual(res.status_code, 200)
        return res.json['messages'][-1]

    def test_multiturn_availability_refinements_and_confirm_now(self):
        database.occupy_slot('A01', '51F-123.45')
        first = self.ask_ai(self.customer, 'Bãi xe còn trống bao nhiêu?')
        self.assertIn('17/18', first['text'])
        second = self.ask_ai(self.customer, 'Còn khu A thì sao?')
        self.assertIn('khu A còn 5/6', second['text'])
        third = self.ask_ai(self.customer, 'Khu A và khu B còn trống bao nhiêu?')
        self.assertIn('Bạn muốn kiểm tra khu nào?', third['text'])
        fourth = self.ask_ai(self.customer, 'B')
        self.assertIn('khu B còn 6/6', fourth['text'])
        # Future question followed by "Kiểm tra bây giờ"
        user2_id = database.add_user('avail-followup-2', 'Khách 2', 'pass2', 'user')
        client2 = self.actor(user2_id)
        f1 = self.ask_ai(client2, 'Sáng mai bãi xe còn trống mấy chỗ?')
        self.assertIn('Bạn có muốn kiểm tra số chỗ trống bây giờ không?', f1['text'])
        f2 = self.ask_ai(client2, 'Kiểm tra bây giờ')
        self.assertIn('17/18', f2['text'])
        self.assertIn('UTC+7', f2['text'])

    def test_multiturn_contrastive_topic_switch_and_near_tie_clarification(self):
        first = self.ask_ai(self.customer, 'Hướng dẫn xe ra')
        self.assertIn('/exit', first['text'])
        second = self.ask_ai(self.customer, 'Còn xe vào thì sao?')
        self.assertIn('/entry', second['text'])
        third = self.ask_ai(self.customer, 'Giải thích rõ hơn')
        self.assertIn('/entry', third['text'])

        # Near-tie clarification when two topics both score high within margin < 0.07
        ambiguous = support_knowledge.answer('Hướng dẫn xe vào hay hướng dẫn xe ra')
        self.assertFalse(ambiguous['matched'])
        self.assertTrue(ambiguous.get('clarification'))
        self.assertIn('Ghi nhận xe vào', ambiguous['answer'])
        self.assertIn('Ghi nhận xe ra', ambiguous['answer'])

        resolved = support_knowledge.answer(
            'Mục 1',
            history=[{'user_text': 'Hướng dẫn xe vào hay hướng dẫn xe ra', 'answer': ambiguous['answer']}],
        )
        self.assertTrue(resolved['matched'])
        self.assertEqual(resolved['title'], ambiguous['ambiguous_titles'][0])

    def test_pii_scrubber_strips_phones_emails_plates_ids_and_passwords(self):
        raw = (
            'Xe tôi biển 51F-123.45, SĐT 0901 234 567, email khach@example.com, '
            'CCCD 079203001234, mật khẩu: mySecret123 bị lỗi nhận diện'
        )
        scrubbed, changed = support_feedback.scrub_pii(raw)
        self.assertTrue(changed)
        for leaked in ('51F-123.45', '0901 234 567', 'khach@example.com', '079203001234', 'mySecret123'):
            self.assertNotIn(leaked, scrubbed)
        for expected in ('[BIỂN_SỐ]', '[SĐT]', '[EMAIL]', '[MÃ_SỐ]', '[ĐÃ_ẨN_BÍ_MẬT]'):
            self.assertIn(expected, scrubbed)
        # Ensure normal clock times are NOT misclassified as license plates.
        clock_text, clock_changed = support_feedback.scrub_pii('Gửi xe máy từ 10h30 đến 22h15 hết bao nhiêu?')
        self.assertFalse(clock_changed)
        self.assertEqual(clock_text, 'Gửi xe máy từ 10h30 đến 22h15 hết bao nhiêu?')

    def test_feedback_is_scoped_scrubbed_never_autotrained_and_requires_admin_review(self):
        before_status = support_knowledge.status()
        ai_msg = self.ask_ai(self.customer, 'Xe 51F-123.45 nhận diện mờ không vào bãi được')
        turn_id = ai_msg['turn_id']

        # Other user cannot submit feedback on customer's turn.
        forbidden_turn = self.post(self.other, '/ai/feedback', {'turn_id': turn_id, 'rating': 'unhelpful'})
        self.assertEqual(forbidden_turn.status_code, 404)

        # Staff and customers cannot read admin feedback queue or candidate endpoints.
        for non_admin in (self.customer, self.staff):
            self.assertEqual(non_admin.get('/api/support/ai/feedback').status_code, 403)
            self.assertEqual(non_admin.get('/api/support/ai/candidates').status_code, 403)
            self.assertEqual(self.post(non_admin, '/ai/feedback/1/review', {'action': 'reject'}).status_code, 403)
            self.assertEqual(self.post(non_admin, '/ai/candidates/train', {}).status_code, 403)

        # Customer submits unhelpful feedback containing PII in note.
        submitted = self.post(self.customer, '/ai/feedback', {
            'turn_id': turn_id,
            'rating': 'unhelpful',
            'note': 'Liên hệ tôi 0912345678 cho xe 51F-123.45 nhé',
        })
        self.assertEqual(submitted.status_code, 200)
        fb_id = submitted.json['feedback']['id']
        self.assertTrue(submitted.json['feedback']['pii_redacted'])
        self.assertNotIn('51F-123.45', submitted.text)
        self.assertNotIn('0912345678', submitted.text)

        # Raw feedback MUST NOT mark knowledge dirty or alter active_model!
        mid_status = support_knowledge.status()
        self.assertFalse(mid_status['needs_training'])
        self.assertEqual(mid_status['model']['id'], before_status['model']['id'])
        self.assertEqual(mid_status['pending_feedback_count'], 1)

        # Admin cannot approve while [BIỂN_SỐ] placeholder remains ungeneralized.
        ocr_topic = next(d for d in support_knowledge.list_documents() if d['title'] == 'Nhận diện ảnh sai biển số')
        unclean = self.post(self.client, f'/ai/feedback/{fb_id}/review', {
            'action': 'approve',
            'knowledge_id': ocr_topic['id'],
        })
        self.assertEqual(unclean.status_code, 400)
        self.assertIn('[BIỂN_SỐ]', unclean.json['error'])

        # Admin edits to clean, reusable Vietnamese phrasing and approves.
        approved = self.post(self.client, f'/ai/feedback/{fb_id}/review', {
            'action': 'approve',
            'knowledge_id': ocr_topic['id'],
            'question': 'Biển số mờ không nhận diện vào bãi được',
        })
        self.assertEqual(approved.status_code, 200)
        self.assertTrue(approved.json['knowledge_updated'])
        self.assertTrue(approved.json['settings']['needs_training'])
        # Customer cannot overwrite an already-approved feedback item.
        self.assertEqual(
            self.post(self.customer, '/ai/feedback', {'turn_id': turn_id, 'rating': 'helpful'}).status_code,
            409,
        )

    def test_heldout_suites_have_zero_leakage_and_candidate_gate_blocks_regressions(self):
        # 1. Unchanged corpus skips redundant candidate training.
        skipped = self.post(self.client, '/ai/candidates/train', {})
        self.assertEqual(skipped.status_code, 200)
        self.assertTrue(skipped.json['skipped'])
        self.assertEqual(skipped.json['reason'], 'unchanged_fingerprint')
        self.assertFalse(skipped.json['active_changed'])

        # 2. Add a clean new phrasing and train a candidate: passes both held-out sets with 0 leakage.
        entry_doc = next(d for d in support_knowledge.list_documents() if d['title'] == 'Ghi nhận xe vào')
        updated_doc = dict(entry_doc, questions=entry_doc['questions'] + ['Quy trình cho khách chạy xe vào cổng'])
        self.assertEqual(self.post(self.client, '/ai/knowledge', updated_doc).status_code, 200)

        active_before = support_knowledge.status()['model']['id']
        cand_res = self.post(self.client, '/ai/candidates/train', {})
        self.assertEqual(cand_res.status_code, 200)
        self.assertFalse(cand_res.json['skipped'])
        self.assertFalse(cand_res.json['active_changed'])
        self.assertEqual(support_knowledge.status()['model']['id'], active_before)

        report = cand_res.json['report']
        self.assertEqual(report['leakage_count'], 0)
        self.assertEqual(report['heldout_facts']['pass_rate'], 1.0)
        self.assertGreaterEqual(report['heldout_intents']['pass_rate'], 0.9)
        self.assertEqual(report['comparison']['regressions'], 0)
        self.assertTrue(cand_res.json['passed_gate'])

        cand_id = cand_res.json['candidate_id']
        promoted = self.post(self.client, f'/ai/candidates/{cand_id}/promote', {})
        self.assertEqual(promoted.status_code, 200)
        self.assertTrue(promoted.json['active_changed'])
        active_after = support_knowledge.status()['model']['id']
        self.assertGreater(active_after, active_before)

        # 3. Disable critical topics to induce held-out regressions -> candidate must be blocked from promotion!
        for title in ('Ghi nhận xe vào', 'Ghi nhận xe ra', 'Tra cứu hóa đơn'):
            doc = next(d for d in support_knowledge.list_documents() if d['title'] == title)
            self.post(self.client, '/ai/knowledge', dict(doc, enabled=False))

        bad_cand = self.post(self.client, '/ai/candidates/train', {})
        self.assertEqual(bad_cand.status_code, 200)
        self.assertFalse(bad_cand.json['passed_gate'])
        self.assertGreater(bad_cand.json['report']['comparison']['regressions'], 0)

        bad_id = bad_cand.json['candidate_id']
        blocked = self.post(self.client, f'/ai/candidates/{bad_id}/promote', {})
        self.assertEqual(blocked.status_code, 400)
        # Active model must remain untouched!
        self.assertEqual(support_knowledge.status()['model']['id'], active_after)

        # 4. Verify leakage detector catches copying a held-out question into training.
        heldout_q = evaluate_chatbot.load_suite(evaluate_chatbot.INTENTS_EVAL_PATH)['cases'][0]['turns'][0]['user']
        leaks = evaluate_chatbot.check_leakage(
            [{'id': 999, 'title': 'Rò rỉ thử', 'questions': [heldout_q], 'answer': 'x'}],
            [evaluate_chatbot.load_suite(evaluate_chatbot.INTENTS_EVAL_PATH)],
        )
        self.assertGreaterEqual(len(leaks), 1)
        self.assertEqual(leaks[0]['matched_training_topic'], 'Rò rỉ thử')

    def test_evaluation_reports_macro_f1_and_matches_multiclause_intents(self):
        docs = [d for d in support_knowledge.list_documents() if d['enabled']]
        report = evaluate_chatbot.evaluate_candidate(docs, threshold=0.55)
        self.assertTrue(report['passed_gate'])
        self.assertEqual(report['leakage_count'], 0)
        self.assertEqual(report['heldout_intents']['pass_rate'], 1.0)
        self.assertEqual(report['heldout_intents']['macro_f1'], 1.0)
        self.assertEqual(report['heldout_facts']['pass_rate'], 1.0)
        self.assertEqual(report['heldout_facts']['macro_f1'], 1.0)
        self.assertIn('macro_f1', report['loo'])
        self.assertEqual(len(report['loo']['per_topic']), len(docs))

    def test_customer_home_renders_area_availability_and_personal_invoice_link(self):
        database.occupy_slot('A01', '51F-123.45')
        database.add_user_vehicle(self.customer_id, '29A-543.21', '29A54321', self.type_id, 'turn', None)
        database.add_user_vehicle(self.other_id, '30H-999.99', '30H99999', self.type_id, 'turn', None)
        page = self.customer.get('/')
        self.assertEqual(page.status_code, 200)
        self.assertIn('Tình trạng chỗ trống theo khu đỗ', page.text)
        self.assertIn('Khu A', page.text)
        self.assertIn('Hóa đơn của tôi', page.text)
        self.assertIn('29A-543.21', page.text)
        self.assertNotIn('30H-999.99', page.text)
        self.assertNotIn('51F-123.45', page.text)

    def test_pii_scrubber_handles_bearer_new_password_and_invalid_feedback_limit(self):
        raw = 'Tôi đổi mật khẩu mới là NewPass999 và header Bearer abcdef1234567890 bị lỗi'
        scrubbed, changed = support_feedback.scrub_pii(raw)
        self.assertTrue(changed)
        self.assertNotIn('NewPass999', scrubbed)
        self.assertNotIn('abcdef1234567890', scrubbed)
        self.assertIn('[ĐÃ_ẨN_BÍ_MẬT]', scrubbed)

        bad = self.client.get('/api/support/ai/feedback?limit=notanumber')
        self.assertEqual(bad.status_code, 400)
        self.assertIn('error', bad.json)


if __name__ == '__main__':
    unittest.main()
