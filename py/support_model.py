"""Offline Vietnamese question classifier. Pure Python, JSON models, no network or pickle."""
from collections import Counter
import math
import re
import unicodedata

ALGORITHM = 'tfidf-v1'
STOP_WORDS = set('toi minh ban cho hoi xin hay giup voi cua la cac mot nhung duoc va thi ma'.split())


def normalize(text):
    text = unicodedata.normalize('NFKD', text.lower().replace('đ', 'd'))
    return ' '.join(re.findall(r'[a-z0-9]+', ''.join(c for c in text if not unicodedata.combining(c))))


def strip_discourse_followup(text):
    """Strip conversational Vietnamese transition prefixes/suffixes for follow-up topic matching."""
    cleaned = normalize(text)
    cleaned = re.sub(r'^(?:the\s+con|vay\s+con|con\s+ve|the\s+ve|vay\s+ve|con|the|vay)\s+', '', cleaned)
    cleaned = re.sub(r'\s+(?:thi\s+sao|nhu\s+the\s+nao|the\s+nao|ra\s+sao|nhi|vay|a|nha|nhe)$', '', cleaned)
    return cleaned.strip()


def features(text):
    words = [word for word in normalize(text).split() if word not in STOP_WORDS]
    result = Counter('w:' + word for word in words)
    result.update('b:' + a + ' ' + b for a, b in zip(words, words[1:]))
    # Character features tolerate small typing errors; words remain dominant.
    for word in words:
        for i in range(len(word) - 2):
            result['c:' + word[i:i + 3]] += 0.15
    return result


def vector(text, idf, unknown):
    values = {}
    for term, count in features(text).items():
        tf = 1 + math.log(count) if count >= 1 else count
        if term in idf:
            values[term] = tf * idf[term]
        elif term.startswith('w:'):
            # Penalize unknown words moderately without triple-counting synthetic OOV bigrams/trigrams.
            values[term] = tf * (unknown * 0.5)
    length = math.sqrt(sum(value * value for value in values.values())) or 1
    return {term: value / length for term, value in values.items()}


def _topic_vector(document, idf):
    """Unigram-focused topic profile so multi-clause queries combining phrases across samples match cleanly."""
    word_counts = Counter()
    for text in [document['title']] + list(document['questions']):
        for word in normalize(text).split():
            if word not in STOP_WORDS:
                word_counts['w:' + word] += 1
    values = {
        term: (1 + math.log(count)) * idf[term]
        for term, count in word_counts.items()
        if term in idf
    }
    length = math.sqrt(sum(v * v for v in values.values())) or 1
    return {term: v / length for term, v in values.items()}


def train(documents):
    samples, seen = [], {}
    for document in documents:
        for question in document['questions']:
            key = normalize(question)
            if key in seen:
                if seen[key] != document['id']:
                    raise ValueError('Câu hỏi trùng giữa các mục kiến thức: ' + question)
                continue
            if not features(question):
                raise ValueError('Câu hỏi cần có nội dung cụ thể: ' + question)
            seen[key] = document['id']
            samples.append(dict(document_id=document['id'], question=question, normalized=key))
    if not samples:
        raise ValueError('Cần ít nhất một mục kiến thức đang bật để huấn luyện.')
    counts = Counter()
    for sample in samples:
        counts.update(features(sample['question']).keys())
    for document in documents:
        counts.update(features(document['title']).keys())
    total_docs = len(samples) + len(documents)
    idf = {term: math.log((total_docs + 1) / (count + 1)) + 1 for term, count in counts.items()}
    unknown = math.log(total_docs + 1) + 1
    for sample in samples:
        sample['vector'] = vector(sample['question'], idf, unknown)
    topic_vectors = {str(document['id']): _topic_vector(document, idf) for document in documents}
    return dict(
        algorithm=ALGORITHM,
        documents=documents,
        samples=samples,
        topic_vectors=topic_vectors,
        idf=idf,
        unknown=unknown,
    )


def predict(model, text, threshold):
    normalized = normalize(text)
    query = vector(text, model['idf'], model['unknown'])
    query_words = {term: value for term, value in query.items() if term.startswith('w:')}
    word_norm = math.sqrt(sum(value * value for value in query_words.values())) or 1.0
    ranked = {}
    for sample in model['samples']:
        score = 1.0 if normalized == sample['normalized'] else sum(
            value * sample['vector'].get(term, 0) for term, value in query.items())
        key = sample['document_id']
        ranked[key] = max(ranked.get(key, 0), score)
    topic_vectors = model.get('topic_vectors') or {}
    if query_words and topic_vectors:
        for document in model['documents']:
            t_vec = topic_vectors.get(str(document['id'])) or topic_vectors.get(document['id'])
            if t_vec:
                t_score = 0.95 * sum((value / word_norm) * t_vec.get(term, 0) for term, value in query_words.items())
                ranked[document['id']] = max(ranked.get(document['id'], 0), t_score)
    choices = sorted(ranked.items(), key=lambda item: (-item[1], item[0]))
    best_id, score = choices[0]
    second_id, second_score = choices[1] if len(choices) > 1 else (None, 0.0)
    # Similar scores across distinct topics require clarification rather than guessing.
    margin = score - second_score if len(choices) > 1 else score
    matched = score >= threshold and (score >= 0.999 or margin >= 0.07)
    docs_by_id = {item['id']: item for item in model['documents']}
    document = docs_by_id[best_id]
    ambiguous_titles = []
    if not matched and score >= threshold and second_id is not None and second_score >= threshold * 0.85:
        ambiguous_titles = [document['title'], docs_by_id[second_id]['title']]
    result = dict(matched=matched, confidence=round(score, 4),
                  title=document['title'] if matched else '', answer=document['answer'] if matched else '')
    if ambiguous_titles:
        result['ambiguous_titles'] = ambiguous_titles
    return result
