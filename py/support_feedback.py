"""Reviewed feedback workflow with deterministic PII scrubbing.

Raw conversations, thumbs-up/down ratings, or user notes never enter training
automatically. Only admin-reviewed, privacy-cleaned items can update
support_ai_knowledge.
"""
from datetime import datetime
import json
import re

import database
import support_model

REDACTION_TOKENS = ('[ĐÃ_ẨN_BÍ_MẬT]', '[EMAIL]', '[SĐT]', '[BIỂN_SỐ]', '[MÃ_SỐ]')

_SECRET_RE = re.compile(
    r'(?i)(?:\b(mật\s*khẩu(?:\s*(?:mới|cũ))?|mat\s*khau(?:\s*(?:moi|cu))?|password|passwd|pwd|mã\s*otp|ma\s*otp|otp|token|api[_\s-]*key|secret)'
    r'\s*(?:của\s+tôi\s+là|là|la|[:=])\s*\S+|\b(bearer)\s+[A-Za-z0-9._-]{8,}|\b(?:ghp|gho|github_pat)_[A-Za-z0-9_]{10,})'
)
_EMAIL_RE = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b')
_PHONE_RE = re.compile(r'(?<!\d)(?:\+?84|0)(?:[\s.-]*\d){8,9}(?!\d)')
# Vietnamese license plates (e.g. 51F-123.45, 29A12345, 59-X1 123.45, 30G-4567).
_PLATE_RE = re.compile(
    r'(?i)\b\d{2}-?[A-Z]{1,2}\d?(?:[-\s]+\d{3}(?:\.\d{2}|\d{1,2})|-?\d{4,5})\b'
)
_ID_NUMBER_RE = re.compile(r'\b\d{9,16}\b')


class FeedbackError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def scrub_pii(text):
    """Redact credentials, emails, phone numbers, VN plates, and ID numbers."""
    if not text:
        return '', False
    cleaned = text.strip()
    original = cleaned
    cleaned = _SECRET_RE.sub(
        lambda m: f'{m.group(1) or m.group(2)}: [ĐÃ_ẨN_BÍ_MẬT]' if (m.group(1) or m.group(2)) else '[ĐÃ_ẨN_BÍ_MẬT]',
        cleaned,
    )
    cleaned = _EMAIL_RE.sub('[EMAIL]', cleaned)
    cleaned = _PHONE_RE.sub('[SĐT]', cleaned)
    cleaned = _PLATE_RE.sub('[BIỂN_SỐ]', cleaned)
    cleaned = _ID_NUMBER_RE.sub('[MÃ_SỐ]', cleaned)
    return cleaned, cleaned != original


def has_redaction_placeholder(text):
    return any(token in (text or '') for token in REDACTION_TOKENS)


def _positive_int(value, label='Mã'):
    if isinstance(value, bool):
        raise FeedbackError(f'{label} không hợp lệ.')
    try:
        parsed = int(str(value))
        if not 1 <= parsed <= 9223372036854775807:
            raise ValueError
        return parsed
    except (ValueError, TypeError):
        raise FeedbackError(f'{label} không hợp lệ.') from None


def _row_dict(row):
    return dict(
        id=row['id'],
        turn_id=row['turn_id'],
        rating=row['rating'],
        scrubbed_question=row['scrubbed_question'],
        scrubbed_note=row['scrubbed_note'] or '',
        pii_redacted=bool(row['pii_redacted']),
        status=row['status'],
        target_knowledge_id=row['target_knowledge_id'],
        reviewed_by=row['reviewed_by'],
        reviewed_at=row['reviewed_at'],
        created_at=row['created_at'],
        updated_at=row['updated_at'],
    )


