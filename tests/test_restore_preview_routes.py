import tempfile
import unittest
from contextlib import closing
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from app import create_app
from database import backup_db, connect_db, save_goals


PATTERN = "pattern2027"
MAXIMA = {"LR": 60, "AR": 10, "QA": 40, "VARC": 40}


class PreviewParser(HTMLParser):
    def __init__(self, response):
        super().__init__()
        self.values = {}
        self.restore_enabled = False
        self.active = None
        self.feed(response.get_data(as_text=True))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        name = attrs.get("id", "")

        if tag == "td" and name.startswith("preview-"):
            self.active = name
            self.values[name] = ""

        if tag == "button" and name == "preview-restore-button":
            self.restore_enabled = "disabled" not in attrs

    def handle_data(self, data):
        if self.active:
            self.values[self.active] += data

    def handle_endtag(self, tag):
        if tag == "td" and self.active:
            self.values[self.active] = " ".join(
                self.values[self.active].split()
            )
            self.active = None


class TestRestorePreviewRoutes(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.db = self.root / "data" / "test.db"
        self.directory = self.root / "backups"
        self.app = create_app(
            db_path=self.db,
            settings_path=self.root / "settings.json"
        )
        self.client = self.app.test_client()

    def goal(self, scope, targets):
        with closing(connect_db(self.db)) as conn:
            with conn:
                save_goals(
                    conn, dict(zip(
                        ("pattern_id", "lr_target", "ar_target",
                         "qa_target", "varc_target"),
                        (PATTERN, *targets)
                    )),
                    section_maxima=MAXIMA, goal_scope=scope
                )

    def backup(self):
        return backup_db(
            self.db, pattern_id=PATTERN, section_maxima=MAXIMA
        )

    def preview(self, path):
        return self.client.get(
            "/settings/backups", query_string={"backup": path.name}
        )

    def test_restore_preview_empty_page_and_settings_link(self):
        settings = self.client.get("/settings")
        self.assertEqual(settings.status_code, 200)
        self.assertIn('id="settings-backups-link"', settings.get_data(as_text=True))

        response = self.client.get("/settings/backups")
        self.assertEqual(response.status_code, 200)
        self.assertIn('id="preview-no-backups"', response.get_data(as_text=True))
        self.assertNotIn('id="preview-restore-button"', response.get_data(as_text=True))

    def test_restore_preview_lists_backups_and_displays_comparison(self):
        self.goal("General", (45, 8, 31, 32))
        self.goal("Hard", (0, 0, 0, 0))
        backup = self.backup()
        self.goal("General", (50, 10, 35, 35))

        listing = self.client.get("/settings/backups").get_data(as_text=True)
        self.assertIn(backup.name, listing)

        response = self.preview(backup)
        self.assertEqual(response.status_code, 200)
        page = PreviewParser(response)

        self.assertEqual(page.values["preview-current-goals"], "3")
        self.assertEqual(page.values["preview-backup-goals"], "2")
        self.assertEqual(page.values["preview-change-goals"], "-1")

        self.assertIn("130/150", page.values["preview-current-General"])
        self.assertIn("116/150", page.values["preview-backup-General"])
        self.assertIn("0/150", page.values["preview-backup-Hard"])
        self.assertEqual(page.values["preview-backup-Medium"], "Not set")
        self.assertTrue(page.restore_enabled)

    def test_restore_preview_never_triggers_automatic_backup(self):
        self.goal("General", (45, 8, 31, 32))
        backup = self.backup()
        self.goal("Hard", (42, 7, 26, 27))

        original = {
            path: path.read_bytes()
            for path in [self.db, *self.directory.iterdir()]
        }

        with patch("app.maybe_create_automatic_backup") as attempt:
            self.assertEqual(self.client.get("/settings/backups").status_code, 200)
            self.assertEqual(self.preview(backup).status_code, 200)
            attempt.assert_not_called()

        self.assertEqual({
            path: path.read_bytes()
            for path in [self.db, *self.directory.iterdir()]
        }, original)

    def test_restore_preview_rejects_bad_query_and_missing_backup(self):
        for query in (
            {"backup": ""},
            {"backup": "../test.db"},
            {"backup": "C:\\test.db"},
            [("backup", "a"), ("backup", "b")],
            {"unknown": "value"},
        ):
            with self.subTest(query=query):
                response = self.client.get("/settings/backups", query_string=query)
                self.assertEqual(response.status_code, 400)

        missing = self.client.get(
            "/settings/backups",
            query_string={"backup": "manual_2026-12-20_120000_abcdefgh.db"}
        )
        self.assertEqual(missing.status_code, 404)

    def test_restore_preview_rejects_corrupt_backup_and_keeps_listing(self):
        backup = self.backup()
        backup.write_bytes(b"not sqlite")

        response = self.preview(backup)
        self.assertEqual(response.status_code, 422)
        html = response.get_data(as_text=True)
        self.assertIn('id="preview-error"', html)
        self.assertIn(backup.name, html)
        self.assertNotIn('id="preview-restore-button"', html)

    def test_restore_preview_reports_current_database_failure(self):
        backup = self.backup()

        with patch("app.preview_restore", side_effect=RuntimeError("private detail")):
            response = self.preview(backup)

        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private detail", response.get_data(as_text=True))

    def test_restore_preview_cannot_execute_restore(self):
        backup = self.backup()
        original = self.db.read_bytes()

        self.assertEqual(
            self.client.post(
                "/settings/backups", data={"backup": backup.name}
            ).status_code, 405
        )
        self.assertEqual(
            self.client.post("/restore", data={"backup": backup.name}).status_code,
            404
        )
        self.assertEqual(self.db.read_bytes(), original)

    def test_restore_preview_theme_switch_preserves_selection(self):
        backup = self.backup()
        self.assertEqual(self.preview(backup).status_code, 200)

        with self.client.session_transaction() as session:
            token = session["csrf_token"]

        response = self.client.post("/settings", data={
            "csrf_token": token,
            "theme": "dark",
            "return_to": "backup_preview_page",
            "return_backup": backup.name
        })

        self.assertEqual(response.status_code, 303)
        location = urlsplit(response.headers["Location"])
        self.assertEqual(location.path, "/settings/backups")
        self.assertEqual(parse_qs(location.query), {"backup": [backup.name]})

        page = self.client.get(response.headers["Location"])
        self.assertEqual(page.status_code, 200)
        self.assertIn('data-theme="dark"', page.get_data(as_text=True))

    def test_restore_preview_theme_rejects_forged_return_query(self):
        backup = self.backup()
        self.preview(backup)

        with self.client.session_transaction() as session:
            token = session["csrf_token"]

        for destination, name in (
            ("backup_preview_page", "../test.db"),
            ("dashboard", backup.name),
            ("backup_preview_page", [backup.name, backup.name])
        ):
            with self.subTest(destination=destination, name=name):
                response = self.client.post("/settings", data={
                    "csrf_token": token,
                    "theme": "dark",
                    "return_to": destination,
                    "return_backup": name
                })
                self.assertEqual(response.status_code, 400)

    def test_restore_preview_legacy_notice(self):
        self.directory.mkdir()
        legacy = self.directory / "pre-migration_2026-12-20_120000_abcdefgh.db"
        fixture = Path(__file__).parent / "fixtures" / "schema_v1.sql"

        with closing(connect_db(legacy)) as conn:
            conn.executescript(fixture.read_text(encoding="utf-8-sig"))

        response = self.preview(legacy)
        self.assertEqual(response.status_code, 200)
        self.assertIn('id="preview-migration-required"', response.get_data(as_text=True))
        self.assertTrue(PreviewParser(response).restore_enabled)
