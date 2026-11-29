"""Admin-curated local corpus, candidate evaluation, and atomic versioned training in SQLite."""
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re

import database
import support_model
import support_live
import support_pricing

DEFAULT_FALLBACK = ('Tôi chưa có đủ kiến thức để trả lời câu hỏi này. Bạn hãy nêu rõ chức năng cần hỗ trợ '
                    '(xe vào/ra, vé tháng, hóa đơn, bảng giá) hoặc chọn Chat với đội ngũ. '
                    'Tôi có thể kiểm tra số chỗ trống hiện tại và hướng dẫn sử dụng; không thay đổi dữ liệu vận hành.')
MAX_DOCUMENTS = 300
CLARIFY_PREFIX = 'Câu hỏi của bạn gần với hai chủ đề: «'
REPEAT_PHRASES = {
    'noi ro hon', 'chi tiet hon', 'huong dan lai', 'giai thich ro hon',
    'noi cu the hon', 'huong dan cu the hon', 'chi ro hon', 'nhac lai giup',
}


class KnowledgeError(ValueError):
    pass


@contextmanager
def connection(write=False):
    conn = database.get_connection()
    try:
        if write:
            conn.execute('BEGIN IMMEDIATE')
        yield conn
        if write:
            conn.commit()
    except Exception:
        if write:
            conn.rollback()
        raise
    finally:
        conn.close()


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def data_fingerprint(documents, threshold):
    canonical = [
        dict(
            id=doc['id'],
            title=doc['title'],
            questions=[support_model.normalize(q) for q in doc['questions']],
            answer=doc['answer'],
        )
        for doc in sorted(documents, key=lambda d: d['id'])
    ]
    blob = encoded(dict(algorithm=support_model.ALGORITHM, threshold=round(float(threshold), 4), documents=canonical))
    return hashlib.sha256(blob.encode('utf-8')).hexdigest()


def clean_text(value, label, maximum):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum or '\x00' in value:
        raise KnowledgeError(f'{label} phải có từ 1 đến {maximum:,} ký tự.')
    return value.strip()


def validate(data):
    if not isinstance(data, dict):
        raise KnowledgeError('Mục kiến thức chưa hợp lệ.')
    title = clean_text(data.get('title'), 'Tiêu đề', 120)
    answer_text = clean_text(data.get('answer'), 'Câu trả lời', 6000)
    questions = data.get('questions')
    if not isinstance(questions, list) or not 1 <= len(questions) <= 12:
        raise KnowledgeError('Mỗi mục cần từ 1 đến 12 cách hỏi.')
    questions = [clean_text(item, 'Cách hỏi', 200) for item in questions]
    if not isinstance(data.get('enabled', True), bool):
        raise KnowledgeError('Trạng thái mục kiến thức chưa hợp lệ.')
    return dict(title=title, questions=questions, answer=answer_text, enabled=data.get('enabled', True))


def document(row):
    return dict(id=row['id'], title=row['title'], questions=json.loads(row['questions']),
                answer=row['answer'], enabled=bool(row['enabled']), updated_at=row['updated_at'])


def _activate_payload(conn, actor_id, revision, doc_count, sample_count, payload):
    fingerprint = hashlib.sha256(payload.encode('utf-8')).hexdigest()
    cursor = conn.execute(
        'INSERT INTO support_ai_models(trained_at,trained_by,revision,document_count,sample_count,fingerprint,payload) '
        'VALUES (?,?,?,?,?,?,?)',
        (datetime.now().isoformat(), actor_id, revision, doc_count, sample_count, fingerprint, payload),
    )
    model_id = cursor.lastrowid
    conn.execute('UPDATE support_ai_state SET active_model=? WHERE id=1', (model_id,))
    # Retain the latest five snapshots without unbounded database growth.
    conn.execute('DELETE FROM support_ai_models WHERE id NOT IN (SELECT id FROM support_ai_models ORDER BY id DESC LIMIT 5)')
    return model_id


