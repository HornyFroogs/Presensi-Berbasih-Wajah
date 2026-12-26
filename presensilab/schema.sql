PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS participants (
    id TEXT PRIMARY KEY NOT NULL CHECK (length(trim(id)) > 0),
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'active', 'inactive')),
    reference_count INTEGER NOT NULL DEFAULT 0 CHECK (reference_count BETWEEN 0 AND 5),
    CHECK (status <> 'active' OR reference_count = 5)
);

CREATE TABLE IF NOT EXISTS attendance (
    participant_id TEXT NOT NULL REFERENCES participants(id),
    local_day TEXT NOT NULL,
    recorded_at_utc TEXT NOT NULL,
    PRIMARY KEY (participant_id, local_day)
);
CREATE INDEX IF NOT EXISTS attendance_day ON attendance(local_day);

CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('participant', 'manager', 'admin')),
    participant_id TEXT UNIQUE REFERENCES participants(id),
    name TEXT NOT NULL,
    registered_at INTEGER NOT NULL,
    verified_by INTEGER REFERENCES accounts(id),
    CHECK ((role = 'participant') = (participant_id IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS user_sessions (
    token_hash TEXT PRIMARY KEY NOT NULL,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS login_failures (
    username TEXT PRIMARY KEY NOT NULL COLLATE NOCASE,
    attempts INTEGER NOT NULL,
    reset_at INTEGER NOT NULL
);
