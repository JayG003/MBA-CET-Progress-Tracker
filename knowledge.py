import json
import re

from datetime import date
from pathlib import Path
from types import MappingProxyType
from collections.abc import Mapping


KNOWLEDGE_DATASETS = (
    "exam_pattern",
    "syllabus",
    "analysis_rules",
    "difficulty_benchmarks",
    "historical_exam_analysis",
    "institute_information",
    "score_percentile_data",
    "preparation_strategies",
    "sources"
)

RECORD_FIELDS = {
    "id",
    "exam_year",
    "value",
    "source_ids",
    "verification_status",
    "confidence",
    "limitations",
    "last_verified"
}

VALID_STATUSES = {
    "official",
    "reported",
    "proposed",
    "unavailable",
    "vendor_claim",
    "recommendation",
    "publisher_estimate",
    "authored",
    "source_reviewed",
    "study_extension"
}

VALID_CONFIDENCE = {
    "high",
    "medium",
    "low",
    "unknown"
}


class KnowledgeValidationError(ValueError):
    pass


def _read_json(path):
    try:
        with path.open(encoding="utf-8") as file:
            return json.load(file)

    except (OSError, UnicodeError, json.JSONDecodeError) as error:

        raise KnowledgeValidationError(
            f"{path.name}: cannot load JSON ({error})"
        ) from error


def _parse_iso_date(value, location):
    if not isinstance(value, str):
        raise KnowledgeValidationError(
            f"{location}: expected an ISO date."
        )

    try:
        result = date.fromisoformat(value)

    except ValueError:
        raise KnowledgeValidationError(
            f"{location}: invalid calendar date."
        ) from None

    if result.isoformat() != value:
        raise KnowledgeValidationError(
            f"{location}: expected YYYY-MM-DD."
        )

    return result


def _validate_document(data, filename):
    if not isinstance(data, dict):
        raise KnowledgeValidationError(
            f"{filename}: expected a JSON object."
        )

    version = data.get("schema_version")

    if type(version) is not int or version != 1:
        raise KnowledgeValidationError(
            f"{filename}: unsupported schema version."
        )

    cutoff = _parse_iso_date(
        data.get("cutoff"),
        f"{filename} cutoff"
    )

    records = data.get("records")

    if not isinstance(records, list) or not records:
        raise KnowledgeValidationError(
            f"{filename}: records must be a non-empty list."
        )

    return cutoff


def _valid_exam_year(year):
    if year is None:
        return True

    if type(year) is int:
        return 1 <= year <= 9999

    if isinstance(year, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{4}", year
    ):
        start, end = map(int, year.split("-"))

        return 1 <= start <= end

    return False


def _validate_record(record, filename, cutoff):
    if not isinstance(record, dict):
        raise KnowledgeValidationError(
            f"{filename}: each record must be an object."
        )

    missing = RECORD_FIELDS - record.keys()

    if missing:
        raise KnowledgeValidationError(
            f"{filename}: missing fields {sorted(missing)}."
        )

    record_id = record["id"]

    if (
        not isinstance(record_id, str)
        or not record_id.strip()
        or record_id != record_id.strip()
    ):
        raise KnowledgeValidationError(
            f"{filename}: invalid record ID."
        )

    location = f"{filename} [{record_id}]"

    if not _valid_exam_year(record["exam_year"]):
        raise KnowledgeValidationError(
            f"{location}: invalid exam year."
        )

    source_ids = record["source_ids"]

    if (
        not isinstance(source_ids, list)
        or not source_ids
        or any(
            not isinstance(source_id, str)
            or not source_id.strip()
            for source_id in source_ids
        )
    ):
        raise KnowledgeValidationError(
            f"{location}: invalid source references."
        )

    status = record["verification_status"]

    if (
        not isinstance(status, str)
        or status not in VALID_STATUSES
    ):
        raise KnowledgeValidationError(
            f"{location}: invalid verification status."
        )

    confidence = record["confidence"]

    if (
        not isinstance(confidence, str)
        or confidence not in VALID_CONFIDENCE
    ):
        raise KnowledgeValidationError(
            f"{location}: invalid confidence level."
        )

    limitations = record["limitations"]

    if (
        not isinstance(limitations, str)
        or not limitations.strip()
    ):
        raise KnowledgeValidationError(
            f"{location}: limitations must be non-blank text."
        )

    last_verified = _parse_iso_date(
        record["last_verified"],
        f"{location} last_verified"
    )

    if last_verified > cutoff:
        raise KnowledgeValidationError(
            f"{location}: verification date is after cutoff."
        )


