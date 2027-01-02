import sqlite3
import tempfile
import unittest

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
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

DAY = datetime(
    2026, 12, 20, 12,
    tzinfo=timezone.utc
)


class TestBackupPolicy(unittest.TestCase):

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

    def add_institute(self, name):

        with closing(
            database.connect_db(self.db)
        ) as conn:

            with conn:

                database.get_or_create_institute(
                    conn,
                    name
                )

    def backup(
        self,
        now=DAY,
        category="manual"
    ):

        return database.backup_db(
            self.db,
            pattern_id=PATTERN,
            section_maxima=MAXIMA,
            category=category,
            now=now
        )

    def auto(self, now=DAY):

        return database.maybe_create_automatic_backup(
            self.db,
            pattern_id=PATTERN,
            section_maxima=MAXIMA,
            now=now
        )

    def listing(self):

        return database.list_backups(
            self.directory
        )

    def categories(self, category):

        return [
            item["name"]
            for item in self.listing()
            if item["category"] == category
        ]

    def test_list_backups_missing_and_unmanaged_files(self):

        self.assertEqual(self.listing(), [])

        self.assertFalse(
            self.directory.exists()
        )

        self.directory.mkdir()

        (self.directory / "notes.txt").write_text("keep")

        (self.directory / "automatic_old.db").write_bytes(b"keep")

        (
            self.directory
            / "manual_2026-99-99_120000_abcdefgh.db"
        ).touch()

        (
            self.directory
            / "manual_2026-12-20_120000_abcdefgh.tmp"
        ).touch()

        (
            self.directory
            / "manual_2026-12-20_120000_abcdefgh.db"
        ).mkdir()

        self.assertEqual(self.listing(), [])

        self.assertEqual(
            len(list(self.directory.iterdir())),
            5
        )

    def test_list_backups_metadata_and_order(self):

        first = self.backup()

        second = self.backup(
            DAY + timedelta(days=1),
            "pre-restore"
        )

        migration = (
            self.directory
            / "pre-migration_2026-12-19_120000_abcdefgh.db"
        )

        migration.write_bytes(b"keep")

        rows = self.listing()

        self.assertEqual(
            [row["name"] for row in rows],
            [
                second.name,
                first.name,
                migration.name
            ]
        )

        self.assertEqual(
            rows[0]["category"],
            "pre-restore"
        )

        self.assertEqual(
            rows[0]["created_at"],
            DAY + timedelta(days=1)
        )

        self.assertEqual(
            rows[0]["size_bytes"],
            second.stat().st_size
        )

        self.assertEqual(
            rows[0]["path"],
            second
        )

    def test_empty_database_does_not_create_first_automatic_backup(self):

        self.assertIsNone(self.auto())

        self.assertEqual(self.listing(), [])

    def test_automatic_backups_once_per_day_and_next_day(self):

        self.add_institute("First")

        first = self.auto()

        self.assertIsNotNone(first)

        self.add_institute("Second")

        self.assertIsNone(
            self.auto(
                DAY + timedelta(hours=1)
            )
        )

        second = self.auto(
            DAY + timedelta(days=1)
        )

        self.assertIsNotNone(second)

        self.assertNotEqual(first, second)

        self.assertEqual(
            len(self.categories("automatic")),
            2
        )

        with closing(
            database.connect_db(
                second,
                read_only=True
            )
        ) as conn:

            self.assertEqual(
                len(database.list_institutes(conn)),
                2
            )

    def test_automatic_backups_skip_unchanged_data_after_vacuum(self):

        self.add_institute("Original")

        self.assertIsNotNone(self.auto())

        with closing(
            database.connect_db(self.db)
        ) as conn:

            conn.execute("VACUUM")

        self.assertIsNone(
            self.auto(
                DAY + timedelta(days=1)
            )
        )

        self.assertEqual(
            len(self.categories("automatic")),
            1
        )

    def test_automatic_backups_detect_edits_without_count_changes(self):

        self.add_institute("Original")

        before = self.backup()

        with closing(
            database.connect_db(self.db)
        ) as conn:

            with conn:

                conn.execute(
                    "UPDATE institutes SET name = 'Edited'"
                )

        result = self.auto()

        self.assertIsNotNone(result)

        with closing(
            database.connect_db(
                before,
                read_only=True
            )
        ) as conn:

            self.assertEqual(
                database.list_institutes(conn)[0]["name"],
                "Original"
            )

        with closing(
            database.connect_db(
                result,
                read_only=True
            )
        ) as conn:

            self.assertEqual(
                database.list_institutes(conn)[0]["name"],
                "Edited"
            )

    def test_automatic_backups_use_newest_valid_manual_baseline(self):

        self.add_institute("First")

        self.backup()

        self.assertIsNone(
            self.auto(
                DAY + timedelta(days=1)
            )
        )

        self.add_institute("Second")

        self.assertIsNotNone(
            self.auto(
                DAY + timedelta(days=1)
            )
        )

    def test_automatic_backups_use_local_day_not_utc_day(self):

        local = timezone(
            timedelta(
                hours=5,
                minutes=30
            )
        )

        before = datetime(
            2026, 12, 20, 23, 55,
            tzinfo=local
        )

        after = datetime(
            2026, 12, 21, 0, 5,
            tzinfo=local
        )

        self.add_institute("First")

        self.assertIsNotNone(
            self.auto(before)
        )

        self.add_institute("Second")

        self.assertIsNotNone(
            self.auto(after)
        )

        self.add_institute("Third")

        self.assertIsNone(
            self.auto(
                after + timedelta(hours=6)
            )
        )

        self.assertEqual(
            len(self.categories("automatic")),
            2
        )

    def test_automatic_backups_do_not_trust_corrupt_baselines(self):

        self.add_institute("First")

        valid = self.backup(
            DAY - timedelta(days=1)
        )

        self.add_institute("Second")

        corrupt = self.backup(
            DAY,
            "automatic"
        )

        corrupt.write_bytes(b"not sqlite")

        result = self.auto()

        self.assertIsNotNone(result)

        self.assertTrue(valid.exists())

        self.assertEqual(
            corrupt.read_bytes(),
            b"not sqlite"
        )

    def test_automatic_backups_include_committed_wal_changes(self):

        self.add_institute("First")

        self.backup()

        with closing(
            database.connect_db(self.db)
        ) as writer:

            writer.execute(
                "PRAGMA journal_mode=WAL"
            )

            writer.execute(
                "PRAGMA wal_autocheckpoint=0"
            )

            with writer:

                database.get_or_create_institute(
                    writer,
                    "Second"
                )

            writer.execute("BEGIN IMMEDIATE")

            database.get_or_create_institute(
                writer,
                "Uncommitted"
            )

            try:

                result = self.auto(
                    DAY + timedelta(days=1)
                )

                self.assertIsNotNone(result)

                self.assertTrue(
                    writer.in_transaction
                )

            finally:

                writer.rollback()

        with closing(
            database.connect_db(
                result,
                read_only=True
            )
        ) as conn:

            self.assertEqual(
                [
                    row["name"]
                    for row in database.list_institutes(conn)
                ],
                ["First", "Second"]
            )

        self.assertIsNone(
            self.auto(
                DAY + timedelta(days=2)
            )
        )

    def test_automatic_retention_keeps_seven_valid_and_protects_other_files(self):

        self.add_institute("Initial")

        manual = self.backup(
            DAY - timedelta(days=2)
        )

        recovery = self.backup(
            DAY - timedelta(days=1),
            "pre-restore"
        )

        migration = (
            self.directory
            / "pre-migration_2026-12-17_120000_abcdefgh.db"
        )

        migration.write_bytes(b"keep")

        unrelated = self.directory / "family.db"

        unrelated.write_bytes(b"keep")

        invalid = (
            self.directory
            / "automatic_2026-12-17_120000_abcdefgh.db"
        )

        invalid.write_bytes(b"keep")

        created = []

        for day in range(9):

            self.add_institute(
                f"Day {day}"
            )

            created.append(
                self.auto(
                    DAY + timedelta(days=day)
                )
            )

        for path in created[:2]:

            self.assertFalse(path.exists())

        for path in created[2:]:

            self.assertTrue(path.exists())

        for path in (
            manual,
            recovery,
            migration,
            unrelated,
            invalid
        ):

            self.assertTrue(path.exists())

        self.assertEqual(
            invalid.read_bytes(),
            b"keep"
        )

    def test_automatic_backup_failure_never_prunes_existing_backups(self):

        self.add_institute("First")

        for day in range(8):

            self.backup(
                DAY + timedelta(days=day),
                "automatic"
            )

        self.add_institute("Changed")

        original = {
            path.name: path.read_bytes()
            for path in self.directory.iterdir()
        }

        with patch.object(
            database,
            "backup_db",
            side_effect=OSError(
                "Cannot create backup"
            )
        ):

            with self.assertRaises(OSError):

                self.auto(
                    DAY + timedelta(days=8)
                )

        self.assertEqual(
            {
                path.name: path.read_bytes()
                for path in self.directory.iterdir()
            },
            original
        )

    def test_automatic_backup_threads_cannot_create_two_daily_backups(self):

        self.add_institute("First")

        with ThreadPoolExecutor(
            max_workers=2
        ) as pool:

            results = list(
                pool.map(
                    lambda _: self.auto(),
                    range(2)
                )
            )

        self.assertEqual(
            sum(
                path is not None
                for path in results
            ),
            1
        )

        self.assertEqual(
            len(self.categories("automatic")),
            1
        )