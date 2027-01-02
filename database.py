import sqlite3
import tempfile
import hashlib
import json
import re

from threading import Lock
from time import monotonic
from contextlib import closing, contextmanager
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

def connect_db(
    db_path,
    *,
    read_only=False,
    immutable=False,
    must_exist=False
):

    if immutable and not read_only:
        raise ValueError(
            "Immutable connections must be read-only."
        )

    if read_only:

        path = Path(db_path).resolve()

        uri = path.as_uri() + "?mode=ro"

        if immutable:
            uri += "&immutable=1"

        conn = sqlite3.connect(
            uri,
            uri=True
        )

    elif must_exist:

        path = Path(db_path).resolve()

        conn = sqlite3.connect(
            path.as_uri() + "?mode=rw",
            uri=True
        )

    else:

        conn = sqlite3.connect(db_path)

    try:

        conn.row_factory = sqlite3.Row

        conn.create_function(
            "normalize_institute_name",
            1,
            normalize_institute_name,
            deterministic=True
        )

        conn.execute(
            "PRAGMA foreign_keys = ON"
        )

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

def _validate_backup_records(
    conn,
    version,
    section_maxima
):
    """Check application values separately from SQLite integrity checks."""

    try:

        for row in conn.execute(
            "SELECT id, name FROM institutes"
        ):

            if (
                row["id"] < 1
                or not normalize_institute_name(
                    row["name"]
                )
                or len(row["name"])
                > MAX_INSTITUTE_NAME_LENGTH
            ):

                raise ValueError(
                    "Invalid institute."
                )

        for row in conn.execute(
            "SELECT * FROM mock_tests"
        ):

            if row["id"] < 1:

                raise ValueError(
                    "Invalid mock ID."
                )

            _validate_mock_data(
                conn,
                dict(row),
                section_maxima,
                confirm_format=True
            )

        for row in conn.execute(
            "SELECT * FROM goals"
        ):

            if row["id"] < 1:

                raise ValueError(
                    "Invalid goal ID."
                )

            _validate_pattern(
                row["pattern_id"],
                section_maxima
            )

            _validate_scores(
                dict(row),
                section_maxima,
                "target"
            )

            if version == SCHEMA_VERSION:

                _validate_goal_scope(
                    row["goal_scope"]
                )

    except ValueError as exc:

        raise RuntimeError(
            "Backup contains invalid application data."
        ) from exc

def _backup_file_state(path):
    # A managed snapshot cannot depend on a non-empty external journal.
    for suffix in ("-wal", "-journal"):
        sidecar = Path(str(path) + suffix)

        if sidecar.is_symlink() or (
            sidecar.exists()
            and (not sidecar.is_file() or sidecar.stat().st_size > 0)
        ):
            raise RuntimeError("Backup is not a standalone database file.")

    stat = path.stat()
    return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)


@contextmanager
def _read_backup_snapshot(path):
    path = Path(path).resolve()
    before = _backup_file_state(path)

    # Legacy migration backups may retain WAL mode, although all committed
    # pages are in the backup itself. Immutable reads create no sidecars.
    with closing(connect_db(path, read_only=True, immutable=True)) as conn:
        conn.execute("BEGIN")
        yield conn

    if _backup_file_state(path) != before:
        raise RuntimeError("Backup changed during verification.")


def _validate_backup_connection(conn, *, pattern_id, section_maxima):
    version = conn.execute("PRAGMA user_version").fetchone()[0]

    if version not in (1, SCHEMA_VERSION):
        raise RuntimeError(f"Unsupported backup schema version: {version}")

    schema = _build_schema(pattern_id, section_maxima, version=version)
    _validate_schema(conn, schema)
    _validate_backup_records(conn, version, section_maxima)

    summary = {"schema_version": version}

    for table in ("institutes", "mock_tests", "goals"):
        summary[table] = conn.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]

    return summary


def validate_backup(backup_path, *, pattern_id, section_maxima):
    """Validate a standalone snapshot without migrating or changing it."""
    path = Path(backup_path).resolve()

    if not path.is_file():
        raise FileNotFoundError(f"Backup file not found: {path}")

    with _read_backup_snapshot(path) as conn:
        return _validate_backup_connection(
            conn, pattern_id=pattern_id, section_maxima=section_maxima
        )