def _train(conn, actor_id):
    state = conn.execute('SELECT * FROM support_ai_state WHERE id=1').fetchone()
    documents = [document(row) for row in conn.execute('SELECT * FROM support_ai_knowledge WHERE enabled=1 ORDER BY id')]
    try:
        model = support_model.train(documents)
    except ValueError as error:
        raise KnowledgeError(str(error)) from None
    payload = encoded(model)
    return _activate_payload(conn, actor_id, state['revision'], len(documents), len(model['samples']), payload)


def initialize():
    with connection(write=True) as conn:
        # Retire old credentials without decrypting them or reading provider environment variables.
        conn.execute("DELETE FROM settings WHERE key IN ('support:ai','support:gemini')")
        if conn.execute('SELECT 1 FROM support_ai_state WHERE id=1').fetchone():
            return
        conn.execute('INSERT INTO support_ai_state(id,name,enabled,threshold,fallback) VALUES (1,?,1,0.55,?)',
                     ('Smart Parking AI nội bộ', DEFAULT_FALLBACK))
        path = Path(__file__).resolve().parents[1] / 'assets' / 'support_knowledge.json'
        for item in json.loads(path.read_text(encoding='utf-8')):
            _insert(conn, validate(item), None)
        _train(conn, None)


def _insert(conn, item, actor_id):
    return conn.execute('INSERT INTO support_ai_knowledge(title,questions,answer,enabled,updated_at,updated_by) VALUES (?,?,?,?,?,?)',
                        (item['title'], encoded(item['questions']), item['answer'], int(item['enabled']),
                         datetime.now().isoformat(), actor_id)).lastrowid


def status():
    with connection() as conn:
        state = dict(conn.execute('SELECT * FROM support_ai_state WHERE id=1').fetchone())
        model = conn.execute('SELECT id,trained_at,revision,document_count,sample_count,fingerprint FROM support_ai_models WHERE id=?',
                              (state['active_model'],)).fetchone()
        count = conn.execute('SELECT COUNT(*),COALESCE(SUM(enabled),0) FROM support_ai_knowledge').fetchone()
        pending_fb = conn.execute("SELECT COUNT(*) FROM support_ai_feedback WHERE status='pending'").fetchone()[0]
        latest_cand = conn.execute(
            'SELECT id,created_at,revision,document_count,sample_count,data_fingerprint,loo_accuracy,'
            'intent_eval_rate,fact_eval_rate,regressions,status,promoted_model_id '
            'FROM support_ai_candidates ORDER BY id DESC LIMIT 1'
        ).fetchone()
    return dict(
        name=state['name'], enabled=bool(state['enabled']), configured=bool(state['enabled'] and model),
        threshold=state['threshold'], fallback=state['fallback'], provider='local', source='local',
        algorithm=support_model.ALGORITHM, knowledge_count=count[0], enabled_count=count[1],
        needs_training=not model or model['revision'] != state['revision'],
        model=dict(model) if model else None,
        pending_feedback_count=pending_fb,
        latest_candidate=dict(latest_cand) if latest_cand else None,
    )


def settings(data):
    name = clean_text(data.get('name'), 'Tên trợ lý', 80)
    fallback = clean_text(data.get('fallback'), 'Câu trả lời khi chưa biết', 1200)
    enabled, threshold = data.get('enabled'), data.get('threshold')
    if not isinstance(enabled, bool) or isinstance(threshold, bool) or not isinstance(threshold, (float, int)) or not math.isfinite(threshold) or not 0.35 <= threshold <= 0.95:
        raise KnowledgeError('Chọn trạng thái hợp lệ và ngưỡng tin cậy từ 0.35 đến 0.95.')
    with connection(write=True) as conn:
        conn.execute('UPDATE support_ai_state SET name=?,enabled=?,threshold=?,fallback=? WHERE id=1',
                     (name, int(enabled), threshold, fallback))
    return status()


def list_documents():
    with connection() as conn:
        return [document(row) for row in conn.execute('SELECT * FROM support_ai_knowledge ORDER BY id DESC')]


