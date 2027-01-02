import tempfile
import unittest

from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from app import create_app

from database import (
    connect_db,
    get_or_create_institute,
    list_backups,
    list_institutes,
    list_goal_versions
)


class TestAutomaticBackupRoutes(unittest.TestCase):

    def setUp(self):

        temporary = tempfile.TemporaryDirectory()

        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)

        self.db = self.root / "data" / "test.db"

        self.directory = self.root / "backups"

        self.app = self.make_app()

        self.client = self.app.test_client()

    def make_app(self):

        return create_app(
            db_path=self.db,
            settings_path=self.root / "settings.json"
        )

    def automatic_backups(self):

        return [
            row["path"]
            for row in list_backups(
                self.directory
            )
            if row["category"] == "automatic"
        ]

    def seed_institute(self):

        with closing(
            connect_db(self.db)
        ) as conn:

            with conn:

                get_or_create_institute(
                    conn,
                    "Route Backup Institute"
                )

    def goal_form(self):

        self.assertEqual(
            self.client.get("/goals").status_code,
            200
        )

        with self.client.session_transaction() as session:

            token = session["csrf_token"]

        return {
            "csrf_token": token,
            "goal_scope": "General",
            "lr_target": "45",
            "ar_target": "8",
            "qa_target": "31",
            "varc_target": "32"
        }

    def test_automatic_backup_on_startup_only_with_data(self):

        self.assertEqual(
            self.automatic_backups(),
            []
        )

        self.seed_institute()

        self.make_app()

        backups = self.automatic_backups()

        self.assertEqual(
            len(backups),
            1
        )

        with closing(
            connect_db(
                backups[0],
                read_only=True
            )
        ) as conn:

            self.assertEqual(
                list_institutes(conn)[0]["name"],
                "Route Backup Institute"
            )

        self.make_app()

        self.assertEqual(
            self.automatic_backups(),
            backups
        )

    def test_automatic_backup_on_successful_page_use(self):

        self.seed_institute()

        self.assertEqual(
            self.client.get("/").status_code,
            200
        )

        backups = self.automatic_backups()

        self.assertEqual(
            len(backups),
            1
        )

        self.assertEqual(
            self.client.get("/mocks").status_code,
            200
        )

        self.assertEqual(
            self.automatic_backups(),
            backups
        )

    def test_automatic_backup_after_successful_goal_commit(self):

        form = self.goal_form()

        self.assertEqual(
            self.automatic_backups(),
            []
        )

        response = self.client.post(
            "/goals",
            data=form
        )

        self.assertEqual(
            response.status_code,
            303
        )

        backups = self.automatic_backups()

        self.assertEqual(
            len(backups),
            1
        )

        with closing(
            connect_db(
                backups[0],
                read_only=True
            )
        ) as conn:

            goals = list_goal_versions(conn)

            self.assertEqual(len(goals), 1)

            self.assertEqual(
                goals[0]["qa_target"],
                31
            )

    def test_invalid_forms_and_static_requests_do_not_trigger_backup(self):

        form = self.goal_form()

        form["csrf_token"] = "wrong"

        with patch(
            "app.maybe_create_automatic_backup"
        ) as attempt:

            self.assertEqual(
                self.client.post(
                    "/goals",
                    data=form
                ).status_code,
                403
            )

            self.client.get(
                "/static/css/style.css"
            )

            self.client.get(
                "/not-an-app-page"
            )

            attempt.assert_not_called()

        self.assertEqual(
            self.automatic_backups(),
            []
        )

    def test_automatic_backup_failure_does_not_block_startup_or_saved_goal(self):

        form = self.goal_form()

        with patch(
            "app.maybe_create_automatic_backup",
            side_effect=OSError(
                "Backup directory unavailable"
            )
        ):

            restarted = self.make_app()

            self.assertIsNotNone(
                restarted
            )

            self.assertEqual(
                self.client.get("/").status_code,
                200
            )

            self.assertEqual(
                self.client.post(
                    "/goals",
                    data=form
                ).status_code,
                303
            )

        with closing(
            connect_db(
                self.db,
                read_only=True
            )
        ) as conn:

            self.assertEqual(
                len(
                    list_goal_versions(conn)
                ),
                1
            )

        self.assertEqual(
            self.automatic_backups(),
            []
        )