def backup_db(
    db_path,
    *,
    pattern_id,
    section_maxima,
    backup_dir=None,
    category="manual",
    now=None
):
    """Create and verify a standalone backup of the current database."""

    if category not in (
        "manual",
        "automatic",
        "pre-restore"
    ):

        raise ValueError(
            "Invalid backup category."
        )

    source_path = Path(db_path).resolve()

    if not source_path.is_file():

        raise FileNotFoundError(
            f"Database file not found: {source_path}"
        )

    _validate_pattern(
        pattern_id,
        section_maxima
    )

    stamp = _backup_time(now).astimezone(
        timezone.utc
    ).strftime(
        "%Y-%m-%d_%H%M%S"
    )

    directory = backup_directory(
        source_path,
        backup_dir
    )

    directory.mkdir(
        parents=True,
        exist_ok=True
    )

    with tempfile.NamedTemporaryFile(
        prefix=f"{category}_{stamp}_",
        suffix=".tmp",
        dir=directory,
        delete=False
    ) as temporary:

        staged_path = Path(temporary.name)

    backup_path = staged_path.with_suffix(".db")

    deadline = monotonic() + 5.0

    def check_progress(status, remaining, total):

        if (
            status in (
                sqlite3.SQLITE_BUSY,
                sqlite3.SQLITE_LOCKED
            )
            and monotonic() >= deadline
        ):

            raise sqlite3.OperationalError(
                "Database is locked; backup could not finish."
            )

    try:

        with closing(
            connect_db(
                source_path,
                read_only=True
            )
        ) as source:

            with closing(
                connect_db(staged_path)
            ) as destination:

                source.backup(
                    destination,
                    pages=128,
                    progress=check_progress,
                    sleep=0.05
                )

                # A published backup must be a standalone SQLite file.

                mode = destination.execute(
                    "PRAGMA journal_mode=DELETE"
                ).fetchone()[0]

                if mode.lower() != "delete":

                    raise RuntimeError(
                        "Could not finalize standalone backup."
                    )

        summary = validate_backup(
            staged_path,
            pattern_id=pattern_id,
            section_maxima=section_maxima
        )

        if summary["schema_version"] != SCHEMA_VERSION:

            raise RuntimeError(
                "New backups require the current database schema."
            )

        if backup_path.exists():

            raise FileExistsError(
                f"Backup already exists: {backup_path}"
            )

        staged_path.rename(backup_path)

        return backup_path

    finally:

        staged_path.unlink(missing_ok=True)

        for suffix in (
            "-wal",
            "-shm",
            "-journal"
        ):

            Path(
                str(staged_path) + suffix
            ).unlink(missing_ok=True)

AUTOMATIC_BACKUP_LIMIT = 7

_AUTOMATIC_BACKUP_LOCK = Lock()


_BACKUP_FILENAME = re.compile(
    r"(manual|automatic|pre-restore|pre-migration)_"
    r"(\d{4}-\d{2}-\d{2}_\d{6})_"
    r"[a-z0-9_]{8}\.db"
)


def backup_directory(
    db_path,
    backup_dir=None
):
    """Resolve the managed directory without creating it."""

    if backup_dir is not None:

        return Path(backup_dir).resolve()

    root = Path(db_path).resolve().parent

    if root.name == "data":

        root = root.parent

    return root / "backups"


def _backup_time(now=None):

    if now is None:

        return datetime.now().astimezone()

    if (
        not isinstance(now, datetime)
        or now.utcoffset() is None
    ):

        raise ValueError(
            "Backup time must include a timezone."
        )

    return now


def list_backups(directory):
    """List recognized backup filenames; this is not integrity validation."""

    directory = Path(directory).resolve()

    if not directory.exists():

        return []

    items = []

    for path in directory.iterdir():

        match = _BACKUP_FILENAME.fullmatch(
            path.name
        )

        if (
            match is None
            or path.is_symlink()
            or not path.is_file()
        ):

            continue

        try:

            created = datetime.strptime(
                match.group(2),
                "%Y-%m-%d_%H%M%S"
            ).replace(
                tzinfo=timezone.utc
            )

            stat = path.stat()

        except (ValueError, FileNotFoundError):

            continue

        item = {
            "name": path.name,
            "path": path,
            "category": match.group(1),
            "created_at": created,
            "size_bytes": stat.st_size
        }

        items.append((
            created,
            stat.st_mtime_ns,
            path.name,
            item
        ))

    items.sort(
        key=lambda row: row[:3],
        reverse=True
    )

    return [
        row[3]
        for row in items
    ]