def save_document(data, actor_id):
    item = validate(data)
    item_id = data.get('id')
    if item_id is not None and (type(item_id) is not int or item_id < 1 or item_id > 9223372036854775807):
        raise KnowledgeError('Mã mục kiến thức chưa hợp lệ.')
    with connection(write=True) as conn:
        if item_id is None:
            if conn.execute('SELECT COUNT(*) FROM support_ai_knowledge').fetchone()[0] >= MAX_DOCUMENTS:
                raise KnowledgeError('Kho kiến thức có tối đa 300 mục.')
            item_id = _insert(conn, item, actor_id)
        else:
            result = conn.execute('UPDATE support_ai_knowledge SET title=?,questions=?,answer=?,enabled=?,updated_at=?,updated_by=? WHERE id=?',
                                  (item['title'], encoded(item['questions']), item['answer'], int(item['enabled']),
                                   datetime.now().isoformat(), actor_id, item_id))
            if result.rowcount != 1:
                raise KnowledgeError('Không tìm thấy mục kiến thức.')
        conn.execute('UPDATE support_ai_state SET revision=revision+1 WHERE id=1')
    return item_id


def delete_document(item_id):
    if type(item_id) is not int or not 1 <= item_id <= 9223372036854775807:
        raise KnowledgeError('Mã mục kiến thức chưa hợp lệ.')
    with connection(write=True) as conn:
        if conn.execute('DELETE FROM support_ai_knowledge WHERE id=?', (item_id,)).rowcount != 1:
            raise KnowledgeError('Không tìm thấy mục kiến thức.')
        conn.execute('UPDATE support_ai_state SET revision=revision+1 WHERE id=1')


def train(actor_id):
    with connection(write=True) as conn:
        _train(conn, actor_id)
    return status()


def list_candidates(limit=10):
    limit = max(1, min(int(limit or 10), 50))
    with connection() as conn:
        rows = conn.execute(
            'SELECT id,created_at,created_by,revision,base_model_id,document_count,sample_count,'
            'data_fingerprint,loo_accuracy,intent_eval_rate,fact_eval_rate,regressions,status,'
            'promoted_model_id,report_json FROM support_ai_candidates ORDER BY id DESC LIMIT ?',
            (limit,),
        ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        item['report'] = json.loads(item.pop('report_json'))
        items.append(item)
    return items


def train_candidate(actor_id=None, force=False):
    """Build and evaluate a separate candidate without overwriting active_model."""
    import evaluate_chatbot

    with connection() as conn:
        state = dict(conn.execute('SELECT * FROM support_ai_state WHERE id=1').fetchone())
        documents = [document(row) for row in conn.execute('SELECT * FROM support_ai_knowledge WHERE enabled=1 ORDER BY id')]
        active_row = conn.execute('SELECT * FROM support_ai_models WHERE id=?', (state['active_model'],)).fetchone()
        latest_cand = conn.execute(
            'SELECT id,data_fingerprint,status FROM support_ai_candidates ORDER BY id DESC LIMIT 1'
        ).fetchone()

    fp = data_fingerprint(documents, state['threshold'])
    try:
        candidate_model = support_model.train(documents)
    except ValueError as error:
        raise KnowledgeError(str(error)) from None
    payload = encoded(candidate_model)
    payload_fp = hashlib.sha256(payload.encode('utf-8')).hexdigest()

    if not force:
        if active_row and active_row['fingerprint'] == payload_fp and active_row['revision'] == state['revision']:
            return dict(
                skipped=True,
                reason='unchanged_fingerprint',
                data_fingerprint=fp,
                document_count=len(documents),
                sample_count=len(candidate_model['samples']),
                active_changed=False,
                status=status(),
            )
        if latest_cand and latest_cand['data_fingerprint'] == fp and latest_cand['status'] == 'candidate':
            existing = next((c for c in list_candidates(5) if c['id'] == latest_cand['id']), None)
            return dict(
                skipped=True,
                reason='candidate_already_evaluated',
                candidate=existing,
                data_fingerprint=fp,
                document_count=len(documents),
                sample_count=len(candidate_model['samples']),
                active_changed=False,
                status=status(),
            )

    active_model = json.loads(active_row['payload']) if active_row else None
    report = evaluate_chatbot.evaluate_candidate(
        documents=documents,
        threshold=state['threshold'],
        fallback=state['fallback'],
        active_model=active_model,
    )

    with connection(write=True) as conn:
        cursor = conn.execute(
            'INSERT INTO support_ai_candidates(created_at,created_by,revision,base_model_id,document_count,'
            'sample_count,data_fingerprint,loo_accuracy,intent_eval_rate,fact_eval_rate,regressions,status,'
            'report_json,payload) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (
                datetime.now().isoformat(), actor_id, state['revision'],
                active_row['id'] if active_row else None,
                len(documents), len(candidate_model['samples']), fp,
                report['loo']['accuracy'],
                report['heldout_intents']['pass_rate'],
                report['heldout_facts']['pass_rate'],
                report['comparison']['regressions'],
                'candidate',
                encoded(report),
                payload,
            ),
        )
        cand_id = cursor.lastrowid
        conn.execute(
            "DELETE FROM support_ai_candidates WHERE status<>'promoted' "
            "AND id NOT IN (SELECT id FROM support_ai_candidates ORDER BY id DESC LIMIT 15)"
        )

    return dict(
        skipped=False,
        candidate_id=cand_id,
        document_count=len(documents),
        sample_count=len(candidate_model['samples']),
        data_fingerprint=fp,
        report=report,
        passed_gate=report['passed_gate'],
        active_changed=False,
        status=status(),
    )


