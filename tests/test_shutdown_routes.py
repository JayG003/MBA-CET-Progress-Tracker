import tempfile
import unittest

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Event
from unittest.mock import patch

import database
from app import create_app
from test_manual_backup_routes import FormParser, OPTIONS


SETTINGS = "/settings"
EXIT = "/settings/shutdown"


class TestShutdownRoutes(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        root = Path(temporary.name)

        self.db = root / "data" / "test.db"
        self.settings = root / "settings.json"

        self.app = create_app(
            db_path=self.db,
            settings_path=self.settings
        )

        self.app.config["SHUTDOWN_AVAILABLE"] = True
        self.client = self.app.test_client()

    def form(self):
        page = self.client.get(SETTINGS)

        self.assertEqual(page.status_code, 200)

        form = FormParser(page, "shutdown-form")

        self.assertEqual(form.action, EXIT)
        self.assertEqual(form.method, "post")

        return {
            "csrf_token": form.fields["csrf_token"],
            "confirm_exit": "yes"
        }

    def test_shutdown_form_and_confirmation(self):
        page = self.client.get(SETTINGS)

        self.assertIn(
            'id="shutdown-form"',
            page.get_data(as_text=True)
        )

        self.assertIn(
            'id="confirm-exit"',
            page.get_data(as_text=True)
        )

        self.assertIn(
            "Closing a browser tab",
            page.get_data(as_text=True)
        )

        self.form()

        self.assertFalse(
            self.app.extensions[
                "shutdown_requested"
            ].is_set()
        )

    def test_shutdown_get_not_allowed(self):
        self.assertEqual(
            self.client.get(EXIT).status_code,
            405
        )

        self.assertFalse(
            self.app.extensions[
                "shutdown_requested"
            ].is_set()
        )

    def test_shutdown_requires_csrf(self):
        form = self.form()

        for token in (
            "wrong",
            [form["csrf_token"], form["csrf_token"]]
        ):
            response = self.client.post(
                EXIT,
                data={**form, "csrf_token": token}
            )

            self.assertEqual(response.status_code, 403)

        self.assertEqual(
            self.client.post(
                EXIT,
                data={"confirm_exit": "yes"}
            ).status_code,
            403
        )

        self.assertFalse(
            self.app.extensions[
                "shutdown_requested"
            ].is_set()
        )

    def test_shutdown_requires_explicit_confirmation(self):
        form = self.form()

        for data in (
            {"csrf_token": form["csrf_token"]},
            {**form, "confirm_exit": "no"},
            {**form, "confirm_exit": ["yes", "yes"]},
            {**form, "extra": "unexpected"}
        ):
            self.assertEqual(
                self.client.post(
                    EXIT,
                    data=data
                ).status_code,
                400
            )

        self.assertEqual(
            self.client.post(
                EXIT + "?force=1",
                data=form
            ).status_code,
            400
        )

        self.assertFalse(
            self.app.extensions[
                "shutdown_requested"
            ].is_set()
        )

    def test_shutdown_unavailable_in_unmanaged_server(self):
        self.app.config["SHUTDOWN_AVAILABLE"] = False

        form = self.form()

        self.assertEqual(
            self.client.post(
                EXIT,
                data=form
            ).status_code,
            503
        )

        self.assertFalse(
            self.app.extensions[
                "shutdown_requested"
            ].is_set()
        )

    def test_shutdown_preserves_data_and_backups(self):
        with closing(database.connect_db(self.db)) as conn, conn:
            database.get_or_create_institute(
                conn,
                "Shutdown Test"
            )

        form = self.form()

        path = database.backup_db(
            self.db,
            category="manual",
            **OPTIONS
        )

        before = (
            self.db.read_bytes(),
            path.read_bytes()
        )

        with patch(
            "app.maybe_create_automatic_backup"
        ) as automatic:

            response = self.client.post(
                EXIT,
                data=form
            )

            automatic.assert_not_called()

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.headers["Cache-Control"],
            "no-store"
        )

        self.assertIn(
            "Shutdown requested",
            response.get_data(as_text=True)
        )

        self.assertTrue(
            self.app.extensions[
                "shutdown_requested"
            ].is_set()
        )

        self.assertEqual(
            (
                self.db.read_bytes(),
                path.read_bytes()
            ),
            before
        )

    def test_shutdown_blocks_all_subsequent_application_requests(self):
        form = self.form()

        self.assertEqual(
            self.client.post(
                EXIT,
                data=form
            ).status_code,
            200
        )

        for path in (
            "/",
            SETTINGS,
            "/goals",
            "/mocks",
            "/analytics"
        ):
            self.assertEqual(
                self.client.get(path).status_code,
                503
            )

        self.assertEqual(
            self.client.post(
                EXIT,
                data=form
            ).status_code,
            503
        )

    def test_shutdown_waits_for_active_manual_backup(self):
        form = self.form()

        entered = Event()
        release = Event()
        exiting = Event()

        real_backup = database.backup_db

        def paused_backup(*args, **kwargs):
            entered.set()

            if not release.wait(5):
                raise RuntimeError(
                    "Test backup was not released"
                )

            return real_backup(*args, **kwargs)

        def send_exit():
            exiting.set()

            return self.client.post(
                EXIT,
                data=form
            )

        other = self.app.test_client()

        other_form = FormParser(
            other.get(SETTINGS),
            "manual-backup-form"
        ).fields

        with patch(
            "app.backup_db",
            side_effect=paused_backup
        ):
            with ThreadPoolExecutor(
                max_workers=2
            ) as pool:

                backup = pool.submit(
                    other.post,
                    "/settings/backups/manual",
                    data=other_form
                )

                try:
                    self.assertTrue(
                        entered.wait(5)
                    )

                    shutdown = pool.submit(
                        send_exit
                    )

                    self.assertTrue(
                        exiting.wait(5)
                    )

                    self.assertFalse(
                        self.app.extensions[
                            "shutdown_requested"
                        ].wait(0.1)
                    )

                finally:
                    release.set()

                self.assertEqual(
                    backup.result(
                        timeout=5
                    ).status_code,
                    303
                )

                self.assertEqual(
                    shutdown.result(
                        timeout=5
                    ).status_code,
                    200
                )

        backups = (
            self.db.parent.parent / "backups"
        )

        self.assertEqual(
            len(list(backups.glob("manual_*.db"))),
            1
        )

    def test_shutdown_rejects_untrusted_host(self):
        for host in (
            "example.com",
            "127.0.0.1.example.com",
            "localhost:99999"
        ):
            self.assertEqual(
                self.client.get(
                    SETTINGS,
                    headers={"Host": host}
                ).status_code,
                400
            )

        self.assertEqual(
            self.client.get(
                SETTINGS,
                headers={"Host": "localhost:8766"}
            ).status_code,
            200
        )

    def test_shutdown_rejects_non_loopback_peer(self):
        response = self.client.get(
            SETTINGS,
            environ_overrides={
                "REMOTE_ADDR": "192.0.2.10",
                "HTTP_X_FORWARDED_FOR": "127.0.0.1"
            }
        )

        self.assertEqual(
            response.status_code,
            403
        )

    def test_cross_origin_mutation_rejected(self):
        form = self.form()

        for origin in (
            "https://example.com",
            "null",
            "http://localhost:8766"
        ):
            response = self.client.post(
                EXIT,
                data=form,
                headers={"Origin": origin}
            )

            self.assertEqual(
                response.status_code,
                403
            )

        self.assertFalse(
            self.app.extensions[
                "shutdown_requested"
            ].is_set()
        )

        self.assertEqual(
            self.client.post(
                EXIT,
                data=form,
                headers={
                    "Origin": "http://localhost"
                }
            ).status_code,
            200
        )

    def test_cross_origin_manual_backup_rejected(self):
        form = FormParser(
            self.client.get(SETTINGS),
            "manual-backup-form"
        ).fields

        with patch("app.backup_db") as backup:

            response = self.client.post(
                "/settings/backups/manual",
                data=form,
                headers={
                    "Origin": "https://example.com"
                }
            )

            self.assertEqual(
                response.status_code,
                403
            )

            backup.assert_not_called()