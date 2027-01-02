import sqlite3
import tempfile
import unittest

from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import database


PATTERN = "pattern2027"

MAXIMA = {
    "LR": 60,
    "AR": 10,
    "QA": 40,
    "VARC": 40
}

TABLES = (
    "institutes",
    "mock_tests",
    "goals"
)


class TestBackup(unittest.TestCase):

    def setUp(self):

        temporary = tempfile.TemporaryDirectory()

        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)

        self.db_path = (
            self.root / "data" / "test.db"
        )

        self.backup_dir = self.root / "backups"

        database.init_db(
            self.db_path,
            pattern_id=PATTERN,
            section_maxima=MAXIMA
        )

    def backup(self, path=None, **kwargs):

        return database.backup_db(
            self.db_path if path is None else path,
            pattern_id=PATTERN,
            section_maxima=MAXIMA,
            **kwargs
        )

    def validate(self, path):

        return database.validate_backup(
            path,
            pattern_id=PATTERN,
            section_maxima=MAXIMA
        )

    def records(self, path):

        with closing(database.connect_db(path)) as conn:

            return {
                table: [
                    dict(row)
                    for row in conn.execute(
                        f"SELECT * FROM {table} ORDER BY id"
                    )
                ]
                for table in TABLES
            }

    def seed(self):

        with closing(
            database.connect_db(self.db_path)
        ) as conn:

            with conn:

                institute = database.get_or_create_institute(
                    conn,
                    "Backup Institute"
                )

                database.create_mock(
                    conn,
                    {
                        "mock_name": "Backup Mock",
                        "institute_id": institute,
                        "test_date": "2026-12-01",
                        "difficulty": "Hard",
                        "pattern_id": PATTERN,
                        "lr_marks": 42,
                        "ar_marks": 8,
                        "qa_marks": 27,
                        "varc_marks": 28,
                        "notes": "Preserve notes"
                    },
                    section_maxima=MAXIMA,
                    confirm_format=True
                )

                for scope, targets in (
                    ("General", (45, 8, 31, 32)),
                    ("Hard", (0, 0, 0, 0)),
                    ("Hard", (42, 7, 26, 27))
                ):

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
                            (PATTERN, *targets)
                        )),
                        section_maxima=MAXIMA,
                        goal_scope=scope
                    )

    def test_snapshot_preserves_all_records(self):

        self.seed()

        before = self.records(self.db_path)

        original = self.db_path.read_bytes()

        backup = self.backup()

        self.assertEqual(
            backup.parent,
            self.backup_dir
        )

        self.assertTrue(
            backup.name.startswith("manual_")
        )

        self.assertEqual(backup.suffix, ".db")

        self.assertEqual(
            self.records(backup),
            before
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            original
        )

        self.assertEqual(
            self.validate(backup),
            {
                "schema_version": 2,
                "institutes": 1,
                "mock_tests": 1,
                "goals": 3
            }
        )

    def test_empty_database_and_unique_names(self):

        first = self.backup()
        second = self.backup()

        self.assertNotEqual(first, second)

        self.assertTrue(first.is_file())
        self.assertTrue(second.is_file())

        self.assertEqual(
            self.validate(first),
            {
                "schema_version": 2,
                "institutes": 0,
                "mock_tests": 0,
                "goals": 0
            }
        )

    def test_committed_wal_data_only(self):

        with closing(
            database.connect_db(self.db_path)
        ) as writer:

            self.assertEqual(
                writer.execute(
                    "PRAGMA journal_mode=WAL"
                ).fetchone()[0],
                "wal"
            )

            writer.execute(
                "PRAGMA wal_autocheckpoint=0"
            )

            with writer:

                database.get_or_create_institute(
                    writer,
                    "Committed"
                )

            writer.execute("BEGIN IMMEDIATE")

            database.get_or_create_institute(
                writer,
                "Uncommitted"
            )

            try:

                result = self.backup()

                self.assertEqual(
                    [
                        row["name"]
                        for row in self.records(
                            result
                        )["institutes"]
                    ],
                    ["Committed"]
                )

                self.assertTrue(writer.in_transaction)

            finally:

                writer.rollback()

        for suffix in ("-wal", "-shm", "-journal"):

            self.assertFalse(
                Path(str(result) + suffix).exists()
            )

    def test_missing_source_and_missing_validation_never_create_file(self):

        missing = self.root / "missing.db"

        with self.assertRaises(FileNotFoundError):

            self.backup(missing)

        with self.assertRaises(FileNotFoundError):

            self.validate(missing)

        self.assertFalse(missing.exists())

        self.assertFalse(self.backup_dir.exists())

    def test_validation_rejects_invalid_files_and_newer_schema(self):

        bad = self.root / "invalid.db"

        bad.write_bytes(b"not sqlite")

        original = bad.read_bytes()

        with self.assertRaises(sqlite3.DatabaseError):

            self.validate(bad)

        self.assertEqual(
            bad.read_bytes(),
            original
        )

        newer = self.backup()

        with closing(
            database.connect_db(newer)
        ) as conn:

            conn.execute("PRAGMA user_version=99")

        original = newer.read_bytes()

        with self.assertRaises(RuntimeError):

            self.validate(newer)

        self.assertEqual(
            newer.read_bytes(),
            original
        )

    def test_validation_rejects_modified_schema_and_foreign_keys(self):

        self.seed()

        altered = self.backup()

        with closing(
            database.connect_db(altered)
        ) as conn:

            conn.execute(
                "CREATE TABLE unexpected (id INTEGER)"
            )

        with self.assertRaises(RuntimeError):

            self.validate(altered)

        invalid_fk = self.backup()

        with closing(
            database.connect_db(invalid_fk)
        ) as conn:

            conn.execute("PRAGMA foreign_keys=OFF")

            with conn:

                conn.execute("DELETE FROM institutes")

        original = invalid_fk.read_bytes()

        with self.assertRaises(RuntimeError):

            self.validate(invalid_fk)

        self.assertEqual(
            invalid_fk.read_bytes(),
            original
        )

    def test_failed_verification_removes_temporary_backup(self):

        original = self.db_path.read_bytes()

        with patch.object(
            database,
            "validate_backup",
            side_effect=RuntimeError(
                "Verification failed"
            )
        ):

            with self.assertRaisesRegex(
                RuntimeError,
                "Verification failed"
            ):

                self.backup()

        self.assertEqual(
            self.db_path.read_bytes(),
            original
        )

        self.assertEqual(
            list(self.backup_dir.iterdir()),
            []
        )

    def test_v1_recovery_backup_can_be_validated_read_only(self):

        legacy = self.root / "legacy.db"

        fixture = (
            Path(__file__).parent
            / "fixtures"
            / "schema_v1.sql"
        )

        with closing(
            database.connect_db(legacy)
        ) as conn:

            conn.executescript(
                fixture.read_text(
                    encoding="utf-8-sig"
                )
            )

        original = legacy.read_bytes()

        self.assertEqual(
            self.validate(legacy)["schema_version"],
            1
        )

        self.assertEqual(
            legacy.read_bytes(),
            original
        )

        with self.assertRaises(RuntimeError):

            self.backup(legacy)

        self.assertEqual(
            legacy.read_bytes(),
            original
        )

    def test_category_validation_and_custom_directory(self):

        with self.assertRaises(ValueError):

            self.backup(category="../invalid")

        self.assertFalse(self.backup_dir.exists())

        custom = self.root / "custom"

        result = self.backup(
            backup_dir=custom,
            category="pre-restore"
        )

        self.assertEqual(result.parent, custom)

        self.assertTrue(
            result.name.startswith("pre-restore_")
        )

        self.assertEqual(
            self.validate(result)["schema_version"],
            2
        )

    def test_read_only_connection_rejects_writes(self):

        original = self.db_path.read_bytes()

        with closing(
            database.connect_db(
                self.db_path,
                read_only=True
            )
        ) as conn:

            with self.assertRaises(
                sqlite3.OperationalError
            ):

                conn.execute(
                    "CREATE TABLE forbidden (id INTEGER)"
                )

        self.assertEqual(
            self.db_path.read_bytes(),
            original
        )

    def test_invalid_marks_are_rejected_without_publishing_backup(self):

        self.seed()

        with closing(
            database.connect_db(self.db_path)
        ) as conn:

            conn.execute(
                "PRAGMA ignore_check_constraints=ON"
            )

            with conn:

                conn.execute(
                    "UPDATE mock_tests SET lr_marks=61"
                )

        original = self.db_path.read_bytes()

        with self.assertRaises(RuntimeError):

            self.validate(self.db_path)

        with self.assertRaises(RuntimeError):

            self.backup()

        self.assertEqual(
            self.db_path.read_bytes(),
            original
        )

        self.assertEqual(
            list(self.backup_dir.iterdir()),
            []
        )

    def test_locked_database_leaves_no_partial_backup(self):

        original = self.db_path.read_bytes()

        with closing(
            database.connect_db(self.db_path)
        ) as writer:

            writer.execute("BEGIN EXCLUSIVE")

            try:

                with self.assertRaises(
                    sqlite3.OperationalError
                ):

                    self.backup()

            finally:

                writer.rollback()

        self.assertEqual(
            self.db_path.read_bytes(),
            original
        )

        self.assertEqual(
            list(self.backup_dir.iterdir()),
            []
        )