def _freeze(value):
    if isinstance(value, dict):
        return MappingProxyType({
            key: _freeze(item)
            for key, item in value.items()
        })

    if isinstance(value, list):
        return tuple(
            _freeze(item) for item in value
        )

    return value


def load_knowledge(knowledge_dir):
    knowledge_dir = Path(knowledge_dir)

    knowledge = {}
    record_ids = set()
    expected_cutoff = None

    for dataset in KNOWLEDGE_DATASETS:
        filename = f"{dataset}.json"

        data = _read_json(
            knowledge_dir / filename
        )

        cutoff = _validate_document(
            data,
            filename
        )

        if expected_cutoff is None:
            expected_cutoff = cutoff

        elif cutoff != expected_cutoff:
            raise KnowledgeValidationError(
                f"{filename}: inconsistent research cutoff."
            )

        for record in data["records"]:

            _validate_record(
                record,
                filename,
                cutoff
            )

            record_id = record["id"]

            if record_id in record_ids:
                raise KnowledgeValidationError(
                    f"{filename}: duplicate record ID {record_id}."
                )

            record_ids.add(record_id)

        knowledge[dataset] = data

    source_ids = {
        record["id"]
        for record in knowledge["sources"]["records"]
    }

    for dataset, data in knowledge.items():
        for record in data["records"]:

            unknown = (
                set(record["source_ids"]) - source_ids
            )

            if unknown:
                raise KnowledgeValidationError(
                    f"{dataset}.json [{record['id']}]: "
                    f"unknown source references {sorted(unknown)}."
                )
        get_active_pattern(knowledge)
        get_analysis_defaults(knowledge)
        _validate_difficulty_benchmarks(knowledge)
        _validate_percentile_data(knowledge)
        get_section_strategies(knowledge)
    return _freeze(knowledge)

def _get_record(knowledge, dataset, record_id):
    for record in knowledge[dataset]["records"]:
        if record["id"] == record_id:
            return record

    raise KnowledgeValidationError(
        f"{dataset}.json: missing record {record_id}."
    )


def get_active_pattern(knowledge):
    pattern = _get_record(
        knowledge, "exam_pattern", "pattern2027"
    )

    if (
        pattern["exam_year"] != 2027
        or pattern["verification_status"] != "official"
    ):
        raise KnowledgeValidationError(
            "pattern2027: expected an official 2027 pattern."
        )

    value = pattern["value"]

    if not isinstance(value, Mapping):
        raise KnowledgeValidationError(
            "pattern2027: expected a pattern object."
        )

    expected_fields = {
        "questions": 150,
        "marks": 150,
        "minutes": 120,
        "correct": 1,
        "wrong": 0,
        "options": 5
    }

    for field, expected in expected_fields.items():
        actual = value.get(field)

        if type(actual) is not int or actual != expected:
            raise KnowledgeValidationError(
                f"pattern2027: {field} must be {expected}."
            )

    expected_maxima = {
        "LR": 60,
        "AR": 10,
        "QA": 40,
        "VARC": 40
    }

    maxima = value.get("questions_and_max_marks")

    if (
        not isinstance(maxima, Mapping)
        or set(maxima) != set(expected_maxima)
    ):
        raise KnowledgeValidationError(
            "pattern2027: invalid sections."
        )

    for section, expected in expected_maxima.items():
        actual = maxima[section]

        if type(actual) is not int or actual != expected:
            raise KnowledgeValidationError(
                f"pattern2027: {section} maximum must be {expected}."
            )

    if (
        value.get("language") != "English"
        or value.get("mode") != "online MCQ"
    ):
        raise KnowledgeValidationError(
            "pattern2027: invalid language or examination mode."
        )

    return pattern

