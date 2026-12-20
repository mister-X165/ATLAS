-- Сущности
CREATE TABLE IF NOT EXISTS entities (
    id          TEXT PRIMARY KEY,          -- uuid или wikidata:Q42 / local:uuid
    type        TEXT NOT NULL,             -- person | organization | place | event | document | concept
    label       TEXT NOT NULL,
    label_en    TEXT,
    aliases     TEXT,                      -- JSON array
    properties  TEXT,                      -- JSON object (свободные свойства)
    wikidata_id TEXT,                      -- Q-номер если есть
    confidence  REAL DEFAULT 0.8,
    created_at  TEXT DEFAULT (datetime('now')),
    updated_at  TEXT DEFAULT (datetime('now')),
    source_run  TEXT                       -- run_id первого появления
);

CREATE INDEX IF NOT EXISTS idx_entities_type ON entities(type);
CREATE INDEX IF NOT EXISTS idx_entities_wikidata ON entities(wikidata_id);
CREATE INDEX IF NOT EXISTS idx_entities_label ON entities(label);

-- Отношения
CREATE TABLE IF NOT EXISTS relations (
    id            TEXT PRIMARY KEY,
    source_id     TEXT NOT NULL REFERENCES entities(id),
    target_id     TEXT NOT NULL REFERENCES entities(id),
    relation_type TEXT NOT NULL,          -- founder_of | ceo_of | owns | subsidiary_of | located_in | ...
    qualifiers    TEXT,                    -- JSON: {start, end, point, amount, ...}
    status        TEXT DEFAULT 'active',   -- active | historical | disputed | rejected
    confidence    REAL DEFAULT 0.7,
    evidence_ids  TEXT,                    -- JSON array of evidence.id
    created_at    TEXT DEFAULT (datetime('now')),
    updated_at    TEXT DEFAULT (datetime('now')),
    source_run    TEXT
);

CREATE INDEX IF NOT EXISTS idx_relations_source ON relations(source_id);
CREATE INDEX IF NOT EXISTS idx_relations_target ON relations(target_id);
CREATE INDEX IF NOT EXISTS idx_relations_type ON relations(relation_type);

-- Доказательства (расширение существующей логики claims/evidence)
CREATE TABLE IF NOT EXISTS evidence (
    id          TEXT PRIMARY KEY,
    claim_id    TEXT,                      -- связь с claims если есть
    source_url  TEXT,
    source_kind TEXT,                      -- sec | wikidata | company_site | external | user
    quote       TEXT NOT NULL,             -- точная цитата
    page_title  TEXT,
    retrieved_at TEXT DEFAULT (datetime('now')),
    run_id      TEXT
);

-- Утверждения
CREATE TABLE IF NOT EXISTS claims (
    id            TEXT PRIMARY KEY,
    statement     TEXT NOT NULL,
    status        TEXT DEFAULT 'UNKNOWN',  -- SUPPORTS | CONTRADICTS | UNKNOWN | CONFIRMED | REJECTED
    confidence    REAL,
    entity_ids    TEXT,                    -- JSON array связанных сущностей
    evidence_ids  TEXT,                    -- JSON array
    case_id       TEXT,
    created_at    TEXT DEFAULT (datetime('now')),
    updated_at    TEXT DEFAULT (datetime('now')),
    source_run    TEXT
);

-- Кейсы (Investigation Workspace)
CREATE TABLE IF NOT EXISTS cases (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    description TEXT,
    status      TEXT DEFAULT 'open',       -- open | archived | closed
    created_at  TEXT DEFAULT (datetime('now')),
    updated_at  TEXT DEFAULT (datetime('now')),
    meta        TEXT                       -- JSON
);

CREATE TABLE IF NOT EXISTS case_members (
    case_id    TEXT NOT NULL REFERENCES cases(id),
    entity_id  TEXT NOT NULL REFERENCES entities(id),
    role       TEXT DEFAULT 'related',     -- primary | related | mentioned
    PRIMARY KEY (case_id, entity_id)
);

CREATE TABLE IF NOT EXISTS case_claims (
    case_id   TEXT NOT NULL REFERENCES cases(id),
    claim_id  TEXT NOT NULL REFERENCES claims(id),
    PRIMARY KEY (case_id, claim_id)
);

-- Гипотезы
CREATE TABLE IF NOT EXISTS hypotheses (
    id          TEXT PRIMARY KEY,
    case_id     TEXT NOT NULL,
    statement   TEXT NOT NULL,
    status      TEXT DEFAULT 'active',     -- active | confirmed | rejected | superseded
    confidence  REAL DEFAULT 0.5,
    for_ids     TEXT,                      -- JSON evidence/claim ids «за»
    against_ids TEXT,                      -- JSON evidence/claim ids «против»
    created_at  TEXT DEFAULT (datetime('now')),
    updated_at  TEXT DEFAULT (datetime('now'))
);

CREATE UNIQUE INDEX IF NOT EXISTS unique_case_title ON cases(title COLLATE NOCASE);
CREATE UNIQUE INDEX IF NOT EXISTS unique_entity_wikidata ON entities(wikidata_id) WHERE wikidata_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS session_state (session TEXT PRIMARY KEY, case_id TEXT REFERENCES cases(id));
CREATE TABLE IF NOT EXISTS memories (id TEXT PRIMARY KEY, scope TEXT NOT NULL, content TEXT NOT NULL, tags TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS memory_scope ON memories(scope);
CREATE TABLE IF NOT EXISTS task_queue (id TEXT PRIMARY KEY, case_id TEXT REFERENCES cases(id), task_type TEXT NOT NULL, payload TEXT NOT NULL, status TEXT DEFAULT 'pending', attempts INTEGER DEFAULT 0, result TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS monitor_snapshots (watch TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS object_runs (object_id TEXT, run_id TEXT, source_url TEXT, observed_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(object_id,run_id,source_url));
