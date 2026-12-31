from datetime import date
from statistics import mean, median, stdev
from fractions import Fraction
from collections.abc import Mapping

DIFFICULTIES = ("Easy", "Medium", "Hard")
SECTION_ORDER = ("LR", "AR", "QA", "VARC")

def _validate_test_date(value):
    if not isinstance(value, str):
        raise ValueError("test_date must be YYYY-MM-DD.")

    try:
        parsed = date.fromisoformat(value)

    except ValueError:
        raise ValueError(
            "test_date must be a valid calendar date."
        ) from None

    if parsed.isoformat() != value:
        raise ValueError(
            "test_date must be YYYY-MM-DD."
        )


def prepare_mocks(mocks, *, pattern):
    """Return validated, chronologically ordered copies of complete mocks."""

    if not isinstance(mocks, (list, tuple)):
        raise ValueError(
            "mocks must be a list or tuple of records."
        )

    pattern_id = pattern["id"]

    if pattern_id != "pattern2027":
        raise ValueError(
            "Analytics requires the active 2027 pattern."
        )

    pattern_value = pattern["value"]
    maximum_total = pattern_value["marks"]

    score_maxima = {
        f"{section.lower()}_marks": maximum
        for section, maximum in
        pattern_value["questions_and_max_marks"].items()
    }

    required_fields = {
        "id",
        "institute_id",
        "test_date",
        "difficulty",
        "pattern_id"
    } | set(score_maxima)

    prepared = []
    seen_ids = set()

    for record in mocks:
        if not hasattr(record, "keys"):
            raise ValueError(
                "Each mock must be a record."
            )

        try:
            row = dict(record)

        except (TypeError, ValueError):
            raise ValueError(
                "Each mock must be a valid record."
            ) from None

        missing = required_fields - row.keys()

        if missing:
            raise ValueError(
                f"Mock has missing fields: {sorted(missing)}."
            )

        mock_id = row["id"]

        if type(mock_id) is not int or mock_id < 1:
            raise ValueError(
                "Mock ID must be a positive integer."
            )

        if mock_id in seen_ids:
            raise ValueError(
                f"Duplicate mock ID: {mock_id}."
            )

        institute_id = row["institute_id"]

        if type(institute_id) is not int or institute_id < 1:
            raise ValueError(
                f"Mock {mock_id}: invalid institute ID."
            )

        _validate_test_date(row["test_date"])

        if row["difficulty"] not in DIFFICULTIES:
            raise ValueError(
                f"Mock {mock_id}: invalid difficulty."
            )

        if row["pattern_id"] != pattern_id:
            raise ValueError(
                f"Mock {mock_id}: incompatible pattern."
            )

        total = 0

        for field, maximum in score_maxima.items():
            marks = row[field]

            if type(marks) is not int or not 0 <= marks <= maximum:
                raise ValueError(
                    f"Mock {mock_id}: {field} must be an integer "
                    f"between 0 and {maximum}."
                )

            total += marks

        row["total"] = total

        row["score_percent"] = (
            100 * total / maximum_total
        )

        seen_ids.add(mock_id)
        prepared.append(row)

    prepared.sort(
        key=lambda row: (
            row["test_date"],
            row["id"]
        )
    )

    return prepared

def _date_range(rows):
    if not rows:
        return None

    return (
        rows[0]["test_date"],
        rows[-1]["test_date"]
    )


def overall_summary(mocks, *, pattern, defaults):
    """Summarize complete mocks using the approved analysis window."""

    rows = prepare_mocks(
        mocks,
        pattern=pattern
    )

    count = len(rows)
    window = defaults["window"]

    recent = rows[-window:]

    totals = [
        row["total"]
        for row in rows
    ]

    recent_totals = [
        row["total"]
        for row in recent
    ]

    best_score = max(totals) if totals else None
    worst_score = min(totals) if totals else None

    return {
        "count": count,

        "recent_count": len(recent),

        "maximum_marks": pattern["value"]["marks"],

        "recent_provisional": 0 < count < window,

        "latest": rows[-1] if rows else None,

        "recent_mean": (
            mean(recent_totals)
            if recent_totals else None
        ),

        "history_mean": (
            mean(totals)
            if totals else None
        ),

        "median": (
            median(totals)
            if count >= 3 else None
        ),

        "best": [
            row for row in rows
            if row["total"] == best_score
        ],

        "worst": [
            row for row in rows
            if row["total"] == worst_score
        ],

        "date_range": _date_range(rows),

        "recent_date_range": _date_range(recent)
    }

def _prepare_goals(goals, *, pattern):
    if goals is None:
        return None

    if not hasattr(goals, "keys"):
        raise ValueError(
            "Goals must be a record or None."
        )

    try:
        goal = dict(goals)

    except (TypeError, ValueError):
        raise ValueError(
            "Goals must be a valid record."
        ) from None

    if goal.get("pattern_id") != pattern["id"]:
        raise ValueError(
            "Goals use an incompatible examination pattern."
        )

    maxima = pattern["value"]["questions_and_max_marks"]

    for section, maximum in maxima.items():
        field = f"{section.lower()}_target"

        target = goal.get(field)

        if type(target) is not int or not 0 <= target <= maximum:
            raise ValueError(
                f"{field} must be an integer "
                f"between 0 and {maximum}."
            )

    return goal

def _validate_goal_profiles(goal_profiles):
    if not isinstance(goal_profiles, Mapping):
        raise ValueError("Goal profiles must be a mapping.")

    if any(
        scope not in ("General", *DIFFICULTIES)
        for scope in goal_profiles
    ):
        raise ValueError("Invalid goal profile scope.")

