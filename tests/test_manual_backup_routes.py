import sqlite3
import tempfile
import unittest

from contextlib import closing
from datetime import datetime, timedelta, timezone
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

import database
from app import APP_VERSION, create_app


OPTIONS = {
    "pattern_id": "pattern2027",
    "section_maxima": {
        "LR": 60,
        "AR": 10,
        "QA": 40,
        "VARC": 40
    }
}

SETTINGS = "/settings"
MANUAL = "/settings/backups/manual"


class FormParser(HTMLParser):

    def __init__(self, response, form_id):
        super().__init__()

        self.form_id = form_id
        self.action = None
        self.method = None
        self.fields = {}
        self.inside = False

        self.feed(response.get_data(as_text=True))

    def handle_starttag(self, tag, attrs):

        attrs = dict(attrs)

        if tag == "form" and attrs.get("id") == self.form_id:

            self.inside = True
            self.action = attrs.get("action")
            self.method = attrs.get("method")

        if self.inside and tag == "input" and "name" in attrs:

            self.fields[attrs["name"]] = attrs.get("value", "")

    def handle_endtag(self, tag):

        if tag == "form":
            self.inside = False


class TestManualBackupRoutes(unittest.TestCase):

    def setUp(self):

        temporary = tempfile.TemporaryDirectory()

        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)
        self.db = self.root / "data" / "test.db"
        self.settings = self.root / "settings.json"
        self.backups = self.root / "backups"

        self.app = create_app(
            db_path=self.db,
            settings_path=self.settings
        )

        self.client = self.app.test_client()

    def form(self):

        response = self.client.get(SETTINGS)

        self.assertEqual(response.status_code, 200)

        form = FormParser(
            response,
            "manual-backup-form"
        )

        self.assertEqual(form.action, MANUAL)
        self.assertEqual(form.method, "post")

        self.assertEqual(
            set(form.fields),
            {"csrf_token"}
        )

        self.assertTrue(form.fields["csrf_token"])

        return form.fields

    def seed(self):

        with closing(database.connect_db(self.db)) as conn, conn:

            institute = database.get_or_create_institute(
                conn,
                "Backup Test Institute"
            )

            database.create_mock(
                conn,
                {
                    "mock_name": "Backup Test Mock",
                    "institute_id": institute,
                    "test_date": "2026-12-01",
                    "difficulty": "Easy",
                    "pattern_id": "pattern2027",
                    "lr_marks": 45,
                    "ar_marks": 8,
                    "qa_marks": 31,
                    "varc_marks": 32,
                    "notes": "Manual backup test"
                },
                section_maxima=OPTIONS["section_maxima"],
                confirm_format=True
            )

            database.save_goals(
                conn,
                {
                    "pattern_id": "pattern2027",
                    "lr_target": 45,
                    "ar_target": 8,
                    "qa_target": 31,
                    "varc_target": 32
                },
                section_maxima=OPTIONS["section_maxima"],
                goal_scope="General"
            )

    def records(self, path=None):

        path = self.db if path is None else path

        with closing(
            database.connect_db(path, read_only=True)
        ) as conn:

            return {
                table: [
                    dict(row)
                    for row in conn.execute(
                        f"SELECT * FROM {table} ORDER BY id"
                    )
                ]
                for table in (
                    "institutes",
                    "mock_tests",
                    "goals"
                )
            }

    def files(self):

        return {
            p.name: p.read_bytes()
            for p in self.backups.iterdir()
            if p.is_file()
        } if self.backups.exists() else {}

    def manuals(self):

        return sorted(
            self.backups.glob("manual_*.db")
        )

    def assert_verified(self, path):

        summary = database.validate_backup(
            path,
            **OPTIONS
        )

        self.assertEqual(
            summary["schema_version"],
            2
        )

        self.assertEqual(
            self.records(path),
            self.records()
        )

        with closing(
            database.connect_db(path, read_only=True)
        ) as conn:

            self.assertEqual(
                conn.execute(
                    "PRAGMA integrity_check"
                ).fetchone()[0],
                "ok"
            )

            self.assertEqual(
                conn.execute(
                    "PRAGMA foreign_key_check"
                ).fetchall(),
                []
            )

    def test_manual_backup_settings_information_and_form(self):

        page = self.client.get(SETTINGS)

        self.assertEqual(page.status_code, 200)

        html = page.get_data(as_text=True)

        for value in (
            APP_VERSION,
            str(self.db.resolve()),
            str(self.backups.resolve()),
            str(self.settings.resolve()),
            "2027",
            "150",
            "120",
            "External backup storage"
        ):

            self.assertIn(escape(value), html)

        for section, maximum in OPTIONS["section_maxima"].items():

            self.assertIn(
                f'id="settings-pattern-{section.lower()}">{maximum}</td>',
                html
            )

        self.form()

        self.assertEqual(self.manuals(), [])

    def test_manual_backup_get_is_not_allowed(self):

        before = self.files()

        self.assertEqual(
            self.client.get(MANUAL).status_code,
            405
        )

        self.assertEqual(self.files(), before)

    def test_manual_backup_rejects_invalid_csrf(self):

        form = self.form()
        before = self.files()

        for data in (
            {},
            {"csrf_token": "wrong"},
            {
                "csrf_token": [
                    form["csrf_token"],
                    form["csrf_token"]
                ]
            }
        ):

            with patch("app.backup_db") as backup:

                self.assertEqual(
                    self.client.post(
                        MANUAL,
                        data=data
                    ).status_code,
                    403
                )

                backup.assert_not_called()

            self.assertEqual(self.files(), before)

    def test_manual_backup_rejects_unknown_fields_and_query(self):

        form = self.form()
        before = self.files()

        for url, data in (
            (
                MANUAL,
                {**form, "backup_dir": "../"}
            ),
            (
                MANUAL,
                {**form, "category": "automatic"}
            ),
            (
                MANUAL + "?backup=other.db",
                form
            )
        ):

            with patch("app.backup_db") as backup:

                self.assertEqual(
                    self.client.post(
                        url,
                        data=data
                    ).status_code,
                    400
                )

                backup.assert_not_called()

            self.assertEqual(self.files(), before)

    def test_manual_backup_verified_snapshot_and_no_automatic_trigger(self):

        self.seed()

        self.app.extensions[
            "theme_manager"
        ].set_theme("dark")

        preferences = self.settings.read_bytes()

        form = self.form()

        original = self.records()
        before = self.files()

        with patch(
            "app.maybe_create_automatic_backup"
        ) as automatic:

            response = self.client.post(
                MANUAL,
                data=form
            )

            automatic.assert_not_called()

        self.assertEqual(response.status_code, 303)

        self.assertEqual(
            response.headers["Location"],
            SETTINGS
        )

        self.assertEqual(
            response.headers["Cache-Control"],
            "no-store"
        )

        path, = self.manuals()

        self.assert_verified(path)

        self.assertEqual(
            self.records(),
            original
        )

        self.assertEqual(
            self.settings.read_bytes(),
            preferences
        )

        self.assertEqual(
            {k: self.files()[k] for k in before},
            before
        )

        self.assertFalse(
            list(self.backups.glob("*.tmp"))
        )

    def test_manual_backup_success_notice_is_one_time_and_refresh_safe(self):

        form = self.form()

        response = self.client.post(
            MANUAL,
            data=form
        )

        self.assertEqual(response.status_code, 303)

        path, = self.manuals()

        page = self.client.get(
            response.headers["Location"]
        )

        html = page.get_data(as_text=True)

        self.assertIn(
            'id="manual-backup-success"',
            html
        )

        self.assertIn(path.name, html)

        self.assertIn(
            "backup=" + path.name,
            html
        )

        refreshed = self.client.get(SETTINGS)

        self.assertNotIn(
            'id="manual-backup-success"',
            refreshed.get_data(as_text=True)
        )

        self.assertEqual(
            self.manuals(),
            [path]
        )

    def test_manual_backup_can_save_empty_database(self):

        self.assertEqual(
            self.client.post(
                MANUAL,
                data=self.form()
            ).status_code,
            303
        )

        path, = self.manuals()

        self.assert_verified(path)

        self.assertEqual(
            self.records(path),
            {
                "institutes": [],
                "mock_tests": [],
                "goals": []
            }
        )

    def test_manual_backup_distinct_names_and_existing_backups_preserved(self):

        self.seed()

        form = self.form()

        for category in ("automatic", "pre-restore"):

            database.backup_db(
                self.db,
                category=category,
                **OPTIONS
            )

        before = self.files()

        for _ in range(2):

            self.assertEqual(
                self.client.post(
                    MANUAL,
                    data=form
                ).status_code,
                303
            )

        self.assertEqual(
            len(self.manuals()),
            2
        )

        self.assertEqual(
            {k: self.files()[k] for k in before},
            before
        )

        for path in self.manuals():

            self.assert_verified(path)

    def test_manual_backup_does_not_prune_automatic_backups(self):

        self.seed()

        form = self.form()

        for day in range(8):

            database.backup_db(
                self.db,
                category="automatic",
                now=(
                    datetime(
                        2026,
                        12,
                        1,
                        tzinfo=timezone.utc
                    )
                    + timedelta(days=day)
                ),
                **OPTIONS
            )

        before = self.files()

        self.assertGreater(
            len(list(
                self.backups.glob("automatic_*.db")
            )),
            7
        )

        self.assertEqual(
            self.client.post(
                MANUAL,
                data=form
            ).status_code,
            303
        )

        self.assertEqual(
            {k: self.files()[k] for k in before},
            before
        )

    def test_manual_backup_failure_is_safe_and_has_no_success_notice(self):

        self.seed()

        form = self.form()

        self.assertEqual(
            self.client.post(
                MANUAL,
                data=form
            ).status_code,
            303
        )

        before = self.files()
        original = self.records()

        for error in (
            OSError("private disk detail"),
            sqlite3.OperationalError("private SQL detail"),
            ValueError("private validation detail"),
            RuntimeError("private runtime detail")
        ):

            with patch(
                "app.backup_db",
                side_effect=error
            ):

                response = self.client.post(
                    MANUAL,
                    data=form
                )

            self.assertEqual(response.status_code, 503)

            html = response.get_data(as_text=True)

            self.assertIn(
                "Unable to create a verified backup",
                html
            )

            self.assertNotIn("private", html)

            self.assertNotIn(
                'id="manual-backup-success"',
                html
            )

            self.assertEqual(self.files(), before)
            self.assertEqual(self.records(), original)

        self.assertNotIn(
            'id="manual-backup-success"',
            self.client.get(SETTINGS).get_data(as_text=True)
        )

    def test_manual_backup_error_page_theme_return(self):

        form = self.form()

        with patch(
            "app.backup_db",
            side_effect=OSError("test disk failure")
        ):

            response = self.client.post(
                MANUAL,
                data=form
            )

        html = response.get_data(as_text=True)

        self.assertIn(
            'value="settings_page"',
            html
        )

        token = FormParser(
            response,
            "manual-backup-form"
        ).fields["csrf_token"]

        result = self.client.post(
            SETTINGS,
            data={
                "csrf_token": token,
                "theme": "dark",
                "return_to": "settings_page"
            }
        )

        self.assertEqual(result.status_code, 303)

        self.assertEqual(
            result.headers["Location"],
            SETTINGS
        )

        self.assertEqual(
            self.app.extensions["theme_manager"]
            .get_active_theme()["id"],
            "dark"
        )

    def test_manual_backup_integrates_with_restore_and_rejects_old_form(self):

        self.seed()

        form = self.form()

        self.assertEqual(
            self.client.post(
                MANUAL,
                data=form
            ).status_code,
            303
        )

        path, = self.manuals()

        with closing(database.connect_db(self.db)) as conn, conn:

            database.get_or_create_institute(
                conn,
                "Added After Backup"
            )

        preview = self.client.get(
            "/settings/backups",
            query_string={
                "backup": path.name
            }
        )

        self.assertEqual(preview.status_code, 200)

        restore = FormParser(
            preview,
            "restore-form"
        )

        response = self.client.post(
            restore.action,
            data={
                **restore.fields,
                "confirm_restore": "RESTORE"
            }
        )

        self.assertEqual(response.status_code, 303)

        self.assert_verified(path)

        before = self.files()

        self.assertEqual(
            self.client.post(
                MANUAL,
                data=form
            ).status_code,
            403
        )

        self.assertEqual(self.files(), before)


if __name__ == "__main__":
    unittest.main()