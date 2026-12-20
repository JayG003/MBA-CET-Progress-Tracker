import json
import shutil
import tempfile
import unittest

from pathlib import Path
from knowledge import (
    load_knowledge,
    KnowledgeValidationError,
    get_active_pattern,
    get_analysis_defaults,
    get_section_strategies
)

class TestKnowledge(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        project_root = Path(__file__).resolve().parent.parent

        self.knowledge_dir = (
            Path(self.temp_dir.name) / "knowledge_base"
        )

        shutil.copytree(
            project_root / "knowledge_base",
            self.knowledge_dir
        )


    def read_json(self, filename):
        path = self.knowledge_dir / filename

        with path.open(encoding="utf-8") as file:
            return json.load(file)


    def write_json(self, filename, data):
        path = self.knowledge_dir / filename

        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )


    def test_load_valid_knowledge(self):
        knowledge = load_knowledge(
            self.knowledge_dir
        )

        expected_datasets = {
            "exam_pattern",
            "syllabus",
            "analysis_rules",
            "difficulty_benchmarks",
            "historical_exam_analysis",
            "institute_information",
            "score_percentile_data",
            "preparation_strategies",
            "sources"
        }

        self.assertEqual(
            set(knowledge),
            expected_datasets
        )

        total_records = sum(
            len(dataset["records"])
            for dataset in knowledge.values()
        )

        self.assertEqual(total_records, 128)


    def test_missing_knowledge_file(self):
        path = self.knowledge_dir / "exam_pattern.json"
        path.unlink()

        with self.assertRaises(KnowledgeValidationError):
            load_knowledge(self.knowledge_dir)


    def test_invalid_json(self):
        path = self.knowledge_dir / "exam_pattern.json"

        path.write_text(
            "{invalid JSON",
            encoding="utf-8"
        )

        with self.assertRaises(KnowledgeValidationError):
            load_knowledge(self.knowledge_dir)


    def test_invalid_utf8(self):
        path = self.knowledge_dir / "exam_pattern.json"

        path.write_bytes(b"\xff")

        with self.assertRaises(KnowledgeValidationError):
            load_knowledge(self.knowledge_dir)


    def test_unsupported_schema_version(self):
        filename = "exam_pattern.json"
        data = self.read_json(filename)

        for version in (2, True, "1"):
            with self.subTest(version=version):
                data["schema_version"] = version

                self.write_json(filename, data)

                with self.assertRaises(KnowledgeValidationError):
                    load_knowledge(self.knowledge_dir)


    def test_invalid_or_inconsistent_cutoff(self):
        filename = "analysis_rules.json"
        data = self.read_json(filename)

        for cutoff in (
            "2026-02-30",
            "2026-12-19"
        ):
            with self.subTest(cutoff=cutoff):
                data["cutoff"] = cutoff

                self.write_json(filename, data)

                with self.assertRaises(KnowledgeValidationError):
                    load_knowledge(self.knowledge_dir)


    def test_invalid_records_structure(self):
        filename = "syllabus.json"
        data = self.read_json(filename)

        invalid_records = [
            "invalid",
            {},
            [],
            [None]
        ]

        for records in invalid_records:
            with self.subTest(records=records):
                data["records"] = records

                self.write_json(filename, data)

                with self.assertRaises(KnowledgeValidationError):
                    load_knowledge(self.knowledge_dir)


    def test_missing_required_record_field(self):
        filename = "exam_pattern.json"
        data = self.read_json(filename)

        del data["records"][0]["limitations"]

        self.write_json(filename, data)

        with self.assertRaises(KnowledgeValidationError):
            load_knowledge(self.knowledge_dir)


    def test_invalid_record_metadata(self):
        filename = "exam_pattern.json"
        original = self.read_json(filename)

        invalid_cases = [
            ("id", ""),
            ("source_ids", "P"),
            ("source_ids", []),
            ("verification_status", "invented"),
            ("confidence", "certain"),
            ("last_verified", "2026-02-30"),
            ("last_verified", "2026-12-21"),
            ("limitations", ""),
            ("exam_year", True)
        ]

        for field, value in invalid_cases:
            with self.subTest(field=field, value=value):
                self.write_json(filename, original)

                data = self.read_json(filename)
                data["records"][0][field] = value

                self.write_json(filename, data)

                with self.assertRaises(KnowledgeValidationError):
                    load_knowledge(self.knowledge_dir)


    def test_duplicate_record_id(self):
        filename = "preparation_strategies.json"
        data = self.read_json(filename)

        data["records"][0]["id"] = "pattern2027"

        self.write_json(filename, data)

        with self.assertRaises(KnowledgeValidationError):
            load_knowledge(self.knowledge_dir)


    def test_unknown_source_reference(self):
        filename = "exam_pattern.json"
        data = self.read_json(filename)

        data["records"][0]["source_ids"] = [
            "unknown_source"
        ]

        self.write_json(filename, data)

        with self.assertRaises(KnowledgeValidationError):
            load_knowledge(self.knowledge_dir)


    def test_knowledge_is_read_only(self):
        knowledge = load_knowledge(
            self.knowledge_dir
        )

        with self.assertRaises(TypeError):
            knowledge["exam_pattern"] = {}

        with self.assertRaises(TypeError):
            knowledge["exam_pattern"]["schema_version"] = 2

        with self.assertRaises(TypeError):
            knowledge["exam_pattern"]["records"][0]["value"]["marks"] = 999

    def change_record_fields(
        self,
        filename,
        record_id,
        **changes
    ):
        data = self.read_json(filename)

        record = next(
            record
            for record in data["records"]
            if record["id"] == record_id
        )

        record.update(changes)

        self.write_json(filename, data)

    def test_active_pattern_values(self):
        knowledge = load_knowledge(
            self.knowledge_dir
        )

        pattern = get_active_pattern(knowledge)
        value = pattern["value"]

        self.assertEqual(pattern["id"], "pattern2027")
        self.assertEqual(pattern["exam_year"], 2027)
        self.assertEqual(
            pattern["verification_status"],
            "official"
        )

        self.assertEqual(value["questions"], 150)
        self.assertEqual(value["marks"], 150)
        self.assertEqual(value["minutes"], 120)
        self.assertEqual(value["correct"], 1)
        self.assertEqual(value["wrong"], 0)
        self.assertEqual(value["options"], 5)

        self.assertEqual(
            value["questions_and_max_marks"],
            {
                "LR": 60,
                "AR": 10,
                "QA": 40,
                "VARC": 40
            }
        )


    def test_historical_patterns_are_reference_only(self):
        filename = "exam_pattern.json"
        data = self.read_json(filename)

        data["records"].reverse()

        self.write_json(filename, data)

        knowledge = load_knowledge(
            self.knowledge_dir
        )

        pattern = get_active_pattern(knowledge)

        self.assertEqual(
            pattern["id"],
            "pattern2027"
        )

        record_ids = {
            record["id"]
            for record
            in knowledge["exam_pattern"]["records"]
        }

        self.assertIn("pattern2025", record_ids)
        self.assertIn("pattern2026", record_ids)


    def test_missing_active_pattern(self):
        filename = "exam_pattern.json"
        data = self.read_json(filename)

        data["records"] = [
            record
            for record in data["records"]
            if record["id"] != "pattern2027"
        ]

        self.write_json(filename, data)

        with self.assertRaises(KnowledgeValidationError):
            load_knowledge(self.knowledge_dir)


    def test_invalid_active_pattern_metadata(self):
        filename = "exam_pattern.json"
        original = self.read_json(filename)

        invalid_cases = [
            ("exam_year", 2026),
            ("verification_status", "reported")
        ]

        for field, value in invalid_cases:
            with self.subTest(field=field, value=value):

                self.write_json(filename, original)

                self.change_record_fields(
                    filename,
                    "pattern2027",
                    **{field: value}
                )

                with self.assertRaises(KnowledgeValidationError):
                    load_knowledge(self.knowledge_dir)


    def test_invalid_section_maxima(self):
        filename = "exam_pattern.json"
        original = self.read_json(filename)

        pattern = next(
            record
            for record in original["records"]
            if record["id"] == "pattern2027"
        )

        original_value = pattern["value"]

        invalid_maxima = [
            {"LR": 60, "AR": 10, "QA": 40},
            {"LR": 59, "AR": 11, "QA": 40, "VARC": 40},
            {"LR": 61, "AR": 10, "QA": 40, "VARC": 40},
            {"LR": 60.0, "AR": 10, "QA": 40, "VARC": 40},
            {"LR": 60, "AR": True, "QA": 40, "VARC": 40},
            {"LR": 60, "AR": 0, "QA": 40, "VARC": 40},
            {"LR": 60, "AR": -1, "QA": 40, "VARC": 40}
        ]

        for maxima in invalid_maxima:
            with self.subTest(maxima=maxima):

                value = {
                    **original_value,
                    "questions_and_max_marks": maxima
                }

                self.change_record_fields(
                    filename,
                    "pattern2027",
                    value=value
                )

                with self.assertRaises(KnowledgeValidationError):
                    load_knowledge(self.knowledge_dir)


    def test_invalid_examination_parameters(self):
        filename = "exam_pattern.json"
        original = self.read_json(filename)

        pattern = next(
            record
            for record in original["records"]
            if record["id"] == "pattern2027"
        )

        original_value = pattern["value"]

        invalid_cases = [
            ("questions", 200),
            ("marks", 200),
            ("marks", 150.0),
            ("minutes", 150),
            ("correct", 2),
            ("wrong", -1),
            ("wrong", False),
            ("options", 4),
            ("language", ""),
            ("mode", "offline")
        ]

        for field, invalid_value in invalid_cases:
            with self.subTest(field=field, value=invalid_value):

                value = {
                    **original_value,
                    field: invalid_value
                }

                self.change_record_fields(
                    filename,
                    "pattern2027",
                    value=value
                )

                with self.assertRaises(KnowledgeValidationError):
                    load_knowledge(self.knowledge_dir)


    def test_incomplete_active_pattern(self):
        filename = "exam_pattern.json"
        data = self.read_json(filename)

        pattern = next(
            record
            for record in data["records"]
            if record["id"] == "pattern2027"
        )

        incomplete = dict(pattern["value"])

        del incomplete["questions_and_max_marks"]

        invalid_values = [
            None,
            "invalid",
            [],
            incomplete
        ]

        for value in invalid_values:
            with self.subTest(value=value):

                self.change_record_fields(
                    filename,
                    "pattern2027",
                    value=value
                )

                with self.assertRaises(KnowledgeValidationError):
                    load_knowledge(self.knowledge_dir)


    def test_active_pattern_is_read_only(self):
        knowledge = load_knowledge(
            self.knowledge_dir
        )

        pattern = get_active_pattern(knowledge)

        with self.assertRaises(TypeError):
            pattern["value"]["questions_and_max_marks"]["LR"] = 100

    def test_analysis_defaults(self):
        defaults = get_analysis_defaults(
            load_knowledge(self.knowledge_dir)
        )

        self.assertEqual(dict(defaults), {
            "window": 5,
            "order": ("test_date", "entry_id"),
            "group": "pattern_id",
            "include_all_difficulties": True,
            "include_all_providers": True,
            "require_complete": True,
            "bonus_enabled": False,
            "percentile_prediction": False,
            "matched_block": 12,
            "min_per_cell": 3,
            "default_match": ("difficulty",),
            "weights": "pooled shared counts",
            "min_coverage_each": 0.75
        })

    def test_analysis_defaults_are_read_only(self):
        defaults = get_analysis_defaults(
            load_knowledge(self.knowledge_dir)
        )

        with self.assertRaises(TypeError):
            defaults["window"] = 10

    def test_missing_analysis_defaults(self):
        self.change_record_fields(
            "analysis_rules.json",
            "defaults",
            id="missing_defaults"
        )

        with self.assertRaises(KnowledgeValidationError):
            load_knowledge(self.knowledge_dir)

    def test_invalid_analysis_defaults(self):
        filename = "analysis_rules.json"
        data = self.read_json(filename)

        value = next(
            r["value"] for r in data["records"]
            if r["id"] == "defaults"
        )

        invalid_cases = [
            ("window", 0),
            ("window", 5.0),
            ("order", ["entry_id", "test_date"]),
            ("group", "institute_id"),
            ("include_all_difficulties", False),
            ("include_all_providers", False),
            ("require_complete", False),
            ("bonus_enabled", True),
            ("bonus_enabled", 0),
            ("percentile_prediction", True),
            ("matched_block", 10),
            ("min_per_cell", 2),
            ("default_match", ["difficulty", "provider"]),
            ("weights", "equal"),
            ("min_coverage_each", 0.5)
        ]

        for field, invalid in invalid_cases:
            with self.subTest(field=field, invalid=invalid):
                self.change_record_fields(
                    filename,
                    "defaults",
                    value=dict(value, **{field: invalid})
                )

                with self.assertRaises(KnowledgeValidationError):
                    load_knowledge(self.knowledge_dir)

        incomplete = dict(value)
        del incomplete["window"]

        for invalid in (None, [], incomplete):
            with self.subTest(invalid=invalid):
                self.change_record_fields(
                    filename,
                    "defaults",
                    value=invalid
                )

                with self.assertRaises(KnowledgeValidationError):
                    load_knowledge(self.knowledge_dir)

    def test_disabled_difficulty_benchmarks(self):
        knowledge = load_knowledge(self.knowledge_dir)

        records = {
            r["id"]: r["value"]
            for r in knowledge["difficulty_benchmarks"]["records"]
        }

        for label in ("Easy", "Medium", "Hard"):
            value = records["difficulty" + label]

            self.assertIs(value["enabled"], False)

            for field in (
                "mark_bonus",
                "reference_mean",
                "reference_sd"
            ):
                self.assertIsNone(value[field])

    def test_invalid_difficulty_benchmarks(self):
        filename = "difficulty_benchmarks.json"
        original = self.read_json(filename)

        for label in ("Easy", "Medium", "Hard"):
            record_id = "difficulty" + label

            value = next(
                r["value"] for r in original["records"]
                if r["id"] == record_id
            )

            invalid_cases = (
                {"enabled": True},
                {"enabled": 0},
                {"mark_bonus": 5},
                {"reference_mean": 80},
                {"reference_sd": 10},
                {"label": "Unknown"}
            )

            for changes in invalid_cases:
                with self.subTest(label=label, changes=changes):
                    self.write_json(filename, original)

                    self.change_record_fields(
                        filename,
                        record_id,
                        value=dict(value, **changes)
                    )

                    with self.assertRaises(KnowledgeValidationError):
                        load_knowledge(self.knowledge_dir)

            self.write_json(filename, original)

            self.change_record_fields(
                filename,
                record_id,
                id="missing_benchmark"
            )

            with self.assertRaises(KnowledgeValidationError):
                load_knowledge(self.knowledge_dir)

    def test_automatic_equating_is_disabled(self):
        filename = "difficulty_benchmarks.json"
        data = self.read_json(filename)

        value = next(
            r["value"] for r in data["records"]
            if r["id"] == "future"
        )

        self.assertIs(
            value["allow_automatic_equating"],
            False
        )

        for invalid in (True, 0):
            with self.subTest(invalid=invalid):
                self.change_record_fields(
                    filename,
                    "future",
                    value=dict(
                        value,
                        allow_automatic_equating=invalid
                    )
                )

                with self.assertRaises(KnowledgeValidationError):
                    load_knowledge(self.knowledge_dir)
    def test_percentile_prediction_is_disabled(self):
        knowledge = load_knowledge(self.knowledge_dir)

        records = {
            r["id"]: r
            for r in knowledge["score_percentile_data"]["records"]
        }

        for year in range(2022, 2027):
            self.assertIs(
                records[f"estimate{year}"]["value"][
                    "usable_for_prediction"
                ],
                False
            )

        self.assertIsNone(records["mapping27"]["value"])

        self.assertEqual(
            records["mapping27"]["verification_status"],
            "unavailable"
        )

    def test_reject_enabled_percentile_prediction(self):
        filename = "score_percentile_data.json"
        original = self.read_json(filename)

        for year in range(2022, 2027):
            record_id = f"estimate{year}"

            value = next(
                r["value"] for r in original["records"]
                if r["id"] == record_id
            )

            self.write_json(filename, original)

            self.change_record_fields(
                filename,
                record_id,
                value=dict(
                    value,
                    usable_for_prediction=True
                )
            )

            with self.assertRaises(KnowledgeValidationError):
                load_knowledge(self.knowledge_dir)

        self.write_json(filename, original)

        self.change_record_fields(
            filename,
            "mapping27",
            value={"predicted_percentile": 99}
        )

        with self.assertRaises(KnowledgeValidationError):
            load_knowledge(self.knowledge_dir)

    def test_section_strategies(self):
        knowledge = load_knowledge(self.knowledge_dir)
        strategies = get_section_strategies(knowledge)

        self.assertEqual(
            set(strategies),
            {"LR", "AR", "QA", "VARC"}
        )

        for section, record in strategies.items():
            self.assertEqual(
                record["id"],
                section + "practice"
            )

            self.assertEqual(
                record["verification_status"],
                "recommendation"
            )

            self.assertEqual(record["exam_year"], 2027)

            self.assertTrue(
                record["value"]["pitfall"].strip()
            )

            self.assertTrue(
                record["value"]["practice"].strip()
            )

    def test_invalid_section_strategies(self):
        filename = "preparation_strategies.json"
        original = self.read_json(filename)

        for section in ("LR", "AR", "QA", "VARC"):
            record_id = section + "practice"

            value = next(
                r["value"] for r in original["records"]
                if r["id"] == record_id
            )

            invalid_cases = [
                {"id": "missing_strategy"},
                {"exam_year": 2026},
                {"verification_status": "official"},
                {"value": None},
                {"value": dict(value, pitfall="")},
                {"value": dict(value, practice=123)},
                {"value": {"practice": value["practice"]}}
            ]

            for changes in invalid_cases:
                with self.subTest(
                    section=section,
                    changes=changes
                ):
                    self.write_json(filename, original)

                    self.change_record_fields(
                        filename,
                        record_id,
                        **changes
                    )

                    with self.assertRaises(KnowledgeValidationError):
                        load_knowledge(self.knowledge_dir)

    def test_section_strategies_are_read_only(self):
        strategies = get_section_strategies(
            load_knowledge(self.knowledge_dir)
        )

        with self.assertRaises(TypeError):
            strategies["LR"] = {}

        with self.assertRaises(TypeError):
            strategies["LR"]["value"]["practice"] = "Changed"

if __name__ == "__main__":
    unittest.main()