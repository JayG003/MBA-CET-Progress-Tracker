import json
import sqlite3
import tempfile
import unittest

from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from datetime import date, datetime, timedelta

from database import (
    connect_db,
    init_db,
    get_or_create_institute,
    list_institutes,
    create_mock,
    get_mock,
    list_mocks,
    update_mock,
    delete_mock,
    save_goals,
    get_current_goals,
    list_goal_versions,
    DuplicateMockError
)

class TestDatabase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        project_root = Path(__file__).resolve().parent.parent

        pattern_file = (
            project_root
            / "knowledge_base"
            / "exam_pattern.json"
        )

        with pattern_file.open(encoding="utf-8") as file:
            research = json.load(file)

        pattern = next(
            record
            for record in research["records"]
            if record["id"] == "pattern2027"
        )

        cls.pattern_id = pattern["id"]
        cls.section_maxima = (
            pattern["value"]["questions_and_max_marks"]
        )

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.db_path = (
            Path(self.temp_dir.name) / "test.db"
        )

    def initialize_database(self):
        init_db(
            self.db_path,
            pattern_id=self.pattern_id,
            section_maxima=self.section_maxima
        )

    def test_schema_creation(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            rows = conn.execute("""
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                AND name NOT LIKE 'sqlite_%'
            """).fetchall()

        tables = {row[0] for row in rows}

        self.assertEqual(
            tables,
            {"institutes", "mock_tests", "goals"}
        )

    def test_schema_version(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            version = conn.execute(
                "PRAGMA user_version"
            ).fetchone()[0]

        self.assertEqual(version, 2)

    def test_foreign_keys_enabled(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            enabled = conn.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0]

        self.assertEqual(enabled, 1)

    def test_init_preserves_existing_data(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                conn.execute("""
                    INSERT INTO institutes (
                        name, created_at
                    )
                    VALUES (?, ?)
                """, ("IMS", "2026-12-20T10:00:00+00:00"))

        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            result = conn.execute(
                "SELECT name FROM institutes"
            ).fetchone()

        self.assertEqual(result[0], "IMS")

    def test_reject_newer_schema_version(self):
        with closing(sqlite3.connect(self.db_path)) as conn:
            with conn:
                conn.execute("PRAGMA user_version = 99")

        with self.assertRaises(RuntimeError):
            self.initialize_database()

        with closing(sqlite3.connect(self.db_path)) as conn:
            version = conn.execute(
                "PRAGMA user_version"
            ).fetchone()[0]

        self.assertEqual(version, 99)

    def test_reject_unversioned_existing_database(self):
        with closing(sqlite3.connect(self.db_path)) as conn:
            with conn:
                conn.execute(
                    "CREATE TABLE existing_data (id INTEGER)"
                )

        with self.assertRaises(RuntimeError):
            self.initialize_database()

    def test_empty_institute_list(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            self.assertEqual(list_institutes(conn), [])


    def test_create_institute_and_persist(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(
                    conn, "  IMS  "
                )

        with closing(connect_db(self.db_path)) as conn:
            institutes = list_institutes(conn)

            self.assertEqual(len(institutes), 1)
            self.assertEqual(institutes[0]["id"], institute_id)
            self.assertEqual(institutes[0]["name"], "IMS")

            created_at = datetime.fromisoformat(
                institutes[0]["created_at"]
            )

            self.assertEqual(
                created_at.utcoffset(),
                timedelta(0)
            )


    def test_reuse_existing_institute(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                first_id = get_or_create_institute(
                    conn, "IMS Academy"
                )

                second_id = get_or_create_institute(
                    conn, "ims   academy"
                )

                third_id = get_or_create_institute(
                    conn, "  IMS Academy  "
                )

            self.assertEqual(first_id, second_id)
            self.assertEqual(first_id, third_id)
            self.assertEqual(len(list_institutes(conn)), 1)


    def test_unicode_institute_normalization(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                first_id = get_or_create_institute(
                    conn, "Straße Academy"
                )

                second_id = get_or_create_institute(
                    conn, "STRASSE Academy"
                )

            self.assertEqual(first_id, second_id)


    def test_institutes_alphabetical_order(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                get_or_create_institute(conn, "T.I.M.E.")
                get_or_create_institute(conn, "IMS")
                get_or_create_institute(conn, "Career Launcher")

            names = [
                row["name"]
                for row in list_institutes(conn)
            ]

            self.assertEqual(
                names,
                ["Career Launcher", "IMS", "T.I.M.E."]
            )


    def test_reject_invalid_institute_names(self):
        self.initialize_database()

        invalid_names = [
            "",
            "   ",
            "\t\n",
            None,
            123,
            True,
            "a" * 121
        ]

        with closing(connect_db(self.db_path)) as conn:
            for name in invalid_names:
                with self.subTest(name=name):
                    with self.assertRaises(ValueError):
                        get_or_create_institute(conn, name)

            self.assertEqual(list_institutes(conn), [])


    def test_database_rejects_duplicate_institute(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                get_or_create_institute(conn, "IMS")

            with self.assertRaises(sqlite3.IntegrityError):
                with conn:
                    conn.execute("""
                        INSERT INTO institutes (
                            name, created_at
                        )
                        VALUES (?, ?)
                    """, (
                        " ims ",
                        "2026-12-20T10:00:00+00:00"
                    ))

            self.assertEqual(len(list_institutes(conn)), 1)


    def test_institute_transaction_rollback(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:

            with self.assertRaises(RuntimeError):
                with conn:
                    get_or_create_institute(conn, "IMS")

                    raise RuntimeError(
                        "Simulated transaction failure"
                    )

            self.assertEqual(list_institutes(conn), [])

    def mock_data(self, institute_id, **changes):
        data = {
            "mock_name": "Mock 1",
            "institute_id": institute_id,
            "test_date": "2026-01-01",
            "difficulty": "Hard",
            "pattern_id": self.pattern_id,
            "lr_marks": 45,
            "ar_marks": 8,
            "qa_marks": 30,
            "varc_marks": 32
        }

        data.update(changes)

        return data


    def save_mock(self, conn, data, **options):
        return create_mock(
            conn,
            data,
            section_maxima=self.section_maxima,
            confirm_format=True,
            **options
        )

    def test_empty_mock_history(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            self.assertEqual(list_mocks(conn), [])
            self.assertIsNone(get_mock(conn, 9999))


    def test_create_mock_and_persist(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(conn, "IMS")

                data = self.mock_data(
                    institute_id,
                    notes="Review QA"
                )

                mock_id = self.save_mock(conn, data)

        with closing(connect_db(self.db_path)) as conn:
            result = get_mock(conn, mock_id)

            self.assertEqual(result["id"], mock_id)
            self.assertEqual(result["mock_name"], "Mock 1")
            self.assertEqual(result["institute_name"], "IMS")
            self.assertEqual(result["lr_marks"], 45)
            self.assertEqual(result["ar_marks"], 8)
            self.assertEqual(result["qa_marks"], 30)
            self.assertEqual(result["varc_marks"], 32)
            self.assertEqual(result["notes"], "Review QA")

            self.assertEqual(
                result["created_at"],
                result["updated_at"]
            )


    def test_valid_mark_boundaries(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(conn, "IMS")

                zero_marks = self.mock_data(
                    institute_id,
                    mock_name="Zero Marks",
                    lr_marks=0,
                    ar_marks=0,
                    qa_marks=0,
                    varc_marks=0
                )

                maximum_marks = self.mock_data(
                    institute_id,
                    mock_name="Maximum Marks",
                    **{
                        f"{section.lower()}_marks": maximum
                        for section, maximum
                        in self.section_maxima.items()
                    }
                )

                zero_id = self.save_mock(conn, zero_marks)
                max_id = self.save_mock(conn, maximum_marks)

            zero_result = get_mock(conn, zero_id)
            max_result = get_mock(conn, max_id)

            for section, maximum in self.section_maxima.items():
                column = f"{section.lower()}_marks"

                self.assertEqual(zero_result[column], 0)
                self.assertEqual(max_result[column], maximum)


    def test_reject_invalid_marks(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(conn, "IMS")

            for section, maximum in self.section_maxima.items():
                field = f"{section.lower()}_marks"

                invalid_values = [
                    -1, maximum + 1, 1.5, 1.0,
                    True, "1", "", None
                ]

                for value in invalid_values:
                    with self.subTest(field=field, value=value):
                        data = self.mock_data(institute_id)
                        data[field] = value

                        with self.assertRaises(ValueError):
                            with conn:
                                self.save_mock(conn, data)

                incomplete = self.mock_data(institute_id)
                del incomplete[field]

                with self.assertRaises(ValueError):
                    with conn:
                        self.save_mock(conn, incomplete)

            self.assertEqual(list_mocks(conn), [])


    def test_reject_invalid_mock_fields(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(conn, "IMS")

            invalid_cases = [
                ("mock_name", ""),
                ("mock_name", "a" * 161),
                ("institute_id", 9999),
                ("institute_id", True),
                ("difficulty", "hard"),
                ("difficulty", "Unknown"),
                ("test_date", "2026-02-30"),
                ("test_date", "01-01-2026"),
                (
                    "test_date",
                    (date.today() + timedelta(days=1)).isoformat()
                ),
                ("pattern_id", "pattern2026"),
                ("notes", "a" * 2001)
            ]

            for field, value in invalid_cases:
                with self.subTest(field=field, value=value):
                    data = self.mock_data(institute_id)
                    data[field] = value

                    with self.assertRaises(ValueError):
                        with conn:
                            self.save_mock(conn, data)

            self.assertEqual(list_mocks(conn), [])


    def test_requires_format_confirmation(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(conn, "IMS")

            with self.assertRaises(ValueError):
                with conn:
                    create_mock(
                        conn,
                        self.mock_data(institute_id),
                        section_maxima=self.section_maxima
                    )

            self.assertEqual(list_mocks(conn), [])


    def test_duplicate_mock_confirmation(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(conn, "IMS")

                first_id = self.save_mock(
                    conn,
                    self.mock_data(institute_id)
                )

            duplicate = self.mock_data(
                institute_id,
                mock_name=" mock   1 ",
                lr_marks=50
            )

            with self.assertRaises(DuplicateMockError) as error:
                with conn:
                    self.save_mock(conn, duplicate)

            self.assertIn(first_id, error.exception.existing_ids)
            self.assertEqual(len(list_mocks(conn)), 1)

            with conn:
                second_id = self.save_mock(
                    conn,
                    duplicate,
                    allow_duplicate=True
                )

            self.assertNotEqual(first_id, second_id)
            self.assertEqual(len(list_mocks(conn)), 2)


    def test_mock_chronological_order(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(conn, "IMS")

                first_id = self.save_mock(
                    conn,
                    self.mock_data(
                        institute_id,
                        mock_name="Later Mock",
                        test_date="2026-01-02"
                    )
                )

                second_id = self.save_mock(
                    conn,
                    self.mock_data(
                        institute_id,
                        mock_name="Earlier Mock"
                    )
                )

                third_id = self.save_mock(
                    conn,
                    self.mock_data(
                        institute_id,
                        mock_name="Same Date Mock"
                    )
                )

            ids = [row["id"] for row in list_mocks(conn)]

            self.assertEqual(
                ids,
                [second_id, third_id, first_id]
            )


    def test_mock_creation_transaction_rollback(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:

            with self.assertRaises(ValueError):
                with conn:
                    institute_id = get_or_create_institute(
                        conn, "IMS"
                    )

                    invalid_mock = self.mock_data(
                        institute_id,
                        lr_marks=61
                    )

                    self.save_mock(conn, invalid_mock)

            self.assertEqual(list_institutes(conn), [])
            self.assertEqual(list_mocks(conn), [])

    def test_update_mock_preserves_identity(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(
                    conn, "IMS"
                )

                mock_id = self.save_mock(
                    conn,
                    self.mock_data(institute_id)
                )

                old_timestamp = "2026-01-01T10:00:00+00:00"

                conn.execute("""
                    UPDATE mock_tests
                    SET created_at = ?, updated_at = ?
                    WHERE id = ?
                """, (old_timestamp, old_timestamp, mock_id))

                edited = self.mock_data(
                    institute_id,
                    mock_name="Corrected Mock",
                    lr_marks=50,
                    notes="Corrected LR marks"
                )

                updated_id = self.edit_mock(
                    conn,
                    mock_id,
                    edited
                )

            self.assertEqual(updated_id, mock_id)

        with closing(connect_db(self.db_path)) as conn:
            result = get_mock(conn, mock_id)

            self.assertEqual(result["id"], mock_id)
            self.assertEqual(result["lr_marks"], 50)
            self.assertEqual(result["mock_name"], "Corrected Mock")

            self.assertEqual(
                result["notes"],
                "Corrected LR marks"
            )

            self.assertEqual(
                result["created_at"],
                old_timestamp
            )

            self.assertGreater(
                datetime.fromisoformat(result["updated_at"]),
                datetime.fromisoformat(old_timestamp)
            )

            self.assertEqual(len(list_mocks(conn)), 1)


    def test_update_rejects_invalid_input(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(
                    conn, "IMS"
                )

                mock_id = self.save_mock(
                    conn,
                    self.mock_data(institute_id)
                )

            original = dict(get_mock(conn, mock_id))

            invalid_data = self.mock_data(
                institute_id,
                qa_marks=41
            )

            with self.assertRaises(ValueError):
                with conn:
                    self.edit_mock(
                        conn,
                        mock_id,
                        invalid_data
                    )

            self.assertEqual(
                dict(get_mock(conn, mock_id)),
                original
            )


    def test_update_duplicate_confirmation(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(
                    conn, "IMS"
                )

                first_id = self.save_mock(
                    conn,
                    self.mock_data(institute_id)
                )

                second_id = self.save_mock(
                    conn,
                    self.mock_data(
                        institute_id,
                        mock_name="Mock 2"
                    )
                )

            duplicate = self.mock_data(
                institute_id,
                mock_name=" mock 1 "
            )

            with self.assertRaises(DuplicateMockError) as error:
                with conn:
                    self.edit_mock(
                        conn,
                        second_id,
                        duplicate
                    )

            self.assertIn(
                first_id,
                error.exception.existing_ids
            )

            self.assertNotIn(
                second_id,
                error.exception.existing_ids
            )

            with conn:
                result_id = self.edit_mock(
                    conn,
                    second_id,
                    duplicate,
                    allow_duplicate=True
                )

            self.assertEqual(result_id, second_id)
            self.assertEqual(len(list_mocks(conn)), 2)


    def test_edit_confirmed_duplicate(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(
                    conn, "IMS"
                )

                first_id = self.save_mock(
                    conn,
                    self.mock_data(institute_id)
                )

                second_id = self.save_mock(
                    conn,
                    self.mock_data(institute_id),
                    allow_duplicate=True
                )

                corrected = self.mock_data(
                    institute_id,
                    lr_marks=50
                )

                self.edit_mock(
                    conn,
                    second_id,
                    corrected
                )

            self.assertEqual(
                get_mock(conn, first_id)["lr_marks"],
                45
            )

            self.assertEqual(
                get_mock(conn, second_id)["lr_marks"],
                50
            )


    def test_backdated_edit_changes_order(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(
                    conn, "IMS"
                )

                first_id = self.save_mock(
                    conn,
                    self.mock_data(
                        institute_id,
                        mock_name="Mock 1",
                        test_date="2026-01-02"
                    )
                )

                second_id = self.save_mock(
                    conn,
                    self.mock_data(
                        institute_id,
                        mock_name="Mock 2",
                        test_date="2026-01-03"
                    )
                )

                self.edit_mock(
                    conn,
                    second_id,
                    self.mock_data(
                        institute_id,
                        mock_name="Mock 2",
                        test_date="2026-01-01"
                    )
                )

            ids = [row["id"] for row in list_mocks(conn)]

            self.assertEqual(ids, [second_id, first_id])


    def test_delete_requires_confirmation(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(
                    conn, "IMS"
                )

                first_id = self.save_mock(
                    conn,
                    self.mock_data(institute_id)
                )

                second_id = self.save_mock(
                    conn,
                    self.mock_data(
                        institute_id,
                        mock_name="Mock 2"
                    )
                )

            with self.assertRaises(ValueError):
                with conn:
                    delete_mock(conn, first_id)

            self.assertIsNotNone(
                get_mock(conn, first_id)
            )

            with conn:
                deleted_id = delete_mock(
                    conn,
                    first_id,
                    confirm_delete=True
                )

            self.assertEqual(deleted_id, first_id)

        with closing(connect_db(self.db_path)) as conn:
            self.assertIsNone(
                get_mock(conn, first_id)
            )

            self.assertIsNotNone(
                get_mock(conn, second_id)
            )

            self.assertEqual(len(list_mocks(conn)), 1)
            self.assertEqual(len(list_institutes(conn)), 1)


    def test_update_and_delete_missing_mock(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(
                    conn, "IMS"
                )

            with self.assertRaises(LookupError):
                with conn:
                    self.edit_mock(
                        conn,
                        9999,
                        self.mock_data(institute_id)
                    )

            with self.assertRaises(LookupError):
                with conn:
                    delete_mock(
                        conn,
                        9999,
                        confirm_delete=True
                    )


    def test_update_and_delete_rollback(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(
                    conn, "IMS"
                )

                mock_id = self.save_mock(
                    conn,
                    self.mock_data(institute_id)
                )

            original = dict(get_mock(conn, mock_id))

            with self.assertRaises(RuntimeError):
                with conn:
                    self.edit_mock(
                        conn,
                        mock_id,
                        self.mock_data(
                            institute_id,
                            lr_marks=50
                        )
                    )

                    delete_mock(
                        conn,
                        mock_id,
                        confirm_delete=True
                    )

                    raise RuntimeError(
                        "Simulated transaction failure"
                    )

            self.assertEqual(
                dict(get_mock(conn, mock_id)),
                original
            )

    def edit_mock(self, conn, mock_id, data, **options):
        return update_mock(
            conn,
            mock_id,
            data,
            section_maxima=self.section_maxima,
            confirm_format=True,
            **options
        )

    def goal_data(self, **changes):
        data = {
            "pattern_id": self.pattern_id,
            "lr_target": 45,
            "ar_target": 8,
            "qa_target": 30,
            "varc_target": 32
        }

        data.update(changes)

        return data


    def save_goal_version(self, conn, data):
        return save_goals(
            conn,
            data,
            section_maxima=self.section_maxima
        )

    def test_no_initial_goals(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            self.assertIsNone(
                get_current_goals(conn, self.pattern_id)
            )

            self.assertEqual(
                list_goal_versions(conn, self.pattern_id),
                []
            )


    def test_save_goals_and_persist(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                goal_id = self.save_goal_version(
                    conn,
                    self.goal_data()
                )

        with closing(connect_db(self.db_path)) as conn:
            current = get_current_goals(
                conn,
                self.pattern_id
            )

            self.assertEqual(current["id"], goal_id)
            self.assertEqual(current["lr_target"], 45)
            self.assertEqual(current["ar_target"], 8)
            self.assertEqual(current["qa_target"], 30)
            self.assertEqual(current["varc_target"], 32)

            timestamp = datetime.fromisoformat(
                current["effective_at"]
            )

            self.assertEqual(
                timestamp.utcoffset(),
                timedelta(0)
            )


    def test_goal_version_history(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                first_id = self.save_goal_version(
                    conn,
                    self.goal_data()
                )

                second_id = self.save_goal_version(
                    conn,
                    self.goal_data(
                        lr_target=50,
                        qa_target=35
                    )
                )

            history = list_goal_versions(
                conn,
                self.pattern_id
            )

            current = get_current_goals(
                conn,
                self.pattern_id
            )

            self.assertEqual(len(history), 2)
            self.assertEqual(current["id"], second_id)

            self.assertEqual(history[1]["id"], first_id)
            self.assertEqual(history[1]["lr_target"], 45)
            self.assertEqual(history[1]["qa_target"], 30)

            self.assertEqual(current["lr_target"], 50)
            self.assertEqual(current["qa_target"], 35)


    def test_identical_goal_save_creates_version(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                first_id = self.save_goal_version(
                    conn,
                    self.goal_data()
                )

                second_id = self.save_goal_version(
                    conn,
                    self.goal_data()
                )

            self.assertNotEqual(first_id, second_id)

            self.assertEqual(
                len(list_goal_versions(conn, self.pattern_id)),
                2
            )


    def test_valid_goal_boundaries(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                zero_targets = self.goal_data(
                    lr_target=0,
                    ar_target=0,
                    qa_target=0,
                    varc_target=0
                )

                self.save_goal_version(conn, zero_targets)

            zero_goal = get_current_goals(
                conn,
                self.pattern_id
            )

            for section in self.section_maxima:
                field = f"{section.lower()}_target"
                self.assertEqual(zero_goal[field], 0)

            with conn:
                maximum_targets = self.goal_data(
                    **{
                        f"{section.lower()}_target": maximum
                        for section, maximum
                        in self.section_maxima.items()
                    }
                )

                self.save_goal_version(
                    conn,
                    maximum_targets
                )

            current = get_current_goals(
                conn,
                self.pattern_id
            )

            for section, maximum in self.section_maxima.items():
                field = f"{section.lower()}_target"

                self.assertEqual(
                    current[field],
                    maximum
                )


    def test_reject_invalid_goal_targets(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:

            for section, maximum in self.section_maxima.items():
                field = f"{section.lower()}_target"

                invalid_values = [
                    -1,
                    maximum + 1,
                    1.5,
                    1.0,
                    True,
                    "10",
                    "",
                    None
                ]

                for value in invalid_values:
                    with self.subTest(field=field, value=value):
                        data = self.goal_data()
                        data[field] = value

                        with self.assertRaises(ValueError):
                            with conn:
                                self.save_goal_version(
                                    conn, data
                                )

                incomplete = self.goal_data()
                del incomplete[field]

                with self.assertRaises(ValueError):
                    with conn:
                        self.save_goal_version(
                            conn, incomplete
                        )

            self.assertIsNone(
                get_current_goals(conn, self.pattern_id)
            )


    def test_reject_invalid_goal_pattern(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:

            invalid = self.goal_data(
                pattern_id="pattern2026"
            )

            with self.assertRaises(ValueError):
                with conn:
                    self.save_goal_version(conn, invalid)

            self.assertEqual(
                list_goal_versions(conn, self.pattern_id),
                []
            )


    def test_goal_version_ordering(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                first_id = self.save_goal_version(
                    conn,
                    self.goal_data()
                )

                second_id = self.save_goal_version(
                    conn,
                    self.goal_data(lr_target=50)
                )

                third_id = self.save_goal_version(
                    conn,
                    self.goal_data(lr_target=55)
                )

                recent = "2026-01-02T10:00:00+00:00"
                older = "2026-01-01T10:00:00+00:00"

                conn.execute("""
                    UPDATE goals
                    SET effective_at = ?
                    WHERE id IN (?, ?)
                """, (recent, first_id, third_id))

                conn.execute("""
                    UPDATE goals
                    SET effective_at = ?
                    WHERE id = ?
                """, (older, second_id))

            history = list_goal_versions(
                conn,
                self.pattern_id
            )

            ids = [row["id"] for row in history]

            self.assertEqual(
                ids,
                [third_id, first_id, second_id]
            )

            current = get_current_goals(
                conn,
                self.pattern_id
            )

            self.assertEqual(current["id"], third_id)


    def test_goal_changes_preserve_mock_results(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(
                    conn, "IMS"
                )

                mock_id = self.save_mock(
                    conn,
                    self.mock_data(institute_id)
                )

            original = dict(get_mock(conn, mock_id))

            with conn:
                self.save_goal_version(
                    conn,
                    self.goal_data()
                )

                self.save_goal_version(
                    conn,
                    self.goal_data(lr_target=55)
                )

            self.assertEqual(
                dict(get_mock(conn, mock_id)),
                original
            )


    def test_goal_transaction_rollback(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                first_id = self.save_goal_version(
                    conn,
                    self.goal_data()
                )

            with self.assertRaises(RuntimeError):
                with conn:
                    self.save_goal_version(
                        conn,
                        self.goal_data(lr_target=55)
                    )

                    raise RuntimeError(
                        "Simulated transaction failure"
                    )

            current = get_current_goals(
                conn,
                self.pattern_id
            )

            self.assertEqual(current["id"], first_id)

            self.assertEqual(
                len(list_goal_versions(conn, self.pattern_id)),
                1
            )

    def test_sql_rejects_invalid_mock_values(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(
                    conn, "IMS"
                )

            sql = """
                INSERT INTO mock_tests (
                    mock_name, institute_id, test_date,
                    difficulty, pattern_id,
                    lr_marks, ar_marks, qa_marks, varc_marks,
                    created_at, updated_at
                )
                VALUES (
                    :mock_name, :institute_id, :test_date,
                    :difficulty, :pattern_id,
                    :lr_marks, :ar_marks, :qa_marks, :varc_marks,
                    :created_at, :updated_at
                )
            """

            data = self.mock_data(institute_id)
            data["created_at"] = "2026-01-01T10:00:00+00:00"
            data["updated_at"] = data["created_at"]

            invalid = [
                ("difficulty", "Unknown"),
                ("pattern_id", "pattern2026"),
                ("institute_id", 9999)
            ]

            for section, maximum in self.section_maxima.items():
                field = f"{section.lower()}_marks"

                for value in (-1, maximum + 1, 0.5, None):
                    invalid.append((field, value))

            for field, value in invalid:
                with self.subTest(field=field, value=value):
                    broken = {**data, field: value}

                    with self.assertRaises(sqlite3.IntegrityError):
                        with conn:
                            conn.execute(sql, broken)

            self.assertEqual(list_mocks(conn), [])


    def test_sql_rejects_invalid_goal_values(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            sql = """
                INSERT INTO goals (
                    pattern_id, lr_target, ar_target,
                    qa_target, varc_target, effective_at
                )
                VALUES (
                    :pattern_id, :lr_target, :ar_target,
                    :qa_target, :varc_target, :effective_at
                )
            """

            data = self.goal_data()
            data["effective_at"] = "2026-01-01T10:00:00+00:00"

            invalid = [
                ("pattern_id", "pattern2026")
            ]

            for section, maximum in self.section_maxima.items():
                field = f"{section.lower()}_target"

                for value in (-1, maximum + 1, 0.5, None):
                    invalid.append((field, value))

            for field, value in invalid:
                with self.subTest(field=field, value=value):
                    broken = {**data, field: value}

                    with self.assertRaises(sqlite3.IntegrityError):
                        with conn:
                            conn.execute(sql, broken)

            self.assertEqual(
                list_goal_versions(conn, self.pattern_id),
                []
            )


    def test_referenced_institute_cannot_be_deleted(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                institute_id = get_or_create_institute(
                    conn, "IMS"
                )

                mock_id = self.save_mock(
                    conn,
                    self.mock_data(institute_id)
                )

            with self.assertRaises(sqlite3.IntegrityError):
                with conn:
                    conn.execute(
                        "DELETE FROM institutes WHERE id = ?",
                        (institute_id,)
                    )

            self.assertIsNotNone(get_mock(conn, mock_id))
            self.assertEqual(len(list_institutes(conn)), 1)


    def test_corrupt_database_preserved(self):
        original = b"Not a valid SQLite database"

        self.db_path.write_bytes(original)

        with self.assertRaises(sqlite3.DatabaseError):
            self.initialize_database()

        self.assertEqual(
            self.db_path.read_bytes(),
            original
        )


    def test_modified_schema_rejected(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                get_or_create_institute(conn, "IMS")

                conn.execute(
                    "DROP INDEX idx_mock_tests_date"
                )

        with self.assertRaises(RuntimeError):
            self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            self.assertEqual(
                len(list_institutes(conn)), 1
            )

            index = conn.execute("""
                SELECT name
                FROM sqlite_master
                WHERE type = 'index'
                AND name = 'idx_mock_tests_date'
            """).fetchone()

            self.assertIsNone(index)


    def test_invalid_maxima_do_not_create_database(self):
        invalid = dict(self.section_maxima)

        invalid["LR"] -= 1
        invalid["AR"] += 1

        with self.assertRaises(ValueError):
            init_db(
                self.db_path,
                pattern_id=self.pattern_id,
                section_maxima=invalid
            )

        self.assertFalse(self.db_path.exists())


    def test_schema_initialization_is_atomic(self):
        with patch(
            "database._validate_schema",
            side_effect=RuntimeError(
                "Simulated initialization failure"
            )
        ):
            with self.assertRaises(RuntimeError):
                self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:
            version = conn.execute(
                "PRAGMA user_version"
            ).fetchone()[0]

            self.assertEqual(version, 0)

            tables = conn.execute("""
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                AND name NOT GLOB 'sqlite_*'
            """).fetchall()

            self.assertEqual(tables, [])

        self.initialize_database()


    def test_database_write_lock_preserves_data(self):
        self.initialize_database()

        with closing(connect_db(self.db_path)) as first:
            with closing(connect_db(self.db_path)) as second:
                second.execute("PRAGMA busy_timeout = 0")

                with first:
                    get_or_create_institute(first, "IMS")

                    with self.assertRaises(sqlite3.OperationalError):
                        with second:
                            get_or_create_institute(
                                second,
                                "Career Launcher"
                            )

                names = [
                    row["name"]
                    for row in list_institutes(second)
                ]

                self.assertEqual(names, ["IMS"])

                with second:
                    get_or_create_institute(
                        second,
                        "Career Launcher"
                    )

                self.assertEqual(
                    len(list_institutes(second)),
                    2
                )
    def create_v1_fixture(self):
        fixture = (
            Path(__file__).parent
            / "fixtures"
            / "schema_v1.sql"
        )

        with closing(connect_db(self.db_path)) as conn:

            conn.executescript(
                fixture.read_text(encoding="utf-8-sig")
            )

            with conn:

                institute_id = get_or_create_institute(
                    conn, "Migration Institute"
                )

                create_mock(
                    conn,
                    {
                        "mock_name": "Migration Mock",
                        "institute_id": institute_id,
                        "test_date": "2025-01-01",
                        "difficulty": "Hard",
                        "pattern_id": self.pattern_id,
                        "lr_marks": 45,
                        "ar_marks": 8,
                        "qa_marks": 30,
                        "varc_marks": 32,
                        "notes": "Preserve this note."
                    },
                    section_maxima=self.section_maxima,
                    confirm_format=True
                )

                conn.executemany("""
                    INSERT INTO goals (
                        id,
                        pattern_id,
                        lr_target,
                        ar_target,
                        qa_target,
                        varc_target,
                        effective_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, [
                    (
                        3, self.pattern_id,
                        0, 0, 0, 0,
                        "2025-01-01T00:00:00+00:00"
                    ),
                    (
                        8, self.pattern_id,
                        45, 8, 31, 32,
                        "2025-01-02T00:00:00+00:00"
                    )
                ])

    def read_migration_records(self, path):

        with closing(connect_db(path)) as conn:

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

    def migration_backups(self):

        return sorted(
            (self.db_path.parent / "backups").glob(
                "pre-migration_*.db"
            )
        )

    def test_migration_fresh_schema_and_scope_constraint(self):

        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:

            self.assertEqual(
                conn.execute(
                    "PRAGMA user_version"
                ).fetchone()[0],
                2
            )

            index = conn.execute(
                "PRAGMA index_info(idx_goals_current)"
            ).fetchall()

            self.assertEqual(
                [row["name"] for row in index],
                [
                    "pattern_id",
                    "goal_scope",
                    "effective_at",
                    "id"
                ]
            )

            with conn:

                goal_id = save_goals(
                    conn,
                    {
                        "pattern_id": self.pattern_id,
                        "lr_target": 45,
                        "ar_target": 8,
                        "qa_target": 31,
                        "varc_target": 32
                    },
                    section_maxima=self.section_maxima
                )

            self.assertEqual(
                conn.execute(
                    "SELECT goal_scope FROM goals WHERE id = ?",
                    (goal_id,)
                ).fetchone()[0],
                "General"
            )

            for invalid in (None, "", "Impossible"):

                with self.subTest(scope=invalid):

                    with self.assertRaises(
                        sqlite3.IntegrityError
                    ):

                        with conn:

                            conn.execute(
                                """
                                UPDATE goals
                                SET goal_scope = ?
                                WHERE id = ?
                                """,
                                (invalid, goal_id)
                            )

        self.assertEqual(self.migration_backups(), [])

    def test_migration_preserves_v1_records_and_verified_backup(self):

        self.create_v1_fixture()

        before = self.read_migration_records(
            self.db_path
        )

        self.initialize_database()

        after = self.read_migration_records(
            self.db_path
        )

        self.assertEqual(
            after["institutes"],
            before["institutes"]
        )

        self.assertEqual(
            after["mock_tests"],
            before["mock_tests"]
        )

        self.assertEqual(
            after["goals"],
            [
                {**row, "goal_scope": "General"}
                for row in before["goals"]
            ]
        )

        with closing(connect_db(self.db_path)) as conn:

            self.assertEqual(
                conn.execute(
                    "PRAGMA user_version"
                ).fetchone()[0],
                2
            )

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

        backups = self.migration_backups()

        self.assertEqual(len(backups), 1)

        self.assertEqual(
            self.read_migration_records(backups[0]),
            before
        )

        with closing(connect_db(backups[0])) as conn:

            self.assertEqual(
                conn.execute(
                    "PRAGMA user_version"
                ).fetchone()[0],
                1
            )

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

        self.initialize_database()

        self.assertEqual(
            self.migration_backups(),
            backups
        )

        self.assertEqual(
            self.read_migration_records(self.db_path),
            after
        )

    def test_migration_rejects_modified_v1_schema(self):

        self.create_v1_fixture()

        with closing(connect_db(self.db_path)) as conn:

            with conn:

                conn.execute(
                    "DROP INDEX idx_goals_current"
                )

        before = self.db_path.read_bytes()

        with self.assertRaises(RuntimeError):

            self.initialize_database()

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

        self.assertEqual(
            self.migration_backups(),
            []
        )

    def test_migration_backup_failure_aborts(self):

        self.create_v1_fixture()

        before = self.db_path.read_bytes()

        with patch(
            "database._create_migration_backup",
            side_effect=OSError(
                "Simulated backup failure"
            ),
            create=True
        ):

            with self.assertRaises(OSError):

                self.initialize_database()

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

        self.assertEqual(
            self.migration_backups(),
            []
        )

    def test_migration_rolls_back_and_retains_backup(self):

        from database import _validate_schema

        self.create_v1_fixture()

        before = self.read_migration_records(
            self.db_path
        )

        def fail_after_upgrade(conn, schema, *args, **kwargs):

            version = conn.execute(
                "PRAGMA user_version"
            ).fetchone()[0]

            if version == 2:

                raise RuntimeError(
                    "Simulated migration validation failure"
                )

            return _validate_schema(
                conn, schema, *args, **kwargs
            )

        with patch(
            "database._validate_schema",
            side_effect=fail_after_upgrade
        ):

            with self.assertRaisesRegex(
                RuntimeError,
                "Simulated migration"
            ):

                self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:

            self.assertEqual(
                conn.execute(
                    "PRAGMA user_version"
                ).fetchone()[0],
                1
            )

            self.assertNotIn(
                "goal_scope",
                [
                    row["name"]
                    for row in conn.execute(
                        "PRAGMA table_info(goals)"
                    )
                ]
            )

        self.assertEqual(
            self.read_migration_records(self.db_path),
            before
        )

        backups = self.migration_backups()

        self.assertEqual(len(backups), 1)

        self.assertEqual(
            self.read_migration_records(backups[0]),
            before
        )

    def test_migration_backup_includes_committed_wal_data(self):

        self.create_v1_fixture()

        with closing(connect_db(self.db_path)) as conn:

            self.assertEqual(
                conn.execute(
                    "PRAGMA journal_mode = WAL"
                ).fetchone()[0],
                "wal"
            )

            with conn:

                get_or_create_institute(
                    conn, "WAL Institute"
                )

            before = self.read_migration_records(
                self.db_path
            )

            self.initialize_database()

            backups = self.migration_backups()

            self.assertEqual(len(backups), 1)

            self.assertEqual(
                self.read_migration_records(backups[0]),
                before
            )

            self.assertEqual(
                conn.execute(
                    "PRAGMA user_version"
                ).fetchone()[0],
                2
            )

    def test_migration_existing_goal_api_remains_general(self):

        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:

            with conn:

                goal_id = save_goals(
                    conn,
                    {
                        "pattern_id": self.pattern_id,
                        "lr_target": 45,
                        "ar_target": 8,
                        "qa_target": 31,
                        "varc_target": 32
                    },
                    section_maxima=self.section_maxima
                )

                conn.execute("""
                    INSERT INTO goals (
                        pattern_id,
                        lr_target,
                        ar_target,
                        qa_target,
                        varc_target,
                        effective_at,
                        goal_scope
                    )
                    VALUES (
                        ?, 40, 7, 26, 27, ?, 'Hard'
                    )
                """, (
                    self.pattern_id,
                    "2099-01-01T00:00:00+00:00"
                ))

            self.assertEqual(
                get_current_goals(conn)["id"],
                goal_id
            )

            self.assertEqual(
                [
                    row["id"]
                    for row in list_goal_versions(conn)
                ],
                [goal_id]
            )

    def test_migration_invalid_backup_is_removed(self):

        from database import _validate_schema

        self.create_v1_fixture()

        before = self.db_path.read_bytes()

        def fail_backup_validation(conn, schema, *args, **kwargs):

            main_path = Path(
                conn.execute(
                    "PRAGMA database_list"
                ).fetchone()[2]
            )

            if main_path.name.startswith(
                "pre-migration_"
            ):

                raise RuntimeError(
                    "Simulated backup validation failure"
                )

            return _validate_schema(
                conn, schema, *args, **kwargs
            )

        with patch(
            "database._validate_schema",
            side_effect=fail_backup_validation
        ):

            with self.assertRaisesRegex(
                RuntimeError,
                "Simulated backup validation"
            ):

                self.initialize_database()

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

        self.assertEqual(
            self.migration_backups(),
            []
        )

    def test_migration_data_layout_uses_sibling_backup_directory(self):

        root = self.db_path.parent

        self.db_path = (
            root / "data" / "cet_tracker.db"
        )

        self.db_path.parent.mkdir()

        self.create_v1_fixture()

        self.initialize_database()

        self.assertEqual(
            len(list(
                (root / "backups").glob(
                    "pre-migration_*.db"
                )
            )),
            1
        )

        self.assertFalse(
            (root / "data" / "backups").exists()
        )

    def save_profile(self, conn, scope, **changes):

        return save_goals(
            conn,
            self.goal_data(**changes),
            section_maxima=self.section_maxima,
            goal_scope=scope
        )

    def test_goal_profile_save_and_reopen(self):

        self.initialize_database()

        targets = {
            "General": 45,
            "Easy": 55,
            "Medium": 50,
            "Hard": 40
        }

        with closing(connect_db(self.db_path)) as conn:
            with conn:

                ids = {
                    scope: self.save_profile(
                        conn, scope, lr_target=target
                    )
                    for scope, target in targets.items()
                }

                general_id = self.save_goal_version(
                    conn,
                    self.goal_data(lr_target=46)
                )

        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:

            for scope, target in targets.items():

                with self.subTest(scope=scope):

                    row = get_current_goals(
                        conn,
                        self.pattern_id,
                        goal_scope=scope
                    )

                    self.assertEqual(
                        row["goal_scope"], scope
                    )

                    self.assertEqual(
                        row["id"],
                        general_id
                        if scope == "General"
                        else ids[scope]
                    )

                    expected = self.goal_data(
                        lr_target=46
                        if scope == "General"
                        else target
                    )

                    for field, value in expected.items():

                        self.assertEqual(
                            row[field], value
                        )

            self.assertEqual(
                get_current_goals(conn)["id"],
                general_id
            )

            self.assertEqual(
                [
                    row["id"]
                    for row in list_goal_versions(conn)
                ],
                [general_id, ids["General"]]
            )

    def test_goal_profile_independent_immutable_histories(self):

        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:

            with conn:

                easy_id = self.save_profile(
                    conn, "Easy", lr_target=55
                )

                self.save_profile(
                    conn, "Hard", lr_target=40
                )

            old_easy = dict(
                get_current_goals(conn, goal_scope="Easy")
            )

            old_hard = dict(
                get_current_goals(conn, goal_scope="Hard")
            )

            with conn:

                second = self.save_profile(
                    conn, "Easy", lr_target=56
                )

                third = self.save_profile(
                    conn, "Easy", lr_target=56
                )

            easy = list_goal_versions(
                conn, goal_scope="Easy"
            )

            hard = list_goal_versions(
                conn, goal_scope="Hard"
            )

            self.assertEqual(
                [row["id"] for row in easy],
                [third, second, easy_id]
            )

            self.assertEqual(
                dict(easy[-1]), old_easy
            )

            self.assertEqual(
                [dict(row) for row in hard],
                [old_hard]
            )

            self.assertEqual(
                list_goal_versions(conn),
                []
            )

    def test_goal_profile_missing_and_zero_do_not_fallback(self):

        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:

            with conn:

                self.save_goal_version(
                    conn, self.goal_data()
                )

            self.assertIsNone(
                get_current_goals(
                    conn, goal_scope="Easy"
                )
            )

            self.assertEqual(
                list_goal_versions(
                    conn, goal_scope="Easy"
                ),
                []
            )

            zero = {
                f"{s.lower()}_target": 0
                for s in self.section_maxima
            }

            with conn:

                goal_id = self.save_profile(
                    conn, "Easy", **zero
                )

            row = get_current_goals(
                conn, goal_scope="Easy"
            )

            self.assertEqual(
                row["id"], goal_id
            )

            self.assertEqual(
                {field: row[field] for field in zero},
                zero
            )

            self.assertIsNone(
                get_current_goals(
                    conn, goal_scope="Hard"
                )
            )

    def test_goal_profile_rejects_invalid_scopes(self):

        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:

            with conn:

                self.save_goal_version(
                    conn, self.goal_data()
                )

            before = self.read_migration_records(
                self.db_path
            )

            for scope in (
                None, "", "easy", " Easy ", "Extreme",
                True, 1, [], "' OR 1=1 --"
            ):

                with self.subTest(scope=scope):

                    with self.assertRaises(ValueError):

                        with conn:

                            self.save_profile(conn, scope)

                    with self.assertRaises(ValueError):

                        get_current_goals(
                            conn, goal_scope=scope
                        )

                    with self.assertRaises(ValueError):

                        list_goal_versions(
                            conn, goal_scope=scope
                        )

            self.assertEqual(
                self.read_migration_records(self.db_path),
                before
            )

    def test_goal_profile_target_validation(self):

        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:

            with conn:

                goal_id = self.save_profile(
                    conn, "Easy",
                    lr_target=60,
                    ar_target=10,
                    qa_target=40,
                    varc_target=40
                )

            incomplete = self.goal_data()

            del incomplete["qa_target"]

            for data in (
                self.goal_data(lr_target=61),
                self.goal_data(ar_target=-1),
                self.goal_data(qa_target=1.5),
                self.goal_data(varc_target=True),
                self.goal_data(pattern_id="pattern2026"),
                incomplete
            ):

                with self.subTest(data=data):

                    with self.assertRaises(ValueError):

                        with conn:

                            save_goals(
                                conn,
                                data,
                                section_maxima=self.section_maxima,
                                goal_scope="Easy"
                            )

            row = get_current_goals(
                conn, goal_scope="Easy"
            )

            self.assertEqual(
                row["id"], goal_id
            )

            self.assertEqual(
                sum(
                    row[f"{s.lower()}_target"]
                    for s in self.section_maxima
                ),
                150
            )

            self.assertEqual(
                len(
                    list_goal_versions(
                        conn, goal_scope="Easy"
                    )
                ),
                1
            )

    def test_goal_profile_orders_by_timestamp_then_id(self):

        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:

            with conn:

                ids = [
                    self.save_profile(conn, "Medium")
                    for _ in range(3)
                ]

                conn.executemany("""
                    UPDATE goals
                    SET effective_at = ?
                    WHERE id = ?
                """, [
                    (
                        "2025-01-02T00:00:00+00:00",
                        ids[0]
                    ),
                    (
                        "2025-01-01T00:00:00+00:00",
                        ids[1]
                    ),
                    (
                        "2025-01-02T00:00:00+00:00",
                        ids[2]
                    )
                ])

                self.save_profile(conn, "Hard")

            self.assertEqual(
                [
                    row["id"]
                    for row in list_goal_versions(
                        conn, goal_scope="Medium"
                    )
                ],
                [ids[2], ids[0], ids[1]]
            )

            self.assertEqual(
                get_current_goals(
                    conn, goal_scope="Medium"
                )["id"],
                ids[2]
            )

    def test_goal_profile_rollback_preserves_other_profiles(self):

        self.initialize_database()

        with closing(connect_db(self.db_path)) as conn:

            with conn:

                hard_id = self.save_profile(
                    conn, "Hard"
                )

            with self.assertRaises(RuntimeError):

                with conn:

                    self.save_profile(conn, "Easy")

                    raise RuntimeError("Simulated failure")

            self.assertIsNone(
                get_current_goals(
                    conn, goal_scope="Easy"
                )
            )

            self.assertEqual(
                get_current_goals(
                    conn, goal_scope="Hard"
                )["id"],
                hard_id
            )

    def test_goal_profile_migrated_general_history_is_preserved(self):

        self.create_v1_fixture()

        self.initialize_database()

        before = self.read_migration_records(
            self.db_path
        )

        with closing(connect_db(self.db_path)) as conn:

            with conn:

                hard_id = self.save_profile(
                    conn, "Hard", lr_target=40
                )

            self.assertEqual(
                [
                    dict(row)
                    for row in list_goal_versions(conn)
                ],
                before["goals"][::-1]
            )

            self.assertEqual(
                get_current_goals(
                    conn, goal_scope="Hard"
                )["id"],
                hard_id
            )

        after = self.read_migration_records(
            self.db_path
        )

        self.assertEqual(
            after["institutes"],
            before["institutes"]
        )

        self.assertEqual(
            after["mock_tests"],
            before["mock_tests"]
        )

if __name__ == "__main__":
    unittest.main()