def _current_backup_is_valid(
    path,
    *,
    pattern_id,
    section_maxima
):

    try:

        summary = validate_backup(
            path,
            pattern_id=pattern_id,
            section_maxima=section_maxima
        )

        return (
            summary["schema_version"]
            == SCHEMA_VERSION
        )

    except (
        sqlite3.Error,
        OSError,
        RuntimeError,
        ValueError
    ):

        return False


def _digest_connection(conn, version):
    digest = hashlib.sha256()
    count = 0

    digest.update(f"schema:{version}\n".encode("utf-8"))

    for table in ("institutes", "mock_tests", "goals"):
        digest.update(f"{table}\n".encode("utf-8"))

        for row in conn.execute(f"SELECT * FROM {table} ORDER BY id"):
            encoded = json.dumps(
                dict(row), sort_keys=True, ensure_ascii=True,
                separators=(",", ":"), allow_nan=False
            )

            digest.update(encoded.encode("utf-8") + b"\n")
            count += 1

    return digest.hexdigest(), count


def _snapshot_digest(path, *, backup=False):
    """Hash committed logical records, independent of SQLite file layout."""
    reader = (
        _read_backup_snapshot(path)
        if backup
        else closing(connect_db(path, read_only=True))
    )

    with reader as conn:
        if not backup:
            conn.execute("BEGIN")

        version = conn.execute("PRAGMA user_version").fetchone()[0]

        if version != SCHEMA_VERSION:
            raise RuntimeError("Automatic backup requires the current schema.")

        return _digest_connection(conn, version)


def _prune_automatic_backups(
    directory,
    *,
    pattern_id,
    section_maxima
):
    """Keep seven verified automatic backups; never prune other categories."""

    valid = []

    for item in list_backups(directory):

        if item["category"] != "automatic":

            continue

        if _current_backup_is_valid(
            item["path"],
            pattern_id=pattern_id,
            section_maxima=section_maxima
        ):

            valid.append(
                item["path"]
            )

    for path in valid[AUTOMATIC_BACKUP_LIMIT:]:

        path.unlink()


def maybe_create_automatic_backup(
    db_path,
    *,
    pattern_id,
    section_maxima,
    backup_dir=None,
    now=None
):
    """Make a daily automatic backup only if committed data changed."""

    moment = _backup_time(now)

    local_zone = (
        None
        if now is None
        else moment.tzinfo
    )

    today = moment.astimezone(
        local_zone
    ).date()

    source = Path(db_path).resolve()

    if not source.is_file():

        raise FileNotFoundError(
            f"Database file not found: {source}"
        )

    _validate_pattern(
        pattern_id,
        section_maxima
    )

    directory = backup_directory(
        source,
        backup_dir
    )

    with _AUTOMATIC_BACKUP_LOCK:

        latest = None

        for item in list_backups(directory):

            today_automatic = (
                item["category"] == "automatic"

                and item["created_at"].astimezone(
                    local_zone
                ).date() == today
            )

            if (
                latest is not None
                and not today_automatic
            ):

                continue

            if not _current_backup_is_valid(
                item["path"],
                pattern_id=pattern_id,
                section_maxima=section_maxima
            ):

                continue

            if today_automatic:

                return None

            if latest is None:

                latest = item["path"]

        fingerprint, count = _snapshot_digest(
            source
        )

        if latest is not None:

            previous, _ = _snapshot_digest(
                latest, backup=True
            )

            if fingerprint == previous:

                return None

        elif count == 0:

            # Fresh, unused database:
            # no personal records to protect yet.

            return None

        path = backup_db(
            source,
            pattern_id=pattern_id,
            section_maxima=section_maxima,
            backup_dir=directory,
            category="automatic",
            now=moment
        )

        # Prune only after a new verified backup
        # has been published.

        _prune_automatic_backups(
            directory,
            pattern_id=pattern_id,
            section_maxima=section_maxima
        )

        return path


class InvalidBackupError(ValueError):
    """The selected backup cannot be safely previewed."""


def resolve_backup_selection(directory, filename):
    """Resolve a managed filename, not a user-supplied filesystem path."""
    if not isinstance(filename, str):
        raise ValueError("Invalid backup filename.")

    match = _BACKUP_FILENAME.fullmatch(filename)

    if match is None:
        raise ValueError("Invalid backup filename.")

    try:
        datetime.strptime(match.group(2), "%Y-%m-%d_%H%M%S")
    except ValueError:
        raise ValueError("Invalid backup filename.") from None

    directory = Path(directory).resolve()

    for item in list_backups(directory):
        if item["name"] == filename:
            path = directory / filename

            if path.is_symlink() or path.resolve() != path:
                break

            return item

    raise FileNotFoundError("Selected backup not found.")


