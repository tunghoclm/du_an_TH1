"""
train_chatbot.py
Huấn luyện, duyệt góp ý và kiểm định ứng viên cho chatbot hỗ trợ nội bộ Smart Parking.

Quy trình chuẩn (theo cơ chế ứng viên & kiểm định độc lập):
  1. Khởi tạo CSDL (nếu chưa có).
  2. Đồng bộ file JSON -> bảng support_ai_knowledge (mặc định không ghi đè chỉnh sửa của admin).
  3. Kiểm tra fingerprint dữ liệu: nếu không đổi so với mô hình đang chạy thì bỏ qua (trừ --force).
  4. Tạo ứng viên riêng (support_ai_candidates), chạy Leave-One-Out + 2 bộ kiểm thử độc lập
     (support_intents_followup & support_facts_privacy) + so sánh hồi quy với mô hình đang chạy.
  5. Chỉ kích hoạt mô hình mới khi đạt cổng kiểm định và đạt --min-accuracy (trừ khi dùng --candidate-only).

Cách chạy:
  python py/train_chatbot.py                           # đồng bộ + tạo ứng viên + kiểm định + kích hoạt nếu đạt
  python py/train_chatbot.py --candidate-only          # chỉ huấn luyện & đánh giá ứng viên, giữ nguyên active_model
  python py/train_chatbot.py --promote 3               # kích hoạt ứng viên #3 đã vượt cổng kiểm định
  python py/train_chatbot.py --force                   # ép tạo ứng viên mới dù fingerprint không đổi
  python py/train_chatbot.py --eval-only               # chỉ đánh giá file JSON trên LOO + 2 tập độc lập, không ghi DB
  python py/train_chatbot.py --list-feedback           # xem góp ý chờ duyệt (đã làm sạch thông tin riêng tư)
  python py/train_chatbot.py --approve-feedback 1 --topic-id 2 --question "Cách nhận xe vào cổng"
  python py/train_chatbot.py --reject-feedback 1       # từ chối mục góp ý #1
  python py/train_chatbot.py --ask "Xe vào thế nào?"   # hỏi thử trên mô hình đang chạy
"""
import argparse
import json
import os
import sys
import time
from collections import Counter

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

PY_DIR = os.path.dirname(os.path.abspath(__file__))
if PY_DIR not in sys.path:
    sys.path.insert(0, PY_DIR)

import database           # noqa: E402
import evaluate_chatbot   # noqa: E402
import support_feedback   # noqa: E402
import support_knowledge  # noqa: E402
import support_model      # noqa: E402

DEFAULT_FILE = os.path.join(os.path.dirname(PY_DIR), 'assets', 'support_knowledge.json')


def load_file(path):
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    items = data.get('documents') if isinstance(data, dict) else data
    if not isinstance(items, list) or not items:
        raise support_knowledge.KnowledgeError('File JSON cần là danh sách mục kiến thức hoặc {"documents": [...]}.')
    cleaned, titles = [], set()
    for index, item in enumerate(items, 1):
        try:
            item = support_knowledge.validate(item)
        except support_knowledge.KnowledgeError as error:
            raise support_knowledge.KnowledgeError(f'Mục #{index}: {error}') from None
        key = item['title'].casefold()
        if key in titles:
            raise support_knowledge.KnowledgeError(f'Tiêu đề bị trùng trong file: {item["title"]}')
        titles.add(key)
        cleaned.append(item)
    return cleaned