def resolve_applicable_goal(difficulty, goal_profiles, *, pattern):
    """Return a copy of the applicable current goal, or None."""

    if pattern["id"] != "pattern2027":
        raise ValueError(
            "Analytics requires the active 2027 pattern."
        )

    if not isinstance(difficulty, str) or difficulty not in DIFFICULTIES:
        raise ValueError("Invalid difficulty.")

    _validate_goal_profiles(goal_profiles)

    scope = difficulty
    goal = goal_profiles.get(scope)

    if goal is None:
        scope = "General"
        goal = goal_profiles.get(scope)

    prepared = _prepare_goals(
        goal,
        pattern=pattern
    )

    if prepared is not None and prepared.get("goal_scope") != scope:
        raise ValueError("Goal scope does not match its profile.")

    return prepared

def _target_metrics(marks, target):

    positive_target = (
        target is not None and target > 0
    )

    return {
        "signed_gap": (
            marks - target
            if target is not None else None
        ),

        "improvement_needed": (
            max(0, target - marks)
            if positive_target else None
        ),

        "attainment_percent": (
            100 * marks / target
            if positive_target else None
        ),

        "goal_hit": (
            marks >= target
            if positive_target else None
        )
    }


def evaluate_mock_goal(
    mock,
    goal_profiles,
    *,
    pattern
):
    """Evaluate one mock against its current applicable personal goal."""

    row = prepare_mocks(
        [mock],
        pattern=pattern
    )[0]

    goal = resolve_applicable_goal(
        row["difficulty"],
        goal_profiles,
        pattern=pattern
    )

    maxima = pattern["value"]["questions_and_max_marks"]

    sections = {}

    for section in SECTION_ORDER:

        code = section.lower()

        marks = row[f"{code}_marks"]

        target = (
            None
            if goal is None
            else goal[f"{code}_target"]
        )

        sections[section] = {
            "maximum_marks": maxima[section],
            "marks": marks,
            "target": target,
            **_target_metrics(marks, target)
        }

    goal_total = (
        None
        if goal is None
        else sum(
            item["target"]
            for item in sections.values()
        )
    )

    positive_sections = [
        item
        for item in sections.values()
        if item["target"] is not None
        and item["target"] > 0
    ]

    return {
        "mock": row,

        "goals": goal,

        "goal_total": goal_total,

        **_target_metrics(
            row["total"],
            goal_total
        ),

        "sections": sections,

        "total_section_deficit": (
            sum(
                item["improvement_needed"]
                for item in positive_sections
            )
            if positive_sections else None
        ),

        "all_positive_sections_hit": (
            all(
                item["goal_hit"]
                for item in positive_sections
            )
            if positive_sections else None
        )
    }

def _hit_rate(hits, count):
    if hits is None or count < 5:
        return None

    return 100 * hits / count

def _goal_coverage(evaluations, *, section=None):
    targets = [
        item["goal_total"] if section is None
        else item["sections"][section]["target"]
        for item in evaluations
    ]

    defined = sum(
        target is not None
        for target in targets
    )

    positive = sum(
        target is not None and target > 0
        for target in targets
    )

    return {
        "defined": defined,

        "positive": positive,

        "zero": defined - positive,

        "missing": len(evaluations) - defined,

        "fallback": sum(
            item["goals"]["goal_scope"] == "General"
            for item, target in zip(evaluations, targets)
            if target is not None
        )
    }

def combined_goal_summary(mocks, goal_profiles, *, pattern, defaults):
    """Summarize raw scores and applicable current personal goals."""

    rows = prepare_mocks(
        mocks,
        pattern=pattern
    )

    _validate_goal_profiles(goal_profiles)

    window = defaults["window"]
    recent_rows = rows[-window:]

    evaluations = [
        evaluate_mock_goal(
            row,
            goal_profiles,
            pattern=pattern
        )
        for row in rows
    ]

    recent = evaluations[-window:]

    defined_recent = [
        item for item in recent
        if item["goal_total"] is not None
    ]

    positive_history = [
        item for item in evaluations
        if item["goal_total"] is not None
        and item["goal_total"] > 0
    ]

    positive_recent = [
        item for item in defined_recent
        if item["goal_total"] > 0
    ]

    score_total = sum(
        item["mock"]["total"]
        for item in positive_recent
    )

    target_total = sum(
        item["goal_total"]
        for item in positive_recent
    )

    eligible_count = len(positive_history)

    hits = (
        sum(
            item["goal_hit"]
            for item in positive_history
        )
        if positive_history else None
    )

    section_hits = (
        sum(
            item["all_positive_sections_hit"]
            for item in positive_history
        )
        if positive_history else None
    )

    return {
        "count": len(rows),
        "recent_count": len(recent),

        "recent_provisional": (
            0 < len(rows) < window
        ),

        "date_range": _date_range(rows),

        "recent_date_range": _date_range(recent_rows),

        "coverage": _goal_coverage(evaluations),

        "recent_coverage": _goal_coverage(recent),

        "recent_mean": (
            mean(
                row["total"]
                for row in recent_rows
            )
            if recent_rows else None
        ),

        "recent_goal_mean": (
            mean(
                item["goal_total"]
                for item in defined_recent
            )
            if defined_recent else None
        ),

        "recent_goal_raw_mean": (
            mean(
                item["mock"]["total"]
                for item in defined_recent
            )
            if defined_recent else None
        ),

        "signed_gap": (
            mean(
                item["signed_gap"]
                for item in defined_recent
            )
            if defined_recent else None
        ),

        "recent_positive_score_total": score_total,

        "recent_positive_target_total": target_total,

        "improvement_needed": (
            max(
                0,
                (target_total - score_total) / len(positive_recent)
            )
            if positive_recent else None
        ),

        "attainment_percent": (
            100 * score_total / target_total
            if target_total else None
        ),

        "hit_count": hits,

        "hit_rate": _hit_rate(
            hits,
            eligible_count
        ),

        "all_positive_sections_hit_count": section_hits,

        "all_positive_sections_hit_rate": _hit_rate(
            section_hits,
            eligible_count
        )
    }