def promote_candidate(candidate_id, actor_id=None, allow_regressions=False):
    if type(candidate_id) is not int or not 1 <= candidate_id <= 9223372036854775807:
        raise KnowledgeError('Mã ứng viên chưa hợp lệ.')
    with connection(write=True) as conn:
        cand = conn.execute('SELECT * FROM support_ai_candidates WHERE id=?', (candidate_id,)).fetchone()
        if cand is None:
            raise KnowledgeError('Không tìm thấy mô hình ứng viên.')
        report = json.loads(cand['report_json'])
        if not allow_regressions and not report.get('passed_gate', False):
            reasons = ', '.join(report.get('gate_failures') or ['chưa đạt tiêu chí kiểm định'])
            conn.execute("UPDATE support_ai_candidates SET status='rejected' WHERE id=? AND status='candidate'", (candidate_id,))
            raise KnowledgeError(f'Ứng viên #{candidate_id} chưa đạt kiểm định ({reasons}); giữ nguyên mô hình đang chạy.')
        model_id = _activate_payload(
            conn, actor_id, cand['revision'], cand['document_count'], cand['sample_count'], cand['payload']
        )
        conn.execute(
            "UPDATE support_ai_candidates SET status='promoted',promoted_model_id=? WHERE id=?",
            (model_id, candidate_id),
        )
    return dict(
        promoted=True,
        active_changed=True,
        candidate_id=candidate_id,
        model_id=model_id,
        status=status(),
    )


def import_documents(data, actor_id):
    items = data.get('documents')
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_DOCUMENTS:
        raise KnowledgeError('Tệp JSON cần có danh sách documents từ 1 đến 300 mục.')
    items = [validate(item) for item in items]
    with connection(write=True) as conn:
        titles = [row[0].casefold() for row in conn.execute('SELECT title FROM support_ai_knowledge')]
        existing = set(titles)
        if len(titles) + len(items) > MAX_DOCUMENTS:
            raise KnowledgeError('Kho kiến thức có tối đa 300 mục.')
        for item in items:
            if item['title'].casefold() in existing:
                raise KnowledgeError('Tiêu đề đã tồn tại: ' + item['title'])
            existing.add(item['title'].casefold())
            _insert(conn, item, actor_id)
        conn.execute('UPDATE support_ai_state SET revision=revision+1 WHERE id=1')
    return len(items)


