import sqlite3
import sys
import secrets
import hashlib
import json
import re

from pathlib import Path
from contextlib import closing
from datetime import date, timedelta
from threading import Event, Lock
from time import monotonic

from flask import (
    Flask,
    redirect,
    render_template,
    request,
    session,
    url_for
)

from server_runner import run_server

from database import (
    init_db,
    backup_db,
    SCHEMA_VERSION,
    maybe_create_automatic_backup,
    backup_directory,
    list_backups,
    resolve_backup_selection,
    preview_restore,
    restore_db,
    RestoreConflictError,
    RestoreFailedError,
    InvalidBackupError,
    GOAL_SCOPES,
    connect_db,
    list_institutes,
    get_or_create_institute,
    list_mocks,
    get_current_goals,
    list_goal_versions,
    save_goals,
    get_mock,
    create_mock,
    update_mock,
    delete_mock,
    DuplicateMockError,
    MAX_MOCK_NAME_LENGTH,
    MAX_INSTITUTE_NAME_LENGTH,
    MAX_NOTES_LENGTH
)

from knowledge import (
    KnowledgeValidationError,
    get_active_pattern,
    get_analysis_defaults,
    get_section_strategies,
    load_knowledge
)
from theme_manager import ThemeManager

from analytics import (
    prepare_mocks,
    overall_summary,
    combined_goal_summary,
    combined_section_summary,
    moving_average,
    evaluate_mock_goal,
    goal_summary,
    compare_mocks_with_profiles,
    adjacent_block_change,
    variability_summary,
    difficulty_summary,
    generate_dashboard_insights,
    section_summary
)

APP_VERSION = "0.1.0"

MAX_SQLITE_ID = 2**63 - 1

SECTION_NAMES = {
    "LR": "Logical Reasoning",
    "AR": "Abstract Reasoning",
    "QA": "Quantitative Aptitude",
    "VARC": "Verbal Ability & Reading Comprehension"
}

NAVIGATION = (
    ("dashboard", "Dashboard"),
    ("add_mock", "Add Mock"),
    ("mock_history", "Mock History"),
    ("analytics_page", "Analytics"),
    ("goals_page", "Goals"),
    ("settings_page", "Settings")
)

HISTORY_QUERY_FIELDS = (
    "q",
    "institute",
    "difficulty",
    "date_from",
    "date_to",
    "recent",
    "sort"
)

ANALYTICS_FILTER_FIELDS = (
    "institute",
    "difficulty",
    "date_from",
    "date_to",
    "recent"
)

ANALYTICS_TABS = {
    "overall": "Overall"
}

def build_score_trend(
    mocks,
    goal_profiles,
    *,
    pattern,
    defaults,
    general_target
):
    """Prepare the shared score-trend chart for the supplied cohort."""

    rows = []

    for row in moving_average(
        mocks,
        pattern=pattern,
        defaults=defaults
    ):

        evaluation = evaluate_mock_goal(
            row,
            goal_profiles,
            pattern=pattern
        )

        goal = evaluation["goals"]

        scope = (
            None if goal is None
            else goal["goal_scope"]
        )

        if scope == "General":
            scope = "General fallback"

        rows.append({
            "id": row["id"],
            "date": row["test_date"],
            "name": row["mock_name"],
            "institute": row["institute_name"],
            "difficulty": row["difficulty"],
            "total": row["total"],
            "mean": row["moving_average"],
            "count": row["recent_count"],
            "provisional": row["recent_provisional"],
            "target": evaluation["goal_total"],
            "scope": scope
        })

    return {
        "maximum_marks": pattern["value"]["marks"],
        "window": defaults["window"],
        "general_target": general_target,
        "rows": rows
    }