def goal_summary(mocks, goals, *, pattern, defaults):
    """Measure selected mock results against the current goal version."""

    rows = prepare_mocks(
        mocks,
        pattern=pattern
    )

    goal = _prepare_goals(
        goals,
        pattern=pattern
    )

    count = len(rows)
    window = defaults["window"]

    recent = rows[-window:]

    recent_mean = (
        mean(row["total"] for row in recent)
        if recent else None
    )

    result = {
        "count": count,
        "recent_count": len(recent),
        "recent_provisional": 0 < count < window,
        "recent_mean": recent_mean,
        "date_range": _date_range(rows),
        "recent_date_range": _date_range(recent),

        "goals": goal,
        "goal_total": None,
        "signed_gap": None,
        "improvement_needed": None,
        "attainment_percent": None,
        "hit_count": None,
        "hit_rate": None,
        "all_positive_sections_hit_count": None,
        "all_positive_sections_hit_rate": None
    }

    if goal is None:
        return result

    section_targets = {
        f"{section.lower()}_marks":
            goal[f"{section.lower()}_target"]
        for section in
        pattern["value"]["questions_and_max_marks"]
    }

    goal_total = sum(section_targets.values())

    result["goal_total"] = goal_total

    if not rows:
        return result

    result["signed_gap"] = (
        recent_mean - goal_total
    )

    if goal_total == 0:
        return result

    result["improvement_needed"] = max(
        0,
        goal_total - recent_mean
    )

    result["attainment_percent"] = (
        100 * recent_mean / goal_total
    )

    hits = sum(
        row["total"] >= goal_total
        for row in rows
    )

    positive_targets = {
        field: target
        for field, target in section_targets.items()
        if target > 0
    }

    all_sections_hits = sum(
        all(
            row[field] >= target
            for field, target in positive_targets.items()
        )
        for row in rows
    )

    result["hit_count"] = hits

    result["hit_rate"] = _hit_rate(
        hits,
        count
    )

    result["all_positive_sections_hit_count"] = (
        all_sections_hits
    )

    result["all_positive_sections_hit_rate"] = _hit_rate(
        all_sections_hits,
        count
    )

    return result

def section_summary(mocks, goals, *, pattern, defaults):
    """Describe observed section performance and positive goal deficits."""

    rows = prepare_mocks(
        mocks,
        pattern=pattern
    )

    goal = _prepare_goals(
        goals,
        pattern=pattern
    )

    count = len(rows)
    window = defaults["window"]

    recent = rows[-window:]
    recent_count = len(recent)

    maxima = pattern["value"]["questions_and_max_marks"]

    sections = {}
    shares = {}
    deficits = {}

    for section in SECTION_ORDER:
        maximum = maxima[section]

        field = f"{section.lower()}_marks"
        target_field = f"{section.lower()}_target"

        target = (
            goal[target_field]
            if goal is not None else None
        )

        values = [
            row[field]
            for row in rows
        ]

        recent_values = [
            row[field]
            for row in recent
        ]

        recent_sum = sum(recent_values)

        metrics = {
            "maximum_marks": maximum,
            "target": target,

            "recent_mean": (
                mean(recent_values)
                if recent_values else None
            ),

            "history_mean": (
                mean(values)
                if values else None
            ),

            "percent_maximum": None,
            "goal_attainment_percent": None,
            "deficit": None,
            "deficit_percent_maximum": None,
            "hit_count": None,
            "hit_rate": None,

            "best": max(values) if values else None,
            "worst": min(values) if values else None
        }

        if recent_count:
            metrics["percent_maximum"] = (
                100 * recent_sum
                / (recent_count * maximum)
            )

            # Recent count is identical for all sections.
            shares[section] = Fraction(
                recent_sum,
                maximum
            )

            if target is not None and target > 0:
                metrics["goal_attainment_percent"] = (
                    100 * recent_sum
                    / (recent_count * target)
                )

                missing = max(
                    0,
                    target * recent_count - recent_sum
                )

                metrics["deficit"] = (
                    missing / recent_count
                )

                metrics["deficit_percent_maximum"] = (
                    100 * missing
                    / (recent_count * maximum)
                )

                hits = sum(
                    value >= target
                    for value in values
                )

                metrics["hit_count"] = hits

                metrics["hit_rate"] = _hit_rate(
                    hits,
                    count
                )

                if missing > 0:
                    deficits[section] = missing

        sections[section] = metrics

    strengths = []
    weaknesses = []

    if count >= 3:
        strongest = max(shares.values())
        weakest = min(shares.values())

        strengths = [
            section
            for section in SECTION_ORDER
            if shares[section] == strongest
        ]

        weaknesses = [
            section
            for section in SECTION_ORDER
            if shares[section] == weakest
        ]

    priorities = sorted(
        deficits,
        key=deficits.get,
        reverse=True
    )

    has_positive_target = goal is not None and any(
        goal[f"{section.lower()}_target"] > 0
        for section in SECTION_ORDER
    )

    total_section_deficit = (
        sum(deficits.values()) / recent_count
        if recent_count and has_positive_target else None
    )

    return {
        "count": count,
        "recent_count": recent_count,
        "recent_provisional": 0 < count < window,

        "date_range": _date_range(rows),

        "recent_date_range": _date_range(recent),

        "goals": goal,
        "sections": sections,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "priorities": priorities,
        "total_section_deficit": total_section_deficit
    }

