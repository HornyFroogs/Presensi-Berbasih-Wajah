import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from werkzeug.security import check_password_hash

from presensilab import create_app

PASSWORD = "synthetic-test-only"


class PortalTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = Path(folder.name) / "accounts.sqlite3"
        self.app = create_app({"TESTING": True, "DATABASE": self.database})
        self.client = self.app.test_client()

    def sql(self, query, *params):
        with closing(sqlite3.connect(self.database)) as db, db:
            return db.execute(query, params).fetchall()

    def staff(self, role):
        result = self.app.test_cli_runner().invoke(
            args=["create-staff", role, role], input=f"{PASSWORD}\n{PASSWORD}\n"
        )
        self.assertEqual(result.exit_code, 0, result.output)
        client = self.app.test_client()
        self.assertEqual(self.login(client, role).status_code, 303)
        return client

    def post(self, client, path, **fields):
        with client.session_transaction() as session:
            token = session["csrf"]
        return client.post(path, data={"csrf": token, **fields})

    def register(self, **changes):
        self.client.get("/daftar")
        form = {
            "participant_id": "rb-01",
            "name": "Nama Contoh",
            "username": "contoh",
            "password": PASSWORD,
            "confirm": PASSWORD,
            "consent": "yes",
        }
        return self.post(self.client, "/daftar", **(form | changes))

    def login(self, client, name="contoh", password=PASSWORD):
        client.get("/masuk")
        return self.post(client, "/masuk", username=name, password=password)

    def seed_history(self):
        self.sql("INSERT INTO participants VALUES ('RB-02','active',5)")
        for pid in ("RB-01", "RB-02"):
            self.sql(
                "INSERT INTO attendance VALUES (?, '2026-02-01', '2026-01-31T16:03:00+00:00')",
                pid,
            )

    def test_registration_and_password_storage(self):
        self.assertEqual(self.register().status_code, 303)
        self.assertEqual(
            self.sql("SELECT * FROM participants"), [("RB-01", "pending", 0)]
        )
        role, hashed = self.sql("SELECT role,password_hash FROM accounts")[0]
        self.assertEqual(role, "participant")
        self.assertNotEqual(hashed, PASSWORD)
        self.assertTrue(check_password_hash(hashed, PASSWORD))
        self.assertEqual(self.login(self.client, "CONTOH").status_code, 303)
        self.assertIn("Status pendaftaran", self.client.get("/").text)

    def test_invalid_registration_and_csrf(self):
        self.assertEqual(self.client.post("/daftar").status_code, 400)
        for fields in (
            {"role": "admin"},
            {"consent": "no"},
            {"confirm": "other"},
            {"participant_id": " "},
            {"username": "x"},
            {"password": "a", "confirm": "a"},
        ):
            self.assertEqual(self.register(**fields).status_code, 400)
        self.assertEqual(self.sql("SELECT * FROM accounts"), [])

    def test_duplicate_rolls_back_whole_registration(self):
        self.register()
        self.assertEqual(
            self.register(username="CONTOH", participant_id="RB-02").status_code, 409
        )
        self.assertEqual(self.register(username="another").status_code, 409)
        self.assertEqual(self.sql("SELECT id FROM participants"), [("RB-01",)])
        self.assertEqual(self.sql("SELECT username FROM accounts"), [("contoh",)])

    def test_public_and_participant_access(self):
        self.assertEqual(self.client.get("/peserta").status_code, 303)
        self.register()
        self.seed_history()
        self.login(self.client)
        self.assertNotIn("00:03:00", self.client.get("/").text)
        self.assertEqual(self.client.get("/peserta").status_code, 403)
        self.assertEqual(
            self.post(self.client, "/peserta/RB-01/verifikasi").status_code, 403
        )
        self.sql(
            "UPDATE participants SET status='active', reference_count=5 WHERE id='RB-01'"
        )
        page = self.client.get("/?participant_id=RB-02&role=admin")
        self.assertIn("RB-01", page.text)
        self.assertIn("00:03:00", page.text)
        self.assertNotIn("RB-02", page.text)
        self.assertEqual(page.headers["Cache-Control"], "no-store")

    def test_manager_read_only(self):
        self.register()
        self.seed_history()
        client = self.staff("manager")
        page = client.get("/")
        self.assertIn("RB-01", page.text)
        self.assertIn("RB-02", page.text)
        self.assertEqual(client.get("/peserta").status_code, 403)
        self.assertEqual(
            self.post(client, "/peserta/RB-01/verifikasi").status_code, 403
        )

    def test_verification_activation_and_revocation(self):
        self.register()
        client = self.staff("admin")
        self.assertIn("Nama Contoh", client.get("/peserta").text)
        action = "/peserta/RB-01/"
        self.assertEqual(client.post(action + "verifikasi").status_code, 400)
        self.sql("UPDATE participants SET reference_count=5")
        self.assertEqual(self.post(client, action + "aktifkan").status_code, 409)
        self.sql("UPDATE participants SET reference_count=0")
        self.assertEqual(self.post(client, action + "verifikasi").status_code, 303)
        self.assertEqual(self.post(client, action + "aktifkan").status_code, 409)
        self.sql("UPDATE participants SET reference_count=5")
        self.assertEqual(self.post(client, action + "aktifkan").status_code, 303)
        self.login(self.client)
        self.assertIn("Riwayat saya", self.client.get("/").text)
        self.assertEqual(self.post(client, action + "nonaktifkan").status_code, 303)
        self.assertEqual(
            self.sql(
                "SELECT count(*) FROM user_sessions JOIN accounts ON account_id=accounts.id WHERE role='participant'"
            ),
            [(0,)],
        )
        self.assertEqual(self.client.get("/").status_code, 303)
        self.assertEqual(self.login(self.client).status_code, 401)
        self.assertEqual(self.post(client, action + "aktifkan").status_code, 303)
        self.assertEqual(self.client.get("/").status_code, 303)

    def test_logout_revokes_session_and_expiration(self):
        self.register()
        self.login(self.client)
        cookie = self.client.get_cookie("presensilab")
        self.assertTrue(cookie.http_only)
        self.assertEqual(self.post(self.client, "/keluar").status_code, 303)
        self.client.set_cookie("presensilab", cookie.value)
        self.assertEqual(self.client.get("/").status_code, 303)
        self.login(self.client)
        self.sql("UPDATE user_sessions SET expires_at=0")
        self.assertEqual(self.client.get("/").status_code, 303)

    def test_throttle_and_recovery(self):
        self.register()
        for _ in range(5):
            self.assertEqual(self.login(self.client, password="wrong").status_code, 401)
        self.assertEqual(self.login(self.client, "CONTOH").status_code, 429)
        self.sql("UPDATE login_failures SET reset_at=0")
        self.assertEqual(self.login(self.client).status_code, 303)

    def test_existing_database_upgrades_without_losing_records(self):
        old = self.database.with_name("existing.sqlite3")
        schema = Path("presensilab/schema.sql").read_text(encoding="utf-8")
        with closing(sqlite3.connect(old)) as db, db:
            db.executescript(schema.split("CREATE TABLE IF NOT EXISTS accounts")[0])
            db.execute("INSERT INTO participants VALUES ('RB-01', 'active',5)")
            db.execute(
                "INSERT INTO attendance VALUES ('RB-01','2026-01-01','2026-01-01T05:00:00+00:00')"
            )
        for _ in range(2):
            create_app({"DATABASE": old, "TESTING": True})
        with closing(sqlite3.connect(old)) as db:
            self.assertEqual(
                db.execute("SELECT participant_id FROM attendance").fetchall(),
                [("RB-01",)],
            )
            self.assertEqual(
                db.execute("SELECT count(*) FROM accounts").fetchone(), (0,)
            )