def create_app(*, db_path=None, knowledge_dir=None, settings_path=None):
    project_root = Path(__file__).resolve().parent

    if db_path is None:
        db_path = project_root / "data" / "cet_tracker.db"
    else:
        db_path = Path(db_path).absolute()

    if knowledge_dir is None:
        knowledge_dir = project_root / "knowledge_base"
    else:
        knowledge_dir = Path(knowledge_dir).absolute()

    knowledge = load_knowledge(knowledge_dir)

    pattern = get_active_pattern(knowledge)

    section_maxima = dict(
        pattern["value"]["questions_and_max_marks"]
    )

    theme_manager = ThemeManager(
        settings_path=settings_path
    )

    db_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    init_db(
        db_path,
        pattern_id=pattern["id"],
        section_maxima=section_maxima
    )

    app = Flask(__name__)

    app.config["DATABASE_PATH"] = db_path
    app.extensions["knowledge"] = knowledge
    app.extensions["theme_manager"] = theme_manager
    app.config.update(
        SECRET_KEY=secrets.token_bytes(32),
        SESSION_COOKIE_NAME="mba_cet_tracker_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict"
    )
    request_lock = Lock()

    shutdown_requested = Event()

    app.config["SHUTDOWN_AVAILABLE"] = False

    app.extensions["request_lock"] = request_lock

    app.extensions["shutdown_requested"] = shutdown_requested

    form_epoch = secrets.token_hex(16)

    original_wsgi_app = app.wsgi_app

    def serialized_wsgi_app(environ, start_response):

        def reject(status, message):
            body = message.encode("utf-8")

            start_response(
                status,
                [
                    (
                        "Content-Type",
                        "text/plain; charset=utf-8"
                    ),
                    (
                        "Content-Length",
                        str(len(body))
                    ),
                    (
                        "Cache-Control",
                        "no-store"
                    )
                ]
            )

            return [body]

        host = environ.get(
            "HTTP_HOST",
            ""
        ).lower()

        if not re.fullmatch(
            r"(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?",
            host
        ) or (
            ":" in host
            and not 1 <= int(
                host.rsplit(":", 1)[1]
            ) <= 65535
        ):
            return reject(
                "400 Bad Request",
                "Invalid local Host."
            )

        if environ.get("REMOTE_ADDR") != "127.0.0.1":
            return reject(
                "403 Forbidden",
                "Local connections only."
            )

        method = environ.get(
            "REQUEST_METHOD",
            ""
        )

        origin = environ.get("HTTP_ORIGIN")

        if (
            method not in ("GET", "HEAD", "OPTIONS")
            and origin is not None
        ):
            expected_origin = (
                environ.get(
                    "wsgi.url_scheme",
                    "http"
                )
                + "://"
                + host
            )

            if origin != expected_origin:
                return reject(
                    "403 Forbidden",
                    "Invalid request origin."
                )

        if shutdown_requested.is_set():
            return reject(
                "503 Service Unavailable",
                "Application is shutting down."
            )

        path = environ.get(
            "PATH_INFO",
            ""
        )

        if path.startswith("/static/"):
            return original_wsgi_app(
                environ,
                start_response
            )

        with request_lock:

            if shutdown_requested.is_set():
                return reject(
                    "503 Service Unavailable",
                    "Application is shutting down."
                )

            return original_wsgi_app(
                environ,
                start_response
            )

    app.wsgi_app = serialized_wsgi_app

    def attempt_automatic_backup():

        try:

            maybe_create_automatic_backup(
                db_path,
                pattern_id=pattern["id"],
                section_maxima=section_maxima
            )

        except Exception as error:

            # Maintenance failure must not turn a
            # committed save into an apparent failure
            # or prevent the application from opening.

            app.logger.warning(
                "Automatic backup maintenance failed (%s).",
                type(error).__name__
            )

    attempt_automatic_backup()

    @app.after_request
    def maintain_automatic_backups(response):

        page_used = (
            request.method == "GET"

            and response.status_code == 200

            and request.endpoint in (
                "dashboard",
                "add_mock",
                "mock_history",
                "mock_detail",
                "edit_mock",
                "analytics_page",
                "goals_page",
                "settings_page"
            )
        )

        data_saved = (
            request.method == "POST"

            and response.status_code == 303

            and request.endpoint in (
                "add_mock",
                "edit_mock",
                "remove_mock",
                "goals_page"
            )
        )

        if page_used or data_saved:
            attempt_automatic_backup()

        if request.endpoint in (
            "settings_page",
            "backup_preview_page",
            "restore_backup",
            "create_manual_backup",
            "shutdown_application"
        ):
            response.headers["Cache-Control"] = "no-store"

        return response

    def get_csrf_token():

        token = session.get("csrf_token")

        if (
            not isinstance(token, str)
            or not token.startswith(form_epoch + ".")
        ):

            token = (
                form_epoch
                + "."
                + secrets.token_urlsafe(32)
            )

            session["csrf_token"] = token

            session.pop("pending_duplicate_mock", None)

        return token

    def valid_csrf_token():

        tokens = request.form.getlist("csrf_token")
        expected = session.get("csrf_token")

        return (
            isinstance(expected, str)
            and expected.startswith(form_epoch + ".")
            and len(tokens) == 1
            and secrets.compare_digest(
                tokens[0].encode("utf-8"),
                expected.encode("utf-8")
            )
        )

    @app.context_processor
    def shared_layout():
        return {
            "navigation": NAVIGATION,
            "history_query_fields": HISTORY_QUERY_FIELDS,
            "active_theme": theme_manager.get_active_theme(),
            "themes": theme_manager.list_themes(),
            "csrf_token": get_csrf_token(),
            "version": APP_VERSION
        }

    @app.get("/")
    def dashboard():

        try:
            with closing(connect_db(db_path)) as conn:

                with conn:

                    conn.execute("BEGIN")

                    records = list_mocks(conn)

                    goal_profiles = {
                        scope: get_current_goals(
                            conn,
                            pattern["id"],
                            goal_scope=scope
                        )
                        for scope in GOAL_SCOPES
                    }

                    general_goal = goal_profiles["General"]

            defaults = get_analysis_defaults(knowledge)

            summary = overall_summary(
                records,
                pattern=pattern,
                defaults=defaults
            )

            general_target = goal_summary(
                [],
                general_goal,
                pattern=pattern,
                defaults=defaults
            )["goal_total"]

            goal_progress = combined_goal_summary(
                records,
                goal_profiles,
                pattern=pattern,
                defaults=defaults
            )

            section_progress = combined_section_summary(
                records,
                goal_profiles,
                pattern=pattern,
                defaults=defaults
            )

            recent_change = adjacent_block_change(
                records,
                pattern=pattern,
                defaults=defaults
            )

            variability = variability_summary(
                records,
                pattern=pattern,
                defaults=defaults
            )

            difficulty_mix = difficulty_summary(
                records,
                pattern=pattern,
                defaults=defaults
            )

            dashboard_insights = generate_dashboard_insights(
                records,
                pattern=pattern,
                defaults=defaults,
                strategies=get_section_strategies(knowledge),
                goal_progress=goal_progress,
                section_progress=section_progress
            )

            trend_rows = []

            chart_data = build_score_trend(
                records,
                goal_profiles,
                pattern=pattern,
                defaults=defaults,
                general_target=general_target
            )

        except (sqlite3.Error, ValueError):

            app.logger.exception(
                "Unable to load dashboard."
            )

            return render_template(
                "placeholder.html",
                page_title="Dashboard",
                placeholder_message=(
                    "Unable to load dashboard. Please try again."
                )
            ), 503

        return render_template(
            "dashboard.html",
            page_title="Dashboard",
            summary=summary,
            general_target=general_target,
            goal_progress=goal_progress,
            chart_data=chart_data,
            section_progress=section_progress,
            recent_change=recent_change,
            variability=variability,
            difficulty_mix=difficulty_mix,
            dashboard_insights=dashboard_insights,
            section_names=SECTION_NAMES,
            window=defaults["window"]
        )

    # @app.get("/mocks/add")

    mark_fields = {
        f"{section.lower()}_marks": maximum
        for section, maximum in section_maxima.items()
    }

    mock_fields = (
        "mock_name",
        "institute_name",
        "test_date",
        "difficulty",
        *mark_fields,
        "notes",
        "confirm_format"
    )

    def render_mock_form(
        values=None,
        error=None,
        status=200,
        duplicate_token=None,
        duplicate_matches=(),
        edit_mock_id=None
    ):

        today = date.today().isoformat()

        if values is None:
            values = {"test_date": today}

        try:
            with closing(connect_db(db_path)) as conn:
                institutes = list_institutes(conn)

        except sqlite3.Error:
            app.logger.exception("Unable to load institutes.")

            institutes = []

            if status == 200:
                error = "Unable to load institutes. Please try again."
                status = 503

        return render_template(
            "mock_form.html",
            page_title="Edit Mock" if edit_mock_id is not None else "Add Mock",
            edit_mock_id=edit_mock_id,
            record_mock_id=edit_mock_id,
            form_action=(
                url_for("edit_mock", mock_id=edit_mock_id)
                if edit_mock_id is not None
                else url_for("add_mock")
            ),
            cancel_url=(
                url_for("mock_detail", mock_id=edit_mock_id)
                if edit_mock_id is not None
                else url_for("mock_history")
            ),
            exam_year=pattern["exam_year"],
            today=today,
            section_maxima=section_maxima,
            section_names=SECTION_NAMES,
            max_total=pattern["value"]["marks"],
            institutes=institutes,
            max_mock_name_length=MAX_MOCK_NAME_LENGTH,
            max_institute_name_length=MAX_INSTITUTE_NAME_LENGTH,
            max_notes_length=MAX_NOTES_LENGTH,
            form_values=values,
            error=error,
            duplicate_token=duplicate_token,
            duplicate_matches=duplicate_matches
        ), status

    def validate_mock_form(values):

        errors = []

        for field in mock_fields:

            count = len(request.form.getlist(field))

            if field == "notes" and count == 0:
                continue

            if count != 1:
                errors.append(
                    f"Provide exactly one value for {field.replace('_', ' ')}."
                )

        if errors:
            raise ValueError(" ".join(errors))

        mock_name = values["mock_name"].strip()
        institute_name = values["institute_name"].strip()

        if not 1 <= len(mock_name) <= MAX_MOCK_NAME_LENGTH:
            errors.append(
                f"Mock name must contain 1 to "
                f"{MAX_MOCK_NAME_LENGTH} characters."
            )

        if not 1 <= len(institute_name) <= MAX_INSTITUTE_NAME_LENGTH:
            errors.append(
                f"Institute name must contain 1 to "
                f"{MAX_INSTITUTE_NAME_LENGTH} characters."
            )

        try:
            parsed_date = date.fromisoformat(
                values["test_date"]
            )

            if (
                parsed_date.isoformat() != values["test_date"]
                or parsed_date > date.today()
            ):
                raise ValueError

        except ValueError:
            errors.append(
                "Enter a valid test date that is not in the future."
            )

        if values["difficulty"] not in ("Easy", "Medium", "Hard"):
            errors.append("Select a valid difficulty.")

        if values["confirm_format"] != "1":
            errors.append(
                "Confirm the full 2027 examination format."
            )

        if len(values["notes"]) > MAX_NOTES_LENGTH:
            errors.append(
                f"Notes must contain at most "
                f"{MAX_NOTES_LENGTH} characters."
            )

        marks = {}

        for field, maximum in mark_fields.items():

            value = values[field]

            try:
                score = (
                    int(value)
                    if value.isascii() and value.isdecimal()
                    else -1
                )

            except ValueError:
                score = -1

            if not 0 <= score <= maximum:

                errors.append(
                    f"{field.replace('_', ' ').upper()} "
                    f"must be a whole number from 0 to {maximum}."
                )

            else:
                marks[field] = score

        if errors:
            raise ValueError(" ".join(errors))

        mock_data = {
            "mock_name": mock_name,
            "test_date": values["test_date"],
            "difficulty": values["difficulty"],
            "pattern_id": pattern["id"],
            "notes": values["notes"],
            **marks
        }

        return institute_name, mock_data

    class StaleDuplicateConfirmation(ValueError):
        pass

    def duplicate_fingerprint(mock_data, matches):

        payload = json.dumps(
            {
                "submission": mock_data,
                "matches": matches
            },
            sort_keys=True,
            separators=(",", ":")
        )

        return hashlib.sha256(
            payload.encode("utf-8")
        ).hexdigest()

    @app.route("/mocks/add", methods=["GET", "POST"])
    def add_mock():

        if request.method == "GET":
            return render_mock_form()

        values = {
            field: request.form.get(field, "")
            for field in mock_fields
        }

        if not valid_csrf_token():

            return render_mock_form(
                values,
                error="Invalid form token. Reload the form and try again.",
                status=403
            )

        confirmation_tokens = request.form.getlist(
            "duplicate_token"
        )

        pending = session.pop(
            "pending_duplicate_mock",
            None
        )

        if confirmation_tokens:

            if (
                len(confirmation_tokens) != 1
                or not isinstance(pending, dict)
                or not isinstance(pending.get("token"), str)
                or not secrets.compare_digest(
                    confirmation_tokens[0].encode("utf-8"),
                    pending["token"].encode("utf-8")
                )
            ):
                return render_mock_form(
                    values,
                    error=(
                        "Duplicate confirmation is invalid or outdated. "
                        "Select Save Mock to review the result again."
                    ),
                    status=409
                )

        try:
            institute_name, mock_data = validate_mock_form(
                values
            )

        except ValueError as error:

            return render_mock_form(
                values,
                error=str(error),
                status=400
            )

        duplicate_matches = []
        fingerprint = None

        try:
            with closing(connect_db(db_path)) as conn:

                with conn:
                    conn.execute("BEGIN IMMEDIATE")

                    mock_data["institute_id"] = (
                        get_or_create_institute(
                            conn,
                            institute_name
                        )
                    )

                    try:
                        create_mock(
                            conn,
                            mock_data,
                            section_maxima=section_maxima,
                            confirm_format=True
                        )

                    except DuplicateMockError as duplicate:

                        duplicate_matches = prepare_mocks(
                            [
                                get_mock(conn, mock_id)
                                for mock_id in duplicate.existing_ids
                            ],
                            pattern=pattern
                        )

                        fingerprint = duplicate_fingerprint(
                            mock_data,
                            duplicate_matches
                        )

                        if not confirmation_tokens:
                            raise

                        if pending.get("fingerprint") != fingerprint:
                            raise StaleDuplicateConfirmation

                        create_mock(
                            conn,
                            mock_data,
                            section_maxima=section_maxima,
                            confirm_format=True,
                            allow_duplicate=True
                        )

                    else:

                        if confirmation_tokens:

                            # Original duplicate no longer exists.
                            # Roll back and require a new submission.
                            raise StaleDuplicateConfirmation

        except DuplicateMockError:

            token = secrets.token_urlsafe(32)

            session["pending_duplicate_mock"] = {
                "token": token,
                "fingerprint": fingerprint
            }

            return render_mock_form(
                values,
                error=(
                    "A probable duplicate mock exists. "
                    "No new result was saved."
                ),
                status=409,
                duplicate_token=token,
                duplicate_matches=duplicate_matches
            )

        except StaleDuplicateConfirmation:

            return render_mock_form(
                values,
                error=(
                    "The submitted mock or matching records have changed. "
                    "Select Save Mock to review the result again."
                ),
                status=409
            )

        except ValueError:

            return render_mock_form(
                values,
                error="The mock data is invalid. Review your entries.",
                status=400
            )

        except sqlite3.Error:

            app.logger.exception("Unable to save mock result.")

            return render_mock_form(
                values,
                error="Unable to save mock result. Please try again.",
                status=503
            )

        return redirect(
            url_for("mock_history"),
            code=303
        )

    def parse_comparison_ids(values):

        if (
            len(values) != 2
            or any(
                not value.isascii()
                or not value.isdecimal()
                or len(value) > 19
                for value in values
            )
        ):
            raise ValueError(
                "Select exactly two different valid mock IDs."
            )

        ids = [int(value) for value in values]

        if (
            ids[0] == ids[1]
            or any(
                not 1 <= mock_id <= MAX_SQLITE_ID
                for mock_id in ids
            )
        ):
            raise ValueError(
                "Select exactly two different valid mock IDs."
            )

        return ids

    @app.get("/mocks")
    def mock_history():

        filters = {
            name: request.args.get(name, "").strip()
            for name in HISTORY_QUERY_FIELDS
            if name != "sort"
        }

        try:
            with closing(connect_db(db_path)) as conn:
                with conn:
                    conn.execute("BEGIN")

                    records = list_mocks(conn)
                    institutes = list_institutes(conn)

                    goal_profiles = {
                        scope: get_current_goals(
                            conn,
                            pattern["id"],
                            goal_scope=scope
                        )
                        for scope in GOAL_SCOPES
                    }

                    goals = goal_profiles["General"]

            mocks = prepare_mocks(
                records,
                pattern=pattern
            )

            goal_total = goal_summary(
                [],
                goals,
                pattern=pattern,
                defaults=get_analysis_defaults(knowledge)
            )["goal_total"]

            for mock in mocks:

                evaluation = evaluate_mock_goal(
                    mock,
                    goal_profiles,
                    pattern=pattern
                )

                applicable_goal = evaluation["goals"]

                mock.update(
                    goal_total=evaluation["goal_total"],
                    goal_scope=(
                        applicable_goal["goal_scope"]
                        if applicable_goal is not None else None
                    ),
                    goal_gap=evaluation["signed_gap"],
                    goal_attainment=evaluation["attainment_percent"]
                )

        except (sqlite3.Error, ValueError):

            app.logger.exception("Unable to load mock history.")

            return render_template(
                "placeholder.html",
                page_title="Mock History",
                placeholder_message=(
                    "Unable to load mock history. Please try again."
                )
            ), 503

        total_count = len(mocks)

        all_mock_ids = {
            mock["id"]
            for mock in mocks
        }

        institute_ids = {
            str(institute["id"])
            for institute in institutes
        }

        difficulties = ("Easy", "Medium", "Hard")
        recent_options = ("3", "5", "10")

        sort_options = {
            "newest": "Newest first",
            "oldest": "Oldest first",
            "highest": "Highest score",
            "lowest": "Lowest score"
        }

        sort_order = request.args.get("sort", "newest").strip() or "newest"

        date_from = filters["date_from"]
        date_to = filters["date_to"]

        filter_error = None

        if (
            any(
                len(request.args.getlist(name)) > 1
                for name in filters
            )
            or len(request.args.getlist("sort")) > 1
            or sort_order not in sort_options
            or (
                filters["institute"]
                and filters["institute"] not in institute_ids
            )
            or (
                filters["difficulty"]
                and filters["difficulty"] not in difficulties
            )
            or (
                filters["recent"]
                and filters["recent"] not in recent_options
            )
        ):
            filter_error = (
                "Invalid history filters. Select valid filter options "
                "and submit each filter only once."
            )

        if filter_error is None:

            try:
                for value in (date_from, date_to):

                    if value and date.fromisoformat(value).isoformat() != value:
                        raise ValueError("Invalid date format.")

            except ValueError:
                filter_error = (
                    "Invalid date range. Enter valid dates in YYYY-MM-DD format."
                )

            else:
                if date_from and date_to and date_from > date_to:
                    filter_error = (
                        "From date must be on or before To date."
                    )

        if filter_error:
            mocks = []

        else:
            search = filters["q"].casefold()

            if search:
                mocks = [
                    mock for mock in mocks
                    if (
                        search in mock["mock_name"].casefold()
                        or search in mock["institute_name"].casefold()
                    )
                ]

            if filters["institute"]:
                mocks = [
                    mock for mock in mocks
                    if str(mock["institute_id"]) == filters["institute"]
                ]

            if filters["difficulty"]:
                mocks = [
                    mock for mock in mocks
                    if mock["difficulty"] == filters["difficulty"]
                ]

            if date_from:
                mocks = [
                    mock for mock in mocks
                    if mock["test_date"] >= date_from
                ]

            if date_to:
                mocks = [
                    mock for mock in mocks
                    if mock["test_date"] <= date_to
                ]

            if filters["recent"]:
                recent_count = int(filters["recent"])
                mocks = mocks[-recent_count:]

        if sort_order == "oldest":
            display_mocks = list(mocks)

        else:
            display_mocks = list(reversed(mocks))

            if sort_order in ("highest", "lowest"):
                display_mocks.sort(
                    key=lambda mock: mock["total"],
                    reverse=(sort_order == "highest")
                )

        comparison = None
        comparison_error = None
        comparison_status = 200

        comparison_values = request.args.getlist("compare")

        if comparison_values and not filter_error:

            try:
                selected_ids = parse_comparison_ids(
                    comparison_values
                )

            except ValueError as error:

                comparison_error = str(error)
                comparison_status = 400

            else:

                if any(
                    mock_id not in all_mock_ids
                    for mock_id in selected_ids
                ):
                    comparison_error = (
                        "Selected mock result not found."
                    )

                    comparison_status = 404

                else:

                    visible = {
                        mock["id"]: mock
                        for mock in display_mocks
                    }

                    if any(
                        mock_id not in visible
                        for mock_id in selected_ids
                    ):
                        comparison_error = (
                            "Selected mocks are not in the current filtered results."
                        )

                        comparison_status = 400

                    else:

                        try:

                            comparison = compare_mocks_with_profiles(
                                [
                                    visible[mock_id]
                                    for mock_id in selected_ids
                                ],
                                goal_profiles,
                                pattern=pattern
                            )

                        except ValueError:

                            app.logger.exception(
                                "Unable to compare mock results."
                            )

                            comparison_error = (
                                "Unable to compare mock results. "
                                "Please try again."
                            )

                            comparison_status = 503

        comparison_back_url = url_for(
            "mock_history",
            **{
                name: request.args.get(name)
                for name in HISTORY_QUERY_FIELDS
                if request.args.getlist(name)
            }
        )

        return render_template(
            "history.html",
            page_title="Mock History",
            mocks=display_mocks,
            result_count=len(mocks),
            total_count=total_count,
            filters=filters,
            filters_active=any(filters.values()),
            institutes=institutes,
            difficulties=difficulties,
            recent_options=recent_options,
            sort_options=sort_options,
            sort_order=sort_order,
            filter_error=filter_error,
            goal_total=goal_total,
            comparison=comparison,
            comparison_error=comparison_error,
            comparison_back_url=comparison_back_url,
            max_total=pattern["value"]["marks"]
        ), 400 if filter_error else comparison_status

    @app.get("/mocks/<int:mock_id>")
    def mock_detail(mock_id):

        try:
            record = None

            if 1 <= mock_id <= MAX_SQLITE_ID:

                with closing(connect_db(db_path)) as conn:

                    with conn:

                        conn.execute("BEGIN")

                        record = get_mock(conn, mock_id)

                        if record is not None:

                            goal_profiles = {
                                scope: get_current_goals(
                                    conn,
                                    pattern["id"],
                                    goal_scope=scope
                                )
                                for scope in GOAL_SCOPES
                            }

            if record is None:

                return render_template(
                    "placeholder.html",
                    page_title="Mock Details",
                    placeholder_message="Mock result not found."
                ), 404

            evaluation = evaluate_mock_goal(
                record,
                goal_profiles,
                pattern=pattern
            )

        except (sqlite3.Error, ValueError):

            app.logger.exception(
                "Unable to load mock details."
            )

            return render_template(
                "placeholder.html",
                page_title="Mock Details",
                placeholder_message=(
                    "Unable to load mock details. Please try again."
                )
            ), 503

        mock = evaluation["mock"]
        goal = evaluation["goals"]

        sections = []

        for section, metrics in evaluation["sections"].items():

            sections.append({
                "code": section.lower(),
                "name": SECTION_NAMES[section],
                "marks": metrics["marks"],
                "maximum": metrics["maximum_marks"],
                "target": metrics["target"],
                "gap": metrics["signed_gap"],
                "attainment": metrics["attainment_percent"]
            })

        return render_template(
            "mock_detail.html",
            page_title="Mock Details",
            record_mock_id=mock["id"],
            mock=mock,
            sections=sections,
            exam_year=pattern["exam_year"],
            max_total=pattern["value"]["marks"],
            goal_scope=(
                None if goal is None else goal["goal_scope"]
            ),
            goal_total=evaluation["goal_total"],
            goal_gap=evaluation["signed_gap"],
            goal_attainment=evaluation["attainment_percent"]
        )

    # Keep edit confirmations server-side so a used token cannot be replayed
    # by restoring an earlier session cookie.
    pending_edit_confirmations = {}

    @app.route("/mocks/<int:mock_id>/edit", methods=["GET", "POST"])
    def edit_mock(mock_id):

        try:
            record = None

            if 1 <= mock_id <= MAX_SQLITE_ID:

                with closing(connect_db(db_path)) as conn:
                    record = get_mock(conn, mock_id)

            if record is None:
                return render_template(
                    "placeholder.html",
                    page_title="Edit Mock",
                    placeholder_message="Mock result not found."
                ), 404

            mock = prepare_mocks(
                [record],
                pattern=pattern
            )[0]

        except (sqlite3.Error, ValueError):

            app.logger.exception(
                "Unable to load mock for editing."
            )

            return render_template(
                "placeholder.html",
                page_title="Edit Mock",
                placeholder_message=(
                    "Unable to load mock for editing. Please try again."
                )
            ), 503

        if request.method == "GET":

            values = {
                field: str(mock[field])
                for field in (
                    "mock_name",
                    "institute_name",
                    "test_date",
                    "difficulty",
                    *mark_fields,
                    "notes"
                )
            }

            values["confirm_format"] = "1"

            return render_mock_form(
                values,
                edit_mock_id=mock_id
            )

        values = {
            field: request.form.get(field, "")
            for field in mock_fields
        }

        if not valid_csrf_token():
            return render_mock_form(
                values,
                edit_mock_id=mock_id,
                error="Invalid form token. Reload the form and try again.",
                status=403
            )

        confirmation_tokens = request.form.getlist(
            "duplicate_token"
        )

        session_key = session["csrf_token"]

        pending = pending_edit_confirmations.pop(
            session_key,
            None
        )

        if confirmation_tokens and (
            len(confirmation_tokens) != 1
            or pending is None
            or pending["mock_id"] != mock_id
            or not secrets.compare_digest(
                confirmation_tokens[0].encode("utf-8"),
                pending["token"].encode("utf-8")
            )
        ):
            return render_mock_form(
                values,
                edit_mock_id=mock_id,
                error=(
                    "Duplicate confirmation is invalid or outdated. "
                    "Select Save Changes to review the result again."
                ),
                status=409
            )

        try:
            institute_name, mock_data = validate_mock_form(values)

        except ValueError as error:
            return render_mock_form(
                values,
                edit_mock_id=mock_id,
                error=str(error),
                status=400
            )

        duplicate_matches = []
        fingerprint = None

        try:

            with closing(connect_db(db_path)) as conn:
                with conn:

                    conn.execute("BEGIN IMMEDIATE")

                    current = get_mock(conn, mock_id)

                    if current is None:
                        raise LookupError(
                            "Mock test does not exist."
                        )

                    mock_data["institute_id"] = get_or_create_institute(
                        conn,
                        institute_name
                    )

                    try:
                        update_mock(
                            conn,
                            mock_id,
                            mock_data,
                            section_maxima=section_maxima,
                            confirm_format=True
                        )

                    except DuplicateMockError as duplicate:

                        duplicate_matches = prepare_mocks(
                            [
                                get_mock(conn, matching_id)
                                for matching_id in duplicate.existing_ids
                            ],
                            pattern=pattern
                        )

                        fingerprint = duplicate_fingerprint(
                            {
                                "target": dict(current),
                                "changes": mock_data
                            },
                            duplicate_matches
                        )

                        if not confirmation_tokens:
                            raise

                        if pending["fingerprint"] != fingerprint:
                            raise StaleDuplicateConfirmation

                        update_mock(
                            conn,
                            mock_id,
                            mock_data,
                            section_maxima=section_maxima,
                            confirm_format=True,
                            allow_duplicate=True
                        )

                    else:

                        if confirmation_tokens:

                            # Match disappeared: undo the update.
                            raise StaleDuplicateConfirmation

        except DuplicateMockError:

            token = secrets.token_urlsafe(32)

            pending_edit_confirmations[session_key] = {
                "mock_id": mock_id,
                "token": token,
                "fingerprint": fingerprint
            }

            return render_mock_form(
                values,
                edit_mock_id=mock_id,
                error=(
                    "A probable duplicate mock exists. "
                    "No changes were saved."
                ),
                status=409,
                duplicate_token=token,
                duplicate_matches=duplicate_matches
            )

        except StaleDuplicateConfirmation:

            return render_mock_form(
                values,
                edit_mock_id=mock_id,
                error=(
                    "The submitted changes or matching records have changed. "
                    "Select Save Changes to review the result again."
                ),
                status=409
            )

        except LookupError:

            return render_template(
                "placeholder.html",
                page_title="Edit Mock",
                placeholder_message="Mock result not found."
            ), 404

        except ValueError:

            return render_mock_form(
                values,
                edit_mock_id=mock_id,
                error="The mock data is invalid. Review your entries.",
                status=400
            )

        except sqlite3.Error:

            app.logger.exception(
                "Unable to save mock changes."
            )

            return render_mock_form(
                values,
                edit_mock_id=mock_id,
                error="Unable to save mock changes. Please try again.",
                status=503
            )

        return redirect(
            url_for("mock_detail", mock_id=mock_id),
            code=303
        )
    @app.post("/mocks/<int:mock_id>/delete")
    def remove_mock(mock_id):

        def delete_error(message, status):

            return render_template(
                "placeholder.html",
                page_title="Delete Mock",
                placeholder_message=message
            ), status

        if not 1 <= mock_id <= MAX_SQLITE_ID:
            return delete_error(
                "Mock result not found.",
                404
            )

        if not valid_csrf_token():
            return delete_error(
                "Invalid form token. Reopen Mock Details and try again.",
                403
            )

        if request.form.getlist("confirm_delete") != ["1"]:
            return delete_error(
                "Explicit deletion confirmation is required.",
                400
            )

        versions = request.form.getlist("record_updated_at")

        if (
            request.form.getlist("record_mock_id") != [str(mock_id)]
            or len(versions) != 1
            or not versions[0]
        ):
            return delete_error(
                "Invalid deletion request. Reopen Mock Details and try again.",
                400
            )

        try:

            with closing(connect_db(db_path)) as conn:
                with conn:

                    conn.execute("BEGIN IMMEDIATE")

                    record = get_mock(conn, mock_id)

                    if record is None:
                        raise LookupError("Mock result not found.")

                    if record["updated_at"] != versions[0]:
                        return delete_error(
                            "This mock has changed. Reopen Mock Details "
                            "and review the result before deleting.",
                            409
                        )

                    delete_mock(
                        conn,
                        mock_id,
                        confirm_delete=True
                    )

        except LookupError:

            return delete_error(
                "Mock result not found.",
                404
            )

        except ValueError:

            return delete_error(
                "Invalid deletion request. Reopen Mock Details and try again.",
                400
            )

        except sqlite3.Error:

            app.logger.exception("Unable to delete mock.")

            return delete_error(
                "Unable to delete mock. Please try again.",
                503
            )

        return redirect(
            url_for("mock_history"),
            code=303
        )

    @app.get("/analytics")
    def analytics_page():

        filters = {
            name: request.args.get(name, "").strip()
            for name in ANALYTICS_FILTER_FIELDS
        }

        tab = (
            request.args.get("tab", "overall").strip()
            or "overall"
        )

        try:

            with closing(connect_db(db_path)) as conn:

                with conn:

                    conn.execute("BEGIN")

                    records = list_mocks(conn)
                    institutes = list_institutes(conn)

                    goal_profiles = (
                        {
                            scope: get_current_goals(
                                conn,
                                pattern["id"],
                                goal_scope=scope
                            )
                            for scope in GOAL_SCOPES
                        }
                        if tab == "overall" else None
                    )

            mocks = prepare_mocks(
                [
                    record for record in records
                    if record["pattern_id"] == pattern["id"]
                ],
                pattern=pattern
            )

        except (sqlite3.Error, ValueError):

            app.logger.exception(
                "Unable to load analytics."
            )

            return render_template(
                "placeholder.html",
                page_title="Analytics",
                placeholder_message=(
                    "Unable to load analytics. Please try again."
                )
            ), 503

        total_count = len(mocks)

        institute_ids = {
            str(row["id"])
            for row in institutes
        }

        difficulties = (
            "Easy", "Medium", "Hard"
        )

        recent_options = (
            "3", "5", "10"
        )

        filter_error = None

        if (
            tab not in ANALYTICS_TABS
            or any(
                len(request.args.getlist(name)) > 1
                for name in (
                    *ANALYTICS_FILTER_FIELDS, "tab"
                )
            )
            or (
                filters["institute"]
                and filters["institute"] not in institute_ids
            )
            or (
                filters["difficulty"]
                and filters["difficulty"] not in difficulties
            )
            or (
                filters["recent"]
                and filters["recent"] not in recent_options
            )
        ):

            filter_error = (
                "Invalid analytics filter or tab selection."
            )

        date_from = filters["date_from"]
        date_to = filters["date_to"]

        if filter_error is None:

            try:

                for value in (date_from, date_to):

                    if (
                        value
                        and date.fromisoformat(value).isoformat() != value
                    ):
                        raise ValueError("Invalid date format.")

            except ValueError:

                filter_error = (
                    "Enter valid dates in YYYY-MM-DD format."
                )

            else:

                if (
                    date_from
                    and date_to
                    and date_from > date_to
                ):

                    filter_error = (
                        "From date must be on or before To date."
                    )

        if tab not in ANALYTICS_TABS:
            tab = "overall"

        if filter_error:

            mocks = []
            active_filters = {}

        else:

            if filters["institute"]:

                mocks = [
                    row for row in mocks
                    if str(row["institute_id"]) == filters["institute"]
                ]

            if filters["difficulty"]:

                mocks = [
                    row for row in mocks
                    if row["difficulty"] == filters["difficulty"]
                ]

            if date_from:

                mocks = [
                    row for row in mocks
                    if row["test_date"] >= date_from
                ]

            if date_to:

                mocks = [
                    row for row in mocks
                    if row["test_date"] <= date_to
                ]

            # prepare_mocks has already sorted
            # by test date and ID.

            if filters["recent"]:

                mocks = mocks[
                    -int(filters["recent"]):
                ]

            active_filters = {
                name: value
                for name, value in filters.items()
                if value
            }

        analytics_return_query = dict(active_filters)

        if not filter_error and request.args.get("tab"):

            analytics_return_query["tab"] = tab

        today = date.today()

        preset_base = {
            "tab": tab,
            **{
                name: value
                for name, value in active_filters.items()
                if name not in ("date_from", "date_to")
            }
        }

        date_presets = {
            days: {
                **preset_base,
                "date_from": (
                    today - timedelta(days=days - 1)
                ).isoformat(),
                "date_to": today.isoformat()
            }
            for days in (30, 90)
        }

        date_range = (
            (
                mocks[0]["test_date"],
                mocks[-1]["test_date"]
            )
            if mocks else None
        )

        overall_metrics = None
        goal_progress = None
        chart_data = None

        if tab == "overall" and not filter_error:

            try:
                defaults = get_analysis_defaults(knowledge)

                overall_metrics = {
                    "window": defaults["window"],

                    "summary": overall_summary(
                        mocks,
                        pattern=pattern,
                        defaults=defaults
                    ),

                    "variability": variability_summary(
                        mocks,
                        pattern=pattern,
                        defaults=defaults
                    ),

                    "change": adjacent_block_change(
                        mocks,
                        pattern=pattern,
                        defaults=defaults
                    )
                }

                general_target = goal_summary(
                    [],
                    goal_profiles["General"],
                    pattern=pattern,
                    defaults=defaults
                )["goal_total"]

                goal_progress = combined_goal_summary(
                    mocks,
                    goal_profiles,
                    pattern=pattern,
                    defaults=defaults
                )

                chart_data = build_score_trend(
                    mocks,
                    goal_profiles,
                    pattern=pattern,
                    defaults=defaults,
                    general_target=general_target
                )

            except ValueError:

                app.logger.exception(
                    "Unable to calculate overall analytics."
                )

                return render_template(
                    "placeholder.html",
                    page_title="Analytics",
                    placeholder_message=(
                        "Unable to calculate overall analytics. "
                        "Please try again."
                    )
                ), 503

        return render_template(
            "analytics.html",
            page_title="Analytics",
            analytics_tabs=ANALYTICS_TABS,
            active_tab=tab,
            filters=filters,
            active_filters=active_filters,
            analytics_return_query=analytics_return_query,
            filter_error=filter_error,
            institutes=institutes,
            difficulties=difficulties,
            recent_options=recent_options,
            total_count=total_count,
            selected_count=len(mocks),
            selected_mocks=mocks,
            overall_metrics=overall_metrics,
            goal_progress=goal_progress,
            chart_data=chart_data,
            date_range=date_range,
            date_presets=date_presets,
            all_dates_query=preset_base,
            max_total=pattern["value"]["marks"]
        ), 400 if filter_error else 200

    def render_goals_page(
        values=None,
        error=None,
        status=200,
        saved=False,
        profile="General"
    ):
        try:
            with closing(connect_db(db_path)) as conn:
                with conn:
                    conn.execute("BEGIN")

                    records = list_mocks(conn)

                    versions = list_goal_versions(
                        conn,
                        pattern["id"],
                        goal_scope=profile
                    )

                    goal = versions[0] if versions else None

                    fallback_goal = None

                    if profile != "General":

                        records = [
                            record for record in records
                            if record["difficulty"] == profile
                        ]

                        if goal is None:
                            fallback_goal = get_current_goals(
                                conn,
                                pattern["id"],
                                goal_scope="General"
                            )

            defaults = get_analysis_defaults(knowledge)

            summary = section_summary(
                records,
                goal,
                pattern=pattern,
                defaults=defaults
            )

            goal_total = goal_summary(
                [],
                goal,
                pattern=pattern,
                defaults=defaults
            )["goal_total"]

        except (sqlite3.Error, ValueError):
            app.logger.exception("Unable to load goals.")

            return render_template(
                "placeholder.html",
                page_title="Goals",
                placeholder_message=(
                    "Unable to load goals. Please try again."
                )
            ), 503

        max_total = pattern["value"]["marks"]

        goal_history = []

        for version in versions:

            total = sum(
                version[f"{code.lower()}_target"]
                for code in section_maxima
            )

            goal_history.append({
                **dict(version),
                "total": total,
                "percent": 100 * total / max_total
            })

        sections = []

        for code, metrics in summary["sections"].items():

            target = metrics["target"]
            recent_mean = metrics["recent_mean"]

            sections.append({
                "code": code.lower(),
                "name": SECTION_NAMES[code],
                "maximum": metrics["maximum_marks"],
                "target": target,
                "recent_mean": recent_mean,
                "gap": (
                    None
                    if target is None or recent_mean is None
                    else recent_mean - target
                )
            })

        return render_template(
            "goals.html",
            page_title="Goals",
            goal_profile=profile,
            goal_profiles=GOAL_SCOPES,
            fallback_goal=fallback_goal,
            fallback_total=(
                sum(
                    fallback_goal[f"{code.lower()}_target"]
                    for code in section_maxima
                )
                if fallback_goal is not None else None
            ),
            summary=summary,
            goal_history=goal_history,
            sections=sections,
            goal_total=goal_total,
            goal_percent=(
                None
                if goal_total is None
                else 100 * goal_total / max_total
            ),
            max_total=max_total,
            exam_year=pattern["exam_year"],
            window=defaults["window"],
            form_values=values,
            error=error,
            saved=saved
        ), status

    @app.route("/goals", methods=["GET", "POST"])
    def goals_page():

        profiles = request.args.getlist("profile")

        if not profiles:
            profile = "General"

        elif len(profiles) == 1 and profiles[0] in GOAL_SCOPES:
            profile = profiles[0]

        else:
            return render_template(
                "placeholder.html",
                page_title="Goals",
                placeholder_message="Invalid goal profile."
            ), 400

        if request.method == "GET":

            saved = session.get("goals_saved") == profile

            if saved:
                session.pop("goals_saved", None)

            return render_goals_page(
                saved=saved,
                profile=profile
            )

        scopes = request.form.getlist("goal_scope")

        if (
            request.form.getlist("profile")
            or (scopes and scopes != [profile])
            or (profile != "General" and not scopes)
        ):

            return render_goals_page(
                error=(
                    "Invalid goal profile submission. "
                    "Reload the form and try again."
                ),
                status=400,
                profile=profile
            )

        target_fields = {
            f"{code.lower()}_target": maximum
            for code, maximum in section_maxima.items()
        }

        values = {
            field: request.form.get(field, "")
            for field in target_fields
        }

        if not valid_csrf_token():

            return render_goals_page(
                values=values,
                error=(
                    "Invalid form token. "
                    "Reload the form and try again."
                ),
                status=403,
                profile=profile
            )

        targets = {}
        errors = []

        for field, maximum in target_fields.items():

            label = field.replace("_", " ").upper()

            if len(request.form.getlist(field)) != 1:

                errors.append(
                    f"Provide exactly one value for {label}."
                )

                continue

            value = values[field]

            try:

                target = (
                    int(value)
                    if value.isascii() and value.isdecimal()
                    else -1
                )

            except ValueError:

                target = -1

            if not 0 <= target <= maximum:

                errors.append(
                    f"{label} must be a whole number "
                    f"from 0 to {maximum}."
                )

            else:

                targets[field] = target

        if errors:

            return render_goals_page(
                values=values,
                error=" ".join(errors),
                status=400,
                profile=profile
            )

        try:

            with closing(connect_db(db_path)) as conn:

                with conn:

                    save_goals(
                        conn,
                        {
                            "pattern_id": pattern["id"],
                            **targets
                        },
                        section_maxima=section_maxima,
                        goal_scope=profile
                    )

        except (sqlite3.Error, ValueError):

            app.logger.exception("Unable to save goals.")

            return render_goals_page(
                values=values,
                error=(
                    "Unable to save goals. Please try again."
                ),
                status=503,
                profile=profile
            )

        session["goals_saved"] = profile

        return redirect(
            url_for("goals_page") if profile == "General"
            else url_for("goals_page", profile=profile),
            code=303
        )

    pending_restore_confirmations = {}

    def render_backup_page(
        *,
        preview=None,
        restore_token=None,
        error=None,
        status=200,
        restore_notice=None
    ):

        try:

            backups = list_backups(
                backup_directory(db_path)
            )

        except (OSError, ValueError):

            app.logger.warning(
                "Unable to list backups."
            )

            backups = []
            preview = None
            restore_token = None

            error = (
                "Unable to list backups. Please try again."
                if error is None
                else error + " Unable to list backups."
            )

            status = 503

        return render_template(
            "backup_preview.html",
            page_title="Data backups",
            backups=backups,
            preview=preview,
            error=error,
            restore_token=restore_token,
            restore_notice=restore_notice,
            goal_profiles=GOAL_SCOPES,
            max_total=pattern["value"]["marks"]
        ), status

    @app.get("/settings/backups")
    def backup_preview_page():

        key = get_csrf_token()

        # Only the latest preview in this browser
        # session can be confirmed.
        pending_restore_confirmations.pop(key, None)

        names = request.args.getlist("backup")

        if (
            any(
                field != "backup"
                for field in request.args
            )
            or len(names) > 1
        ):

            return render_backup_page(
                error="Invalid backup selection.",
                status=400
            )

        notice = session.pop("restore_notice", None)

        if not names:

            return render_backup_page(
                restore_notice=notice
            )

        try:

            preview = preview_restore(
                db_path,
                names[0],
                pattern_id=pattern["id"],
                section_maxima=section_maxima
            )

        except InvalidBackupError:

            return render_backup_page(
                error=(
                    "Selected backup is invalid, "
                    "incompatible, or not standalone."
                ),
                status=422
            )

        except FileNotFoundError:

            return render_backup_page(
                error="Selected backup not found.",
                status=404
            )

        except ValueError:

            return render_backup_page(
                error="Invalid backup selection.",
                status=400
            )

        except (
            sqlite3.Error,
            OSError,
            RuntimeError,
            TypeError
        ):

            app.logger.warning(
                "Unable to read restore preview."
            )

            return render_backup_page(
                error="Unable to prepare restore preview.",
                status=503
            )

        now = monotonic()

        for old_key, pending in list(
            pending_restore_confirmations.items()
        ):

            if pending["expires_at"] <= now:

                del pending_restore_confirmations[old_key]

        if len(pending_restore_confirmations) >= 64:

            del pending_restore_confirmations[
                next(iter(pending_restore_confirmations))
            ]

        token = secrets.token_urlsafe(32)

        pending_restore_confirmations[key] = {
            "token": token,
            "backup": preview["backup"]["name"],
            "current_fingerprint": (
                preview["current"]["fingerprint"]
            ),
            "backup_fingerprint": (
                preview["snapshot"]["fingerprint"]
            ),
            "expires_at": now + 900
        }

        return render_backup_page(
            preview=preview,
            restore_token=token
        )

    def invalidate_pre_restore_forms():

        nonlocal form_epoch

        form_epoch = secrets.token_hex(16)

        pending_restore_confirmations.clear()
        pending_edit_confirmations.clear()

    @app.post("/settings/backups/restore")
    def restore_backup():

        if not valid_csrf_token():

            return render_backup_page(
                error=(
                    "Invalid form token. "
                    "Open a fresh restore preview."
                ),
                status=403
            )

        required = {
            "csrf_token",
            "backup",
            "restore_token",
            "confirm_restore"
        }

        if (
            set(request.form) != required
            or any(
                len(request.form.getlist(field)) != 1
                for field in required
            )
            or request.form.getlist(
                "confirm_restore"
            ) != ["RESTORE"]
        ):

            return render_backup_page(
                error=(
                    "Explicit restore confirmation is required. "
                    "Open a fresh preview."
                ),
                status=400
            )

        key = session["csrf_token"]

        pending = pending_restore_confirmations.pop(
            key,
            None
        )

        token = request.form["restore_token"]

        if (
            pending is None
            or pending["expires_at"] <= monotonic()
            or pending["backup"] != request.form["backup"]
            or not secrets.compare_digest(
                token.encode("utf-8"),
                pending["token"].encode("utf-8")
            )
        ):

            return render_backup_page(
                error=(
                    "Restore confirmation is invalid or outdated. "
                    "Open a fresh preview."
                ),
                status=409
            )

        session.pop("restore_notice", None)

        options = {
            "pattern_id": pattern["id"],
            "section_maxima": section_maxima
        }

        try:

            result = restore_db(
                db_path,
                pending["backup"],
                **options,
                expected_current_fingerprint=(
                    pending["current_fingerprint"]
                ),
                expected_backup_fingerprint=(
                    pending["backup_fingerprint"]
                ),
                confirm_restore=True
            )

        except RestoreConflictError:

            return render_backup_page(
                error=(
                    "Current data or the selected backup changed. "
                    "Open a fresh preview."
                ),
                status=409
            )

        except InvalidBackupError:

            return render_backup_page(
                error=(
                    "Selected backup is invalid, "
                    "incompatible, or not standalone."
                ),
                status=422
            )

        except FileNotFoundError:

            return render_backup_page(
                error="Selected backup not found.",
                status=404
            )

        except ValueError:

            return render_backup_page(
                error="Invalid backup selection.",
                status=400
            )

        except RestoreFailedError as error:

            invalidate_pre_restore_forms()

            app.logger.exception(
                "Database restoration did not complete."
            )

            message = (
                "Restoration did not complete. "
                "Review current data before retrying."
            )

            if error.recovery_path is not None:

                message += (
                    " Recovery backup retained: "
                    f"{error.recovery_path.name}."
                )

            return render_backup_page(
                error=message,
                status=503
            )

        except (
            sqlite3.Error,
            OSError,
            RuntimeError,
            TypeError
        ):

            invalidate_pre_restore_forms()

            app.logger.exception(
                "Unable to complete restoration."
            )

            return render_backup_page(
                error=(
                    "Unable to complete restoration. "
                    "Review current data before retrying."
                ),
                status=503
            )

        invalidate_pre_restore_forms()

        recovery_name = result["recovery_path"].name

        try:

            reopened = preview_restore(
                db_path,
                recovery_name,
                **options
            )

            if (
                reopened["current"]["fingerprint"]
                != result["restored"]["fingerprint"]
                or reopened["snapshot"]["fingerprint"]
                != pending["current_fingerprint"]
            ):

                raise RuntimeError(
                    "Reopened database or recovery "
                    "fingerprint differs."
                )

        except (
            sqlite3.Error,
            OSError,
            RuntimeError,
            ValueError,
            TypeError
        ):

            app.logger.exception(
                "Post-restore verification failed."
            )

            return render_backup_page(
                error=(
                    "Restoration returned, but the application "
                    "could not verify the reopened database. "
                    "Recovery backup retained: "
                    f"{recovery_name}. "
                    "Stop and review current data before retrying."
                ),
                status=503
            )

        session["restore_notice"] = {
            "backup": pending["backup"],
            "recovery": recovery_name,
            "migrated": result["migrated"]
        }

        return redirect(
            url_for("backup_preview_page"),
            code=303
        )

    def render_settings(
        error=None,
        status=200,
        manual_backup_notice=None
    ):

        return render_template(
            "settings.html",
            page_title="Settings",
            error=error,
            manual_backup_notice=manual_backup_notice,
            shutdown_available=app.config["SHUTDOWN_AVAILABLE"],
            database_path=str(db_path.resolve()),
            backups_path=str(backup_directory(db_path)),
            preferences_path=str(
                theme_manager.settings_path.resolve()
            ),
            schema_version=SCHEMA_VERSION,
            exam_pattern=pattern,
            section_maxima=section_maxima
        ), status

    @app.post("/settings/backups/manual")
    def create_manual_backup():

        if not valid_csrf_token():

            return render_settings(
                error=(
                    "Invalid form token. "
                    "Reload Settings and try again."
                ),
                status=403
            )

        if (
            set(request.form) != {"csrf_token"}
            or set(request.args)
        ):

            return render_settings(
                error="Invalid manual backup request.",
                status=400
            )

        session.pop("manual_backup_notice", None)

        try:

            path = backup_db(
                db_path,
                pattern_id=pattern["id"],
                section_maxima=section_maxima,
                category="manual"
            )

        except (
            sqlite3.Error,
            OSError,
            RuntimeError,
            ValueError
        ):

            app.logger.exception(
                "Unable to create a verified manual backup."
            )

            return render_settings(
                error=(
                    "Unable to create a verified backup. "
                    "Check available disk space and folder "
                    "permissions, then try again."
                ),
                status=503
            )

        session["manual_backup_notice"] = path.name

        return redirect(
            url_for("settings_page"),
            code=303
        )

    @app.post("/settings/shutdown")
    def shutdown_application():

        if not valid_csrf_token():
            return render_settings(
                error=(
                    "Invalid form token. "
                    "Reload Settings and try again."
                ),
                status=403
            )

        if (
            set(request.form) != {
                "csrf_token",
                "confirm_exit"
            }
            or set(request.args)
            or request.form.getlist(
                "confirm_exit"
            ) != ["yes"]
        ):
            return render_settings(
                error=(
                    "Confirm that you want "
                    "to exit the application."
                ),
                status=400
            )

        if not app.config["SHUTDOWN_AVAILABLE"]:
            return render_settings(
                error=(
                    "Exit using the server terminal "
                    "in this mode."
                ),
                status=503
            )

        response = render_template(
            "shutdown.html"
        )

        shutdown_requested.set()

        return response

    @app.route("/settings", methods=["GET", "POST"])
    def settings_page():

        if request.method == "GET":

            return render_settings(
                manual_backup_notice=session.pop(
                    "manual_backup_notice",
                    None
                )
            )

        if not valid_csrf_token():
            return render_settings(
                error="Invalid form token. Reload Settings and try again.",
                status=403
            )

        selected = request.form.getlist("theme")

        if len(selected) != 1:
            return render_settings(
                error="Invalid theme selection.",
                status=400
            )

        destinations = request.form.getlist("return_to")

        if not destinations:
            destination = "settings_page"

        elif (
            len(destinations) != 1
            or (
                destinations[0] not in dict(NAVIGATION)
                and destinations[0] not in (
                    "mock_detail", "edit_mock", "backup_preview_page"
                )
            )
        ):
            return render_settings(
                error="Invalid return destination.",
                status=400
            )

        else:
            destination = destinations[0]

        return_query = {}

        if destination in ("mock_detail", "edit_mock"):

            ids = request.form.getlist("return_mock_id")

            if (
                len(ids) != 1
                or not ids[0].isascii()
                or not ids[0].isdecimal()
                or len(ids[0]) > 19
                or not 1 <= int(ids[0]) <= MAX_SQLITE_ID
            ):
                return render_settings(
                    error="Invalid return query.",
                    status=400
                )

            return_query["mock_id"] = int(ids[0])

        return_fields = (
            (*ANALYTICS_FILTER_FIELDS, "tab")
            if destination == "analytics_page"
            else HISTORY_QUERY_FIELDS
        )

        allowed_return_fields = {
            f"return_{name}": name
            for name in return_fields
        }

        for field in request.form:

            if field == "return_to" or not field.startswith("return_"):
                continue

            if field == "return_mock_id" and destination in ("mock_detail", "edit_mock"):
                continue

            if (
                field == "return_compare"
                and destination == "mock_history"
            ):

                try:

                    return_query["compare"] = parse_comparison_ids(
                        request.form.getlist(field)
                    )

                except ValueError:

                    return render_settings(
                        error="Invalid return query.",
                        status=400
                    )

                continue

            values = request.form.getlist(field)

            if field == "return_backup":
                if destination != "backup_preview_page" or len(values) != 1:
                    return render_settings(error="Invalid return query.", status=400)

                try:
                    resolve_backup_selection(backup_directory(db_path), values[0])
                except (ValueError, OSError):
                    return render_settings(error="Invalid return query.", status=400)

                return_query["backup"] = values[0]
                continue

            if field == "return_goal_profile":

                if (
                    destination != "goals_page"
                    or len(values) != 1
                    or values[0] not in GOAL_SCOPES
                ):

                    return render_settings(
                        error="Invalid return query.",
                        status=400
                    )

                return_query["profile"] = values[0]

                continue

            if (
                destination not in (
                    "mock_history",
                    "analytics_page"
                )
                or field not in allowed_return_fields
                or len(values) != 1
                or (
                    field == "return_tab"
                    and values[0] not in ANALYTICS_TABS
                )
            ):
                return render_settings(
                    error="Invalid return query.",
                    status=400
                )

            return_query[allowed_return_fields[field]] = values[0]

        try:
            theme_manager.set_theme(selected[0])

        except ValueError:
            return render_settings(
                error="Invalid theme selection.",
                status=400
            )

        except OSError:
            app.logger.exception(
                "Unable to save theme preference."
            )

            return render_settings(
                error="Unable to save theme.",
                status=500
            )

        return redirect(
            url_for(destination, **return_query),
            code=303
        )

    return app


if __name__ == "__main__":
    try:
        app = create_app()

    except KnowledgeValidationError as error:
        print(
            f"Knowledge base validation failed: {error}",
            file=sys.stderr
        )

        raise SystemExit(1)

    except (sqlite3.Error, OSError, ValueError, RuntimeError) as error:
        print(
            f"Application startup failed: {error}",
            file=sys.stderr
        )

        raise SystemExit(1)

    run_server(app, port=8765)