def combined_section_summary(
    mocks, goal_profiles, *, pattern, defaults
):
    """Summarize section performance against applicable current goals."""

    rows = prepare_mocks(
        mocks,
        pattern=pattern
    )

    _validate_goal_profiles(goal_profiles)

    # Preserve existing raw stats and strength/weakness ranking.

    result = section_summary(
        rows,
        None,
        pattern=pattern,
        defaults=defaults
    )

    result.pop("goals")

    evaluations = [
        evaluate_mock_goal(
            row,
            goal_profiles,
            pattern=pattern
        )
        for row in rows
    ]

    window = defaults["window"]

    recent = evaluations[-window:]

    for section, metrics in result["sections"].items():

        # There is no single target across difficulty profiles.

        metrics.pop("target")

        history_items = [
            item["sections"][section]
            for item in evaluations
        ]

        recent_items = history_items[-window:]

        defined_recent = [
            item for item in recent_items
            if item["target"] is not None
        ]

        positive_recent = [
            item for item in defined_recent
            if item["target"] > 0
        ]

        positive_history = [
            item for item in history_items
            if item["target"] is not None
            and item["target"] > 0
        ]

        score_total = sum(
            item["marks"]
            for item in positive_recent
        )

        target_total = sum(
            item["target"]
            for item in positive_recent
        )

        deficit = (
            max(
                0,
                (target_total - score_total)
                / len(positive_recent)
            )
            if positive_recent else None
        )

        hits = (
            sum(
                item["goal_hit"]
                for item in positive_history
            )
            if positive_history else None
        )

        metrics.update({

            "coverage": _goal_coverage(
                evaluations,
                section=section
            ),

            "recent_coverage": _goal_coverage(
                recent,
                section=section
            ),

            "recent_goal_mean": (
                mean(
                    item["target"]
                    for item in defined_recent
                )
                if defined_recent else None
            ),

            "recent_goal_raw_mean": (
                mean(
                    item["marks"]
                    for item in defined_recent
                )
                if defined_recent else None
            ),

            "signed_gap": (
                mean(
                    item["signed_gap"]
                    for item in defined_recent
                )
                if defined_recent else None
            ),

            "recent_positive_score_total": score_total,

            "recent_positive_target_total": target_total,

            "goal_attainment_percent": (
                100 * score_total / target_total
                if target_total else None
            ),

            "deficit": deficit,

            "deficit_percent_maximum": (
                100 * deficit / metrics["maximum_marks"]
                if deficit is not None else None
            ),

            "hit_count": hits,

            "hit_rate": _hit_rate(
                hits,
                len(positive_history)
            )
        })

    available_deficits = {
        section: item["deficit"]
        for section, item in result["sections"].items()
        if item["deficit"] is not None
    }

    result["priorities"] = sorted(
        (
            section
            for section, deficit in available_deficits.items()
            if deficit > 0
        ),
        key=available_deficits.get,
        reverse=True
    )

    result["total_section_deficit"] = (
        sum(available_deficits.values())
        if available_deficits else None
    )

    return result

def moving_average(mocks, *, pattern, defaults):
    """Return raw mock records with their trailing average and window."""

    rows = prepare_mocks(
        mocks,
        pattern=pattern
    )

    window = defaults["window"]

    for index, row in enumerate(rows):
        recent = rows[
            max(0, index + 1 - window):index + 1
        ]

        row["moving_average"] = mean(
            item["total"]
            for item in recent
        )

        row["recent_count"] = len(recent)

        row["recent_provisional"] = (
            len(recent) < window
        )

        row["recent_date_range"] = _date_range(
            recent
        )

    return rows

def variability_summary(mocks, *, pattern, defaults):
    """Measure recent overall and section sample standard deviations."""

    rows = prepare_mocks(
        mocks,
        pattern=pattern
    )

    window = defaults["window"]

    recent = rows[-window:]
    recent_count = len(recent)

    eligible = recent_count >= 5

    maxima = pattern["value"]["questions_and_max_marks"]

    sections = {}

    for section in SECTION_ORDER:
        field = f"{section.lower()}_marks"

        sd = (
            stdev(
                row[field]
                for row in recent
            )
            if eligible else None
        )

        sections[section] = {
            "sample_sd": sd,

            "sd_percent_maximum": (
                100 * sd / maxima[section]
                if sd is not None else None
            )
        }

    return {
        "count": len(rows),
        "recent_count": recent_count,

        "date_range": _date_range(rows),

        "recent_date_range": _date_range(recent),

        "sample_sd": (
            stdev(
                row["total"]
                for row in recent
            )
            if eligible else None
        ),

        "sections": sections
    }

def _block_summary(rows):
    return {
        "ids": [
            row["id"]
            for row in rows
        ],

        "count": len(rows),

        "date_range": _date_range(rows),

        "mean": mean(
            row["total"]
            for row in rows
        )
    }

def adjacent_block_change(mocks, *, pattern, defaults):
    """Compare two consecutive non-overlapping recent mock blocks."""

    rows = prepare_mocks(
        mocks,
        pattern=pattern
    )

    count = len(rows)
    window = defaults["window"]

    sections = {
        section: {
            "previous_mean": None,
            "recent_mean": None,
            "change": None
        }
        for section in SECTION_ORDER
    }

    result = {
        "count": count,
        "block_size": window,
        "available": False,
        "previous": None,
        "recent": None,
        "change": None,
        "sections": sections
    }

    if count < 2 * window:
        return result

    previous = rows[-2 * window:-window]

    recent = rows[-window:]

    result["available"] = True

    result["previous"] = _block_summary(
        previous
    )

    result["recent"] = _block_summary(
        recent
    )

    result["change"] = (
        result["recent"]["mean"]
        - result["previous"]["mean"]
    )

    for section in SECTION_ORDER:
        field = f"{section.lower()}_marks"

        previous_mean = mean(
            row[field]
            for row in previous
        )

        recent_mean = mean(
            row[field]
            for row in recent
        )

        sections[section] = {
            "previous_mean": previous_mean,

            "recent_mean": recent_mean,

            "change": recent_mean - previous_mean
        }

    return result

def _difficulty_groups(rows):
    groups = {
        label: []
        for label in DIFFICULTIES
    }

    for row in rows:
        groups[row["difficulty"]].append(row)

    return groups

