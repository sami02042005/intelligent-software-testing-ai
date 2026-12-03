"""Schéma SQLite de la plateforme intelligente de test."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_stories (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    priority TEXT NOT NULL DEFAULT 'medium',
    requirements_hash TEXT NOT NULL DEFAULT '',
    needs_regeneration INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS acceptance_criteria (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_story_id TEXT NOT NULL,
    code TEXT NOT NULL,
    description TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (user_story_id) REFERENCES user_stories(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS business_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_story_id TEXT NOT NULL,
    code TEXT NOT NULL,
    description TEXT NOT NULL,
    FOREIGN KEY (user_story_id) REFERENCES user_stories(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS generations (
    id TEXT PRIMARY KEY,
    user_story_ids TEXT NOT NULL,
    model TEXT NOT NULL,
    status TEXT NOT NULL,
    test_count INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS test_cases (
    id TEXT PRIMARY KEY,
    user_story_id TEXT NOT NULL,
    objective TEXT NOT NULL,
    preconditions TEXT NOT NULL DEFAULT '',
    test_data TEXT NOT NULL DEFAULT '{}',
    steps TEXT NOT NULL DEFAULT '[]',
    expected_result TEXT NOT NULL,
    test_type TEXT NOT NULL DEFAULT 'positive',
    technique TEXT NOT NULL DEFAULT '',
    acceptance_criterion TEXT NOT NULL DEFAULT '',
    automation_id TEXT,
    status TEXT NOT NULL DEFAULT 'generated',
    source TEXT NOT NULL DEFAULT 'manual',
    generation_id TEXT,
    requirements_hash TEXT NOT NULL DEFAULT '',
    validation_comment TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    validated_at TEXT,
    FOREIGN KEY (user_story_id) REFERENCES user_stories(id) ON DELETE CASCADE,
    FOREIGN KEY (generation_id) REFERENCES generations(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS test_case_suites (
    test_case_id TEXT NOT NULL,
    suite TEXT NOT NULL,
    PRIMARY KEY (test_case_id, suite),
    FOREIGN KEY (test_case_id) REFERENCES test_cases(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS test_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    suite TEXT NOT NULL,
    browser TEXT NOT NULL DEFAULT 'chrome',
    status TEXT NOT NULL DEFAULT 'running',
    total INTEGER NOT NULL DEFAULT 0,
    passed INTEGER NOT NULL DEFAULT 0,
    failed INTEGER NOT NULL DEFAULT 0,
    skipped INTEGER NOT NULL DEFAULT 0,
    errors INTEGER NOT NULL DEFAULT 0,
    duration REAL NOT NULL DEFAULT 0,
    triggered_by TEXT NOT NULL DEFAULT 'ui',
    started_at TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS test_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    test_case_id TEXT,
    suite TEXT NOT NULL,
    node_id TEXT NOT NULL,
    status TEXT NOT NULL,
    duration REAL NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '',
    browser TEXT NOT NULL DEFAULT '',
    viewport TEXT NOT NULL DEFAULT '',
    executed_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (run_id) REFERENCES test_runs(id) ON DELETE CASCADE,
    FOREIGN KEY (test_case_id) REFERENCES test_cases(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS anomalies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER,
    test_case_id TEXT,
    severity TEXT NOT NULL DEFAULT 'major',
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    resolved INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (run_id) REFERENCES test_runs(id) ON DELETE CASCADE,
    FOREIGN KEY (test_case_id) REFERENCES test_cases(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_criteria_us ON acceptance_criteria(user_story_id);
CREATE INDEX IF NOT EXISTS idx_rules_us ON business_rules(user_story_id);
CREATE INDEX IF NOT EXISTS idx_test_cases_us ON test_cases(user_story_id);
CREATE INDEX IF NOT EXISTS idx_test_cases_status ON test_cases(status);
CREATE INDEX IF NOT EXISTS idx_results_run ON test_results(run_id);
CREATE INDEX IF NOT EXISTS idx_anomalies_run ON anomalies(run_id);
"""
