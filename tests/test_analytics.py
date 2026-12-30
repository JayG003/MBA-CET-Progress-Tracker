import sqlite3
import unittest

from contextlib import closing
from copy import deepcopy
from pathlib import Path
from math import sqrt

from analytics import (
    prepare_mocks,
    resolve_applicable_goal,
    evaluate_mock_goal,
    combined_goal_summary,
    combined_goal_summary,
    combined_section_summary,
    compare_mocks,
    compare_mocks_with_profiles,
    overall_summary,
    goal_summary,
    section_summary,
    moving_average,
    variability_summary,
    adjacent_block_change,
    difficulty_summary,
    matched_difficulty_change,
    institute_summary,
    generate_insights
)

from knowledge import (
    load_knowledge,
    get_active_pattern,
    get_analysis_defaults,
    get_section_strategies
)

class TestAnalytics(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        project_root = Path(__file__).resolve().parents[1]

        cls.knowledge = load_knowledge(
            project_root / "knowledge_base"
        )

        cls.pattern = get_active_pattern(cls.knowledge)
        cls.defaults = get_analysis_defaults(cls.knowledge)

    @staticmethod
    def make_mock(
        mock_id,
        marks=(40, 6, 24, 30),
        test_date="2026-12-01",
        difficulty="Medium",
        institute_id=1
    ):
        return {
            "id": mock_id,
            "mock_name": f"Mock {mock_id}",
            "institute_id": institute_id,
            "institute_name": f"Institute {institute_id}",
            "test_date": test_date,
            "difficulty": difficulty,
            "pattern_id": "pattern2027",
            "lr_marks": marks[0],
            "ar_marks": marks[1],
            "qa_marks": marks[2],
            "varc_marks": marks[3]
        }

    def worked_fixture(self):
        return [
            self.make_mock(
                1, (40, 6, 24, 30),
                "2026-12-01", "Hard", 1
            ),
            self.make_mock(
                2, (44, 8, 27, 31),
                "2026-12-02", "Easy", 2
            ),
            self.make_mock(
                3, (46, 7, 28, 32),
                "2026-12-03", "Medium", 1
            ),
            self.make_mock(
                4, (43, 8, 25, 31),
                "2026-12-04", "Hard", 2
            ),
            self.make_mock(
                5, (47, 9, 31, 33),
                "2026-12-05", "Easy", 1
            )
        ]
    
    def test_empty_mock_history(self):
        self.assertEqual(
            prepare_mocks([], pattern=self.pattern),
            []
        )

    def test_prepare_research_fixture(self):
        rows = prepare_mocks(
            self.worked_fixture(),
            pattern=self.pattern
        )

        self.assertEqual(
            [row["total"] for row in rows],
            [100, 110, 113, 107, 120]
        )

        expected_percentages = [
            66.66666666666667,
            73.33333333333333,
            75.33333333333333,
            71.33333333333333,
            80.0
        ]

        for row, expected in zip(rows, expected_percentages):
            self.assertAlmostEqual(
                row["score_percent"],
                expected
            )

    def test_difficulty_and_provider_do_not_adjust_marks(self):
        mocks = [
            self.make_mock(
                1, difficulty="Easy", institute_id=1
            ),
            self.make_mock(
                2, difficulty="Medium", institute_id=2
            ),
            self.make_mock(
                3, difficulty="Hard", institute_id=3
            )
        ]

        rows = prepare_mocks(
            mocks,
            pattern=self.pattern
        )

        self.assertEqual(len(rows), 3)

        self.assertEqual(
            [row["total"] for row in rows],
            [100, 100, 100]
        )

        self.assertEqual(
            [row["difficulty"] for row in rows],
            ["Easy", "Medium", "Hard"]
        )

        self.assertEqual(
            [row["institute_id"] for row in rows],
            [1, 2, 3]
        )

    def test_zero_and_maximum_marks(self):
        mocks = [
            self.make_mock(1, (0, 0, 0, 0)),
            self.make_mock(2, (60, 10, 40, 40))
        ]

        rows = prepare_mocks(
            mocks,
            pattern=self.pattern
        )

        self.assertEqual(
            [r["total"] for r in rows],
            [0, 150]
        )

        self.assertEqual(
            [r["score_percent"] for r in rows],
            [0.0, 100.0]
        )

    def test_stable_chronological_order(self):
        mocks = [
            self.make_mock(1, test_date="2026-12-03"),
            self.make_mock(3, test_date="2026-12-01"),
            self.make_mock(2, test_date="2026-12-01")
        ]

        rows = prepare_mocks(
            mocks,
            pattern=self.pattern
        )

        self.assertEqual(
            [row["id"] for row in rows],
            [2, 3, 1]
        )

    def test_reject_missing_required_fields(self):
        for field in (
            "id",
            "institute_id",
            "test_date",
            "difficulty",
            "pattern_id",
            "lr_marks",
            "ar_marks",
            "qa_marks",
            "varc_marks"
        ):
            with self.subTest(field=field):
                mock = self.make_mock(1)
                del mock[field]

                with self.assertRaises(ValueError):
                    prepare_mocks(
                        [mock],
                        pattern=self.pattern
                    )

    def test_reject_invalid_marks(self):
        maxima = {
            "lr_marks": 60,
            "ar_marks": 10,
            "qa_marks": 40,
            "varc_marks": 40
        }

        for field, maximum in maxima.items():
            invalid_values = (
                -1,
                maximum + 1,
                True,
                1.0,
                "1",
                None
            )

            for invalid in invalid_values:
                with self.subTest(
                    field=field,
                    invalid=invalid
                ):
                    mock = self.make_mock(1)
                    mock[field] = invalid

                    with self.assertRaises(ValueError):
                        prepare_mocks(
                            [mock],
                            pattern=self.pattern
                        )

    def test_reject_invalid_mock_metadata(self):
        invalid_cases = [
            ("id", 0),
            ("id", True),
            ("id", 1.0),
            ("institute_id", -1),
            ("institute_id", False),
            ("difficulty", "Unknown"),
            ("difficulty", None),
            ("test_date", "2026-02-30"),
            ("test_date", "01-12-2026"),
            ("pattern_id", "pattern2026")
        ]

        for field, invalid in invalid_cases:
            with self.subTest(
                field=field,
                invalid=invalid
            ):
                mock = self.make_mock(1)
                mock[field] = invalid

                with self.assertRaises(ValueError):
                    prepare_mocks(
                        [mock],
                        pattern=self.pattern
                    )

    def test_duplicate_ids_are_rejected(self):
        first = self.make_mock(1)

        second = self.make_mock(
            1,
            test_date="2026-12-02"
        )

        with self.assertRaises(ValueError):
            prepare_mocks(
                [first, second],
                pattern=self.pattern
            )

        # Distinct sittings must still count.
        second = dict(first, id=2)

        rows = prepare_mocks(
            [first, second],
            pattern=self.pattern
        )

        self.assertEqual(len(rows), 2)

    def test_preparation_does_not_mutate_inputs(self):
        mocks = self.worked_fixture()[::-1]

        mocks[0]["total"] = 999
        mocks[0]["score_percent"] = 999

        original = deepcopy(mocks)

        rows = prepare_mocks(
            mocks,
            pattern=self.pattern
        )

        self.assertEqual(mocks, original)

        self.assertEqual(
            rows[-1]["total"],
            120
        )

        self.assertAlmostEqual(
            rows[-1]["score_percent"],
            80.0
        )

        rows[-1]["lr_marks"] = 0

        self.assertEqual(mocks, original)

    def test_prepares_sqlite_row(self):
        with closing(sqlite3.connect(":memory:")) as conn:
            conn.row_factory = sqlite3.Row

            row = conn.execute("""
                SELECT
                    1 AS id,
                    'Mock 1' AS mock_name,
                    1 AS institute_id,
                    'Institute 1' AS institute_name,
                    '2026-12-01' AS test_date,
                    'Hard' AS difficulty,
                    'pattern2027' AS pattern_id,
                    40 AS lr_marks,
                    6 AS ar_marks,
                    24 AS qa_marks,
                    30 AS varc_marks
            """).fetchone()

        rows = prepare_mocks(
            [row],
            pattern=self.pattern
        )

        self.assertEqual(
            rows[0]["total"],
            100
        )

        self.assertEqual(
            rows[0]["institute_name"],
            "Institute 1"
        )

    def test_reject_invalid_input_container(self):
        for invalid in (
            None,
            {},
            "invalid",
            [None],
            [42],
            [[]]
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    prepare_mocks(
                        invalid,
                        pattern=self.pattern
                    )

    def summarize(self, mocks):
        return overall_summary(
            mocks,
            pattern=self.pattern,
            defaults=self.defaults
        )

    def test_overall_summary_empty_history(self):
        result = self.summarize([])

        self.assertEqual(result["count"], 0)
        self.assertEqual(result["recent_count"], 0)
        self.assertEqual(result["maximum_marks"], 150)

        self.assertIs(
            result["recent_provisional"],
            False
        )

        for key in (
            "latest",
            "recent_mean",
            "history_mean",
            "median",
            "date_range",
            "recent_date_range"
        ):
            self.assertIsNone(result[key])

        self.assertEqual(result["best"], [])
        self.assertEqual(result["worst"], [])

    def test_overall_summary_one_mock(self):
        result = self.summarize(
            self.worked_fixture()[:1]
        )

        self.assertEqual(result["count"], 1)
        self.assertEqual(result["recent_count"], 1)
        self.assertIs(result["recent_provisional"], True)

        self.assertEqual(result["latest"]["total"], 100)
        self.assertEqual(result["recent_mean"], 100)
        self.assertEqual(result["history_mean"], 100)
        self.assertIsNone(result["median"])

        self.assertEqual(result["best"][0]["id"], 1)
        self.assertEqual(result["worst"][0]["id"], 1)

    def test_overall_summary_two_mocks(self):
        result = self.summarize(
            self.worked_fixture()[:2]
        )

        self.assertEqual(result["count"], 2)
        self.assertEqual(result["recent_count"], 2)
        self.assertEqual(result["recent_mean"], 105)
        self.assertEqual(result["history_mean"], 105)

        self.assertIsNone(result["median"])
        self.assertIs(result["recent_provisional"], True)

    def test_overall_summary_three_mocks(self):
        result = self.summarize(
            self.worked_fixture()[:3]
        )

        self.assertEqual(result["count"], 3)
        self.assertEqual(result["recent_count"], 3)

        self.assertAlmostEqual(
            result["recent_mean"],
            323 / 3
        )

        self.assertEqual(result["median"], 110)
        self.assertIs(result["recent_provisional"], True)

    def test_overall_summary_four_mocks(self):
        result = self.summarize(
            self.worked_fixture()[:4]
        )

        self.assertEqual(result["count"], 4)
        self.assertEqual(result["recent_count"], 4)
        self.assertEqual(result["recent_mean"], 107.5)
        self.assertEqual(result["median"], 108.5)

        self.assertIs(result["recent_provisional"], True)

    def test_overall_summary_research_fixture(self):
        result = self.summarize(
            self.worked_fixture()
        )

        self.assertEqual(result["count"], 5)
        self.assertEqual(result["recent_count"], 5)
        self.assertEqual(result["maximum_marks"], 150)

        self.assertEqual(result["latest"]["id"], 5)
        self.assertEqual(result["latest"]["total"], 120)

        self.assertAlmostEqual(
            result["latest"]["score_percent"],
            80.0
        )

        self.assertEqual(result["recent_mean"], 110)
        self.assertEqual(result["history_mean"], 110)
        self.assertEqual(result["median"], 110)

        self.assertEqual(result["best"][0]["total"], 120)
        self.assertEqual(result["worst"][0]["total"], 100)

        self.assertIs(result["recent_provisional"], False)

        self.assertEqual(
            result["date_range"],
            ("2026-12-01", "2026-12-05")
        )

        self.assertEqual(
            result["recent_date_range"],
            ("2026-12-01", "2026-12-05")
        )

    def test_overall_summary_recent_window(self):
        earlier = [
            self.make_mock(
                6, (50, 0, 0, 0), "2026-11-27"
            ),
            self.make_mock(
                7, (60, 0, 0, 0), "2026-11-28"
            ),
            self.make_mock(
                8, (40, 0, 30, 0), "2026-11-29"
            ),
            self.make_mock(
                9, (50, 0, 30, 0), "2026-11-30"
            )
        ]

        result = self.summarize(
            (earlier + self.worked_fixture())[::-1]
        )

        self.assertEqual(result["count"], 9)
        self.assertEqual(result["recent_count"], 5)

        self.assertEqual(result["recent_mean"], 110)
        self.assertEqual(result["history_mean"], 90)
        self.assertEqual(result["median"], 100)

        self.assertEqual(result["worst"][0]["total"], 50)
        self.assertEqual(result["latest"]["id"], 5)

        self.assertEqual(
            result["date_range"],
            ("2026-11-27", "2026-12-05")
        )

        self.assertEqual(
            result["recent_date_range"],
            ("2026-12-01", "2026-12-05")
        )

    def test_overall_summary_extrema_ties(self):
        mocks = [
            self.make_mock(4, (47, 9, 31, 33)),
            self.make_mock(3),
            self.make_mock(2, (47, 9, 31, 33)),
            self.make_mock(1)
        ]

        result = self.summarize(mocks)

        self.assertEqual(
            [r["id"] for r in result["best"]],
            [2, 4]
        )

        self.assertEqual(
            [r["id"] for r in result["worst"]],
            [1, 3]
        )

        self.assertEqual(result["latest"]["id"], 4)

    def test_overall_summary_identical_scores(self):
        result = self.summarize([
            self.make_mock(1),
            self.make_mock(2),
            self.make_mock(3)
        ])

        self.assertEqual(result["median"], 100)
        self.assertEqual(result["history_mean"], 100)

        self.assertEqual(
            [r["id"] for r in result["best"]],
            [1, 2, 3]
        )

        self.assertEqual(
            [r["id"] for r in result["worst"]],
            [1, 2, 3]
        )

    def test_overall_summary_zero_score(self):
        result = self.summarize([
            self.make_mock(1, (0, 0, 0, 0))
        ])

        self.assertEqual(result["latest"]["total"], 0)
        self.assertEqual(result["recent_mean"], 0)
        self.assertEqual(result["history_mean"], 0)
        self.assertEqual(result["best"][0]["total"], 0)
        self.assertEqual(result["worst"][0]["total"], 0)

        self.assertIsNone(result["median"])

    def test_overall_summary_preserves_input(self):
        mocks = self.worked_fixture()[::-1]

        mocks[0]["total"] = 999
        mocks[0]["score_percent"] = 999

        original = deepcopy(mocks)

        result = self.summarize(mocks)

        self.assertEqual(mocks, original)

        self.assertEqual(
            result["latest"]["total"],
            120
        )

        self.assertAlmostEqual(
            result["latest"]["score_percent"],
            80.0
        )

        result["latest"]["lr_marks"] = 0

        self.assertEqual(mocks, original)

    def test_overall_summary_rejects_invalid_records(self):
        invalid = self.make_mock(1)
        invalid["ar_marks"] = 11

        with self.assertRaises(ValueError):
            self.summarize([invalid])

        with self.assertRaises(ValueError):
            self.summarize([
                self.make_mock(1),
                self.make_mock(1)
            ])

        incomplete = self.make_mock(1)
        del incomplete["qa_marks"]

        with self.assertRaises(ValueError):
            self.summarize([incomplete])

    @staticmethod
    def make_goals(targets=(45, 8, 30, 32)):
        return {
            "id": 1,
            "pattern_id": "pattern2027",
            "lr_target": targets[0],
            "ar_target": targets[1],
            "qa_target": targets[2],
            "varc_target": targets[3],
            "effective_at": "2026-12-01T09:00:00+00:00"
        }

    def summarize_goals(self, mocks, goals):
        return goal_summary(
            mocks,
            goals,
            pattern=self.pattern,
            defaults=self.defaults
        )

    def test_goal_summary_research_fixture(self):
        result = self.summarize_goals(
            self.worked_fixture(),
            self.make_goals()
        )

        self.assertEqual(result["count"], 5)
        self.assertEqual(result["recent_count"], 5)
        self.assertIs(result["recent_provisional"], False)

        self.assertEqual(result["goal_total"], 115)
        self.assertEqual(result["recent_mean"], 110)
        self.assertEqual(result["signed_gap"], -5)
        self.assertEqual(result["improvement_needed"], 5)

        self.assertAlmostEqual(
            result["attainment_percent"],
            95.65217391304348
        )

        self.assertEqual(result["hit_count"], 1)
        self.assertEqual(result["hit_rate"], 20)

        self.assertEqual(
            result["all_positive_sections_hit_count"],
            1
        )

        self.assertEqual(
            result["all_positive_sections_hit_rate"],
            20
        )

        self.assertEqual(
            result["date_range"],
            ("2026-12-01", "2026-12-05")
        )

        self.assertEqual(
            result["recent_date_range"],
            ("2026-12-01", "2026-12-05")
        )

    def test_goal_summary_unset_goals(self):
        for mocks in ([], self.worked_fixture()):
            with self.subTest(count=len(mocks)):
                result = self.summarize_goals(
                    mocks,
                    None
                )

                self.assertEqual(
                    result["count"],
                    len(mocks)
                )

                for field in (
                    "goals",
                    "goal_total",
                    "signed_gap",
                    "improvement_needed",
                    "attainment_percent",
                    "hit_count",
                    "hit_rate",
                    "all_positive_sections_hit_count",
                    "all_positive_sections_hit_rate"
                ):
                    self.assertIsNone(result[field])

    def test_goal_summary_no_mock_history(self):
        result = self.summarize_goals(
            [],
            self.make_goals()
        )

        self.assertEqual(result["goal_total"], 115)
        self.assertEqual(result["count"], 0)
        self.assertEqual(result["recent_count"], 0)
        self.assertIs(result["recent_provisional"], False)
        self.assertIsNone(result["recent_mean"])

        for field in (
            "signed_gap",
            "improvement_needed",
            "attainment_percent",
            "hit_count",
            "hit_rate",
            "all_positive_sections_hit_count",
            "all_positive_sections_hit_rate"
        ):
            self.assertIsNone(result[field])

    def test_goal_summary_all_zero_goals(self):
        result = self.summarize_goals(
            self.worked_fixture(),
            self.make_goals((0, 0, 0, 0))
        )

        self.assertEqual(result["goal_total"], 0)
        self.assertEqual(result["signed_gap"], 110)

        for field in (
            "improvement_needed",
            "attainment_percent",
            "hit_count",
            "hit_rate",
            "all_positive_sections_hit_count",
            "all_positive_sections_hit_rate"
        ):
            self.assertIsNone(result[field])

    def test_goal_summary_ignores_zero_section_targets(self):
        result = self.summarize_goals(
            self.worked_fixture(),
            self.make_goals((0, 8, 0, 0))
        )

        self.assertEqual(result["goal_total"], 8)
        self.assertEqual(result["signed_gap"], 102)
        self.assertEqual(result["improvement_needed"], 0)
        self.assertEqual(result["attainment_percent"], 1375)

        self.assertEqual(result["hit_count"], 5)
        self.assertEqual(result["hit_rate"], 100)

        self.assertEqual(
            result["all_positive_sections_hit_count"],
            3
        )

        self.assertEqual(
            result["all_positive_sections_hit_rate"],
            60
        )

    def test_goal_summary_total_hit_can_miss_section_goal(self):
        mocks = [
            self.make_mock(1, (50, 8, 25, 32))
        ]

        result = self.summarize_goals(
            mocks,
            self.make_goals()
        )

        self.assertEqual(result["goal_total"], 115)
        self.assertEqual(result["signed_gap"], 0)
        self.assertEqual(result["improvement_needed"], 0)
        self.assertEqual(result["attainment_percent"], 100)
        self.assertEqual(result["hit_count"], 1)

        self.assertEqual(
            result["all_positive_sections_hit_count"],
            0
        )

        self.assertIsNone(result["hit_rate"])

        self.assertIsNone(
            result["all_positive_sections_hit_rate"]
        )

        self.assertIs(result["recent_provisional"], True)

    def test_goal_summary_hit_rate_gate(self):
        result = self.summarize_goals(
            self.worked_fixture()[:4],
            self.make_goals()
        )

        self.assertEqual(result["count"], 4)
        self.assertEqual(result["hit_count"], 0)

        self.assertEqual(
            result["all_positive_sections_hit_count"],
            0
        )

        self.assertIsNone(result["hit_rate"])

        self.assertIsNone(
            result["all_positive_sections_hit_rate"]
        )

    def test_goal_summary_hit_counts_use_all_history(self):
        older = self.make_mock(
            6,
            (60, 10, 40, 40),
            "2026-11-30"
        )

        mocks = [older] + self.worked_fixture()

        result = self.summarize_goals(
            mocks,
            self.make_goals()
        )

        self.assertEqual(result["count"], 6)
        self.assertEqual(result["recent_count"], 5)
        self.assertEqual(result["recent_mean"], 110)
        self.assertEqual(result["improvement_needed"], 5)
        self.assertEqual(result["hit_count"], 2)

        self.assertAlmostEqual(
            result["hit_rate"],
            100 / 3
        )

        self.assertEqual(
            result["all_positive_sections_hit_count"],
            2
        )

        self.assertAlmostEqual(
            result["all_positive_sections_hit_rate"],
            100 / 3
        )

        self.assertEqual(
            result["date_range"],
            ("2026-11-30", "2026-12-05")
        )

        self.assertEqual(
            result["recent_date_range"],
            ("2026-12-01", "2026-12-05")
        )

    def test_goal_summary_attainment_can_exceed_100(self):
        result = self.summarize_goals(
            [self.make_mock(1, (60, 10, 40, 40))],
            self.make_goals()
        )

        self.assertEqual(result["signed_gap"], 35)
        self.assertEqual(result["improvement_needed"], 0)

        self.assertAlmostEqual(
            result["attainment_percent"],
            100 * 150 / 115
        )

        self.assertEqual(result["hit_count"], 1)

        self.assertEqual(
            result["all_positive_sections_hit_count"],
            1
        )

    def test_goal_summary_rejects_invalid_goals(self):
        maxima = {
            "lr_target": 60,
            "ar_target": 10,
            "qa_target": 40,
            "varc_target": 40
        }

        for field, maximum in maxima.items():
            for invalid in (
                -1,
                maximum + 1,
                True,
                1.0,
                "1",
                None
            ):
                with self.subTest(
                    field=field,
                    invalid=invalid
                ):
                    goals = self.make_goals()
                    goals[field] = invalid

                    with self.assertRaises(ValueError):
                        self.summarize_goals(
                            self.worked_fixture(),
                            goals
                        )

        for field in ("pattern_id", *maxima):
            goals = self.make_goals()
            del goals[field]

            with self.subTest(missing=field):
                with self.assertRaises(ValueError):
                    self.summarize_goals([], goals)

        for invalid in (
            [],
            {},
            42,
            dict(
                self.make_goals(),
                pattern_id="pattern2026"
            )
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    self.summarize_goals([], invalid)

    def test_goal_summary_accepts_sqlite_goal_row(self):
        with closing(sqlite3.connect(":memory:")) as conn:
            conn.row_factory = sqlite3.Row

            row = conn.execute("""
                SELECT
                    7 AS id,
                    'pattern2027' AS pattern_id,
                    45 AS lr_target,
                    8 AS ar_target,
                    30 AS qa_target,
                    32 AS varc_target,
                    '2026-12-01T09:00:00+00:00'
                        AS effective_at
            """).fetchone()

        result = self.summarize_goals(
            self.worked_fixture(),
            row
        )

        self.assertEqual(result["goal_total"], 115)
        self.assertEqual(result["goals"]["id"], 7)

        self.assertEqual(
            result["goals"]["effective_at"],
            "2026-12-01T09:00:00+00:00"
        )

    def test_goal_summary_preserves_mocks_and_goal_versions(self):
        mocks = self.worked_fixture()
        goals = self.make_goals()

        original_mocks = deepcopy(mocks)
        original_goals = deepcopy(goals)

        first = self.summarize_goals(
            mocks,
            goals
        )

        updated_goals = dict(
            goals,
            id=2,
            lr_target=40,
            effective_at="2026-12-02T09:00:00+00:00"
        )

        second = self.summarize_goals(
            mocks,
            updated_goals
        )

        self.assertEqual(first["goal_total"], 115)
        self.assertEqual(second["goal_total"], 110)

        self.assertEqual(first["hit_count"], 1)
        self.assertEqual(second["hit_count"], 3)

        self.assertEqual(first["goals"]["id"], 1)
        self.assertEqual(second["goals"]["id"], 2)

        first["goals"]["lr_target"] = 0

        self.assertEqual(mocks, original_mocks)
        self.assertEqual(goals, original_goals)

    def summarize_sections(self, mocks, goals=None):
        return section_summary(
            mocks,
            goals,
            pattern=self.pattern,
            defaults=self.defaults
        )

    def test_section_summary_research_fixture(self):
        result = self.summarize_sections(
            self.worked_fixture(),
            self.make_goals()
        )

        self.assertEqual(result["count"], 5)
        self.assertEqual(result["recent_count"], 5)
        self.assertIs(result["recent_provisional"], False)

        self.assertEqual(
            set(result["sections"]),
            {"LR", "AR", "QA", "VARC"}
        )

        expected = {
            "LR": (
                60, 45, 44,
                73.33333333333333,
                97.77777777777777,
                1, 1.6666666666666667,
                2, 47, 40
            ),
            "AR": (
                10, 8, 7.6,
                76, 95,
                0.4, 4,
                3, 9, 6
            ),
            "QA": (
                40, 30, 27,
                67.5, 90,
                3, 7.5,
                1, 31, 24
            ),
            "VARC": (
                40, 32, 31.4,
                78.5, 98.125,
                0.6, 1.5,
                2, 33, 30
            )
        }

        for section, values in expected.items():
            with self.subTest(section=section):
                (
                    maximum,
                    target,
                    average,
                    percent,
                    attainment,
                    deficit,
                    proportional,
                    hits,
                    best,
                    worst
                ) = values

                row = result["sections"][section]

                self.assertEqual(
                    row["maximum_marks"], maximum
                )

                self.assertEqual(row["target"], target)

                self.assertAlmostEqual(
                    row["recent_mean"], average
                )

                self.assertAlmostEqual(
                    row["history_mean"], average
                )

                self.assertAlmostEqual(
                    row["percent_maximum"], percent
                )

                self.assertAlmostEqual(
                    row["goal_attainment_percent"],
                    attainment
                )

                self.assertAlmostEqual(
                    row["deficit"], deficit
                )

                self.assertAlmostEqual(
                    row["deficit_percent_maximum"],
                    proportional
                )

                self.assertEqual(row["hit_count"], hits)

                self.assertAlmostEqual(
                    row["hit_rate"], hits * 20
                )

                self.assertEqual(row["best"], best)
                self.assertEqual(row["worst"], worst)

        self.assertEqual(result["strengths"], ["VARC"])
        self.assertEqual(result["weaknesses"], ["QA"])

        self.assertEqual(
            result["priorities"],
            ["QA", "LR", "VARC", "AR"]
        )

    def test_section_summary_empty_history(self):
        result = self.summarize_sections(
            [],
            self.make_goals()
        )

        self.assertEqual(result["count"], 0)
        self.assertEqual(result["recent_count"], 0)
        self.assertIs(result["recent_provisional"], False)

        self.assertIsNone(result["date_range"])
        self.assertIsNone(result["recent_date_range"])

        for section, target in zip(
            ("LR", "AR", "QA", "VARC"),
            (45, 8, 30, 32)
        ):
            row = result["sections"][section]

            self.assertEqual(row["target"], target)

            for field in (
                "recent_mean",
                "history_mean",
                "percent_maximum",
                "goal_attainment_percent",
                "deficit",
                "deficit_percent_maximum",
                "hit_count",
                "hit_rate",
                "best",
                "worst"
            ):
                self.assertIsNone(row[field])

        for field in (
            "strengths",
            "weaknesses",
            "priorities"
        ):
            self.assertEqual(result[field], [])

    def test_section_summary_unset_goals(self):
        result = self.summarize_sections(
            self.worked_fixture()
        )

        self.assertIsNone(result["goals"])

        self.assertEqual(
            result["sections"]["QA"]["recent_mean"],
            27
        )

        self.assertEqual(
            result["sections"]["QA"]["percent_maximum"],
            67.5
        )

        self.assertEqual(result["strengths"], ["VARC"])
        self.assertEqual(result["weaknesses"], ["QA"])
        self.assertEqual(result["priorities"], [])

        for row in result["sections"].values():
            for field in (
                "target",
                "goal_attainment_percent",
                "deficit",
                "deficit_percent_maximum",
                "hit_count",
                "hit_rate"
            ):
                self.assertIsNone(row[field])

    def test_section_summary_all_zero_goals(self):
        result = self.summarize_sections(
            self.worked_fixture(),
            self.make_goals((0, 0, 0, 0))
        )

        for row in result["sections"].values():
            self.assertEqual(row["target"], 0)

            for field in (
                "goal_attainment_percent",
                "deficit",
                "deficit_percent_maximum",
                "hit_count",
                "hit_rate"
            ):
                self.assertIsNone(row[field])

        self.assertEqual(result["priorities"], [])
        self.assertEqual(result["strengths"], ["VARC"])

    def test_section_summary_partial_zero_goals_and_surplus(self):
        result = self.summarize_sections(
            self.worked_fixture(),
            self.make_goals((0, 8, 20, 0))
        )

        sections = result["sections"]

        self.assertIsNone(sections["LR"]["deficit"])
        self.assertIsNone(sections["VARC"]["hit_count"])

        self.assertAlmostEqual(
            sections["AR"]["deficit"],
            0.4
        )

        self.assertEqual(
            sections["QA"]["goal_attainment_percent"],
            135
        )

        self.assertEqual(sections["QA"]["deficit"], 0)

        self.assertEqual(
            sections["QA"]["deficit_percent_maximum"],
            0
        )

        self.assertEqual(sections["QA"]["hit_count"], 5)
        self.assertEqual(sections["QA"]["hit_rate"], 100)

        self.assertEqual(result["priorities"], ["AR"])

    def test_section_summary_sample_size_gates(self):
        for count in range(1, 5):
            with self.subTest(count=count):
                result = self.summarize_sections(
                    self.worked_fixture()[:count],
                    self.make_goals()
                )

                self.assertEqual(result["count"], count)

                self.assertIs(
                    result["recent_provisional"],
                    True
                )

                for row in result["sections"].values():
                    self.assertIsNotNone(row["hit_count"])
                    self.assertIsNone(row["hit_rate"])

                if count < 3:
                    self.assertEqual(
                        result["strengths"], []
                    )

                    self.assertEqual(
                        result["weaknesses"], []
                    )

                else:
                    self.assertEqual(
                        result["strengths"], ["VARC"]
                    )

                    self.assertEqual(
                        result["weaknesses"], ["QA"]
                    )

    def test_section_summary_strength_and_weakness_ties(self):
        result = self.summarize_sections([
            self.make_mock(i, (48, 8, 20, 20))
            for i in range(1, 4)
        ])

        self.assertEqual(
            result["strengths"],
            ["LR", "AR"]
        )

        self.assertEqual(
            result["weaknesses"],
            ["QA", "VARC"]
        )

        result = self.summarize_sections([
            self.make_mock(i, (30, 5, 20, 20))
            for i in range(1, 4)
        ])

        self.assertEqual(
            result["strengths"],
            ["LR", "AR", "QA", "VARC"]
        )

        self.assertEqual(
            result["weaknesses"],
            ["LR", "AR", "QA", "VARC"]
        )

    def test_section_summary_priorities_use_missing_marks(self):
        mocks = [
            self.make_mock(i, (54, 5, 28, 32))
            for i in range(1, 4)
        ]

        result = self.summarize_sections(
            mocks,
            self.make_goals((60, 5, 31, 35))
        )

        self.assertEqual(result["strengths"], ["LR"])
        self.assertEqual(result["weaknesses"], ["AR"])

        self.assertEqual(
            result["priorities"],
            ["LR", "QA", "VARC"]
        )

        self.assertEqual(
            result["sections"]["LR"]["deficit"], 6
        )

        self.assertEqual(
            result["sections"]["QA"]["deficit"], 3
        )

        self.assertEqual(
            result["sections"]["VARC"]["deficit"], 3
        )

    def test_section_summary_recent_window_and_history(self):
        older = self.make_mock(
            6,
            (0, 0, 0, 0),
            "2026-11-30"
        )

        result = self.summarize_sections(
            [older] + self.worked_fixture(),
            self.make_goals()
        )

        self.assertEqual(result["count"], 6)
        self.assertEqual(result["recent_count"], 5)

        self.assertIs(result["recent_provisional"], False)

        expected_history = {
            "LR": 220 / 6,
            "AR": 38 / 6,
            "QA": 135 / 6,
            "VARC": 157 / 6
        }

        expected_recent = {
            "LR": 44,
            "AR": 7.6,
            "QA": 27,
            "VARC": 31.4
        }

        for section, row in result["sections"].items():
            self.assertAlmostEqual(
                row["history_mean"],
                expected_history[section]
            )

            self.assertAlmostEqual(
                row["recent_mean"],
                expected_recent[section]
            )

            self.assertEqual(row["worst"], 0)

        self.assertEqual(
            result["sections"]["LR"]["hit_count"],
            2
        )

        self.assertAlmostEqual(
            result["sections"]["LR"]["hit_rate"],
            100 / 3
        )

        self.assertEqual(
            result["date_range"],
            ("2026-11-30", "2026-12-05")
        )

        self.assertEqual(
            result["recent_date_range"],
            ("2026-12-01", "2026-12-05")
        )

    def test_section_summary_zero_marks_are_valid(self):
        result = self.summarize_sections(
            [
                self.make_mock(i, (0, 0, 0, 0))
                for i in range(1, 6)
            ],
            self.make_goals()
        )

        for row in result["sections"].values():
            for field in (
                "recent_mean",
                "history_mean",
                "percent_maximum",
                "goal_attainment_percent",
                "hit_count",
                "hit_rate",
                "best",
                "worst"
            ):
                self.assertEqual(row[field], 0)

            self.assertEqual(
                row["deficit"],
                row["target"]
            )

        self.assertEqual(
            result["priorities"],
            ["LR", "VARC", "QA", "AR"]
        )

    def test_section_summary_rejects_invalid_input(self):
        bad_mock = self.make_mock(1)
        bad_mock["lr_marks"] = 61

        with self.assertRaises(ValueError):
            self.summarize_sections(
                [bad_mock],
                self.make_goals()
            )

        bad_goals = self.make_goals()
        bad_goals["qa_target"] = -1

        with self.assertRaises(ValueError):
            self.summarize_sections(
                self.worked_fixture(),
                bad_goals
            )

    def test_section_summary_preserves_input(self):
        mocks = self.worked_fixture()[::-1]
        goals = self.make_goals()

        original_mocks = deepcopy(mocks)
        original_goals = deepcopy(goals)

        result = self.summarize_sections(
            mocks,
            goals
        )

        self.assertEqual(
            result["sections"]["LR"]["recent_mean"],
            44
        )

        self.assertEqual(result["goals"]["id"], 1)

        result["goals"]["lr_target"] = 0
        result["sections"]["LR"]["recent_mean"] = 999

        self.assertEqual(mocks, original_mocks)
        self.assertEqual(goals, original_goals)

    def moving(self, mocks):
        return moving_average(
            mocks,
            pattern=self.pattern,
            defaults=self.defaults
        )

    def variability(self, mocks):
        return variability_summary(
            mocks,
            pattern=self.pattern,
            defaults=self.defaults
        )

    def compare_blocks(self, mocks):
        return adjacent_block_change(
            mocks,
            pattern=self.pattern,
            defaults=self.defaults
        )

    def adjacent_fixture(self, marks=(30, 5, 20, 25)):
        older = [
            self.make_mock(
                i + 6,
                marks,
                f"2026-11-{26 + i}"
            )
            for i in range(5)
        ]

        return older + self.worked_fixture()

    def test_moving_average_empty_history(self):
        self.assertEqual(self.moving([]), [])

    def test_moving_average_research_fixture(self):
        points = self.moving(
            self.worked_fixture()
        )

        expected = [
            100,
            105,
            323 / 3,
            107.5,
            110
        ]

        self.assertEqual(len(points), 5)

        self.assertEqual(
            [p["total"] for p in points],
            [100, 110, 113, 107, 120]
        )

        self.assertEqual(
            [p["recent_count"] for p in points],
            [1, 2, 3, 4, 5]
        )

        self.assertEqual(
            [p["recent_provisional"] for p in points],
            [True, True, True, True, False]
        )

        for point, average in zip(points, expected):
            self.assertAlmostEqual(
                point["moving_average"],
                average
            )

    def test_moving_average_rolls_forward(self):
        mocks = self.worked_fixture() + [
            self.make_mock(
                6,
                (60, 10, 40, 40),
                "2026-12-06"
            )
        ]

        points = self.moving(mocks[::-1])

        self.assertEqual(
            [p["id"] for p in points],
            [1, 2, 3, 4, 5, 6]
        )

        self.assertEqual(
            points[4]["moving_average"],
            110
        )

        self.assertEqual(
            points[5]["moving_average"],
            120
        )

        self.assertEqual(points[5]["recent_count"], 5)

        self.assertIs(
            points[5]["recent_provisional"],
            False
        )

        self.assertEqual(
            points[5]["recent_date_range"],
            ("2026-12-02", "2026-12-06")
        )

    def test_moving_average_preserves_same_day_order_and_labels(self):
        mocks = self.worked_fixture()[:3]

        for mock in mocks:
            mock["test_date"] = "2026-12-01"

        points = self.moving(mocks[::-1])

        self.assertEqual(
            [p["id"] for p in points],
            [1, 2, 3]
        )

        self.assertEqual(
            [p["difficulty"] for p in points],
            ["Hard", "Easy", "Medium"]
        )

        self.assertEqual(
            [p["institute_id"] for p in points],
            [1, 2, 1]
        )

        self.assertAlmostEqual(
            points[2]["moving_average"],
            323 / 3
        )

    def test_variability_sample_size_gate(self):
        for count in range(5):
            with self.subTest(count=count):
                result = self.variability(
                    self.worked_fixture()[:count]
                )

                self.assertEqual(result["count"], count)

                self.assertEqual(
                    result["recent_count"],
                    count
                )

                self.assertIsNone(result["sample_sd"])

                for row in result["sections"].values():
                    self.assertIsNone(row["sample_sd"])

                    self.assertIsNone(
                        row["sd_percent_maximum"]
                    )

    def test_variability_research_fixture(self):
        result = self.variability(
            self.worked_fixture()
        )

        self.assertEqual(result["recent_count"], 5)

        self.assertAlmostEqual(
            result["sample_sd"],
            sqrt(54.5)
        )

        expected = {
            "LR": (sqrt(7.5), 60),
            "AR": (sqrt(1.3), 10),
            "QA": (sqrt(7.5), 40),
            "VARC": (sqrt(1.3), 40)
        }

        for section, (sd, maximum) in expected.items():
            row = result["sections"][section]

            self.assertAlmostEqual(
                row["sample_sd"],
                sd
            )

            self.assertAlmostEqual(
                row["sd_percent_maximum"],
                100 * sd / maximum
            )

    def test_variability_uses_recent_window(self):
        mocks = [
            self.make_mock(
                6,
                (0, 0, 0, 0),
                "2026-11-30"
            )
        ] + self.worked_fixture()

        result = self.variability(mocks)

        self.assertEqual(result["count"], 6)
        self.assertEqual(result["recent_count"], 5)

        self.assertAlmostEqual(
            result["sample_sd"],
            sqrt(54.5)
        )

        self.assertAlmostEqual(
            result["sections"]["LR"]["sample_sd"],
            sqrt(7.5)
        )

        self.assertEqual(
            result["recent_date_range"],
            ("2026-12-01", "2026-12-05")
        )

    def test_variability_identical_zero_scores(self):
        result = self.variability([
            self.make_mock(i, (0, 0, 0, 0))
            for i in range(1, 6)
        ])

        self.assertEqual(result["sample_sd"], 0)

        for row in result["sections"].values():
            self.assertEqual(row["sample_sd"], 0)

            self.assertEqual(
                row["sd_percent_maximum"],
                0
            )

    def test_adjacent_comparison_sample_size_gate(self):
        mocks = self.adjacent_fixture()

        for count in (0, 1, 5, 9):
            with self.subTest(count=count):
                result = self.compare_blocks(
                    mocks[:count]
                )

                self.assertEqual(result["count"], count)
                self.assertEqual(result["block_size"], 5)
                self.assertIs(result["available"], False)

                self.assertIsNone(result["previous"])
                self.assertIsNone(result["recent"])
                self.assertIsNone(result["change"])

                for row in result["sections"].values():
                    self.assertIsNone(row["previous_mean"])
                    self.assertIsNone(row["recent_mean"])
                    self.assertIsNone(row["change"])

    def test_adjacent_comparison_nonoverlapping_blocks(self):
        result = self.compare_blocks(
            self.adjacent_fixture()[::-1]
        )

        self.assertIs(result["available"], True)
        self.assertEqual(result["count"], 10)

        self.assertEqual(
            result["previous"]["count"],
            5
        )

        self.assertEqual(
            result["recent"]["count"],
            5
        )

        self.assertEqual(
            result["previous"]["ids"],
            [6, 7, 8, 9, 10]
        )

        self.assertEqual(
            result["recent"]["ids"],
            [1, 2, 3, 4, 5]
        )

        self.assertEqual(
            result["previous"]["date_range"],
            ("2026-11-26", "2026-11-30")
        )

        self.assertEqual(
            result["recent"]["date_range"],
            ("2026-12-01", "2026-12-05")
        )

        self.assertEqual(result["previous"]["mean"], 80)
        self.assertEqual(result["recent"]["mean"], 110)
        self.assertEqual(result["change"], 30)

        expected = {
            "LR": (30, 44, 14),
            "AR": (5, 7.6, 2.6),
            "QA": (20, 27, 7),
            "VARC": (25, 31.4, 6.4)
        }

        for section, values in expected.items():
            previous, recent, change = values

            row = result["sections"][section]

            self.assertAlmostEqual(
                row["previous_mean"],
                previous
            )

            self.assertAlmostEqual(
                row["recent_mean"],
                recent
            )

            self.assertAlmostEqual(
                row["change"],
                change
            )

    def test_adjacent_comparison_ignores_older_results(self):
        older = self.make_mock(
            11,
            (0, 0, 0, 0),
            "2026-11-25"
        )

        result = self.compare_blocks(
            [older] + self.adjacent_fixture()
        )

        self.assertEqual(result["count"], 11)

        self.assertEqual(
            result["previous"]["ids"],
            [6, 7, 8, 9, 10]
        )

        self.assertEqual(
            result["recent"]["ids"],
            [1, 2, 3, 4, 5]
        )

        self.assertEqual(result["change"], 30)

    def test_adjacent_comparison_negative_and_zero_change(self):
        result = self.compare_blocks(
            self.adjacent_fixture(
                (60, 10, 40, 40)
            )
        )

        self.assertEqual(result["change"], -40)

        self.assertAlmostEqual(
            result["sections"]["AR"]["change"],
            -2.4
        )

        result = self.compare_blocks([
            self.make_mock(i)
            for i in range(1, 11)
        ])

        self.assertIs(result["available"], True)
        self.assertEqual(result["change"], 0)

        for row in result["sections"].values():
            self.assertEqual(row["change"], 0)

    def test_trend_functions_reject_invalid_records(self):
        invalid = self.make_mock(1)
        invalid["ar_marks"] = 11

        for function in (
            self.moving,
            self.variability,
            self.compare_blocks
        ):
            with self.subTest(
                function=function.__name__
            ):
                with self.assertRaises(ValueError):
                    function([invalid])

    def test_trend_functions_preserve_input(self):
        mocks = self.adjacent_fixture()[::-1]
        original = deepcopy(mocks)

        points = self.moving(mocks)
        variability = self.variability(mocks)
        comparison = self.compare_blocks(mocks)

        points[0]["total"] = -1

        variability["sections"]["LR"]["sample_sd"] = -1

        comparison["recent"]["ids"].clear()

        self.assertEqual(mocks, original)

    def difficulty(self, mocks):
        return difficulty_summary(
            mocks,
            pattern=self.pattern,
            defaults=self.defaults
        )

    def test_difficulty_summary_empty_history(self):
        result = self.difficulty([])

        self.assertEqual(result["count"], 0)
        self.assertEqual(result["recent_count"], 0)

        self.assertIsNone(result["date_range"])
        self.assertIsNone(result["recent_date_range"])

        self.assertEqual(
            result["history_mix"],
            {"Easy": 0, "Medium": 0, "Hard": 0}
        )

        self.assertEqual(
            result["recent_mix"],
            result["history_mix"]
        )

        self.assertIsNone(result["previous_mix"])
        self.assertIsNone(result["previous_date_range"])
        self.assertIsNone(result["mix_changed"])

        self.assertEqual(
            set(result["by_difficulty"]),
            {"Easy", "Medium", "Hard"}
        )

        for row in result["by_difficulty"].values():
            self.assertEqual(row["count"], 0)
            self.assertEqual(row["recent_count"], 0)
            self.assertEqual(row["totals"], [])

            self.assertIs(
                row["recent_provisional"],
                False
            )

            for field in (
                "history_mean",
                "recent_mean",
                "share_percent",
                "recent_share_percent",
                "date_range",
                "recent_date_range"
            ):
                self.assertIsNone(row[field])

    def test_difficulty_summary_research_fixture(self):
        result = self.difficulty(
            self.worked_fixture()
        )

        self.assertEqual(result["count"], 5)
        self.assertEqual(result["recent_count"], 5)

        self.assertEqual(
            result["history_mix"],
            {"Easy": 2, "Medium": 1, "Hard": 2}
        )

        self.assertEqual(
            result["recent_mix"],
            result["history_mix"]
        )

        expected = {
            "Easy": ([110, 120], 115, 40),
            "Medium": ([113], 113, 20),
            "Hard": ([100, 107], 103.5, 40)
        }

        for label, values in expected.items():
            totals, average, share = values

            row = result["by_difficulty"][label]

            self.assertEqual(row["totals"], totals)

            self.assertEqual(
                row["count"],
                len(totals)
            )

            self.assertEqual(
                row["recent_count"],
                len(totals)
            )

            self.assertEqual(
                row["history_mean"],
                average
            )

            self.assertEqual(
                row["recent_mean"],
                average
            )

            self.assertEqual(
                row["share_percent"],
                share
            )

            self.assertEqual(
                row["recent_share_percent"],
                share
            )

            self.assertIs(
                row["recent_provisional"],
                True
            )

    def test_difficulty_summary_uses_common_recent_window(self):
        mocks = self.adjacent_fixture()

        for mock in mocks[:5]:
            mock["difficulty"] = "Hard"

        result = self.difficulty(mocks[::-1])

        self.assertEqual(result["count"], 10)
        self.assertEqual(result["recent_count"], 5)

        self.assertEqual(
            result["history_mix"],
            {"Easy": 2, "Medium": 1, "Hard": 7}
        )

        self.assertEqual(
            result["recent_mix"],
            {"Easy": 2, "Medium": 1, "Hard": 2}
        )

        self.assertEqual(
            result["previous_mix"],
            {"Easy": 0, "Medium": 0, "Hard": 5}
        )

        hard = result["by_difficulty"]["Hard"]

        self.assertEqual(hard["count"], 7)
        self.assertEqual(hard["recent_count"], 2)

        self.assertAlmostEqual(
            hard["history_mean"],
            607 / 7
        )

        self.assertEqual(hard["recent_mean"], 103.5)
        self.assertEqual(hard["share_percent"], 70)
        self.assertEqual(hard["recent_share_percent"], 40)

        self.assertEqual(
            hard["recent_date_range"],
            ("2026-12-01", "2026-12-04")
        )

        self.assertEqual(
            result["recent_date_range"],
            ("2026-12-01", "2026-12-05")
        )

        self.assertEqual(
            result["previous_date_range"],
            ("2026-11-26", "2026-11-30")
        )

        self.assertIs(result["mix_changed"], True)

    def test_difficulty_summary_category_absent_from_recent_window(self):
        recent = self.worked_fixture()

        for mock in recent:
            mock["difficulty"] = "Easy"

        older = self.make_mock(
            6,
            test_date="2026-11-30",
            difficulty="Hard"
        )

        result = self.difficulty(
            [older] + recent
        )

        hard = result["by_difficulty"]["Hard"]

        self.assertEqual(hard["count"], 1)
        self.assertEqual(hard["history_mean"], 100)
        self.assertEqual(hard["recent_count"], 0)
        self.assertEqual(hard["recent_share_percent"], 0)

        self.assertIsNone(hard["recent_mean"])
        self.assertIsNone(hard["recent_date_range"])

        self.assertIs(
            hard["recent_provisional"],
            False
        )

        medium = result["by_difficulty"]["Medium"]

        self.assertEqual(medium["count"], 0)
        self.assertEqual(medium["share_percent"], 0)

        self.assertIsNone(medium["history_mean"])

    def test_difficulty_summary_sparse_recent_average_gate(self):
        mocks = [
            self.make_mock(i, difficulty="Hard")
            for i in range(1, 6)
        ]

        for count in range(1, 6):
            with self.subTest(count=count):
                result = self.difficulty(mocks[:count])

                row = result["by_difficulty"]["Hard"]

                self.assertEqual(
                    row["recent_count"],
                    count
                )

                self.assertEqual(
                    row["recent_mean"],
                    100
                )

                self.assertIs(
                    row["recent_provisional"],
                    count < 5
                )

    def test_difficulty_summary_previous_mix_gate(self):
        mocks = self.adjacent_fixture()

        for count in (0, 1, 5, 9):
            with self.subTest(count=count):
                result = self.difficulty(
                    mocks[:count]
                )

                self.assertIsNone(
                    result["previous_mix"]
                )

                self.assertIsNone(
                    result["previous_date_range"]
                )

                self.assertIsNone(
                    result["mix_changed"]
                )

        result = self.difficulty(mocks)

        self.assertEqual(
            sum(result["previous_mix"].values()),
            5
        )

        self.assertEqual(
            sum(result["recent_mix"].values()),
            5
        )

    def test_difficulty_summary_unchanged_mix(self):
        mocks = self.adjacent_fixture()

        for older, newer in zip(
            mocks[:5],
            mocks[5:]
        ):
            older["difficulty"] = newer["difficulty"]

        result = self.difficulty(mocks)

        self.assertEqual(
            result["previous_mix"],
            result["recent_mix"]
        )

        self.assertIs(result["mix_changed"], False)

    def test_difficulty_summary_previous_mix_ignores_older_results(self):
        mocks = self.adjacent_fixture()

        older = self.make_mock(
            11,
            test_date="2026-11-25",
            difficulty="Hard"
        )

        baseline = self.difficulty(mocks)

        result = self.difficulty(
            [older] + mocks
        )

        self.assertEqual(result["count"], 11)

        self.assertEqual(
            result["previous_mix"],
            baseline["previous_mix"]
        )

        self.assertEqual(
            result["recent_mix"],
            baseline["recent_mix"]
        )

        self.assertEqual(
            result["previous_date_range"],
            baseline["previous_date_range"]
        )

        self.assertEqual(
            result["history_mix"]["Hard"],
            baseline["history_mix"]["Hard"] + 1
        )

    def test_difficulty_summary_does_not_adjust_scores_by_label_or_institute(self):
        mocks = [
            self.make_mock(
                1,
                difficulty="Easy",
                institute_id=1
            ),
            self.make_mock(
                2,
                difficulty="Medium",
                institute_id=2
            ),
            self.make_mock(
                3,
                difficulty="Hard",
                institute_id=3
            )
        ]

        result = self.difficulty(mocks)

        for row in result["by_difficulty"].values():
            self.assertEqual(row["totals"], [100])
            self.assertEqual(row["history_mean"], 100)
            self.assertEqual(row["recent_mean"], 100)

    def test_difficulty_summary_zero_marks_are_valid(self):
        result = self.difficulty([
            self.make_mock(
                1,
                (0, 0, 0, 0),
                difficulty="Hard"
            )
        ])

        hard = result["by_difficulty"]["Hard"]

        self.assertEqual(hard["totals"], [0])
        self.assertEqual(hard["history_mean"], 0)
        self.assertEqual(hard["recent_mean"], 0)
        self.assertEqual(hard["share_percent"], 100)

        self.assertIsNone(
            result["by_difficulty"]["Easy"]["history_mean"]
        )

    def test_difficulty_summary_rejects_invalid_input(self):
        invalid = self.make_mock(1)
        invalid["difficulty"] = "Unknown"

        with self.assertRaises(ValueError):
            self.difficulty([invalid])

        invalid = self.make_mock(1)
        invalid["qa_marks"] = 41

        with self.assertRaises(ValueError):
            self.difficulty([invalid])

        with self.assertRaises(ValueError):
            self.difficulty([
                self.make_mock(1),
                self.make_mock(1)
            ])

    def test_difficulty_summary_preserves_inputs_and_order(self):
        mocks = self.worked_fixture()[::-1]

        for mock in mocks:
            mock["test_date"] = "2026-12-01"

        original = deepcopy(mocks)

        result = self.difficulty(mocks)

        self.assertEqual(
            result["by_difficulty"]["Hard"]["totals"],
            [100, 107]
        )

        self.assertEqual(
            result["by_difficulty"]["Easy"]["totals"],
            [110, 120]
        )

        result["by_difficulty"]["Hard"]["totals"].clear()

        result["history_mix"]["Easy"] = 999

        self.assertEqual(mocks, original)

    def matched(self, mocks):
        return matched_difficulty_change(
            mocks,
            pattern=self.pattern,
            defaults=self.defaults
        )

    def make_matched_fixture(self, previous=None, recent=None):
        if previous is None:
            previous = [
                ("Easy", [120] * 6),
                ("Medium", [110] * 3),
                ("Hard", [95] * 3)
            ]

        if recent is None:
            recent = [
                ("Easy", [123] * 3),
                ("Medium", [113] * 3),
                ("Hard", [98] * 6)
            ]

        mocks = []

        for block, groups in enumerate((previous, recent)):
            day = 19 if block == 0 else 1
            month = 11 if block == 0 else 12

            for label, totals in groups:
                for total in totals:
                    remaining = total
                    marks = []

                    for maximum in (60, 10, 40, 40):
                        marks.append(min(remaining, maximum))
                        remaining -= marks[-1]

                    mocks.append(self.make_mock(
                        len(mocks) + 1,
                        tuple(marks),
                        f"2026-{month:02d}-{day:02d}",
                        label
                    ))

                    day += 1

        return mocks

    def test_matched_comparison_history_gate(self):
        mocks = self.make_matched_fixture()

        for count in (0, 1, 10, 23):
            with self.subTest(count=count):
                result = self.matched(mocks[:count])

                self.assertEqual(result["count"], count)
                self.assertEqual(result["block_size"], 12)
                self.assertEqual(result["min_per_cell"], 3)
                self.assertEqual(result["min_coverage_each"], 0.75)

                self.assertIs(result["available"], False)
                self.assertEqual(
                    result["reason"], "insufficient_history"
                )

                for field in (
                    "previous", "recent", "raw_change",
                    "previous_coverage", "recent_coverage",
                    "previous_matched_mean", "recent_matched_mean",
                    "matched_change", "provider_mix_changed"
                ):
                    self.assertIsNone(result[field])

                self.assertEqual(result["eligible_levels"], [])
                self.assertEqual(result["excluded_levels"], [])
                self.assertEqual(result["cells"], {})

    def test_matched_comparison_research_fixture(self):
        result = self.matched(
            self.make_matched_fixture()[::-1]
        )

        self.assertIs(result["available"], True)
        self.assertIsNone(result["reason"])
        self.assertEqual(result["count"], 24)

        self.assertEqual(
            result["previous"]["ids"], list(range(1, 13))
        )
        self.assertEqual(
            result["recent"]["ids"], list(range(13, 25))
        )

        self.assertEqual(result["previous"]["count"], 12)
        self.assertEqual(result["recent"]["count"], 12)

        self.assertEqual(
            result["previous"]["date_range"],
            ("2026-11-19", "2026-11-30")
        )
        self.assertEqual(
            result["recent"]["date_range"],
            ("2026-12-01", "2026-12-12")
        )

        self.assertEqual(result["previous"]["mean"], 111.25)
        self.assertEqual(result["recent"]["mean"], 108)
        self.assertEqual(result["raw_change"], -3.25)

        self.assertAlmostEqual(
            result["previous_matched_mean"], 108.125
        )
        self.assertAlmostEqual(
            result["recent_matched_mean"], 111.125
        )
        self.assertAlmostEqual(result["matched_change"], 3)

        self.assertEqual(result["previous_coverage"], 1)
        self.assertEqual(result["recent_coverage"], 1)
        self.assertEqual(
            result["eligible_levels"], ["Easy", "Medium", "Hard"]
        )
        self.assertEqual(result["excluded_levels"], [])
        self.assertIs(result["provider_mix_changed"], False)

        expected = {
            "Easy": (6, 3, 120, 123, 9 / 24),
            "Medium": (3, 3, 110, 113, 6 / 24),
            "Hard": (3, 6, 95, 98, 9 / 24)
        }

        for label, values in expected.items():
            old_n, new_n, old_mean, new_mean, weight = values
            cell = result["cells"][label]

            self.assertIs(cell["eligible"], True)
            self.assertEqual(cell["previous_count"], old_n)
            self.assertEqual(cell["recent_count"], new_n)
            self.assertEqual(cell["previous_mean"], old_mean)
            self.assertEqual(cell["recent_mean"], new_mean)
            self.assertEqual(cell["previous_sd"], 0)
            self.assertEqual(cell["recent_sd"], 0)
            self.assertAlmostEqual(cell["weight"], weight)

    def test_matched_comparison_two_eligible_levels(self):
        mocks = self.make_matched_fixture(
            [("Easy", [110] * 6), ("Hard", [90] * 6)],
            [("Easy", [114] * 6), ("Hard", [92] * 6)]
        )

        result = self.matched(mocks)

        self.assertIs(result["available"], True)
        self.assertEqual(
            result["eligible_levels"], ["Easy", "Hard"]
        )
        self.assertEqual(result["excluded_levels"], ["Medium"])
        self.assertEqual(result["previous_coverage"], 1)
        self.assertEqual(result["recent_coverage"], 1)

        self.assertEqual(result["cells"]["Easy"]["weight"], 0.5)
        self.assertEqual(result["cells"]["Hard"]["weight"], 0.5)
        self.assertIsNone(result["cells"]["Medium"]["weight"])
        self.assertIsNone(
            result["cells"]["Medium"]["previous_mean"]
        )

        self.assertAlmostEqual(result["matched_change"], 3)

    def test_matched_comparison_exact_coverage_threshold(self):
        previous = [
            ("Easy", [120] * 6),
            ("Hard", [90] * 3),
            ("Medium", [110] * 3)
        ]

        recent = [
            ("Easy", [124] * 4),
            ("Hard", [94] * 6),
            ("Medium", [100] * 2)
        ]

        for old, new, coverage_old, coverage_new, change in (
            (previous, recent, 9 / 12, 10 / 12, 4),
            (recent, previous, 10 / 12, 9 / 12, -4)
        ):
            result = self.matched(
                self.make_matched_fixture(old, new)
            )

            self.assertIs(result["available"], True)
            self.assertEqual(
                result["eligible_levels"], ["Easy", "Hard"]
            )
            self.assertEqual(
                result["excluded_levels"], ["Medium"]
            )

            self.assertAlmostEqual(
                result["previous_coverage"], coverage_old
            )
            self.assertAlmostEqual(
                result["recent_coverage"], coverage_new
            )
            self.assertAlmostEqual(
                result["cells"]["Easy"]["weight"], 10 / 19
            )
            self.assertAlmostEqual(
                result["cells"]["Hard"]["weight"], 9 / 19
            )
            self.assertIsNone(
                result["cells"]["Medium"]["weight"]
            )
            self.assertAlmostEqual(
                result["matched_change"], change
            )

    def test_matched_comparison_requires_coverage_in_both_blocks(self):
        previous = [
            ("Easy", [120] * 4),
            ("Hard", [90] * 4),
            ("Medium", [110] * 4)
        ]

        recent = [
            ("Easy", [124] * 5),
            ("Hard", [94] * 5),
            ("Medium", [100] * 2)
        ]

        for old, new in (
            (previous, recent), (recent, previous)
        ):
            result = self.matched(
                self.make_matched_fixture(old, new)
            )

            self.assertIs(result["available"], False)
            self.assertEqual(
                result["reason"], "insufficient_coverage"
            )
            self.assertEqual(
                result["eligible_levels"], ["Easy", "Hard"]
            )

            self.assertAlmostEqual(
                min(
                    result["previous_coverage"],
                    result["recent_coverage"]
                ),
                8 / 12
            )
            self.assertAlmostEqual(
                max(
                    result["previous_coverage"],
                    result["recent_coverage"]
                ),
                10 / 12
            )

            self.assertIsNotNone(result["raw_change"])
            self.assertIsNone(result["previous_matched_mean"])
            self.assertIsNone(result["recent_matched_mean"])
            self.assertIsNone(result["matched_change"])

            for cell in result["cells"].values():
                self.assertIsNone(cell["weight"])

    def test_matched_comparison_minimum_per_cell_and_two_shared_levels(self):
        result = self.matched(self.make_matched_fixture(
            [("Easy", [110] * 10), ("Hard", [90] * 2)],
            [("Easy", [115] * 9), ("Hard", [95] * 3)]
        ))

        self.assertIs(result["available"], False)
        self.assertEqual(
            result["reason"], "insufficient_shared_levels"
        )
        self.assertEqual(result["eligible_levels"], ["Easy"])

        hard = result["cells"]["Hard"]

        self.assertEqual(hard["previous_count"], 2)
        self.assertEqual(hard["recent_count"], 3)
        self.assertIs(hard["eligible"], False)

        self.assertAlmostEqual(
            result["previous_coverage"], 10 / 12
        )
        self.assertEqual(result["recent_coverage"], 0.75)
        self.assertIsNone(result["matched_change"])

    def test_matched_comparison_no_shared_levels(self):
        result = self.matched(self.make_matched_fixture(
            [("Easy", [120] * 12)],
            [("Hard", [95] * 12)]
        ))

        self.assertIs(result["available"], False)
        self.assertEqual(
            result["reason"], "insufficient_shared_levels"
        )
        self.assertEqual(result["eligible_levels"], [])
        self.assertEqual(result["previous_coverage"], 0)
        self.assertEqual(result["recent_coverage"], 0)
        self.assertEqual(result["raw_change"], -25)
        self.assertIsNone(result["matched_change"])

    def test_matched_comparison_single_difficulty_selection(self):
        result = self.matched(self.make_matched_fixture(
            [("Medium", [110] * 12)],
            [("Medium", [115] * 12)]
        ))

        self.assertIs(result["available"], False)
        self.assertEqual(
            result["reason"], "insufficient_shared_levels"
        )
        self.assertEqual(result["eligible_levels"], ["Medium"])
        self.assertEqual(result["previous_coverage"], 1)
        self.assertEqual(result["recent_coverage"], 1)
        self.assertIsNone(result["matched_change"])

    def test_matched_comparison_uses_only_latest_24_mocks(self):
        mocks = self.make_matched_fixture()

        older = self.make_mock(
            25, (0, 0, 0, 0), "2026-11-18"
        )

        result = self.matched(([older] + mocks)[::-1])

        self.assertEqual(result["count"], 25)
        self.assertEqual(
            result["previous"]["ids"], list(range(1, 13))
        )
        self.assertEqual(
            result["recent"]["ids"], list(range(13, 25))
        )

        self.assertAlmostEqual(result["matched_change"], 3)
        self.assertEqual(result["raw_change"], -3.25)

    def test_matched_comparison_cell_sample_standard_deviation(self):
        result = self.matched(self.make_matched_fixture(
            [("Easy", [100, 110, 120]), ("Hard", [90] * 9)],
            [("Easy", [103, 113, 123]), ("Hard", [90] * 9)]
        ))

        self.assertIs(result["available"], True)

        self.assertAlmostEqual(
            result["cells"]["Easy"]["previous_sd"], 10
        )
        self.assertAlmostEqual(
            result["cells"]["Easy"]["recent_sd"], 10
        )
        self.assertEqual(
            result["cells"]["Hard"]["previous_sd"], 0
        )

        self.assertAlmostEqual(result["matched_change"], 0.75)

    def test_matched_comparison_provider_mix_within_difficulty(self):
        mocks = self.make_matched_fixture(
            [("Easy", [110] * 6), ("Hard", [90] * 6)],
            [("Easy", [114] * 6), ("Hard", [92] * 6)]
        )

        for row in mocks:
            old = row["id"] <= 12
            row["institute_id"] = (
                1 if (row["difficulty"] == "Easy") == old else 2
            )

        result = self.matched(mocks)

        self.assertEqual(
            result["previous"]["institute_mix"], {1: 6, 2: 6}
        )
        self.assertEqual(
            result["recent"]["institute_mix"], {1: 6, 2: 6}
        )
        self.assertEqual(
            result["cells"]["Easy"]["previous_institute_mix"],
            {1: 6}
        )
        self.assertEqual(
            result["cells"]["Easy"]["recent_institute_mix"],
            {2: 6}
        )

        self.assertIs(result["provider_mix_changed"], True)
        self.assertAlmostEqual(result["matched_change"], 3)

    def test_matched_comparison_overall_provider_mix(self):
        mocks = self.make_matched_fixture()

        for row in mocks[12:]:
            row["institute_id"] = 2

        result = self.matched(mocks)

        self.assertEqual(
            result["previous"]["institute_mix"], {1: 12}
        )
        self.assertEqual(
            result["recent"]["institute_mix"], {2: 12}
        )
        self.assertIs(result["provider_mix_changed"], True)
        self.assertAlmostEqual(result["matched_change"], 3)

    def test_matched_comparison_zero_scores_are_valid(self):
        block = [
            ("Easy", [0] * 6),
            ("Hard", [0] * 6)
        ]

        result = self.matched(
            self.make_matched_fixture(block, block)
        )

        self.assertIs(result["available"], True)
        self.assertEqual(result["raw_change"], 0)
        self.assertEqual(result["previous_matched_mean"], 0)
        self.assertEqual(result["recent_matched_mean"], 0)
        self.assertEqual(result["matched_change"], 0)

    def test_matched_comparison_rejects_invalid_records(self):
        invalid = self.make_mock(1)
        invalid["difficulty"] = "Unknown"

        with self.assertRaises(ValueError):
            self.matched([invalid])

        with self.assertRaises(ValueError):
            self.matched([
                self.make_mock(1),
                self.make_mock(1)
            ])

    def test_matched_comparison_preserves_raw_records(self):
        mocks = self.make_matched_fixture()[::-1]
        original = deepcopy(mocks)

        result = self.matched(mocks)

        result["previous"]["ids"].clear()
        result["cells"]["Easy"]["weight"] = 999
        result["recent"]["institute_mix"].clear()

        self.assertEqual(mocks, original)

    def institutes(self, mocks):
        return institute_summary(
            mocks,
            pattern=self.pattern,
            defaults=self.defaults
        )

    def test_institute_summary_empty(self):
        result = self.institutes([])

        self.assertEqual(result["count"], 0)
        self.assertEqual(result["recent_count"], 0)
        self.assertIsNone(result["date_range"])
        self.assertIsNone(result["recent_date_range"])
        self.assertEqual(result["history_mix"], {})
        self.assertEqual(result["recent_mix"], {})
        self.assertEqual(result["by_institute"], {})

    def test_institute_summary_research_fixture(self):
        result = self.institutes(self.worked_fixture()[::-1])

        self.assertEqual(result["count"], 5)
        self.assertEqual(result["recent_count"], 5)

        self.assertEqual(
            result["date_range"],
            ("2026-12-01", "2026-12-05")
        )
        self.assertEqual(
            result["recent_date_range"], result["date_range"]
        )

        self.assertEqual(result["history_mix"], {1: 3, 2: 2})
        self.assertEqual(result["recent_mix"], {1: 3, 2: 2})

        a = result["by_institute"][1]
        b = result["by_institute"][2]

        self.assertEqual(a["count"], 3)
        self.assertEqual(a["recent_count"], 3)
        self.assertEqual(a["history_mean"], 111)
        self.assertEqual(a["comparative_mean"], 111)
        self.assertEqual(a["recent_mean"], 111)
        self.assertEqual(a["recent_comparative_mean"], 111)

        self.assertEqual(
            a["date_range"], ("2026-12-01", "2026-12-05")
        )
        self.assertEqual(a["recent_date_range"], a["date_range"])

        self.assertEqual(
            a["difficulty_mix"],
            {"Easy": 1, "Medium": 1, "Hard": 1}
        )
        self.assertEqual(
            a["recent_difficulty_mix"], a["difficulty_mix"]
        )

        self.assertEqual(
            [r["id"] for r in a["results"]], [1, 3, 5]
        )
        self.assertEqual(
            [r["id"] for r in a["best"]], [5]
        )

        self.assertIs(a["provisional"], False)
        self.assertIs(a["recent_provisional"], True)

        self.assertEqual(b["count"], 2)
        self.assertEqual(b["history_mean"], 108.5)
        self.assertEqual(b["recent_mean"], 108.5)

        self.assertIsNone(b["comparative_mean"])
        self.assertIsNone(b["recent_comparative_mean"])

        self.assertEqual(
            b["date_range"], ("2026-12-02", "2026-12-04")
        )
        self.assertEqual(
            b["difficulty_mix"],
            {"Easy": 1, "Medium": 0, "Hard": 1}
        )
        self.assertEqual(
            [r["id"] for r in b["best"]], [2]
        )
        self.assertIs(b["provisional"], True)

    def test_institute_summary_comparison_threshold(self):
        for count in (1, 2, 3, 4, 5):
            with self.subTest(count=count):
                mocks = [
                    self.make_mock(i)
                    for i in range(1, count + 1)
                ]

                group = self.institutes(mocks)["by_institute"][1]

                self.assertEqual(group["count"], count)
                self.assertEqual(group["history_mean"], 100)
                self.assertEqual(group["recent_mean"], 100)

                self.assertEqual(
                    group["comparative_mean"],
                    100 if count >= 3 else None
                )
                self.assertEqual(
                    group["recent_comparative_mean"],
                    100 if count >= 3 else None
                )

                self.assertIs(group["provisional"], count < 3)
                self.assertIs(group["recent_provisional"], count < 5)

    def test_institute_summary_uses_common_recent_window(self):
        mocks = [
            self.make_mock(
                i,
                (40 + i, 6, 24, 30),
                f"2026-12-{i:02d}",
                institute_id=1 if i <= 3 or i == 8 else 2
            )
            for i in range(1, 9)
        ]

        result = self.institutes(mocks)

        self.assertEqual(result["count"], 8)
        self.assertEqual(result["recent_count"], 5)

        self.assertEqual(
            result["recent_date_range"],
            ("2026-12-04", "2026-12-08")
        )

        self.assertEqual(result["history_mix"], {1: 4, 2: 4})
        self.assertEqual(result["recent_mix"], {1: 1, 2: 4})

        a = result["by_institute"][1]
        b = result["by_institute"][2]

        self.assertEqual(a["count"], 4)
        self.assertEqual(a["recent_count"], 1)
        self.assertEqual(a["history_mean"], 103.5)
        self.assertEqual(a["recent_mean"], 108)
        self.assertIsNone(a["recent_comparative_mean"])

        self.assertEqual(
            a["recent_date_range"],
            ("2026-12-08", "2026-12-08")
        )

        self.assertEqual(
            [r["id"] for r in a["recent_results"]], [8]
        )

        self.assertEqual(b["recent_mean"], 105.5)
        self.assertEqual(b["recent_comparative_mean"], 105.5)

        self.assertEqual(
            [r["id"] for r in b["recent_results"]],
            [4, 5, 6, 7]
        )

    def test_institute_summary_absent_from_recent_window(self):
        mocks = [
            self.make_mock(
                i,
                test_date=f"2026-12-{i:02d}",
                institute_id=1 if i <= 3 else 2
            )
            for i in range(1, 9)
        ]

        result = self.institutes(mocks)
        a = result["by_institute"][1]

        self.assertEqual(result["recent_mix"], {1: 0, 2: 5})
        self.assertEqual(a["count"], 3)
        self.assertEqual(a["comparative_mean"], 100)
        self.assertEqual(a["recent_count"], 0)

        self.assertIsNone(a["recent_mean"])
        self.assertIsNone(a["recent_comparative_mean"])
        self.assertIsNone(a["recent_date_range"])

        self.assertEqual(a["recent_results"], [])

        self.assertEqual(
            a["recent_difficulty_mix"],
            {"Easy": 0, "Medium": 0, "Hard": 0}
        )

        self.assertIs(a["recent_provisional"], False)

    def test_institute_summary_groups_by_confirmed_id(self):
        mocks = [
            self.make_mock(1, institute_id=1),
            self.make_mock(2, institute_id=1),
            self.make_mock(3, institute_id=2)
        ]

        mocks[0]["institute_name"] = "Original name"
        mocks[1]["institute_name"] = "Renamed institute"
        mocks[2]["institute_name"] = "Renamed institute"

        result = self.institutes(mocks)

        self.assertEqual(result["history_mix"], {1: 2, 2: 1})

        self.assertEqual(
            [r["id"] for r in result["by_institute"][1]["results"]],
            [1, 2]
        )
        self.assertEqual(
            [r["id"] for r in result["by_institute"][2]["results"]],
            [3]
        )

    def test_institute_summary_preserves_tied_best_results(self):
        mocks = [
            self.make_mock(1, (60, 10, 40, 40)),
            self.make_mock(2),
            self.make_mock(3, (60, 10, 40, 40))
        ]

        group = self.institutes(mocks)["by_institute"][1]

        self.assertEqual(
            [r["id"] for r in group["best"]], [1, 3]
        )
        self.assertEqual(
            [r["total"] for r in group["best"]], [150, 150]
        )

    def test_institute_summary_zero_scores(self):
        mocks = [
            self.make_mock(i, (0, 0, 0, 0))
            for i in range(1, 4)
        ]

        group = self.institutes(mocks)["by_institute"][1]

        self.assertEqual(group["history_mean"], 0)
        self.assertEqual(group["comparative_mean"], 0)
        self.assertEqual(group["recent_mean"], 0)
        self.assertEqual(group["recent_comparative_mean"], 0)

        self.assertEqual(
            [r["id"] for r in group["best"]], [1, 2, 3]
        )

    def test_institute_summary_stable_order(self):
        mocks = [
            self.make_mock(4, institute_id=2),
            self.make_mock(3, institute_id=1),
            self.make_mock(2, institute_id=2),
            self.make_mock(1, institute_id=1)
        ]

        result = self.institutes(mocks)

        self.assertEqual(list(result["by_institute"]), [1, 2])

        self.assertEqual(
            [r["id"] for r in result["by_institute"][1]["results"]],
            [1, 3]
        )
        self.assertEqual(
            [r["id"] for r in result["by_institute"][2]["results"]],
            [2, 4]
        )

    def test_institute_summary_no_score_adjustment(self):
        mocks = [
            self.make_mock(
                i,
                difficulty=label,
                institute_id=provider
            )
            for i, (provider, label) in enumerate(
                [
                    (1, "Easy"),
                    (1, "Medium"),
                    (1, "Hard"),
                    (2, "Hard"),
                    (2, "Hard"),
                    (2, "Hard")
                ],
                start=1
            )
        ]

        result = self.institutes(mocks)

        for group in result["by_institute"].values():
            self.assertEqual(group["history_mean"], 100)
            self.assertEqual(group["comparative_mean"], 100)

            self.assertEqual(
                [r["total"] for r in group["results"]],
                [100] * 3
            )

        self.assertEqual(
            result["by_institute"][1]["difficulty_mix"],
            {"Easy": 1, "Medium": 1, "Hard": 1}
        )

        self.assertEqual(
            result["by_institute"][2]["difficulty_mix"],
            {"Easy": 0, "Medium": 0, "Hard": 3}
        )

    def test_institute_summary_rejects_invalid_records(self):
        for field, value in (
            ("institute_id", 0),
            ("institute_id", True),
            ("difficulty", "Unknown"),
            ("qa_marks", 41)
        ):
            invalid = self.make_mock(1)
            invalid[field] = value

            with self.subTest(field=field, value=value):
                with self.assertRaises(ValueError):
                    self.institutes([invalid])

        with self.assertRaises(ValueError):
            self.institutes([
                self.make_mock(1),
                self.make_mock(1)
            ])

    def test_institute_summary_preserves_input_records(self):
        mocks = self.worked_fixture()[::-1]
        original = deepcopy(mocks)

        result = self.institutes(mocks)
        group = result["by_institute"][1]

        group["results"][0]["lr_marks"] = 0
        group["difficulty_mix"]["Hard"] = 999
        result["history_mix"].clear()

        self.assertEqual(mocks, original)

    def insights(self, mocks, goals=None):
        return generate_insights(
            mocks,
            goals,
            pattern=self.pattern,
            defaults=self.defaults,
            strategies=get_section_strategies(self.knowledge)
        )

    def insight_map(self, result):
        return {
            item["code"]: item
            for item in result["details"]
        }

    def test_insights_no_data(self):
        for goals in (None, self.make_goals()):
            result = self.insights([], goals)
            details = self.insight_map(result)

            self.assertEqual(result["count"], 0)
            self.assertIsNone(result["date_range"])

            self.assertEqual(
                set(details),
                {"no_data", "no_goal"}
                if goals is None else {"no_data"}
            )

            self.assertEqual(
                result["dashboard"][0]["code"], "no_data"
            )
            self.assertEqual(details["no_data"]["count"], 0)
            self.assertIsNone(details["no_data"]["date_range"])

    def test_insights_no_goal_with_history(self):
        details = self.insight_map(
            self.insights(self.worked_fixture())
        )

        self.assertIn("no_goal", details)
        self.assertNotIn("section_priority", details)
        self.assertNotIn("section_deficits", details)
        self.assertNotIn("overall_section_shortfall", details)
        self.assertIn("weak_section_review", details)
        self.assertIn("variation", details)

    def test_insights_research_fixture(self):
        result = self.insights(
            self.worked_fixture(),
            self.make_goals()
        )

        details = self.insight_map(result)
        priority = details["section_priority"]

        self.assertEqual(result["count"], 5)
        self.assertEqual(result["goal_version_id"], 1)

        self.assertEqual(
            result["goal_effective_at"],
            self.make_goals()["effective_at"]
        )

        self.assertEqual(priority["count"], 5)

        self.assertEqual(
            priority["date_range"],
            ("2026-12-01", "2026-12-05")
        )

        self.assertIn("QA", priority["message"])

        evidence = priority["evidence"]

        self.assertEqual(evidence["top_sections"], ["QA"])
        self.assertEqual(
            evidence["deficits"],
            {"LR": 1, "AR": 0.4, "QA": 3, "VARC": 0.6}
        )

        self.assertIs(evidence["provisional"], False)

        review = details["weak_section_review"]["evidence"]

        self.assertEqual(review["sections"], ["QA"])
        self.assertEqual(review["percent_maximum"]["QA"], 67.5)

        strategy = get_section_strategies(self.knowledge)["QA"]

        self.assertEqual(
            review["strategies"]["QA"]["practice"],
            strategy["value"]["practice"]
        )
        self.assertEqual(
            review["strategies"]["QA"]["source_ids"],
            list(strategy["source_ids"])
        )

        self.assertAlmostEqual(
            details["variation"]["evidence"]["sample_sd"],
            sqrt(54.5)
        )

        self.assertEqual(
            details["match_unavailable"]["evidence"]["reason"],
            "insufficient_history"
        )

        self.assertNotIn("raw_change", details)

    def test_insights_small_sample_gates(self):
        for count in (1, 2, 3, 4):
            with self.subTest(count=count):
                details = self.insight_map(self.insights(
                    self.worked_fixture()[:count],
                    self.make_goals()
                ))

                self.assertIn("section_deficits", details)
                self.assertNotIn("section_priority", details)

                self.assertIs(
                    details["section_deficits"]["evidence"]["provisional"],
                    True
                )

                self.assertEqual(
                    details["section_deficits"]["count"], count
                )

                self.assertEqual(
                    details["section_deficits"]["evidence"]["top_sections"],
                    []
                )

                self.assertEqual(
                    "weak_section_review" in details,
                    count >= 3
                )

                self.assertNotIn("variation", details)
                self.assertNotIn("raw_change", details)
                self.assertNotIn("matched_change", details)

    def test_insights_overall_met_but_section_missed(self):
        result = self.insights(
            self.worked_fixture(),
            self.make_goals((40, 6, 30, 30))
        )

        details = self.insight_map(result)
        evidence = details["overall_section_shortfall"]["evidence"]

        self.assertEqual(evidence["recent_mean"], 110)
        self.assertEqual(evidence["goal_total"], 106)
        self.assertEqual(evidence["missed_sections"], ["QA"])

        self.assertIn(
            "overall_section_shortfall",
            [i["code"] for i in result["dashboard"]]
        )

        all_met = self.insight_map(self.insights(
            self.worked_fixture(),
            self.make_goals((40, 6, 20, 30))
        ))

        self.assertNotIn("overall_section_shortfall", all_met)
        self.assertNotIn("section_priority", all_met)

    def test_insights_zero_and_partial_goals(self):
        details = self.insight_map(self.insights(
            self.worked_fixture(),
            self.make_goals((0, 0, 0, 0))
        ))

        self.assertIn("no_positive_goal", details)
        self.assertNotIn("no_goal", details)
        self.assertNotIn("section_priority", details)
        self.assertNotIn("overall_section_shortfall", details)

        partial = self.insight_map(self.insights(
            self.worked_fixture(),
            self.make_goals((0, 8, 30, 0))
        ))

        self.assertNotIn("no_positive_goal", partial)

        self.assertEqual(
            partial["section_priority"]["evidence"]["deficits"],
            {"AR": 0.4, "QA": 3}
        )

    def test_insights_priority_is_not_observed_weakness(self):
        details = self.insight_map(self.insights(
            self.worked_fixture(),
            self.make_goals((60, 5, 31, 35))
        ))

        self.assertEqual(
            details["section_priority"]["evidence"]["top_sections"],
            ["LR"]
        )

        self.assertEqual(
            details["weak_section_review"]["evidence"]["sections"],
            ["QA"]
        )

    def test_insights_ties_and_no_distinct_weakness(self):
        mocks = [
            self.make_mock(i, (30, 5, 20, 30))
            for i in range(1, 6)
        ]

        details = self.insight_map(self.insights(
            mocks,
            self.make_goals((35, 10, 25, 30))
        ))

        self.assertEqual(
            details["section_priority"]["evidence"]["top_sections"],
            ["LR", "AR", "QA"]
        )

        review = details["weak_section_review"]["evidence"]

        self.assertEqual(
            review["sections"], ["LR", "AR", "QA"]
        )
        self.assertEqual(
            list(review["strategies"]), ["LR", "AR", "QA"]
        )

        equal = [
            self.make_mock(i, (30, 5, 20, 20))
            for i in range(1, 6)
        ]

        details = self.insight_map(self.insights(equal))

        self.assertNotIn("weak_section_review", details)

    def test_insights_raw_change_directions_and_periods(self):
        for marks, expected, direction in (
            ((30, 5, 20, 25), 30, "increased"),
            ((60, 10, 40, 40), -40, "decreased"),
            ((44, 8, 28, 30), 0, "unchanged")
        ):
            with self.subTest(direction=direction):
                details = self.insight_map(self.insights(
                    self.adjacent_fixture(marks)
                ))

                raw = details["raw_change"]

                self.assertEqual(
                    raw["evidence"]["change"], expected
                )
                self.assertEqual(
                    raw["evidence"]["direction"], direction
                )

                self.assertEqual(raw["count"], 5)

                self.assertEqual(
                    raw["date_range"],
                    ("2026-12-01", "2026-12-05")
                )

                self.assertEqual(
                    raw["evidence"]["previous_count"], 5
                )

                self.assertEqual(
                    raw["evidence"]["previous_date_range"],
                    ("2026-11-26", "2026-11-30")
                )

        details = self.insight_map(self.insights(
            self.adjacent_fixture()[:-1]
        ))

        self.assertNotIn("raw_change", details)

    def test_insights_composition_warnings(self):
        for difficulty_change, provider_change in (
            (False, True),
            (True, False),
            (True, True),
            (False, False)
        ):
            mocks = [
                self.make_mock(
                    i,
                    test_date=f"2026-12-{i:02d}",
                    difficulty=(
                        "Hard" if difficulty_change and i > 5
                        else "Medium"
                    ),
                    institute_id=(
                        2 if provider_change and i > 5 else 1
                    )
                )
                for i in range(1, 11)
            ]

            details = self.insight_map(self.insights(mocks))
            raw = details["raw_change"]["evidence"]

            self.assertIs(
                raw["difficulty_mix_changed"],
                difficulty_change
            )
            self.assertIs(
                raw["provider_mix_changed"],
                provider_change
            )

            if difficulty_change or provider_change:
                warning = details["composition_changed"]

                self.assertIsNotNone(
                    details["raw_change"]["limitation"]
                )

                self.assertIs(
                    warning["evidence"]["difficulty_mix_changed"],
                    difficulty_change
                )
                self.assertIs(
                    warning["evidence"]["provider_mix_changed"],
                    provider_change
                )
            else:
                self.assertNotIn("composition_changed", details)

    def test_insights_matched_research_result(self):
        mocks = self.make_matched_fixture()

        for row in mocks[12:]:
            row["institute_id"] = 2

        details = self.insight_map(self.insights(mocks))
        matched = details["matched_change"]

        self.assertEqual(matched["count"], 12)

        self.assertEqual(
            matched["date_range"],
            ("2026-12-01", "2026-12-12")
        )

        self.assertAlmostEqual(
            matched["evidence"]["matched_change"], 3
        )
        self.assertEqual(
            matched["evidence"]["raw_change"], -3.25
        )
        self.assertEqual(
            matched["evidence"]["previous_coverage"], 1
        )
        self.assertEqual(
            matched["evidence"]["recent_coverage"], 1
        )
        self.assertIs(
            matched["evidence"]["provider_mix_changed"], True
        )

        self.assertIsNotNone(matched["limitation"])
        self.assertNotIn("match_unavailable", details)

    def test_insights_matched_result_withheld(self):
        mocks = self.make_matched_fixture(
            [("Easy", [120] * 12)],
            [("Hard", [95] * 12)]
        )

        details = self.insight_map(self.insights(mocks))

        self.assertNotIn("matched_change", details)

        match = details["match_unavailable"]["evidence"]

        self.assertEqual(
            match["reason"], "insufficient_shared_levels"
        )

        self.assertEqual(match["block_size"], 12)
        self.assertEqual(match["min_per_cell"], 3)
        self.assertEqual(match["min_coverage_each"], 0.75)
        self.assertEqual(match["previous_coverage"], 0)
        self.assertEqual(match["recent_coverage"], 0)
        self.assertIsNone(match["matched_change"])

    def test_insights_zero_variation_is_available(self):
        mocks = [
            self.make_mock(i, (0, 0, 0, 0))
            for i in range(1, 6)
        ]

        details = self.insight_map(self.insights(mocks))

        self.assertEqual(
            details["variation"]["evidence"]["sample_sd"], 0
        )

        self.assertNotIn("weak_section_review", details)
        self.assertIsNotNone(details["variation"]["limitation"])

    def test_insights_rejects_invalid_records_and_goals(self):
        invalid = self.make_mock(1)
        invalid["qa_marks"] = 41

        with self.assertRaises(ValueError):
            self.insights([invalid])

        with self.assertRaises(ValueError):
            self.insights(
                [],
                self.make_goals((61, 8, 30, 32))
            )

    def test_insights_deterministic_dashboard_and_input_preservation(self):
        mocks = self.make_matched_fixture()[::-1]
        goals = self.make_goals()

        original_mocks = deepcopy(mocks)
        original_goals = deepcopy(goals)

        result = self.insights(mocks, goals)

        self.assertEqual(
            result,
            self.insights(mocks[::-1], goals)
        )

        codes = [
            item["code"]
            for item in result["dashboard"]
        ]

        self.assertTrue(2 <= len(codes) <= 4)
        self.assertEqual(len(codes), len(set(codes)))

        self.assertGreater(
            len(result["details"]),
            len(result["dashboard"])
        )

        for item in result["dashboard"]:
            self.assertIn(item, result["details"])

        self.assertEqual(mocks, original_mocks)
        self.assertEqual(goals, original_goals)

    def test_matched_comparison_exact_zero_change(self):
        mocks = self.make_matched_fixture(
            [("Easy", [100] * 7), ("Hard", [124] * 5)],
            [("Easy", [101] * 9), ("Hard", [122] * 3)]
        )

        result = self.matched(mocks)

        self.assertIs(result["available"], True)
        self.assertEqual(result["matched_change"], 0)

        self.assertAlmostEqual(
            result["previous_matched_mean"], 108
        )
        self.assertAlmostEqual(
            result["recent_matched_mean"], 108
        )
        self.assertAlmostEqual(
            result["raw_change"], -3.75
        )

        details = self.insight_map(self.insights(mocks))

        self.assertIn(
            "unchanged",
            details["matched_change"]["message"]
        )

    def test_section_summary_total_deficit_with_surplus(self):
        mocks = self.worked_fixture()

        goals = self.make_goals((40, 6, 30, 30))

        sections = self.summarize_sections(mocks, goals)
        overall = self.summarize_goals(mocks, goals)

        self.assertEqual(
            overall["improvement_needed"], 0
        )
        self.assertEqual(
            sections["total_section_deficit"], 3
        )

        research = self.summarize_sections(
            mocks,
            self.make_goals()
        )

        self.assertAlmostEqual(
            research["total_section_deficit"], 5
        )

        partial = self.summarize_sections(
            mocks,
            self.make_goals((0, 8, 30, 0))
        )

        self.assertAlmostEqual(
            partial["total_section_deficit"], 3.4
        )

    def test_section_summary_total_deficit_availability(self):
        mocks = self.worked_fixture()

        for data, goals in (
            ([], self.make_goals()),
            (mocks, None),
            (mocks, self.make_goals((0, 0, 0, 0)))
        ):
            with self.subTest(
                data_count=len(data),
                goals=goals
            ):
                self.assertIsNone(
                    self.summarize_sections(
                        data, goals
                    )["total_section_deficit"]
                )

        met = self.summarize_sections(
            mocks,
            self.make_goals((40, 6, 20, 30))
        )

        self.assertEqual(
            met["total_section_deficit"], 0
        )
    def test_compare_mocks_raw_differences(self):

        first = self.make_mock(
            1, (45, 8, 30, 32),
            difficulty="Hard",
            institute_id=1
        )

        second = self.make_mock(
            2, (45, 8, 31, 32),
            difficulty="Easy",
            institute_id=2
        )

        result = compare_mocks(
            [second, first],
            None,
            pattern=self.pattern
        )

        self.assertEqual(result["mock_a"]["id"], 1)
        self.assertEqual(result["mock_b"]["id"], 2)
        self.assertEqual(result["mock_a"]["total"], 115)
        self.assertEqual(result["mock_b"]["total"], 116)
        self.assertEqual(result["total_change"], 1)

        self.assertAlmostEqual(
            result["percentage_point_change"],
            100 / 150
        )

        self.assertEqual(
            list(result["sections"]),
            ["LR", "AR", "QA", "VARC"]
        )

        self.assertEqual(
            [
                section["change"]
                for section in result["sections"].values()
            ],
            [0, 0, 1, 0]
        )


    def test_compare_mocks_current_goal_gaps(self):

        mocks = [
            self.make_mock(1, (45, 8, 30, 32)),
            self.make_mock(2, (45, 8, 31, 32))
        ]

        result = compare_mocks(
            mocks,
            self.make_goals((50, 10, 35, 35)),
            pattern=self.pattern
        )

        self.assertEqual(result["goal_total"], 130)
        self.assertEqual(result["a_goal_gap"], -15)
        self.assertEqual(result["b_goal_gap"], -14)

        self.assertEqual(
            result["sections"]["QA"],
            {
                "maximum": 40,
                "a_marks": 30,
                "b_marks": 31,
                "change": 1,
                "target": 35,
                "a_gap": -5,
                "b_gap": -4
            }
        )


    def test_compare_mocks_zero_and_unset_goals(self):

        mocks = [
            self.make_mock(1, (0, 0, 0, 0)),
            self.make_mock(2, (60, 10, 40, 40))
        ]

        unset = compare_mocks(
            mocks,
            None,
            pattern=self.pattern
        )

        self.assertIsNone(unset["goal_total"])
        self.assertIsNone(unset["a_goal_gap"])
        self.assertIsNone(unset["b_goal_gap"])
        self.assertIsNone(unset["sections"]["LR"]["target"])
        self.assertIsNone(unset["sections"]["LR"]["a_gap"])

        zero = compare_mocks(
            mocks,
            self.make_goals((0, 0, 0, 0)),
            pattern=self.pattern
        )

        self.assertEqual(zero["goal_total"], 0)
        self.assertEqual(zero["a_goal_gap"], 0)
        self.assertEqual(zero["b_goal_gap"], 150)
        self.assertEqual(zero["sections"]["LR"]["b_gap"], 60)


    def test_compare_mocks_chronology_and_decline(self):

        mocks = [
            self.make_mock(
                1, (0, 0, 0, 0),
                test_date="2026-12-03"
            ),
            self.make_mock(
                2, (60, 10, 40, 40),
                test_date="2026-12-01"
            )
        ]

        result = compare_mocks(
            mocks,
            None,
            pattern=self.pattern
        )

        self.assertEqual(result["mock_a"]["id"], 2)
        self.assertEqual(result["mock_b"]["id"], 1)
        self.assertEqual(result["total_change"], -150)
        self.assertEqual(result["percentage_point_change"], -100)


    def test_compare_mocks_identical_scores_and_no_mutation(self):

        mocks = [
            self.make_mock(2),
            self.make_mock(1)
        ]

        goals = self.make_goals()

        before_mocks = deepcopy(mocks)
        before_goals = deepcopy(goals)

        result = compare_mocks(
            mocks,
            goals,
            pattern=self.pattern
        )

        self.assertEqual(result["total_change"], 0)
        self.assertEqual(result["percentage_point_change"], 0)

        self.assertEqual(mocks, before_mocks)
        self.assertEqual(goals, before_goals)


    def test_compare_mocks_rejects_invalid_records_and_count(self):

        first = self.make_mock(1)
        second = self.make_mock(2)

        for records in (
            [],
            [first],
            [first, second, self.make_mock(3)],
            [first, first],
            [first, {**second, "qa_marks": 41}],
            [first, {**second, "pattern_id": "old-pattern"}]
        ):
            with self.subTest(records=records):

                with self.assertRaises(ValueError):

                    compare_mocks(
                        records,
                        None,
                        pattern=self.pattern
                    )

        with self.assertRaises(ValueError):

            compare_mocks(
                [first, second],
                self.make_goals((61, 10, 40, 40)),
                pattern=self.pattern
            )

    def resolve_profile(self, difficulty, profiles):

        return resolve_applicable_goal(
            difficulty,
            profiles,
            pattern=self.pattern
        )

    def test_goal_resolution_prefers_specific_profile(self):

        profiles = {
            "General": dict(
                self.make_goals((45, 8, 31, 32)),
                goal_scope="General"
            ),
            "Easy": dict(
                self.make_goals((55, 10, 35, 35)),
                goal_scope="Easy"
            ),
            "Medium": dict(
                self.make_goals((45, 8, 30, 32)),
                goal_scope="Medium"
            ),
            "Hard": dict(
                self.make_goals((40, 7, 26, 27)),
                goal_scope="Hard"
            )
        }

        for difficulty in ("Easy", "Medium", "Hard"):

            with self.subTest(difficulty=difficulty):

                result = self.resolve_profile(
                    difficulty, profiles
                )

                self.assertEqual(
                    result, profiles[difficulty]
                )

                self.assertIsNot(
                    result, profiles[difficulty]
                )

    def test_goal_resolution_general_fallback(self):

        general = dict(
            self.make_goals(),
            goal_scope="General"
        )

        for difficulty in ("Easy", "Medium", "Hard"):

            for profiles in (
                {"General": general},
                {"General": general, difficulty: None}
            ):

                with self.subTest(
                    difficulty=difficulty,
                    profiles=profiles
                ):

                    result = self.resolve_profile(
                        difficulty, profiles
                    )

                    self.assertEqual(result, general)

                    self.assertIsNot(result, general)

    def test_goal_resolution_unavailable_and_specific_only(self):

        easy = dict(
            self.make_goals(),
            goal_scope="Easy"
        )

        for profiles in (
            {},
            {"General": None},
            {"Easy": easy}
        ):

            self.assertIsNone(
                self.resolve_profile("Hard", profiles)
            )

        self.assertEqual(
            self.resolve_profile(
                "Easy", {"Easy": easy}
            ),
            easy
        )

    def test_goal_resolution_explicit_zero_and_partial_zero(self):

        general = dict(
            self.make_goals(),
            goal_scope="General"
        )

        for targets in (
            (0, 0, 0, 0),
            (40, 0, 26, 27)
        ):

            with self.subTest(targets=targets):

                hard = dict(
                    self.make_goals(targets),
                    goal_scope="Hard"
                )

                self.assertEqual(
                    self.resolve_profile(
                        "Hard",
                        {
                            "General": general,
                            "Hard": hard
                        }
                    ),
                    hard
                )

    def test_goal_resolution_rejects_invalid_difficulty_and_mapping(self):

        for difficulty in (
            "General", "easy", " Hard ",
            "", None, 1, []
        ):

            with self.subTest(difficulty=difficulty):

                with self.assertRaises(ValueError):

                    self.resolve_profile(
                        difficulty, {}
                    )

        for profiles in (
            None,
            [],
            42,
            {"Impossible": None},
            {1: None}
        ):

            with self.subTest(profiles=profiles):

                with self.assertRaises(ValueError):

                    self.resolve_profile(
                        "Hard", profiles
                    )

    def test_goal_resolution_rejects_invalid_selected_record(self):

        general = dict(
            self.make_goals(),
            goal_scope="General"
        )

        hard = dict(
            self.make_goals(),
            goal_scope="Hard"
        )

        invalid_records = (
            [],
            {},
            self.make_goals(),
            dict(hard, goal_scope="Easy"),
            dict(hard, pattern_id="pattern2026"),
            dict(hard, qa_target=41),
            dict(hard, ar_target=False),
            dict(hard, lr_target=45.0)
        )

        for invalid in invalid_records:

            with self.subTest(invalid=invalid):

                with self.assertRaises(ValueError):

                    self.resolve_profile(
                        "Hard",
                        {
                            "General": general,
                            "Hard": invalid
                        }
                    )

        with self.assertRaises(ValueError):

            self.resolve_profile(
                "Hard", {"General": hard}
            )

    def test_goal_resolution_accepts_sqlite_row_without_mutation(self):

        with closing(sqlite3.connect(":memory:")) as conn:

            conn.row_factory = sqlite3.Row

            row = conn.execute("""
                SELECT
                    7 AS id,
                    'pattern2027' AS pattern_id,
                    40 AS lr_target,
                    7 AS ar_target,
                    26 AS qa_target,
                    27 AS varc_target,
                    '2026-12-01T09:00:00+00:00'
                        AS effective_at,
                    'Hard' AS goal_scope
            """).fetchone()

        general = dict(
            self.make_goals(),
            goal_scope="General"
        )

        before_general = deepcopy(general)

        profiles = {
            "General": general,
            "Hard": row
        }

        result = self.resolve_profile(
            "Hard", profiles
        )

        self.assertEqual(result, dict(row))

        result["qa_target"] = 0

        fallback = self.resolve_profile(
            "Easy", profiles
        )

        fallback["qa_target"] = 0

        self.assertEqual(
            row["qa_target"], 26
        )

        self.assertIs(
            profiles["Hard"], row
        )

        self.assertEqual(
            profiles["General"], before_general
        )

    def test_goal_resolution_rejects_inactive_pattern(self):

        invalid_pattern = dict(
            self.pattern,
            id="pattern2026"
        )

        with self.assertRaises(ValueError):

            resolve_applicable_goal(
                "Hard",
                {},
                pattern=invalid_pattern
            )

    def evaluate_profile_mock(
        self,
        marks,
        profiles,
        difficulty="Hard"
    ):

        return evaluate_mock_goal(
            self.make_mock(
                1, marks, difficulty=difficulty
            ),
            profiles,
            pattern=self.pattern
        )

    def test_individual_goal_specific_profile_calculations(self):

        general = dict(
            self.make_goals((45, 8, 31, 32)),
            goal_scope="General"
        )

        hard = dict(
            self.make_goals((40, 7, 26, 27)),
            goal_scope="Hard"
        )

        result = self.evaluate_profile_mock(
            (38, 8, 25, 27),
            {"General": general, "Hard": hard}
        )

        self.assertEqual(result["goals"], hard)

        self.assertEqual(
            result["mock"]["total"], 98
        )

        self.assertAlmostEqual(
            result["mock"]["score_percent"],
            100 * 98 / 150
        )

        self.assertEqual(result["goal_total"], 100)
        self.assertEqual(result["signed_gap"], -2)
        self.assertEqual(result["improvement_needed"], 2)
        self.assertEqual(result["attainment_percent"], 98)
        self.assertFalse(result["goal_hit"])
        self.assertFalse(result["all_positive_sections_hit"])
        self.assertEqual(result["total_section_deficit"], 3)

        for section, marks, maximum, target, gap, deficit in (
            ("LR", 38, 60, 40, -2, 2),
            ("AR", 8, 10, 7, 1, 0),
            ("QA", 25, 40, 26, -1, 1),
            ("VARC", 27, 40, 27, 0, 0)
        ):

            with self.subTest(section=section):

                metrics = result["sections"][section]

                self.assertEqual(
                    metrics["marks"], marks
                )

                self.assertEqual(
                    metrics["maximum_marks"], maximum
                )

                self.assertEqual(
                    metrics["target"], target
                )

                self.assertEqual(
                    metrics["signed_gap"], gap
                )

                self.assertEqual(
                    metrics["improvement_needed"], deficit
                )

                self.assertAlmostEqual(
                    metrics["attainment_percent"],
                    100 * marks / target
                )

                self.assertEqual(
                    metrics["goal_hit"],
                    marks >= target
                )

    def test_individual_goal_general_fallback(self):

        general = dict(
            self.make_goals((45, 8, 31, 32)),
            goal_scope="General"
        )

        result = self.evaluate_profile_mock(
            (38, 8, 25, 27),
            {"General": general, "Hard": None}
        )

        self.assertEqual(
            result["goals"]["goal_scope"],
            "General"
        )

        self.assertEqual(result["goal_total"], 116)
        self.assertEqual(result["signed_gap"], -18)
        self.assertEqual(result["improvement_needed"], 18)

        self.assertAlmostEqual(
            result["attainment_percent"],
            100 * 98 / 116
        )

        self.assertEqual(
            result["sections"]["QA"]["target"],
            31
        )

    def test_individual_goal_unavailable(self):

        result = self.evaluate_profile_mock(
            (38, 8, 25, 27),
            {}
        )

        for field in (
            "goals",
            "goal_total",
            "signed_gap",
            "improvement_needed",
            "attainment_percent",
            "goal_hit",
            "all_positive_sections_hit",
            "total_section_deficit"
        ):

            self.assertIsNone(result[field])

        self.assertEqual(
            result["mock"]["total"], 98
        )

        for section, metrics in result["sections"].items():

            self.assertEqual(
                metrics["marks"],
                result["mock"][f"{section.lower()}_marks"]
            )

            for field in (
                "target",
                "signed_gap",
                "improvement_needed",
                "attainment_percent",
                "goal_hit"
            ):

                self.assertIsNone(metrics[field])

    def test_individual_goal_explicit_zero(self):

        general = dict(
            self.make_goals(),
            goal_scope="General"
        )

        hard = dict(
            self.make_goals((0, 0, 0, 0)),
            goal_scope="Hard"
        )

        result = self.evaluate_profile_mock(
            (38, 8, 25, 27),
            {"General": general, "Hard": hard}
        )

        self.assertEqual(
            result["goals"]["goal_scope"],
            "Hard"
        )

        self.assertEqual(result["goal_total"], 0)
        self.assertEqual(result["signed_gap"], 98)

        for field in (
            "improvement_needed",
            "attainment_percent",
            "goal_hit",
            "all_positive_sections_hit",
            "total_section_deficit"
        ):

            self.assertIsNone(result[field])

        for metrics in result["sections"].values():

            self.assertEqual(metrics["target"], 0)

            self.assertEqual(
                metrics["signed_gap"],
                metrics["marks"]
            )

            self.assertIsNone(
                metrics["improvement_needed"]
            )

            self.assertIsNone(
                metrics["attainment_percent"]
            )

            self.assertIsNone(metrics["goal_hit"])

    def test_individual_goal_partial_zero_ignores_zero_goal(self):

        hard = dict(
            self.make_goals((40, 0, 26, 27)),
            goal_scope="Hard"
        )

        result = self.evaluate_profile_mock(
            (40, 8, 26, 27),
            {"Hard": hard}
        )

        ar = result["sections"]["AR"]

        self.assertEqual(result["goal_total"], 93)
        self.assertEqual(result["signed_gap"], 8)
        self.assertTrue(result["goal_hit"])
        self.assertTrue(result["all_positive_sections_hit"])
        self.assertEqual(result["total_section_deficit"], 0)

        self.assertEqual(ar["target"], 0)
        self.assertEqual(ar["signed_gap"], 8)
        self.assertIsNone(ar["improvement_needed"])
        self.assertIsNone(ar["attainment_percent"])
        self.assertIsNone(ar["goal_hit"])

    def test_individual_goal_total_hit_can_miss_section(self):

        hard = dict(
            self.make_goals((40, 7, 26, 27)),
            goal_scope="Hard"
        )

        result = self.evaluate_profile_mock(
            (39, 8, 26, 27),
            {"Hard": hard}
        )

        self.assertEqual(
            result["mock"]["total"], 100
        )

        self.assertEqual(result["signed_gap"], 0)
        self.assertEqual(result["improvement_needed"], 0)
        self.assertTrue(result["goal_hit"])
        self.assertFalse(result["all_positive_sections_hit"])
        self.assertEqual(result["total_section_deficit"], 1)

    def test_individual_goal_score_boundaries_and_uncapped_attainment(self):

        hard = dict(
            self.make_goals((40, 7, 26, 27)),
            goal_scope="Hard"
        )

        for marks, gap, deficit, attainment, hit in (
            ((0, 0, 0, 0), -100, 100, 0, False),
            ((60, 10, 40, 40), 50, 0, 150, True)
        ):

            with self.subTest(marks=marks):

                result = self.evaluate_profile_mock(
                    marks,
                    {"Hard": hard}
                )

                self.assertEqual(result["signed_gap"], gap)

                self.assertEqual(
                    result["improvement_needed"],
                    deficit
                )

                self.assertEqual(
                    result["attainment_percent"],
                    attainment
                )

                self.assertEqual(
                    result["goal_hit"], hit
                )

                self.assertEqual(
                    result["all_positive_sections_hit"],
                    hit
                )

                self.assertEqual(
                    result["total_section_deficit"],
                    deficit
                )

    def test_individual_goal_rejects_invalid_input(self):

        mock = self.make_mock(
            1, difficulty="Hard"
        )

        hard = dict(
            self.make_goals((40, 7, 26, 27)),
            goal_scope="Hard"
        )

        for invalid in (
            None,
            {},
            dict(mock, qa_marks=41),
            dict(mock, lr_marks=True),
            dict(mock, difficulty="Extreme"),
            dict(mock, pattern_id="pattern2026")
        ):

            with self.subTest(mock=invalid):

                with self.assertRaises(ValueError):

                    evaluate_mock_goal(
                        invalid,
                        {"Hard": hard},
                        pattern=self.pattern
                    )

        with self.assertRaises(ValueError):

            evaluate_mock_goal(
                mock,
                {"Hard": dict(hard, qa_target=41)},
                pattern=self.pattern
            )

    def test_individual_goal_no_mutation_or_cached_profiles(self):

        mock = self.make_mock(
            1, (38, 8, 25, 27),
            difficulty="Hard"
        )

        profiles = {
            "Hard": dict(
                self.make_goals((40, 7, 26, 27)),
                goal_scope="Hard"
            )
        }

        before_mock = deepcopy(mock)

        before_profiles = deepcopy(profiles)

        first = evaluate_mock_goal(
            mock,
            profiles,
            pattern=self.pattern
        )

        self.assertEqual(mock, before_mock)

        self.assertEqual(profiles, before_profiles)

        profiles["Hard"] = dict(
            profiles["Hard"],
            id=2,
            lr_target=42
        )

        second = evaluate_mock_goal(
            mock,
            profiles,
            pattern=self.pattern
        )

        self.assertEqual(first["goal_total"], 100)
        self.assertEqual(first["goals"]["id"], 1)
        self.assertEqual(second["goal_total"], 102)
        self.assertEqual(second["goals"]["id"], 2)
        self.assertEqual(first["mock"], second["mock"])

        second["mock"]["lr_marks"] = 0

        second["goals"]["lr_target"] = 0

        self.assertEqual(mock, before_mock)

        self.assertEqual(
            profiles["Hard"]["lr_target"],
            42
        )

    def combined_goal_profiles(self):
        return {
            "General": dict(
                self.make_goals((45, 8, 30, 32)),
                goal_scope="General"
            ),
            "Easy": dict(
                self.make_goals((55, 10, 35, 35)),
                goal_scope="Easy"
            ),
            "Hard": dict(
                self.make_goals((40, 7, 26, 27)),
                goal_scope="Hard"
            )
        }

    def combined_goal_fixture(self):
        return [
            self.make_mock(
                1, (50, 9, 34, 35),
                "2026-12-01", "Easy", 1
            ),
            self.make_mock(
                2, (44, 8, 27, 31),
                "2026-12-02", "Medium", 2
            ),
            self.make_mock(
                3, (38, 8, 25, 27),
                "2026-12-03", "Hard", 1
            ),
            self.make_mock(
                4, (56, 10, 36, 35),
                "2026-12-04", "Easy", 2
            ),
            self.make_mock(
                5, (42, 8, 27, 28),
                "2026-12-05", "Hard", 1
            )
        ]

    def summarize_combined_goals(self, mocks, profiles):
        return combined_goal_summary(
            mocks,
            profiles,
            pattern=self.pattern,
            defaults=self.defaults
        )

    def test_combined_goals_mixed_difficulty(self):
        result = self.summarize_combined_goals(
            self.combined_goal_fixture(),
            self.combined_goal_profiles()
        )

        self.assertEqual(result["count"], 5)
        self.assertEqual(result["recent_count"], 5)
        self.assertFalse(result["recent_provisional"])

        self.assertAlmostEqual(result["recent_mean"], 115.6)
        self.assertEqual(result["recent_goal_mean"], 117)
        self.assertAlmostEqual(result["recent_goal_raw_mean"], 115.6)

        self.assertAlmostEqual(result["signed_gap"], -1.4)
        self.assertAlmostEqual(result["improvement_needed"], 1.4)

        self.assertEqual(result["recent_positive_score_total"], 578)
        self.assertEqual(result["recent_positive_target_total"], 585)

        self.assertAlmostEqual(
            result["attainment_percent"],
            100 * 578 / 585
        )

        self.assertEqual(result["hit_count"], 2)
        self.assertEqual(result["hit_rate"], 40)

        self.assertEqual(
            result["all_positive_sections_hit_count"], 2
        )

        self.assertEqual(
            result["all_positive_sections_hit_rate"], 40
        )

        self.assertEqual(result["coverage"], {
            "defined": 5,
            "positive": 5,
            "zero": 0,
            "missing": 0,
            "fallback": 1
        })

        self.assertEqual(
            result["recent_coverage"],
            result["coverage"]
        )

    def test_combined_goals_missing_and_zero_profiles(self):
        profiles = self.combined_goal_profiles()

        del profiles["General"]

        profiles["Easy"] = dict(
            self.make_goals((0, 0, 0, 0)),
            goal_scope="Easy"
        )

        result = self.summarize_combined_goals(
            self.combined_goal_fixture(), profiles
        )

        self.assertAlmostEqual(result["recent_mean"], 115.6)

        self.assertEqual(result["coverage"], {
            "defined": 4,
            "positive": 2,
            "zero": 2,
            "missing": 1,
            "fallback": 0
        })

        self.assertEqual(result["recent_goal_mean"], 50)
        self.assertEqual(result["recent_goal_raw_mean"], 117)
        self.assertEqual(result["signed_gap"], 67)

        self.assertEqual(result["recent_positive_score_total"], 203)
        self.assertEqual(result["recent_positive_target_total"], 200)

        self.assertAlmostEqual(result["attainment_percent"], 101.5)

        self.assertEqual(result["improvement_needed"], 0)
        self.assertEqual(result["hit_count"], 1)
        self.assertIsNone(result["hit_rate"])

        # Zero-target surplus must not hide a positive-target shortfall.

        result = self.summarize_combined_goals(
            self.combined_goal_fixture()[:3],
            profiles
        )

        self.assertEqual(result["signed_gap"], 63)
        self.assertEqual(result["improvement_needed"], 2)
        self.assertEqual(result["attainment_percent"], 98)

    def test_combined_goals_all_zero_targets(self):
        profiles = {
            "General": dict(
                self.make_goals((0, 0, 0, 0)),
                goal_scope="General"
            )
        }

        result = self.summarize_combined_goals(
            self.combined_goal_fixture(), profiles
        )

        self.assertEqual(result["coverage"], {
            "defined": 5,
            "positive": 0,
            "zero": 5,
            "missing": 0,
            "fallback": 5
        })

        self.assertEqual(result["recent_goal_mean"], 0)
        self.assertAlmostEqual(result["signed_gap"], 115.6)

        self.assertEqual(result["recent_positive_target_total"], 0)
        self.assertEqual(result["recent_positive_score_total"], 0)

        for field in (
            "attainment_percent",
            "improvement_needed",
            "hit_count",
            "hit_rate",
            "all_positive_sections_hit_count",
            "all_positive_sections_hit_rate"
        ):
            self.assertIsNone(result[field])

    def test_combined_goals_no_profiles(self):
        result = self.summarize_combined_goals(
            self.combined_goal_fixture(), {}
        )

        self.assertAlmostEqual(result["recent_mean"], 115.6)

        self.assertEqual(result["coverage"], {
            "defined": 0,
            "positive": 0,
            "zero": 0,
            "missing": 5,
            "fallback": 0
        })

        for field in (
            "recent_goal_mean",
            "recent_goal_raw_mean",
            "signed_gap",
            "improvement_needed",
            "attainment_percent",
            "hit_count",
            "hit_rate",
            "all_positive_sections_hit_count",
            "all_positive_sections_hit_rate"
        ):
            self.assertIsNone(result[field])

    def test_combined_goals_empty_history(self):
        result = self.summarize_combined_goals(
            [], self.combined_goal_profiles()
        )

        self.assertEqual(result["count"], 0)
        self.assertEqual(result["recent_count"], 0)
        self.assertFalse(result["recent_provisional"])

        self.assertEqual(result["coverage"], {
            "defined": 0,
            "positive": 0,
            "zero": 0,
            "missing": 0,
            "fallback": 0
        })

        self.assertEqual(
            result["recent_coverage"],
            result["coverage"]
        )

        for field in (
            "recent_mean",
            "recent_goal_mean",
            "recent_goal_raw_mean",
            "signed_gap",
            "improvement_needed",
            "attainment_percent",
            "hit_count",
            "hit_rate",
            "all_positive_sections_hit_count",
            "all_positive_sections_hit_rate",
            "date_range",
            "recent_date_range"
        ):
            self.assertIsNone(result[field])

    def test_combined_goals_recent_window_and_history_counts(self):
        rows = self.combined_goal_fixture()

        rows.append(
            self.make_mock(
                6, (0, 0, 0, 0),
                "2026-12-01", "Medium"
            )
        )

        result = self.summarize_combined_goals(
            list(reversed(rows)),
            self.combined_goal_profiles()
        )

        self.assertEqual(result["count"], 6)
        self.assertEqual(result["recent_count"], 5)

        self.assertEqual(
            result["date_range"],
            ("2026-12-01", "2026-12-05")
        )

        self.assertEqual(
            result["recent_date_range"],
            ("2026-12-01", "2026-12-05")
        )

        self.assertEqual(result["recent_positive_score_total"], 450)
        self.assertEqual(result["recent_positive_target_total"], 565)

        self.assertAlmostEqual(
            result["attainment_percent"],
            100 * 450 / 565
        )

        self.assertEqual(result["coverage"]["fallback"], 2)
        self.assertEqual(result["recent_coverage"]["fallback"], 2)

        self.assertEqual(result["hit_count"], 2)

        self.assertAlmostEqual(
            result["hit_rate"],
            100 * 2 / 6
        )

    def test_combined_goals_hit_rate_eligible_history(self):
        rows = self.combined_goal_fixture()
        profiles = self.combined_goal_profiles()

        del profiles["General"]

        result = self.summarize_combined_goals(rows, profiles)

        self.assertEqual(result["coverage"]["positive"], 4)
        self.assertEqual(result["hit_count"], 2)
        self.assertIsNone(result["hit_rate"])
        self.assertIsNone(result["all_positive_sections_hit_rate"])

        rows.append(
            self.make_mock(
                6, (0, 0, 0, 0),
                "2026-12-06", "Hard"
            )
        )

        result = self.summarize_combined_goals(rows, profiles)

        self.assertEqual(result["coverage"]["positive"], 5)
        self.assertEqual(result["recent_coverage"]["positive"], 4)

        self.assertEqual(result["hit_rate"], 40)

        self.assertEqual(
            result["all_positive_sections_hit_rate"],
            40
        )

    def test_combined_goals_general_compatibility(self):
        rows = self.worked_fixture()

        goal = dict(
            self.make_goals(),
            goal_scope="General"
        )

        legacy = self.summarize_goals(rows, goal)

        result = self.summarize_combined_goals(
            rows, {"General": goal}
        )

        for field in (
            "recent_mean",
            "signed_gap",
            "improvement_needed",
            "attainment_percent",
            "hit_count",
            "hit_rate",
            "all_positive_sections_hit_count",
            "all_positive_sections_hit_rate"
        ):
            self.assertAlmostEqual(
                result[field],
                legacy[field]
            )

        self.assertEqual(
            result["recent_goal_mean"],
            legacy["goal_total"]
        )

    def test_combined_goals_reject_invalid_input(self):
        rows = self.combined_goal_fixture()

        for mocks, profiles in (
            (
                [rows[0], rows[0]],
                self.combined_goal_profiles()
            ),
            (
                rows,
                {
                    "Hard": dict(
                        self.make_goals(),
                        goal_scope="Easy"
                    )
                }
            ),
            ([], {"Extreme": None}),
            ([], None),
            (
                rows,
                {
                    "Easy": dict(
                        self.make_goals((61, 10, 35, 35)),
                        goal_scope="Easy"
                    )
                }
            )
        ):
            with self.subTest(mocks=mocks, profiles=profiles):
                with self.assertRaises(ValueError):
                    self.summarize_combined_goals(mocks, profiles)

    def test_combined_goals_no_mutation_or_cached_goals(self):
        rows = self.combined_goal_fixture()
        profiles = self.combined_goal_profiles()

        before_rows = deepcopy(rows)
        before_profiles = deepcopy(profiles)

        first = self.summarize_combined_goals(rows, profiles)

        self.assertEqual(rows, before_rows)
        self.assertEqual(profiles, before_profiles)

        profiles["Hard"] = dict(
            profiles["Hard"],
            id=2,
            lr_target=42
        )

        second = self.summarize_combined_goals(rows, profiles)

        self.assertEqual(
            first["recent_positive_target_total"], 585
        )

        self.assertEqual(
            second["recent_positive_target_total"], 589
        )

        self.assertEqual(
            first["recent_mean"],
            second["recent_mean"]
        )

        self.assertEqual(rows, before_rows)

    def test_combined_goals_zero_scores_and_section_hit_difference(self):
        profiles = {
            "General": dict(
                self.make_goals((45, 0, 30, 32)),
                goal_scope="General"
            )
        }

        rows = [
            self.make_mock(1, (0, 0, 0, 0)),
            self.make_mock(2, (50, 10, 20, 32))
        ]

        result = self.summarize_combined_goals(rows, profiles)

        self.assertTrue(result["recent_provisional"])
        self.assertEqual(result["coverage"]["positive"], 2)

        self.assertEqual(result["recent_positive_score_total"], 112)
        self.assertEqual(result["recent_positive_target_total"], 214)

        self.assertEqual(result["hit_count"], 1)

        self.assertEqual(
            result["all_positive_sections_hit_count"], 0
        )

        self.assertAlmostEqual(
            result["attainment_percent"],
            100 * 112 / 214
        )

        self.assertEqual(result["improvement_needed"], 51)

    def summarize_combined_sections(self, rows, profiles):
        return combined_section_summary(
            rows,
            profiles,
            pattern=self.pattern,
            defaults=self.defaults
        )

    def test_combined_sections_mixed_difficulty(self):
        result = self.summarize_combined_sections(
            self.combined_goal_fixture(),
            self.combined_goal_profiles()
        )

        self.assertEqual(result["count"], 5)
        self.assertEqual(result["recent_count"], 5)
        self.assertFalse(result["recent_provisional"])

        self.assertEqual(result["strengths"], ["AR"])
        self.assertEqual(result["weaknesses"], ["QA"])
        self.assertEqual(result["priorities"], ["LR", "QA"])

        self.assertAlmostEqual(
            result["total_section_deficit"], 1.6
        )

        for section, maximum, score, target, hits in (
            ("LR", 60, 230, 235, 2),
            ("AR", 10, 43, 42, 4),
            ("QA", 40, 149, 152, 2),
            ("VARC", 40, 156, 156, 4)
        ):
            with self.subTest(section=section):

                item = result["sections"][section]

                self.assertEqual(item["maximum_marks"], maximum)

                self.assertAlmostEqual(
                    item["recent_mean"], score / 5
                )

                self.assertAlmostEqual(
                    item["history_mean"], score / 5
                )

                self.assertAlmostEqual(
                    item["percent_maximum"],
                    100 * score / (5 * maximum)
                )

                self.assertAlmostEqual(
                    item["recent_goal_mean"], target / 5
                )

                self.assertAlmostEqual(
                    item["recent_goal_raw_mean"], score / 5
                )

                self.assertAlmostEqual(
                    item["signed_gap"], (score - target) / 5
                )

                self.assertEqual(
                    item["recent_positive_score_total"], score
                )

                self.assertEqual(
                    item["recent_positive_target_total"], target
                )

                self.assertAlmostEqual(
                    item["goal_attainment_percent"],
                    100 * score / target
                )

                self.assertAlmostEqual(
                    item["deficit"],
                    max(0, target - score) / 5
                )

                self.assertAlmostEqual(
                    item["deficit_percent_maximum"],
                    100 * item["deficit"] / maximum
                )

                self.assertEqual(item["hit_count"], hits)
                self.assertEqual(item["hit_rate"], 100 * hits / 5)

                self.assertEqual(item["coverage"], {
                    "defined": 5,
                    "positive": 5,
                    "zero": 0,
                    "missing": 0,
                    "fallback": 1
                })

                self.assertEqual(
                    item["coverage"],
                    item["recent_coverage"]
                )

    def test_combined_sections_missing_and_partial_zero_targets(self):
        profiles = self.combined_goal_profiles()

        del profiles["General"]

        profiles["Easy"] = dict(
            profiles["Easy"],
            lr_target=0
        )

        rows = self.combined_goal_fixture()

        result = self.summarize_combined_sections(
            rows, profiles
        )

        lr = result["sections"]["LR"]
        qa = result["sections"]["QA"]

        self.assertEqual(lr["coverage"], {
            "defined": 4,
            "positive": 2,
            "zero": 2,
            "missing": 1,
            "fallback": 0
        })

        self.assertEqual(qa["coverage"]["positive"], 4)
        self.assertEqual(qa["coverage"]["zero"], 0)

        self.assertEqual(lr["recent_mean"], 46)
        self.assertEqual(lr["recent_goal_raw_mean"], 46.5)
        self.assertEqual(lr["recent_goal_mean"], 20)
        self.assertEqual(lr["signed_gap"], 26.5)

        self.assertEqual(
            lr["recent_positive_score_total"], 80
        )

        self.assertEqual(
            lr["recent_positive_target_total"], 80
        )

        self.assertEqual(lr["goal_attainment_percent"], 100)
        self.assertEqual(lr["hit_count"], 1)
        self.assertIsNone(lr["hit_rate"])

        # The zero-target Easy result must not hide
        # the Hard LR shortfall.

        result = self.summarize_combined_sections(
            rows[:3],
            profiles
        )

        lr = result["sections"]["LR"]

        self.assertEqual(lr["signed_gap"], 24)
        self.assertEqual(lr["deficit"], 2)
        self.assertEqual(lr["goal_attainment_percent"], 95)

    def test_combined_sections_zero_targets_and_fallback(self):
        profiles = {
            "General": dict(
                self.make_goals((0, 0, 0, 0)),
                goal_scope="General"
            )
        }

        result = self.summarize_combined_sections(
            self.combined_goal_fixture(),
            profiles
        )

        self.assertEqual(result["priorities"], [])
        self.assertIsNone(result["total_section_deficit"])

        for item in result["sections"].values():

            self.assertEqual(item["coverage"], {
                "defined": 5,
                "positive": 0,
                "zero": 5,
                "missing": 0,
                "fallback": 5
            })

            self.assertEqual(item["recent_goal_mean"], 0)

            self.assertEqual(
                item["signed_gap"],
                item["recent_mean"]
            )

            self.assertEqual(
                item["recent_positive_score_total"], 0
            )

            self.assertEqual(
                item["recent_positive_target_total"], 0
            )

            for field in (
                "deficit",
                "deficit_percent_maximum",
                "goal_attainment_percent",
                "hit_count",
                "hit_rate"
            ):
                self.assertIsNone(item[field])

    def test_combined_sections_missing_goals_and_empty_history(self):
        for rows, profiles in (
            (self.combined_goal_fixture(), {}),
            ([], {}),
            ([], self.combined_goal_profiles())
        ):
            with self.subTest(
                count=len(rows),
                profiles=profiles
            ):
                result = self.summarize_combined_sections(
                    rows, profiles
                )

                self.assertEqual(result["count"], len(rows))
                self.assertEqual(result["recent_count"], len(rows))
                self.assertEqual(result["priorities"], [])
                self.assertIsNone(result["total_section_deficit"])

                for item in result["sections"].values():

                    self.assertEqual(
                        item["coverage"]["missing"], len(rows)
                    )

                    self.assertEqual(
                        item["coverage"]["positive"], 0
                    )

                    self.assertEqual(
                        item["coverage"]["defined"], 0
                    )

                    for field in (
                        "recent_goal_mean",
                        "recent_goal_raw_mean",
                        "signed_gap",
                        "deficit",
                        "deficit_percent_maximum",
                        "goal_attainment_percent",
                        "hit_count",
                        "hit_rate"
                    ):
                        self.assertIsNone(item[field])

                    if not rows:
                        self.assertIsNone(item["recent_mean"])
                        self.assertIsNone(item["percent_maximum"])

                if not rows:
                    self.assertIsNone(result["date_range"])
                    self.assertIsNone(result["recent_date_range"])
                    self.assertEqual(result["strengths"], [])
                    self.assertEqual(result["weaknesses"], [])

    def test_combined_sections_hit_rate_uses_section_eligible_count(self):
        profiles = self.combined_goal_profiles()

        profiles["Easy"] = dict(
            profiles["Easy"],
            lr_target=0
        )

        rows = self.combined_goal_fixture()

        rows += [
            self.make_mock(
                6, (0, 0, 0, 0),
                "2026-12-06", "Hard"
            ),
            self.make_mock(
                7, (60, 10, 40, 40),
                "2026-12-07", "Hard"
            ),
            self.make_mock(
                8, (60, 10, 40, 40),
                "2026-12-08", "Hard"
            )
        ]

        result = self.summarize_combined_sections(
            rows[:6], profiles
        )

        self.assertEqual(
            result["sections"]["LR"]["coverage"]["positive"], 4
        )

        self.assertIsNone(
            result["sections"]["LR"]["hit_rate"]
        )

        self.assertEqual(
            result["sections"]["QA"]["coverage"]["positive"], 6
        )

        self.assertAlmostEqual(
            result["sections"]["QA"]["hit_rate"],
            100 * 2 / 6
        )

        result = self.summarize_combined_sections(
            rows, profiles
        )

        lr = result["sections"]["LR"]

        self.assertEqual(lr["coverage"]["positive"], 6)
        self.assertEqual(lr["recent_coverage"]["positive"], 4)
        self.assertEqual(lr["hit_count"], 3)
        self.assertEqual(lr["hit_rate"], 50)

    def test_combined_sections_recent_window_chronology(self):
        rows = self.combined_goal_fixture()

        rows.append(
            self.make_mock(
                6, (0, 0, 0, 0),
                "2026-12-01", "Medium"
            )
        )

        result = self.summarize_combined_sections(
            list(reversed(rows)),
            self.combined_goal_profiles()
        )

        lr = result["sections"]["LR"]

        self.assertEqual(result["count"], 6)
        self.assertEqual(result["recent_count"], 5)

        self.assertEqual(
            result["recent_date_range"],
            ("2026-12-01", "2026-12-05")
        )

        self.assertEqual(
            lr["recent_positive_score_total"], 180
        )

        self.assertEqual(
            lr["recent_positive_target_total"], 225
        )

        self.assertEqual(lr["recent_mean"], 36)
        self.assertEqual(lr["best"], 56)
        self.assertEqual(lr["worst"], 0)
        self.assertEqual(lr["coverage"]["fallback"], 2)
        self.assertEqual(lr["recent_coverage"]["fallback"], 2)

    def test_combined_sections_preserves_raw_and_legacy_metrics(self):
        rows = self.worked_fixture()

        goal = dict(
            self.make_goals(),
            goal_scope="General"
        )

        legacy = self.summarize_sections(rows, goal)

        result = self.summarize_combined_sections(
            rows,
            {"General": goal}
        )

        for field in (
            "count",
            "recent_count",
            "recent_provisional",
            "date_range",
            "recent_date_range",
            "strengths",
            "weaknesses",
            "priorities"
        ):
            self.assertEqual(
                result[field],
                legacy[field]
            )

        self.assertAlmostEqual(
            result["total_section_deficit"],
            legacy["total_section_deficit"]
        )

        for section, item in result["sections"].items():

            original = legacy["sections"][section]

            self.assertEqual(
                item["recent_goal_mean"],
                original["target"]
            )

            for field in (
                "maximum_marks",
                "recent_mean",
                "history_mean",
                "percent_maximum",
                "goal_attainment_percent",
                "deficit",
                "deficit_percent_maximum",
                "hit_count",
                "hit_rate",
                "best",
                "worst"
            ):
                self.assertAlmostEqual(
                    item[field],
                    original[field]
                )

    def test_combined_sections_priority_ties_and_zero_scores(self):
        profiles = {
            "General": dict(
                self.make_goals((5, 5, 0, 5)),
                goal_scope="General"
            )
        }

        rows = [
            self.make_mock(1, (0, 0, 0, 0))
        ]

        result = self.summarize_combined_sections(
            rows, profiles
        )

        self.assertTrue(result["recent_provisional"])

        self.assertEqual(
            result["priorities"],
            ["LR", "AR", "VARC"]
        )

        self.assertEqual(result["total_section_deficit"], 15)
        self.assertEqual(result["strengths"], [])
        self.assertEqual(result["weaknesses"], [])

        for section in ("LR", "AR", "VARC"):

            item = result["sections"][section]

            self.assertEqual(item["deficit"], 5)
            self.assertEqual(item["goal_attainment_percent"], 0)
            self.assertEqual(item["hit_count"], 0)
            self.assertIsNone(item["hit_rate"])

        self.assertIsNone(
            result["sections"]["QA"]["deficit"]
        )

        rows.append(
            self.make_mock(2, (60, 10, 0, 40))
        )

        met = self.summarize_combined_sections(
            rows, profiles
        )

        self.assertEqual(met["total_section_deficit"], 0)
        self.assertEqual(met["priorities"], [])

        self.assertGreater(
            met["sections"]["LR"]["goal_attainment_percent"],
            100
        )

    def test_combined_sections_reject_invalid_records_and_profiles(self):
        rows = self.combined_goal_fixture()

        for mocks, profiles in (
            (
                [rows[0], rows[0]],
                self.combined_goal_profiles()
            ),
            ([], None),
            ([], {"Extreme": None}),
            (
                rows,
                {
                    "Hard": dict(
                        self.make_goals(),
                        goal_scope="Easy"
                    )
                }
            ),
            (
                rows,
                {
                    "Easy": dict(
                        self.make_goals((61, 10, 35, 35)),
                        goal_scope="Easy"
                    )
                }
            )
        ):
            with self.subTest(
                mocks=mocks,
                profiles=profiles
            ):
                with self.assertRaises(ValueError):
                    self.summarize_combined_sections(
                        mocks, profiles
                    )

    def test_combined_sections_recalculates_without_mutation(self):
        rows = self.combined_goal_fixture()
        profiles = self.combined_goal_profiles()

        before_rows = deepcopy(rows)
        before_profiles = deepcopy(profiles)

        first = self.summarize_combined_sections(
            rows, profiles
        )

        self.assertEqual(rows, before_rows)
        self.assertEqual(profiles, before_profiles)

        profiles["Hard"] = dict(
            profiles["Hard"],
            id=2,
            lr_target=42
        )

        second = self.summarize_combined_sections(
            rows, profiles
        )

        self.assertEqual(
            first["sections"]["LR"]["recent_positive_target_total"],
            235
        )

        self.assertEqual(
            second["sections"]["LR"]["recent_positive_target_total"],
            239
        )

        self.assertEqual(
            first["sections"]["LR"]["recent_mean"],
            second["sections"]["LR"]["recent_mean"]
        )

        self.assertEqual(
            first["sections"]["QA"],
            second["sections"]["QA"]
        )

        self.assertEqual(rows, before_rows)

    def compare_profile_mocks(self, rows, profiles):
        return compare_mocks_with_profiles(
            rows,
            profiles,
            pattern=self.pattern
        )

    def test_profile_comparison_mixed_difficulty(self):
        rows = self.combined_goal_fixture()
        profiles = self.combined_goal_profiles()

        result = self.compare_profile_mocks(
            [rows[4], rows[0]],
            profiles
        )

        self.assertEqual(result["mock_a"]["id"], 1)
        self.assertEqual(result["mock_b"]["id"], 5)
        self.assertEqual(result["mock_a"]["total"], 128)
        self.assertEqual(result["mock_b"]["total"], 105)
        self.assertEqual(result["max_total"], 150)
        self.assertEqual(result["total_change"], -23)

        self.assertAlmostEqual(
            result["percentage_point_change"],
            -100 * 23 / 150
        )

        self.assertEqual(result["a_goals"], profiles["Easy"])
        self.assertEqual(result["b_goals"], profiles["Hard"])

        overall = result["overall_goal"]

        self.assertEqual(overall["a_target"], 135)
        self.assertEqual(overall["b_target"], 100)
        self.assertEqual(overall["target_change"], -35)

        self.assertEqual(overall["a_gap"], -7)
        self.assertEqual(overall["b_gap"], 5)
        self.assertEqual(overall["gap_change"], 12)

        self.assertAlmostEqual(
            overall["a_attainment_percent"],
            100 * 128 / 135
        )

        self.assertEqual(
            overall["b_attainment_percent"], 105
        )

        self.assertAlmostEqual(
            overall["attainment_point_change"],
            105 - 100 * 128 / 135
        )

        self.assertEqual(
            list(result["sections"]),
            ["LR", "AR", "QA", "VARC"]
        )

        for section, maximum, a, b, ta, tb in (
            ("LR", 60, 50, 42, 55, 40),
            ("AR", 10, 9, 8, 10, 7),
            ("QA", 40, 34, 27, 35, 26),
            ("VARC", 40, 35, 28, 35, 27)
        ):
            with self.subTest(section=section):

                item = result["sections"][section]

                self.assertEqual(item["maximum"], maximum)
                self.assertEqual(item["a_marks"], a)
                self.assertEqual(item["b_marks"], b)
                self.assertEqual(item["change"], b - a)

                self.assertAlmostEqual(
                    item["percentage_point_change"],
                    100 * (b - a) / maximum
                )

                self.assertEqual(item["a_target"], ta)
                self.assertEqual(item["b_target"], tb)
                self.assertEqual(item["target_change"], tb - ta)

                self.assertEqual(item["a_gap"], a - ta)
                self.assertEqual(item["b_gap"], b - tb)

                self.assertEqual(
                    item["gap_change"],
                    (b - tb) - (a - ta)
                )

                self.assertAlmostEqual(
                    item["a_attainment_percent"],
                    100 * a / ta
                )

                self.assertAlmostEqual(
                    item["b_attainment_percent"],
                    100 * b / tb
                )

                self.assertAlmostEqual(
                    item["attainment_point_change"],
                    100 * b / tb - 100 * a / ta
                )

    def test_profile_comparison_general_fallback(self):
        rows = self.combined_goal_fixture()
        profiles = self.combined_goal_profiles()

        result = self.compare_profile_mocks(
            [rows[0], rows[1]],
            profiles
        )

        self.assertEqual(
            result["a_goals"]["goal_scope"], "Easy"
        )

        self.assertEqual(
            result["b_goals"]["goal_scope"], "General"
        )

        self.assertEqual(
            result["overall_goal"]["b_target"], 115
        )

        self.assertEqual(
            result["overall_goal"]["b_gap"], -5
        )

        self.assertEqual(
            result["sections"]["QA"]["b_target"], 30
        )

        self.assertEqual(
            result["sections"]["QA"]["b_gap"], -3
        )

        profiles["Medium"] = dict(
            self.make_goals((44, 8, 27, 31)),
            goal_scope="Medium"
        )

        specific = self.compare_profile_mocks(
            [rows[0], rows[1]],
            profiles
        )

        self.assertEqual(
            specific["b_goals"]["goal_scope"], "Medium"
        )

        self.assertEqual(
            specific["overall_goal"]["b_target"], 110
        )

        self.assertEqual(
            specific["overall_goal"]["b_attainment_percent"], 100
        )

        self.assertEqual(
            specific["total_change"],
            result["total_change"]
        )

    def test_profile_comparison_missing_goals(self):
        rows = self.combined_goal_fixture()
        profiles = self.combined_goal_profiles()

        del profiles["General"]

        result = self.compare_profile_mocks(
            [rows[0], rows[1]],
            profiles
        )

        self.assertEqual(
            result["a_goals"]["goal_scope"], "Easy"
        )

        self.assertIsNone(result["b_goals"])
        self.assertEqual(result["total_change"], -18)

        for item in (
            result["overall_goal"],
            *result["sections"].values()
        ):
            self.assertIsNotNone(item["a_target"])
            self.assertIsNotNone(item["a_gap"])
            self.assertIsNotNone(item["a_attainment_percent"])

            for field in (
                "b_target",
                "b_gap",
                "b_attainment_percent",
                "target_change",
                "gap_change",
                "attainment_point_change"
            ):
                self.assertIsNone(item[field])

        unavailable = self.compare_profile_mocks(
            [rows[0], rows[1]],
            {}
        )

        self.assertIsNone(unavailable["a_goals"])
        self.assertIsNone(unavailable["b_goals"])
        self.assertEqual(unavailable["total_change"], -18)

        self.assertTrue(
            all(
                value is None
                for value in unavailable["overall_goal"].values()
            )
        )

    def test_profile_comparison_zero_total_targets(self):
        rows = self.combined_goal_fixture()
        profiles = self.combined_goal_profiles()

        profiles["Easy"] = dict(
            profiles["Easy"],
            lr_target=0,
            ar_target=0,
            qa_target=0,
            varc_target=0
        )

        result = self.compare_profile_mocks(
            [rows[0], rows[4]],
            profiles
        )

        overall = result["overall_goal"]

        self.assertEqual(
            result["a_goals"]["goal_scope"], "Easy"
        )

        self.assertEqual(overall["a_target"], 0)
        self.assertEqual(overall["a_gap"], 128)
        self.assertIsNone(overall["a_attainment_percent"])

        self.assertEqual(overall["b_target"], 100)
        self.assertEqual(overall["target_change"], 100)
        self.assertEqual(overall["gap_change"], -123)

        self.assertIsNone(
            overall["attainment_point_change"]
        )

        for section in result["sections"].values():

            self.assertEqual(section["a_target"], 0)

            self.assertEqual(
                section["a_gap"],
                section["a_marks"]
            )

            self.assertIsNone(
                section["a_attainment_percent"]
            )

            self.assertIsNone(
                section["attainment_point_change"]
            )

        zero = {
            "General": dict(
                self.make_goals((0, 0, 0, 0)),
                goal_scope="General"
            )
        }

        both = self.compare_profile_mocks(
            [rows[0], rows[4]],
            zero
        )

        self.assertEqual(
            both["overall_goal"]["target_change"], 0
        )

        self.assertEqual(
            both["overall_goal"]["gap_change"], -23
        )

        self.assertIsNone(
            both["overall_goal"]["attainment_point_change"]
        )

    def test_profile_comparison_partial_zero_sections(self):
        rows = self.combined_goal_fixture()
        profiles = self.combined_goal_profiles()

        profiles["Hard"] = dict(
            profiles["Hard"],
            qa_target=0
        )

        result = self.compare_profile_mocks(
            [rows[0], rows[4]],
            profiles
        )

        qa = result["sections"]["QA"]
        lr = result["sections"]["LR"]

        self.assertEqual(qa["a_target"], 35)
        self.assertEqual(qa["b_target"], 0)
        self.assertEqual(qa["b_gap"], 27)
        self.assertEqual(qa["gap_change"], 28)

        self.assertIsNone(qa["b_attainment_percent"])
        self.assertIsNone(qa["attainment_point_change"])

        self.assertAlmostEqual(
            lr["attainment_point_change"],
            105 - 100 * 50 / 55
        )

        self.assertEqual(
            result["overall_goal"]["b_target"], 74
        )

        self.assertAlmostEqual(
            result["overall_goal"]["b_attainment_percent"],
            100 * 105 / 74
        )

    def test_profile_comparison_chronological_date_and_id_order(self):
        profiles = self.combined_goal_profiles()

        first = self.make_mock(
            9, (0, 0, 0, 0),
            "2026-12-01", "Easy"
        )

        second = self.make_mock(
            2, (60, 10, 40, 40),
            "2026-12-02", "Hard"
        )

        result = self.compare_profile_mocks(
            [second, first],
            profiles
        )

        self.assertEqual(result["mock_a"]["id"], 9)
        self.assertEqual(result["mock_b"]["id"], 2)

        self.assertEqual(result["total_change"], 150)
        self.assertEqual(result["percentage_point_change"], 100)

        self.assertEqual(
            result["overall_goal"]["a_attainment_percent"], 0
        )

        self.assertEqual(
            result["overall_goal"]["b_attainment_percent"], 150
        )

        first["test_date"] = second["test_date"]

        result = self.compare_profile_mocks(
            [first, second],
            profiles
        )

        self.assertEqual(result["mock_a"]["id"], 2)
        self.assertEqual(result["mock_b"]["id"], 9)

        self.assertEqual(result["total_change"], -150)
        self.assertEqual(result["percentage_point_change"], -100)

        self.assertEqual(
            result["overall_goal"]["attainment_point_change"],
            -150
        )

    def test_profile_comparison_same_difficulty_and_legacy_compatibility(self):
        rows = [
            self.make_mock(1, (45, 8, 30, 32)),
            self.make_mock(2, (45, 8, 31, 32))
        ]

        general = dict(
            self.make_goals(),
            goal_scope="General"
        )

        original = compare_mocks(
            rows,
            general,
            pattern=self.pattern
        )

        result = self.compare_profile_mocks(
            rows,
            {"General": general}
        )

        for field in (
            "mock_a",
            "mock_b",
            "max_total",
            "total_change",
            "percentage_point_change"
        ):
            self.assertEqual(
                result[field],
                original[field]
            )

        overall = result["overall_goal"]

        self.assertEqual(
            overall["a_target"],
            original["goal_total"]
        )

        self.assertEqual(
            overall["b_target"],
            original["goal_total"]
        )

        self.assertEqual(
            overall["a_gap"],
            original["a_goal_gap"]
        )

        self.assertEqual(
            overall["b_gap"],
            original["b_goal_gap"]
        )

        self.assertEqual(overall["target_change"], 0)

        self.assertEqual(
            overall["gap_change"],
            result["total_change"]
        )

        for section, item in result["sections"].items():

            legacy = original["sections"][section]

            for field in (
                "maximum",
                "a_marks",
                "b_marks",
                "change",
                "a_gap",
                "b_gap"
            ):
                self.assertEqual(
                    item[field],
                    legacy[field]
                )

            self.assertEqual(
                item["a_target"],
                legacy["target"]
            )

            self.assertEqual(
                item["b_target"],
                legacy["target"]
            )

        same = dict(
            general,
            goal_scope="Medium"
        )

        specific = self.compare_profile_mocks(
            rows,
            {"Medium": same}
        )

        self.assertEqual(
            specific["overall_goal"],
            overall
        )

        self.assertEqual(
            specific["sections"],
            result["sections"]
        )

    def test_profile_comparison_identical_zero_scores(self):
        rows = [
            self.make_mock(
                1, (0, 0, 0, 0),
                difficulty="Hard"
            ),
            self.make_mock(
                2, (0, 0, 0, 0),
                difficulty="Hard"
            )
        ]

        result = self.compare_profile_mocks(
            rows,
            self.combined_goal_profiles()
        )

        self.assertEqual(result["total_change"], 0)
        self.assertEqual(result["percentage_point_change"], 0)

        for item in (
            result["overall_goal"],
            *result["sections"].values()
        ):
            self.assertEqual(item["a_attainment_percent"], 0)
            self.assertEqual(item["b_attainment_percent"], 0)
            self.assertEqual(item["attainment_point_change"], 0)
            self.assertEqual(item["gap_change"], 0)

    def test_profile_comparison_invalid_records_and_profiles(self):
        rows = self.combined_goal_fixture()

        valid = [rows[0], rows[4]]
        profiles = self.combined_goal_profiles()

        for mocks, goals in (
            ([], profiles),
            ([rows[0]], profiles),
            (rows, profiles),
            ([rows[0], rows[0]], profiles),

            (
                [rows[0], dict(rows[4], qa_marks=41)],
                profiles
            ),
            (
                [rows[0], dict(rows[4], pattern_id="old-pattern")],
                profiles
            ),
            (
                [rows[0], dict(rows[4], difficulty="Extreme")],
                profiles
            ),

            (valid, None),
            (valid, {"Extreme": None}),

            (
                valid,
                {"Hard": dict(profiles["Easy"])}
            ),
            (
                valid,
                {
                    "Easy": dict(
                        profiles["Easy"],
                        lr_target=61
                    )
                }
            )
        ):
            with self.subTest(
                mocks=mocks,
                profiles=goals
            ):
                with self.assertRaises(ValueError):
                    self.compare_profile_mocks(
                        mocks,
                        goals
                    )

    def test_profile_comparison_recalculates_without_mutation(self):
        fixture = self.combined_goal_fixture()

        rows = [fixture[0], fixture[4]]
        profiles = self.combined_goal_profiles()

        before_rows = deepcopy(rows)
        before_profiles = deepcopy(profiles)

        first = self.compare_profile_mocks(
            rows,
            profiles
        )

        self.assertEqual(rows, before_rows)
        self.assertEqual(profiles, before_profiles)

        profiles["Hard"] = dict(
            profiles["Hard"],
            id=2,
            lr_target=42
        )

        second = self.compare_profile_mocks(
            rows,
            profiles
        )

        self.assertEqual(
            first["overall_goal"]["b_target"], 100
        )

        self.assertEqual(
            second["overall_goal"]["b_target"], 102
        )

        self.assertEqual(first["b_goals"]["id"], 1)
        self.assertEqual(second["b_goals"]["id"], 2)

        self.assertEqual(
            first["total_change"],
            second["total_change"]
        )

        self.assertEqual(
            first["sections"]["QA"],
            second["sections"]["QA"]
        )

        second["b_goals"]["lr_target"] = 0
        second["mock_b"]["lr_marks"] = 0

        self.assertEqual(
            profiles["Hard"]["lr_target"], 42
        )

        self.assertEqual(rows, before_rows)