def difficulty_summary(mocks, *, pattern, defaults):
    """Describe raw performance and difficulty composition."""

    rows = prepare_mocks(
        mocks,
        pattern=pattern
    )

    count = len(rows)
    window = defaults["window"]

    recent = rows[-window:]
    recent_count = len(recent)

    history_groups = _difficulty_groups(rows)
    recent_groups = _difficulty_groups(recent)

    history_mix = {}
    recent_mix = {}
    by_difficulty = {}

    for label in DIFFICULTIES:
        history_group = history_groups[label]
        recent_group = recent_groups[label]

        group_count = len(history_group)
        group_recent_count = len(recent_group)

        totals = [
            row["total"]
            for row in history_group
        ]

        recent_totals = [
            row["total"]
            for row in recent_group
        ]

        history_mix[label] = group_count
        recent_mix[label] = group_recent_count

        by_difficulty[label] = {
            "count": group_count,
            "recent_count": group_recent_count,
            "totals": totals,

            "history_mean": (
                mean(totals)
                if totals else None
            ),

            "recent_mean": (
                mean(recent_totals)
                if recent_totals else None
            ),

            "share_percent": (
                100 * group_count / count
                if count else None
            ),

            "recent_share_percent": (
                100 * group_recent_count / recent_count
                if recent_count else None
            ),

            "recent_provisional": (
                0 < group_recent_count < window
            ),

            "date_range": _date_range(
                history_group
            ),

            "recent_date_range": _date_range(
                recent_group
            )
        }

    previous_mix = None
    previous_date_range = None
    mix_changed = None

    if count >= 2 * window:
        previous = rows[-2 * window:-window]

        previous_groups = _difficulty_groups(
            previous
        )

        previous_mix = {
            label: len(group)
            for label, group in previous_groups.items()
        }

        previous_date_range = _date_range(
            previous
        )

        mix_changed = previous_mix != recent_mix

    return {
        "count": count,
        "recent_count": recent_count,

        "date_range": _date_range(rows),

        "recent_date_range": _date_range(recent),

        "history_mix": history_mix,
        "recent_mix": recent_mix,
        "previous_mix": previous_mix,
        "previous_date_range": previous_date_range,
        "mix_changed": mix_changed,

        "by_difficulty": by_difficulty
    }

def _institute_mix(rows):
    """Count mocks by institute ID."""
    counts = {}

    for row in rows:
        institute_id = row["institute_id"]
        counts[institute_id] = counts.get(institute_id, 0) + 1

    return counts

def _mix_proportions_changed(previous, recent):
    """Compare relative institute shares, not absolute counts."""
    previous_count = sum(previous.values())
    recent_count = sum(recent.values())

    return any(
        previous.get(institute_id, 0) * recent_count
        != recent.get(institute_id, 0) * previous_count
        for institute_id in previous.keys() | recent.keys()
    )

def matched_difficulty_change(mocks, *, pattern, defaults):
    """Compare two blocks using shared difficulty weights."""
    rows = prepare_mocks(mocks, pattern=pattern)

    count = len(rows)
    block_size = defaults["matched_block"]
    min_per_cell = defaults["min_per_cell"]
    min_coverage = defaults["min_coverage_each"]

    result = {
        "count": count,
        "block_size": block_size,
        "min_per_cell": min_per_cell,
        "min_coverage_each": min_coverage,
        "available": False,
        "reason": "insufficient_history",

        "previous": None,
        "recent": None,
        "raw_change": None,

        "eligible_levels": [],
        "excluded_levels": [],
        "cells": {},

        "previous_coverage": None,
        "recent_coverage": None,

        "previous_matched_mean": None,
        "recent_matched_mean": None,
        "matched_change": None,

        "provider_mix_changed": None
    }

    if count < 2 * block_size:
        return result

    previous = rows[-2 * block_size:-block_size]
    recent = rows[-block_size:]

    previous_summary = _block_summary(previous)
    recent_summary = _block_summary(recent)

    previous_summary["institute_mix"] = _institute_mix(previous)
    recent_summary["institute_mix"] = _institute_mix(recent)

    result["previous"] = previous_summary
    result["recent"] = recent_summary
    result["raw_change"] = (
        recent_summary["mean"] - previous_summary["mean"]
    )

    provider_mix_changed = _mix_proportions_changed(
        previous_summary["institute_mix"],
        recent_summary["institute_mix"]
    )

    previous_groups = _difficulty_groups(previous)
    recent_groups = _difficulty_groups(recent)

    previous_retained = 0
    recent_retained = 0

    for label in DIFFICULTIES:
        old_group = previous_groups[label]
        new_group = recent_groups[label]

        old_totals = [row["total"] for row in old_group]
        new_totals = [row["total"] for row in new_group]

        old_count = len(old_totals)
        new_count = len(new_totals)

        eligible = (
            old_count >= min_per_cell
            and new_count >= min_per_cell
        )

        old_mix = _institute_mix(old_group)
        new_mix = _institute_mix(new_group)

        result["cells"][label] = {
            "eligible": eligible,
            "previous_count": old_count,
            "recent_count": new_count,

            "previous_mean": mean(old_totals) if old_totals else None,
            "recent_mean": mean(new_totals) if new_totals else None,

            "previous_sd": (
                stdev(old_totals)
                if old_count >= min_per_cell else None
            ),
            "recent_sd": (
                stdev(new_totals)
                if new_count >= min_per_cell else None
            ),

            "previous_institute_mix": old_mix,
            "recent_institute_mix": new_mix,
            "weight": None
        }

        if eligible:
            result["eligible_levels"].append(label)
            previous_retained += old_count
            recent_retained += new_count

            if _mix_proportions_changed(old_mix, new_mix):
                provider_mix_changed = True
        else:
            result["excluded_levels"].append(label)

    result["provider_mix_changed"] = provider_mix_changed

    result["previous_coverage"] = previous_retained / block_size
    result["recent_coverage"] = recent_retained / block_size

    if len(result["eligible_levels"]) < 2:
        result["reason"] = "insufficient_shared_levels"
        return result

    if (
        result["previous_coverage"] < min_coverage
        or result["recent_coverage"] < min_coverage
    ):
        result["reason"] = "insufficient_coverage"
        return result

    pooled_count = previous_retained + recent_retained

    previous_matched_mean = Fraction(0)
    recent_matched_mean = Fraction(0)

    for label in result["eligible_levels"]:
        cell = result["cells"][label]

        weight = Fraction(
            cell["previous_count"] + cell["recent_count"],
            pooled_count
        )

        previous_mean = Fraction(
            sum(row["total"] for row in previous_groups[label]),
            cell["previous_count"]
        )

        recent_mean = Fraction(
            sum(row["total"] for row in recent_groups[label]),
            cell["recent_count"]
        )

        cell["weight"] = float(weight)

        previous_matched_mean += weight * previous_mean
        recent_matched_mean += weight * recent_mean

    result["previous_matched_mean"] = float(previous_matched_mean)
    result["recent_matched_mean"] = float(recent_matched_mean)
    result["matched_change"] = float(
        recent_matched_mean - previous_matched_mean
    )

    result["available"] = True
    result["reason"] = None

    return result