def _preview_goal_profiles(conn, version, pattern_id):
    profiles = {}

    for scope in GOAL_SCOPES:
        if version == 1:
            if scope == "General":
                rows = conn.execute("""
                    SELECT *
                    FROM goals
                    WHERE pattern_id = ?
                    ORDER BY effective_at DESC, id DESC
                """, (pattern_id,)).fetchall()
            else:
                rows = []
        else:
            rows = list_goal_versions(conn, pattern_id, goal_scope=scope)

        targets = None

        if rows:
            targets = {
                code.lower(): rows[0][f"{code.lower()}_target"]
                for code in SECTIONS
            }

        profiles[scope] = {
            "versions": len(rows),
            "targets": targets,
            "total": None if targets is None else sum(targets.values()),
            "effective_at": None if not rows else rows[0]["effective_at"],
        }

    return profiles


def _preview_snapshot(conn, *, pattern_id, section_maxima):
    summary = _validate_backup_connection(
        conn, pattern_id=pattern_id, section_maxima=section_maxima
    )

    version = summary["schema_version"]

    summary["profiles"] = _preview_goal_profiles(conn, version, pattern_id)
    summary["fingerprint"], _ = _digest_connection(conn, version)

    return summary


def preview_restore(
    db_path, filename, *, pattern_id, section_maxima, backup_dir=None
):
    """Compare the live records and a verified backup without replacing data."""
    source = Path(db_path).resolve()
    directory = backup_directory(source, backup_dir)

    # Prevent automatic retention from pruning the selected file during preview.
    with _AUTOMATIC_BACKUP_LOCK:
        selected = resolve_backup_selection(directory, filename)

        if not source.is_file():
            raise RuntimeError("Current database is unavailable.")

        if selected["path"].samefile(source):
            raise ValueError("The current database is not a backup.")

        try:
            with _read_backup_snapshot(selected["path"]) as conn:
                snapshot = _preview_snapshot(
                    conn, pattern_id=pattern_id, section_maxima=section_maxima
                )

        except (sqlite3.Error, OSError, RuntimeError, ValueError, TypeError) as error:
            raise InvalidBackupError(
                "Selected backup is invalid, incompatible, or not standalone."
            ) from error

        with closing(connect_db(source, read_only=True)) as conn:
            conn.execute("BEGIN")

            current = _preview_snapshot(
                conn, pattern_id=pattern_id, section_maxima=section_maxima
            )

            if current["schema_version"] != SCHEMA_VERSION:
                raise RuntimeError("Current database schema is incompatible.")

        return {
            "backup": selected,
            "current": current,
            "snapshot": snapshot,
            "changes": {
                table: snapshot[table] - current[table]
                for table in ("institutes", "mock_tests", "goals")
            },
            "migration_required": snapshot["schema_version"] != SCHEMA_VERSION,
        }

class RestoreConflictError(ValueError):
    """The confirmed preview no longer describes the selected records."""


class RestoreFailedError(RuntimeError):
    """Restoration did not complete; retain any verified recovery snapshot."""

    def __init__(self, recovery_path=None):

        super().__init__(
            "Database restoration did not complete."
        )

        self.recovery_path = recovery_path

def _replace_restore_records(current, staged):

    for table in (
        "mock_tests",
        "goals",
        "institutes"
    ):

        current.execute(
            f"DELETE FROM {table}"
        )

    for table in (
        "institutes",
        "mock_tests",
        "goals"
    ):

        rows = staged.execute(
            f"SELECT * FROM {table} ORDER BY id"
        )

        placeholders = ", ".join(
            "?"
            for _ in rows.description
        )

        current.executemany(
            f"INSERT INTO {table} VALUES ({placeholders})",
            rows
        )