def get_analysis_defaults(knowledge):
    record = _get_record(
        knowledge, "analysis_rules", "defaults"
    )

    value = record["value"]

    if (
        record["verification_status"] != "proposed"
        or not isinstance(value, Mapping)
    ):
        raise KnowledgeValidationError(
            "analysis_rules.json: invalid defaults record."
        )

    expected_fields = {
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
    }

    for field, expected in expected_fields.items():
        actual = value.get(field)

        if isinstance(expected, tuple):
            valid = (
                isinstance(actual, (list, tuple))
                and tuple(actual) == expected
            )
        else:
            valid = (
                type(actual) is type(expected)
                and actual == expected
            )

        if not valid:
            raise KnowledgeValidationError(
                f"analysis_rules.json: "
                f"{field} must be {expected!r}."
            )

    return value

def _validate_difficulty_benchmarks(knowledge):
    dataset = "difficulty_benchmarks"

    for label in ("Easy", "Medium", "Hard"):
        record = _get_record(
            knowledge, dataset, "difficulty" + label
        )

        value = record["value"]

        if (
            record["verification_status"] != "unavailable"
            or not isinstance(value, Mapping)
            or value.get("label") != label
            or value.get("enabled") is not False
        ):
            raise KnowledgeValidationError(
                f"difficulty_benchmarks.json: "
                f"invalid {label} benchmark."
            )

        for field in (
            "mark_bonus",
            "reference_mean",
            "reference_sd"
        ):
            if field not in value or value[field] is not None:
                raise KnowledgeValidationError(
                    f"difficulty_benchmarks.json: "
                    f"{label} {field} must be null."
                )

    future = _get_record(
        knowledge, dataset, "future"
    )["value"]

    if (
        not isinstance(future, Mapping)
        or future.get("allow_automatic_equating") is not False
    ):
        raise KnowledgeValidationError(
            "difficulty_benchmarks.json: automatic equating "
            "must remain disabled."
        )

def _validate_percentile_data(knowledge):
    dataset = "score_percentile_data"

    for year in range(2022, 2027):
        record_id = f"estimate{year}"

        record = _get_record(
            knowledge, dataset, record_id
        )

        value = record["value"]

        if (
            record["exam_year"] != year
            or record["verification_status"] != "publisher_estimate"
            or not isinstance(value, Mapping)
            or value.get("usable_for_prediction") is not False
        ):
            raise KnowledgeValidationError(
                f"score_percentile_data.json [{record_id}]: "
                "historical estimates must remain reference-only."
            )

    mapping = _get_record(
        knowledge, dataset, "mapping27"
    )

    if (
        mapping["exam_year"] != 2027
        or mapping["verification_status"] != "unavailable"
        or mapping["value"] is not None
    ):
        raise KnowledgeValidationError(
            "score_percentile_data.json: the 2027 mapping "
            "must remain unavailable."
        )

def get_section_strategies(knowledge):
    strategies = {}

    for section in ("LR", "AR", "QA", "VARC"):
        record = _get_record(
            knowledge,
            "preparation_strategies",
            section + "practice"
        )

        value = record["value"]

        if (
            record["exam_year"] != 2027
            or record["verification_status"] != "recommendation"
            or not isinstance(value, Mapping)
        ):
            raise KnowledgeValidationError(
                f"preparation_strategies.json: "
                f"invalid {section} strategy."
            )

        for field in ("pitfall", "practice"):
            text = value.get(field)

            if not isinstance(text, str) or not text.strip():
                raise KnowledgeValidationError(
                    f"preparation_strategies.json: "
                    f"{section} {field} must be non-blank text."
                )

        strategies[section] = record

    return MappingProxyType(strategies)