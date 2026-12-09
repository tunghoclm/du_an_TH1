-- Chatbot nội bộ: dữ liệu biên soạn, phiên bản mô hình, ứng viên đánh giá và góp ý đã lọc riêng tư.
CREATE TABLE IF NOT EXISTS support_ai_knowledge (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    questions TEXT NOT NULL,
    answer TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
    updated_at TEXT NOT NULL,
    updated_by INTEGER
);
CREATE TABLE IF NOT EXISTS support_ai_models (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trained_at TEXT NOT NULL,
    trained_by INTEGER,
    revision INTEGER NOT NULL,
    document_count INTEGER NOT NULL,
    sample_count INTEGER NOT NULL,
    fingerprint TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS support_ai_state (
    id INTEGER PRIMARY KEY CHECK(id=1),
    name TEXT NOT NULL,
    enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
    threshold REAL NOT NULL,
    fallback TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1,
    active_model INTEGER
);
CREATE TABLE IF NOT EXISTS support_ai_feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    turn_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    rating TEXT NOT NULL CHECK(rating IN ('helpful','unhelpful')),
    note TEXT,
    scrubbed_question TEXT NOT NULL,
    scrubbed_note TEXT,
    pii_redacted INTEGER NOT NULL DEFAULT 0 CHECK(pii_redacted IN (0,1)),
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected')),
    target_knowledge_id INTEGER,
    reviewed_by INTEGER,
    reviewed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(turn_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_support_ai_feedback_status ON support_ai_feedback(status, id DESC);

CREATE TABLE IF NOT EXISTS support_ai_candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    created_by INTEGER,
    revision INTEGER NOT NULL,
    base_model_id INTEGER,
    document_count INTEGER NOT NULL,
    sample_count INTEGER NOT NULL,
    data_fingerprint TEXT NOT NULL,
    loo_accuracy REAL NOT NULL,
    intent_eval_rate REAL,
    fact_eval_rate REAL,
    regressions INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('candidate','promoted','rejected')),
    promoted_model_id INTEGER,
    report_json TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_support_ai_candidates_created ON support_ai_candidates(id DESC);