def sync(items, prune=False, overwrite=False):
    """Đồng bộ file -> DB theo tiêu đề. Trả về (thêm, sửa, tắt)."""
    existing = {doc['title'].casefold(): doc for doc in support_knowledge.list_documents()}
    added = updated = disabled = 0
    for item in items:
        current = existing.pop(item['title'].casefold(), None)
        if current is None:
            support_knowledge.save_document(dict(item), None)
            added += 1
            print(f'  + Thêm  : {item["title"]}')
        elif any(current[k] != item[k] for k in ('title', 'questions', 'answer', 'enabled')):
            if not overwrite:
                print(f'  = Giữ   : {item["title"]} (DB khác file; dùng --overwrite để ghi đè)')
                continue
            support_knowledge.save_document(dict(item, id=current['id']), None)
            updated += 1
            print(f'  ~ Sửa   : {item["title"]}')
    if prune:
        for doc in existing.values():
            if doc['enabled']:
                support_knowledge.save_document(dict(doc, enabled=False), None)
                disabled += 1
                print(f'  - Tắt   : {doc["title"]}')
    return added, updated, disabled


def evaluate(documents, threshold, verbose=True):
    """Leave-one-out: che từng câu hỏi mẫu và để mô hình đoán từ các câu còn lại."""
    loo = evaluate_chatbot.evaluate_loo(documents, threshold)
    if verbose:
        print(f'  Mẫu duy nhất: {loo["sample_count"]} | Đúng: {loo["correct"]} | Sai chủ đề: {loo["wrong"]} '
              f'| Không chắc: {loo["unmatched"]}')
        print(f'  Độ chính xác (LOO): {loo["accuracy"]:.1%} | Độ chuẩn khi đã trả lời: {loo["precision"]:.1%}')
        for item in loo['confusions']:
            print(f'    ! "{item["question"]}" thuộc [{item["expected"]}] nhưng bị nhận thành [{item["got"]}]')
    return loo['accuracy'], loo['precision']


def _print_candidate_report(report):
    loo = report['loo']
    hi = report['heldout_intents']
    hf = report['heldout_facts']
    cmp_info = report['comparison']
    print(f'  - Rò rỉ tập kiểm thử       : {report["leakage_count"]} câu')
    print(f'  - LOO trên tập train       : {loo["correct"]}/{loo["sample_count"]} ({loo["accuracy"]:.1%}) | Macro-F1: {loo.get("macro_f1", 0.0):.1%}')
    print(f'  - Kiểm thử độc lập #1 (hội thoại): {hi["passed"]}/{hi["total"]} ({hi["pass_rate"]:.1%}) | Macro-F1: {hi.get("macro_f1", 0.0):.1%}')
    print(f'  - Kiểm thử độc lập #2 (nghiệp vụ/riêng tư): {hf["passed"]}/{hf["total"]} ({hf["pass_rate"]:.1%}) | Macro-F1: {hf.get("macro_f1", 0.0):.1%}')
    if cmp_info['compared_with_active']:
        print(f'  - So với active model      : hồi quy {cmp_info["regressions"]} ca | cải thiện {cmp_info["improvements"]} ca')
    for reason in report.get('gate_failures', []):
        print(f'    ! Chưa đạt: {reason}')


