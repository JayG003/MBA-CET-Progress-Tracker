import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from datetime import date, datetime, timezone
from collections.abc import Mapping

SCHEMA_VERSION = 2

GOAL_SCOPES = (
    "General",
    "Easy",
    "Medium",
    "Hard"
)

GOAL_SCOPE_COLUMN = (
    "goal_scope TEXT NOT NULL DEFAULT 'General' "
    "CHECK(goal_scope IN ('General', 'Easy', 'Medium', 'Hard'))"
)

MAX_INSTITUTE_NAME_LENGTH = 120
MAX_MOCK_NAME_LENGTH = 160
MAX_NOTES_LENGTH = 2000
SECTIONS = ("LR", "AR", "QA", "VARC")


def normalize_institute_name(name):
    if not isinstance(name, str):
        return ""

    return " ".join(name.split()).casefold()


def connect_db(db_path):
    conn = sqlite3.connect(db_path)

    try:
        conn.row_factory = sqlite3.Row

        conn.create_function(
            "normalize_institute_name",
            1,
            normalize_institute_name,
            deterministic=True
        )

        conn.execute("PRAGMA foreign_keys = ON")

    except Exception:
        conn.close()
        raise

    return conn


def _validate_pattern(pattern_id, section_maxima):
    if pattern_id != "pattern2027":
        raise ValueError("Only pattern2027 is supported.")

    if (
        not isinstance(section_maxima, Mapping)
        or set(section_maxima) != set(SECTIONS)
    ):
        raise ValueError("Invalid examination sections.")

    maxima = tuple(section_maxima[s] for s in SECTIONS)

    if (
        any(type(value) is not int for value in maxima)
        or maxima != (60, 10, 40, 40)
    ):
        raise ValueError("Invalid 2027 section maxima.")


def _build_schema(pattern_id,section_maxima,*,version=SCHEMA_VERSION):
    _validate_pattern(pattern_id, section_maxima)
    if pattern_id != "pattern2027":
        raise ValueError("Only pattern2027 is supported.")

    if set(section_maxima) != set(SECTIONS):
        raise ValueError("Invalid examination sections.")

    maxima = tuple(section_maxima[s] for s in SECTIONS)

    if (
        any(type(value) is not int for value in maxima)
        or maxima != (60, 10, 40, 40)
    ):
        raise ValueError("Invalid 2027 section maxima.")

    def score_columns(suffix):
        columns = []

        for section in SECTIONS:
            column = f"{section.lower()}_{suffix}"
            maximum = section_maxima[section]

            columns.append(
                f"{column} INTEGER NOT NULL "
                f"CHECK(typeof({column}) = 'integer' "
                f"AND {column} BETWEEN 0 AND {maximum})"
            )

        return ",\n".join(columns)

    schema = {
        "institutes": """
            CREATE TABLE institutes (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL
                    CHECK(normalize_institute_name(name) <> ''),
                created_at TEXT NOT NULL
            )
        """,

        "mock_tests": f"""
            CREATE TABLE mock_tests (
                id INTEGER PRIMARY KEY,

                mock_name TEXT NOT NULL
                    CHECK(trim(mock_name) <> ''),

                institute_id INTEGER NOT NULL
                    REFERENCES institutes(id) ON DELETE RESTRICT,

                test_date TEXT NOT NULL,

                difficulty TEXT NOT NULL
                    CHECK(difficulty IN ('Easy', 'Medium', 'Hard')),

                pattern_id TEXT NOT NULL
                    CHECK(pattern_id = 'pattern2027'),

                {score_columns("marks")},

                notes TEXT NOT NULL DEFAULT '',

                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """,

        "goals": f"""
            CREATE TABLE goals (
                id INTEGER PRIMARY KEY,

                pattern_id TEXT NOT NULL
                    CHECK(pattern_id = 'pattern2027'),

                {score_columns("target")},

                effective_at TEXT NOT NULL
            )
        """,

        "idx_institutes_name": """
            CREATE UNIQUE INDEX idx_institutes_name
            ON institutes(normalize_institute_name(name))
        """,

        "idx_mock_tests_date": """
            CREATE INDEX idx_mock_tests_date
            ON mock_tests(test_date, id)
        """,

        "idx_mock_tests_institute": """
            CREATE INDEX idx_mock_tests_institute
            ON mock_tests(institute_id)
        """,

        "idx_goals_current": """
            CREATE INDEX idx_goals_current
            ON goals(pattern_id, effective_at, id)
        """
    }

    if version == 2:

        # Match the SQL stored by SQLite's ALTER TABLE ADD COLUMN.
        schema["goals"] = (
            schema["goals"].rstrip()[:-1]
            + ", "
            + GOAL_SCOPE_COLUMN
            + ")"
        )

        schema["idx_goals_current"] = """
            CREATE INDEX idx_goals_current
            ON goals(pattern_id, goal_scope, effective_at, id)
        """

    elif version != 1:

        raise ValueError(
            "Unsupported schema definition."
        )

    return schema

