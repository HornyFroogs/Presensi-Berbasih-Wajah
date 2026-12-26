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