def institute_summary(mocks, *, pattern, defaults):
    """Describe raw institute performance within the selected history."""
    rows = prepare_mocks(mocks, pattern=pattern)

    window = defaults["window"]
    recent = rows[-window:]
    recent_ids = {row["id"] for row in recent}

    groups = {}

    for row in rows:
        groups.setdefault(row["institute_id"], []).append(row)

    history_mix = {}
    recent_mix = {}
    by_institute = {}

    for institute_id in sorted(groups):
        group = groups[institute_id]
        recent_group = [
            row for row in group
            if row["id"] in recent_ids
        ]

        count = len(group)
        recent_count = len(recent_group)

        history_mean = mean(row["total"] for row in group)

        recent_mean = (
            mean(row["total"] for row in recent_group)
            if recent_group else None
        )

        best_score = max(row["total"] for row in group)

        history_mix[institute_id] = count
        recent_mix[institute_id] = recent_count

        by_institute[institute_id] = {
            "count": count,
            "recent_count": recent_count,

            "date_range": _date_range(group),
            "recent_date_range": _date_range(recent_group),

            "history_mean": history_mean,
            "recent_mean": recent_mean,

            "comparative_mean": (
                history_mean if count >= 3 else None
            ),
            "recent_comparative_mean": (
                recent_mean if recent_count >= 3 else None
            ),

            "provisional": count < 3,
            "recent_provisional": 0 < recent_count < window,

            "best": [
                row for row in group
                if row["total"] == best_score
            ],

            "difficulty_mix": {
                label: len(records)
                for label, records in _difficulty_groups(group).items()
            },
            "recent_difficulty_mix": {
                label: len(records)
                for label, records in _difficulty_groups(recent_group).items()
            },

            "results": group,
            "recent_results": recent_group
        }

    return {
        "count": len(rows),
        "recent_count": len(recent),
        "date_range": _date_range(rows),
        "recent_date_range": _date_range(recent),

        "history_mix": history_mix,
        "recent_mix": recent_mix,

        "by_institute": by_institute
    }