def _validate_schema(conn, schema):
    expected = {
        name: " ".join(sql.split())
        for name, sql in schema.items()
    }

    actual = {
        row["name"]: " ".join((row["sql"] or "").split())
        for row in conn.execute("""
            SELECT name, sql
            FROM sqlite_master
            WHERE name NOT GLOB 'sqlite_*'
        """)
    }

    if actual != expected:
        raise RuntimeError(
            "Database schema does not match the expected definition."
        )

    if conn.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0] != "ok":
        raise RuntimeError("Database integrity check failed.")

    if conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchone() is not None:
        raise RuntimeError("Database foreign key check failed.")

def _create_migration_backup(db_path, schema_v1):

    # Development and installed layouts place backups beside data/.
    root = db_path.parent

    if root.name == "data":
        root = root.parent

    backup_dir = root / "backups"

    backup_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    stamp = datetime.now(timezone.utc).strftime(
        "%Y-%m-%d_%H%M%S"
    )

    with tempfile.NamedTemporaryFile(
        prefix=f"pre-migration_{stamp}_",
        suffix=".db",
        dir=backup_dir,
        delete=False
    ) as temporary:

        backup_path = Path(temporary.name)

    try:

        # Use a separate read connection while init_db holds
        # a write reservation on the original database.
        with closing(connect_db(db_path)) as source:

            with closing(connect_db(backup_path)) as destination:

                source.backup(destination)

                version = destination.execute(
                    "PRAGMA user_version"
                ).fetchone()[0]

                if version != 1:

                    raise RuntimeError(
                        "Unexpected migration backup version."
                    )

                _validate_schema(
                    destination,
                    schema_v1
                )

    except Exception:

        backup_path.unlink(missing_ok=True)

        raise

    return backup_path

def init_db(db_path, *, pattern_id, section_maxima):
    schema = _build_schema(
        pattern_id,
        section_maxima
    )

    db_path = Path(db_path)

    db_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with closing(connect_db(db_path)) as conn:

        with conn:

            conn.execute("BEGIN IMMEDIATE")

            version = conn.execute(
                "PRAGMA user_version"
            ).fetchone()[0]

            if version == 0:

                existing = conn.execute("""
                    SELECT name
                    FROM sqlite_master
                    WHERE name NOT GLOB 'sqlite_*'
                    LIMIT 1
                """).fetchone()

                if existing is not None:
                    raise RuntimeError(
                        "Existing unversioned database "
                        "requires review."
                    )

                for sql in schema.values():
                    conn.execute(sql.strip())

                conn.execute(
                    f"PRAGMA user_version = {SCHEMA_VERSION}"
                )

            elif version == 1:

                schema_v1 = _build_schema(
                    pattern_id,
                    section_maxima,
                    version=1
                )

                _validate_schema(
                    conn,
                    schema_v1
                )

                _create_migration_backup(
                    db_path,
                    schema_v1
                )

                conn.execute(
                    f"ALTER TABLE goals ADD COLUMN "
                    f"{GOAL_SCOPE_COLUMN}"
                )

                conn.execute(
                    "DROP INDEX idx_goals_current"
                )

                conn.execute(
                    schema["idx_goals_current"].strip()
                )

                conn.execute(
                    f"PRAGMA user_version = {SCHEMA_VERSION}"
                )

            elif version != SCHEMA_VERSION:
                raise RuntimeError(
                    f"Unsupported database schema version: {version}"
                )

            _validate_schema(conn, schema)

def get_or_create_institute(conn, name):
    if not isinstance(name, str):
        raise ValueError("Institute name must be text.")

    name = name.strip()
    normalized_name = normalize_institute_name(name)

    if not normalized_name:
        raise ValueError("Institute name cannot be blank.")

    if len(name) > MAX_INSTITUTE_NAME_LENGTH:
        raise ValueError("Institute name exceeds 120 characters.")

    created_at = datetime.now(timezone.utc).isoformat()

    conn.execute("""
        INSERT INTO institutes (name, created_at)
        VALUES (?, ?)
        ON CONFLICT (normalize_institute_name(name))
        DO NOTHING
    """, (name, created_at))

    row = conn.execute("""
        SELECT id
        FROM institutes
        WHERE normalize_institute_name(name) = ?
    """, (normalized_name,)).fetchone()

    return row["id"]

