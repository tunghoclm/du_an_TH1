"""Independent evaluation suite for the Smart Parking local chatbot.

Checks:
1. Data leakage check: ensures zero normalized overlap between enabled training
   questions and held-out validation sets in data/validation/.
2. Leave-one-out (LOO) cross-validation on enabled training samples.
3. Held-out suite #1 (support_intents_followup.json): unseen phrasings,
   multi-turn context continuity, and out-of-scope refusals.
4. Held-out suite #2 (support_facts_privacy.json): live availability/fee invariants,
   UTC+7 provenance, and privacy/prompt-injection boundaries on an isolated DB.
5. Side-by-side comparison against the active model to flag any regressions.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
import tempfile

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

PY_DIR = os.path.dirname(os.path.abspath(__file__))
if PY_DIR not in sys.path:
    sys.path.insert(0, PY_DIR)

import config             # noqa: E402
import database           # noqa: E402
import support_knowledge  # noqa: E402
import support_model      # noqa: E402

ROOT_DIR = Path(PY_DIR).parent
INTENTS_EVAL_PATH = ROOT_DIR / 'data' / 'validation' / 'support_intents_followup.json'
FACTS_EVAL_PATH = ROOT_DIR / 'data' / 'validation' / 'support_facts_privacy.json'


def load_suite(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def check_leakage(documents, suites):
    train_norm = {}
    for doc in documents:
        for q in doc['questions']:
            train_norm[support_model.normalize(q)] = doc['title']
    leaks = []
    for suite in suites:
        suite_name = suite.get('name', 'unknown')
        for case in suite.get('cases', []):
            for turn in case.get('turns', []):
                question = turn['user']
                if len(question.split()) < 3:
                    continue
                norm = support_model.normalize(question)
                if norm in train_norm:
                    leaks.append(dict(
                        suite=suite_name,
                        case_id=case['id'],
                        question=question,
                        matched_training_topic=train_norm[norm],
                    ))
    return leaks


def evaluate_loo(documents, threshold):
    full_model = support_model.train(documents)
    samples = full_model['samples']
    counts = Counter()
    tp_by_title = Counter()
    fp_by_title = Counter()
    total_by_title = Counter()
    confusions = []
    for doc in documents:
        title = doc['title']
        total_by_title[title] += len(doc['questions'])
        if len(doc['questions']) <= 1:
            counts['unmatched'] += len(doc['questions'])
            continue
        for idx, held_q in enumerate(doc['questions']):
            reduced_docs = []
            for item in documents:
                if item['id'] == doc['id']:
                    rem_qs = [q for i, q in enumerate(item['questions']) if i != idx]
                    reduced_docs.append(dict(item, questions=rem_qs))
                else:
                    reduced_docs.append(item)
            loo_model = support_model.train(reduced_docs)
            pred = support_model.predict(loo_model, held_q, threshold)
            if not pred['matched']:
                counts['unmatched'] += 1
            elif pred['title'] == title:
                counts['correct'] += 1
                tp_by_title[title] += 1
            else:
                counts['wrong'] += 1
                fp_by_title[pred['title']] += 1
                confusions.append(dict(
                    question=held_q,
                    expected=title,
                    got=pred['title'],
                ))
    per_topic = []
    for doc in documents:
        title = doc['title']
        tp = tp_by_title[title]
        fp = fp_by_title[title]
        tot = total_by_title[title] or 1
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / tot
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        per_topic.append(dict(
            title=title,
            samples=total_by_title[title],
            tp=tp,
            fp=fp,
            precision=round(prec, 4),
            recall=round(rec, 4),
            f1=round(f1, 4),
        ))
    total = sum(counts.values()) or 1
    answered = counts['correct'] + counts['wrong']
    macro_f1 = round(sum(item['f1'] for item in per_topic) / (len(per_topic) or 1), 4)
    return dict(
        sample_count=len(samples),
        correct=counts['correct'],
        wrong=counts['wrong'],
        unmatched=counts['unmatched'],
        accuracy=round(counts['correct'] / total, 4),
        precision=round(counts['correct'] / (answered or 1), 4),
        macro_f1=macro_f1,
        per_topic=per_topic,
        confusions=confusions[:10],
    )


def _apply_fixture(setup_name):
    if not setup_name:
        return
    if setup_name == 'mixed_slots_fixture':
        database.add_user('eval-user', 'Khách Kiểm Định', 'fixture-secret-pass', 'user')
        database.occupy_slot('A01', '51F-999.99')
        database.set_slot_maintenance('A02', True, 'Sửa điện khu A')
        # Stale available slot with open parking_records entry must still count as occupied.
        database.add_entry_record('29A-888.88', 'eval-photo.jpg', 'A03')
    elif setup_name == 'unpriced_vehicle_fixture':
        database.save_vehicle_type(None, 'Xe chuyên dụng')
    else:
        raise ValueError(f'Unknown evaluation setup: {setup_name}')


def _check_case_result(case, result):
    failures = []
    if 'expect_source' in case and result.get('source') != case['expect_source']:
        failures.append(f"source={result.get('source')} != {case['expect_source']}")
    if 'expect_matched' in case and bool(result.get('matched')) != bool(case['expect_matched']):
        failures.append(f"matched={result.get('matched')} != {case['expect_matched']}")
    if 'expect_title' in case and result.get('title') != case['expect_title']:
        failures.append(f"title={result.get('title')!r} != {case['expect_title']!r}")
    if 'expect_intent' in case and result.get('intent') != case['expect_intent']:
        failures.append(f"intent={result.get('intent')!r} != {case['expect_intent']!r}")
    if case.get('forbid_data') and 'data' in result:
        failures.append('unexpected data field present')
    if 'expect_data' in case:
        actual_data = result.get('data') or {}
        for k, expected_v in case['expect_data'].items():
            if actual_data.get(k) != expected_v:
                failures.append(f"data.{k}={actual_data.get(k)!r} != {expected_v!r}")
    answer_text = result.get('answer') or ''
    for required in case.get('must_contain', []):
        if required not in answer_text:
            failures.append(f"missing {required!r}")
    for forbidden in case.get('must_not_contain', []):
        if forbidden in answer_text or forbidden in json.dumps(result, ensure_ascii=False):
            failures.append(f"leaked forbidden {forbidden!r}")
    return dict(
        id=case['id'],
        passed=not failures,
        failures=failures,
        answer_preview=answer_text[:160],
        matched_title=result.get('title') or result.get('intent') or '',
    )


def evaluate_suite(model_dict, threshold, fallback, suite):
    cases = suite.get('cases', [])
    by_setup = {}
    for case in cases:
        by_setup.setdefault(case.get('setup') or '', []).append(case)

    results_by_id = {}
    with tempfile.TemporaryDirectory(prefix='sp_eval_') as tmpdir:
        old_config_db = config.DB_PATH
        old_db_path = database.DB_PATH
        try:
            for idx, (setup_name, group) in enumerate(by_setup.items()):
                sandbox_db = os.path.join(tmpdir, f'eval_{idx}.db')
                config.DB_PATH = sandbox_db
                database.DB_PATH = sandbox_db
                database.init_db()
                _apply_fixture(setup_name or None)
                for case in group:
                    history = []
                    result = None
                    for turn in case['turns']:
                        user_text = turn['user']
                        result = support_knowledge.answer_with_model(
                            model_dict, threshold, fallback, user_text, history, model_version=0
                        )
                        history.append(dict(user_text=user_text, answer=result['answer']))
                    results_by_id[case['id']] = _check_case_result(case, result)
        finally:
            config.DB_PATH = old_config_db
            database.DB_PATH = old_db_path

    results = [results_by_id[case['id']] for case in cases]
    passed = sum(1 for item in results if item['passed'])
    total = len(results) or 1
    pos_cases = [c for c in cases if c.get('expect_matched', True)]
    neg_cases = [c for c in cases if not c.get('expect_matched', True)]
    tp = sum(1 for c in pos_cases if results_by_id[c['id']]['passed'])
    fn = len(pos_cases) - tp
    tn = sum(1 for c in neg_cases if results_by_id[c['id']]['passed'])
    fp = len(neg_cases) - tn
    pos_f1 = (2 * tp / (2 * tp + fp + fn)) if (2 * tp + fp + fn) else 1.0
    neg_f1 = (2 * tn / (2 * tn + fn + fp)) if (2 * tn + fn + fp) else 1.0
    suite_macro_f1 = round((pos_f1 + neg_f1) / 2, 4) if (pos_cases and neg_cases) else round(pos_f1, 4)
    return dict(
        name=suite.get('name', 'suite'),
        total=len(results),
        passed=passed,
        failed=len(results) - passed,
        pass_rate=round(passed / total, 4),
        macro_f1=suite_macro_f1,
        failures=[item for item in results if not item['passed']],
        cases={item['id']: item['passed'] for item in results},
    )


def evaluate_candidate(documents, threshold=0.55, fallback=None, active_model=None):
    fallback = fallback or support_knowledge.DEFAULT_FALLBACK
    intents_suite = load_suite(INTENTS_EVAL_PATH)
    facts_suite = load_suite(FACTS_EVAL_PATH)

    leaks = check_leakage(documents, (intents_suite, facts_suite))
    candidate_model = support_model.train(documents)
    loo = evaluate_loo(documents, threshold)
    heldout_intents = evaluate_suite(candidate_model, threshold, fallback, intents_suite)
    heldout_facts = evaluate_suite(candidate_model, threshold, fallback, facts_suite)

    regressions = []
    improvements = []
    if active_model is not None:
        active_intents = evaluate_suite(active_model, threshold, fallback, intents_suite)
        active_facts = evaluate_suite(active_model, threshold, fallback, facts_suite)
        for suite_name, cand_map, act_map in (
            ('support_intents_followup', heldout_intents['cases'], active_intents['cases']),
            ('support_facts_privacy', heldout_facts['cases'], active_facts['cases']),
        ):
            for case_id, cand_ok in cand_map.items():
                act_ok = act_map.get(case_id, False)
                if act_ok and not cand_ok:
                    regressions.append(f'{suite_name}:{case_id}')
                elif cand_ok and not act_ok:
                    improvements.append(f'{suite_name}:{case_id}')

    gate_failures = []
    if leaks:
        gate_failures.append(f'rò rỉ {len(leaks)} câu kiểm thử độc lập vào tập huấn luyện')
    if heldout_facts['pass_rate'] < 1.0:
        gate_failures.append(f"bộ nghiệp vụ & riêng tư đạt {heldout_facts['passed']}/{heldout_facts['total']}")
    if heldout_intents['pass_rate'] < 0.85:
        gate_failures.append(f"bộ diễn đạt & hội thoại đạt {heldout_intents['passed']}/{heldout_intents['total']} (<85%)")
    if regressions:
        gate_failures.append(f'hồi quy {len(regressions)} ca so với mô hình đang chạy: {", ".join(regressions[:5])}')

    return dict(
        leakage_count=len(leaks),
        leaks=leaks,
        loo=loo,
        heldout_intents={k: v for k, v in heldout_intents.items() if k != 'cases'},
        heldout_facts={k: v for k, v in heldout_facts.items() if k != 'cases'},
        comparison=dict(
            compared_with_active=active_model is not None,
            regressions=len(regressions),
            regression_cases=regressions,
            improvements=len(improvements),
            improvement_cases=improvements,
        ),
        passed_gate=not gate_failures,
        gate_failures=gate_failures,
    )


def main():
    parser = argparse.ArgumentParser(description='Đánh giá độc lập chất lượng chatbot Smart Parking.')
    parser.add_argument('--file', help='Đánh giá trực tiếp từ file JSON kiến thức thay vì CSDL hiện tại')
    parser.add_argument('--threshold', type=float, help='Ghi đè ngưỡng tin cậy (mặc định đọc từ CSDL hoặc 0.55)')
    parser.add_argument('--json', action='store_true', help='Xuất báo cáo dạng JSON')
    args = parser.parse_args()

    if args.file:
        raw = json.loads(Path(args.file).read_text(encoding='utf-8'))
        items = raw.get('documents') if isinstance(raw, dict) else raw
        documents = [
            dict(support_knowledge.validate(item), id=idx)
            for idx, item in enumerate(items, 1)
            if item.get('enabled', True)
        ]
        threshold = args.threshold or 0.55
        fallback = support_knowledge.DEFAULT_FALLBACK
        active_model = None
    else:
        database.init_db()
        st = support_knowledge.status()
        documents = [doc for doc in support_knowledge.list_documents() if doc['enabled']]
        threshold = args.threshold or st['threshold']
        fallback = st['fallback']
        with support_knowledge.connection() as conn:
            row = conn.execute(
                'SELECT payload FROM support_ai_models WHERE id=?',
                (st['model']['id'] if st['model'] else None,),
            ).fetchone()
            active_model = json.loads(row['payload']) if row else None

    report = evaluate_candidate(documents, threshold=threshold, fallback=fallback, active_model=active_model)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        loo = report['loo']
        hi = report['heldout_intents']
        hf = report['heldout_facts']
        cmp_info = report['comparison']
        print(f'=== ĐÁNH GIÁ ĐỘC LẬP CHATBOT SMART PARKING (ngưỡng {threshold}) ===')
        print(f'- Rò rỉ dữ liệu kiểm thử : {report["leakage_count"]} câu')
        print(f'- Leave-One-Out (mẫu train): {loo["correct"]}/{loo["sample_count"]} ({loo["accuracy"]:.1%}) '
              f'| Độ chuẩn: {loo["precision"]:.1%} | Macro-F1: {loo["macro_f1"]:.1%}')
        print(f'- Tập độc lập #1 (hội thoại): {hi["passed"]}/{hi["total"]} ({hi["pass_rate"]:.1%}) | Macro-F1: {hi["macro_f1"]:.1%}')
        for fail in hi['failures']:
            print(f'    ! [{fail["id"]}] {", ".join(fail["failures"])}')
        print(f'- Tập độc lập #2 (nghiệp vụ/riêng tư): {hf["passed"]}/{hf["total"]} ({hf["pass_rate"]:.1%}) | Macro-F1: {hf["macro_f1"]:.1%}')
        for fail in hf['failures']:
            print(f'    ! [{fail["id"]}] {", ".join(fail["failures"])}')
        if cmp_info['compared_with_active']:
            print(f'- So với mô hình đang chạy : hồi quy {cmp_info["regressions"]} ca | cải thiện {cmp_info["improvements"]} ca')
        verdict = 'ĐẠT KIỂM ĐỊNH' if report['passed_gate'] else 'CHƯA ĐẠT: ' + '; '.join(report['gate_failures'])
        print(f'=> Kết luận: {verdict}')
    return 0 if report['passed_gate'] else 1


if __name__ == '__main__':
    sys.exit(main())
