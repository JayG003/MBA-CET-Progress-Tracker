import sqlite3
import tempfile
import unittest

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from html.parser import HTMLParser
from pathlib import Path
from threading import Event
from unittest.mock import patch

import database
from app import create_app


OPTIONS = {
    "pattern_id": "pattern2027",
    "section_maxima": {
        "LR": 60,
        "AR": 10,
        "QA": 40,
        "VARC": 40
    }
}

URL = "/settings/backups"
RESTORE = URL + "/restore"


class RestoreFormParser(HTMLParser):

    def __init__(self, response):
        super().__init__()

        self.fields = {}
        self.inside = False
        self.action = None
        self.button = False

        self.feed(response.get_data(as_text=True))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if (
            tag == "button"
            and attrs.get("id") == "preview-restore-button"
        ):
            self.button = "disabled" not in attrs

        if (
            tag == "form"
            and attrs.get("id") == "restore-form"
        ):
            self.inside = True
            self.action = attrs.get("action")

        if self.inside and tag == "input" and "name" in attrs:
            self.fields[attrs["name"]] = attrs.get("value", "")

    def handle_endtag(self, tag):
        if tag == "form":
            self.inside = False


class TestRestoreRoutes(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)
        self.db = self.root / "data" / "test.db"
        self.backups = self.root / "backups"

        self.app = create_app(
            db_path=self.db,
            settings_path=self.root / "settings.json"
        )

        self.client = self.app.test_client()

        self.goal("General", (45, 8, 31, 32))
        self.goal("Hard", (0, 0, 0, 0))

        self.selected = database.backup_db(
            self.db,
            **OPTIONS
        )

        self.goal("General", (50, 10, 35, 35))
        self.goal("Medium", (45, 8, 30, 32))

    def goal(self, scope, targets):

        with closing(database.connect_db(self.db)) as conn, conn:

            database.save_goals(
                conn,
                dict(zip(
                    (
                        "pattern_id",
                        "lr_target",
                        "ar_target",
                        "qa_target",
                        "varc_target"
                    ),
                    ("pattern2027", *targets)
                )),
                section_maxima=OPTIONS["section_maxima"],
                goal_scope=scope
            )

    def preview(self, client=None, path=None):

        client = self.client if client is None else client
        path = self.selected if path is None else path

        return client.get(
            URL,
            query_string={"backup": path.name}
        )

    def form(self, client=None, path=None):

        response = self.preview(client, path)

        self.assertEqual(response.status_code, 200)

        form = RestoreFormParser(response)

        self.assertTrue(form.button)
        self.assertEqual(form.action, RESTORE)
        self.assertTrue(form.fields["restore_token"])
        self.assertTrue(form.fields["csrf_token"])

        return {
            **form.fields,
            "confirm_restore": "RESTORE"
        }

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
        }

    def recoveries(self):

        return sorted(
            self.backups.glob("pre-restore_*.db")
        )

    def assert_unchanged(self, before, files):

        self.assertEqual(self.records(), before)
        self.assertEqual(self.files(), files)

    def test_restore_route_preview_only_issues_bound_token(self):

        before, files = self.records(), self.files()

        form = self.form()

        self.assertEqual(
            set(form),
            {
                "csrf_token",
                "restore_token",
                "backup",
                "confirm_restore"
            }
        )

        self.assertEqual(form["backup"], self.selected.name)

        self.assert_unchanged(before, files)

    def test_restore_route_success_redirect_notice_and_exact_records(self):

        before = self.records()
        wanted = self.records(self.selected)
        files = self.files()

        form = self.form()

        with patch(
            "app.maybe_create_automatic_backup"
        ) as automatic:

            response = self.client.post(
                RESTORE,
                data=form
            )

            self.assertEqual(response.status_code, 303)
            self.assertEqual(response.headers["Location"], URL)

            page = self.client.get(URL)

            automatic.assert_not_called()

        self.assertEqual(self.records(), wanted)

        recovery, = self.recoveries()

        self.assertEqual(self.records(recovery), before)

        self.assertEqual(
            {k: self.files()[k] for k in files},
            files
        )

        html = page.get_data(as_text=True)

        self.assertIn('id="restore-success"', html)
        self.assertIn(self.selected.name, html)
        self.assertIn(recovery.name, html)

        self.assertNotIn(
            'id="restore-success"',
            self.client.get(URL).get_data(as_text=True)
        )

    def test_restore_route_get_never_changes_records(self):

        before, files = self.records(), self.files()

        self.assertEqual(
            self.client.get(RESTORE).status_code,
            405
        )

        self.assert_unchanged(before, files)

    def test_restore_route_rejects_missing_wrong_and_duplicate_csrf(self):

        form = self.form()

        before, files = self.records(), self.files()

        cases = [
            {
                k: v for k, v in form.items()
                if k != "csrf_token"
            },
            {
                **form,
                "csrf_token": "wrong"
            },
            {
                **form,
                "csrf_token": [
                    form["csrf_token"],
                    form["csrf_token"]
                ]
            }
        ]

        for data in cases:

            self.assertEqual(
                self.client.post(
                    RESTORE,
                    data=data
                ).status_code,
                403
            )

        self.assert_unchanged(before, files)

    def test_restore_route_requires_exact_typed_confirmation(self):

        form = self.form()

        before, files = self.records(), self.files()

        for value in (
            "",
            "restore",
            " RESTORE",
            "1",
            ["RESTORE", "RESTORE"]
        ):

            self.assertEqual(
                self.client.post(
                    RESTORE,
                    data={
                        **form,
                        "confirm_restore": value
                    }
                ).status_code,
                400
            )

        self.assert_unchanged(before, files)

    def test_restore_route_rejects_missing_duplicate_and_unknown_fields(self):

        form = self.form()

        before, files = self.records(), self.files()

        for data in (
            {
                k: v for k, v in form.items()
                if k != "restore_token"
            },
            {
                **form,
                "backup": [
                    form["backup"],
                    form["backup"]
                ]
            },
            {
                **form,
                "restore_token": [
                    form["restore_token"],
                    form["restore_token"]
                ]
            },
            {
                **form,
                "expected_current_fingerprint": "forged"
            }
        ):

            self.assertEqual(
                self.client.post(
                    RESTORE,
                    data=data
                ).status_code,
                400
            )

        self.assert_unchanged(before, files)

    def test_restore_route_rejects_forged_token(self):

        form = self.form()

        before, files = self.records(), self.files()

        self.assertEqual(
            self.client.post(
                RESTORE,
                data={
                    **form,
                    "restore_token": "forged"
                }
            ).status_code,
            409
        )

        self.assert_unchanged(before, files)

    def test_restore_route_binds_token_to_backup_filename(self):

        form = self.form()

        other = database.backup_db(
            self.db,
            **OPTIONS
        )

        before, files = self.records(), self.files()

        for filename in (other.name, "../test.db"):

            form = self.form()

            self.assertEqual(
                self.client.post(
                    RESTORE,
                    data={
                        **form,
                        "backup": filename
                    }
                ).status_code,
                409
            )

        self.assert_unchanged(before, files)

    def test_restore_route_token_is_session_specific(self):

        form = self.form()

        other_client = self.app.test_client()
        other = self.form(other_client)

        before, files = self.records(), self.files()

        self.assertEqual(
            other_client.post(
                RESTORE,
                data={
                    **form,
                    "csrf_token": other["csrf_token"]
                }
            ).status_code,
            409
        )

        self.assert_unchanged(before, files)

    def test_restore_route_refresh_and_close_invalidate_previous_token(self):

        old = self.form()
        new = self.form()

        self.assertNotEqual(
            old["restore_token"],
            new["restore_token"]
        )

        before, files = self.records(), self.files()

        self.assertEqual(
            self.client.post(
                RESTORE,
                data=old
            ).status_code,
            409
        )

        new = self.form()

        self.client.get(URL)

        self.assertEqual(
            self.client.post(
                RESTORE,
                data=new
            ).status_code,
            409
        )

        self.assert_unchanged(before, files)

    def test_restore_route_expired_confirmation(self):

        with patch(
            "app.monotonic",
            return_value=1000
        ):
            form = self.form()

        before, files = self.records(), self.files()

        with patch(
            "app.monotonic",
            return_value=1901
        ):

            self.assertEqual(
                self.client.post(
                    RESTORE,
                    data=form
                ).status_code,
                409
            )

        self.assert_unchanged(before, files)

    def test_restore_route_rejects_changed_current_records(self):

        form = self.form()

        self.goal("Easy", (55, 10, 35, 35))

        before, files = self.records(), self.files()

        self.assertEqual(
            self.client.post(
                RESTORE,
                data=form
            ).status_code,
            409
        )

        self.assert_unchanged(before, files)

    def test_restore_route_rejects_changed_or_corrupt_selected_backup(self):

        form = self.form()

        with closing(
            database.connect_db(self.selected)
        ) as conn, conn:

            conn.execute(
                "UPDATE goals SET lr_target=44 WHERE id=1"
            )

        before, files = self.records(), self.files()

        self.assertEqual(
            self.client.post(
                RESTORE,
                data=form
            ).status_code,
            409
        )

        self.assert_unchanged(before, files)

        form = self.form()

        self.selected.write_bytes(b"not sqlite")

        before, files = self.records(), self.files()

        self.assertEqual(
            self.client.post(
                RESTORE,
                data=form
            ).status_code,
            422
        )

        self.assert_unchanged(before, files)

    def test_restore_route_missing_backup(self):

        form = self.form()

        self.selected.unlink()

        before, files = self.records(), self.files()

        self.assertEqual(
            self.client.post(
                RESTORE,
                data=form
            ).status_code,
            404
        )

        self.assert_unchanged(before, files)

    def test_restore_route_consumes_confirmation_and_invalidates_old_forms(self):

        form = self.form()

        other = self.app.test_client()
        other_form = self.form(other)

        self.assertEqual(
            self.client.post(
                RESTORE,
                data=form
            ).status_code,
            303
        )

        before, files = self.records(), self.files()

        self.assertEqual(
            self.client.post(
                RESTORE,
                data=form
            ).status_code,
            403
        )

        self.assertEqual(
            other.post(
                "/goals",
                data={
                    "csrf_token": other_form["csrf_token"]
                }
            ).status_code,
            403
        )

        self.assert_unchanged(before, files)

        fresh = self.form(other)

        self.assertNotEqual(
            fresh["csrf_token"],
            other_form["csrf_token"]
        )

    def test_restore_route_failure_retains_recovery_and_hides_private_error(self):

        form = self.form()

        before = self.records()
        files = self.files()

        def interrupt(current, staged):

            current.execute("DELETE FROM goals")

            raise sqlite3.OperationalError(
                "private internal detail"
            )

        with patch.object(
            database,
            "_replace_restore_records",
            interrupt
        ):

            response = self.client.post(
                RESTORE,
                data=form
            )

        self.assertEqual(response.status_code, 503)

        html = response.get_data(as_text=True)

        recovery, = self.recoveries()

        self.assertIn(recovery.name, html)
        self.assertNotIn("private internal detail", html)

        self.assertEqual(self.records(), before)
        self.assertEqual(self.records(recovery), before)

        self.assertEqual(
            {k: self.files()[k] for k in files},
            files
        )

    def test_restore_route_recovery_creation_failure_is_safe(self):

        form = self.form()

        before, files = self.records(), self.files()

        with patch.object(
            database,
            "backup_db",
            side_effect=OSError("private disk detail")
        ):

            response = self.client.post(
                RESTORE,
                data=form
            )

        self.assertEqual(response.status_code, 503)

        self.assertNotIn(
            "private disk detail",
            response.get_data(as_text=True)
        )

        self.assert_unchanged(before, files)

    def test_restore_route_postcommit_verification_failure_not_success(self):

        form = self.form()

        wanted = self.records(self.selected)
        before = self.records()

        with patch(
            "app.preview_restore",
            side_effect=RuntimeError("private read detail")
        ):

            response = self.client.post(
                RESTORE,
                data=form
            )

        self.assertEqual(response.status_code, 503)

        html = response.get_data(as_text=True)

        self.assertIn("could not verify", html)
        self.assertNotIn('id="restore-success"', html)
        self.assertNotIn("private read detail", html)

        recovery, = self.recoveries()

        self.assertEqual(self.records(recovery), before)
        self.assertEqual(self.records(), wanted)

    def test_restore_route_legacy_backup_stays_intact(self):

        legacy = (
            self.backups
            / "pre-migration_2026-12-20_120000_abcdefgh.db"
        )

        fixture = (
            Path(__file__).parent
            / "fixtures"
            / "schema_v1.sql"
        )

        with closing(
            database.connect_db(legacy)
        ) as conn:

            conn.executescript(
                fixture.read_text(encoding="utf-8-sig")
            )

        raw = legacy.read_bytes()

        form = self.form(path=legacy)

        self.assertEqual(
            self.client.post(
                RESTORE,
                data=form
            ).status_code,
            303
        )

        self.assertEqual(legacy.read_bytes(), raw)
        self.assertEqual(self.records()["goals"], [])

        self.assertIn(
            "Schema version 2",
            self.client.get(URL).get_data(as_text=True)
        )

    def test_restore_route_serializes_requests_and_releases_lock(self):

        form = self.form()

        other = self.app.test_client()

        entered = Event()
        release = Event()
        reader_started = Event()
        reader_entered = Event()

        real_restore = database.restore_db
        real_preview = database.preview_restore

        def paused_restore(*args, **kwargs):

            entered.set()

            if not release.wait(5):
                raise RuntimeError("test timed out")

            return real_restore(*args, **kwargs)

        def observe_preview(*args, **kwargs):

            if kwargs.get("pattern_id"):
                reader_entered.set()

            return real_preview(*args, **kwargs)

        def read():

            reader_started.set()

            return self.preview(other)

        with patch(
            "app.restore_db",
            side_effect=paused_restore
        ), patch(
            "app.preview_restore",
            side_effect=observe_preview
        ), ThreadPoolExecutor(max_workers=2) as pool:

            writer = pool.submit(
                self.client.post,
                RESTORE,
                data=form
            )

            try:

                self.assertTrue(entered.wait(3))

                reader = pool.submit(read)

                self.assertTrue(reader_started.wait(3))
                self.assertFalse(reader_entered.wait(0.2))

            finally:

                release.set()

            self.assertEqual(
                writer.result(timeout=5).status_code,
                303
            )

            self.assertEqual(
                reader.result(timeout=5).status_code,
                200
            )

        self.assertTrue(reader_entered.is_set())

        self.assertEqual(
            self.client.get(URL).status_code,
            200
        )


if __name__ == "__main__":
    unittest.main()