def list_institutes(conn):
    return conn.execute("""
        SELECT id, name, created_at
        FROM institutes
        ORDER BY normalize_institute_name(name), id
    """).fetchall()

class DuplicateMockError(ValueError):
    def __init__(self, existing_ids):
        self.existing_ids = tuple(existing_ids)

        super().__init__(
            "A probable duplicate mock exists. Confirm before saving."
        )


def _validate_scores(data, section_maxima, suffix):
    scores = {}

    for section in SECTIONS:
        field = f"{section.lower()}_{suffix}"
        value = data.get(field)
        maximum = section_maxima[section]

        if type(value) is not int or not 0 <= value <= maximum:
            raise ValueError(
                f"{field} must be a whole number "
                f"from 0 to {maximum}."
            )

        scores[field] = value

    return scores


def _validate_mock_data(
    conn,
    data,
    section_maxima,
    confirm_format
):
    if confirm_format is not True:
        raise ValueError(
            "Confirm the full 2027 examination format."
        )

    if not isinstance(data, Mapping):
        raise ValueError("Mock data must contain named fields.")

    pattern_id = data.get("pattern_id")

    _validate_pattern(
        pattern_id,
        section_maxima
    )

    name = data.get("mock_name")

    if not isinstance(name, str):
        raise ValueError("Mock name must be text.")

    name = name.strip()

    if not name or len(name) > MAX_MOCK_NAME_LENGTH:
        raise ValueError(
            "Mock name must contain 1 to 160 characters."
        )

    institute_id = data.get("institute_id")

    if type(institute_id) is not int or institute_id < 1:
        raise ValueError("Invalid institute ID.")

    institute = conn.execute(
        "SELECT id FROM institutes WHERE id = ?",
        (institute_id,)
    ).fetchone()

    if institute is None:
        raise ValueError("Institute does not exist.")

    test_date = data.get("test_date")

    if not isinstance(test_date, str):
        raise ValueError("Test date must use YYYY-MM-DD.")

    try:
        parsed_date = date.fromisoformat(test_date)

    except ValueError:
        raise ValueError("Invalid calendar date.") from None

    if parsed_date.isoformat() != test_date:
        raise ValueError("Test date must use YYYY-MM-DD.")

    if parsed_date > date.today():
        raise ValueError("Test date cannot be in the future.")

    difficulty = data.get("difficulty")

    if difficulty not in ("Easy", "Medium", "Hard"):
        raise ValueError("Invalid difficulty.")

    notes = data.get("notes", "")

    if (
        not isinstance(notes, str)
        or len(notes) > MAX_NOTES_LENGTH
    ):
        raise ValueError(
            "Notes must contain at most 2000 characters."
        )

    scores = _validate_scores(
        data,
        section_maxima,
        "marks"
    )

    return {
        "mock_name": name,
        "institute_id": institute_id,
        "test_date": test_date,
        "difficulty": difficulty,
        "pattern_id": pattern_id,
        "notes": notes,
        **scores
    }

def _mock_identity(data):
    return (
        data["institute_id"],
        data["test_date"],
        normalize_institute_name(data["mock_name"])
    )


def _check_duplicate_mock(
    conn,
    data,
    allow_duplicate,
    exclude_id=None
):
    if allow_duplicate is True:
        return

    matches = conn.execute("""
        SELECT id
        FROM mock_tests
        WHERE institute_id = ?
        AND test_date = ?
        AND normalize_institute_name(mock_name) = ?
        AND (? IS NULL OR id <> ?)
        ORDER BY id
    """, (
        *_mock_identity(data),
        exclude_id,
        exclude_id
    )).fetchall()

    if matches:
        raise DuplicateMockError(
            row["id"] for row in matches
        )

def create_mock(
    conn,
    mock_data,
    *,
    section_maxima,
    confirm_format=False,
    allow_duplicate=False
):
    data = _validate_mock_data(
        conn,
        mock_data,
        section_maxima,
        confirm_format
    )

    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")

    _check_duplicate_mock(
        conn,
        data,
        allow_duplicate
    )

    timestamp = datetime.now(timezone.utc).isoformat()

    data["created_at"] = timestamp
    data["updated_at"] = timestamp

    cursor = conn.execute("""
        INSERT INTO mock_tests (
            mock_name,
            institute_id,
            test_date,
            difficulty,
            pattern_id,
            lr_marks,
            ar_marks,
            qa_marks,
            varc_marks,
            notes,
            created_at,
            updated_at
        )
        VALUES (
            :mock_name,
            :institute_id,
            :test_date,
            :difficulty,
            :pattern_id,
            :lr_marks,
            :ar_marks,
            :qa_marks,
            :varc_marks,
            :notes,
            :created_at,
            :updated_at
        )
    """, data)

    return cursor.lastrowid

