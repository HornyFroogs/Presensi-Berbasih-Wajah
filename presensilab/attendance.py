"""One check-in per participant per calendar day in Baubau."""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

WITA = ZoneInfo("Asia/Makassar")


def initialize(database: Path) -> None:
    database.parent.mkdir(parents=True, exist_ok=True)
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with closing(sqlite3.connect(database)) as db:
        db.executescript(schema)


def check_in(database: Path, participant_id: str, now: datetime) -> str:
    if now.utcoffset() is None:
        raise ValueError("A timezone-aware timestamp is required")
    day = now.astimezone(WITA).date().isoformat()
    stamp = now.astimezone(UTC).isoformat(timespec="seconds")
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        # Lock before reading status so deactivation cannot race this write.
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT status, reference_count FROM participants WHERE id = ?",
            (participant_id,),
        ).fetchone()
        if row != ("active", 5):
            return "ineligible"
        inserted = db.execute(
            """INSERT INTO attendance (participant_id, local_day, recorded_at_utc)
               VALUES (?, ?, ?)
               ON CONFLICT (participant_id, local_day) DO NOTHING""",
            (participant_id, day, stamp),
        )
        return "recorded" if inserted.rowcount else "duplicate"