def generate_insights(mocks, goals, *, pattern, defaults, strategies):
    """Generate deterministic observations from validated scores and goals."""
    rows = prepare_mocks(mocks, pattern=pattern)

    goal_metrics = goal_summary(
        rows, goals, pattern=pattern, defaults=defaults
    )
    goal = goal_metrics["goals"]

    count = len(rows)
    window = defaults["window"]
    recent = rows[-window:]

    result = {
        "count": count,
        "date_range": _date_range(rows),
        "goal_version_id": goal.get("id") if goal is not None else None,
        "goal_effective_at": (
            goal.get("effective_at") if goal is not None else None
        ),
        "dashboard": [],
        "details": []
    }

    def add(code, message, evidence, *, period=recent,
            limitation=None, dashboard=True):
        item = {
            "code": code,
            "message": message,
            "count": len(period),
            "date_range": _date_range(period),
            "evidence": evidence,
            "limitation": limitation
        }

        result["details"].append(item)

        if dashboard and len(result["dashboard"]) < 4:
            result["dashboard"].append(item)

    if not rows:
        add(
            "no_data",
            "Add your first mock to begin tracking progress.",
            {}
        )

    if goal is None:
        add(
            "no_goal",
            "Set section targets to measure improvement requirements.",
            {}
        )
    elif goal_metrics["goal_total"] == 0:
        add(
            "no_positive_goal",
            "Set positive section targets for meaningful goal analysis.",
            {}
        )

    if not rows:
        return result

    sections = section_summary(
        rows, goal, pattern=pattern, defaults=defaults
    )

    metrics = sections["sections"]

    deficits = {
        section: metrics[section]["deficit"]
        for section in SECTION_ORDER
        if section in sections["priorities"]
    }

    provisional = sections["recent_provisional"]

    goal_limitation = (
        "Recent averages are provisional until five mocks are available."
        if provisional else None
    )

    if goal_metrics["goal_total"] and goal_metrics["signed_gap"] >= 0:
        if deficits:
            add(
                "overall_section_shortfall",
                "The recent overall average meets the total target, but "
                "section targets remain unmet in " + ", ".join(deficits) + ".",
                {
                    "recent_mean": goal_metrics["recent_mean"],
                    "goal_total": goal_metrics["goal_total"],
                    "missed_sections": list(deficits),
                    "deficits": dict(deficits),
                    "provisional": provisional
                },
                limitation=goal_limitation
            )
        else:
            add(
                "goals_met",
                "The recent average meets all positive section targets.",
                {
                    "recent_mean": goal_metrics["recent_mean"],
                    "goal_total": goal_metrics["goal_total"],
                    "provisional": provisional
                },
                limitation=goal_limitation
            )

    if deficits:
        top_sections = []

        if len(recent) >= window:
            largest = max(deficits.values())

            top_sections = [
                section
                for section, deficit in deficits.items()
                if deficit == largest
            ]

        add(
            "section_priority" if top_sections else "section_deficits",
            (
                "Prioritize review of " + ", ".join(top_sections)
                + ": largest average section-target shortfall."
                if top_sections else
                "Recent section averages are below the indicated targets."
            ),
            {
                "deficits": deficits,
                "top_sections": top_sections,
                "provisional": provisional,
                "sections": {
                    section: {
                        "target": metrics[section]["target"],
                        "recent_mean": metrics[section]["recent_mean"],
                        "deficit_percent_maximum": metrics[section]["deficit_percent_maximum"]
                    }
                    for section in deficits
                }
            },
            limitation=goal_limitation or
                "A goal shortfall reflects the chosen target, not necessarily the weakest section."
        )

    change = adjacent_block_change(
        rows, pattern=pattern, defaults=defaults
    )

    if change["available"]:
        previous = rows[-2 * window:-window]

        previous_difficulty = {
            label: len(group)
            for label, group in _difficulty_groups(previous).items()
        }

        recent_difficulty = {
            label: len(group)
            for label, group in _difficulty_groups(recent).items()
        }

        previous_providers = _institute_mix(previous)
        recent_providers = _institute_mix(recent)

        difficulty_changed = previous_difficulty != recent_difficulty

        provider_changed = _mix_proportions_changed(
            previous_providers,
            recent_providers
        )

        delta = change["change"]

        direction = (
            "increased" if delta > 0 else
            "decreased" if delta < 0 else "unchanged"
        )

        evidence = {
            "change": delta,
            "direction": direction,
            "previous_count": change["previous"]["count"],
            "previous_date_range": change["previous"]["date_range"],
            "previous_mean": change["previous"]["mean"],
            "recent_mean": change["recent"]["mean"],

            "difficulty_mix_changed": difficulty_changed,
            "provider_mix_changed": provider_changed,

            "previous_difficulty_mix": previous_difficulty,
            "recent_difficulty_mix": recent_difficulty,

            "previous_institute_mix": previous_providers,
            "recent_institute_mix": recent_providers
        }

        mix_warning = (
            "Mock composition shifted; raw changes may partly "
            "reflect test selection."
        )

        add(
            "raw_change",
            "The recent raw average " +
            ("is unchanged" if direction == "unchanged" else direction)
            + " compared with the preceding non-overlapping block.",
            evidence,
            limitation=(
                mix_warning if difficulty_changed or provider_changed else
                "Raw score changes do not establish a change in underlying ability."
            )
        )

        if difficulty_changed or provider_changed:
            add(
                "composition_changed",
                mix_warning,
                evidence,
                dashboard=False
            )

    matched = matched_difficulty_change(
        rows, pattern=pattern, defaults=defaults
    )

    if matched["available"]:
        matched_delta = matched["matched_change"]

        matched_direction = (
            "increased" if matched_delta > 0 else
            "decreased" if matched_delta < 0 else "is unchanged"
        )

        add(
            "matched_change",
            "The observed average " + matched_direction
            + " under identical difficulty weights.",
            matched,
            period=rows[-matched["block_size"]:],
            limitation=(
                "Difficulty labels are subjective; matching does not equate tests "
                "or predict CET performance."
                + (
                    " Institute composition also changed."
                    if matched["provider_mix_changed"] else ""
                )
            )
        )
    else:
        reasons = {
            "insufficient_history":
                "Need two complete blocks of twelve mocks.",

            "insufficient_shared_levels":
                "Need at least two shared difficulty levels with three mocks in each block.",

            "insufficient_coverage":
                "Shared difficulty levels must retain at least 75% of each block."
        }

        add(
            "match_unavailable",
            reasons[matched["reason"]],
            matched,
            period=(
                rows[-matched["block_size"]:]
                if matched["recent"] else rows
            ),
            dashboard=False
        )

    weakest = sections["weaknesses"]

    if weakest and len(weakest) < len(SECTION_ORDER):
        add(
            "weak_section_review",
            ", ".join(weakest)
            + " recorded the lowest share of section maximum marks. "
            "Review provider explanations to check for knowledge, timing or misreading errors.",
            {
                "sections": weakest,

                "percent_maximum": {
                    section: metrics[section]["percent_maximum"]
                    for section in weakest
                },

                "provisional": provisional,

                "strategies": {
                    section: {
                        "practice": strategies[section]["value"]["practice"],
                        "source_ids": list(strategies[section]["source_ids"]),
                        "limitations": strategies[section]["limitations"]
                    }
                    for section in weakest
                }
            },
            limitation=(
                "Section marks do not diagnose specific skills or error causes; "
                "strategies are general guidance."
            )
        )

    variability = variability_summary(
        rows, pattern=pattern, defaults=defaults
    )

    if variability["sample_sd"] is not None:
        add(
            "variation",
            "Review recent score fluctuations alongside the average score.",
            {
                "sample_sd": variability["sample_sd"]
            },
            limitation=(
                "Low variability does not imply high performance; "
                "no validated good or bad threshold exists."
            )
        )

    return result

