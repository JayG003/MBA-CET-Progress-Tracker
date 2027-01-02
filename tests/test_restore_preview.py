import os
import sqlite3
import tempfile
import unittest

from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import database


PATTERN = "pattern2027"
MAXIMA = {"LR": 60, "AR": 10, "QA": 40, "VARC": 40}
VALID_NAME = "manual_2026-12-20_120000_abcdefgh.db"


class TestRestorePreview(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.db = self.root / "data" / "test.db"
        self.directory = self.root / "backups"

        database.init_db(
            self.db, pattern_id=PATTERN, section_maxima=MAXIMA
        )

    def backup(self):
        return database.backup_db(
            self.db, pattern_id=PATTERN, section_maxima=MAXIMA
        )

    def preview(self, name):
        return database.preview_restore(
            self.db, name,
            pattern_id=PATTERN, section_maxima=MAXIMA
        )

    def goal(self, scope, targets):
        with closing(database.connect_db(self.db)) as conn:
            with conn:
                database.save_goals(
                    conn,
                    dict(zip(
                        ("pattern_id", "lr_target", "ar_target",
                         "qa_target", "varc_target"),
                        (PATTERN, *targets)
                    )),
                    section_maxima=MAXIMA, goal_scope=scope
                )

    def mock(self, name, institute_name):
        with closing(database.connect_db(self.db)) as conn:
            with conn:
                institute = database.get_or_create_institute(conn, institute_name)
                database.create_mock(
                    conn,
                    {
                        "mock_name": name, "institute_id": institute,
                        "test_date": "2026-12-01", "difficulty": "Hard",
                        "pattern_id": PATTERN, "lr_marks": 42, "ar_marks": 8,
                        "qa_marks": 27, "varc_marks": 28, "notes": "Keep"
                    },
                    section_maxima=MAXIMA, confirm_format=True
                )

    def test_preview_counts_for_current_and_backup(self):
        self.mock("First", "Institute A")
        self.goal("General", (45, 8, 31, 32))
        backup = self.backup()

        self.mock("Second", "Institute B")
        self.goal("General", (46, 8, 31, 32))

        result = self.preview(backup.name)

        self.assertEqual(result["backup"]["name"], backup.name)
        self.assertEqual(result["backup"]["size_bytes"], backup.stat().st_size)

        for key in ("institutes", "mock_tests", "goals"):
            self.assertEqual(result["current"][key], 2)
            self.assertEqual(result["snapshot"][key], 1)
            self.assertEqual(result["changes"][key], -1)

        self.assertEqual(result["snapshot"]["schema_version"], 2)
        self.assertFalse(result["migration_required"])

    def test_preview_independent_profiles_zero_and_missing(self):
        self.goal("General", (45, 8, 31, 32))
        self.goal("Hard", (0, 0, 0, 0))
        backup = self.backup()

        self.goal("General", (50, 10, 35, 35))
        self.goal("Hard", (42, 7, 26, 27))
        self.goal("Medium", (45, 8, 30, 32))

        result = self.preview(backup.name)
        current = result["current"]["profiles"]
        saved = result["snapshot"]["profiles"]

        self.assertEqual(current["General"]["total"], 130)
        self.assertEqual(saved["General"]["total"], 116)
        self.assertEqual(current["General"]["versions"], 2)
        self.assertEqual(saved["General"]["versions"], 1)

        self.assertEqual(current["Hard"]["total"], 102)
        self.assertEqual(saved["Hard"]["total"], 0)
        self.assertEqual(saved["Hard"]["targets"], {
            "lr": 0, "ar": 0, "qa": 0, "varc": 0
        })
        self.assertEqual(saved["Hard"]["versions"], 1)

        self.assertEqual(current["Medium"]["total"], 115)
        self.assertIsNone(saved["Medium"]["total"])
        self.assertIsNone(saved["Medium"]["targets"])
        self.assertEqual(saved["Medium"]["versions"], 0)
        self.assertIsNone(saved["Easy"]["total"])
        self.assertIsNone(current["Easy"]["total"])

    def test_preview_empty_backup_is_valid(self):
        backup = self.backup()
        self.mock("New", "Institute A")
        self.goal("Easy", (55, 10, 35, 35))

        result = self.preview(backup.name)

        for field in ("institutes", "mock_tests", "goals"):
            self.assertEqual(result["snapshot"][field], 0)
            self.assertEqual(result["changes"][field], -1)

        self.assertTrue(all(
            profile["total"] is None
            for profile in result["snapshot"]["profiles"].values()
        ))

    def test_preview_preserves_all_files_and_source_bytes(self):
        self.mock("First", "Institute A")
        first = self.backup()
        self.goal("Hard", (42, 7, 26, 27))
        self.backup()

        paths = [self.db, *self.directory.iterdir()]
        before = {path: path.read_bytes() for path in paths}

        self.preview(first.name)
        self.preview(first.name)

        self.assertEqual(
            {path: path.read_bytes() for path in paths},
            before
        )
        self.assertEqual(
            set(self.directory.iterdir()), set(paths[1:])
        )

    def test_preview_fingerprints_change_with_records(self):
        self.goal("General", (45, 8, 31, 32))
        backup = self.backup()
        first = self.preview(backup.name)

        self.assertEqual(
            first["snapshot"]["fingerprint"],
            first["current"]["fingerprint"]
        )

        self.goal("Hard", (42, 7, 26, 27))
        second = self.preview(backup.name)

        self.assertNotEqual(
            second["current"]["fingerprint"],
            first["current"]["fingerprint"]
        )
        self.assertEqual(
            second["snapshot"]["fingerprint"],
            first["snapshot"]["fingerprint"]
        )

        with closing(database.connect_db(backup)) as conn:
            with conn:
                conn.execute("UPDATE goals SET lr_target = 44")

        third = self.preview(backup.name)
        self.assertNotEqual(
            third["snapshot"]["fingerprint"],
            first["snapshot"]["fingerprint"]
        )

    def test_preview_rejects_invalid_and_missing_names(self):
        backup = self.backup()

        for name in (
            None, "", "..", "../" + backup.name,
            "..\\" + backup.name, str(backup),
            "C:\\backup\\" + backup.name,
            "backup.db", "manual_2026-99-99_120000_abcdefgh.db"
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.preview(name)

        with self.assertRaises(FileNotFoundError):
            self.preview(VALID_NAME)

    def test_preview_rejects_directory_and_symbolic_link(self):
        self.directory.mkdir()
        path = self.directory / VALID_NAME
        path.mkdir()

        with self.assertRaises(FileNotFoundError):
            self.preview(path.name)

        path.rmdir()

        try:
            path.symlink_to(self.db)
        except (OSError, NotImplementedError):
            # Windows may require Developer Mode for symbolic links.
            path.write_bytes(self.db.read_bytes())
            original_is_symlink = Path.is_symlink
            with patch.object(
                Path, "is_symlink",
                lambda candidate: candidate == path or original_is_symlink(candidate)
            ):
                with self.assertRaises(FileNotFoundError):
                    self.preview(path.name)
        else:
            with self.assertRaises(FileNotFoundError):
                self.preview(path.name)

    def test_preview_rejects_link_to_current_database(self):
        self.directory.mkdir()
        path = self.directory / VALID_NAME

        try:
            os.link(self.db, path)
        except OSError:
            path.write_bytes(self.db.read_bytes())
            with patch.object(Path, "samefile", return_value=True):
                with self.assertRaises(ValueError):
                    self.preview(path.name)
        else:
            with self.assertRaises(ValueError):
                self.preview(path.name)

    def test_preview_rejects_corruption_newer_schema_and_modified_schema(self):
        corrupt = self.backup()
        corrupt.write_bytes(b"not sqlite")

        newer = self.backup()
        with closing(database.connect_db(newer)) as conn:
            conn.execute("PRAGMA user_version=99")

        altered = self.backup()
        with closing(database.connect_db(altered)) as conn:
            conn.execute("CREATE TABLE unexpected (id INTEGER)")

        for path in (corrupt, newer, altered):
            original = path.read_bytes()
            with self.subTest(path=path.name):
                with self.assertRaises(database.InvalidBackupError):
                    self.preview(path.name)
                self.assertEqual(path.read_bytes(), original)

    def test_preview_rejects_invalid_records_and_foreign_keys(self):
        self.mock("First", "Institute A")
        invalid = self.backup()
        with closing(database.connect_db(invalid)) as conn:
            conn.execute("PRAGMA ignore_check_constraints=ON")
            with conn:
                conn.execute("UPDATE mock_tests SET lr_marks=61")

        invalid_fk = self.backup()
        with closing(database.connect_db(invalid_fk)) as conn:
            conn.execute("PRAGMA foreign_keys=OFF")
            with conn:
                conn.execute("DELETE FROM institutes")

        for path in (invalid, invalid_fk):
            with self.subTest(path=path.name):
                with self.assertRaises(database.InvalidBackupError):
                    self.preview(path.name)

    def test_preview_legacy_v1_preserves_file_without_migration(self):
        self.directory.mkdir()
        legacy = self.directory / "pre-migration_2026-12-20_120000_abcdefgh.db"
        fixture = Path(__file__).parent / "fixtures" / "schema_v1.sql"

        with closing(database.connect_db(legacy)) as conn:
            conn.executescript(fixture.read_text(encoding="utf-8-sig"))
            with conn:
                conn.execute("""
                    INSERT INTO goals (
                        pattern_id, lr_target, ar_target, qa_target,
                        varc_target, effective_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    PATTERN, 45, 8, 31, 32,
                    "2026-12-01T00:00:00+00:00"
                ))

        original = legacy.read_bytes()

        result = self.preview(legacy.name)

        self.assertTrue(result["migration_required"])
        self.assertEqual(result["snapshot"]["schema_version"], 1)

        profiles = result["snapshot"]["profiles"]
        self.assertEqual(profiles["General"]["total"], 116)
        self.assertEqual(profiles["General"]["versions"], 1)

        for scope in ("Easy", "Medium", "Hard"):
            self.assertIsNone(profiles[scope]["total"])
            self.assertEqual(profiles[scope]["versions"], 0)

        self.assertEqual(legacy.read_bytes(), original)

    def test_preview_current_database_failure_does_not_modify_backup(self):
        backup = self.backup()
        original = backup.read_bytes()
        self.db.unlink()

        with self.assertRaises(RuntimeError):
            self.preview(backup.name)

        self.assertFalse(self.db.exists())
        self.assertEqual(backup.read_bytes(), original)

    def test_legacy_wal_mode_preview_creates_no_sidecars(self):
        self.directory.mkdir()
        legacy = self.directory / "pre-migration_2026-12-20_120000_abcdefgh.db"
        fixture = Path(__file__).parent / "fixtures" / "schema_v1.sql"

        with closing(database.connect_db(legacy)) as conn:
            conn.executescript(fixture.read_text(encoding="utf-8-sig"))
            conn.execute("PRAGMA journal_mode=WAL")

            with conn:
                database.get_or_create_institute(conn, "Legacy")

        original = legacy.read_bytes()
        before = set(self.directory.iterdir())

        self.assertEqual(self.preview(legacy.name)["snapshot"]["institutes"], 1)
        self.assertEqual(database.validate_backup(
            legacy, pattern_id=PATTERN, section_maxima=MAXIMA
        )["schema_version"], 1)

        self.assertEqual(set(self.directory.iterdir()), before)
        self.assertEqual(legacy.read_bytes(), original)

    def test_preview_rejects_backup_with_nonempty_wal(self):
        backup = self.backup()

        with closing(database.connect_db(backup)) as writer:
            writer.execute("PRAGMA journal_mode=WAL")
            writer.execute("PRAGMA wal_autocheckpoint=0")

            with writer:
                database.get_or_create_institute(writer, "Committed")

            wal = Path(str(backup) + "-wal")
            original = wal.read_bytes()
            self.assertGreater(len(original), 0)

            with self.assertRaises(database.InvalidBackupError):
                self.preview(backup.name)

            self.assertEqual(wal.read_bytes(), original)

    def test_preview_reads_committed_live_wal_without_pending_changes(self):
        backup = self.backup()

        with closing(database.connect_db(self.db)) as writer:
            writer.execute("PRAGMA journal_mode=WAL")

            with writer:
                database.get_or_create_institute(writer, "Committed")

            writer.execute("BEGIN IMMEDIATE")
            database.get_or_create_institute(writer, "Pending")

            try:
                result = self.preview(backup.name)
                self.assertEqual(result["current"]["institutes"], 1)
                self.assertEqual(result["snapshot"]["institutes"], 0)
                self.assertTrue(writer.in_transaction)
            finally:
                writer.rollback()