def submit_feedback(user_id, data):
    """Record or update user feedback for one of their own completed AI turns."""
    if not isinstance(data, dict):
        raise FeedbackError('Dữ liệu góp ý chưa hợp lệ.')
    turn_id = _positive_int(data.get('turn_id'), 'Mã lượt trả lời')
    rating = data.get('rating')
    if rating not in ('helpful', 'unhelpful'):
        raise FeedbackError('Đánh giá cần là helpful hoặc unhelpful.')
    note = data.get('note', '')
    if note is None:
        note = ''
    if not isinstance(note, str) or len(note) > 500 or '\x00' in note:
        raise FeedbackError('Ghi chú góp ý tối đa 500 ký tự.')
    note = note.strip()

    conn = database.get_connection()
    try:
        conn.execute('BEGIN IMMEDIATE')
        turn = conn.execute(
            'SELECT id,user_id,user_text,answer,state FROM support_ai_turns WHERE id=? AND user_id=?',
            (turn_id, user_id),
        ).fetchone()
        if turn is None or turn['state'] != 'done':
            raise FeedbackError('Không tìm thấy lượt trả lời AI cần góp ý.', 404)

        existing = conn.execute(
            'SELECT * FROM support_ai_feedback WHERE turn_id=? AND user_id=?',
            (turn_id, user_id),
        ).fetchone()
        if existing and existing['status'] == 'approved':
            raise FeedbackError('Góp ý này đã được quản trị viên duyệt vào kho kiến thức.', 409)

        scrubbed_q, q_redacted = scrub_pii(turn['user_text'])
        scrubbed_n, n_redacted = scrub_pii(note)
        redacted = int(q_redacted or n_redacted)
        now = datetime.now().isoformat()

        if existing:
            conn.execute(
                "UPDATE support_ai_feedback SET rating=?,note=?,scrubbed_question=?,scrubbed_note=?,"
                "pii_redacted=?,status='pending',reviewed_by=NULL,reviewed_at=NULL,updated_at=? WHERE id=?",
                (rating, scrubbed_n or None, scrubbed_q, scrubbed_n or None, redacted, now, existing['id']),
            )
            feedback_id = existing['id']
        else:
            feedback_id = conn.execute(
                "INSERT INTO support_ai_feedback(turn_id,user_id,rating,note,scrubbed_question,scrubbed_note,"
                "pii_redacted,status,created_at,updated_at) VALUES (?,?,?,?,?,?,?,'pending',?,?)",
                (turn_id, user_id, rating, scrubbed_n or None, scrubbed_q, scrubbed_n or None, redacted, now, now),
            ).lastrowid
        row = conn.execute('SELECT * FROM support_ai_feedback WHERE id=?', (feedback_id,)).fetchone()
        conn.commit()
        return _row_dict(row)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def list_feedback(status=None, limit=100):
    if status is not None and status not in ('pending', 'approved', 'rejected'):
        raise FeedbackError('Trạng thái lọc góp ý chưa hợp lệ.')
    if limit is None or limit == '':
        parsed_limit = 100
    elif isinstance(limit, bool):
        raise FeedbackError('Giới hạn danh sách góp ý không hợp lệ.')
    else:
        try:
            parsed_limit = int(limit)
        except (TypeError, ValueError):
            raise FeedbackError('Giới hạn danh sách góp ý không hợp lệ.') from None
    limit = max(1, min(parsed_limit, 300))
    conn = database.get_connection()
    try:
        if status:
            rows = conn.execute(
                'SELECT * FROM support_ai_feedback WHERE status=? ORDER BY id DESC LIMIT ?',
                (status, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                'SELECT * FROM support_ai_feedback ORDER BY id DESC LIMIT ?',
                (limit,),
            ).fetchall()
        counts_raw = conn.execute(
            'SELECT status,COUNT(*) AS c FROM support_ai_feedback GROUP BY status'
        ).fetchall()
        counts = {'pending': 0, 'approved': 0, 'rejected': 0}
        for r in counts_raw:
            counts[r['status']] = r['c']
        return dict(items=[_row_dict(row) for row in rows], counts=counts)
    finally:
        conn.close()


def review_feedback(feedback_id, admin_id, data):
    """Admin review: reject feedback or approve cleaned phrasing into support_ai_knowledge."""
    import support_knowledge

    feedback_id = _positive_int(feedback_id, 'Mã góp ý')
    if not isinstance(data, dict):
        raise FeedbackError('Dữ liệu duyệt góp ý chưa hợp lệ.')
    action = data.get('action')
    if action not in ('approve', 'reject'):
        raise FeedbackError('Hành động duyệt cần là approve hoặc reject.')

    conn = database.get_connection()
    try:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT * FROM support_ai_feedback WHERE id=?', (feedback_id,)).fetchone()
        if row is None:
            raise FeedbackError('Không tìm thấy mục góp ý.', 404)
        now = datetime.now().isoformat()

        if action == 'reject':
            conn.execute(
                "UPDATE support_ai_feedback SET status='rejected',reviewed_by=?,reviewed_at=?,updated_at=? WHERE id=?",
                (admin_id, now, now, feedback_id),
            )
            updated = conn.execute('SELECT * FROM support_ai_feedback WHERE id=?', (feedback_id,)).fetchone()
            conn.commit()
            return dict(feedback=_row_dict(updated), knowledge_updated=False)

        if row['status'] == 'approved':
            raise FeedbackError('Mục góp ý này đã được duyệt trước đó.', 409)

        raw_question = data.get('question') if data.get('question') is not None else row['scrubbed_question']
        try:
            question = support_knowledge.clean_text(raw_question, 'Cách hỏi duyệt', 200)
        except support_knowledge.KnowledgeError as error:
            raise FeedbackError(str(error)) from None

        question, was_scrubbed = scrub_pii(question)
        if was_scrubbed or has_redaction_placeholder(question):
            raise FeedbackError(
                'Câu hỏi vẫn chứa thông tin riêng tư hoặc nhãn ẩn ([BIỂN_SỐ], [SĐT], [EMAIL]...). '
                'Hãy biên tập thành câu hỏi tổng quát trước khi duyệt.'
            )
        if not support_model.features(question):
            raise FeedbackError('Câu hỏi sau khi làm sạch chưa có từ khóa cụ thể để huấn luyện.')

        norm_q = support_model.normalize(question)
        knowledge_id = data.get('knowledge_id')
        if knowledge_id is not None:
            knowledge_id = _positive_int(knowledge_id, 'Mã mục kiến thức')
            target = conn.execute('SELECT * FROM support_ai_knowledge WHERE id=?', (knowledge_id,)).fetchone()
            if target is None:
                raise FeedbackError('Không tìm thấy mục kiến thức đích.', 404)
            # Ensure no duplicate normalized question in another topic.
            for other in conn.execute('SELECT id,title,questions FROM support_ai_knowledge WHERE id<>?', (knowledge_id,)):
                if any(support_model.normalize(q) == norm_q for q in json.loads(other['questions'])):
                    raise FeedbackError(f'Cách hỏi này đã tồn tại ở mục «{other["title"]}».')
            questions = json.loads(target['questions'])
            if all(support_model.normalize(q) != norm_q for q in questions):
                if len(questions) >= 12:
                    raise FeedbackError('Mục kiến thức đích đã đủ 12 cách hỏi tối đa.')
                questions.append(question)
            new_answer = target['answer']
            if data.get('answer') is not None:
                try:
                    new_answer = support_knowledge.clean_text(data.get('answer'), 'Câu trả lời', 6000)
                except support_knowledge.KnowledgeError as error:
                    raise FeedbackError(str(error)) from None
                scrubbed_ans, ans_redacted = scrub_pii(new_answer)
                if ans_redacted or has_redaction_placeholder(scrubbed_ans):
                    raise FeedbackError('Câu trả lời không được chứa thông tin cá nhân hoặc bí mật.')
            conn.execute(
                'UPDATE support_ai_knowledge SET questions=?,answer=?,updated_at=?,updated_by=? WHERE id=?',
                (support_knowledge.encoded(questions), new_answer, now, admin_id, knowledge_id),
            )
            target_id = knowledge_id
        else:
            try:
                item = support_knowledge.validate(dict(
                    title=data.get('title'),
                    questions=[question],
                    answer=data.get('answer'),
                    enabled=data.get('enabled', True),
                ))
            except support_knowledge.KnowledgeError as error:
                raise FeedbackError(str(error)) from None
            scrubbed_ans, ans_redacted = scrub_pii(item['answer'])
            if ans_redacted or has_redaction_placeholder(scrubbed_ans):
                raise FeedbackError('Câu trả lời không được chứa thông tin cá nhân hoặc bí mật.')
            if conn.execute('SELECT COUNT(*) FROM support_ai_knowledge').fetchone()[0] >= support_knowledge.MAX_DOCUMENTS:
                raise FeedbackError('Kho kiến thức có tối đa 300 mục.')
            if conn.execute('SELECT 1 FROM support_ai_knowledge WHERE LOWER(title)=LOWER(?)', (item['title'],)).fetchone():
                raise FeedbackError('Tiêu đề mục kiến thức đã tồn tại; hãy chọn knowledge_id để gắn vào mục sẵn có.')
            for other in conn.execute('SELECT title,questions FROM support_ai_knowledge'):
                if any(support_model.normalize(q) == norm_q for q in json.loads(other['questions'])):
                    raise FeedbackError(f'Cách hỏi này đã tồn tại ở mục «{other["title"]}».')
            target_id = conn.execute(
                'INSERT INTO support_ai_knowledge(title,questions,answer,enabled,updated_at,updated_by) VALUES (?,?,?,?,?,?)',
                (item['title'], support_knowledge.encoded(item['questions']), item['answer'], int(item['enabled']), now, admin_id),
            ).lastrowid

        conn.execute('UPDATE support_ai_state SET revision=revision+1 WHERE id=1')
        conn.execute(
            "UPDATE support_ai_feedback SET status='approved',scrubbed_question=?,target_knowledge_id=?,"
            "reviewed_by=?,reviewed_at=?,updated_at=? WHERE id=?",
            (question, target_id, admin_id, now, now, feedback_id),
        )
        updated = conn.execute('SELECT * FROM support_ai_feedback WHERE id=?', (feedback_id,)).fetchone()
        conn.commit()
        return dict(feedback=_row_dict(updated), knowledge_updated=True, target_knowledge_id=target_id)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