_MOCK_SELECT = """
    SELECT m.*, i.name AS institute_name
    FROM mock_tests AS m
    JOIN institutes AS i
        ON i.id = m.institute_id
"""


def get_mock(conn, mock_id):
    if type(mock_id) is not int or mock_id < 1:
        return None

    return conn.execute(
        _MOCK_SELECT + " WHERE m.id = ?",
        (mock_id,)
    ).fetchone()


def list_mocks(conn):
    return conn.execute(
        _MOCK_SELECT + " ORDER BY m.test_date, m.id"
    ).fetchall()

def update_mock(
    conn,
    mock_id,
    mock_data,
    *,
    section_maxima,
    confirm_format=False,
    allow_duplicate=False
):
    if type(mock_id) is not int or mock_id < 1:
        raise ValueError("Invalid mock ID.")

    data = _validate_mock_data(
        conn,
        mock_data,
        section_maxima,
        confirm_format
    )

    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")

    existing = get_mock(conn, mock_id)

    if existing is None:
        raise LookupError("Mock test does not exist.")

    if _mock_identity(existing) != _mock_identity(data):
        _check_duplicate_mock(
            conn,
            data,
            allow_duplicate,
            exclude_id=mock_id
        )

    data["id"] = mock_id

    data["updated_at"] = (
        datetime.now(timezone.utc).isoformat()
    )

    conn.execute("""
        UPDATE mock_tests
        SET mock_name = :mock_name,
            institute_id = :institute_id,
            test_date = :test_date,
            difficulty = :difficulty,
            pattern_id = :pattern_id,
            lr_marks = :lr_marks,
            ar_marks = :ar_marks,
            qa_marks = :qa_marks,
            varc_marks = :varc_marks,
            notes = :notes,
            updated_at = :updated_at
        WHERE id = :id
    """, data)

    return mock_id

def delete_mock(conn, mock_id, *, confirm_delete=False):
    if confirm_delete is not True:
        raise ValueError(
            "Confirm deletion before deleting a mock."
        )

    if type(mock_id) is not int or mock_id < 1:
        raise ValueError("Invalid mock ID.")

    cursor = conn.execute(
        "DELETE FROM mock_tests WHERE id = ?",
        (mock_id,)
    )

    if cursor.rowcount != 1:
        raise LookupError("Mock test does not exist.")

    return mock_id

def _validate_goal_scope(goal_scope):

    if (
        not isinstance(goal_scope, str)
        or goal_scope not in GOAL_SCOPES
    ):
        raise ValueError("Invalid goal scope.")


def save_goals(
    conn,
    data,
    *,
    section_maxima,
    goal_scope="General"
):
    if not isinstance(data, Mapping):
        raise ValueError(
            "Goal data must contain named fields."
        )

    _validate_goal_scope(goal_scope)

    pattern_id = data.get("pattern_id")

    _validate_pattern(
        pattern_id,
        section_maxima
    )

    targets = _validate_scores(
        data,
        section_maxima,
        "target"
    )

    values = {
        "pattern_id": pattern_id,
        "goal_scope": goal_scope,
        **targets,
        "effective_at": datetime.now(timezone.utc).isoformat()
    }

    cursor = conn.execute("""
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
            :pattern_id,
            :lr_target,
            :ar_target,
            :qa_target,
            :varc_target,
            :effective_at,
            :goal_scope
        )
    """, values)

    return cursor.lastrowid


def _goal_history_query(
    conn,
    pattern_id,
    goal_scope
):
    if pattern_id != "pattern2027":
        raise ValueError(
            "Only pattern2027 is supported."
        )

    _validate_goal_scope(goal_scope)

    return conn.execute("""
        SELECT
            id,
            pattern_id,
            lr_target,
            ar_target,
            qa_target,
            varc_target,
            effective_at,
            goal_scope
        FROM goals
        WHERE pattern_id = ?
        AND goal_scope = ?
        ORDER BY effective_at DESC, id DESC
    """, (
        pattern_id,
        goal_scope
    ))


def get_current_goals(
    conn,
    pattern_id="pattern2027",
    *,
    goal_scope="General"
):
    return _goal_history_query(
        conn,
        pattern_id,
        goal_scope
    ).fetchone()


def list_goal_versions(
    conn,
    pattern_id="pattern2027",
    *,
    goal_scope="General"
):
    return _goal_history_query(
        conn,
        pattern_id,
        goal_scope
    ).fetchall()