import os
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


class TestRestore(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()

        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)
        self.db = self.root / "data" / "test.db"
        self.directory = self.root / "backups"

        database.init_db(
            self.db,
            pattern_id=PATTERN,
            section_maxima=MAXIMA
        )

    def goal(self, scope, targets):
        with closing(database.connect_db(self.db)) as conn, conn:
            database.save_goals(
                conn,
                {
                    "pattern_id": PATTERN,
                    **dict(zip(
                        (
                            "lr_target",
                            "ar_target",
                            "qa_target",
                            "varc_target"
                        ),
                        targets
                    ))
                },
                section_maxima=MAXIMA,
                goal_scope=scope
            )

    def mock(self, name, institute):
        with closing(database.connect_db(self.db)) as conn, conn:

            institute_id = database.get_or_create_institute(
                conn,
                institute
            )

            database.create_mock(
                conn,
                {
                    "mock_name": name,
                    "institute_id": institute_id,
                    "test_date": "2026-12-01",
                    "difficulty": "Hard",
                    "pattern_id": PATTERN,
                    "lr_marks": 42,
                    "ar_marks": 8,
                    "qa_marks": 27,
                    "varc_marks": 28,
                    "notes": "Keep notes"
                },
                section_maxima=MAXIMA,
                confirm_format=True
            )

    def backup(self):
        return database.backup_db(
            self.db,
            pattern_id=PATTERN,
            section_maxima=MAXIMA
        )

    def preview(self, backup):
        return database.preview_restore(
            self.db,
            backup.name,
            pattern_id=PATTERN,
            section_maxima=MAXIMA
        )

    def restore(self, backup, preview=None, **kwargs):

        if preview is None:
            preview = self.preview(backup)

        options = {
            "pattern_id": PATTERN,
            "section_maxima": MAXIMA,
            "expected_current_fingerprint":
                preview["current"]["fingerprint"],
            "expected_backup_fingerprint":
                preview["snapshot"]["fingerprint"],
            "confirm_restore": True
        }

        options.update(kwargs)

        return database.restore_db(
            self.db,
            backup.name,
            **options
        )

    def records(self, path=None):

        actual = self.db if path is None else path

        with closing(
            database.connect_db(actual, read_only=True)
        ) as conn:

            return {
                table: [
                    dict(row)
                    for row in conn.execute(
                        f"SELECT * FROM {table} ORDER BY id"
                    )
                ]
                for table in TABLES
            }

    def backup_state(self):

        if not self.directory.exists():
            return {}

        return {
            p.name: p.read_bytes()
            for p in self.directory.iterdir()
            if p.is_file()
        }

    def assert_integrity(self, path=None):

        actual = self.db if path is None else path

        with closing(
            database.connect_db(actual, read_only=True)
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

            self.assertEqual(
                conn.execute(
                    "PRAGMA user_version"
                ).fetchone()[0],
                2
            )

    def seeded(self):

        self.mock("First", "Institute A")

        self.goal("General", (45, 8, 31, 32))
        self.goal("Hard", (0, 0, 0, 0))
        self.goal("Hard", (42, 7, 26, 27))

        saved = self.backup()

        self.mock("Second", "Institute B")

        self.goal("Medium", (45, 8, 30, 32))
        self.goal("General", (50, 10, 35, 35))

        return saved

    def assert_unchanged(self, records, backups):
        self.assertEqual(self.records(), records)
        self.assertEqual(self.backup_state(), backups)

    def test_restore_exact_records_and_verified_recovery(self):

        selected = self.seeded()

        original = self.records()
        expected = self.records(selected)
        files = self.backup_state()

        preview = self.preview(selected)
        result = self.restore(selected, preview)

        recovery = result["recovery_path"]

        self.assertTrue(
            recovery.name.startswith("pre-restore_")
        )

        self.assertEqual(
            recovery.parent,
            self.directory
        )

        self.assertEqual(self.records(), expected)
        self.assertEqual(self.records(recovery), original)

        self.assert_integrity()
        self.assert_integrity(recovery)

        self.assertEqual(
            result["restored"]["fingerprint"],
            preview["snapshot"]["fingerprint"]
        )

        self.assertEqual(
            result["restored"]["profiles"]["Hard"]["versions"],
            2
        )

        self.assertIsNone(
            result["restored"]["profiles"]["Medium"]["total"]
        )

        self.assertEqual(
            result["backup"]["name"],
            selected.name
        )

        self.assertFalse(result["migrated"])

        after = self.backup_state()

        self.assertEqual(
            {k: after[k] for k in files},
            files
        )

        self.assertEqual(
            set(after) - set(files),
            {recovery.name}
        )

    def test_restore_requires_explicit_boolean_confirmation(self):

        selected = self.seeded()
        preview = self.preview(selected)

        before = self.records()
        files = self.backup_state()

        for value in (False, None, 1, "true", "RESTORE"):

            with self.subTest(value=value), self.assertRaises(ValueError):

                self.restore(
                    selected,
                    preview,
                    confirm_restore=value
                )

        self.assert_unchanged(before, files)

    def test_restore_rejects_malformed_fingerprints(self):

        selected = self.seeded()
        preview = self.preview(selected)

        before = self.records()
        files = self.backup_state()

        for field in (
            "expected_current_fingerprint",
            "expected_backup_fingerprint"
        ):

            for value in (None, "", 23, "0" * 63, "X" * 64):

                with self.subTest(
                    field=field,
                    value=value
                ), self.assertRaises(ValueError):

                    self.restore(
                        selected,
                        preview,
                        **{field: value}
                    )

        self.assert_unchanged(before, files)

    def test_restore_rejects_changed_current_database(self):

        selected = self.seeded()
        preview = self.preview(selected)

        self.goal("Easy", (55, 10, 35, 35))

        before = self.records()
        files = self.backup_state()

        with self.assertRaises(database.RestoreConflictError):
            self.restore(selected, preview)

        self.assert_unchanged(before, files)

    def test_restore_rejects_changed_backup_contents(self):

        selected = self.seeded()
        preview = self.preview(selected)

        with closing(
            database.connect_db(selected)
        ) as conn, conn:

            conn.execute(
                "UPDATE mock_tests SET lr_marks=43"
            )

        before = self.records()
        files = self.backup_state()

        with self.assertRaises(database.RestoreConflictError):
            self.restore(selected, preview)

        self.assert_unchanged(before, files)

    def test_restore_rejects_invalid_or_missing_selection(self):

        selected = self.seeded()
        preview = self.preview(selected)

        before = self.records()
        files = self.backup_state()

        for name in (
            "../" + selected.name,
            "..\\" + selected.name,
            str(selected),
            "C:\\backup\\test.db",
            "unmanaged.db"
        ):

            with self.subTest(name=name), self.assertRaises(ValueError):

                database.restore_db(
                    self.db,
                    name,
                    pattern_id=PATTERN,
                    section_maxima=MAXIMA,
                    expected_current_fingerprint=
                        preview["current"]["fingerprint"],
                    expected_backup_fingerprint=
                        preview["snapshot"]["fingerprint"],
                    confirm_restore=True
                )

        missing = (
            self.directory /
            "manual_2026-12-20_120000_abcdefgh.db"
        )

        with self.assertRaises(FileNotFoundError):
            self.restore(missing, preview)

        self.assert_unchanged(before, files)

    def test_restore_rejects_link_to_live_database(self):

        selected = self.seeded()
        preview = self.preview(selected)

        alias = (
            self.directory /
            "manual_2026-12-20_120000_abcdefgh.db"
        )

        try:
            os.link(self.db, alias)

        except OSError:

            alias.write_bytes(self.db.read_bytes())

            with patch.object(
                Path,
                "samefile",
                return_value=True
            ):

                with self.assertRaises(ValueError):
                    self.restore(alias, preview)

        else:

            with self.assertRaises(ValueError):
                self.restore(alias, preview)

    def test_restore_rejects_corrupt_or_incompatible_backup(self):

        selected = self.seeded()
        preview = self.preview(selected)

        for kind in ("corrupt", "newer", "extra_table"):

            candidate = self.backup()

            if kind == "corrupt":

                candidate.write_bytes(b"not SQLite")

            else:

                with closing(
                    database.connect_db(candidate)
                ) as conn, conn:

                    conn.execute(
                        "PRAGMA user_version=99"
                        if kind == "newer"
                        else "CREATE TABLE unexpected (id INTEGER)"
                    )

            before = self.records()
            files = self.backup_state()

            with self.subTest(kind=kind), self.assertRaises(
                database.InvalidBackupError
            ):

                self.restore(candidate, preview)

            self.assert_unchanged(before, files)

    def test_restore_rejects_nonstandalone_backup(self):

        selected = self.seeded()
        preview = self.preview(selected)

        Path(
            str(selected) + "-wal"
        ).write_bytes(b"external journal")

        before = self.records()
        files = self.backup_state()

        with self.assertRaises(database.InvalidBackupError):
            self.restore(selected, preview)

        self.assert_unchanged(before, files)

    def test_restore_rejects_invalid_records_and_foreign_keys(self):

        selected = self.seeded()
        preview = self.preview(selected)

        for kind in ("score", "foreign_key"):

            candidate = self.backup()

            with closing(
                database.connect_db(candidate)
            ) as conn:

                if kind == "score":

                    conn.execute(
                        "PRAGMA ignore_check_constraints=ON"
                    )

                    with conn:
                        conn.execute(
                            "UPDATE mock_tests SET lr_marks=61"
                        )

                else:

                    conn.execute(
                        "PRAGMA foreign_keys=OFF"
                    )

                    with conn:
                        conn.execute("DELETE FROM institutes")

            before = self.records()
            files = self.backup_state()

            with self.subTest(kind=kind), self.assertRaises(
                database.InvalidBackupError
            ):

                self.restore(candidate, preview)

            self.assert_unchanged(before, files)

    def test_restore_aborts_if_recovery_backup_creation_fails(self):

        selected = self.seeded()
        preview = self.preview(selected)

        before = self.records()
        files = self.backup_state()

        with patch.object(
            database,
            "backup_db",
            side_effect=OSError("disk full")
        ):

            with self.assertRaises(
                database.RestoreFailedError
            ) as failure:

                self.restore(selected, preview)

        self.assertIsNone(
            failure.exception.recovery_path
        )

        self.assert_unchanged(before, files)

    def test_restore_aborts_if_recovery_does_not_match_live_records(self):

        selected = self.seeded()
        preview = self.preview(selected)

        before = self.records()
        files = self.backup_state()

        with patch.object(
            database,
            "backup_db",
            return_value=selected
        ):

            with self.assertRaises(database.RestoreFailedError):
                self.restore(selected, preview)

        self.assert_unchanged(before, files)

    def test_restore_rolls_back_after_partial_replacement(self):

        selected = self.seeded()
        preview = self.preview(selected)

        before = self.records()
        files = self.backup_state()

        def fail_after_delete(current, staged):

            current.execute("DELETE FROM mock_tests")
            current.execute("DELETE FROM goals")

            raise sqlite3.OperationalError(
                "simulated interrupted restore"
            )

        with patch.object(
            database,
            "_replace_restore_records",
            fail_after_delete
        ):

            with self.assertRaises(
                database.RestoreFailedError
            ) as failure:

                self.restore(selected, preview)

        self.assertEqual(self.records(), before)

        recovery = failure.exception.recovery_path

        self.assertEqual(
            self.records(recovery),
            before
        )

        self.assert_integrity()

        after = self.backup_state()

        self.assertEqual(
            {k: after[k] for k in files},
            files
        )

    def test_restore_rolls_back_if_restored_fingerprint_mismatches(self):

        selected = self.seeded()
        preview = self.preview(selected)

        before = self.records()

        original = database._replace_restore_records

        def wrong_records(current, staged):

            original(current, staged)

            current.execute(
                "UPDATE mock_tests SET lr_marks=43"
            )

        with patch.object(
            database,
            "_replace_restore_records",
            wrong_records
        ):

            with self.assertRaises(
                database.RestoreFailedError
            ) as failure:

                self.restore(selected, preview)

        self.assertEqual(self.records(), before)

        self.assertEqual(
            self.records(failure.exception.recovery_path),
            before
        )

    def test_restore_holds_write_reservation_before_creating_recovery(self):

        selected = self.seeded()
        preview = self.preview(selected)

        original_backup_db = database.backup_db

        attempt = []

        def check_write_lock(*args, **kwargs):

            with closing(
                database.connect_db(self.db)
            ) as other:

                other.execute(
                    "PRAGMA busy_timeout=10"
                )

                with self.assertRaises(sqlite3.OperationalError):
                    other.execute("BEGIN IMMEDIATE")

            attempt.append(True)

            return original_backup_db(*args, **kwargs)

        with patch.object(
            database,
            "backup_db",
            side_effect=check_write_lock
        ):

            self.restore(selected, preview)

        self.assertEqual(attempt, [True])

    def test_restore_respects_existing_writer_lock(self):

        selected = self.seeded()
        preview = self.preview(selected)

        before = self.records()
        files = self.backup_state()

        original_connect = database.connect_db

        def fast_connect(path, **kwargs):

            conn = original_connect(path, **kwargs)

            conn.execute("PRAGMA busy_timeout=10")

            return conn

        with closing(
            database.connect_db(self.db)
        ) as writer:

            writer.execute("BEGIN IMMEDIATE")

            try:

                with patch.object(
                    database,
                    "connect_db",
                    side_effect=fast_connect
                ):

                    with self.assertRaises(database.RestoreFailedError):
                        self.restore(selected, preview)

            finally:

                writer.rollback()

        self.assert_unchanged(before, files)

    def test_restore_rolls_back_if_commit_is_blocked_by_reader(self):

        selected = self.seeded()
        preview = self.preview(selected)

        before = self.records()

        original_connect = database.connect_db

        def fast_connect(path, **kwargs):

            conn = original_connect(path, **kwargs)

            conn.execute("PRAGMA busy_timeout=10")

            return conn

        with closing(
            database.connect_db(self.db, read_only=True)
        ) as reader:

            reader.execute("BEGIN")

            reader.execute(
                "SELECT * FROM goals"
            ).fetchall()

            try:

                with patch.object(
                    database,
                    "connect_db",
                    side_effect=fast_connect
                ):

                    with self.assertRaises(
                        database.RestoreFailedError
                    ) as failure:

                        self.restore(selected, preview)

            finally:

                reader.rollback()

        self.assertEqual(self.records(), before)

        self.assertEqual(
            self.records(failure.exception.recovery_path),
            before
        )

        self.assert_integrity()

    def test_restore_rejects_invalid_current_schema_before_recovery(self):

        selected = self.seeded()
        preview = self.preview(selected)

        with closing(
            database.connect_db(self.db)
        ) as conn, conn:

            conn.execute(
                "CREATE TABLE unexpected (id INTEGER)"
            )

        before = self.records()
        files = self.backup_state()

        with self.assertRaises(
            database.RestoreFailedError
        ) as failure:

            self.restore(selected, preview)

        self.assertIsNone(
            failure.exception.recovery_path
        )

        self.assert_unchanged(before, files)

    def test_restore_preserves_committed_wal_records_in_recovery(self):

        selected = self.seeded()

        expected = self.records(selected)

        with closing(
            database.connect_db(self.db)
        ) as keeper:

            self.assertEqual(
                keeper.execute(
                    "PRAGMA journal_mode=WAL"
                ).fetchone()[0],
                "wal"
            )

            keeper.execute(
                "PRAGMA wal_autocheckpoint=0"
            )

            keeper.execute("BEGIN IMMEDIATE")

            keeper.execute(
                "UPDATE mock_tests "
                "SET notes='Committed WAL note' "
                "WHERE id=2"
            )

            keeper.commit()

            self.assertGreater(
                Path(
                    str(self.db) + "-wal"
                ).stat().st_size,
                0
            )

            before = self.records()

            result = self.restore(selected)

            self.assertEqual(
                self.records(result["recovery_path"]),
                before
            )

            self.assertEqual(
                self.records(),
                expected
            )

        self.assert_integrity()

    def test_restore_empty_backup_and_recover_original(self):

        selected = self.backup()

        self.mock("First", "Institute A")
        self.goal("General", (45, 8, 31, 32))

        before = self.records()

        result = self.restore(selected)

        self.assertEqual(
            self.records(),
            {table: [] for table in TABLES}
        )

        recovery = result["recovery_path"]

        self.restore(recovery)

        self.assertEqual(
            self.records(),
            before
        )

        self.assert_integrity()

    def test_restore_migrates_legacy_copy_only(self):

        self.seeded()

        legacy = (
            self.directory /
            "pre-migration_2026-12-20_120000_abcdefgh.db"
        )

        fixture = (
            Path(__file__).parent /
            "fixtures" /
            "schema_v1.sql"
        )

        with closing(
            database.connect_db(legacy)
        ) as conn:

            conn.executescript(
                fixture.read_text(encoding="utf-8-sig")
            )

            with conn:

                conn.execute("""
                    INSERT INTO goals (
                        id,
                        pattern_id,
                        lr_target,
                        ar_target,
                        qa_target,
                        varc_target,
                        effective_at
                    )
                    VALUES (
                        7, ?, 45, 8, 31, 32,
                        '2026-12-01T00:00:00+00:00'
                    )
                """, (PATTERN,))

        raw = legacy.read_bytes()
        old = self.records()

        result = self.restore(legacy)

        self.assertTrue(result["migrated"])

        self.assertEqual(
            result["restored"]["schema_version"],
            2
        )

        self.assertEqual(
            result["restored"]["profiles"]["General"]["total"],
            116
        )

        self.assertIsNone(
            result["restored"]["profiles"]["Hard"]["total"]
        )

        self.assertEqual(
            self.records()["goals"][0]["id"],
            7
        )

        self.assertEqual(
            self.records()["goals"][0]["goal_scope"],
            "General"
        )

        self.assertEqual(
            self.records(result["recovery_path"]),
            old
        )

        self.assertEqual(
            legacy.read_bytes(),
            raw
        )

        self.assert_integrity()

    def test_restore_legacy_wal_snapshot_creates_no_backup_sidecars(self):

        self.seeded()

        legacy = (
            self.directory /
            "pre-migration_2026-12-20_120000_abcdefgh.db"
        )

        fixture = (
            Path(__file__).parent /
            "fixtures" /
            "schema_v1.sql"
        )

        with closing(
            database.connect_db(legacy)
        ) as conn:

            self.assertEqual(
                conn.execute(
                    "PRAGMA journal_mode=WAL"
                ).fetchone()[0],
                "wal"
            )

            conn.executescript(
                fixture.read_text(encoding="utf-8-sig")
            )

            with conn:

                conn.execute("""
                    INSERT INTO goals (
                        pattern_id,
                        lr_target,
                        ar_target,
                        qa_target,
                        varc_target,
                        effective_at
                    )
                    VALUES (
                        ?, 45, 8, 31, 32,
                        '2026-12-01T00:00:00+00:00'
                    )
                """, (PATTERN,))

        self.assertFalse(
            Path(str(legacy) + "-wal").exists()
        )

        original = legacy.read_bytes()

        result = self.restore(legacy)

        self.assertTrue(
            result["migrated"]
        )

        self.assertEqual(
            result["restored"]["profiles"]["General"]["total"],
            116
        )

        self.assertEqual(
            legacy.read_bytes(),
            original
        )

        for suffix in ("-wal", "-shm", "-journal"):

            self.assertFalse(
                Path(str(legacy) + suffix).exists()
            )

        self.assert_integrity()

    def test_restore_missing_live_database_never_creates_new_one(self):

        selected = self.seeded()
        preview = self.preview(selected)

        files = self.backup_state()

        self.db.unlink()

        with self.assertRaises(RuntimeError):
            self.restore(selected, preview)

        self.assertFalse(
            self.db.exists()
        )

        self.assertEqual(
            self.backup_state(),
            files
        )


if __name__ == "__main__":
    unittest.main()