def run_once(args):
    print(f'[{time.strftime("%H:%M:%S")}] Đọc kiến thức: {args.file}')
    items = load_file(args.file)
    st = support_knowledge.status()
    threshold = st['threshold']

    if args.eval_only:
        docs = [dict(item, id=i) for i, item in enumerate(items, 1) if item['enabled']]
        print('Đánh giá độc lập (không ghi CSDL):')
        report = evaluate_chatbot.evaluate_candidate(docs, threshold=threshold, fallback=st['fallback'])
        _print_candidate_report(report)
        return report['passed_gate'] and report['loo']['accuracy'] >= args.min_accuracy

    print('Đồng bộ vào CSDL:')
    added, updated, disabled = sync(items, prune=args.prune, overwrite=args.overwrite)
    if not (added or updated or disabled):
        print('  (không có thay đổi từ file JSON)')

    cand_result = support_knowledge.train_candidate(None, force=args.force)
    if cand_result['skipped']:
        active_id = cand_result['status']['model']['id'] if cand_result['status']['model'] else None
        print(f'Bỏ qua huấn luyện ({cand_result["reason"]}): {cand_result["document_count"]} mục, '
              f'{cand_result["sample_count"]} mẫu duy nhất, fingerprint {cand_result["data_fingerprint"][:12]}… '
              f'| Active model #{active_id} giữ nguyên.')
        return True

    cand_id = cand_result['candidate_id']
    report = cand_result['report']
    loo_acc = report['loo']['accuracy']
    print(f'Đã tạo ứng viên #{cand_id} ({cand_result["document_count"]} mục, '
          f'{cand_result["sample_count"]} mẫu duy nhất, fingerprint {cand_result["data_fingerprint"][:12]}…):')
    _print_candidate_report(report)

    if args.candidate_only:
        active_id = cand_result['status']['model']['id'] if cand_result['status']['model'] else None
        print(f'ℹ Chế độ --candidate-only: đã lưu ứng viên #{cand_id}, CHƯA thay đổi active model (#{active_id}).')
        return report['passed_gate'] and loo_acc >= args.min_accuracy

    if not report['passed_gate']:
        active_id = cand_result['status']['model']['id'] if cand_result['status']['model'] else None
        print(f'✖ Ứng viên #{cand_id} không vượt cổng kiểm định — giữ nguyên active model #{active_id}.')
        return False

    if loo_acc < args.min_accuracy:
        active_id = cand_result['status']['model']['id'] if cand_result['status']['model'] else None
        print(f'✖ Độ chính xác LOO {loo_acc:.1%} < yêu cầu {args.min_accuracy:.0%} — giữ nguyên active model #{active_id}.')
        return False

    promoted = support_knowledge.promote_candidate(cand_id, None)
    model = promoted['status']['model']
    print(f'✔ Đã kích hoạt ứng viên #{cand_id} -> active model #{model["id"]} ({promoted["status"]["algorithm"]}): '
          f'{model["document_count"]} mục, {model["sample_count"]} mẫu duy nhất, lúc {model["trained_at"][:19]}')
    return True


def handle_feedback_cli(args):
    if args.list_feedback:
        data = support_feedback.list_feedback()
        print(f'Góp ý: chờ duyệt={data["counts"]["pending"]} | đã duyệt={data["counts"]["approved"]} | từ chối={data["counts"]["rejected"]}')
        for item in data['items']:
            redacted = ' [đã ẩn PII]' if item['pii_redacted'] else ''
            note = f' | ghi chú: {item["scrubbed_note"]}' if item['scrubbed_note'] else ''
            print(f'  #{item["id"]} [{item["status"]}] ({item["rating"]}){redacted}: "{item["scrubbed_question"]}"{note}')
        return True
    if args.reject_feedback:
        res = support_feedback.review_feedback(args.reject_feedback, None, {'action': 'reject'})
        print(f'Đã từ chối góp ý #{res["feedback"]["id"]}. Kho kiến thức không đổi.')
        return True
    if args.approve_feedback:
        payload = {'action': 'approve'}
        if args.topic_id:
            payload['knowledge_id'] = args.topic_id
        if args.question:
            payload['question'] = args.question
        if args.title:
            payload['title'] = args.title
        if args.answer:
            payload['answer'] = args.answer
        res = support_feedback.review_feedback(args.approve_feedback, None, payload)
        print(f'✔ Đã duyệt góp ý #{res["feedback"]["id"]} vào mục kiến thức #{res["target_knowledge_id"]}. '
              'Chạy lại train_chatbot.py để tạo ứng viên và kiểm định.')
        return True
    return None


def ask(question):
    result = support_knowledge.answer(question)
    print(f'\nHỏi : {question}')
    if result.get('source') == 'knowledge':
        print(f'Khớp: {result.get("title") or "(không khớp)"} | độ tin cậy {result.get("confidence")}')
    print(f'Đáp : {result["answer"]}')


