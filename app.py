import sqlite3
import sys
import secrets

from pathlib import Path
from flask import (
    Flask,
    redirect,
    render_template,
    request,
    url_for
)
from waitress import serve

from database import init_db
from knowledge import (
    KnowledgeValidationError,
    get_active_pattern,
    load_knowledge
)
from theme_manager import ThemeManager

APP_VERSION = "0.1.0"

NAVIGATION = (
    ("dashboard", "Dashboard"),
    ("add_mock", "Add Mock"),
    ("mock_history", "Mock History"),
    ("analytics_page", "Analytics"),
    ("goals_page", "Goals"),
    ("settings_page", "Settings")
)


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
    csrf_token = secrets.token_urlsafe(32)

    @app.context_processor
    def shared_layout():
        return {
            "navigation": NAVIGATION,
            "active_theme": theme_manager.get_active_theme(),
            "themes": theme_manager.list_themes(),
            "csrf_token": csrf_token,
            "version": APP_VERSION
        }

    @app.get("/")
    def dashboard():
        return render_template(
            "dashboard.html",
            page_title="Dashboard"
        )

    @app.get("/mocks/add")
    def add_mock():
        return render_template(
            "placeholder.html",
            page_title="Add Mock",
            placeholder_message="Mock test entry is not implemented yet."
        )

    @app.get("/mocks")
    def mock_history():
        return render_template(
            "placeholder.html",
            page_title="Mock History",
            placeholder_message="Mock test history is not implemented yet."
        )

    @app.get("/analytics")
    def analytics_page():
        return render_template(
            "placeholder.html",
            page_title="Analytics",
            placeholder_message="Analytics display is not implemented yet."
        )

    @app.get("/goals")
    def goals_page():
        return render_template(
            "placeholder.html",
            page_title="Goals",
            placeholder_message="Goal management is not implemented yet."
        )

    def render_settings(error=None, status=200):
        return render_template(
            "settings.html",
            page_title="Settings",
            error=error
        ), status

    @app.route("/settings", methods=["GET", "POST"])
    def settings_page():

        if request.method == "GET":
            return render_settings()

        tokens = request.form.getlist("csrf_token")

        if (
            len(tokens) != 1
            or not secrets.compare_digest(
                tokens[0].encode("utf-8"),
                csrf_token.encode("ascii")
            )
        ):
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
            or destinations[0] not in dict(NAVIGATION)
        ):
            return render_settings(
                error="Invalid return destination.",
                status=400
            )

        else:
            destination = destinations[0]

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
            url_for(destination),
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

    print("MBA CET Tracker: http://127.0.0.1:8765")

    serve(
        app,
        host="127.0.0.1",
        port=8765
    )