-- One row per phone. A cookie on the phone holds the id.
CREATE TABLE IF NOT EXISTS owners (
    id    TEXT PRIMARY KEY,
    rates TEXT                         -- JSON, empty until he sets his own rates
);

-- One row per tree he looked at. This is the log.
CREATE TABLE IF NOT EXISTS jobs (
    id                    INTEGER PRIMARY KEY,
    owner_id              TEXT NOT NULL REFERENCES owners (id),
    created_at            TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_sample             INTEGER NOT NULL DEFAULT 0,

    -- Before the price
    tree                  TEXT NOT NULL DEFAULT '',
    answers               TEXT NOT NULL DEFAULT '{}',  -- JSON: question id -> answer
    heard_words           TEXT NOT NULL DEFAULT '{}',  -- JSON: question id -> his words; tapped answers have none
    chosen_questions      TEXT NOT NULL DEFAULT '[]',  -- JSON: the questions picked for this job
    utility_called        INTEGER NOT NULL DEFAULT 0,

    -- The quote he agreed to. Empty while the job is a draft
    customer              TEXT NOT NULL DEFAULT '',
    price                 INTEGER,
    hours                 REAL,
    hours_before_learning REAL,
    extras_cost           INTEGER,                     -- crane, stump and hauling inside the estimate
    quote                 TEXT,

    -- After the job
    actual_hours          REAL,
    right_price           INTEGER
);

-- Everything he said or typed, saved before the AI reads it, so nothing is lost if the AI fails.
CREATE TABLE IF NOT EXISTS recordings (
    id        INTEGER PRIMARY KEY,
    job_id    INTEGER NOT NULL REFERENCES jobs (id),
    question  TEXT,                    -- the question on the screen when he spoke
    audio     BLOB,                    -- deleted once it became text
    file_name TEXT,
    text      TEXT,
    is_read   INTEGER NOT NULL DEFAULT 0
);