def generate_dashboard_insights(
    mocks,
    *,
    pattern,
    defaults,
    strategies,
    goal_progress,
    section_progress
):
    """Select up to four observations using current applicable goals."""

    raw = generate_insights(
        mocks,
        None,
        pattern=pattern,
        defaults=defaults,
        strategies=strategies
    )["details"]

    if not goal_progress["recent_count"]:
        return [
            item for item in raw
            if item["code"] == "no_data"
        ]

    count = goal_progress["recent_count"]
    coverage = goal_progress["recent_coverage"]
    window = defaults["window"]

    items = []

    def add(code, message, limitation=None):
        items.append({
            "code": code,
            "message": message,
            "count": count,
            "date_range": goal_progress["recent_date_range"],
            "limitation": limitation
        })

    if coverage["defined"] == 0:
        add(
            "no_goal",
            "Set applicable section targets to measure progress."
        )

    elif coverage["positive"] == 0:
        add(
            "no_positive_goal",
            "No positive applicable targets in the recent sample.",
            "Zero targets are saved targets, not missing goals."
        )

    elif coverage["positive"] < count:
        add(
            "partial_goal_coverage",
            f"Only {coverage['positive']} of {count} recent mocks have "
            "positive applicable total targets.",
            "Goal metrics exclude missing and zero targets "
            "where required."
        )

    priorities = section_progress["priorities"]
    metrics = section_progress["sections"]

    if priorities:
        largest = metrics[priorities[0]]["deficit"]

        top = [
            code for code in priorities
            if metrics[code]["deficit"] == largest
        ]

        if goal_progress["improvement_needed"] == 0:
            add(
                "overall_section_shortfall",
                "The eligible overall average meets the applicable total "
                "targets, but positive section deficits remain.",
                "Overall and section eligible samples may differ."
            )

        focus_codes = top if count >= window else [
            code for code in SECTION_ORDER
            if code in priorities
        ]

        focus = ", ".join(
            f"{code}: {metrics[code]['deficit']:.2f} marks "
            f"({metrics[code]['recent_coverage']['positive']}/{count} eligible)"
            for code in focus_codes
        )

        add(
            "section_priority" if count >= window
            else "section_deficits",

            (
                "Largest average section deficits: "
                if count >= window
                else "Provisional section deficits: "
            ) + focus + ".",

            "Based on positive applicable current section targets, "
            "not a diagnosis of specific skills."
        )

    elif section_progress["total_section_deficit"] is not None:
        add(
            "goals_met",
            "No positive average section deficits "
            "among eligible recent samples.",
            "This does not mean that every mock or every section "
            "met its target."
        )

    # Retain existing raw-score observations.
    # Do not reuse single-goal or matched interpretations
    # on the combined Dashboard.
    for code in (
        "raw_change",
        "weak_section_review",
        "variation"
    ):
        items.extend(
            item for item in raw
            if item["code"] == code
        )

    return items[:4]

def compare_mocks(mocks, goals, *, pattern):
    """Compare exactly two compatible results in chronological order."""

    rows = prepare_mocks(
        mocks,
        pattern=pattern
    )

    if len(rows) != 2:
        raise ValueError(
            "Exactly two distinct mocks are required."
        )

    mock_a, mock_b = rows

    goal = _prepare_goals(
        goals,
        pattern=pattern
    )

    maxima = pattern["value"]["questions_and_max_marks"]
    max_total = pattern["value"]["marks"]

    sections = {}

    for section in SECTION_ORDER:

        code = section.lower()

        a_marks = mock_a[f"{code}_marks"]
        b_marks = mock_b[f"{code}_marks"]

        target = (
            None if goal is None
            else goal[f"{code}_target"]
        )

        sections[section] = {
            "maximum": maxima[section],
            "a_marks": a_marks,
            "b_marks": b_marks,
            "change": b_marks - a_marks,
            "target": target,
            "a_gap": (
                None if target is None
                else a_marks - target
            ),
            "b_gap": (
                None if target is None
                else b_marks - target
            )
        }

    goal_total = (
        None if goal is None
        else sum(
            goal[f"{section.lower()}_target"]
            for section in SECTION_ORDER
        )
    )

    total_change = mock_b["total"] - mock_a["total"]

    return {
        "mock_a": mock_a,
        "mock_b": mock_b,
        "sections": sections,
        "max_total": max_total,
        "total_change": total_change,
        "percentage_point_change": (
            100 * total_change / max_total
        ),
        "goal_total": goal_total,
        "a_goal_gap": (
            None if goal_total is None
            else mock_a["total"] - goal_total
        ),
        "b_goal_gap": (
            None if goal_total is None
            else mock_b["total"] - goal_total
        )
    }

def _compare_goal_metrics(a, b, *, target_key):
    """Compare two evaluations, preserving unavailable values."""

    def change(key):

        left = a[key]
        right = b[key]

        if left is None or right is None:
            return None

        return right - left

    return {
        "a_target": a[target_key],

        "b_target": b[target_key],

        "target_change": change(target_key),

        "a_gap": a["signed_gap"],

        "b_gap": b["signed_gap"],

        "gap_change": change("signed_gap"),

        "a_attainment_percent": a["attainment_percent"],

        "b_attainment_percent": b["attainment_percent"],

        "attainment_point_change": change(
            "attainment_percent"
        )
    }


def compare_mocks_with_profiles(
    mocks, goal_profiles, *, pattern
):
    """Compare two chronological mocks against their own current goals."""

    result = compare_mocks(
        mocks,
        None,
        pattern=pattern
    )

    a = evaluate_mock_goal(
        result["mock_a"],
        goal_profiles,
        pattern=pattern
    )

    b = evaluate_mock_goal(
        result["mock_b"],
        goal_profiles,
        pattern=pattern
    )

    # Remove fields that assume one shared target.

    result.pop("goal_total")
    result.pop("a_goal_gap")
    result.pop("b_goal_gap")

    result["a_goals"] = a["goals"]
    result["b_goals"] = b["goals"]

    result["overall_goal"] = _compare_goal_metrics(
        a,
        b,
        target_key="goal_total"
    )

    for section, metrics in result["sections"].items():

        metrics.pop("target")

        metrics["percentage_point_change"] = (
            100 * metrics["change"] / metrics["maximum"]
        )

        metrics.update(
            _compare_goal_metrics(
                a["sections"][section],
                b["sections"][section],
                target_key="target"
            )
        )

    return result