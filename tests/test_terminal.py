import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from presensilab import create_app
from presensilab.recognition import Rejection

PATH = "/api/v1/terminal/scans"
AUTH = {"Authorization": "Bearer test-only"}


class TerminalTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = Path(folder.name) / "test.sqlite3"
        self.config = {
            "TESTING": True,
            "DATABASE": self.database,
            "TERMINAL_TOKEN": "test-only",
        }
        self.camera = Mock()
        self.camera.identify.return_value = "P1"
        self.now = datetime(2026, 1, 31, 15, 59, 59, tzinfo=UTC)
        self.app = create_app(
            self.config, recognizer=self.camera, clock=lambda: self.now
        )
        with closing(sqlite3.connect(self.database)) as db, db:
            db.executemany(
                "INSERT INTO participants VALUES (?, ?, ?)",
                [
                    ("P1", "active", 5),
                    ("P2", "active", 5),
                    ("P3", "inactive", 5),
                    ("P4", "pending", 4),
                ],
            )

    def scan(self, **kwargs):
        return self.app.test_client().post(PATH, headers=AUTH, **kwargs)

    def rows(self):
        with closing(sqlite3.connect(self.database)) as db:
            return db.execute("SELECT * FROM attendance ORDER BY local_day").fetchall()

    def test_disabled_by_default(self):
        client = create_app(self.config).test_client()
        self.assertEqual(client.get("/health").json["recognition"], "disabled")
        self.assertEqual(client.post(PATH, headers=AUTH).status_code, 503)
        self.assertEqual(self.rows(), [])

    def test_missing_or_wrong_terminal_token(self):
        for headers in ({}, {"Authorization": "Bearer other"}):
            self.assertEqual(
                self.app.test_client().post(PATH, headers=headers).status_code, 401
            )
        self.app.config["TERMINAL_TOKEN"] = ""
        self.assertEqual(self.scan().status_code, 503)
        self.camera.identify.assert_not_called()

    def test_client_cannot_choose_identity_or_time(self):
        self.assertEqual(self.scan(json={"id": "P1", "role": "admin"}).status_code, 400)
        self.assertEqual(
            self.scan(query_string={"date": "2026-01-01"}).status_code, 400
        )
        self.camera.identify.assert_not_called()

    def test_camera_rejections(self):
        for reason in Rejection:
            self.camera.identify.return_value = reason
            response = self.scan()
            self.assertEqual(response.json, {"result": reason.value})
            self.assertEqual(
                response.status_code, 503 if reason is Rejection.UNAVAILABLE else 422
            )
        self.camera.identify.side_effect = OSError()
        self.assertEqual(self.scan().status_code, 503)
        self.assertEqual(self.rows(), [])

    def test_ineligible(self):
        for identity in ("P3", "P4", "missing"):
            self.camera.identify.return_value = identity
            self.assertEqual(self.scan().json, {"result": "ineligible"})
        self.assertEqual(self.rows(), [])

    def test_activation_requires_five_references(self):
        with (
            closing(sqlite3.connect(self.database)) as db,
            self.assertRaises(sqlite3.IntegrityError),
        ):
            db.execute("UPDATE participants SET status = 'active' WHERE id = 'P4'")

    def test_midnight_wita_and_retry(self):
        self.assertEqual(self.scan().status_code, 201)
        self.assertEqual(self.scan().json, {"result": "duplicate"})
        self.now = self.now.replace(hour=16, minute=0, second=0)
        self.assertEqual(self.scan().status_code, 201)
        self.assertEqual(
            self.rows(),
            [
                ("P1", "2026-01-31", "2026-01-31T15:59:59+00:00"),
                ("P1", "2026-02-01", "2026-01-31T16:00:00+00:00"),
            ],
        )

    def test_distinct_participants_on_same_day(self):
        self.assertEqual(self.scan().status_code, 201)
        self.camera.identify.return_value = "P2"
        self.assertEqual(self.scan().status_code, 201)
        self.assertEqual(len(self.rows()), 2)

    def test_concurrent_retries(self):
        with ThreadPoolExecutor(max_workers=5) as pool:
            codes = list(pool.map(lambda _: self.scan().status_code, range(10)))
        self.assertEqual(sorted(codes), [200] * 9 + [201])
        self.assertEqual(len(self.rows()), 1)
