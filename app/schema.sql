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

-- Things he mentioned that are not in the decision table, such as a wasp nest, and his own questions asked on this job.
CREATE TABLE IF NOT EXISTS remarks (
    id              INTEGER PRIMARY KEY,
    job_id          INTEGER NOT NULL REFERENCES jobs (id),
    words           TEXT NOT NULL,     -- his own words
    hours           REAL,              -- empty until he answers; 0 means it adds nothing
    own_question_id INTEGER REFERENCES own_questions (id),
    is_asked        INTEGER NOT NULL DEFAULT 0  -- 1 if the app asked about it before he mentioned it
);

-- What the app learned to ask him. Each one began as a remark that added hours.
CREATE TABLE IF NOT EXISTS own_questions (
    id         INTEGER PRIMARY KEY,
    owner_id   TEXT NOT NULL REFERENCES owners (id),
    words      TEXT NOT NULL,
    hours      REAL NOT NULL,          -- what he added last time
    is_removed INTEGER NOT NULL DEFAULT 0
);

-- What he told us about his business. It appears on every quote.
CREATE TABLE IF NOT EXISTS businesses (
    owner_id TEXT PRIMARY KEY REFERENCES owners (id),
    details  TEXT NOT NULL,            -- JSON: name, phone, valid_days, tax_percent, terms
    logo     BLOB                      -- a small PNG picture, or empty
);

-- The quote as the customer got it. If he changes the price, the number stays and the PDF is replaced.
CREATE TABLE IF NOT EXISTS quotes (
    job_id           INTEGER PRIMARY KEY REFERENCES jobs (id),
    number           INTEGER NOT NULL,  -- 1, 2, 3 for each owner
    customer_address TEXT NOT NULL,
    customer_phone   TEXT NOT NULL,
    pdf              BLOB NOT NULL
);
