-- Database schema for the Career Intelligence System (SQLite).
-- See docs/ARCHITECTURE.md, section 5.2.
-- Every statement uses IF NOT EXISTS, so running this file again is safe.
-- Dates are stored as ISO 8601 text (e.g. '2026-11-23T10:30:00+00:00').
-- NULL means "unknown" (CLAUDE.md rule 4: never invent data).

-- One row per pipeline execution.
CREATE TABLE IF NOT EXISTS runs (
    id              INTEGER PRIMARY KEY,
    started_at      TEXT NOT NULL,
    finished_at     TEXT,
    status          TEXT NOT NULL DEFAULT 'running'
                    CHECK (status IN ('running', 'success', 'partial', 'failed')),
    trigger         TEXT NOT NULL DEFAULT 'manual',
    input_tokens    INTEGER NOT NULL DEFAULT 0,
    output_tokens   INTEGER NOT NULL DEFAULT 0,
    notes           TEXT
);

-- One row per company.
CREATE TABLE IF NOT EXISTS companies (
    id               INTEGER PRIMARY KEY,
    name             TEXT NOT NULL,
    normalized_name  TEXT NOT NULL UNIQUE,
    is_consultancy   INTEGER CHECK (is_consultancy IN (0, 1)),  -- NULL = unknown
    website          TEXT,
    created_at       TEXT NOT NULL
);

-- One row per unique job (the same job found on several sources is one row).
-- id is the deduplication key computed by A1 from company + title + location.
CREATE TABLE IF NOT EXISTS jobs (
    id                 TEXT PRIMARY KEY,
    company_id         INTEGER NOT NULL REFERENCES companies (id),
    title              TEXT NOT NULL,
    location           TEXT,
    work_mode          TEXT NOT NULL DEFAULT 'unknown'
                       CHECK (work_mode IN ('remote', 'hybrid', 'onsite', 'unknown')),
    description        TEXT,
    salary_text        TEXT,                -- only as published; NULL = unknown
    role_tier          INTEGER CHECK (role_tier BETWEEN 1 AND 4),  -- MASTER_PROFILE levels 1-4
    prefilter_score    INTEGER,
    prefilter_reasons  TEXT,                -- why A1's pre-filter kept or dropped the job
    status            TEXT NOT NULL DEFAULT 'new'
                       CHECK (status IN ('new', 'filtered_out', 'analysed', 'archived')),
    first_seen_run_id  INTEGER REFERENCES runs (id),
    first_seen_at      TEXT NOT NULL,
    last_seen_at       TEXT NOT NULL
);

-- Where each job was found. One job can have several sources.
CREATE TABLE IF NOT EXISTS job_sources (
    id                 INTEGER PRIMARY KEY,
    job_id             TEXT NOT NULL REFERENCES jobs (id),
    source             TEXT NOT NULL,       -- e.g. 'itjobs', 'greenhouse', 'manual'
    source_job_id      TEXT NOT NULL,       -- the job's id on that source
    url                TEXT,
    posted_at          TEXT,
    first_seen_at      TEXT NOT NULL,
    last_confirmed_at  TEXT NOT NULL,
    UNIQUE (source, source_job_id)
);

-- A2 reports. Kept with a date so old reports can be refreshed.
CREATE TABLE IF NOT EXISTS company_reports (
    id           INTEGER PRIMARY KEY,
    company_id   INTEGER NOT NULL REFERENCES companies (id),
    run_id       INTEGER REFERENCES runs (id),
    created_at   TEXT NOT NULL,
    model        TEXT,
    report_json  TEXT NOT NULL
);

-- A3 analyses.
CREATE TABLE IF NOT EXISTS job_analyses (
    id                   INTEGER PRIMARY KEY,
    job_id               TEXT NOT NULL REFERENCES jobs (id),
    run_id               INTEGER REFERENCES runs (id),
    created_at           TEXT NOT NULL,
    model                TEXT,
    compatibility_score  INTEGER NOT NULL CHECK (compatibility_score BETWEEN 0 AND 100),
    analysis_json        TEXT NOT NULL
);

-- A4 reports. run_id is NULL for on-demand 'general' reports.
CREATE TABLE IF NOT EXISTS market_reports (
    id            INTEGER PRIMARY KEY,
    run_id        INTEGER REFERENCES runs (id),
    mode          TEXT NOT NULL CHECK (mode IN ('integrated', 'general')),
    period_start  TEXT,
    period_end    TEXT,
    sample_size   INTEGER,
    created_at    TEXT NOT NULL,
    report_json   TEXT NOT NULL
);

-- A5 output: the ranked shortlist of each run.
CREATE TABLE IF NOT EXISTS shortlist (
    id                    INTEGER PRIMARY KEY,
    run_id                INTEGER NOT NULL REFERENCES runs (id),
    job_id                TEXT NOT NULL REFERENCES jobs (id),
    rank                  INTEGER NOT NULL,
    opportunity_category  TEXT NOT NULL CHECK (opportunity_category IN ('A', 'B', 'C')),
    final_score           REAL NOT NULL,
    justification         TEXT,
    created_at            TEXT NOT NULL,
    UNIQUE (run_id, job_id)
);

-- Application tracking (filled in by the user through the app).
CREATE TABLE IF NOT EXISTS applications (
    id          INTEGER PRIMARY KEY,
    job_id      TEXT NOT NULL UNIQUE REFERENCES jobs (id),
    status      TEXT NOT NULL DEFAULT 'interested'
                CHECK (status IN ('interested', 'applied', 'interviewing',
                                  'offer', 'rejected', 'withdrawn')),
    applied_at  TEXT,
    notes       TEXT,
    updated_at  TEXT NOT NULL
);

-- Real interviews and A6 mock interviews, with recruiter feedback.
CREATE TABLE IF NOT EXISTS interviews (
    id               INTEGER PRIMARY KEY,
    job_id           TEXT NOT NULL REFERENCES jobs (id),
    application_id   INTEGER REFERENCES applications (id),
    kind             TEXT NOT NULL CHECK (kind IN ('real', 'mock')),
    happened_at      TEXT NOT NULL,
    transcript_json  TEXT,
    feedback         TEXT,
    created_at       TEXT NOT NULL
);

-- A6 interview preparation for one job. The newest row is the current one.
CREATE TABLE IF NOT EXISTS interview_preps (
    id          INTEGER PRIMARY KEY,
    job_id      TEXT NOT NULL REFERENCES jobs (id),
    created_at  TEXT NOT NULL,
    model       TEXT,
    prep_json   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs (status);
CREATE INDEX IF NOT EXISTS idx_job_sources_job ON job_sources (job_id);
CREATE INDEX IF NOT EXISTS idx_job_analyses_job ON job_analyses (job_id);
CREATE INDEX IF NOT EXISTS idx_shortlist_run ON shortlist (run_id);
