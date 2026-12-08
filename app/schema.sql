
-- Users: login accounts
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    role          TEXT NOT NULL DEFAULT 'student'
);

-- Profiles: one academic profile per user
CREATE TABLE IF NOT EXISTS profiles (
    user_id             INTEGER PRIMARY KEY,
    cgpa                REAL,
    ielts               REAL,
    target_degree       TEXT CHECK (target_degree IN ('masters', 'phd')),
    field               TEXT,
    preferred_countries TEXT,
    research_interests  TEXT,
    skills              TEXT,
    funding_need        TEXT,
    current_degree      TEXT,
    graduation_status   TEXT,
    language_test_status TEXT,
    updated_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

-- Opportunities: scholarships, admissions and funded PhD positions
CREATE TABLE IF NOT EXISTS opportunities (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    title            TEXT NOT NULL,
    provider         TEXT NOT NULL,
    type             TEXT NOT NULL CHECK (
        type IN (
            'scholarship',
            'phd',
            'masters',
            'admission',
            'admission_and_scholarship'
        )
    ),
    degree_level     TEXT NOT NULL CHECK (degree_level IN ('masters', 'phd')),
    field            TEXT,
    country          TEXT,
    funding          TEXT,
    min_cgpa         REAL,
    min_ielts        REAL,
    deadline         TEXT,
    description      TEXT,
    requirements_text TEXT,
    source_url       TEXT NOT NULL,
    last_checked     TEXT
);

-- Saved opportunities: which user saved which opportunity
CREATE TABLE IF NOT EXISTS saved_opportunities (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL,
    opportunity_id INTEGER NOT NULL,
    status         TEXT NOT NULL DEFAULT 'saved'
                   CHECK (status IN ('saved', 'preparing', 'applied', 'dropped')),
    note           TEXT,
    tracking       INTEGER NOT NULL DEFAULT 1,
    tracking_since TEXT,
    created_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, opportunity_id),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (opportunity_id) REFERENCES opportunities (id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------------
-- Source monitoring / change detection
-- ---------------------------------------------------------------------------

-- A stored copy of the readable text of an official page.
CREATE TABLE IF NOT EXISTS source_snapshots (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_id INTEGER NOT NULL,
    content_hash   TEXT NOT NULL,
    content_text   TEXT NOT NULL,
    fetched_at     TEXT NOT NULL,
    FOREIGN KEY (opportunity_id) REFERENCES opportunities (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_snapshots_opportunity
ON source_snapshots (opportunity_id, id);

-- One row per check attempt.
CREATE TABLE IF NOT EXISTS source_checks (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_id INTEGER NOT NULL,
    outcome        TEXT NOT NULL
                   CHECK (outcome IN ('baseline', 'unchanged', 'changed', 'minor', 'blocked', 'error')),
    detail         TEXT,
    checked_at     TEXT NOT NULL,
    FOREIGN KEY (opportunity_id) REFERENCES opportunities (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_checks_opportunity
ON source_checks (opportunity_id, id);

-- Detected changes, classified by type.
CREATE TABLE IF NOT EXISTS source_changes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_id INTEGER NOT NULL,
    snapshot_id    INTEGER,
    detected_at    TEXT NOT NULL,
    change_type    TEXT NOT NULL
                   CHECK (change_type IN ('deadline', 'eligibility', 'funding', 'status', 'other')),
    old_text       TEXT,
    new_text       TEXT,
    summary        TEXT NOT NULL,
    needs_review   INTEGER NOT NULL DEFAULT 0,
    notified       INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (opportunity_id) REFERENCES opportunities (id) ON DELETE CASCADE,
    FOREIGN KEY (snapshot_id) REFERENCES source_snapshots (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_changes_opportunity
ON source_changes (opportunity_id, id);

-- Email alerts (FR-13): each student's choices (opt-in, off by default).
CREATE TABLE IF NOT EXISTS alert_preferences (
    user_id            INTEGER PRIMARY KEY,
    enabled            INTEGER NOT NULL DEFAULT 0,
    notify_changes     INTEGER NOT NULL DEFAULT 1,
    notify_new_matches INTEGER NOT NULL DEFAULT 0,
    change_types       TEXT NOT NULL DEFAULT 'deadline,eligibility,funding,status',
    enabled_at         TEXT,
    match_after_id     INTEGER NOT NULL DEFAULT 0,
    last_test_at       TEXT,
    frequency          TEXT NOT NULL DEFAULT 'each_check',
    last_digest_at     TEXT,
    updated_at         TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

-- Every email attempt. A sent item is never sent to the same student again.
CREATE TABLE IF NOT EXISTS alert_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL,
    kind         TEXT NOT NULL CHECK (kind IN ('change', 'new_match', 'test')),
    ref_id       INTEGER,
    status       TEXT NOT NULL CHECK (status IN ('sent', 'failed')),
    detail       TEXT,
    attempted_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_alert_log_item
ON alert_log (user_id, kind, ref_id) WHERE ref_id IS NOT NULL;

-- ---------------------------------------------------------------------------
-- Password reset tokens
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    used_at    TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_password_reset_user
ON password_reset_tokens (user_id);

-- RAG: searchable chunks from official opportunity sources
CREATE TABLE IF NOT EXISTS source_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_id INTEGER NOT NULL,
    snapshot_id INTEGER,
    chunk_index INTEGER NOT NULL,
    chunk_text TEXT NOT NULL,
    embedding TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (opportunity_id)
        REFERENCES opportunities (id) ON DELETE CASCADE,
    FOREIGN KEY (snapshot_id)
        REFERENCES source_snapshots (id) ON DELETE SET NULL,
    UNIQUE (snapshot_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_source_chunks_opportunity
ON source_chunks (opportunity_id);

CREATE INDEX IF NOT EXISTS idx_source_chunks_snapshot
ON source_chunks (snapshot_id);

-- University directory: every university by country, with its official website.
-- Loaded from data/universities.csv with `python import_universities.py`.
CREATE TABLE IF NOT EXISTS universities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    country TEXT NOT NULL,
    state_province TEXT,
    website TEXT,
    domain TEXT,
    country_code TEXT,
    UNIQUE (name, country)
);

CREATE INDEX IF NOT EXISTS idx_universities_country
ON universities (country);

CREATE INDEX IF NOT EXISTS idx_universities_name
ON universities (name);

-- ---------------------------------------------------------------------------
-- Application checklist progress
-- ---------------------------------------------------------------------------

-- Stores completed checklist items per user and opportunity.
CREATE TABLE IF NOT EXISTS application_checklist_progress (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    opportunity_id INTEGER NOT NULL,
    item_key TEXT NOT NULL,
    completed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, opportunity_id, item_key),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (opportunity_id) REFERENCES opportunities (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_checklist_progress_user_opportunity
ON application_checklist_progress (user_id, opportunity_id);