def watch(args):
    print(f'Đang theo dõi {args.file} (mỗi {args.interval}s). Nhấn Ctrl+C để dừng.')
    last = None
    while True:
        try:
            mtime = os.path.getmtime(args.file)
            if mtime != last:
                last = mtime
                try:
                    run_once(args)
                except (support_knowledge.KnowledgeError, json.JSONDecodeError) as error:
                    print(f'  LỖI: {error} — chờ lần sửa file tiếp theo.')
                print('-' * 60)
            time.sleep(args.interval)
        except KeyboardInterrupt:
            print('\nĐã dừng theo dõi.')
            return
        except FileNotFoundError:
            time.sleep(args.interval)


def main():
    parser = argparse.ArgumentParser(description='Huấn luyện, duyệt góp ý và kiểm định ứng viên chatbot Smart Parking.')
    parser.add_argument('--file', default=DEFAULT_FILE, help='File JSON kiến thức (mặc định assets/support_knowledge.json)')
    parser.add_argument('--force', action='store_true', help='Ép tạo ứng viên mới dù fingerprint không đổi')
    parser.add_argument('--candidate-only', action='store_true', help='Chỉ tạo & đánh giá ứng viên, không đổi active model')
    parser.add_argument('--promote', type=int, help='Kích hoạt một ứng viên đã tạo theo ID')
    parser.add_argument('--allow-regressions', action='store_true', help='Cho phép kích hoạt ứng viên dù có cảnh báo (chỉ khi dùng --promote)')
    parser.add_argument('--prune', action='store_true', help='Tắt các mục trong DB không có trong file')
    parser.add_argument('--overwrite', action='store_true', help='Ghi đè mục trùng tiêu đề bằng nội dung trong file')
    parser.add_argument('--min-accuracy', type=float, default=0.0,
                        help='Độ chính xác LOO tối thiểu (0-1) để kích hoạt mô hình mới, vd 0.7')
    parser.add_argument('--eval-only', action='store_true', help='Chỉ đánh giá file, không ghi CSDL')
    parser.add_argument('--watch', action='store_true', help='Theo dõi file và tự train lại khi thay đổi')
    parser.add_argument('--interval', type=float, default=5, help='Chu kỳ kiểm tra file khi --watch (giây)')
    parser.add_argument('--list-feedback', action='store_true', help='Xem danh sách góp ý đã làm sạch thông tin riêng tư')
    parser.add_argument('--approve-feedback', type=int, help='Duyệt mục góp ý theo ID')
    parser.add_argument('--reject-feedback', type=int, help='Từ chối mục góp ý theo ID')
    parser.add_argument('--topic-id', type=int, help='Mã mục kiến thức đích khi duyệt góp ý')
    parser.add_argument('--question', help='Câu hỏi tổng quát đã biên tập sạch khi duyệt góp ý')
    parser.add_argument('--title', help='Tiêu đề mục kiến thức mới khi duyệt góp ý tạo chủ đề mới')
    parser.add_argument('--answer', help='Câu trả lời khi duyệt góp ý')
    parser.add_argument('--ask', action='append', default=[], help='Câu hỏi thử sau khi chạy (lặp lại được)')
    args = parser.parse_args()

    database.init_db()
    if args.watch:
        watch(args)
        return 0
    try:
        fb_handled = handle_feedback_cli(args)
        if fb_handled is not None:
            return 0 if fb_handled else 1
        if args.promote:
            promoted = support_knowledge.promote_candidate(args.promote, None, allow_regressions=args.allow_regressions)
            model = promoted['status']['model']
            print(f'✔ Đã kích hoạt ứng viên #{args.promote} -> active model #{model["id"]} '
                  f'({model["document_count"]} mục, {model["sample_count"]} mẫu duy nhất).')
            return 0
        ok = run_once(args)
        for question in args.ask:
            ask(question)
    except (support_knowledge.KnowledgeError, support_feedback.FeedbackError, json.JSONDecodeError, FileNotFoundError) as error:
        print(f'LỖI: {error}')
        return 1
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