def restore_db(
    db_path,
    filename,
    *,
    pattern_id,
    section_maxima,
    expected_current_fingerprint,
    expected_backup_fingerprint,
    confirm_restore=False,
    backup_dir=None
):
    """Replace application records atomically after a confirmed preview.

    Call with application writes quiesced. SQLite also reserves the live
    writer for the entire recovery-backup and replacement transaction.
    """

    if confirm_restore is not True:

        raise ValueError(
            "Explicit restore confirmation is required."
        )

    for fingerprint in (
        expected_current_fingerprint,
        expected_backup_fingerprint
    ):

        if (
            not isinstance(fingerprint, str)
            or not re.fullmatch(
                r"[0-9a-f]{64}",
                fingerprint
            )
        ):

            raise ValueError(
                "A valid restore preview is required."
            )

    _validate_pattern(
        pattern_id,
        section_maxima
    )

    source = Path(db_path).resolve()

    directory = backup_directory(
        source,
        backup_dir
    )

    options = {
        "pattern_id": pattern_id,
        "section_maxima": section_maxima
    }

    with _AUTOMATIC_BACKUP_LOCK, closing(
        connect_db(":memory:")
    ) as staged:

        selected = resolve_backup_selection(
            directory,
            filename
        )

        if not source.is_file():

            raise RuntimeError(
                "Current database is unavailable."
            )

        if selected["path"].samefile(source):

            raise ValueError(
                "The current database is not a backup."
            )

        try:

            with _read_backup_snapshot(
                selected["path"]
            ) as saved:

                saved.backup(staged)

            snapshot = _preview_snapshot(
                staged,
                **options
            )

        except (
            sqlite3.Error,
            OSError,
            RuntimeError,
            ValueError,
            TypeError
        ) as error:

            raise InvalidBackupError(
                "Selected backup is invalid, "
                "incompatible, or not standalone."
            ) from error

        if (
            snapshot["fingerprint"]
            != expected_backup_fingerprint
        ):

            raise RestoreConflictError(
                "Selected backup changed. "
                "Open a fresh preview."
            )

        migrated = (
            snapshot["schema_version"] == 1
        )

        if migrated:

            # Migrate only the staged copy.
            # The original version-1 backup remains unchanged.

            with staged:

                staged.execute(
                    "BEGIN IMMEDIATE"
                )

                staged.execute(
                    f"ALTER TABLE goals "
                    f"ADD COLUMN {GOAL_SCOPE_COLUMN}"
                )

                staged.execute(
                    "DROP INDEX idx_goals_current"
                )

                staged.execute(
                    _build_schema(
                        **options
                    )["idx_goals_current"].strip()
                )

                staged.execute(
                    f"PRAGMA user_version = {SCHEMA_VERSION}"
                )

                snapshot = _preview_snapshot(
                    staged,
                    **options
                )

        recovery_path = None

        try:

            with closing(
                connect_db(
                    source,
                    must_exist=True
                )
            ) as current, current:

                current.execute(
                    "BEGIN IMMEDIATE"
                )

                before = _preview_snapshot(
                    current,
                    **options
                )

                if (
                    before["schema_version"]
                    != SCHEMA_VERSION
                ):

                    raise RuntimeError(
                        "Current database schema "
                        "is incompatible."
                    )

                if (
                    before["fingerprint"]
                    != expected_current_fingerprint
                ):

                    raise RestoreConflictError(
                        "Current data changed. "
                        "Open a fresh preview."
                    )

                # The write reservation prevents new writes
                # between validation, recovery creation and restore.

                recovery_path = backup_db(
                    source,
                    backup_dir=directory,
                    category="pre-restore",
                    **options
                )

                with _read_backup_snapshot(
                    recovery_path
                ) as recovery:

                    verified = _preview_snapshot(
                        recovery,
                        **options
                    )

                if (
                    verified["fingerprint"]
                    != before["fingerprint"]
                ):

                    raise RuntimeError(
                        "Recovery backup does not "
                        "match current data."
                    )

                _replace_restore_records(
                    current,
                    staged
                )

                restored = _preview_snapshot(
                    current,
                    **options
                )

                if (
                    restored["fingerprint"]
                    != snapshot["fingerprint"]
                ):

                    raise RuntimeError(
                        "Restored records do not "
                        "match the backup."
                    )

                # Commit only after successful validation.
                # The context manager rolls back on failure.

        except RestoreConflictError:

            raise

        except (
            sqlite3.Error,
            OSError,
            RuntimeError,
            ValueError,
            TypeError
        ) as error:

            raise RestoreFailedError(
                recovery_path
            ) from error

        return {
            "backup": selected,
            "recovery_path": recovery_path,
            "restored": restored,
            "migrated": migrated
        }