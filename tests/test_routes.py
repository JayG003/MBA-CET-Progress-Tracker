import unittest
import json
import shutil
import sqlite3
import tempfile

from flask import Flask
from app import create_app
from contextlib import closing
from pathlib import Path

from database import (
    connect_db,
    get_or_create_institute,
    list_institutes,
    list_mocks,
    get_current_goals
)

from knowledge import (
    KnowledgeValidationError,
    get_active_pattern
)
class TestRoutes(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.project_root = Path(__file__).resolve().parents[1]

        self.db_path = (
            Path(self.temp_dir.name)
            / "data"
            / "cet_tracker.db"
        )

        self.knowledge_dir = (
            self.project_root / "knowledge_base"
        )

        self.app = create_app(
            db_path=self.db_path,
            knowledge_dir=self.knowledge_dir
        )

        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def test_app_creation(self):
        self.assertIsInstance(self.app, Flask)

    def test_home_page(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "MBA CET Mock Test Tracker",
            response.get_data(as_text=True)
        )

    def test_static_css(self):
        response = self.client.get(
            "/static/css/style.css"
        )
        self.addCleanup(response.close)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "text/css")

    def test_unknown_route(self):
        response = self.client.get("/invalid-route")

        self.assertEqual(response.status_code, 404)

    def test_startup_loads_knowledge(self):
        knowledge = self.app.extensions["knowledge"]

        self.assertEqual(len(knowledge), 9)

        pattern = get_active_pattern(knowledge)

        self.assertEqual(pattern["id"], "pattern2027")

        with self.assertRaises(TypeError):
            knowledge["exam_pattern"] = {}

    def test_startup_creates_database(self):
        self.assertTrue(self.db_path.is_file())

        self.assertEqual(
            self.app.config["DATABASE_PATH"],
            self.db_path
        )

        with closing(connect_db(self.db_path)) as conn:
            version = conn.execute(
                "PRAGMA user_version"
            ).fetchone()[0]

            tables = conn.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                AND name NOT LIKE 'sqlite_%'
                """
            ).fetchall()

            self.assertEqual(version, 1)

            self.assertEqual(
                {row["name"] for row in tables},
                {"institutes", "mock_tests", "goals"}
            )

    def test_startup_does_not_seed_data(self):
        with closing(connect_db(self.db_path)) as conn:
            self.assertEqual(len(list_institutes(conn)), 0)
            self.assertEqual(len(list_mocks(conn)), 0)
            self.assertIsNone(get_current_goals(conn))

    def test_startup_rejects_missing_knowledge(self):
        db_path = (
            Path(self.temp_dir.name)
            / "missing_knowledge"
            / "test.db"
        )

        missing_dir = (
            Path(self.temp_dir.name)
            / "nonexistent_knowledge"
        )

        with self.assertRaises(KnowledgeValidationError):
            create_app(
                db_path=db_path,
                knowledge_dir=missing_dir
            )

        self.assertFalse(db_path.exists())

    def test_startup_rejects_invalid_configuration(self):
        invalid_dir = (
            Path(self.temp_dir.name)
            / "invalid_knowledge"
        )

        shutil.copytree(
            self.knowledge_dir,
            invalid_dir
        )

        cases = (
            ("exam_pattern.json", "pattern2027", "marks", 200),
            ("analysis_rules.json", "defaults", "bonus_enabled", True)
        )

        for filename, record_id, field, value in cases:
            with self.subTest(filename=filename, field=field):
                path = invalid_dir / filename

                original = path.read_text(encoding="utf-8")
                data = json.loads(original)

                record = next(
                    r for r in data["records"]
                    if r["id"] == record_id
                )

                record["value"][field] = value

                path.write_text(
                    json.dumps(data),
                    encoding="utf-8"
                )

                db_path = (
                    Path(self.temp_dir.name)
                    / "invalid.db"
                )

                try:
                    with self.assertRaises(KnowledgeValidationError):
                        create_app(
                            db_path=db_path,
                            knowledge_dir=invalid_dir
                        )

                    self.assertFalse(db_path.exists())

                finally:
                    path.write_text(
                        original,
                        encoding="utf-8"
                    )

    def test_invalid_knowledge_preserves_existing_database(self):
        before = self.db_path.read_bytes()

        missing_dir = (
            Path(self.temp_dir.name)
            / "missing_knowledge"
        )

        with self.assertRaises(KnowledgeValidationError):
            create_app(
                db_path=self.db_path,
                knowledge_dir=missing_dir
            )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_restart_preserves_database_data(self):
        with closing(connect_db(self.db_path)) as conn:
            with conn:
                get_or_create_institute(
                    conn,
                    "Test Institute"
                )

        restarted_app = create_app(
            db_path=self.db_path,
            knowledge_dir=self.knowledge_dir
        )

        self.assertEqual(
            restarted_app.config["DATABASE_PATH"],
            self.db_path
        )

        with closing(connect_db(self.db_path)) as conn:
            institutes = list_institutes(conn)

            self.assertEqual(len(institutes), 1)

            self.assertEqual(
                institutes[0]["name"],
                "Test Institute"
            )

    def test_startup_preserves_corrupt_database(self):
        corrupt_path = (
            Path(self.temp_dir.name)
            / "corrupt.db"
        )

        original = b"This is not a SQLite database."

        corrupt_path.write_bytes(original)

        with self.assertRaises(sqlite3.DatabaseError):
            create_app(
                db_path=corrupt_path,
                knowledge_dir=self.knowledge_dir
            )

        self.assertEqual(
            corrupt_path.read_bytes(),
            original
        )
    
if __name__ == "__main__":
    unittest.main()