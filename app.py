import sqlite3
import sys
from pathlib import Path

from flask import Flask, render_template
from waitress import serve

from database import init_db
from knowledge import (
    KnowledgeValidationError,
    get_active_pattern,
    load_knowledge
)


APP_VERSION = "0.1.0"


def create_app(*, db_path=None, knowledge_dir=None):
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

    @app.get("/")
    def dashboard():
        return render_template(
            "dashboard.html",
            version=APP_VERSION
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
            f"Database startup failed: {error}",
            file=sys.stderr
        )

        raise SystemExit(1)

    print("MBA CET Tracker: http://127.0.0.1:8765")

    serve(
        app,
        host="127.0.0.1",
        port=8765
    )