def _resolve_clarification_choice(text, history, model_dict):
    if not history:
        return None
    prev_answer = history[-1].get('answer', '')
    if not isinstance(prev_answer, str) or not prev_answer.startswith(CLARIFY_PREFIX):
        return None
    titles = re.findall(r'«([^»]+)»', prev_answer)
    if len(titles) < 2:
        return None
    norm = support_model.normalize(text)
    selected_title = None
    if norm in ('1', 'muc 1', 'muc dau', 'cai dau', 'chu de 1', 'chu de dau') or norm == support_model.normalize(titles[0]):
        selected_title = titles[0]
    elif norm in ('2', 'muc 2', 'muc sau', 'cai thu hai', 'cai sau', 'chu de 2') or norm == support_model.normalize(titles[1]):
        selected_title = titles[1]
    elif len(norm.split()) >= 2:
        in_first = norm in support_model.normalize(titles[0])
        in_second = norm in support_model.normalize(titles[1])
        if in_first and not in_second:
            selected_title = titles[0]
        elif in_second and not in_first:
            selected_title = titles[1]
    if not selected_title:
        return None
    doc = next((d for d in model_dict['documents'] if d['title'] == selected_title), None)
    if doc is None:
        return None
    return dict(matched=True, confidence=1.0, title=doc['title'], answer=doc['answer'], source='knowledge')


def answer_with_model(model_dict, threshold, fallback, text, history=(), model_version=None):
    # Explicit repeat/elaboration requests reuse the user's own previous non-repeat question.
    if support_model.normalize(text) in REPEAT_PHRASES and history:
        prior = next(
            (turn['user_text'] for turn in reversed(history) if support_model.normalize(turn['user_text']) not in REPEAT_PHRASES),
            history[-1]['user_text'],
        )
        text = prior

    clarified = _resolve_clarification_choice(text, history, model_dict)
    if clarified is not None:
        return dict(clarified, model_version=model_version)

    live_result = support_pricing.answer(text, history)
    if live_result is None:
        live_result = support_live.answer(text, history)
    if live_result is not None:
        return dict(live_result, model_version=model_version)

    norm = support_model.normalize(text)
    has_followup_marker = bool(history) and bool(
        re.search(r'^(?:the\s+con|vay\s+con|con\s+ve|the\s+ve|vay\s+ve|con)\b', norm)
        or re.search(r'\bthi\s+sao$', norm)
    )
    stripped = support_model.strip_discourse_followup(text) if history else ''
    can_use_stripped = bool(stripped and stripped != norm and support_model.features(stripped))

    if has_followup_marker and can_use_stripped:
        result = support_model.predict(model_dict, stripped, threshold)
        if not result['matched'] and not result.get('ambiguous_titles'):
            result = support_model.predict(model_dict, text, threshold)
    else:
        result = support_model.predict(model_dict, text, threshold)
        if not result['matched'] and not result.get('ambiguous_titles') and can_use_stripped:
            alt = support_model.predict(model_dict, stripped, threshold)
            if alt['matched'] or alt.get('ambiguous_titles'):
                result = alt

    if result.get('ambiguous_titles'):
        t1, t2 = result['ambiguous_titles'][:2]
        clarify_msg = f'{CLARIFY_PREFIX}{t1}» và «{t2}». Bạn muốn xem hướng dẫn mục nào trước?'
        result.update(answer=clarify_msg, clarification=True, model_version=model_version, source='knowledge')
        return result

    result.update(answer=result['answer'] or fallback, model_version=model_version, source='knowledge')
    return result


def answer(text, history=()):
    with connection() as conn:
        state = conn.execute('SELECT * FROM support_ai_state WHERE id=1').fetchone()
        if not state['enabled']:
            raise KnowledgeError('Trợ lý AI nội bộ đang tắt. Bạn có thể chọn Chat với đội ngũ.')
        row = conn.execute('SELECT id,payload FROM support_ai_models WHERE id=?', (state['active_model'],)).fetchone()
    if row is None:
        raise KnowledgeError('Chưa có mô hình nội bộ. Quản trị viên cần huấn luyện kho kiến thức.')
    return answer_with_model(
        json.loads(row['payload']), state['threshold'], state['fallback'], text, history, model_version=row['id']
    )
