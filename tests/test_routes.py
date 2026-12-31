import unittest
import json
import shutil
import sqlite3
import tempfile
import re

from flask import Flask
from app import create_app
from contextlib import closing
from pathlib import Path
from html.parser import HTMLParser
from theme_manager import ThemeManager
from unittest.mock import patch
from urllib.parse import urlencode, urlsplit, parse_qs

from database import (
    connect_db,
    get_or_create_institute,
    list_institutes,
    list_mocks,
    get_current_goals,
    get_mock
)

from knowledge import (
    KnowledgeValidationError,
    get_active_pattern
)

PAGES = (
    ("/", "Dashboard"),
    ("/mocks/add", "Add Mock"),
    ("/mocks", "Mock History"),
    ("/analytics", "Analytics"),
    ("/goals", "Goals"),
    ("/settings", "Settings")
)

class LayoutParser(HTMLParser):

    def __init__(self):
        super().__init__()

        self.theme_id = None
        self.stylesheets = []
        self.nav_links = []
        self.heading = []
        self.main_ids = []
        self.skip_link = False

        self._in_nav = False
        self._in_heading = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if tag == "html":
            self.theme_id = attrs.get("data-theme")

        elif tag == "link" and attrs.get("rel") == "stylesheet":
            self.stylesheets.append(attrs.get("href"))

        elif (
            tag == "nav"
            and attrs.get("aria-label") == "Main navigation"
        ):
            self._in_nav = True

        elif tag == "a":
            if attrs.get("href") == "#main-content":
                self.skip_link = True

            if self._in_nav:
                self.nav_links.append((
                    attrs.get("href"),
                    attrs.get("aria-current")
                ))

        elif tag == "main":
            self.main_ids.append(attrs.get("id"))

        elif tag == "h1":
            self._in_heading = True

    def handle_endtag(self, tag):
        if tag == "nav":
            self._in_nav = False

        elif tag == "h1":
            self._in_heading = False

    def handle_data(self, data):
        if self._in_heading:
            self.heading.append(data.strip())
class SettingsParser(LayoutParser):

    def __init__(self):
        super().__init__()

        self.theme_form = False
        self.theme_options = []
        self.selected_themes = []
        self.csrf_token = None
        self.save_button = False
        self.theme_submit_buttons = 0
        self.noscript_submit_buttons = 0
        self._in_noscript = False
        self.nav_id = None
        self.nav_toggle = None
        self.scripts = []

        self.theme_form_count = 0
        self.header_theme_form_count = 0
        self.return_destinations = []
        self.return_query = {}
        self.sidebar_id = None
        self.nav_labels = []
        self.nav_icons = []

        self._in_theme_form = False
        self._in_theme_select = False
        self._in_page_header = False
        self._current_nav_href = None

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)

        attrs = dict(attrs)

        if tag == "noscript":
            self._in_noscript = True

        elif tag == "header":
            self._in_page_header = (
                "page-header" in attrs.get("class", "").split()
            )

        elif tag == "aside":

            if "sidebar" in attrs.get("class", "").split():
                self.sidebar_id = attrs.get("id")

        elif tag == "form":
            self._in_theme_form = (
                attrs.get("action") == "/settings"
                and attrs.get("method", "").lower() == "post"
            )

            if self._in_theme_form:

                self.theme_form = True
                self.theme_form_count += 1

                if self._in_page_header:
                    self.header_theme_form_count += 1

        elif tag == "select":
            self._in_theme_select = (
                self._in_theme_form
                and attrs.get("name") == "theme"
            )

        elif tag == "option" and self._in_theme_select:

            value = attrs.get("value")

            self.theme_options.append(value)

            if "selected" in attrs:
                self.selected_themes.append(value)

        elif tag == "input" and self._in_theme_form:

            if attrs.get("type") == "hidden":

                if attrs.get("name") == "csrf_token":
                    self.csrf_token = attrs.get("value")

                elif attrs.get("name") == "return_to":

                    self.return_destinations.append(
                        attrs.get("value")
                    )

                elif attrs.get("name", "").startswith("return_"):

                    self.return_query.setdefault(
                        attrs["name"], []
                    ).append(attrs.get("value"))

        elif tag == "button":

            if (
                self._in_theme_form
                and attrs.get("type") == "submit"
            ):
                self.save_button = True
                self.theme_submit_buttons += 1

                if self._in_noscript:
                    self.noscript_submit_buttons += 1

            if attrs.get("id") == "navigation-toggle":
                self.nav_toggle = attrs

        elif tag == "nav":

            if attrs.get("aria-label") == "Main navigation":
                self.nav_id = attrs.get("id")

        elif tag == "a" and self._in_nav:

            self._current_nav_href = attrs.get("href")

            self.nav_labels.append((
                self._current_nav_href,
                attrs.get("aria-label")
            ))

        elif tag == "svg" and self._current_nav_href is not None:

            if (
                attrs.get("aria-hidden") == "true"
                and attrs.get("focusable") == "false"
            ):
                self.nav_icons.append(self._current_nav_href)

        elif tag == "script" and "src" in attrs:
            self.scripts.append(attrs)

    def handle_endtag(self, tag):
        super().handle_endtag(tag)

        if tag == "form":
            self._in_theme_form = False

        elif tag == "select":
            self._in_theme_select = False

        elif tag == "noscript":
            self._in_noscript = False

        elif tag == "header":
            self._in_page_header = False

        elif tag == "a":
            self._current_nav_href = None

class MockFormParser(HTMLParser):

    def __init__(self):
        super().__init__()

        self.form = None
        self.fields = {}
        self.labels = set()
        self.difficulties = []
        self.institutes = []
        self.outputs = set()
        self.save_button = None
        self.duplicate_button = None
        self.scripts = []

        self._in_form = False
        self._option_group = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if tag == "script" and "src" in attrs:
            self.scripts.append(attrs)

        if tag == "form":
            self._in_form = attrs.get("id") == "mock-form"

            if self._in_form:
                self.form = attrs

        if not self._in_form:
            return

        if tag in ("input", "select", "textarea") and "name" in attrs:
            self.fields[attrs["name"]] = attrs

        if tag == "label" and "for" in attrs:
            self.labels.add(attrs["for"])

        elif tag == "select" and attrs.get("name") == "difficulty":
            self._option_group = "difficulty"

        elif tag == "datalist" and attrs.get("id") == "institute-options":
            self._option_group = "institutes"

        elif tag == "option":

            if self._option_group == "difficulty":
                self.difficulties.append((
                    attrs.get("value"),
                    "selected" in attrs
                ))

            elif self._option_group == "institutes":
                self.institutes.append(attrs.get("value"))

        elif tag == "output" and "id" in attrs:
            self.outputs.add(attrs["id"])

        elif tag == "button" and attrs.get("type") == "submit":
            if attrs.get("name") == "duplicate_token":
                self.duplicate_button = attrs
            else:
                self.save_button = attrs

    def handle_endtag(self, tag):

        if tag == "form":
            self._in_form = False

        elif tag in ("select", "datalist"):
            self._option_group = None

class HistoryParser(HTMLParser):

    def __init__(self):
        super().__init__()

        self.table = False
        self.empty = False
        self.add_mock_href = None
        self.summary = {}
        self.headers = []
        self.rows = []

        self._in_table = False
        self._row = None
        self._cell = None
        self._summary_id = None
        self._summary_tag = None

    def handle_starttag(self, tag, attrs):

        attrs = dict(attrs)
        element_id = attrs.get("id")

        if element_id == "history-empty":
            self.empty = True

        if tag == "a" and element_id == "history-add-mock":
            self.add_mock_href = attrs.get("href")

        if element_id in ("history-count", "history-goal"):

            self._summary_id = element_id
            self._summary_tag = tag
            self.summary[element_id] = ""

        if tag == "table" and element_id == "mock-history-table":

            self.table = True
            self._in_table = True

        if not self._in_table:
            return

        if tag == "tr":

            self._row = (
                attrs.get("data-mock-id"),
                []
            )

        elif tag in ("th", "td") and self._row is not None:
            self._cell = []

    def handle_data(self, data):

        if self._summary_id is not None:
            self.summary[self._summary_id] += data

        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag):

        if tag == self._summary_tag:

            self.summary[self._summary_id] = " ".join(
                self.summary[self._summary_id].split()
            )

            self._summary_id = None
            self._summary_tag = None

        if not self._in_table:
            return

        if tag in ("th", "td") and self._cell is not None:

            self._row[1].append(
                " ".join("".join(self._cell).split())
            )

            self._cell = None

        elif tag == "tr" and self._row is not None:

            if self._row[0] is None:
                self.headers = self._row[1]

            else:
                self.rows.append(self._row)

            self._row = None

        elif tag == "table":
            self._in_table = False

class HistoryFilterParser(HistoryParser):

    def __init__(self):
        super().__init__()

        self.options = {}
        self.selected = {}
        self.date_fields = {}
        self.filter_form = None
        self.search = None
        self.reset_href = None
        self.no_matches = False
        self.filter_error = False
        self._in_filters = False
        self._select = None

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)

        attrs = dict(attrs)
        element_id = attrs.get("id")

        if element_id == "history-no-matches":
            self.no_matches = True

        if element_id == "history-filter-error":
            self.filter_error = True

        if tag == "form" and element_id == "history-filters":
            self.filter_form = attrs
            self._in_filters = True

        if not self._in_filters:
            return

        if tag == "input" and attrs.get("name") == "q":
            self.search = attrs

        elif tag == "input" and attrs.get("name") in (
            "date_from",
            "date_to"
        ):
            self.date_fields[attrs["name"]] = attrs

        elif tag == "select":
            self._select = attrs.get("name")
            self.options[self._select] = []

        elif tag == "option" and self._select is not None:
            value = attrs.get("value")
            self.options[self._select].append(value)

            if "selected" in attrs:
                self.selected[self._select] = value

        elif tag == "a" and element_id == "history-reset":
            self.reset_href = attrs.get("href")

    def handle_endtag(self, tag):
        super().handle_endtag(tag)

        if tag == "select":
            self._select = None

        elif tag == "form":
            self._in_filters = False

class MockDetailParser(HTMLParser):

    def __init__(self):
        super().__init__()

        self.values = {}
        self.progress = {}
        self.view_links = {}
        self.back_href = None

        self._field = None
        self._tag = None

    def handle_starttag(self, tag, attrs):

        attrs = dict(attrs)
        element_id = attrs.get("id", "")

        if tag == "a" and "data-mock-view" in attrs:
            self.view_links[attrs["data-mock-view"]] = attrs.get("href")

        if tag == "a" and element_id == "detail-back":
            self.back_href = attrs.get("href")

        if tag == "progress":
            self.progress[element_id] = (
                attrs.get("value"),
                attrs.get("max")
            )

        elif (
            element_id.startswith("detail-")
            and tag in ("h2", "dd", "td", "p", "strong")
        ):
            self._field = element_id
            self._tag = tag
            self.values[element_id] = ""

    def handle_data(self, data):

        if self._field is not None:
            self.values[self._field] += data

    def handle_endtag(self, tag):

        if self._field is not None and tag == self._tag:

            self.values[self._field] = (
                self.values[self._field].strip()
            )

            self._field = None
            self._tag = None

class EditFormParser(HTMLParser):

    def __init__(self):
        super().__init__()

        self.form = None
        self.inputs = {}
        self.difficulty = None
        self.notes = ""
        self.save_button = None
        self.duplicate_button = None
        self.cancel_href = None
        self.edit_href = None

        self._in_form = False
        self._in_difficulty = False
        self._in_notes = False

    def handle_starttag(self, tag, attrs):

        attrs = dict(attrs)
        element_id = attrs.get("id")

        if tag == "a" and element_id == "detail-edit":
            self.edit_href = attrs.get("href")

        if tag == "form" and element_id == "mock-form":

            self.form = attrs
            self._in_form = True

        if not self._in_form:
            return

        if tag == "input" and attrs.get("name"):
            self.inputs[attrs["name"]] = attrs

        elif tag == "select":
            self._in_difficulty = attrs.get("name") == "difficulty"

        elif (
            tag == "option"
            and self._in_difficulty
            and "selected" in attrs
        ):
            self.difficulty = attrs.get("value")

        elif tag == "textarea":
            self._in_notes = attrs.get("name") == "notes"

        elif tag == "button" and attrs.get("type") == "submit":

            if attrs.get("name") == "duplicate_token":
                self.duplicate_button = attrs

            else:
                self.save_button = attrs

        elif (
            tag == "a"
            and "button-secondary" in attrs.get("class", "").split()
        ):
            self.cancel_href = attrs.get("href")

    def handle_data(self, data):

        if self._in_notes:
            self.notes += data

    def handle_endtag(self, tag):

        if tag == "select":
            self._in_difficulty = False

        elif tag == "textarea":
            self._in_notes = False

        elif tag == "form":
            self._in_form = False

class DeleteDialogParser(HTMLParser):

    def __init__(self):
        super().__init__()

        self.dialog = None
        self.dialog_text = ""
        self.form = None
        self.inputs = {}
        self.open_button = None
        self.cancel_button = None
        self.confirm_button = None

        self._in_dialog = False
        self._in_form = False

    def handle_starttag(self, tag, attrs):

        attrs = dict(attrs)
        element_id = attrs.get("id")

        if tag == "dialog" and element_id == "delete-dialog":
            self.dialog = attrs
            self._in_dialog = True

        elif tag == "form" and element_id == "delete-form":
            self.form = attrs
            self._in_form = True

        elif tag == "input" and self._in_form:
            self.inputs[attrs["name"]] = attrs.get("value", "")

        elif tag == "button":

            if element_id == "detail-delete":
                self.open_button = attrs

            elif element_id == "delete-cancel":
                self.cancel_button = attrs

            elif self._in_form and attrs.get("name") == "confirm_delete":
                self.confirm_button = attrs

    def handle_data(self, data):

        if self._in_dialog:
            self.dialog_text += data

    def handle_endtag(self, tag):

        if tag == "form":
            self._in_form = False

        elif tag == "dialog":
            self._in_dialog = False

class HistoryComparisonParser(HTMLParser):

    def __init__(self):
        super().__init__()

        self.toolbar = None
        self.status = None
        self.clear_button = None
        self.compare_button = None
        self.hidden_fields = {}
        self.values = {}

        self.choices = []
        self.choice_rows = []
        self.scripts = []

        self._row_id = None
        self._in_toolbar = False
        self._value_id = None

    def handle_starttag(self, tag, attrs):

        attrs = dict(attrs)
        element_id = attrs.get("id")

        if tag == "tr":
            self._row_id = attrs.get("data-mock-id")

        elif element_id == "history-comparison-controls":
            self.toolbar = attrs
            self._in_toolbar = True

        elif element_id == "history-comparison-status":
            self.status = attrs

        elif element_id == "history-comparison-clear":
            self.clear_button = attrs

        elif element_id == "history-comparison-submit":
            self.compare_button = attrs

        elif (
            tag == "input"
            and self._in_toolbar
            and attrs.get("type") == "hidden"
        ):
            self.hidden_fields[attrs["name"]] = attrs.get(
                "value", ""
            )

        elif (
            tag == "td"
            and element_id
            and element_id.startswith("comparison-")
        ):
            self._value_id = element_id
            self.values[element_id] = ""

        elif tag == "input" and attrs.get("name") == "compare":
            self.choices.append(attrs)
            self.choice_rows.append(self._row_id)

        elif tag == "script":
            self.scripts.append(attrs.get("src"))

    def handle_data(self, data):

        if self._value_id:
            self.values[self._value_id] += data

    def handle_endtag(self, tag):

        if tag == "td" and self._value_id:

            self.values[self._value_id] = (
                self.values[self._value_id].strip()
            )

            self._value_id = None

        if tag == "form":
            self._in_toolbar = False

        if tag == "tr":
            self._row_id = None

class GoalsFormParser(HTMLParser):

    def __init__(self):
        super().__init__()

        self.elements = {}
        self.labels = set()
        self.scripts = []
        self._in_form = False

    def handle_starttag(self, tag, attrs):

        attrs = dict(attrs)

        if tag == "script" and "src" in attrs:
            self.scripts.append(attrs)

        if tag == "form":
            self._in_form = attrs.get("id") == "goals-form"

        if self._in_form:

            if "id" in attrs:
                self.elements[attrs["id"]] = (tag, attrs)

            if tag == "label" and "for" in attrs:
                self.labels.add(attrs["for"])

    def handle_endtag(self, tag):

        if tag == "form":
            self._in_form = False

class GoalHistoryParser(HTMLParser):

    def __init__(self):
        super().__init__()

        self.rows = []
        self.controls = []

        self._in_table = False
        self._row = None
        self._cell = None

    def handle_starttag(self, tag, attrs):

        attrs = dict(attrs)

        if (
            tag == "table"
            and attrs.get("id") == "goal-history-table"
        ):
            self._in_table = True

        if not self._in_table:
            return

        if tag == "tr" and "data-goal-version-id" in attrs:

            self._row = (
                int(attrs["data-goal-version-id"]),
                []
            )

        elif self._row is not None and tag in ("th", "td"):

            self._cell = []

        if tag in (
            "a", "button", "form",
            "input", "select", "textarea"
        ):
            self.controls.append(tag)

    def handle_data(self, data):

        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag):

        if not self._in_table:
            return

        if tag in ("th", "td") and self._cell is not None:

            self._row[1].append(
                " ".join(
                    "".join(self._cell).split()
                )
            )

            self._cell = None

        elif tag == "tr" and self._row is not None:

            self.rows.append(self._row)
            self._row = None

        elif tag == "table":

            self._in_table = False

class TestRoutes(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.project_root = Path(__file__).resolve().parents[1]

        self.db_path = (
            Path(self.temp_dir.name)
            / "data"
            / "cet_tracker.db"
        )

        self.settings_path = (
            Path(self.temp_dir.name)
            / "settings.json"
        )

        self.knowledge_dir = (
            self.project_root / "knowledge_base"
        )

        self.app = create_app(
            db_path=self.db_path,
            knowledge_dir=self.knowledge_dir,
            settings_path=self.settings_path
        )

        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def test_app_creation(self):
        self.assertIsInstance(self.app, Flask)

    def test_home_page(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)

        self.assertIn(
            "MBA CET Mock Test Tracker",
            response.get_data(as_text=True)
        )

        self.assertNotIn(
            "Stage 1 - Project Initialization",
            response.get_data(as_text=True)
        )

    def test_static_css(self):
        response = self.client.get(
            "/static/css/style.css"
        )
        self.addCleanup(response.close)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "text/css")

    def test_unknown_route(self):
        response = self.client.get("/invalid-route")

        self.assertEqual(response.status_code, 404)

    def test_startup_loads_knowledge(self):
        knowledge = self.app.extensions["knowledge"]

        self.assertEqual(len(knowledge), 9)

        pattern = get_active_pattern(knowledge)

        self.assertEqual(pattern["id"], "pattern2027")

        with self.assertRaises(TypeError):
            knowledge["exam_pattern"] = {}

    def test_startup_creates_database(self):
        self.assertTrue(self.db_path.is_file())

        self.assertEqual(
            self.app.config["DATABASE_PATH"],
            self.db_path
        )

        with closing(connect_db(self.db_path)) as conn:
            version = conn.execute(
                "PRAGMA user_version"
            ).fetchone()[0]

            tables = conn.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                AND name NOT LIKE 'sqlite_%'
                """
            ).fetchall()

            self.assertEqual(version, 2)

            self.assertEqual(
                {row["name"] for row in tables},
                {"institutes", "mock_tests", "goals"}
            )

    def test_startup_does_not_seed_data(self):
        with closing(connect_db(self.db_path)) as conn:
            self.assertEqual(len(list_institutes(conn)), 0)
            self.assertEqual(len(list_mocks(conn)), 0)
            self.assertIsNone(get_current_goals(conn))

    def test_startup_rejects_missing_knowledge(self):
        db_path = (
            Path(self.temp_dir.name)
            / "missing_knowledge"
            / "test.db"
        )

        missing_dir = (
            Path(self.temp_dir.name)
            / "nonexistent_knowledge"
        )

        with self.assertRaises(KnowledgeValidationError):
            create_app(
                db_path=db_path,
                knowledge_dir=missing_dir,
                settings_path=self.settings_path
            )

        self.assertFalse(db_path.exists())

    def test_startup_rejects_invalid_configuration(self):
        invalid_dir = (
            Path(self.temp_dir.name)
            / "invalid_knowledge"
        )

        shutil.copytree(
            self.knowledge_dir,
            invalid_dir
        )

        cases = (
            ("exam_pattern.json", "pattern2027", "marks", 200),
            ("analysis_rules.json", "defaults", "bonus_enabled", True)
        )

        for filename, record_id, field, value in cases:
            with self.subTest(filename=filename, field=field):
                path = invalid_dir / filename

                original = path.read_text(encoding="utf-8")
                data = json.loads(original)

                record = next(
                    r for r in data["records"]
                    if r["id"] == record_id
                )

                record["value"][field] = value

                path.write_text(
                    json.dumps(data),
                    encoding="utf-8"
                )

                db_path = (
                    Path(self.temp_dir.name)
                    / "invalid.db"
                )

                try:
                    with self.assertRaises(KnowledgeValidationError):
                        create_app(
                            db_path=db_path,
                            knowledge_dir=invalid_dir,
                            settings_path=self.settings_path
                        )

                    self.assertFalse(db_path.exists())

                finally:
                    path.write_text(
                        original,
                        encoding="utf-8"
                    )

    def test_invalid_knowledge_preserves_existing_database(self):
        before = self.db_path.read_bytes()

        missing_dir = (
            Path(self.temp_dir.name)
            / "missing_knowledge"
        )

        with self.assertRaises(KnowledgeValidationError):
            create_app(
                db_path=self.db_path,
                knowledge_dir=missing_dir,
                settings_path=self.settings_path
            )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_restart_preserves_database_data(self):
        with closing(connect_db(self.db_path)) as conn:
            with conn:
                get_or_create_institute(
                    conn,
                    "Test Institute"
                )

        restarted_app = create_app(
            db_path=self.db_path,
            knowledge_dir=self.knowledge_dir,
            settings_path=self.settings_path
        )

        self.assertEqual(
            restarted_app.config["DATABASE_PATH"],
            self.db_path
        )

        with closing(connect_db(self.db_path)) as conn:
            institutes = list_institutes(conn)

            self.assertEqual(len(institutes), 1)

            self.assertEqual(
                institutes[0]["name"],
                "Test Institute"
            )

    def test_startup_preserves_corrupt_database(self):
        corrupt_path = (
            Path(self.temp_dir.name)
            / "corrupt.db"
        )

        original = b"This is not a SQLite database."

        corrupt_path.write_bytes(original)

        with self.assertRaises(sqlite3.DatabaseError):
            create_app(
                db_path=corrupt_path,
                knowledge_dir=self.knowledge_dir,
                settings_path=self.settings_path
            )

        self.assertEqual(
            corrupt_path.read_bytes(),
            original
        )

    def parse_page(self, path, client=None):
        client = client if client is not None else self.client

        response = client.get(path)

        self.assertEqual(response.status_code, 200)

        parser = LayoutParser()
        parser.feed(response.get_data(as_text=True))

        return parser

    def test_layout_renders_all_navigation_pages(self):
        for path, title in PAGES:
            with self.subTest(path=path):
                page = self.parse_page(path)

                self.assertEqual(
                    " ".join(page.heading).strip(),
                    title
                )

    def test_layout_contains_six_navigation_links(self):
        page = self.parse_page("/")

        self.assertEqual(
            [href for href, _ in page.nav_links],
            [path for path, _ in PAGES]
        )

    def test_layout_highlights_current_page(self):
        for path, _ in PAGES:
            with self.subTest(path=path):
                page = self.parse_page(path)

                current = [
                    href
                    for href, value in page.nav_links
                    if value == "page"
                ]

                self.assertEqual(current, [path])

    def test_layout_default_theme_and_stylesheet_order(self):
        self.assertIsInstance(
            self.app.extensions["theme_manager"],
            ThemeManager
        )

        page = self.parse_page("/")

        self.assertEqual(page.theme_id, "light")

        self.assertEqual(page.stylesheets, [
            "/static/css/themes.css",
            "/static/css/themes/light.css",
            "/static/css/style.css"
        ])

        self.assertFalse(self.settings_path.exists())

    def test_layout_uses_saved_theme_on_every_page(self):
        for theme_id in (
            "light",
            "dark",
            "high-contrast-light",
            "high-contrast-dark"
        ):
            self.settings_path.write_text(
                json.dumps({"theme": theme_id}),
                encoding="utf-8"
            )

            for path, _ in PAGES:
                with self.subTest(
                    theme=theme_id,
                    path=path
                ):
                    page = self.parse_page(path)

                    self.assertEqual(
                        page.theme_id,
                        theme_id
                    )

                    self.assertEqual(
                        page.stylesheets,
                        [
                            "/static/css/themes.css",
                            f"/static/css/themes/{theme_id}.css",
                            "/static/css/style.css"
                        ]
                    )

    def test_layout_restores_theme_on_restart(self):
        self.settings_path.write_text(
            json.dumps({"theme": "high-contrast-dark"}),
            encoding="utf-8"
        )

        restarted = create_app(
            db_path=self.db_path,
            knowledge_dir=self.knowledge_dir,
            settings_path=self.settings_path
        )

        restarted.config["TESTING"] = True

        page = self.parse_page(
            "/",
            client=restarted.test_client()
        )

        self.assertEqual(
            page.theme_id,
            "high-contrast-dark"
        )

    def test_layout_invalid_saved_theme_does_not_rewrite(self):
        self.settings_path.write_text(
            '{"theme": "../invalid"}',
            encoding="utf-8"
        )

        before = self.settings_path.read_bytes()

        page = self.parse_page("/")

        self.assertEqual(page.theme_id, "light")

        self.assertEqual(
            self.settings_path.read_bytes(),
            before
        )

    def test_layout_get_requests_are_read_only(self):
        before = self.db_path.read_bytes()

        for path, _ in PAGES:
            self.parse_page(path)

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

        self.assertFalse(self.settings_path.exists())

    def test_layout_unimplemented_posts_do_not_modify_records(self):
        before = self.db_path.read_bytes()

        for path in ("/goals",):
            with self.subTest(path=path):
                response = self.client.post(path)

                self.assertEqual(
                    response.status_code,
                    403
                )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

        self.assertFalse(self.settings_path.exists())

    def test_layout_has_skip_link_and_main_landmark(self):
        for path, _ in PAGES:
            with self.subTest(path=path):
                page = self.parse_page(path)

                self.assertTrue(page.skip_link)

                self.assertEqual(
                    page.main_ids,
                    ["main-content"]
                )

    def test_layout_bundled_stylesheets_served_locally(self):
        files = (
            "themes.css",
            "themes/light.css",
            "themes/dark.css",
            "themes/high-contrast-light.css",
            "themes/high-contrast-dark.css"
        )

        for filename in files:
            with self.subTest(filename=filename):
                response = self.client.get(
                    f"/static/css/{filename}"
                )

                self.addCleanup(response.close)

                self.assertEqual(
                    response.status_code,
                    200
                )

                self.assertEqual(
                    response.mimetype,
                    "text/css"
                )

    def test_shared_layout_css_has_no_hardcoded_colors(self):
        css = (
            self.project_root
            / "static"
            / "css"
            / "style.css"
        ).read_text(encoding="utf-8")

        self.assertNotRegex(
            css,
            r"(?i)#[0-9a-f]{3,8}\b|\b(?:rgba?|hsla?)\s*\("
        )

    def parse_settings_ui(self, path="/settings"):
        response = self.client.get(path)

        self.assertEqual(response.status_code, 200)

        parser = SettingsParser()
        parser.feed(response.get_data(as_text=True))

        return parser

    def post_theme(self, data):
        token = self.parse_settings_ui().csrf_token or ""

        return self.client.post(
            "/settings",
            data={**data, "csrf_token": token}
        )

    def test_settings_displays_available_themes(self):
        page = self.parse_settings_ui()

        manager = self.app.extensions["theme_manager"]

        self.assertTrue(page.theme_form)
        self.assertTrue(page.save_button)
        self.assertTrue(page.csrf_token)

        self.assertEqual(
            page.theme_options,
            [theme["id"] for theme in manager.list_themes()]
        )

        self.assertEqual(page.selected_themes, ["light"])

    def test_settings_options_follow_manager_registry(self):
        manager = self.app.extensions["theme_manager"]

        available = [manager.get_active_theme()]

        with patch.object(
            manager,
            "list_themes",
            return_value=available
        ):
            page = self.parse_settings_ui()

        self.assertEqual(page.theme_options, ["light"])

    def test_settings_selected_theme_matches_saved_preference(self):
        self.settings_path.write_text(
            '{"theme": "dark", "other": true}',
            encoding="utf-8"
        )

        before = self.settings_path.read_bytes()

        page = self.parse_settings_ui()

        self.assertEqual(page.selected_themes, ["dark"])
        self.assertEqual(page.theme_id, "dark")

        self.assertEqual(
            self.settings_path.read_bytes(),
            before
        )

    def test_settings_save_all_themes(self):
        manager = self.app.extensions["theme_manager"]

        for theme in manager.list_themes():
            theme_id = theme["id"]

            with self.subTest(theme=theme_id):
                response = self.post_theme({
                    "theme": theme_id
                })

                self.assertEqual(
                    response.status_code,
                    303
                )

                self.assertEqual(
                    response.headers["Location"],
                    "/settings"
                )

                saved = json.loads(
                    self.settings_path.read_text(
                        encoding="utf-8"
                    )
                )

                self.assertEqual(
                    saved["theme"],
                    theme_id
                )

                for path, _ in PAGES:
                    page = self.parse_page(path)

                    self.assertEqual(
                        page.theme_id,
                        theme_id
                    )

                    self.assertEqual(
                        page.stylesheets[1],
                        f"/static/css/themes/{theme_id}.css"
                    )

    def test_settings_selection_survives_restart(self):
        response = self.post_theme({
            "theme": "high-contrast-dark"
        })

        self.assertEqual(
            response.status_code,
            303
        )

        restarted = create_app(
            db_path=self.db_path,
            knowledge_dir=self.knowledge_dir,
            settings_path=self.settings_path
        )

        restarted.config["TESTING"] = True

        page = self.parse_page(
            "/",
            client=restarted.test_client()
        )

        self.assertEqual(
            page.theme_id,
            "high-contrast-dark"
        )

    def test_settings_preserves_other_preferences_and_database(self):
        self.settings_path.write_text(
            '{"theme": "light", "other": {"enabled": true}}',
            encoding="utf-8"
        )

        before = self.db_path.read_bytes()

        response = self.post_theme({
            "theme": "dark"
        })

        self.assertEqual(
            response.status_code,
            303
        )

        self.assertEqual(
            json.loads(
                self.settings_path.read_text(
                    encoding="utf-8"
                )
            ),
            {
                "theme": "dark",
                "other": {"enabled": True}
            }
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_settings_invalid_selection_preserves_preferences(self):
        self.settings_path.write_text(
            '{"theme": "dark", "other": true}',
            encoding="utf-8"
        )

        before = self.settings_path.read_bytes()

        invalid_forms = (
            {},
            {"theme": ""},
            {"theme": "unknown"},
            {"theme": "../light"},
            {"theme": ["light", "dark"]}
        )

        for data in invalid_forms:
            with self.subTest(data=data):
                response = self.post_theme(data)

                self.assertEqual(
                    response.status_code,
                    400
                )

                self.assertIn(
                    "Invalid theme selection.",
                    response.get_data(as_text=True)
                )

                self.assertEqual(
                    self.settings_path.read_bytes(),
                    before
                )
    def test_settings_invalid_selection_does_not_create_preferences(self):
        response = self.post_theme({
            "theme": "unknown"
        })

        self.assertEqual(
            response.status_code,
            400
        )

        self.assertFalse(
            self.settings_path.exists()
        )

    def test_settings_rejects_invalid_form_token(self):
        self.settings_path.write_text(
            '{"theme": "light"}',
            encoding="utf-8"
        )

        before = self.settings_path.read_bytes()

        for data in (
            {"theme": "dark"},
            {"theme": "dark", "csrf_token": "invalid"}
        ):
            with self.subTest(data=data):
                response = self.client.post(
                    "/settings",
                    data=data
                )

                self.assertEqual(
                    response.status_code,
                    403
                )

                self.assertEqual(
                    self.settings_path.read_bytes(),
                    before
                )

    def test_settings_write_failure_preserves_preferences(self):
        self.settings_path.write_text(
            '{"theme": "light"}',
            encoding="utf-8"
        )

        before = self.settings_path.read_bytes()

        manager = self.app.extensions["theme_manager"]

        with patch.object(
            manager,
            "set_theme",
            side_effect=OSError("Simulated write failure")
        ):
            response = self.post_theme({
                "theme": "dark"
            })

        self.assertEqual(
            response.status_code,
            500
        )

        self.assertIn(
            "Unable to save theme.",
            response.get_data(as_text=True)
        )

        self.assertEqual(
            self.settings_path.read_bytes(),
            before
        )

    def test_layout_navigation_toggle_accessibility(self):

        for path, _ in PAGES:

            with self.subTest(path=path):

                page = self.parse_settings_ui(path)

                self.assertEqual(
                    page.nav_id,
                    "main-navigation"
                )

                self.assertIsNotNone(
                    page.nav_toggle
                )

                self.assertEqual(
                    page.nav_toggle.get("type"),
                    "button"
                )

                self.assertEqual(
                    page.sidebar_id,
                    "app-sidebar"
                )

                self.assertEqual(
                    page.nav_toggle.get("aria-controls"),
                    page.sidebar_id
                )

                self.assertEqual(
                    page.nav_toggle.get("aria-label"),
                    "Collapse navigation"
                )

                self.assertEqual(
                    page.nav_toggle.get("aria-expanded"),
                    "true"
                )

                self.assertIn(
                    "hidden",
                    page.nav_toggle
                )

    def test_layout_navigation_script_is_local(self):
        page = self.parse_settings_ui("/")

        scripts = [
            script for script in page.scripts
            if script["src"] == "/static/js/navigation.js"
        ]

        self.assertEqual(
            len(scripts),
            1
        )

        self.assertIn(
            "defer",
            scripts[0]
        )

        response = self.client.get(
            "/static/js/navigation.js"
        )

        self.addCleanup(response.close)

        self.assertEqual(
            response.status_code,
            200
        )

        self.assertIn(
            response.mimetype,
            ("text/javascript", "application/javascript")
        )

    def test_global_theme_selector_is_present_once_in_header(self):
        endpoints = {
            "/": "dashboard",
            "/mocks/add": "add_mock",
            "/mocks": "mock_history",
            "/analytics": "analytics_page",
            "/goals": "goals_page",
            "/settings": "settings_page"
        }

        manager = self.app.extensions["theme_manager"]

        theme_ids = [
            theme["id"] for theme in manager.list_themes()
        ]

        for path, _ in PAGES:

            with self.subTest(path=path):

                page = self.parse_settings_ui(path)

                self.assertEqual(
                    page.theme_form_count,
                    1
                )

                self.assertEqual(
                    page.header_theme_form_count,
                    1
                )

                self.assertTrue(page.csrf_token)
                self.assertTrue(page.save_button)

                self.assertEqual(
                    page.return_destinations,
                    [endpoints[path]]
                )

                self.assertEqual(
                    page.theme_options,
                    theme_ids
                )

                self.assertEqual(
                    page.selected_themes,
                    ["light"]
                )

    def test_global_theme_submission_returns_to_origin(self):

        before = self.db_path.read_bytes()

        for index, (path, _) in enumerate(PAGES):

            with self.subTest(path=path):

                page = self.parse_settings_ui(path)

                theme_id = (
                    "dark" if index % 2 == 0 else "light"
                )

                response = self.client.post(
                    "/settings",
                    data={
                        "csrf_token": page.csrf_token or "",
                        "theme": theme_id,
                        "return_to": (
                            page.return_destinations[0]
                            if page.return_destinations else ""
                        )
                    }
                )

                self.assertEqual(
                    response.status_code,
                    303
                )

                self.assertEqual(
                    response.headers["Location"],
                    path
                )

                updated = self.parse_settings_ui(path)

                self.assertEqual(
                    updated.theme_id,
                    theme_id
                )

                self.assertEqual(
                    updated.selected_themes,
                    [theme_id]
                )

                saved = json.loads(
                    self.settings_path.read_text(
                        encoding="utf-8"
                    )
                )

                self.assertEqual(
                    saved["theme"],
                    theme_id
                )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_invalid_theme_return_destination_preserves_settings(self):
        self.settings_path.write_text(
            '{"theme": "light", "other": true}',
            encoding="utf-8"
        )

        before = self.settings_path.read_bytes()

        invalid_destinations = (
            "",
            "https://example.invalid",
            "//example.invalid",
            "/mocks",
            "static",
            "unknown",
            ["dashboard", "settings_page"]
        )

        for destination in invalid_destinations:

            with self.subTest(destination=destination):

                response = self.post_theme({
                    "theme": "dark",
                    "return_to": destination
                })

                self.assertEqual(
                    response.status_code,
                    400
                )

                self.assertIn(
                    "Invalid return destination.",
                    response.get_data(as_text=True)
                )

                self.assertEqual(
                    self.settings_path.read_bytes(),
                    before
                )

    def test_invalid_return_destination_does_not_create_settings(self):
        response = self.post_theme({
            "theme": "dark",
            "return_to": "unknown"
        })

        self.assertEqual(
            response.status_code,
            400
        )

        self.assertFalse(
            self.settings_path.exists()
        )

    def test_compact_navigation_has_accessible_links_and_icons(self):
        for path, _ in PAGES:

            with self.subTest(path=path):

                page = self.parse_settings_ui(path)

                self.assertEqual(
                    page.nav_labels,
                    list(PAGES)
                )

                self.assertEqual(
                    page.nav_icons,
                    [href for href, _ in PAGES]
                )

    def test_theme_submit_button_is_noscript_only(self):

        for path, _ in PAGES:

            with self.subTest(path=path):

                page = self.parse_settings_ui(path)

                self.assertEqual(
                    page.theme_submit_buttons,
                    1
                )

                self.assertEqual(
                    page.noscript_submit_buttons,
                    1
                )

    def test_chart_assets_served_locally(self):

        scripts = (
            "vendor/chart.umd.min.js",
            "js/charts.js"
        )

        for filename in scripts:

            with self.subTest(filename=filename):

                response = self.client.get(
                    f"/static/{filename}"
                )

                self.addCleanup(response.close)

                self.assertEqual(
                    response.status_code,
                    200
                )

                self.assertIn(
                    response.mimetype,
                    (
                        "text/javascript",
                        "application/javascript"
                    )
                )

                expected = (
                    self.project_root
                    / "static"
                    / filename
                ).read_bytes()

                self.assertEqual(
                    response.get_data(),
                    expected
                )
    def parse_mock_form(self):
        response = self.client.get("/mocks/add")
        self.assertEqual(response.status_code, 200)

        page = MockFormParser()
        page.feed(response.get_data(as_text=True))

        return page

    def test_mock_form_renders_accessible_fields(self):
        page = self.parse_mock_form()

        self.assertIsNotNone(page.form)
        self.assertEqual(page.form.get("action"), "/mocks/add")
        self.assertEqual(
            page.form.get("method", "").lower(),
            "post"
        )

        required = (
            "mock_name",
            "institute_name",
            "test_date",
            "difficulty",
            "lr_marks",
            "ar_marks",
            "qa_marks",
            "varc_marks",
            "confirm_format"
        )

        for name in (*required, "notes"):

            with self.subTest(field=name):
                self.assertIn(name, page.fields)

                field = page.fields[name]

                self.assertIn(
                    field.get("id"),
                    page.labels
                )

                if name in required:
                    self.assertIn("required", field)

        for name, limit in (
            ("mock_name", "160"),
            ("institute_name", "120"),
            ("notes", "2000")
        ):
            self.assertEqual(
                page.fields[name].get("maxlength"),
                limit
            )

        self.assertNotIn(
            "required",
            page.fields["notes"]
        )

    def test_mock_form_uses_2027_section_limits(self):
        page = self.parse_mock_form()

        self.assertIsNotNone(page.form)

        maxima = {
            "lr_marks": "60",
            "ar_marks": "10",
            "qa_marks": "40",
            "varc_marks": "40"
        }

        for name, maximum in maxima.items():

            with self.subTest(field=name):
                field = page.fields[name]

                self.assertEqual(field.get("type"), "number")
                self.assertEqual(field.get("min"), "0")
                self.assertEqual(field.get("max"), maximum)
                self.assertEqual(field.get("step"), "1")
                self.assertEqual(field.get("value", ""), "")

        self.assertIn("mock-total", page.outputs)
        self.assertIn("mock-percentage", page.outputs)

        self.assertNotIn("total", page.fields)
        self.assertNotIn("percentage", page.fields)

    def test_mock_form_defaults_to_today_without_difficulty(self):
        from datetime import date

        today = date.today().isoformat()
        page = self.parse_mock_form()

        self.assertIsNotNone(page.form)

        field = page.fields["test_date"]

        self.assertEqual(field.get("type"), "date")
        self.assertEqual(field.get("value"), today)
        self.assertEqual(field.get("max"), today)

        self.assertEqual(page.difficulties, [
            ("", True),
            ("Easy", False),
            ("Medium", False),
            ("Hard", False)
        ])

    def test_mock_form_offers_existing_institutes(self):

        with closing(connect_db(self.db_path)) as conn:

            with conn:
                get_or_create_institute(conn, "Zeta Institute")
                get_or_create_institute(conn, "Alpha & Beta")

        before = self.db_path.read_bytes()

        page = self.parse_mock_form()

        self.assertIsNotNone(page.form)

        self.assertEqual(
            page.fields["institute_name"].get("list"),
            "institute-options"
        )

        self.assertEqual(
            page.institutes,
            ["Alpha & Beta", "Zeta Institute"]
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_mock_form_requires_confirmation_and_enables_save(self):
        page = self.parse_mock_form()

        self.assertIsNotNone(page.form)

        token = page.fields["csrf_token"]

        self.assertEqual(token.get("type"), "hidden")
        self.assertTrue(token.get("value"))

        confirmation = page.fields["confirm_format"]

        self.assertEqual(
            confirmation.get("type"),
            "checkbox"
        )

        self.assertEqual(confirmation.get("value"), "1")
        self.assertIn("required", confirmation)
        self.assertNotIn("checked", confirmation)

        self.assertIsNotNone(page.save_button)
        self.assertNotIn("disabled", page.save_button)

    def test_mock_form_script_is_local(self):
        page = self.parse_mock_form()

        scripts = [
            script for script in page.scripts
            if script["src"] == "/static/js/mock_form.js"
        ]

        self.assertEqual(len(scripts), 1)
        self.assertIn("defer", scripts[0])

        response = self.client.get(
            "/static/js/mock_form.js"
        )

        self.addCleanup(response.close)

        self.assertEqual(response.status_code, 200)

        self.assertIn(
            response.mimetype,
            (
                "text/javascript",
                "application/javascript"
            )
        )
    def test_csrf_token_is_unique_per_session(self):

        first = self.parse_settings_ui()

        other_client = self.app.test_client()
        response = other_client.get("/settings")

        self.assertEqual(response.status_code, 200)

        second = SettingsParser()
        second.feed(response.get_data(as_text=True))

        self.assertTrue(first.csrf_token)
        self.assertTrue(second.csrf_token)

        self.assertNotEqual(
            first.csrf_token,
            second.csrf_token
        )

    def test_csrf_token_cannot_be_used_by_another_session(self):

        first = self.parse_settings_ui()

        other_client = self.app.test_client()
        other_client.get("/settings")

        response = other_client.post(
            "/settings",
            data={
                "theme": "dark",
                "csrf_token": first.csrf_token
            }
        )

        self.assertEqual(response.status_code, 403)

        self.assertFalse(self.settings_path.exists())

    def test_csrf_token_requires_initialized_session(self):

        page = self.parse_settings_ui()

        new_client = self.app.test_client()

        response = new_client.post(
            "/settings",
            data={
                "theme": "dark",
                "csrf_token": page.csrf_token
            }
        )

        self.assertEqual(response.status_code, 403)

        self.assertFalse(self.settings_path.exists())

    def test_csrf_token_is_consistent_within_session(self):

        first = self.parse_settings_ui("/")

        second = self.parse_settings_ui("/settings")
        mock_page = self.parse_mock_form()

        self.assertTrue(first.csrf_token)

        self.assertEqual(
            first.csrf_token,
            second.csrf_token
        )

        self.assertEqual(
            first.csrf_token,
            mock_page.fields["csrf_token"]["value"]
        )

    def mock_post_data(self, **changes):
        from datetime import date

        page = self.parse_mock_form()

        data = {
            "csrf_token": page.fields["csrf_token"]["value"],
            "mock_name": "Synthetic Mock",
            "institute_name": "Synthetic Institute",
            "test_date": date.today().isoformat(),
            "difficulty": "Medium",
            "lr_marks": "45",
            "ar_marks": "8",
            "qa_marks": "30",
            "varc_marks": "32",
            "notes": "Synthetic test notes",
            "confirm_format": "1"
        }

        data.update(changes)

        return data

    def assert_no_mock_writes(self):

        with closing(connect_db(self.db_path)) as conn:
            self.assertEqual(len(list_institutes(conn)), 0)
            self.assertEqual(len(list_mocks(conn)), 0)
            self.assertIsNone(get_current_goals(conn))

    def test_mock_post_saves_result_and_redirects(self):
        data = self.mock_post_data()

        response = self.client.post(
            "/mocks/add",
            data=data
        )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/mocks")

        self.assertEqual(
            self.client.get("/mocks").status_code,
            200
        )

        with closing(connect_db(self.db_path)) as conn:

            mocks = list_mocks(conn)

            self.assertEqual(len(mocks), 1)
            self.assertEqual(len(list_institutes(conn)), 1)

            mock = mocks[0]

            self.assertEqual(mock["mock_name"], data["mock_name"])
            self.assertEqual(
                mock["institute_name"],
                data["institute_name"]
            )
            self.assertEqual(mock["test_date"], data["test_date"])
            self.assertEqual(mock["difficulty"], "Medium")
            self.assertEqual(mock["pattern_id"], "pattern2027")
            self.assertEqual(mock["notes"], data["notes"])

            for key in (
                "lr_marks",
                "ar_marks",
                "qa_marks",
                "varc_marks"
            ):
                self.assertEqual(mock[key], int(data[key]))

            self.assertNotIn("total", mock.keys())
            self.assertNotIn("percentage", mock.keys())

    def test_mock_post_accepts_zero_and_maximum_marks(self):

        for name, scores in (
            ("Zero result", (0, 0, 0, 0)),
            ("Full result", (60, 10, 40, 40))
        ):
            data = self.mock_post_data(
                mock_name=name,
                lr_marks=str(scores[0]),
                ar_marks=str(scores[1]),
                qa_marks=str(scores[2]),
                varc_marks=str(scores[3])
            )

            # Notes are optional.
            data.pop("notes")

            response = self.client.post(
                "/mocks/add",
                data=data
            )

            self.assertEqual(response.status_code, 303)

        with closing(connect_db(self.db_path)) as conn:

            rows = list_mocks(conn)

            self.assertEqual(len(rows), 2)

            for row, expected in zip(rows, (
                (0, 0, 0, 0),
                (60, 10, 40, 40)
            )):
                self.assertEqual(
                    tuple(row[key] for key in (
                        "lr_marks",
                        "ar_marks",
                        "qa_marks",
                        "varc_marks"
                    )),
                    expected
                )

                self.assertEqual(row["notes"], "")

    def test_mock_post_reuses_normalized_institute(self):

        with closing(connect_db(self.db_path)) as conn:

            with conn:
                institute_id = get_or_create_institute(
                    conn,
                    "Alpha Institute"
                )

        response = self.client.post(
            "/mocks/add",
            data=self.mock_post_data(
                institute_name="  ALPHA   INSTITUTE  "
            )
        )

        self.assertEqual(response.status_code, 303)

        with closing(connect_db(self.db_path)) as conn:

            self.assertEqual(len(list_institutes(conn)), 1)

            mock = list_mocks(conn)[0]

            self.assertEqual(mock["institute_id"], institute_id)
            self.assertEqual(
                mock["institute_name"],
                "Alpha Institute"
            )

    def test_mock_post_rejects_invalid_marks(self):

        invalid = (
            ("lr_marks", ""),
            ("lr_marks", "-1"),
            ("lr_marks", "61"),
            ("ar_marks", "11"),
            ("qa_marks", "41"),
            ("varc_marks", "41"),
            ("qa_marks", "30.5"),
            ("lr_marks", "1.0"),
            ("lr_marks", "1e1"),
            ("lr_marks", "NaN")
        )

        for field, value in invalid:

            with self.subTest(field=field, value=value):

                response = self.client.post(
                    "/mocks/add",
                    data=self.mock_post_data(**{field: value})
                )

                self.assertEqual(response.status_code, 400)

                self.assert_no_mock_writes()

    def test_mock_post_rejects_invalid_fields_and_format(self):
        from datetime import date, timedelta

        invalid = (
            ("mock_name", ""),
            ("mock_name", "   "),
            ("mock_name", "A" * 161),
            ("institute_name", "  "),
            ("institute_name", "A" * 121),
            ("test_date", "2026-02-30"),
            ("test_date", "20261201"),
            (
                "test_date",
                (date.today() + timedelta(days=1)).isoformat()
            ),
            ("difficulty", ""),
            ("difficulty", "Extreme"),
            ("confirm_format", "0"),
            ("confirm_format", "yes"),
            ("notes", "A" * 2001)
        )

        for field, value in invalid:

            with self.subTest(field=field):

                response = self.client.post(
                    "/mocks/add",
                    data=self.mock_post_data(**{field: value})
                )

                self.assertEqual(response.status_code, 400)

                self.assert_no_mock_writes()

    def test_mock_post_rejects_missing_or_repeated_fields(self):

        required = (
            "mock_name",
            "institute_name",
            "test_date",
            "difficulty",
            "lr_marks",
            "ar_marks",
            "qa_marks",
            "varc_marks",
            "confirm_format"
        )

        for field in required:

            with self.subTest(missing=field):

                data = self.mock_post_data()

                del data[field]

                response = self.client.post(
                    "/mocks/add",
                    data=data
                )

                self.assertEqual(response.status_code, 400)

                self.assert_no_mock_writes()

        for field, values in (
            ("lr_marks", ["45", "46"]),
            ("institute_name", ["First", "Second"]),
            ("notes", ["First", "Second"])
        ):
            with self.subTest(repeated=field):

                response = self.client.post(
                    "/mocks/add",
                    data=self.mock_post_data(**{field: values})
                )

                self.assertEqual(response.status_code, 400)

                self.assert_no_mock_writes()

    def test_mock_post_rejects_invalid_csrf(self):

        for mode in ("missing", "invalid", "repeated"):

            with self.subTest(mode=mode):

                data = self.mock_post_data()

                if mode == "missing":
                    del data["csrf_token"]

                elif mode == "invalid":
                    data["csrf_token"] = "invalid"

                else:
                    token = data["csrf_token"]
                    data["csrf_token"] = [token, token]

                response = self.client.post(
                    "/mocks/add",
                    data=data
                )

                self.assertEqual(response.status_code, 403)

                self.assert_no_mock_writes()

    def test_mock_post_preserves_form_input_on_validation_error(self):

        data = self.mock_post_data(
            mock_name="<Example & Test>",
            lr_marks="61",
            notes="Unchanged notes"
        )

        response = self.client.post(
            "/mocks/add",
            data=data
        )

        self.assertEqual(response.status_code, 400)

        html = response.get_data(as_text=True)

        page = MockFormParser()
        page.feed(html)

        self.assertEqual(
            page.fields["mock_name"].get("value"),
            data["mock_name"]
        )

        self.assertEqual(
            page.fields["institute_name"].get("value"),
            data["institute_name"]
        )

        self.assertEqual(
            page.fields["test_date"].get("value"),
            data["test_date"]
        )

        self.assertEqual(
            page.fields["qa_marks"].get("value"),
            "30"
        )

        self.assertIn(("Medium", True), page.difficulties)

        self.assertIn(
            "checked",
            page.fields["confirm_format"]
        )

        self.assertIn("Unchanged notes", html)
        self.assertIn('role="alert"', html)

        self.assert_no_mock_writes()

    def test_mock_post_blocks_probable_duplicate(self):

        data = self.mock_post_data()

        first = self.client.post("/mocks/add", data=data)

        self.assertEqual(first.status_code, 303)

        second = self.client.post("/mocks/add", data=data)

        self.assertEqual(second.status_code, 409)

        self.assertIn(
            "duplicate",
            second.get_data(as_text=True).lower()
        )

        with closing(connect_db(self.db_path)) as conn:

            self.assertEqual(len(list_mocks(conn)), 1)
            self.assertEqual(len(list_institutes(conn)), 1)

    def test_mock_post_rolls_back_new_institute_on_write_failure(self):

        data = self.mock_post_data()

        with patch(
            "app.create_mock",
            side_effect=sqlite3.OperationalError(
                "synthetic write failure"
            ),
            create=True
        ):
            response = self.client.post(
                "/mocks/add",
                data=data
            )

        self.assertEqual(response.status_code, 503)

        self.assertNotIn(
            "synthetic write failure",
            response.get_data(as_text=True)
        )

        self.assert_no_mock_writes()

    def prepare_duplicate_warning(self, **changes):
        original = self.mock_post_data()

        first = self.client.post(
            "/mocks/add",
            data=original
        )

        self.assertEqual(first.status_code, 303)

        data = {**original, **changes}

        response = self.client.post(
            "/mocks/add",
            data=data
        )

        self.assertEqual(response.status_code, 409)

        page = MockFormParser()
        page.feed(response.get_data(as_text=True))

        self.assertIsNotNone(page.duplicate_button)

        self.assertTrue(
            page.duplicate_button.get("value")
        )

        return data, response, page

    def test_duplicate_warning_offers_explicit_confirmation(self):

        data, response, page = self.prepare_duplicate_warning(
            qa_marks="31"
        )

        html = response.get_data(as_text=True)

        self.assertIn("Save as separate sitting", html)
        self.assertIn("115/150", html)

        self.assertNotIn(
            "duplicate_token",
            page.fields
        )

        self.assertNotIn(
            "disabled",
            page.duplicate_button
        )

        self.assertEqual(
            page.fields["qa_marks"].get("value"),
            "31"
        )

        with closing(connect_db(self.db_path)) as conn:

            self.assertEqual(len(list_mocks(conn)), 1)

    def test_duplicate_confirmation_saves_distinct_sitting(self):

        data, _, page = self.prepare_duplicate_warning(
            qa_marks="31"
        )

        data["duplicate_token"] = page.duplicate_button["value"]

        response = self.client.post(
            "/mocks/add",
            data=data
        )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/mocks")

        with closing(connect_db(self.db_path)) as conn:

            mocks = list_mocks(conn)

            self.assertEqual(len(mocks), 2)

            self.assertNotEqual(
                mocks[0]["id"],
                mocks[1]["id"]
            )

            self.assertEqual(mocks[0]["qa_marks"], 30)
            self.assertEqual(mocks[1]["qa_marks"], 31)

            self.assertEqual(len(list_institutes(conn)), 1)

    def test_duplicate_confirmation_rejects_unissued_token(self):

        data = self.mock_post_data(
            duplicate_token="forged-confirmation"
        )

        response = self.client.post(
            "/mocks/add",
            data=data
        )

        self.assertEqual(response.status_code, 409)

        self.assert_no_mock_writes()

    def test_duplicate_confirmation_rejects_changed_form(self):

        data, _, page = self.prepare_duplicate_warning(
            qa_marks="31"
        )

        data["duplicate_token"] = page.duplicate_button["value"]

        data["qa_marks"] = "32"

        response = self.client.post(
            "/mocks/add",
            data=data
        )

        self.assertEqual(response.status_code, 409)

        with closing(connect_db(self.db_path)) as conn:

            self.assertEqual(len(list_mocks(conn)), 1)

    def test_duplicate_confirmation_cannot_be_reused(self):

        data, _, page = self.prepare_duplicate_warning()

        data["duplicate_token"] = page.duplicate_button["value"]

        first = self.client.post(
            "/mocks/add",
            data=data
        )

        self.assertEqual(first.status_code, 303)

        repeated = self.client.post(
            "/mocks/add",
            data=data
        )

        self.assertEqual(repeated.status_code, 409)

        with closing(connect_db(self.db_path)) as conn:

            self.assertEqual(len(list_mocks(conn)), 2)

    def test_duplicate_confirmation_rejects_changed_existing_set(self):
        from database import create_mock

        data, _, page = self.prepare_duplicate_warning()

        pattern = get_active_pattern(
            self.app.extensions["knowledge"]
        )

        maxima = pattern["value"]["questions_and_max_marks"]

        with closing(connect_db(self.db_path)) as conn:

            with conn:

                existing = dict(list_mocks(conn)[0])

                create_mock(
                    conn,
                    existing,
                    section_maxima=maxima,
                    confirm_format=True,
                    allow_duplicate=True
                )

        data["duplicate_token"] = page.duplicate_button["value"]

        response = self.client.post(
            "/mocks/add",
            data=data
        )

        self.assertEqual(response.status_code, 409)

        with closing(connect_db(self.db_path)) as conn:

            self.assertEqual(len(list_mocks(conn)), 2)

    def test_duplicate_confirmation_is_session_specific(self):

        data, _, page = self.prepare_duplicate_warning()

        other_client = self.app.test_client()

        response = other_client.get("/mocks/add")

        other_page = MockFormParser()

        other_page.feed(
            response.get_data(as_text=True)
        )

        data["csrf_token"] = other_page.fields["csrf_token"]["value"]

        data["duplicate_token"] = page.duplicate_button["value"]

        response = other_client.post(
            "/mocks/add",
            data=data
        )

        self.assertEqual(response.status_code, 409)

        with closing(connect_db(self.db_path)) as conn:

            self.assertEqual(len(list_mocks(conn)), 1)

    def test_duplicate_confirmation_rejects_repeated_tokens(self):

        data, _, page = self.prepare_duplicate_warning()

        token = page.duplicate_button["value"]

        data["duplicate_token"] = [token, token]

        response = self.client.post(
            "/mocks/add",
            data=data
        )

        self.assertEqual(response.status_code, 409)

        with closing(connect_db(self.db_path)) as conn:

            self.assertEqual(len(list_mocks(conn)), 1)

    def test_duplicate_confirmation_rejects_removed_duplicate(self):
        from database import delete_mock

        data, _, page = self.prepare_duplicate_warning()

        with closing(connect_db(self.db_path)) as conn:

            with conn:

                mock_id = list_mocks(conn)[0]["id"]

                delete_mock(
                    conn,
                    mock_id,
                    confirm_delete=True
                )

        data["duplicate_token"] = page.duplicate_button["value"]

        response = self.client.post(
            "/mocks/add",
            data=data
        )

        self.assertEqual(response.status_code, 409)

        with closing(connect_db(self.db_path)) as conn:

            self.assertEqual(len(list_mocks(conn)), 0)

    def seed_history_mock(
        self,
        name,
        *,
        test_date="2025-01-01",
        institute="History Institute",
        difficulty="Medium",
        marks=(45, 8, 30, 32),
        notes=""
    ):
        from database import create_mock

        pattern = get_active_pattern(
            self.app.extensions["knowledge"]
        )

        with closing(connect_db(self.db_path)) as conn:

            with conn:

                institute_id = get_or_create_institute(
                    conn,
                    institute
                )

                return create_mock(
                    conn,
                    {
                        "mock_name": name,
                        "institute_id": institute_id,
                        "test_date": test_date,
                        "difficulty": difficulty,
                        "pattern_id": pattern["id"],
                        "lr_marks": marks[0],
                        "ar_marks": marks[1],
                        "qa_marks": marks[2],
                        "varc_marks": marks[3],
                        "notes": notes
                    },
                    section_maxima=(
                        pattern["value"]["questions_and_max_marks"]
                    ),
                    confirm_format=True
                )

    def seed_history_goal(self, targets):
        from database import save_goals

        pattern = get_active_pattern(
            self.app.extensions["knowledge"]
        )

        with closing(connect_db(self.db_path)) as conn:

            with conn:

                return save_goals(
                    conn,
                    {
                        "pattern_id": pattern["id"],
                        "lr_target": targets[0],
                        "ar_target": targets[1],
                        "qa_target": targets[2],
                        "varc_target": targets[3]
                    },
                    section_maxima=(
                        pattern["value"]["questions_and_max_marks"]
                    )
                )

    def parse_mock_history(self):

        response = self.client.get("/mocks")

        self.assertEqual(response.status_code, 200)

        page = HistoryParser()
        page.feed(response.get_data(as_text=True))

        return page

    def test_history_empty_state_has_add_mock_link(self):

        page = self.parse_mock_history()

        self.assertTrue(page.empty)
        self.assertFalse(page.table)

        self.assertEqual(
            page.add_mock_href,
            "/mocks/add"
        )

        self.assertEqual(
            page.summary.get("history-count"),
            "0 results"
        )

        self.assertEqual(
            page.summary.get("history-goal"),
            "General fallback goal: not set"
        )

    def test_history_displays_all_mocks_newest_first(self):

        first = self.seed_history_mock(
            "Later first",
            test_date="2025-01-02",
            difficulty="Hard"
        )

        second = self.seed_history_mock(
            "Backdated zero",
            test_date="2025-01-01",
            institute="Other Institute",
            difficulty="Easy",
            marks=(0, 0, 0, 0)
        )

        third = self.seed_history_mock(
            "Later second",
            test_date="2025-01-02",
            marks=(60, 10, 40, 40)
        )

        page = self.parse_mock_history()

        self.assertTrue(page.table)
        self.assertFalse(page.empty)

        self.assertEqual(page.headers, [
            "Date",
            "Mock test",
            "Institute",
            "Difficulty",
            "Raw total",
            "Applicable goal",
            "Goal gap",
            "Attainment"
        ])

        self.assertEqual(
            page.summary.get("history-count"),
            "3 results"
        )

        self.assertEqual(page.rows, [

            (str(third), [
                "2025-01-02",
                "Later second",
                "History Institute",
                "Medium",
                "150/150",
                "—",
                "—",
                "—"
            ]),

            (str(first), [
                "2025-01-02",
                "Later first",
                "History Institute",
                "Hard",
                "115/150",
                "—",
                "—",
                "—"
            ]),

            (str(second), [
                "2025-01-01",
                "Backdated zero",
                "Other Institute",
                "Easy",
                "0/150",
                "—",
                "—",
                "—"
            ])
        ])

    def test_history_uses_current_goal_and_recalculates_gaps(self):

        self.seed_history_mock("115")

        self.seed_history_mock(
            "130",
            marks=(50, 10, 35, 35)
        )

        self.seed_history_mock(
            "150",
            marks=(60, 10, 40, 40)
        )

        self.seed_history_goal((40, 10, 25, 25))

        page = self.parse_mock_history()

        self.assertEqual(
            page.summary.get("history-goal"),
            "General fallback goal: 100/150"
        )

        self.assertEqual(
            [cells[6] for _, cells in page.rows],
            ["+50", "+30", "+15"]
        )

        with closing(connect_db(self.db_path)) as conn:

            before = [
                dict(row)
                for row in list_mocks(conn)
            ]

        self.seed_history_goal((50, 10, 35, 35))

        page = self.parse_mock_history()

        self.assertEqual(
            page.summary.get("history-goal"),
            "General fallback goal: 130/150"
        )

        self.assertEqual(
            [cells[6] for _, cells in page.rows],
            ["+20", "0", "-15"]
        )

        with closing(connect_db(self.db_path)) as conn:

            after = [
                dict(row)
                for row in list_mocks(conn)
            ]

        self.assertEqual(before, after)

    def test_history_distinguishes_zero_goal_from_unset_goal(self):

        self.seed_history_mock("Positive score")

        self.seed_history_mock(
            "Zero score",
            marks=(0, 0, 0, 0)
        )

        self.seed_history_goal((0, 0, 0, 0))

        page = self.parse_mock_history()

        self.assertEqual(
            page.summary.get("history-goal"),
            "General fallback goal: 0/150"
        )

        self.assertEqual(
            [cells[6] for _, cells in page.rows],
            ["0", "+115"]
        )

    def test_history_escapes_names_and_does_not_modify_database(self):

        name = "Mock <sample> & test"
        institute = "Provider <A> & B"

        mock_id = self.seed_history_mock(
            name,
            institute=institute
        )

        before = self.db_path.read_bytes()

        response = self.client.get("/mocks")

        self.assertEqual(response.status_code, 200)

        html = response.get_data(as_text=True)

        page = HistoryParser()
        page.feed(html)

        self.assertEqual(page.rows, [
            (str(mock_id), [
                "2025-01-01",
                name,
                institute,
                "Medium",
                "115/150",
                "—",
                "—",
                "—"
            ])
        ])

        self.assertNotIn(name, html)
        self.assertNotIn(institute, html)

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_history_handles_database_read_failure(self):

        with patch(
            "app.list_mocks",
            side_effect=sqlite3.OperationalError(
                "synthetic read failure"
            ),
            create=True
        ):
            response = self.client.get("/mocks")

        self.assertEqual(response.status_code, 503)

        html = response.get_data(as_text=True)

        self.assertIn(
            "Unable to load mock history",
            html
        )

        self.assertNotIn(
            "synthetic read failure",
            html
        )

    def seed_filter_history(self):
        a = self.seed_history_mock(
            "Quant Practice",
            institute="Alpha Institute",
            difficulty="Medium"
        )

        b = self.seed_history_mock(
            "Straße Practice",
            institute="Alpha Institute",
            difficulty="Hard",
            marks=(0, 0, 0, 0)
        )

        c = self.seed_history_mock(
            "Quant Practice",
            institute="Beta Institute",
            difficulty="Hard"
        )

        d = self.seed_history_mock(
            "Full Test",
            institute="Beta Institute",
            difficulty="Easy"
        )

        with closing(connect_db(self.db_path)) as conn:
            institutes = {
                row["name"]: str(row["id"])
                for row in list_institutes(conn)
            }

        return [str(a), str(b), str(c), str(d)], institutes


    def parse_history_filters(self, query=None, status=200):

        response = self.client.get(
            "/mocks",
            query_string=query or {}
        )

        self.assertEqual(response.status_code, status)

        page = HistoryFilterParser()
        page.feed(response.get_data(as_text=True))

        return page

    def test_history_filter_controls(self):

        ids, institutes = self.seed_filter_history()
        page = self.parse_history_filters()

        self.assertIsNotNone(page.filter_form)

        self.assertEqual(
            page.filter_form.get("method", "").lower(),
            "get"
        )

        self.assertEqual(
            page.filter_form.get("action"),
            "/mocks"
        )

        self.assertIsNotNone(page.search)
        self.assertEqual(page.search.get("value"), "")

        self.assertEqual(
            page.options["institute"],
            [
                "",
                institutes["Alpha Institute"],
                institutes["Beta Institute"]
            ]
        )

        self.assertEqual(
            page.options["difficulty"],
            ["", "Easy", "Medium", "Hard"]
        )

        self.assertEqual(page.reset_href, "/mocks")

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            ids[::-1]
        )


    def test_history_search_by_mock_name(self):

        ids, _ = self.seed_filter_history()

        page = self.parse_history_filters({
            "q": "  qUaNt  "
        })

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [ids[2], ids[0]]
        )

        self.assertEqual(
            page.summary["history-count"],
            "Showing 2 of 4 results"
        )


    def test_history_search_by_institute_name(self):

        ids, _ = self.seed_filter_history()

        page = self.parse_history_filters({
            "q": "ALPHA"
        })

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [ids[1], ids[0]]
        )


    def test_history_search_unicode_casefold(self):

        ids, _ = self.seed_filter_history()

        page = self.parse_history_filters({
            "q": "STRASSE"
        })

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [ids[1]]
        )


    def test_history_search_is_literal(self):

        self.seed_filter_history()

        marked = self.seed_history_mock(
            "Literal %_ <sample>"
        )

        page = self.parse_history_filters({
            "q": "%_ <sample>"
        })

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [str(marked)]
        )

        self.assertEqual(
            page.search.get("value"),
            "%_ <sample>"
        )


    def test_history_filters_by_institute_id(self):

        ids, institutes = self.seed_filter_history()

        page = self.parse_history_filters({
            "institute": institutes["Beta Institute"]
        })

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [ids[3], ids[2]]
        )


    def test_history_filters_by_difficulty(self):

        ids, _ = self.seed_filter_history()

        for difficulty, expected in (
            ("Easy", [ids[3]]),
            ("Medium", [ids[0]]),
            ("Hard", [ids[2], ids[1]])
        ):

            with self.subTest(difficulty=difficulty):

                page = self.parse_history_filters({
                    "difficulty": difficulty
                })

                self.assertEqual(
                    [row_id for row_id, _ in page.rows],
                    expected
                )


    def test_history_combines_filters_and_preserves_values(self):

        ids, institutes = self.seed_filter_history()

        self.seed_history_goal((50, 10, 35, 35))

        before = self.db_path.read_bytes()

        page = self.parse_history_filters({
            "q": "Practice",
            "institute": institutes["Alpha Institute"],
            "difficulty": "Hard"
        })

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [ids[1]]
        )

        self.assertEqual(
            page.rows[0][1][4:],
            [
                "0/150",
                "130/150 (General fallback)",
                "-130",
                "0.00%"
            ]
        )

        self.assertEqual(
            page.summary["history-count"],
            "Showing 1 of 4 results"
        )

        self.assertEqual(
            page.search.get("value"),
            "Practice"
        )

        self.assertEqual(
            page.selected["institute"],
            institutes["Alpha Institute"]
        )

        self.assertEqual(
            page.selected["difficulty"],
            "Hard"
        )

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )


    def test_history_no_matching_results(self):

        self.seed_filter_history()

        page = self.parse_history_filters({
            "q": "No matching name"
        })

        self.assertTrue(page.no_matches)
        self.assertFalse(page.empty)
        self.assertFalse(page.table)

        self.assertEqual(
            page.summary["history-count"],
            "Showing 0 of 4 results"
        )


    def test_history_rejects_invalid_filter_values(self):

        self.seed_filter_history()

        for query in (
            {"institute": "abc"},
            {"institute": "-1"},
            {"institute": "999999"},
            {"difficulty": "Extreme"},
            [("q", "Quant"), ("q", "Full")],
            [("institute", "1"), ("institute", "2")],
            [("difficulty", "Easy"), ("difficulty", "Hard")]
        ):

            with self.subTest(query=query):

                page = self.parse_history_filters(
                    query,
                    status=400
                )

                self.assertTrue(page.filter_error)
                self.assertIsNotNone(page.filter_form)
                self.assertFalse(page.table)

    def seed_date_history(self):

        ids = {}

        # Intentionally insert out of chronological order.
        for number in (12, 1, 7, 3, 11, 8, 10, 9, 2, 6, 4, 5):

            day = 7 if number == 8 else number

            name = (
                "Full Test 09"
                if number == 9
                else f"Practice {number:02d}"
            )

            ids[number] = str(self.seed_history_mock(
                name,
                test_date=f"2025-01-{day:02d}",
                institute=(
                    "Beta Institute"
                    if number == 10
                    else "Alpha Institute"
                ),
                difficulty="Easy" if number == 11 else "Hard",
                marks=(
                    (0, 0, 0, 0)
                    if number == 8
                    else (45, 8, 30, 32)
                )
            ))

        return ids

    def test_history_date_and_recent_controls(self):

        self.seed_date_history()
        page = self.parse_history_filters()

        for name in ("date_from", "date_to"):
            with self.subTest(name=name):

                self.assertIn(name, page.date_fields)

                self.assertEqual(
                    page.date_fields[name].get("type"),
                    "date"
                )

                self.assertEqual(
                    page.date_fields[name].get("value"),
                    ""
                )

        self.assertEqual(
            page.options.get("recent"),
            ["", "3", "5", "10"]
        )


    def test_history_date_range_is_inclusive(self):

        ids = self.seed_date_history()

        page = self.parse_history_filters({
            "date_from": "2025-01-03",
            "date_to": "2025-01-07"
        })

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [ids[n] for n in (8, 7, 6, 5, 4, 3)]
        )

        self.assertEqual(
            page.summary["history-count"],
            "Showing 6 of 12 results"
        )


    def test_history_date_range_one_sided(self):

        ids = self.seed_date_history()

        for query, expected in (
            ({"date_from": "2025-01-10"}, (12, 11, 10)),
            ({"date_to": "2025-01-02"}, (2, 1))
        ):
            with self.subTest(query=query):

                page = self.parse_history_filters(query)

                self.assertEqual(
                    [row_id for row_id, _ in page.rows],
                    [ids[n] for n in expected]
                )


    def test_history_date_range_same_day(self):

        ids = self.seed_date_history()

        page = self.parse_history_filters({
            "date_from": "2025-01-07",
            "date_to": "2025-01-07"
        })

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [ids[8], ids[7]]
        )


    def test_history_recent_mock_limits(self):

        ids = self.seed_date_history()

        for count in (3, 5, 10):
            with self.subTest(count=count):

                page = self.parse_history_filters({
                    "recent": str(count)
                })

                self.assertEqual(
                    [row_id for row_id, _ in page.rows],
                    [ids[n] for n in range(12, 12 - count, -1)]
                )

                self.assertEqual(
                    page.summary["history-count"],
                    f"Showing {count} of 12 results"
                )


    def test_history_recent_limit_with_fewer_matches(self):

        ids = self.seed_date_history()

        page = self.parse_history_filters({
            "date_from": "2025-01-11",
            "recent": "10"
        })

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [ids[12], ids[11]]
        )

        self.assertEqual(
            page.summary["history-count"],
            "Showing 2 of 12 results"
        )


    def test_history_recent_limit_applies_after_all_filters(self):

        ids = self.seed_date_history()

        with closing(connect_db(self.db_path)) as conn:
            institute_id = next(
                str(row["id"])
                for row in list_institutes(conn)
                if row["name"] == "Alpha Institute"
            )

        self.seed_history_goal((50, 10, 35, 35))

        before = self.db_path.read_bytes()

        page = self.parse_history_filters({
            "q": "Practice",
            "institute": institute_id,
            "difficulty": "Hard",
            "date_from": "2025-01-03",
            "date_to": "2025-01-11",
            "recent": "3"
        })

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [ids[8], ids[7], ids[6]]
        )

        self.assertEqual(
            page.rows[0][1][4:],
            [
                "0/150",
                "130/150 (General fallback)",
                "-130",
                "0.00%"
            ]
        )

        self.assertEqual(
            page.summary["history-count"],
            "Showing 3 of 12 results"
        )

        self.assertEqual(
            page.date_fields["date_from"].get("value"),
            "2025-01-03"
        )

        self.assertEqual(
            page.date_fields["date_to"].get("value"),
            "2025-01-11"
        )

        self.assertEqual(page.selected["recent"], "3")
        self.assertEqual(page.search.get("value"), "Practice")
        self.assertEqual(page.selected["institute"], institute_id)
        self.assertEqual(page.selected["difficulty"], "Hard")

        self.assertEqual(before, self.db_path.read_bytes())


    def test_history_date_range_no_matches(self):

        self.seed_date_history()

        page = self.parse_history_filters({
            "date_from": "2024-01-01",
            "date_to": "2024-12-31"
        })

        self.assertTrue(page.no_matches)
        self.assertFalse(page.empty)
        self.assertFalse(page.table)

        self.assertEqual(
            page.summary["history-count"],
            "Showing 0 of 12 results"
        )


    def test_history_rejects_invalid_date_filters(self):

        self.seed_date_history()

        for query in (
            {"date_from": "2025-02-30"},
            {"date_to": "2025-13-01"},
            {"date_from": "01/01/2025"},
            {"date_from": "20250101"},
            {"date_from": "2025-W01-3"},
            {
                "date_from": "2025-01-10",
                "date_to": "2025-01-02"
            },
            [
                ("date_from", "2025-01-01"),
                ("date_from", "2025-01-02")
            ],
            [
                ("date_to", "2025-01-10"),
                ("date_to", "2025-01-11")
            ]
        ):
            with self.subTest(query=query):

                page = self.parse_history_filters(
                    query,
                    status=400
                )

                self.assertTrue(page.filter_error)
                self.assertIsNotNone(page.filter_form)
                self.assertFalse(page.table)


    def test_history_rejects_invalid_recent_limits(self):

        self.seed_date_history()

        for query in (
            {"recent": "0"},
            {"recent": "-1"},
            {"recent": "4"},
            {"recent": "abc"},
            [("recent", "3"), ("recent", "5")]
        ):
            with self.subTest(query=query):

                page = self.parse_history_filters(
                    query,
                    status=400
                )

                self.assertTrue(page.filter_error)
                self.assertIsNotNone(page.filter_form)
                self.assertFalse(page.table)

    def seed_sort_history(self):

        fixtures = (
            ("Recent low", "2025-01-08", (20, 0, 10, 20)),
            ("Old high", "2025-01-01", (60, 10, 40, 40)),
            ("Recent tied A", "2025-01-07", (45, 8, 30, 32)),
            ("Old tied", "2025-01-06", (45, 8, 30, 32)),
            ("Recent tied B", "2025-01-07", (45, 8, 30, 32)),
            ("Old zero", "2025-01-02", (0, 0, 0, 0))
        )

        return {
            name: str(self.seed_history_mock(
                name,
                test_date=test_date,
                marks=marks,
                difficulty="Hard"
            ))
            for name, test_date, marks in fixtures
        }

    def test_history_sort_controls(self):

        self.seed_sort_history()

        page = self.parse_history_filters()

        self.assertEqual(
            page.options.get("sort"),
            ["newest", "oldest", "highest", "lowest"]
        )

        self.assertEqual(
            page.selected.get("sort"),
            "newest"
        )


    def test_history_sort_date_orders(self):

        ids = self.seed_sort_history()

        newest = [
            ids[name] for name in (
                "Recent low",
                "Recent tied B",
                "Recent tied A",
                "Old tied",
                "Old zero",
                "Old high"
            )
        ]

        for sort, expected in (
            ("newest", newest),
            ("oldest", newest[::-1])
        ):
            with self.subTest(sort=sort):

                page = self.parse_history_filters({
                    "sort": sort
                })

                self.assertEqual(
                    [row_id for row_id, _ in page.rows],
                    expected
                )

                self.assertEqual(
                    page.selected.get("sort"),
                    sort
                )


    def test_history_sort_highest_score(self):

        ids = self.seed_sort_history()

        page = self.parse_history_filters({
            "sort": "highest"
        })

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [ids[name] for name in (
                "Old high",
                "Recent tied B",
                "Recent tied A",
                "Old tied",
                "Recent low",
                "Old zero"
            )]
        )


    def test_history_sort_lowest_score(self):

        ids = self.seed_sort_history()

        page = self.parse_history_filters({
            "sort": "lowest"
        })

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [ids[name] for name in (
                "Old zero",
                "Recent low",
                "Recent tied B",
                "Recent tied A",
                "Old tied",
                "Old high"
            )]
        )


    def test_history_sort_after_recent_selection(self):

        ids = self.seed_sort_history()

        for sort, names in (
            (
                "highest",
                ("Recent tied B", "Recent tied A", "Recent low")
            ),
            (
                "lowest",
                ("Recent low", "Recent tied B", "Recent tied A")
            )
        ):
            with self.subTest(sort=sort):

                page = self.parse_history_filters({
                    "recent": "3",
                    "sort": sort
                })

                self.assertEqual(
                    [row_id for row_id, _ in page.rows],
                    [ids[name] for name in names]
                )

                self.assertEqual(
                    page.selected.get("sort"),
                    sort
                )

                self.assertEqual(
                    page.summary["history-count"],
                    "Showing 3 of 6 results"
                )


    def test_history_sort_combined_filters(self):

        ids = self.seed_sort_history()

        page = self.parse_history_filters({
            "q": "tied",
            "difficulty": "Hard",
            "date_from": "2025-01-06",
            "date_to": "2025-01-07",
            "recent": "3",
            "sort": "oldest"
        })

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [ids[name] for name in (
                "Old tied",
                "Recent tied A",
                "Recent tied B"
            )]
        )

        self.assertEqual(
            page.selected.get("sort"),
            "oldest"
        )

        self.assertEqual(
            page.search.get("value"),
            "tied"
        )

        self.assertEqual(page.selected["difficulty"], "Hard")
        self.assertEqual(page.selected["recent"], "3")

        self.assertEqual(
            page.summary["history-count"],
            "Showing 3 of 6 results"
        )


    def test_history_sort_preserves_goals_count_and_database(self):

        ids = self.seed_sort_history()

        self.seed_history_goal((50, 10, 35, 35))

        before = self.db_path.read_bytes()

        page = self.parse_history_filters({
            "sort": "highest"
        })

        self.assertEqual(
            page.summary["history-count"],
            "6 results"
        )

        self.assertEqual(
            page.summary["history-goal"],
            "General fallback goal: 130/150"
        )

        self.assertEqual(
            page.rows[0],
            (ids["Old high"], [
                "2025-01-01",
                "Old high",
                "History Institute",
                "Hard",
                "150/150",
                "130/150 (General fallback)",
                "+20",
                "115.38%"
            ])
        )

        self.assertEqual(
            page.rows[-1][1][4:],
            [
                "0/150",
                "130/150 (General fallback)",
                "-130",
                "0.00%"
            ]
        )


    def test_history_rejects_invalid_sort_values(self):

        self.seed_sort_history()

        for query in (
            {"sort": "score"},
            {"sort": "descending"},
            [
                ("sort", "newest"),
                ("sort", "oldest")
            ]
        ):
            with self.subTest(query=query):

                page = self.parse_history_filters(
                    query,
                    status=400
                )

                self.assertTrue(page.filter_error)
                self.assertIsNotNone(page.filter_form)
                self.assertFalse(page.table)

    def seed_history_theme_query(self):

        self.seed_date_history()

        with closing(connect_db(self.db_path)) as conn:
            institute_id = next(
                str(row["id"])
                for row in list_institutes(conn)
                if row["name"] == "Alpha Institute"
            )

        return {
            "q": "Practice",
            "institute": institute_id,
            "difficulty": "Hard",
            "date_from": "2025-01-03",
            "date_to": "2025-01-11",
            "recent": "3",
            "sort": "highest"
        }

    def test_history_theme_form_carries_only_known_parameters(self):

        query = self.seed_history_theme_query()

        page = self.parse_settings_ui(
            "/mocks?" + urlencode({
                **query,
                "utm_source": "test",
                "_external": "1"
            })
        )

        self.assertEqual(
            page.return_destinations,
            ["mock_history"]
        )

        self.assertEqual(
            page.return_query,
            {
                f"return_{name}": [value]
                for name, value in query.items()
            }
        )


    def test_history_theme_changes_preserve_filters_and_sort(self):

        query = self.seed_history_theme_query()
        history_url = "/mocks?" + urlencode(query)

        original = self.parse_history_filters(query)
        before = self.db_path.read_bytes()

        for theme_id in (
            "dark",
            "high-contrast-light",
            "high-contrast-dark",
            "light"
        ):
            with self.subTest(theme=theme_id):

                page = self.parse_settings_ui(history_url)

                response = self.client.post(
                    "/settings",
                    data={
                        "csrf_token": page.csrf_token,
                        "theme": theme_id,
                        "return_to": page.return_destinations[0],
                        **{
                            name: values[0]
                            for name, values in page.return_query.items()
                        }
                    }
                )

                self.assertEqual(response.status_code, 303)

                destination = urlsplit(
                    response.headers["Location"]
                )

                self.assertEqual(destination.scheme, "")
                self.assertEqual(destination.netloc, "")
                self.assertEqual(destination.path, "/mocks")

                self.assertEqual(
                    parse_qs(
                        destination.query,
                        keep_blank_values=True
                    ),
                    {
                        name: [value]
                        for name, value in query.items()
                    }
                )

                history_url = response.headers["Location"]

                updated = self.parse_settings_ui(history_url)

                self.assertEqual(
                    updated.theme_id,
                    theme_id
                )

                current = self.parse_history_filters(query)

                self.assertEqual(current.rows, original.rows)
                self.assertEqual(current.summary, original.summary)

                self.assertEqual(
                    self.app.extensions["theme_manager"]
                    .get_active_theme()["id"],
                    theme_id
                )

                self.assertEqual(
                    before,
                    self.db_path.read_bytes()
                )


    def test_history_theme_query_preserves_literal_search_and_empty_values(self):

        search = "Straße <sample> & # ? % //example.invalid"

        self.seed_history_mock(search)

        query = {
            "q": search,
            "institute": "",
            "difficulty": "",
            "date_from": "",
            "date_to": "",
            "recent": "",
            "sort": "newest"
        }

        page = self.parse_settings_ui(
            "/mocks?" + urlencode(query)
        )

        response = self.client.post(
            "/settings",
            data={
                "csrf_token": page.csrf_token,
                "theme": "dark",
                "return_to": "mock_history",
                **{
                    name: values[0]
                    for name, values in page.return_query.items()
                }
            }
        )

        self.assertEqual(response.status_code, 303)

        location = urlsplit(
            response.headers["Location"]
        )

        self.assertEqual(location.scheme, "")
        self.assertEqual(location.netloc, "")
        self.assertEqual(location.path, "/mocks")
        self.assertEqual(location.fragment, "")

        self.assertEqual(
            parse_qs(
                location.query,
                keep_blank_values=True
            ),
            {
                name: [value]
                for name, value in query.items()
            }
        )


    def test_other_pages_do_not_carry_history_query(self):

        for path in (
            "/",
            "/mocks/add",
            "/analytics",
            "/goals",
            "/settings"
        ):
            with self.subTest(path=path):

                page = self.parse_settings_ui(
                    path + "?q=Practice&sort=oldest"
                )

                self.assertEqual(
                    page.return_query,
                    {}
                )


    def test_history_theme_without_query_keeps_clean_url(self):

        response = self.post_theme({
            "theme": "dark",
            "return_to": "mock_history"
        })

        self.assertEqual(response.status_code, 303)

        self.assertEqual(
            response.headers["Location"],
            "/mocks"
        )


    def test_theme_rejects_forged_return_query_fields(self):

        response = self.post_theme({
            "theme": "light"
        })

        self.assertEqual(response.status_code, 303)

        before = self.settings_path.read_bytes()

        for data in (
            {
                "return_to": "mock_history",
                "return__external": "1"
            },
            {
                "return_to": "mock_history",
                "return__scheme": "https"
            },
            {
                "return_to": "mock_history",
                "return_url": "//example.invalid"
            },
            {
                "return_to": "mock_history",
                "return_q": ["first", "second"]
            },
            {
                "return_to": "mock_history",
                "return_sort": ["highest", "lowest"]
            },
            {
                "return_to": "dashboard",
                "return_q": "Practice"
            },
            {
                "return_q": "Practice"
            }
        ):
            with self.subTest(data=data):

                response = self.post_theme({
                    "theme": "dark",
                    **data
                })

                self.assertEqual(
                    response.status_code,
                    400
                )

                self.assertIn(
                    "Invalid return query.",
                    response.get_data(as_text=True)
                )

                self.assertEqual(
                    before,
                    self.settings_path.read_bytes()
                )

    def parse_mock_detail(self, mock_id, status=200):

        response = self.client.get(f"/mocks/{mock_id}")

        self.assertEqual(response.status_code, status)

        page = MockDetailParser()
        page.feed(response.get_data(as_text=True))

        return page


    def test_history_mock_names_link_to_details(self):

        first = self.seed_history_mock("First")
        second = self.seed_history_mock("Second")

        response = self.client.get("/mocks")

        page = MockDetailParser()
        page.feed(response.get_data(as_text=True))

        self.assertEqual(
            page.view_links,
            {
                str(first): f"/mocks/{first}",
                str(second): f"/mocks/{second}"
            }
        )


    def test_mock_detail_displays_saved_values(self):

        mock_id = self.seed_history_mock(
            "Detail example",
            difficulty="Hard",
            marks=(45, 8, 31, 32),
            notes="First line.\nSecond line."
        )

        with closing(connect_db(self.db_path)) as conn:
            record = dict(get_mock(conn, mock_id))

        page = self.parse_mock_detail(mock_id)

        expected = {
            "detail-name": "Detail example",
            "detail-institute": "History Institute",
            "detail-date": "2025-01-01",
            "detail-difficulty": "Hard",
            "detail-pattern": "2027",
            "detail-total": "116/150",
            "detail-percent": "77.33%",
            "detail-target": "Not set",
            "detail-gap": "—",
            "detail-notes": "First line.\nSecond line.",
            "detail-created": record["created_at"],
            "detail-updated": record["updated_at"]
        }

        for field, value in expected.items():
            with self.subTest(field=field):
                self.assertEqual(page.values.get(field), value)

        for section, score, maximum in (
            ("lr", 45, 60),
            ("ar", 8, 10),
            ("qa", 31, 40),
            ("varc", 32, 40)
        ):
            with self.subTest(section=section):

                self.assertEqual(
                    page.values[f"detail-{section}-score"],
                    f"{score}/{maximum}"
                )

                self.assertEqual(
                    page.progress[f"detail-{section}-progress"],
                    (str(score), str(maximum))
                )

                self.assertEqual(
                    page.values[f"detail-{section}-target"],
                    "—"
                )

                self.assertEqual(
                    page.values[f"detail-{section}-gap"],
                    "—"
                )

        self.assertEqual(page.back_href, "/mocks")


    def test_mock_detail_uses_latest_goals_and_zero_targets(self):

        mock_id = self.seed_history_mock(
            "Goal comparison",
            marks=(45, 8, 31, 32)
        )

        self.seed_history_goal((50, 0, 30, 40))

        page = self.parse_mock_detail(mock_id)

        self.assertEqual(page.values["detail-target"], "120/150")
        self.assertEqual(page.values["detail-gap"], "-4")

        for section, target, gap in (
            ("lr", "50", "-5"),
            ("ar", "0", "+8"),
            ("qa", "30", "+1"),
            ("varc", "40", "-8")
        ):
            self.assertEqual(
                page.values[f"detail-{section}-target"],
                target
            )

            self.assertEqual(
                page.values[f"detail-{section}-gap"],
                gap
            )

        self.seed_history_goal((0, 0, 0, 0))

        page = self.parse_mock_detail(mock_id)

        self.assertEqual(page.values["detail-target"], "0/150")
        self.assertEqual(page.values["detail-gap"], "+116")
        self.assertEqual(page.values["detail-ar-target"], "0")


    def test_mock_detail_zero_and_maximum_scores(self):

        for name, marks, total, percent in (
            ("Zero result", (0, 0, 0, 0), "0/150", "0.00%"),
            ("Full result", (60, 10, 40, 40), "150/150", "100.00%")
        ):
            with self.subTest(name=name):

                mock_id = self.seed_history_mock(
                    name,
                    marks=marks
                )

                page = self.parse_mock_detail(mock_id)

                self.assertEqual(
                    page.values["detail-total"],
                    total
                )

                self.assertEqual(
                    page.values["detail-percent"],
                    percent
                )

                self.assertEqual(
                    page.values["detail-notes"],
                    "No notes available."
                )


    def test_mock_detail_missing_and_out_of_range_ids(self):

        for mock_id in (0, 999999, 9223372036854775808):
            with self.subTest(mock_id=mock_id):

                response = self.client.get(f"/mocks/{mock_id}")

                self.assertEqual(response.status_code, 404)

                self.assertIn(
                    "Mock result not found.",
                    response.get_data(as_text=True)
                )


    def test_mock_detail_escapes_text_and_is_read_only(self):

        name = "Mock <sample> & test"
        institute = "Provider <A> & B"
        notes = "<script>alert('sample')</script>\nSecond line"

        mock_id = self.seed_history_mock(
            name,
            institute=institute,
            notes=notes
        )

        before = self.db_path.read_bytes()

        response = self.client.get(f"/mocks/{mock_id}")

        self.assertEqual(response.status_code, 200)

        html = response.get_data(as_text=True)

        page = MockDetailParser()
        page.feed(html)

        self.assertEqual(page.values["detail-name"], name)
        self.assertEqual(page.values["detail-institute"], institute)
        self.assertEqual(page.values["detail-notes"], notes)

        self.assertNotIn(name, html)
        self.assertNotIn(institute, html)
        self.assertNotIn("<script>alert('sample')</script>", html)

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )


    def test_mock_detail_handles_read_failure(self):

        mock_id = self.seed_history_mock("Detail")

        with patch(
            "app.get_mock",
            side_effect=sqlite3.OperationalError(
                "synthetic read failure"
            )
        ):
            response = self.client.get(f"/mocks/{mock_id}")

        self.assertEqual(response.status_code, 503)

        html = response.get_data(as_text=True)

        self.assertIn("Unable to load mock details.", html)
        self.assertNotIn("synthetic read failure", html)


    def test_mock_detail_theme_change_returns_to_same_record(self):

        mock_id = self.seed_history_mock("Detail theme")
        path = f"/mocks/{mock_id}"

        page = self.parse_settings_ui(path)

        self.assertIn(("/mocks", "page"), page.nav_links)

        self.assertEqual(
            page.return_destinations,
            ["mock_detail"]
        )

        self.assertEqual(
            page.return_query,
            {"return_mock_id": [str(mock_id)]}
        )

        response = self.client.post(
            "/settings",
            data={
                "csrf_token": page.csrf_token,
                "theme": "dark",
                "return_to": "mock_detail",
                "return_mock_id": str(mock_id)
            }
        )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], path)

        updated = self.parse_settings_ui(path)

        self.assertEqual(updated.theme_id, "dark")


    def test_theme_rejects_invalid_detail_return_ids(self):

        response = self.post_theme({"theme": "light"})

        self.assertEqual(response.status_code, 303)

        before = self.settings_path.read_bytes()

        for data in (
            {"return_to": "mock_detail"},
            {
                "return_to": "mock_detail",
                "return_mock_id": "abc"
            },
            {
                "return_to": "mock_detail",
                "return_mock_id": "0"
            },
            {
                "return_to": "mock_detail",
                "return_mock_id": "9223372036854775808"
            },
            {
                "return_to": "mock_detail",
                "return_mock_id": ["1", "2"]
            },
            {
                "return_to": "mock_history",
                "return_mock_id": "1"
            },
            {
                "return_to": "mock_detail",
                "return_mock_id": "1",
                "return_q": "Practice"
            }
        ):
            with self.subTest(data=data):

                response = self.post_theme({
                    "theme": "dark",
                    **data
                })

                self.assertEqual(response.status_code, 400)

                self.assertEqual(
                    before,
                    self.settings_path.read_bytes()
                )

    def parse_edit_form(self, mock_id):

        response = self.client.get(
            f"/mocks/{mock_id}/edit"
        )

        self.assertEqual(response.status_code, 200)

        page = EditFormParser()
        page.feed(response.get_data(as_text=True))

        return page


    def test_mock_detail_has_edit_link(self):

        mock_id = self.seed_history_mock("Editable mock")

        response = self.client.get(f"/mocks/{mock_id}")

        page = EditFormParser()
        page.feed(response.get_data(as_text=True))

        self.assertEqual(
            page.edit_href,
            f"/mocks/{mock_id}/edit"
        )


    def test_edit_mock_form_prefills_saved_record(self):

        name = "Editable <sample> & mock"
        institute = "Provider <A> & B"
        notes = "Saved notes.\nSecond line."

        mock_id = self.seed_history_mock(
            name,
            institute=institute,
            test_date="2025-01-03",
            difficulty="Hard",
            marks=(45, 8, 31, 32),
            notes=notes
        )

        before = self.db_path.read_bytes()

        page = self.parse_edit_form(mock_id)

        self.assertIsNotNone(page.form)

        self.assertEqual(
            page.form.get("action"),
            f"/mocks/{mock_id}/edit"
        )

        self.assertEqual(
            page.form.get("method", "").lower(),
            "post"
        )

        for field, expected in (
            ("mock_name", name),
            ("institute_name", institute),
            ("test_date", "2025-01-03"),
            ("lr_marks", "45"),
            ("ar_marks", "8"),
            ("qa_marks", "31"),
            ("varc_marks", "32")
        ):
            with self.subTest(field=field):

                self.assertEqual(
                    page.inputs[field].get("value"),
                    expected
                )

        self.assertEqual(page.difficulty, "Hard")
        self.assertEqual(page.notes, notes)

        self.assertIn(
            "checked",
            page.inputs["confirm_format"]
        )

        self.assertTrue(
            page.inputs["csrf_token"].get("value")
        )

        self.assertIsNotNone(page.save_button)
        self.assertNotIn("disabled", page.save_button)

        self.assertEqual(
            page.cancel_href,
            f"/mocks/{mock_id}"
        )

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )


    def test_edit_mock_form_preserves_zero_marks(self):

        mock_id = self.seed_history_mock(
            "Zero mock",
            marks=(0, 0, 0, 0),
            difficulty="Easy"
        )

        page = self.parse_edit_form(mock_id)

        for field in (
            "lr_marks",
            "ar_marks",
            "qa_marks",
            "varc_marks"
        ):
            self.assertEqual(
                page.inputs[field].get("value"),
                "0"
            )

        self.assertEqual(page.difficulty, "Easy")
        self.assertEqual(page.notes, "")


    def test_edit_mock_missing_and_out_of_range_ids(self):

        for mock_id in (0, 999999, 9223372036854775808):
            with self.subTest(mock_id=mock_id):

                response = self.client.get(
                    f"/mocks/{mock_id}/edit"
                )

                self.assertEqual(response.status_code, 404)

                self.assertIn(
                    "Mock result not found.",
                    response.get_data(as_text=True)
                )


    def test_edit_form_handles_read_failure(self):

        mock_id = self.seed_history_mock("Editable mock")

        with patch(
            "app.get_mock",
            side_effect=sqlite3.OperationalError(
                "synthetic read failure"
            )
        ):
            response = self.client.get(
                f"/mocks/{mock_id}/edit"
            )

        self.assertEqual(response.status_code, 503)

        html = response.get_data(as_text=True)

        self.assertIn(
            "Unable to load mock for editing.",
            html
        )

        self.assertNotIn(
            "synthetic read failure",
            html
        )

    def test_edit_mock_theme_switch_returns_to_same_form(self):

        mock_id = self.seed_history_mock("Theme edit")
        path = f"/mocks/{mock_id}/edit"

        page = self.parse_settings_ui(path)

        self.assertIn(
            ("/mocks", "page"),
            page.nav_links
        )

        self.assertEqual(
            page.return_destinations,
            ["edit_mock"]
        )

        self.assertEqual(
            page.return_query,
            {"return_mock_id": [str(mock_id)]}
        )

        response = self.client.post(
            "/settings",
            data={
                "csrf_token": page.csrf_token,
                "theme": "dark",
                "return_to": "edit_mock",
                "return_mock_id": str(mock_id)
            }
        )

        self.assertEqual(response.status_code, 303)

        self.assertEqual(
            response.headers["Location"],
            path
        )

        updated = self.parse_settings_ui(path)

        self.assertEqual(
            updated.theme_id,
            "dark"
        )

        form = self.parse_edit_form(mock_id)

        self.assertEqual(
            form.inputs["mock_name"].get("value"),
            "Theme edit"
        )


    def test_theme_rejects_invalid_edit_return_ids(self):

        response = self.post_theme({"theme": "light"})

        self.assertEqual(response.status_code, 303)

        before = self.settings_path.read_bytes()

        for data in (
            {"return_to": "edit_mock"},
            {
                "return_to": "edit_mock",
                "return_mock_id": "abc"
            },
            {
                "return_to": "edit_mock",
                "return_mock_id": "0"
            },
            {
                "return_to": "edit_mock",
                "return_mock_id": "9223372036854775808"
            },
            {
                "return_to": "edit_mock",
                "return_mock_id": ["1", "2"]
            },
            {
                "return_to": "edit_mock",
                "return_mock_id": "1",
                "return_q": "Practice"
            }
        ):
            with self.subTest(data=data):

                response = self.post_theme({
                    "theme": "dark",
                    **data
                })

                self.assertEqual(response.status_code, 400)

                self.assertEqual(
                    before,
                    self.settings_path.read_bytes()
                )

    def edit_post_data(self, mock_id, **changes):

        page = self.parse_edit_form(mock_id)

        data = {
            name: attrs.get("value", "")
            for name, attrs in page.inputs.items()
        }

        data["difficulty"] = page.difficulty
        data["notes"] = page.notes

        data.update(changes)

        return data

    def test_edit_save_updates_existing_record(self):

        mock_id = self.seed_history_mock(
            "Original mock",
            test_date="2025-01-03",
            notes="Before"
        )

        other_id = self.seed_history_mock(
            "Other mock",
            test_date="2025-01-02"
        )

        self.seed_history_goal((50, 10, 35, 35))

        with closing(connect_db(self.db_path)) as conn:
            original = dict(get_mock(conn, mock_id))
            other = dict(get_mock(conn, other_id))
            goals_before = [
                dict(row)
                for row in conn.execute("SELECT * FROM goals")
            ]

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=self.edit_post_data(
                mock_id,
                mock_name="Updated mock",
                institute_name="HISTORY INSTITUTE",
                test_date="2025-01-01",
                difficulty="Hard",
                qa_marks="31",
                notes="Updated notes."
            )
        )

        self.assertEqual(response.status_code, 303)

        self.assertEqual(
            response.headers["Location"],
            f"/mocks/{mock_id}"
        )

        with closing(connect_db(self.db_path)) as conn:
            updated = dict(get_mock(conn, mock_id))

            self.assertEqual(updated["id"], mock_id)
            self.assertEqual(updated["mock_name"], "Updated mock")
            self.assertEqual(
                updated["institute_id"],
                original["institute_id"]
            )
            self.assertEqual(updated["test_date"], "2025-01-01")
            self.assertEqual(updated["difficulty"], "Hard")
            self.assertEqual(updated["qa_marks"], 31)
            self.assertEqual(updated["notes"], "Updated notes.")
            self.assertEqual(
                updated["created_at"],
                original["created_at"]
            )
            self.assertNotEqual(
                updated["updated_at"],
                original["updated_at"]
            )

            self.assertEqual(
                [row["id"] for row in list_mocks(conn)],
                [mock_id, other_id]
            )

            self.assertEqual(
                dict(get_mock(conn, other_id)),
                other
            )

            self.assertEqual(len(list_institutes(conn)), 1)

            self.assertEqual(
                [dict(row) for row in conn.execute("SELECT * FROM goals")],
                goals_before
            )

        detail = self.parse_mock_detail(mock_id)

        self.assertEqual(detail.values["detail-total"], "116/150")
        self.assertEqual(detail.values["detail-gap"], "-14")

    def test_edit_rejects_invalid_csrf(self):

        mock_id = self.seed_history_mock("Original mock")
        before = self.db_path.read_bytes()

        for token in ("", "invalid", ["first", "second"]):
            with self.subTest(token=token):

                data = self.edit_post_data(
                    mock_id,
                    mock_name="Changed mock",
                    institute_name="New provider"
                )

                data["csrf_token"] = token

                response = self.client.post(
                    f"/mocks/{mock_id}/edit",
                    data=data
                )

                self.assertEqual(response.status_code, 403)
                self.assertEqual(before, self.db_path.read_bytes())

    def test_edit_rejects_invalid_fields_and_marks(self):

        mock_id = self.seed_history_mock("Original mock")
        before = self.db_path.read_bytes()

        for changes in (
            {"lr_marks": "61"},
            {"ar_marks": "-1"},
            {"qa_marks": "2.5"},
            {"varc_marks": ""},
            {"test_date": "2025-02-30"},
            {"difficulty": "Extreme"},
            {"confirm_format": "0"},
            {"mock_name": ""}
        ):
            with self.subTest(changes=changes):

                data = self.edit_post_data(
                    mock_id,
                    institute_name="New provider",
                    notes="Unsaved notes",
                    **changes
                )

                response = self.client.post(
                    f"/mocks/{mock_id}/edit",
                    data=data
                )

                self.assertEqual(response.status_code, 400)

                page = EditFormParser()
                page.feed(response.get_data(as_text=True))

                self.assertEqual(page.notes, "Unsaved notes")
                self.assertNotIn("disabled", page.save_button)

                self.assertEqual(before, self.db_path.read_bytes())

    def test_edit_rejects_missing_and_repeated_fields(self):

        mock_id = self.seed_history_mock("Original mock")
        before = self.db_path.read_bytes()

        for field, repeated in (
            ("mock_name", None),
            ("qa_marks", ["30", "31"]),
            ("notes", ["First", "Second"])
        ):
            with self.subTest(field=field):

                data = self.edit_post_data(mock_id)

                if repeated is None:
                    data.pop(field)
                else:
                    data[field] = repeated

                response = self.client.post(
                    f"/mocks/{mock_id}/edit",
                    data=data
                )

                self.assertEqual(response.status_code, 400)
                self.assertEqual(before, self.db_path.read_bytes())

    def test_edit_updates_institute_and_reuses_normalized_name(self):

        mock_id = self.seed_history_mock("Original mock")

        for name in ("New Provider", "  NEW PROVIDER  "):
            with self.subTest(name=name):

                response = self.client.post(
                    f"/mocks/{mock_id}/edit",
                    data=self.edit_post_data(
                        mock_id,
                        institute_name=name
                    )
                )

                self.assertEqual(response.status_code, 303)

                with closing(connect_db(self.db_path)) as conn:
                    record = get_mock(conn, mock_id)

                    self.assertEqual(
                        record["institute_name"],
                        "New Provider"
                    )

                    self.assertEqual(len(list_institutes(conn)), 2)
                    self.assertEqual(len(list_mocks(conn)), 1)

    def test_edit_duplicate_change_blocked(self):

        mock_id = self.seed_history_mock("Original mock")
        self.seed_history_mock("Existing mock")

        before = self.db_path.read_bytes()

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=self.edit_post_data(
                mock_id,
                mock_name="Existing mock",
                qa_marks="31"
            )
        )

        self.assertEqual(response.status_code, 409)

        self.assertIn(
            "A probable duplicate mock exists. No changes were saved.",
            response.get_data(as_text=True)
        )

        self.assertEqual(before, self.db_path.read_bytes())

    def test_edit_rejects_unissued_duplicate_token(self):

        mock_id = self.seed_history_mock("Original mock")
        before = self.db_path.read_bytes()

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=self.edit_post_data(
                mock_id,
                qa_marks="31",
                duplicate_token="unissued"
            )
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(before, self.db_path.read_bytes())

    def test_edit_post_missing_record(self):

        existing = self.seed_history_mock("Existing mock")
        before = self.db_path.read_bytes()

        data = self.edit_post_data(
            existing,
            institute_name="New provider"
        )

        for mock_id in (0, 999999, 9223372036854775808):
            with self.subTest(mock_id=mock_id):

                response = self.client.post(
                    f"/mocks/{mock_id}/edit",
                    data=data
                )

                self.assertEqual(response.status_code, 404)
                self.assertEqual(before, self.db_path.read_bytes())

    def test_edit_write_failure_rolls_back(self):

        from database import update_mock as real_update_mock

        mock_id = self.seed_history_mock("Original mock")
        before = self.db_path.read_bytes()

        def update_then_fail(*args, **kwargs):

            real_update_mock(*args, **kwargs)

            raise sqlite3.OperationalError(
                "synthetic write failure"
            )

        with patch(
            "app.update_mock",
            side_effect=update_then_fail,
            create=True
        ):
            response = self.client.post(
                f"/mocks/{mock_id}/edit",
                data=self.edit_post_data(
                    mock_id,
                    institute_name="New provider",
                    qa_marks="31"
                )
            )

        self.assertEqual(response.status_code, 503)

        html = response.get_data(as_text=True)

        self.assertIn("Unable to save mock changes.", html)
        self.assertNotIn("synthetic write failure", html)

        self.assertEqual(before, self.db_path.read_bytes())

    def test_edit_post_record_removed_before_update(self):

        mock_id = self.seed_history_mock("Original mock")
        before = self.db_path.read_bytes()

        with patch(
            "app.update_mock",
            side_effect=LookupError("Mock test does not exist."),
            create=True
        ):
            response = self.client.post(
                f"/mocks/{mock_id}/edit",
                data=self.edit_post_data(
                    mock_id,
                    institute_name="New provider"
                )
            )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(before, self.db_path.read_bytes())

    def test_edit_accepts_zero_and_maximum_scores(self):

        mock_id = self.seed_history_mock("Original mock")

        for marks, total in (
            ((0, 0, 0, 0), "0/150"),
            ((60, 10, 40, 40), "150/150")
        ):
            with self.subTest(marks=marks):

                changes = dict(zip(
                    (
                        "lr_marks",
                        "ar_marks",
                        "qa_marks",
                        "varc_marks"
                    ),
                    map(str, marks)
                ))

                response = self.client.post(
                    f"/mocks/{mock_id}/edit",
                    data=self.edit_post_data(mock_id, **changes)
                )

                self.assertEqual(response.status_code, 303)

                page = self.parse_mock_detail(mock_id)

                self.assertEqual(
                    page.values["detail-total"],
                    total
                )

                with closing(connect_db(self.db_path)) as conn:
                    self.assertEqual(len(list_mocks(conn)), 1)

    def prepare_edit_duplicate_warning(self):

        mock_id = self.seed_history_mock("Original mock")
        matching_id = self.seed_history_mock("Existing mock")

        before = self.db_path.read_bytes()

        data = self.edit_post_data(
            mock_id,
            mock_name="Existing mock",
            qa_marks="31"
        )

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=data
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(before, self.db_path.read_bytes())

        page = EditFormParser()
        page.feed(response.get_data(as_text=True))

        self.assertIsNotNone(page.duplicate_button)

        data["duplicate_token"] = page.duplicate_button["value"]

        return mock_id, matching_id, data, response, page


    def test_edit_duplicate_warning_offers_confirmation(self):

        mock_id, _, data, response, page = (
            self.prepare_edit_duplicate_warning()
        )

        html = response.get_data(as_text=True)

        self.assertIn("Matching mock results", html)
        self.assertIn("115/150", html)
        self.assertIn("Confirm duplicate edit", html)
        self.assertNotIn("Save as separate sitting", html)

        self.assertEqual(
            page.inputs["mock_name"]["value"],
            "Existing mock"
        )

        self.assertEqual(
            page.inputs["qa_marks"]["value"],
            "31"
        )

        self.assertEqual(
            page.form["action"],
            f"/mocks/{mock_id}/edit"
        )

        self.assertTrue(data["duplicate_token"])


    def test_edit_duplicate_confirmation_updates_existing_record(self):

        mock_id, matching_id, data, _, _ = (
            self.prepare_edit_duplicate_warning()
        )

        with closing(connect_db(self.db_path)) as conn:
            original = dict(get_mock(conn, mock_id))
            matching = dict(get_mock(conn, matching_id))

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=data
        )

        self.assertEqual(response.status_code, 303)

        self.assertEqual(
            response.headers["Location"],
            f"/mocks/{mock_id}"
        )

        with closing(connect_db(self.db_path)) as conn:

            updated = dict(get_mock(conn, mock_id))

            self.assertEqual(
                updated["mock_name"],
                "Existing mock"
            )

            self.assertEqual(updated["qa_marks"], 31)

            self.assertEqual(
                updated["created_at"],
                original["created_at"]
            )

            self.assertNotEqual(
                updated["updated_at"],
                original["updated_at"]
            )

            self.assertEqual(
                dict(get_mock(conn, matching_id)),
                matching
            )

            self.assertEqual(len(list_mocks(conn)), 2)
            self.assertEqual(len(list_institutes(conn)), 1)


    def test_edit_duplicate_confirmation_cannot_be_reused(self):

        mock_id, _, data, _, _ = (
            self.prepare_edit_duplicate_warning()
        )

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=data
        )

        self.assertEqual(response.status_code, 303)

        before = self.db_path.read_bytes()

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=data
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(before, self.db_path.read_bytes())


    def test_edit_duplicate_confirmation_rejects_changed_submission(self):

        mock_id, _, data, _, _ = (
            self.prepare_edit_duplicate_warning()
        )

        before = self.db_path.read_bytes()

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data={**data, "qa_marks": "32"}
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(before, self.db_path.read_bytes())

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=data
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(before, self.db_path.read_bytes())


    def test_edit_duplicate_confirmation_rejects_changed_matching_record(self):

        mock_id, matching_id, data, _, _ = (
            self.prepare_edit_duplicate_warning()
        )

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                conn.execute(
                    "UPDATE mock_tests SET qa_marks = ? WHERE id = ?",
                    (32, matching_id)
                )

        before = self.db_path.read_bytes()

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=data
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(before, self.db_path.read_bytes())


    def test_edit_duplicate_confirmation_rejects_changed_target(self):

        mock_id, _, data, _, _ = (
            self.prepare_edit_duplicate_warning()
        )

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                conn.execute(
                    "UPDATE mock_tests SET notes = ? WHERE id = ?",
                    ("Changed since warning", mock_id)
                )

        before = self.db_path.read_bytes()

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=data
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(before, self.db_path.read_bytes())


    def test_edit_duplicate_confirmation_rejects_removed_match(self):

        mock_id, matching_id, data, _, _ = (
            self.prepare_edit_duplicate_warning()
        )

        with closing(connect_db(self.db_path)) as conn:
            with conn:
                conn.execute(
                    "DELETE FROM mock_tests WHERE id = ?",
                    (matching_id,)
                )

        before = self.db_path.read_bytes()

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=data
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(before, self.db_path.read_bytes())


    def test_edit_duplicate_confirmation_is_session_specific(self):

        mock_id, _, data, _, _ = (
            self.prepare_edit_duplicate_warning()
        )

        other_client = self.app.test_client()

        response = other_client.get(
            f"/mocks/{mock_id}/edit"
        )

        page = EditFormParser()
        page.feed(response.get_data(as_text=True))

        before = self.db_path.read_bytes()

        response = other_client.post(
            f"/mocks/{mock_id}/edit",
            data={
                **data,
                "csrf_token": page.inputs["csrf_token"]["value"]
            }
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(before, self.db_path.read_bytes())

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=data
        )

        self.assertEqual(response.status_code, 303)


    def test_edit_duplicate_confirmation_rejects_wrong_mock_id(self):

        mock_id, _, data, _, _ = (
            self.prepare_edit_duplicate_warning()
        )

        other_id = self.seed_history_mock("Another mock")

        before = self.db_path.read_bytes()

        response = self.client.post(
            f"/mocks/{other_id}/edit",
            data=data
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(before, self.db_path.read_bytes())

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=data
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(before, self.db_path.read_bytes())


    def test_edit_duplicate_confirmation_rejects_multiple_tokens(self):

        mock_id, _, data, _, _ = (
            self.prepare_edit_duplicate_warning()
        )

        before = self.db_path.read_bytes()

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data={
                **data,
                "duplicate_token": [
                    data["duplicate_token"],
                    data["duplicate_token"]
                ]
            }
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(before, self.db_path.read_bytes())


    def test_edit_duplicate_confirmation_cannot_create_mock(self):

        mock_id, _, data, _, _ = (
            self.prepare_edit_duplicate_warning()
        )

        before = self.db_path.read_bytes()

        response = self.client.post(
            "/mocks/add",
            data=data
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(before, self.db_path.read_bytes())

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=data
        )

        self.assertEqual(response.status_code, 303)


    def test_edit_duplicate_confirmation_write_failure_rolls_back(self):

        from database import update_mock as real_update_mock

        mock_id, _, data, _, _ = (
            self.prepare_edit_duplicate_warning()
        )

        before = self.db_path.read_bytes()

        def update_then_fail(*args, **kwargs):

            result = real_update_mock(*args, **kwargs)

            if kwargs.get("allow_duplicate"):
                raise sqlite3.OperationalError(
                    "synthetic write failure"
                )

            return result

        with patch(
            "app.update_mock",
            side_effect=update_then_fail
        ):
            response = self.client.post(
                f"/mocks/{mock_id}/edit",
                data=data
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(before, self.db_path.read_bytes())

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=data
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(before, self.db_path.read_bytes())


    def test_edit_duplicate_confirmation_rejects_old_session_cookie(self):

        mock_id, _, data, _, _ = (
            self.prepare_edit_duplicate_warning()
        )

        cookie_name = self.app.config["SESSION_COOKIE_NAME"]
        cookie = self.client.get_cookie(cookie_name)

        self.assertIsNotNone(cookie)

        before = self.db_path.read_bytes()

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data={**data, "qa_marks": "32"}
        )

        self.assertEqual(response.status_code, 409)

        self.client.set_cookie(
            cookie_name,
            cookie.value
        )

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=data
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(before, self.db_path.read_bytes())

    def parse_delete_dialog(self, mock_id):

        response = self.client.get(f"/mocks/{mock_id}")
        self.assertEqual(response.status_code, 200)

        page = DeleteDialogParser()
        page.feed(response.get_data(as_text=True))

        self.assertIsNotNone(page.dialog)
        self.assertIsNotNone(page.form)
        self.assertIsNotNone(page.confirm_button)

        return page


    def delete_post_data(self, mock_id, **changes):

        page = self.parse_delete_dialog(mock_id)

        data = dict(page.inputs)

        data["confirm_delete"] = page.confirm_button["value"]

        data.update(changes)

        return data


    def test_delete_dialog_is_read_only_and_shows_record(self):

        mock_id = self.seed_history_mock(
            "Delete sample",
            institute="Delete provider"
        )

        before = self.db_path.read_bytes()

        page = self.parse_delete_dialog(mock_id)

        self.assertNotIn("open", page.dialog)
        self.assertEqual(page.open_button["type"], "button")
        self.assertEqual(page.cancel_button["type"], "button")
        self.assertIn("autofocus", page.cancel_button)

        self.assertEqual(page.form["method"].lower(), "post")

        self.assertEqual(
            page.form["action"],
            f"/mocks/{mock_id}/delete"
        )

        self.assertIn("Delete sample", page.dialog_text)
        self.assertIn("Delete provider", page.dialog_text)
        self.assertIn("115/150", page.dialog_text)

        self.assertTrue(page.inputs["csrf_token"])
        self.assertEqual(
            page.inputs["record_mock_id"],
            str(mock_id)
        )
        self.assertTrue(page.inputs["record_updated_at"])

        self.assertEqual(before, self.db_path.read_bytes())


    def test_delete_requires_post(self):

        mock_id = self.seed_history_mock("Delete sample")

        before = self.db_path.read_bytes()

        response = self.client.get(
            f"/mocks/{mock_id}/delete"
        )

        self.assertEqual(response.status_code, 405)
        self.assertEqual(before, self.db_path.read_bytes())


    def test_delete_requires_explicit_confirmation(self):

        mock_id = self.seed_history_mock("Delete sample")

        before = self.db_path.read_bytes()

        for confirmation in (None, "0", ["1", "1"]):
            with self.subTest(confirmation=confirmation):

                data = self.delete_post_data(mock_id)

                if confirmation is None:
                    data.pop("confirm_delete")
                else:
                    data["confirm_delete"] = confirmation

                response = self.client.post(
                    f"/mocks/{mock_id}/delete",
                    data=data
                )

                self.assertEqual(response.status_code, 400)
                self.assertEqual(before, self.db_path.read_bytes())


    def test_delete_rejects_invalid_csrf(self):

        mock_id = self.seed_history_mock("Delete sample")

        before = self.db_path.read_bytes()

        for token in ("", "invalid", ["first", "second"]):
            with self.subTest(token=token):

                response = self.client.post(
                    f"/mocks/{mock_id}/delete",
                    data=self.delete_post_data(
                        mock_id,
                        csrf_token=token
                    )
                )

                self.assertEqual(response.status_code, 403)
                self.assertEqual(before, self.db_path.read_bytes())


    def test_delete_rejects_invalid_target_fields(self):

        mock_id = self.seed_history_mock("Delete sample")

        before = self.db_path.read_bytes()

        for field, value in (
            ("record_mock_id", "999999"),
            ("record_mock_id", [str(mock_id), str(mock_id)]),
            ("record_updated_at", None),
            ("record_updated_at", ["first", "second"])
        ):
            with self.subTest(field=field, value=value):

                data = self.delete_post_data(mock_id)

                if value is None:
                    data.pop(field)
                else:
                    data[field] = value

                response = self.client.post(
                    f"/mocks/{mock_id}/delete",
                    data=data
                )

                self.assertEqual(response.status_code, 400)
                self.assertEqual(before, self.db_path.read_bytes())


    def test_delete_preserves_unrelated_records(self):

        mock_id = self.seed_history_mock(
            "Delete sample",
            institute="Delete provider"
        )

        other_id = self.seed_history_mock(
            "Keep sample",
            institute="Keep provider"
        )

        self.seed_history_goal((50, 10, 35, 35))

        with closing(connect_db(self.db_path)) as conn:

            other_before = dict(get_mock(conn, other_id))

            institutes_before = [
                dict(row)
                for row in list_institutes(conn)
            ]

            goals_before = [
                dict(row)
                for row in conn.execute("SELECT * FROM goals")
            ]

        response = self.client.post(
            f"/mocks/{mock_id}/delete",
            data=self.delete_post_data(mock_id)
        )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/mocks")

        with closing(connect_db(self.db_path)) as conn:

            self.assertIsNone(get_mock(conn, mock_id))

            self.assertEqual(
                dict(get_mock(conn, other_id)),
                other_before
            )

            self.assertEqual(len(list_mocks(conn)), 1)

            self.assertEqual(
                [dict(row) for row in list_institutes(conn)],
                institutes_before
            )

            self.assertEqual(
                [dict(row) for row in conn.execute("SELECT * FROM goals")],
                goals_before
            )

        response = self.client.get(f"/mocks/{mock_id}")

        self.assertEqual(response.status_code, 404)


    def test_delete_rejects_stale_record(self):

        mock_id = self.seed_history_mock("Delete sample")

        data = self.delete_post_data(mock_id)

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=self.edit_post_data(mock_id, qa_marks="31")
        )

        self.assertEqual(response.status_code, 303)

        before = self.db_path.read_bytes()

        response = self.client.post(
            f"/mocks/{mock_id}/delete",
            data=data
        )

        self.assertEqual(response.status_code, 409)

        self.assertIn(
            "This mock has changed",
            response.get_data(as_text=True)
        )

        self.assertEqual(before, self.db_path.read_bytes())


    def test_delete_invalid_and_missing_ids(self):

        existing_id = self.seed_history_mock("Delete sample")

        data = self.delete_post_data(existing_id)

        before = self.db_path.read_bytes()

        for mock_id in (0, 999999, 9223372036854775808):
            with self.subTest(mock_id=mock_id):

                response = self.client.post(
                    f"/mocks/{mock_id}/delete",
                    data={
                        **data,
                        "record_mock_id": str(mock_id)
                    }
                )

                self.assertEqual(response.status_code, 404)
                self.assertEqual(before, self.db_path.read_bytes())


    def test_delete_repeated_submission_is_safe(self):

        mock_id = self.seed_history_mock("Delete sample")

        data = self.delete_post_data(mock_id)

        response = self.client.post(
            f"/mocks/{mock_id}/delete",
            data=data
        )

        self.assertEqual(response.status_code, 303)

        before = self.db_path.read_bytes()

        response = self.client.post(
            f"/mocks/{mock_id}/delete",
            data=data
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(before, self.db_path.read_bytes())


    def test_delete_write_failure_rolls_back(self):

        from database import delete_mock as real_delete_mock

        mock_id = self.seed_history_mock("Delete sample")

        data = self.delete_post_data(mock_id)

        before = self.db_path.read_bytes()

        def delete_then_fail(*args, **kwargs):

            real_delete_mock(*args, **kwargs)

            raise sqlite3.OperationalError(
                "synthetic delete failure"
            )

        with patch(
            "app.delete_mock",
            side_effect=delete_then_fail,
            create=True
        ):
            response = self.client.post(
                f"/mocks/{mock_id}/delete",
                data=data
            )

        self.assertEqual(response.status_code, 503)

        html = response.get_data(as_text=True)

        self.assertIn("Unable to delete mock.", html)
        self.assertNotIn("synthetic delete failure", html)

        self.assertEqual(before, self.db_path.read_bytes())


    def test_delete_handles_missing_record_at_write(self):

        mock_id = self.seed_history_mock("Delete sample")

        data = self.delete_post_data(mock_id)

        before = self.db_path.read_bytes()

        with patch(
            "app.delete_mock",
            side_effect=LookupError("Mock test does not exist."),
            create=True
        ):
            response = self.client.post(
                f"/mocks/{mock_id}/delete",
                data=data
            )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(before, self.db_path.read_bytes())


    def test_delete_error_theme_returns_to_history(self):

        mock_id = self.seed_history_mock("Delete sample")

        response = self.client.post(
            f"/mocks/{mock_id}/delete",
            data=self.delete_post_data(
                mock_id,
                confirm_delete="0"
            )
        )

        self.assertEqual(response.status_code, 400)

        page = SettingsParser()
        page.feed(response.get_data(as_text=True))

        self.assertIn(
            ("/mocks", "page"),
            page.nav_links
        )

        self.assertEqual(
            page.return_destinations,
            ["mock_history"]
        )

        response = self.client.post(
            "/settings",
            data={
                "csrf_token": page.csrf_token,
                "theme": "dark",
                "return_to": "mock_history"
            }
        )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/mocks")

    def parse_history_comparison(self, query=None, status=200):

        response = self.client.get(
            "/mocks",
            query_string=query or {}
        )

        self.assertEqual(response.status_code, status)

        parser = HistoryComparisonParser()
        parser.feed(response.get_data(as_text=True))

        return parser


    def test_history_comparison_controls(self):

        first = self.seed_history_mock("First result")
        second = self.seed_history_mock("Second result")
        third = self.seed_history_mock("Third result")

        before = self.db_path.read_bytes()

        page = self.parse_history_comparison()

        self.assertIsNotNone(page.toolbar)
        self.assertIn("hidden", page.toolbar)

        self.assertEqual(page.status["aria-live"], "polite")

        self.assertEqual(page.clear_button["type"], "button")
        self.assertIn("disabled", page.clear_button)

        self.assertEqual(
            [choice["value"] for choice in page.choices],
            [str(third), str(second), str(first)]
        )

        self.assertEqual(
            page.choice_rows,
            [str(third), str(second), str(first)]
        )

        for choice in page.choices:

            self.assertEqual(choice["type"], "checkbox")
            self.assertIn("disabled", choice)
            self.assertIn("hidden", choice)
            self.assertNotIn("checked", choice)
            self.assertTrue(choice["aria-label"])

        self.assertEqual(before, self.db_path.read_bytes())


    def test_history_comparison_uses_only_filtered_records(self):

        ids, institutes = self.seed_filter_history()

        page = self.parse_history_comparison({
            "institute": institutes["Alpha Institute"]
        })

        self.assertEqual(
            [choice["value"] for choice in page.choices],
            [ids[1], ids[0]]
        )

        self.assertEqual(
            page.choice_rows,
            [ids[1], ids[0]]
        )


    def test_history_comparison_follows_sort_order(self):

        low = self.seed_history_mock(
            "Low",
            marks=(0, 0, 0, 0)
        )

        high = self.seed_history_mock(
            "High",
            marks=(60, 10, 40, 40)
        )

        middle = self.seed_history_mock("Middle")

        page = self.parse_history_comparison({
            "sort": "highest"
        })

        self.assertEqual(
            [choice["value"] for choice in page.choices],
            [str(high), str(middle), str(low)]
        )


    def test_history_comparison_unavailable_with_fewer_than_two(self):

        for count in (0, 1):

            with self.subTest(count=count):

                if count == 1:
                    self.seed_history_mock("Only result")

                page = self.parse_history_comparison()

                self.assertIsNone(page.toolbar)
                self.assertEqual(page.choices, [])


    def test_history_comparison_unavailable_with_invalid_or_empty_filters(self):

        self.seed_history_mock("First result")
        self.seed_history_mock("Second result")

        for query, status in (
            ({"q": "No such result"}, 200),
            ({"difficulty": "Extreme"}, 400)
        ):
            with self.subTest(query=query):

                page = self.parse_history_comparison(
                    query,
                    status=status
                )

                self.assertIsNone(page.toolbar)
                self.assertEqual(page.choices, [])


    def test_history_comparison_distinguishes_repeated_names(self):

        first = self.seed_history_mock(
            "Repeated name",
            test_date="2025-01-01"
        )

        second = self.seed_history_mock(
            "Repeated name",
            test_date="2025-01-02",
            marks=(0, 0, 0, 0)
        )

        page = self.parse_history_comparison()

        self.assertEqual(
            [choice["value"] for choice in page.choices],
            [str(second), str(first)]
        )

        labels = [
            choice["aria-label"]
            for choice in page.choices
        ]

        self.assertNotEqual(labels[0], labels[1])
        self.assertIn("0/150", labels[0])
        self.assertIn("115/150", labels[1])


    def test_history_comparison_keeps_filter_form_read_only(self):

        self.seed_filter_history()

        before = self.db_path.read_bytes()

        response = self.client.get(
            "/mocks",
            query_string={
                "q": "Practice",
                "sort": "highest"
            }
        )

        self.assertEqual(response.status_code, 200)

        page = HistoryFilterParser()
        page.feed(response.get_data(as_text=True))

        self.assertEqual(
            page.filter_form["method"].lower(),
            "get"
        )

        self.assertEqual(
            page.filter_form["action"],
            "/mocks"
        )

        self.assertEqual(page.search.get("value"), "Practice")
        self.assertEqual(page.selected["sort"], "highest")

        self.assertEqual(before, self.db_path.read_bytes())


    def test_history_comparison_script_is_local(self):

        self.seed_history_mock("First result")
        self.seed_history_mock("Second result")

        page = self.parse_history_comparison()

        self.assertIn(
            "/static/js/history_comparison.js",
            page.scripts
        )

        path = (
            self.project_root
            / "static"
            / "js"
            / "history_comparison.js"
        )

        self.assertTrue(path.is_file())

        self.assertTrue(
            path.read_text(encoding="utf-8").strip()
        )

    def get_comparison(self, ids, **filters):

        return self.client.get(
            "/mocks",
            query_string={
                **filters,
                "compare": [str(i) for i in ids]
            }
        )


    def test_comparison_form_uses_get_and_preserves_filters(self):

        self.seed_filter_history()

        page = self.parse_history_comparison({
            "q": "Practice",
            "sort": "highest"
        })

        self.assertEqual(page.toolbar["method"], "get")
        self.assertEqual(page.toolbar["action"], "/mocks")
        self.assertEqual(page.compare_button["type"], "submit")
        self.assertIn("disabled", page.compare_button)

        self.assertEqual(
            page.hidden_fields,
            {"q": "Practice", "sort": "highest"}
        )

        for choice in page.choices:

            self.assertEqual(
                choice["form"],
                "history-comparison-controls"
            )


    def test_comparison_displays_raw_results_and_goal_gaps(self):

        first = self.seed_history_mock("First mock")

        second = self.seed_history_mock(
            "Second mock",
            marks=(45, 8, 31, 32)
        )

        self.seed_history_goal((50, 10, 35, 35))

        before = self.db_path.read_bytes()

        response = self.get_comparison([second, first])

        self.assertEqual(response.status_code, 200)

        page = HistoryComparisonParser()
        page.feed(response.get_data(as_text=True))

        expected = {
            "comparison-a-name": "First mock",
            "comparison-b-name": "Second mock",
            "comparison-a-total": "115/150",
            "comparison-b-total": "116/150",
            "comparison-total-change": "+1",
            "comparison-a-percent": "76.67%",
            "comparison-b-percent": "77.33%",
            "comparison-pp-change": "+0.67 pp",
            "comparison-a-target": "130/150",
            "comparison-b-target": "130/150",
            "comparison-a-goal-gap": "-15",
            "comparison-b-goal-gap": "-14",
            "comparison-qa-change": "+1 (+2.50 pp)",
            "comparison-qa-a-gap": "-5",
            "comparison-qa-b-gap": "-4"
        }

        for field, value in expected.items():
            with self.subTest(field=field):

                self.assertEqual(page.values[field], value)

        self.assertEqual(
            {
                choice["value"]
                for choice in page.choices
                if "checked" in choice
            },
            {str(first), str(second)}
        )

        self.assertEqual(before, self.db_path.read_bytes())


    def test_comparison_handles_zero_scores_and_unset_goals(self):

        first = self.seed_history_mock(
            "Zero mock",
            marks=(0, 0, 0, 0)
        )

        second = self.seed_history_mock(
            "Maximum mock",
            marks=(60, 10, 40, 40)
        )

        response = self.get_comparison([first, second])

        self.assertEqual(response.status_code, 200)

        page = HistoryComparisonParser()
        page.feed(response.get_data(as_text=True))

        self.assertEqual(page.values["comparison-a-total"], "0/150")
        self.assertEqual(page.values["comparison-b-total"], "150/150")
        self.assertEqual(page.values["comparison-pp-change"], "+100.00 pp")
        self.assertEqual(page.values["comparison-a-target"], "—")
        self.assertEqual(page.values["comparison-b-target"], "—")
        self.assertEqual(page.values["comparison-a-goal-gap"], "—")

    def test_comparison_rejects_invalid_selection(self):

        first = self.seed_history_mock("First mock")
        second = self.seed_history_mock("Second mock")

        before = self.db_path.read_bytes()

        for ids in (
            [first],
            [first, first],
            [first, second, "3"],
            [first, ""],
            [first, "bad"],
            [first, "-1"],
            [first, "0"],
            [first, "9223372036854775808"]
        ):
            with self.subTest(ids=ids):

                response = self.get_comparison(ids)

                self.assertEqual(response.status_code, 400)

                self.assertIn(
                    "Select exactly two different valid mock IDs.",
                    response.get_data(as_text=True)
                )

                self.assertEqual(
                    before,
                    self.db_path.read_bytes()
                )


    def test_comparison_rejects_missing_records(self):

        first = self.seed_history_mock("First mock")

        before = self.db_path.read_bytes()

        response = self.get_comparison([first, 999999])

        self.assertEqual(response.status_code, 404)

        self.assertIn(
            "Selected mock result not found.",
            response.get_data(as_text=True)
        )

        self.assertEqual(before, self.db_path.read_bytes())


    def test_comparison_rejects_selection_outside_filtered_results(self):

        ids, institutes = self.seed_filter_history()

        before = self.db_path.read_bytes()

        response = self.get_comparison(
            [ids[0], ids[2]],
            institute=institutes["Alpha Institute"]
        )

        self.assertEqual(response.status_code, 400)

        self.assertIn(
            "Selected mocks are not in the current filtered results.",
            response.get_data(as_text=True)
        )

        self.assertEqual(before, self.db_path.read_bytes())


    def test_comparison_theme_preserves_valid_pair_and_filters(self):

        first = self.seed_history_mock("First mock")
        second = self.seed_history_mock("Second mock")

        response = self.get_comparison(
            [second, first],
            q="mock",
            sort="highest"
        )

        self.assertEqual(response.status_code, 200)

        page = SettingsParser()
        page.feed(response.get_data(as_text=True))

        self.assertEqual(
            page.return_query["return_compare"],
            [str(first), str(second)]
        )

        response = self.client.post(
            "/settings",
            data={
                "csrf_token": page.csrf_token,
                "theme": "dark",
                "return_to": "mock_history",
                "return_compare": [
                    str(first),
                    str(second)
                ],
                "return_q": "mock",
                "return_sort": "highest"
            }
        )

        self.assertEqual(response.status_code, 303)

        updated = self.client.get(
            response.headers["Location"]
        )

        self.assertEqual(updated.status_code, 200)

        compare_page = HistoryComparisonParser()

        compare_page.feed(
            updated.get_data(as_text=True)
        )

        self.assertEqual(
            compare_page.values["comparison-a-name"],
            "First mock"
        )

        self.assertEqual(
            compare_page.values["comparison-b-name"],
            "Second mock"
        )


    def test_comparison_theme_rejects_invalid_return_pair(self):

        for destination, ids in (
            ("mock_history", ["1"]),
            ("mock_history", ["1", "1"]),
            ("mock_history", ["1", "bad"]),
            ("dashboard", ["1", "2"])
        ):
            with self.subTest(
                destination=destination,
                ids=ids
            ):

                response = self.post_theme({
                    "theme": "dark",
                    "return_to": destination,
                    "return_compare": ids
                })

                self.assertEqual(response.status_code, 400)


    def test_comparison_calculation_failure_is_recoverable(self):

        first = self.seed_history_mock("First mock")
        second = self.seed_history_mock("Second mock")

        before = self.db_path.read_bytes()

        with patch(
            "app.compare_mocks_with_profiles",
            side_effect=ValueError(
                "synthetic calculation failure"
            ),
            create=True
        ):
            response = self.get_comparison(
                [first, second]
            )

        self.assertEqual(response.status_code, 503)

        html = response.get_data(as_text=True)

        self.assertIn("Unable to compare mock results.", html)
        self.assertNotIn("synthetic calculation failure", html)

        self.assertEqual(before, self.db_path.read_bytes())

    def get_goals_html(self, status=200):
        response = self.client.get("/goals")
        self.assertEqual(response.status_code, status)
        return response.get_data(as_text=True)


    def test_goals_empty_page(self):
        html = self.get_goals_html()

        self.assertIn('id="goals-table"', html)
        self.assertIn('id="goals-empty"', html)

        self.assertIn(
            '<dd id="goals-total">Not set</dd>',
            html
        )

        self.assertIn(
            '<dd id="goals-percent">—</dd>',
            html
        )

        for code in ("lr", "ar", "qa", "varc"):
            for field in ("target", "mean", "gap"):
                self.assertIn(
                    f'<td id="goals-{code}-{field}">—</td>',
                    html
                )


    def test_goals_displays_latest_version_without_mocks(self):
        self.seed_history_goal((40, 5, 25, 30))
        self.seed_history_goal((50, 10, 35, 35))

        html = self.get_goals_html()

        self.assertNotIn('id="goals-empty"', html)

        self.assertIn(
            '<dd id="goals-total">130/150</dd>',
            html
        )

        self.assertIn(
            '<dd id="goals-percent">86.67%</dd>',
            html
        )

        with closing(connect_db(self.db_path)) as conn:
            goal = get_current_goals(conn)

        self.assertIn(
            f'<dd id="goals-effective-at">{goal["effective_at"]}</dd>',
            html
        )

        for code, target, maximum in (
            ("lr", 50, 60),
            ("ar", 10, 10),
            ("qa", 35, 40),
            ("varc", 35, 40)
        ):
            self.assertIn(
                f'<td id="goals-{code}-target">{target}/{maximum}</td>',
                html
            )

            self.assertIn(
                f'<td id="goals-{code}-mean">—</td>',
                html
            )

            self.assertIn(
                f'<td id="goals-{code}-gap">—</td>',
                html
            )


    def test_goals_shows_recent_means_without_target(self):
        self.seed_history_mock("Practice")

        self.seed_history_mock(
            "Zero",
            marks=(0, 0, 0, 0)
        )

        html = self.get_goals_html()

        self.assertIn('id="goals-provisional"', html)

        self.assertIn(
            '<dd id="goals-total">Not set</dd>',
            html
        )

        for code, expected in (
            ("lr", "22.50"),
            ("ar", "4.00"),
            ("qa", "15.00"),
            ("varc", "16.00")
        ):
            self.assertIn(
                f'<td id="goals-{code}-mean">{expected}</td>',
                html
            )

            self.assertIn(
                f'<td id="goals-{code}-gap">—</td>',
                html
            )


    def test_goals_uses_latest_five_mocks_across_groups(self):
        self.seed_history_goal((50, 10, 35, 35))

        self.seed_history_mock(
            "Old maximum",
            test_date="2025-01-01",
            marks=(60, 10, 40, 40)
        )

        for index, difficulty in enumerate(
            ("Easy", "Medium", "Hard", "Easy"),
            start=2
        ):
            self.seed_history_mock(
                f"Practice {index}",
                test_date=f"2025-01-0{index}",
                institute=f"Provider {index}",
                difficulty=difficulty
            )

        self.seed_history_mock(
            "Zero",
            test_date="2025-01-06",
            marks=(0, 0, 0, 0)
        )

        html = self.get_goals_html()

        self.assertIn("Latest 5 of 6 mocks", html)

        self.assertIn(
            "2025-01-02 to 2025-01-06",
            html
        )

        self.assertNotIn(
            'id="goals-provisional"',
            html
        )

        for code, mean, gap in (
            ("lr", "36.00", "-14.00"),
            ("ar", "6.40", "-3.60"),
            ("qa", "24.00", "-11.00"),
            ("varc", "25.60", "-9.40")
        ):
            self.assertIn(
                f'<td id="goals-{code}-mean">{mean}</td>',
                html
            )

            self.assertIn(
                f'<td id="goals-{code}-gap">{gap}</td>',
                html
            )


    def test_goals_distinguishes_zero_from_unset(self):
        self.seed_history_goal((0, 0, 0, 0))

        self.seed_history_mock(
            "Zero",
            marks=(0, 0, 0, 0)
        )

        html = self.get_goals_html()

        self.assertNotIn('id="goals-empty"', html)

        self.assertIn(
            '<dd id="goals-total">0/150</dd>',
            html
        )

        self.assertIn(
            '<dd id="goals-percent">0.00%</dd>',
            html
        )

        for code, maximum in (
            ("lr", 60),
            ("ar", 10),
            ("qa", 40),
            ("varc", 40)
        ):
            self.assertIn(
                f'<td id="goals-{code}-target">0/{maximum}</td>',
                html
            )

            self.assertIn(
                f'<td id="goals-{code}-mean">0.00</td>',
                html
            )

            self.assertIn(
                f'<td id="goals-{code}-gap">0.00</td>',
                html
            )


    def test_goals_get_is_read_only(self):

        self.seed_history_goal((40, 5, 25, 30))
        self.seed_history_mock("Practice")

        before = self.db_path.read_bytes()

        html = self.get_goals_html()

        self.assertIn(
            '<td id="goals-lr-gap">+5.00</td>',
            html
        )

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )


    def test_goals_database_failure_is_recoverable(self):
        before = self.db_path.read_bytes()

        with patch(
            "app.list_mocks",
            side_effect=sqlite3.OperationalError(
                "synthetic database failure"
            )
        ):
            html = self.get_goals_html(status=503)

        self.assertIn(
            "Unable to load goals. Please try again.",
            html
        )

        self.assertNotIn(
            "synthetic database failure",
            html
        )

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )


    def test_goals_calculation_failure_is_recoverable(self):
        before = self.db_path.read_bytes()

        with patch(
            "app.section_summary",
            side_effect=ValueError(
                "synthetic calculation failure"
            ),
            create=True
        ):
            html = self.get_goals_html(status=503)

        self.assertIn(
            "Unable to load goals. Please try again.",
            html
        )

        self.assertNotIn(
            "synthetic calculation failure",
            html
        )

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )

    def parse_goals_form(self):
        page = GoalsFormParser()
        page.feed(self.get_goals_html())

        self.assertIn("goals-form", page.elements)

        return page


    def test_goals_form_uses_post_and_csrf(self):

        page = self.parse_goals_form()

        tag, form = page.elements["goals-form"]

        self.assertEqual(tag, "form")
        self.assertEqual(form["method"], "post")
        self.assertEqual(form["action"], "/goals")
        self.assertEqual(form["data-max-total"], "150")

        tag, token = page.elements["goals-csrf-token"]

        self.assertEqual(tag, "input")
        self.assertEqual(token["name"], "csrf_token")
        self.assertEqual(token["type"], "hidden")
        self.assertTrue(token["value"])


    def test_goals_form_blank_fields_and_bounds(self):

        page = self.parse_goals_form()

        for code, maximum in (
            ("lr", 60),
            ("ar", 10),
            ("qa", 40),
            ("varc", 40)
        ):

            field_id = f"{code}_target"

            with self.subTest(field=field_id):

                tag, field = page.elements[field_id]

                self.assertEqual(tag, "input")
                self.assertEqual(field["name"], field_id)
                self.assertEqual(field["type"], "number")
                self.assertEqual(field["min"], "0")
                self.assertEqual(field["max"], str(maximum))
                self.assertEqual(field["step"], "1")
                self.assertEqual(field["value"], "")

                self.assertIn("required", field)
                self.assertIn("data-goal-target", field)
                self.assertIn(field_id, page.labels)

                error_id = field["aria-describedby"]

                self.assertEqual(
                    error_id,
                    field_id + "-error"
                )

                _, error = page.elements[error_id]

                self.assertIn("hidden", error)


    def test_goals_form_prefills_latest_saved_targets(self):

        self.seed_history_goal((40, 5, 25, 30))
        self.seed_history_goal((0, 6, 40, 32))

        before = self.db_path.read_bytes()

        page = self.parse_goals_form()

        for code, expected in (
            ("lr", "0"),
            ("ar", "6"),
            ("qa", "40"),
            ("varc", "32")
        ):

            _, field = page.elements[f"{code}_target"]

            self.assertEqual(
                field["value"],
                expected
            )

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )


    def test_goals_form_has_live_preview_and_disabled_save(self):

        page = self.parse_goals_form()

        for element_id in (
            "goals-preview-total",
            "goals-preview-percent"
        ):

            tag, _ = page.elements[element_id]

            self.assertEqual(tag, "output")

            self.assertIn(
                element_id,
                page.labels
            )

        self.assertIn(
            "goals-preview-message",
            page.elements
        )

        tag, button = page.elements["goals-save"]

        self.assertEqual(tag, "button")
        self.assertEqual(button["type"], "submit")
        self.assertIn("disabled", button)


    def test_goals_form_script_is_local(self):

        page = self.parse_goals_form()

        scripts = [
            script for script in page.scripts
            if script["src"] == "/static/js/goals_form.js"
        ]

        self.assertEqual(len(scripts), 1)
        self.assertIn("defer", scripts[0])

        path = (
            self.project_root
            / "static"
            / "js"
            / "goals_form.js"
        )

        self.assertTrue(path.is_file())

        self.assertTrue(
            path.read_text(encoding="utf-8").strip()
        )


    def test_goals_form_ignores_query_target_values(self):

        self.seed_history_goal((40, 5, 25, 30))

        before = self.db_path.read_bytes()

        response = self.client.get(
            "/goals",
            query_string={"lr_target": "60"}
        )

        self.assertEqual(response.status_code, 200)

        html = response.get_data(as_text=True)

        page = GoalsFormParser()
        page.feed(html)

        self.assertIn("goals-form", page.elements)

        _, field = page.elements["lr_target"]

        self.assertEqual(
            field["value"],
            "40"
        )

        self.assertIn(
            '<dd id="goals-total">100/150</dd>',
            html
        )

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )

    def goals_post_data(self, targets=(50, 10, 35, 35)):

        page = self.parse_goals_form()

        _, token = page.elements["goals-csrf-token"]

        return {
            "csrf_token": token["value"],
            **{
                f"{code}_target": str(target)
                for code, target in zip(
                    ("lr", "ar", "qa", "varc"),
                    targets
                )
            }
        }


    def read_goal_versions(self):

        from database import list_goal_versions

        with closing(connect_db(self.db_path)) as conn:

            return [
                dict(row)
                for row in list_goal_versions(conn)
            ]


    def test_goals_post_saves_and_redirects(self):

        self.seed_history_mock("Practice")

        with closing(connect_db(self.db_path)) as conn:

            mocks_before = [
                dict(row) for row in list_mocks(conn)
            ]

        response = self.client.post(
            "/goals",
            data=self.goals_post_data()
        )

        self.assertEqual(response.status_code, 303)

        self.assertEqual(
            response.headers["Location"],
            "/goals"
        )

        html = self.get_goals_html()

        self.assertIn(
            "Goals saved successfully.",
            html
        )

        self.assertIn(
            '<dd id="goals-total">130/150</dd>',
            html
        )

        self.assertIn(
            '<dd id="goals-percent">86.67%</dd>',
            html
        )

        versions = self.read_goal_versions()

        self.assertEqual(len(versions), 1)

        self.assertEqual(
            tuple(
                versions[0][f"{code}_target"]
                for code in ("lr", "ar", "qa", "varc")
            ),
            (50, 10, 35, 35)
        )

        html = self.get_goals_html()

        self.assertNotIn(
            "Goals saved successfully.",
            html
        )

        self.assertEqual(
            self.read_goal_versions(),
            versions
        )

        with closing(connect_db(self.db_path)) as conn:

            self.assertEqual(
                [dict(row) for row in list_mocks(conn)],
                mocks_before
            )


    def test_goals_post_creates_immutable_versions(self):

        self.seed_history_goal((40, 5, 25, 30))

        original = self.read_goal_versions()[0]

        for targets in (
            (50, 10, 35, 35),
            (50, 10, 35, 35)
        ):

            response = self.client.post(
                "/goals",
                data=self.goals_post_data(targets)
            )

            self.assertEqual(response.status_code, 303)

        versions = self.read_goal_versions()

        self.assertEqual(len(versions), 3)

        self.assertEqual(
            len({row["id"] for row in versions}),
            3
        )

        self.assertEqual(versions[-1], original)

        for version in versions[:2]:

            self.assertEqual(version["lr_target"], 50)
            self.assertEqual(version["ar_target"], 10)
            self.assertEqual(version["qa_target"], 35)
            self.assertEqual(version["varc_target"], 35)


    def test_goals_post_accepts_zero_and_maximum(self):

        for targets, total, percent in (
            ((0, 0, 0, 0), 0, "0.00%"),
            ((60, 10, 40, 40), 150, "100.00%")
        ):

            with self.subTest(targets=targets):

                response = self.client.post(
                    "/goals",
                    data=self.goals_post_data(targets)
                )

                self.assertEqual(response.status_code, 303)

                html = self.get_goals_html()

                self.assertIn(
                    f'<dd id="goals-total">{total}/150</dd>',
                    html
                )

                self.assertIn(
                    f'<dd id="goals-percent">{percent}</dd>',
                    html
                )

        self.assertEqual(
            len(self.read_goal_versions()),
            2
        )


    def test_goals_post_rejects_invalid_targets(self):

        self.seed_history_goal((40, 5, 25, 30))

        data = self.goals_post_data()
        before = self.db_path.read_bytes()

        for code, maximum in (
            ("lr", 60),
            ("ar", 10),
            ("qa", 40),
            ("varc", 40)
        ):

            for value in (
                "-1",
                str(maximum + 1),
                "1.5",
                "1e1",
                "",
                "abc",
                " 1",
                "١"
            ):

                with self.subTest(section=code, value=value):

                    response = self.client.post(
                        "/goals",
                        data={
                            **data,
                            f"{code}_target": value
                        }
                    )

                    self.assertEqual(response.status_code, 400)

                    self.assertIn(
                        "must be a whole number",
                        response.get_data(as_text=True)
                    )

                    self.assertEqual(
                        before,
                        self.db_path.read_bytes()
                    )

        response = self.client.post(
            "/goals",
            data={
                **data,
                "lr_target": "9" * 5000
            }
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )


    def test_goals_post_requires_one_value_per_target(self):

        data = self.goals_post_data()
        before = self.db_path.read_bytes()

        for code in ("lr", "ar", "qa", "varc"):

            field = f"{code}_target"

            missing = dict(data)
            missing.pop(field)

            for invalid in (
                missing,
                {**data, field: ["1", "2"]}
            ):

                with self.subTest(
                    field=field,
                    invalid=invalid.get(field, "missing")
                ):

                    response = self.client.post(
                        "/goals",
                        data=invalid
                    )

                    self.assertEqual(response.status_code, 400)

                    self.assertIn(
                        "exactly one value",
                        response.get_data(as_text=True)
                    )

                    self.assertEqual(
                        before,
                        self.db_path.read_bytes()
                    )


    def test_goals_post_rejects_invalid_csrf(self):

        data = self.goals_post_data()

        before = self.db_path.read_bytes()

        missing = dict(data)
        missing.pop("csrf_token")

        for invalid in (
            missing,
            {**data, "csrf_token": "invalid"},
            {
                **data,
                "csrf_token": [
                    data["csrf_token"],
                    data["csrf_token"]
                ]
            }
        ):

            response = self.client.post(
                "/goals",
                data=invalid
            )

            self.assertEqual(response.status_code, 403)

            self.assertIn(
                "Invalid form token",
                response.get_data(as_text=True)
            )

            self.assertEqual(
                before,
                self.db_path.read_bytes()
            )

        other = self.app.test_client()

        response = other.post(
            "/goals",
            data=data
        )

        self.assertEqual(response.status_code, 403)

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )


    def test_goals_post_preserves_values_and_current_goal(self):

        self.seed_history_goal((40, 5, 25, 30))

        before = self.db_path.read_bytes()

        data = self.goals_post_data((50, 8, 41, 32))

        response = self.client.post(
            "/goals",
            data=data
        )

        self.assertEqual(response.status_code, 400)

        html = response.get_data(as_text=True)

        self.assertIn(
            '<dd id="goals-total">100/150</dd>',
            html
        )

        page = GoalsFormParser()
        page.feed(html)

        for code in ("lr", "ar", "qa", "varc"):

            field = f"{code}_target"

            _, attrs = page.elements[field]

            self.assertEqual(
                attrs["value"],
                data[field]
            )

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )


    def test_goals_post_rolls_back_failed_write(self):

        from database import save_goals as real_save_goals

        self.seed_history_goal((40, 5, 25, 30))

        data = self.goals_post_data()
        before = self.db_path.read_bytes()

        def fail_after_insert(*args, **kwargs):

            real_save_goals(*args, **kwargs)

            raise sqlite3.OperationalError(
                "synthetic write failure"
            )

        with patch(
            "app.save_goals",
            side_effect=fail_after_insert,
            create=True
        ):

            response = self.client.post(
                "/goals",
                data=data
            )

        self.assertEqual(response.status_code, 503)

        html = response.get_data(as_text=True)

        self.assertIn(
            "Unable to save goals. Please try again.",
            html
        )

        self.assertNotIn(
            "synthetic write failure",
            html
        )

        self.assertIn(
            '<dd id="goals-total">100/150</dd>',
            html
        )

        page = GoalsFormParser()
        page.feed(html)

        for code in ("lr", "ar", "qa", "varc"):

            field = f"{code}_target"

            _, attrs = page.elements[field]

            self.assertEqual(
                attrs["value"],
                data[field]
            )

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )


    def test_goals_post_uses_active_pattern_and_generated_metadata(self):

        data = self.goals_post_data()

        response = self.client.post(
            "/goals",
            data={
                **data,
                "pattern_id": "pattern200",
                "id": "999999",
                "effective_at": "1900-01-01"
            }
        )

        self.assertEqual(response.status_code, 303)

        versions = self.read_goal_versions()

        self.assertEqual(len(versions), 1)

        self.assertEqual(
            versions[0]["pattern_id"],
            "pattern2027"
        )

        self.assertNotEqual(
            versions[0]["id"],
            999999
        )

        self.assertNotEqual(
            versions[0]["effective_at"],
            "1900-01-01"
        )

    def parse_goal_history(self, html):

        self.assertIn(
            'id="goal-history-table"',
            html
        )

        page = GoalHistoryParser()
        page.feed(html)

        return page


    def test_goals_history_empty_state(self):

        html = self.get_goals_html()

        self.assertIn(
            'id="goal-history-heading"',
            html
        )

        self.assertIn(
            'id="goal-history-empty"',
            html
        )

        self.assertIn(
            "No saved goal versions yet.",
            html
        )

        self.assertIn("0 saved versions", html)

        self.assertNotIn(
            'id="goal-history-table"',
            html
        )


    def test_goals_history_displays_all_versions(self):

        targets = (
            (50, 10, 35, 35),
            (0, 0, 0, 0),
            (60, 10, 40, 40),
            (45, 8, 31, 32)
        )

        ids = [
            self.seed_history_goal(values)
            for values in targets
        ]

        html = self.get_goals_html()

        page = self.parse_goal_history(html)

        self.assertIn("4 saved versions", html)

        self.assertNotIn(
            'id="goal-history-empty"',
            html
        )

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            ids[::-1]
        )

        versions = {
            row["id"]: row
            for row in self.read_goal_versions()
        }

        expected = []

        for index in reversed(range(len(ids))):

            version_id = ids[index]
            marks = targets[index]
            total = sum(marks)

            expected.append((
                version_id,
                [
                    f"#{version_id}",
                    versions[version_id]["effective_at"],
                    *map(str, marks),
                    f"{total}/150",
                    f"{100 * total / 150:.2f}%",
                    "Current" if index == 3 else "Previous"
                ]
            ))

        self.assertEqual(page.rows, expected)

        self.assertEqual(page.controls, [])

        self.assertIn(
            '<dd id="goals-total">116/150</dd>',
            html
        )


    def test_goals_history_orders_by_timestamp_then_id(self):

        first = self.seed_history_goal((40, 5, 25, 30))
        second = self.seed_history_goal((50, 10, 35, 35))
        third = self.seed_history_goal((60, 10, 40, 40))

        # Control timestamps only in this isolated test fixture.

        with closing(connect_db(self.db_path)) as conn:

            with conn:

                conn.execute(
                    """
                    UPDATE goals
                    SET effective_at = ?
                    WHERE id IN (?, ?)
                    """,
                    (
                        "2026-01-02T12:00:00+00:00",
                        first,
                        second
                    )
                )

                conn.execute(
                    """
                    UPDATE goals
                    SET effective_at = ?
                    WHERE id = ?
                    """,
                    (
                        "2026-01-01T12:00:00+00:00",
                        third
                    )
                )

        html = self.get_goals_html()

        page = self.parse_goal_history(html)

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [second, first, third]
        )

        self.assertEqual(
            [cells[-1] for _, cells in page.rows],
            ["Current", "Previous", "Previous"]
        )

        self.assertIn(
            '<dd id="goals-total">130/150</dd>',
            html
        )


    def test_goals_history_remains_read_only(self):

        old_id = self.seed_history_goal((50, 10, 35, 35))
        current_id = self.seed_history_goal((40, 5, 25, 30))

        self.seed_history_mock("Practice")

        before = self.db_path.read_bytes()

        response = self.client.get(
            "/goals",
            query_string={"goal_id": str(old_id)}
        )

        self.assertEqual(response.status_code, 200)

        html = response.get_data(as_text=True)

        page = self.parse_goal_history(html)

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [current_id, old_id]
        )

        self.assertEqual(
            page.rows[0][1][-1],
            "Current"
        )

        self.assertEqual(
            page.rows[1][1][-1],
            "Previous"
        )

        self.assertEqual(page.controls, [])

        self.assertIn(
            '<dd id="goals-total">100/150</dd>',
            html
        )

        form = GoalsFormParser()
        form.feed(html)

        self.assertEqual(
            form.elements["lr_target"][1]["value"],
            "40"
        )

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )


    def test_goals_history_updates_after_successful_save(self):

        previous_id = self.seed_history_goal(
            (50, 10, 35, 35)
        )

        response = self.client.post(
            "/goals",
            data=self.goals_post_data()
        )

        self.assertEqual(response.status_code, 303)

        html = self.get_goals_html()

        page = self.parse_goal_history(html)

        self.assertEqual(len(page.rows), 2)

        self.assertNotEqual(
            page.rows[0][0],
            previous_id
        )

        self.assertEqual(
            page.rows[1][0],
            previous_id
        )

        self.assertEqual(
            [cells[-1] for _, cells in page.rows],
            ["Current", "Previous"]
        )

        for _, cells in page.rows:

            self.assertEqual(
                cells[2:8],
                [
                    "50",
                    "10",
                    "35",
                    "35",
                    "130/150",
                    "86.67%"
                ]
            )


    def test_goals_history_unchanged_after_invalid_save(self):

        self.seed_history_goal((40, 5, 25, 30))

        before = self.db_path.read_bytes()

        page_before = self.parse_goal_history(
            self.get_goals_html()
        )

        response = self.client.post(
            "/goals",
            data=self.goals_post_data((61, 10, 35, 35))
        )

        self.assertEqual(response.status_code, 400)

        page_after = self.parse_goal_history(
            response.get_data(as_text=True)
        )

        self.assertEqual(
            page_after.rows,
            page_before.rows
        )

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )


    def test_goals_history_read_failure_is_recoverable(self):

        self.seed_history_goal((40, 5, 25, 30))

        before = self.db_path.read_bytes()

        with patch(
            "app.list_goal_versions",
            side_effect=sqlite3.OperationalError(
                "synthetic history failure"
            ),
            create=True
        ):

            html = self.get_goals_html(status=503)

        self.assertIn(
            "Unable to load goals. Please try again.",
            html
        )

        self.assertNotIn(
            "synthetic history failure",
            html
        )

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )

    def seed_goal_integration_mocks(self):

        fixtures = (
            ("Integration first", (45, 8, 30, 32)),
            ("Integration second", (45, 8, 31, 32)),
            ("Zero score", (0, 0, 0, 0))
        )

        return [
            (
                self.seed_history_mock(name, marks=marks),
                marks
            )
            for name, marks in fixtures
        ]


    def read_integration_mocks(self):

        with closing(connect_db(self.db_path)) as conn:

            return [
                dict(row)
                for row in list_mocks(conn)
            ]


    def save_integration_goal(self, targets):

        response = self.client.post(
            "/goals",
            data=self.goals_post_data(targets)
        )

        self.assertEqual(response.status_code, 303)

        self.assertEqual(
            response.headers["Location"],
            "/goals"
        )


    def assert_goal_integration(
        self,
        mocks,
        targets,
        query=None
    ):

        query = query or {}

        goal_total = (
            None
            if targets is None
            else sum(targets)
        )

        def signed(value):

            return f"+{value}" if value > 0 else str(value)

        def gap(marks, target):

            return (
                "—"
                if target is None
                else signed(marks - target)
            )

        total_text = (
            "Not set"
            if goal_total is None
            else f"{goal_total}/150"
        )

        # Verify the Goals page.

        html = self.get_goals_html()

        self.assertIn(
            f'<dd id="goals-total">{total_text}</dd>',
            html
        )

        # Verify Mock History.

        response = self.client.get(
            "/mocks",
            query_string=query
        )

        self.assertEqual(response.status_code, 200)

        history = HistoryParser()

        history.feed(
            response.get_data(as_text=True)
        )

        self.assertEqual(
            history.summary["history-goal"],
            (
                "General fallback goal: not set"
                if targets is None
                else f"General fallback goal: {goal_total}/150"
            )
        )

        rows = dict(history.rows)

        self.assertEqual(
            set(rows),
            {
                str(mock_id)
                for mock_id, _ in mocks
            }
        )

        # Verify every visible mock's original scores
        # and its current goal comparison.

        for mock_id, marks in mocks:

            total = sum(marks)

            self.assertEqual(
                rows[str(mock_id)][4],
                f"{total}/150"
            )

            self.assertEqual(
                rows[str(mock_id)][6],
                gap(total, goal_total)
            )

            response = self.client.get(
                f"/mocks/{mock_id}",
                query_string=query
            )

            self.assertEqual(response.status_code, 200)

            detail = MockDetailParser()

            detail.feed(
                response.get_data(as_text=True)
            )

            self.assertEqual(
                detail.values["detail-total"],
                f"{total}/150"
            )

            self.assertEqual(
                detail.values["detail-percent"],
                f"{100 * total / 150:.2f}%"
            )

            self.assertEqual(
                detail.values["detail-target"],
                total_text
            )

            self.assertEqual(
                detail.values["detail-gap"],
                gap(total, goal_total)
            )

            for index, (code, maximum) in enumerate(
                (
                    ("lr", 60),
                    ("ar", 10),
                    ("qa", 40),
                    ("varc", 40)
                )
            ):

                target = (
                    None
                    if targets is None
                    else targets[index]
                )

                self.assertEqual(
                    detail.values[f"detail-{code}-score"],
                    f"{marks[index]}/{maximum}"
                )

                self.assertEqual(
                    detail.values[f"detail-{code}-target"],
                    "—" if target is None else str(target)
                )

                self.assertEqual(
                    detail.values[f"detail-{code}-gap"],
                    gap(marks[index], target)
                )

        # Verify Mock Comparison.
        # Fixtures are chronologically ordered by date and ID.

        first_id, first_marks = mocks[0]
        last_id, last_marks = mocks[-1]

        response = self.get_comparison(
            [last_id, first_id],
            **query
        )

        self.assertEqual(response.status_code, 200)

        comparison = HistoryComparisonParser()

        comparison.feed(
            response.get_data(as_text=True)
        )

        for side in ("a", "b"):
            self.assertEqual(
                comparison.values[f"comparison-{side}-target"],
                "—" if targets is None else total_text
            )

        self.assertEqual(
            comparison.values["comparison-total-change"],
            signed(sum(last_marks) - sum(first_marks))
        )

        for side, marks in (
            ("a", first_marks),
            ("b", last_marks)
        ):

            total = sum(marks)

            self.assertEqual(
                comparison.values[f"comparison-{side}-total"],
                f"{total}/150"
            )

            self.assertEqual(
                comparison.values[f"comparison-{side}-percent"],
                f"{100 * total / 150:.2f}%"
            )

            self.assertEqual(
                comparison.values[f"comparison-{side}-goal-gap"],
                gap(total, goal_total)
            )

            for index, code in enumerate(
                ("lr", "ar", "qa", "varc")
            ):

                target = (
                    None
                    if targets is None
                    else targets[index]
                )

                self.assertEqual(
                    comparison.values[
                        f"comparison-{code}-{side}-gap"
                    ],
                    gap(marks[index], target)
                )

        for index, (code, maximum) in enumerate(
            (("lr", 60), ("ar", 10), ("qa", 40), ("varc", 40))
        ):

            change = last_marks[index] - first_marks[index]

            pp = 100 * change / maximum

            pp_text = f"{pp:+.2f}" if pp > 0 else f"{pp:.2f}"

            self.assertEqual(
                comparison.values[f"comparison-{code}-change"],
                f"{signed(change)} ({pp_text} pp)"
            )

        return history


    def test_goals_integration_unset_then_save_and_change(self):

        mocks = self.seed_goal_integration_mocks()

        before = self.read_integration_mocks()

        self.assert_goal_integration(
            mocks,
            None
        )

        self.save_integration_goal((50, 10, 35, 35))

        self.assert_goal_integration(
            mocks,
            (50, 10, 35, 35)
        )

        version = self.read_goal_versions()[0]

        self.save_integration_goal((45, 8, 31, 32))

        self.assert_goal_integration(
            mocks,
            (45, 8, 31, 32)
        )

        versions = self.read_goal_versions()

        self.assertEqual(len(versions), 2)
        self.assertEqual(versions[-1], version)

        self.assertEqual(
            before,
            self.read_integration_mocks()
        )


    def test_goals_integration_zero_and_maximum_targets(self):

        mocks = self.seed_goal_integration_mocks()

        before = self.read_integration_mocks()

        for targets in (
            (0, 0, 0, 0),
            (50, 0, 30, 40),
            (60, 10, 40, 40)
        ):

            with self.subTest(targets=targets):

                self.save_integration_goal(targets)

                self.assert_goal_integration(
                    mocks,
                    targets
                )

        self.assertEqual(
            len(self.read_goal_versions()),
            3
        )

        self.assertEqual(
            before,
            self.read_integration_mocks()
        )


    def test_goals_integration_ignores_historical_goal_selection(self):

        mocks = self.seed_goal_integration_mocks()

        self.save_integration_goal((50, 10, 35, 35))

        old_id = self.read_goal_versions()[0]["id"]

        targets = (45, 8, 31, 32)

        self.save_integration_goal(targets)

        before = self.db_path.read_bytes()

        self.assert_goal_integration(
            mocks,
            targets,
            query={"goal_id": str(old_id)}
        )

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )


    def test_goals_integration_filtered_comparison_updates(self):

        mocks = self.seed_goal_integration_mocks()

        before = self.read_integration_mocks()

        query = {
            "q": "Integration",
            "sort": "highest"
        }

        for targets in (
            (50, 10, 35, 35),
            (45, 8, 31, 32)
        ):

            self.save_integration_goal(targets)

            history = self.assert_goal_integration(
                mocks[:2],
                targets,
                query=query
            )

            self.assertEqual(
                [row_id for row_id, _ in history.rows],
                [
                    str(mocks[1][0]),
                    str(mocks[0][0])
                ]
            )

        self.assertEqual(
            before,
            self.read_integration_mocks()
        )


    def test_goals_integration_invalid_save_preserves_current_goal(self):

        mocks = self.seed_goal_integration_mocks()

        targets = (50, 10, 35, 35)

        self.save_integration_goal(targets)

        data = self.goals_post_data(
            (61, 10, 35, 35)
        )

        before = self.db_path.read_bytes()

        response = self.client.post(
            "/goals",
            data=data
        )

        self.assertEqual(response.status_code, 400)

        self.assert_goal_integration(
            mocks,
            targets
        )

        self.assertEqual(
            before,
            self.db_path.read_bytes()
        )


    def test_goals_integration_survives_restart(self):

        mocks = self.seed_goal_integration_mocks()

        self.save_integration_goal((50, 10, 35, 35))

        targets = (45, 8, 31, 32)

        self.save_integration_goal(targets)

        before_mocks = self.read_integration_mocks()

        before_versions = self.read_goal_versions()

        restarted = create_app(
            db_path=self.db_path,
            knowledge_dir=self.knowledge_dir,
            settings_path=self.settings_path
        )

        restarted.config["TESTING"] = True

        self.client = restarted.test_client()

        self.assert_goal_integration(
            mocks,
            targets
        )

        self.assertEqual(
            before_mocks,
            self.read_integration_mocks()
        )

        self.assertEqual(
            before_versions,
            self.read_goal_versions()
        )

    def seed_goal_profile(self, profile, targets):
        from database import save_goals

        pattern = get_active_pattern(
            self.app.extensions["knowledge"]
        )

        with closing(connect_db(self.db_path)) as conn:

            with conn:

                return save_goals(
                    conn,
                    {
                        "pattern_id": pattern["id"],
                        **dict(zip(
                            (
                                "lr_target",
                                "ar_target",
                                "qa_target",
                                "varc_target"
                            ),
                            targets
                        ))
                    },
                    section_maxima=(
                        pattern["value"]["questions_and_max_marks"]
                    ),
                    goal_scope=profile
                )

    def get_goal_profile_html(self, profile, status=200):
        response = self.client.get(
            "/goals",
            query_string={"profile": profile}
        )

        self.assertEqual(response.status_code, status)

        return response.get_data(as_text=True)

    def test_goal_profiles_default_and_navigation(self):
        html = self.get_goals_html()

        links = []

        class ProfileLinks(HTMLParser):

            def handle_starttag(self, tag, attrs):

                attrs = dict(attrs)

                if tag == "a" and "data-goal-profile" in attrs:
                    links.append(attrs)

        parser = ProfileLinks()
        parser.feed(html)

        self.assertEqual(
            [
                item["data-goal-profile"]
                for item in links
            ],
            ["General", "Easy", "Medium", "Hard"]
        )

        for link in links:

            profile = link["data-goal-profile"]

            self.assertEqual(
                link["href"],
                "/goals?profile=" + profile
            )

            self.assertEqual(
                link.get("aria-current"),
                "page" if profile == "General" else None
            )

        self.assertIn('id="goals-form"', html)

        self.assertIn(
            'id="goal-history-heading"',
            html
        )

    def test_goal_profiles_display_independent_current_versions(self):
        fixtures = (
            ("General", (45, 8, 31, 32), 116),
            ("Easy", (55, 10, 35, 35), 135),
            ("Medium", (45, 8, 30, 32), 115),
            ("Hard", (40, 7, 26, 27), 100)
        )

        for profile, targets, _ in fixtures:

            self.seed_goal_profile(
                profile,
                (1, 1, 1, 1)
            )

            self.seed_goal_profile(
                profile,
                targets
            )

        before = self.db_path.read_bytes()

        for profile, targets, total in fixtures:

            with self.subTest(profile=profile):

                html = self.get_goal_profile_html(profile)

                self.assertIn(
                    f'<dd id="goals-total">{total}/150</dd>',
                    html
                )

                self.assertNotIn(
                    'id="goals-fallback"',
                    html
                )

                for code, target, maximum in zip(
                    ("lr", "ar", "qa", "varc"),
                    targets,
                    (60, 10, 40, 40)
                ):
                    self.assertIn(
                        f'<td id="goals-{code}-target">'
                        f'{target}/{maximum}</td>',
                        html
                    )

                if profile == "General":
                    self.assertIn('id="goals-form"', html)
                    self.assertIn('id="goal-history-table"', html)
                else:
                    self.assertNotIn('id="goals-profile-readonly"', html)
                    self.assertIn('id="goals-form"', html)
                    self.assertIn('id="goals-save"', html)
                    self.assertIn('id="goal-history-table"', html)
                    self.assertIn('js/goals_form.js', html)

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_goal_profiles_missing_specific_with_general_fallback(self):
        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        before = self.db_path.read_bytes()

        html = self.get_goal_profile_html("Hard")

        self.assertIn(
            '<dd id="goals-total">Not set</dd>',
            html
        )

        self.assertIn('id="goals-empty"', html)
        self.assertIn('id="goals-fallback"', html)

        self.assertIn(
            "General fallback: 116/150",
            html
        )

        self.assertIn(
            '<td id="goals-lr-target">—</td>',
            html
        )

        self.assertIn('id="goals-form"', html)

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_goal_profiles_missing_both_and_zero_targets(self):
        html = self.get_goal_profile_html("Easy")

        self.assertIn(
            '<dd id="goals-total">Not set</dd>',
            html
        )

        self.assertIn(
            'id="goals-no-fallback"',
            html
        )

        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        self.seed_goal_profile(
            "Easy",
            (0, 0, 0, 0)
        )

        html = self.get_goal_profile_html("Easy")

        self.assertIn(
            '<dd id="goals-total">0/150</dd>',
            html
        )

        self.assertIn(
            '<dd id="goals-percent">0.00%</dd>',
            html
        )

        self.assertNotIn(
            'id="goals-fallback"',
            html
        )

        self.assertNotIn(
            'id="goals-empty"',
            html
        )

        self.assertIn(
            '<td id="goals-lr-target">0/60</td>',
            html
        )

    def test_goal_profiles_recent_sample_matches_difficulty(self):
        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        self.seed_goal_profile(
            "Hard",
            (40, 7, 26, 27)
        )

        self.seed_history_mock(
            "Hard 1",
            difficulty="Hard",
            marks=(40, 7, 26, 27)
        )

        self.seed_history_mock(
            "Hard 2",
            difficulty="Hard",
            marks=(0, 0, 0, 0)
        )

        self.seed_history_mock(
            "Easy 1",
            difficulty="Easy",
            marks=(60, 10, 40, 40)
        )

        hard = self.get_goal_profile_html("Hard")

        self.assertIn(
            "Latest 2 of 2 mocks",
            hard
        )

        self.assertIn(
            "All institutes · Hard mocks only",
            hard
        )

        self.assertIn(
            '<td id="goals-lr-mean">20.00</td>',
            hard
        )

        self.assertIn(
            '<td id="goals-lr-gap">-20.00</td>',
            hard
        )

        general = self.get_goal_profile_html("General")

        self.assertIn(
            "Latest 3 of 3 mocks",
            general
        )

        self.assertIn(
            '<td id="goals-lr-mean">33.33</td>',
            general
        )

        self.assertIn(
            "All institutes and difficulties",
            general
        )

    def test_goal_profiles_invalid_query_rejected(self):
        before = self.db_path.read_bytes()

        for query in (
            {"profile": ""},
            {"profile": "hard"},
            {"profile": "Extreme"},
            [
                ("profile", "Easy"),
                ("profile", "Hard")
            ],
            [
                ("profile", "Hard"),
                ("profile", "Hard")
            ]
        ):
            with self.subTest(query=query):

                response = self.client.get(
                    "/goals",
                    query_string=query
                )

                self.assertEqual(
                    response.status_code,
                    400
                )

                self.assertIn(
                    "Invalid goal profile.",
                    response.get_data(as_text=True)
                )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_goal_profiles_reject_missing_or_conflicting_scope(self):

        self.seed_goal_profile("General", (45, 8, 31, 32))
        self.seed_goal_profile("Hard", (40, 7, 26, 27))

        data = self.goals_post_data()
        before = self.db_path.read_bytes()

        for path, fields in (
            ("/goals?profile=Hard", {}),
            ("/goals?profile=Easy", {}),
            ("/goals?profile=Hard&profile=General", {}),
            ("/goals", {"profile": "Hard"}),
            ("/goals", {"goal_scope": "Hard"}),
            ("/goals?profile=Hard", {"goal_scope": "Easy"}),
            ("/goals?profile=Hard", {"goal_scope": ""}),
            ("/goals?profile=Hard", {"goal_scope": ["Hard", "Hard"]}),
            ("/goals?profile=Hard", {"goal_scope": "Extreme"}),
            (
                "/goals?profile=Hard",
                {"goal_scope": "Hard", "profile": "Hard"}
            )
        ):

            with self.subTest(path=path, fields=fields):

                response = self.client.post(
                    path,
                    data={**data, **fields}
                )

                self.assertEqual(response.status_code, 400)
                self.assertEqual(self.db_path.read_bytes(), before)

    def test_goal_profiles_general_saving_still_works(self):
        self.seed_goal_profile(
            "Hard",
            (40, 7, 26, 27)
        )

        response = self.client.post(
            "/goals",
            data=self.goals_post_data()
        )

        self.assertEqual(response.status_code, 303)

        self.assertEqual(
            response.headers["Location"],
            "/goals"
        )

        with closing(connect_db(self.db_path)) as conn:

            general = get_current_goals(
                conn,
                goal_scope="General"
            )

            hard = get_current_goals(
                conn,
                goal_scope="Hard"
            )

        self.assertEqual(general["lr_target"], 50)
        self.assertEqual(hard["lr_target"], 40)

    def test_goal_profiles_theme_preserves_selected_profile(self):
        response = self.client.get(
            "/goals?profile=Hard"
        )

        self.assertEqual(response.status_code, 200)

        page = SettingsParser()

        page.feed(
            response.get_data(as_text=True)
        )

        self.assertEqual(
            page.return_query.get("return_goal_profile"),
            ["Hard"]
        )

        before = self.db_path.read_bytes()

        response = self.client.post(
            "/settings",
            data={
                "theme": "dark",
                "csrf_token": page.csrf_token,
                "return_to": "goals_page",
                "return_goal_profile": "Hard"
            }
        )

        self.assertEqual(response.status_code, 303)

        self.assertEqual(
            response.headers["Location"],
            "/goals?profile=Hard"
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_goal_profiles_reject_forged_theme_return_profile(self):
        page = SettingsParser()

        page.feed(self.get_goals_html())

        for destination, profile in (
            ("dashboard", "Hard"),
            ("goals_page", "Extreme"),
            ("goals_page", ""),
            ("goals_page", ["Easy", "Hard"])
        ):
            with self.subTest(
                destination=destination,
                profile=profile
            ):
                response = self.client.post(
                    "/settings",
                    data={
                        "theme": "dark",
                        "csrf_token": page.csrf_token,
                        "return_to": destination,
                        "return_goal_profile": profile
                    }
                )

                self.assertEqual(
                    response.status_code,
                    400
                )

                self.assertIn(
                    "Invalid return query.",
                    response.get_data(as_text=True)
                )

    def profile_goal_form(self, profile):

        page = GoalsFormParser()
        page.feed(self.get_goal_profile_html(profile))

        self.assertIn("goals-form", page.elements)

        return page

    def profile_goal_data(self, profile, targets):

        page = self.profile_goal_form(profile)

        return {
            "csrf_token": page.elements["goals-csrf-token"][1]["value"],
            "goal_scope": page.elements["goals-scope"][1]["value"],
            **dict(zip(
                (
                    "lr_target",
                    "ar_target",
                    "qa_target",
                    "varc_target"
                ),
                map(str, targets)
            ))
        }

    def profile_goal_versions(self, profile):

        from database import list_goal_versions

        with closing(connect_db(self.db_path)) as conn:

            return [
                dict(row)
                for row in list_goal_versions(
                    conn,
                    goal_scope=profile
                )
            ]

    def test_goal_profile_save_forms_and_prefill(self):

        self.seed_goal_profile("General", (45, 8, 31, 32))
        self.seed_goal_profile("Hard", (40, 7, 26, 27))

        before = self.db_path.read_bytes()

        for profile, targets in (
            ("General", (45, 8, 31, 32)),
            ("Easy", ("", "", "", "")),
            ("Medium", ("", "", "", "")),
            ("Hard", (40, 7, 26, 27))
        ):

            with self.subTest(profile=profile):

                page = self.profile_goal_form(profile)

                form = page.elements["goals-form"][1]
                scope = page.elements["goals-scope"][1]
                self.assertIn("goals-form-heading", page.elements)

                self.assertEqual(
                    page.elements["goals-form-heading"][0],
                    "h2"
                )

                self.assertEqual(form["method"], "post")

                self.assertEqual(
                    form["action"],
                    "/goals" if profile == "General"
                    else "/goals?profile=" + profile
                )

                self.assertEqual(scope["name"], "goal_scope")
                self.assertEqual(scope["type"], "hidden")
                self.assertEqual(scope["value"], profile)

                self.assertIn(
                    "disabled",
                    page.elements["goals-save"][1]
                )

                self.assertTrue(any(
                    item["src"].endswith("/js/goals_form.js")
                    for item in page.scripts
                ))

                for code, maximum, target in zip(
                    ("lr", "ar", "qa", "varc"),
                    (60, 10, 40, 40),
                    targets
                ):

                    field = page.elements[f"{code}_target"][1]

                    self.assertEqual(field["value"], str(target))
                    self.assertEqual(field["min"], "0")
                    self.assertEqual(field["max"], str(maximum))
                    self.assertIn("data-goal-target", field)

        self.assertEqual(self.db_path.read_bytes(), before)

    def test_goal_profile_save_independent_profiles(self):

        self.seed_history_mock("Original mock")

        with closing(connect_db(self.db_path)) as conn:

            original_mocks = [
                dict(row)
                for row in list_mocks(conn)
            ]

        fixtures = (
            ("General", (45, 8, 31, 32)),
            ("Easy", (55, 10, 35, 35)),
            ("Medium", (45, 8, 30, 32)),
            ("Hard", (40, 7, 26, 27))
        )

        for profile, targets in fixtures:

            with self.subTest(profile=profile):

                response = self.client.post(
                    "/goals?profile=" + profile,
                    data=self.profile_goal_data(profile, targets)
                )

                self.assertEqual(response.status_code, 303)

                self.assertEqual(
                    response.headers["Location"],
                    "/goals" if profile == "General"
                    else "/goals?profile=" + profile
                )

                html = self.get_goal_profile_html(profile)

                self.assertIn("Goals saved successfully.", html)

                self.assertIn(
                    f'<dd id="goals-total">{sum(targets)}/150</dd>',
                    html
                )

        for profile, targets in fixtures:

            versions = self.profile_goal_versions(profile)

            self.assertEqual(len(versions), 1)

            self.assertEqual(
                tuple(
                    versions[0][f"{code}_target"]
                    for code in ("lr", "ar", "qa", "varc")
                ),
                targets
            )

        with closing(connect_db(self.db_path)) as conn:

            self.assertEqual(
                [dict(row) for row in list_mocks(conn)],
                original_mocks
            )

    def test_goal_profile_save_immutable_versions(self):

        self.seed_goal_profile("General", (45, 8, 31, 32))
        self.seed_goal_profile("Easy", (55, 10, 35, 35))
        self.seed_goal_profile("Hard", (40, 7, 26, 27))

        general = self.profile_goal_versions("General")
        easy = self.profile_goal_versions("Easy")
        original = self.profile_goal_versions("Hard")

        for targets in (
            (42, 7, 26, 27),
            (42, 7, 26, 27)
        ):

            response = self.client.post(
                "/goals?profile=Hard",
                data=self.profile_goal_data("Hard", targets)
            )

            self.assertEqual(response.status_code, 303)

        hard = self.profile_goal_versions("Hard")

        self.assertEqual(len(hard), 3)
        self.assertEqual(len({row["id"] for row in hard}), 3)
        self.assertEqual(hard[-1], original[0])

        self.assertEqual(
            [row["lr_target"] for row in hard],
            [42, 42, 40]
        )

        self.assertEqual(
            self.profile_goal_versions("General"),
            general
        )

        self.assertEqual(
            self.profile_goal_versions("Easy"),
            easy
        )

    def test_goal_profile_save_zero_and_maximum(self):

        self.seed_goal_profile("General", (45, 8, 31, 32))

        for targets, total, percent in (
            ((0, 0, 0, 0), 0, "0.00%"),
            ((60, 10, 40, 40), 150, "100.00%")
        ):

            response = self.client.post(
                "/goals?profile=Medium",
                data=self.profile_goal_data("Medium", targets)
            )

            self.assertEqual(response.status_code, 303)

            html = self.get_goal_profile_html("Medium")

            self.assertIn(
                f'<dd id="goals-total">{total}/150</dd>',
                html
            )

            self.assertIn(
                f'<dd id="goals-percent">{percent}</dd>',
                html
            )

            self.assertNotIn('id="goals-fallback"', html)

        self.assertEqual(
            len(self.profile_goal_versions("Medium")),
            2
        )

        self.assertEqual(
            len(self.profile_goal_versions("General")),
            1
        )

    def test_goal_profile_save_invalid_targets_preserve_profile(self):

        self.seed_goal_profile("Hard", (40, 7, 26, 27))

        data = self.profile_goal_data(
            "Hard",
            (42, 8, 28, 29)
        )

        before = self.db_path.read_bytes()

        for code, maximum in (
            ("lr", 60),
            ("ar", 10),
            ("qa", 40),
            ("varc", 40)
        ):

            field = f"{code}_target"

            for value in (
                "-1",
                str(maximum + 1),
                "1.5",
                "1e1",
                "",
                "abc",
                " 1",
                "١"
            ):

                with self.subTest(field=field, value=value):

                    response = self.client.post(
                        "/goals?profile=Hard",
                        data={**data, field: value}
                    )

                    self.assertEqual(response.status_code, 400)

                    html = response.get_data(as_text=True)

                    self.assertIn(
                        "must be a whole number",
                        html
                    )

                    self.assertIn(
                        '<dd id="goals-total">100/150</dd>',
                        html
                    )

                    page = GoalsFormParser()
                    page.feed(html)

                    self.assertEqual(
                        page.elements["goals-form"][1]["action"],
                        "/goals?profile=Hard"
                    )

                    self.assertEqual(
                        page.elements[field][1]["value"],
                        value
                    )

                    self.assertEqual(
                        self.db_path.read_bytes(),
                        before
                    )

            missing = dict(data)
            missing.pop(field)

            for invalid in (
                missing,
                {**data, field: ["1", "2"]}
            ):

                response = self.client.post(
                    "/goals?profile=Hard",
                    data=invalid
                )

                self.assertEqual(response.status_code, 400)

                self.assertIn(
                    "exactly one value",
                    response.get_data(as_text=True)
                )

                self.assertEqual(
                    self.db_path.read_bytes(),
                    before
                )

    def test_goal_profile_save_invalid_csrf(self):

        self.seed_goal_profile("Easy", (55, 10, 35, 35))

        data = self.profile_goal_data(
            "Easy",
            (50, 9, 34, 35)
        )

        before = self.db_path.read_bytes()

        missing = dict(data)
        missing.pop("csrf_token")

        for invalid in (
            missing,
            {**data, "csrf_token": "invalid"},
            {
                **data,
                "csrf_token": [
                    data["csrf_token"],
                    data["csrf_token"]
                ]
            }
        ):

            response = self.client.post(
                "/goals?profile=Easy",
                data=invalid
            )

            self.assertEqual(response.status_code, 403)

            html = response.get_data(as_text=True)

            self.assertIn("Invalid form token", html)

            self.assertIn(
                '<dd id="goals-total">135/150</dd>',
                html
            )

            page = GoalsFormParser()
            page.feed(html)

            self.assertEqual(
                page.elements["goals-scope"][1]["value"],
                "Easy"
            )

            self.assertEqual(
                self.db_path.read_bytes(),
                before
            )

    def test_goal_profile_save_failed_write_rolls_back(self):

        from database import save_goals

        self.seed_goal_profile("Hard", (40, 7, 26, 27))

        data = self.profile_goal_data(
            "Hard",
            (42, 8, 28, 29)
        )

        before = self.db_path.read_bytes()

        def fail_after_insert(conn, targets, **kwargs):

            save_goals(conn, targets, **kwargs)

            raise sqlite3.OperationalError(
                "synthetic write failure"
            )

        with patch(
            "app.save_goals",
            side_effect=fail_after_insert
        ):

            response = self.client.post(
                "/goals?profile=Hard",
                data=data
            )

        self.assertEqual(response.status_code, 503)

        html = response.get_data(as_text=True)

        self.assertIn(
            "Unable to save goals. Please try again.",
            html
        )

        self.assertNotIn("synthetic write failure", html)

        self.assertIn(
            '<dd id="goals-total">100/150</dd>',
            html
        )

        page = GoalsFormParser()
        page.feed(html)

        self.assertEqual(
            page.elements["goals-scope"][1]["value"],
            "Hard"
        )

        self.assertEqual(
            page.elements["lr_target"][1]["value"],
            "42"
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_goal_profile_save_message_and_refresh(self):

        response = self.client.post(
            "/goals?profile=Hard",
            data=self.profile_goal_data(
                "Hard",
                (40, 7, 26, 27)
            )
        )

        self.assertEqual(response.status_code, 303)

        self.assertNotIn(
            "Goals saved successfully.",
            self.get_goal_profile_html("Easy")
        )

        self.assertIn(
            "Goals saved successfully.",
            self.get_goal_profile_html("Hard")
        )

        self.assertNotIn(
            "Goals saved successfully.",
            self.get_goal_profile_html("Hard")
        )

        self.assertEqual(
            len(self.profile_goal_versions("Hard")),
            1
        )

    def test_goal_profile_save_survives_restart(self):

        response = self.client.post(
            "/goals?profile=Medium",
            data=self.profile_goal_data(
                "Medium",
                (45, 8, 30, 32)
            )
        )

        self.assertEqual(response.status_code, 303)

        self.app = create_app(
            db_path=self.db_path,
            knowledge_dir=self.knowledge_dir,
            settings_path=self.settings_path
        )

        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

        html = self.get_goal_profile_html("Medium")

        self.assertIn(
            '<dd id="goals-total">115/150</dd>',
            html
        )

        self.assertNotIn(
            "Goals saved successfully.",
            html
        )

        self.assertEqual(
            len(self.profile_goal_versions("Medium")),
            1
        )

        self.assertEqual(
            self.profile_goal_versions("General"),
            []
        )

    def test_goal_profile_history_independent_versions(self):

        fixtures = {
            "General": [(45, 8, 31, 32)],
            "Easy": [
                (55, 10, 35, 35),
                (0, 0, 0, 0),
                (60, 10, 40, 40)
            ],
            "Medium": [(45, 8, 30, 32)],
            "Hard": [
                (40, 7, 26, 27),
                (42, 7, 26, 27)
            ]
        }

        for profile, targets_list in fixtures.items():

            for targets in targets_list:
                self.seed_goal_profile(profile, targets)

        before = self.db_path.read_bytes()

        for profile, targets_list in fixtures.items():

            with self.subTest(profile=profile):

                html = self.get_goal_profile_html(profile)
                page = self.parse_goal_history(html)

                versions = self.profile_goal_versions(profile)
                count = len(targets_list)

                heading = (
                    "Goal history" if profile == "General"
                    else f"{profile} goal history"
                )

                self.assertIn(
                    f'<h2 id="goal-history-heading">{heading}</h2>',
                    html
                )

                self.assertIn(
                    f'{count} saved version{"s" if count != 1 else ""}',
                    html
                )

                self.assertNotIn(
                    'id="goal-history-empty"',
                    html
                )

                expected = []

                for index, (version, targets) in enumerate(
                    zip(versions, reversed(targets_list))
                ):

                    total = sum(targets)

                    expected.append((
                        version["id"],
                        [
                            f"#{version['id']}",
                            version["effective_at"],
                            *map(str, targets),
                            f"{total}/150",
                            f"{100 * total / 150:.2f}%",
                            "Current" if index == 0 else "Previous"
                        ]
                    ))

                self.assertEqual(len(page.rows), count)
                self.assertEqual(page.rows, expected)
                self.assertEqual(page.controls, [])

                self.assertIn(
                    f'<dd id="goals-total">{sum(targets_list[-1])}/150</dd>',
                    html
                )

        self.assertEqual(self.db_path.read_bytes(), before)

    def test_goal_profile_history_empty_and_fallback(self):

        for profile in (
            "General",
            "Easy",
            "Medium",
            "Hard"
        ):

            html = self.get_goal_profile_html(profile)

            self.assertIn('id="goal-history-heading"', html)
            self.assertIn('id="goal-history-empty"', html)
            self.assertIn("0 saved versions", html)
            self.assertIn("No saved goal versions yet.", html)
            self.assertNotIn('id="goal-history-table"', html)

        self.seed_goal_profile("General", (45, 8, 31, 32))

        before = self.db_path.read_bytes()

        for profile in ("Easy", "Medium", "Hard"):

            html = self.get_goal_profile_html(profile)

            self.assertIn(
                "General fallback: 116/150",
                html
            )

            self.assertIn(
                '<dd id="goals-total">Not set</dd>',
                html
            )

            self.assertIn("0 saved versions", html)
            self.assertIn('id="goal-history-empty"', html)
            self.assertNotIn('id="goal-history-table"', html)

        self.assertEqual(self.db_path.read_bytes(), before)

    def test_goal_profile_history_timestamp_and_id_order(self):

        first = self.seed_goal_profile(
            "Hard",
            (40, 7, 26, 27)
        )

        second = self.seed_goal_profile(
            "Hard",
            (42, 7, 26, 27)
        )

        third = self.seed_goal_profile(
            "Hard",
            (44, 8, 28, 28)
        )

        self.seed_goal_profile(
            "Easy",
            (55, 10, 35, 35)
        )

        # Control timestamps in the isolated test database only.
        with closing(connect_db(self.db_path)) as conn:

            with conn:

                conn.execute(
                    "UPDATE goals SET effective_at = ? WHERE id IN (?, ?)",
                    (
                        "2026-01-02T12:00:00+00:00",
                        first,
                        second
                    )
                )

                conn.execute(
                    "UPDATE goals SET effective_at = ? WHERE id = ?",
                    (
                        "2026-01-01T12:00:00+00:00",
                        third
                    )
                )

        before = self.db_path.read_bytes()

        html = self.get_goal_profile_html("Hard")
        page = self.parse_goal_history(html)

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [second, first, third]
        )

        self.assertEqual(
            [cells[-1] for _, cells in page.rows],
            ["Current", "Previous", "Previous"]
        )

        self.assertIn(
            '<dd id="goals-total">102/150</dd>',
            html
        )

        self.assertEqual(self.db_path.read_bytes(), before)

    def test_goal_profile_history_read_only(self):

        old_id = self.seed_goal_profile(
            "Hard",
            (40, 7, 26, 27)
        )

        current_id = self.seed_goal_profile(
            "Hard",
            (42, 7, 26, 27)
        )

        foreign_id = self.seed_goal_profile(
            "Easy",
            (55, 10, 35, 35)
        )

        self.seed_history_mock("Original mock")

        before = self.db_path.read_bytes()

        for requested_id in (
            old_id,
            foreign_id,
            999999
        ):

            response = self.client.get(
                "/goals",
                query_string={
                    "profile": "Hard",
                    "goal_id": str(requested_id)
                }
            )

            self.assertEqual(response.status_code, 200)

            html = response.get_data(as_text=True)
            page = self.parse_goal_history(html)

            self.assertEqual(
                [row_id for row_id, _ in page.rows],
                [current_id, old_id]
            )

            self.assertEqual(page.controls, [])

            self.assertEqual(
                [cells[-1] for _, cells in page.rows],
                ["Current", "Previous"]
            )

            self.assertIn(
                '<dd id="goals-total">102/150</dd>',
                html
            )

            form = GoalsFormParser()
            form.feed(html)

            self.assertEqual(
                form.elements["lr_target"][1]["value"],
                "42"
            )

        self.assertEqual(self.db_path.read_bytes(), before)

    def test_goal_profile_history_updates_after_save(self):

        old_id = self.seed_goal_profile(
            "Hard",
            (40, 7, 26, 27)
        )

        self.seed_goal_profile("General", (45, 8, 31, 32))
        self.seed_goal_profile("Easy", (55, 10, 35, 35))
        self.seed_goal_profile("Medium", (45, 8, 30, 32))

        others = {
            profile: self.profile_goal_versions(profile)
            for profile in ("General", "Easy", "Medium")
        }

        response = self.client.post(
            "/goals?profile=Hard",
            data=self.profile_goal_data(
                "Hard",
                (42, 7, 26, 27)
            )
        )

        self.assertEqual(response.status_code, 303)

        self.assertEqual(
            response.headers["Location"],
            "/goals?profile=Hard"
        )

        html = self.get_goal_profile_html("Hard")
        page = self.parse_goal_history(html)

        self.assertIn("Goals saved successfully.", html)
        self.assertIn("2 saved versions", html)

        self.assertEqual(len(page.rows), 2)
        self.assertNotEqual(page.rows[0][0], old_id)
        self.assertEqual(page.rows[1][0], old_id)

        self.assertEqual(
            page.rows[0][1][2:],
            [
                "42", "7", "26", "27",
                "102/150", "68.00%", "Current"
            ]
        )

        self.assertEqual(
            page.rows[1][1][2:],
            [
                "40", "7", "26", "27",
                "100/150", "66.67%", "Previous"
            ]
        )

        refreshed = self.parse_goal_history(
            self.get_goal_profile_html("Hard")
        )

        self.assertEqual(refreshed.rows, page.rows)

        for profile, versions in others.items():

            self.assertEqual(
                self.profile_goal_versions(profile),
                versions
            )

            other_page = self.parse_goal_history(
                self.get_goal_profile_html(profile)
            )

            self.assertEqual(
                [row_id for row_id, _ in other_page.rows],
                [version["id"] for version in versions]
            )

    def test_goal_profile_history_unchanged_after_invalid_save(self):

        self.seed_goal_profile("Hard", (40, 7, 26, 27))
        self.seed_goal_profile("General", (45, 8, 31, 32))

        page_before = self.parse_goal_history(
            self.get_goal_profile_html("Hard")
        )

        data = self.profile_goal_data(
            "Hard",
            (61, 7, 26, 27)
        )

        before = self.db_path.read_bytes()

        response = self.client.post(
            "/goals?profile=Hard",
            data=data
        )

        self.assertEqual(response.status_code, 400)

        html = response.get_data(as_text=True)

        self.assertIn(
            "must be a whole number",
            html
        )

        self.assertIn(
            '<dd id="goals-total">100/150</dd>',
            html
        )

        page_after = self.parse_goal_history(html)

        self.assertEqual(
            page_after.rows,
            page_before.rows
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_goal_profile_history_theme_preserves_scope(self):

        self.seed_goal_profile("Hard", (40, 7, 26, 27))
        self.seed_goal_profile("Easy", (55, 10, 35, 35))

        html = self.get_goal_profile_html("Hard")
        original = self.parse_goal_history(html)

        before = self.db_path.read_bytes()

        for theme in (
            "light",
            "dark",
            "high-contrast-light",
            "high-contrast-dark"
        ):

            page = SettingsParser()

            page.feed(
                self.get_goal_profile_html("Hard")
            )

            response = self.client.post(
                "/settings",
                data={
                    "theme": theme,
                    "csrf_token": page.csrf_token,
                    "return_to": "goals_page",
                    "return_goal_profile": "Hard"
                }
            )

            self.assertEqual(response.status_code, 303)

            self.assertEqual(
                response.headers["Location"],
                "/goals?profile=Hard"
            )

            current = self.parse_goal_history(
                self.get_goal_profile_html("Hard")
            )

            self.assertEqual(current.rows, original.rows)

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_goal_profile_history_read_failure_recoverable(self):

        self.seed_goal_profile("Hard", (40, 7, 26, 27))

        before = self.db_path.read_bytes()

        with patch(
            "app.list_goal_versions",
            side_effect=sqlite3.OperationalError(
                "synthetic history failure"
            )
        ):

            html = self.get_goal_profile_html(
                "Hard",
                status=503
            )

        self.assertIn(
            "Unable to load goals. Please try again.",
            html
        )

        self.assertNotIn(
            "synthetic history failure",
            html
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

        recovered = self.parse_goal_history(
            self.get_goal_profile_html("Hard")
        )

        self.assertEqual(len(recovered.rows), 1)

        self.assertEqual(
            recovered.rows[0][1][-1],
            "Current"
        )

    def test_history_profile_specific_goals(self):

        fixtures = (
            (
                "Easy",
                (55, 10, 35, 35),
                (50, 9, 34, 35),
                [
                    "128/150",
                    "135/150 (Easy)",
                    "-7",
                    "94.81%"
                ]
            ),
            (
                "Medium",
                (45, 8, 30, 32),
                (43, 7, 28, 32),
                [
                    "110/150",
                    "115/150 (Medium)",
                    "-5",
                    "95.65%"
                ]
            ),
            (
                "Hard",
                (42, 7, 26, 27),
                (42, 8, 27, 28),
                [
                    "105/150",
                    "102/150 (Hard)",
                    "+3",
                    "102.94%"
                ]
            )
        )

        self.seed_goal_profile("General", (45, 8, 31, 32))

        expected = {}

        for profile, targets, marks, cells in fixtures:

            self.seed_goal_profile(profile, targets)

            mock_id = self.seed_history_mock(
                profile + " mock",
                difficulty=profile,
                marks=marks
            )

            expected[str(mock_id)] = cells

        before = self.db_path.read_bytes()

        page = self.parse_history_filters()

        self.assertEqual(
            page.summary["history-goal"],
            "General fallback goal: 116/150"
        )

        self.assertEqual(
            page.headers,
            [
                "Date",
                "Mock test",
                "Institute",
                "Difficulty",
                "Raw total",
                "Applicable goal",
                "Goal gap",
                "Attainment"
            ]
        )

        self.assertEqual(
            {
                row_id: cells[4:]
                for row_id, cells in page.rows
            },
            expected
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_history_profile_missing_and_general_fallback(self):

        easy = str(self.seed_history_mock(
            "Easy mock",
            difficulty="Easy"
        ))

        hard = str(self.seed_history_mock(
            "Hard mock",
            difficulty="Hard"
        ))

        page = self.parse_history_filters()

        self.assertEqual(
            dict(page.rows)[easy][4:],
            ["115/150", "—", "—", "—"]
        )

        self.seed_goal_profile("Hard", (40, 7, 26, 27))

        page = self.parse_history_filters()
        rows = dict(page.rows)

        self.assertEqual(
            rows[easy][4:],
            ["115/150", "—", "—", "—"]
        )

        self.assertEqual(
            rows[hard][4:],
            [
                "115/150",
                "100/150 (Hard)",
                "+15",
                "115.00%"
            ]
        )

        self.seed_goal_profile("General", (45, 8, 31, 32))

        before = self.db_path.read_bytes()

        rows = dict(
            self.parse_history_filters().rows
        )

        self.assertEqual(
            rows[easy][4:],
            [
                "115/150",
                "116/150 (General fallback)",
                "-1",
                "99.14%"
            ]
        )

        self.assertEqual(
            rows[hard][4:],
            [
                "115/150",
                "100/150 (Hard)",
                "+15",
                "115.00%"
            ]
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_history_profile_zero_targets_and_scores(self):

        self.seed_goal_profile("General", (45, 8, 31, 32))
        self.seed_goal_profile("Hard", (0, 0, 0, 0))

        positive = str(self.seed_history_mock(
            "Positive Hard",
            difficulty="Hard"
        ))

        hard_zero = str(self.seed_history_mock(
            "Zero Hard",
            difficulty="Hard",
            marks=(0, 0, 0, 0)
        ))

        medium_zero = str(self.seed_history_mock(
            "Zero Medium",
            difficulty="Medium",
            marks=(0, 0, 0, 0)
        ))

        before = self.db_path.read_bytes()

        rows = dict(
            self.parse_history_filters().rows
        )

        self.assertEqual(
            rows[positive][4:],
            [
                "115/150",
                "0/150 (Hard)",
                "+115",
                "—"
            ]
        )

        self.assertEqual(
            rows[hard_zero][4:],
            [
                "0/150",
                "0/150 (Hard)",
                "0",
                "—"
            ]
        )

        self.assertEqual(
            rows[medium_zero][4:],
            [
                "0/150",
                "116/150 (General fallback)",
                "-116",
                "0.00%"
            ]
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_history_profile_latest_goals_update_only_applicable_rows(self):

        self.seed_goal_profile("General", (45, 8, 31, 32))
        self.seed_goal_profile("Hard", (40, 7, 26, 27))

        easy = str(self.seed_history_mock(
            "Easy mock",
            difficulty="Easy"
        ))

        hard = str(self.seed_history_mock(
            "Hard mock",
            difficulty="Hard"
        ))

        before = self.read_integration_mocks()

        hard_versions = self.profile_goal_versions("Hard")

        self.seed_goal_profile("General", (50, 10, 35, 35))

        rows = dict(
            self.parse_history_filters().rows
        )

        self.assertEqual(
            rows[easy][4:],
            [
                "115/150",
                "130/150 (General fallback)",
                "-15",
                "88.46%"
            ]
        )

        self.assertEqual(
            rows[hard][4:],
            [
                "115/150",
                "100/150 (Hard)",
                "+15",
                "115.00%"
            ]
        )

        self.seed_goal_profile("Hard", (42, 7, 26, 27))

        rows = dict(
            self.parse_history_filters().rows
        )

        self.assertEqual(
            rows[easy][4:],
            [
                "115/150",
                "130/150 (General fallback)",
                "-15",
                "88.46%"
            ]
        )

        self.assertEqual(
            rows[hard][4:],
            [
                "115/150",
                "102/150 (Hard)",
                "+13",
                "112.75%"
            ]
        )

        self.assertEqual(
            self.profile_goal_versions("Hard")[1:],
            hard_versions
        )

        self.assertEqual(
            self.read_integration_mocks(),
            before
        )

    def test_history_profile_filters_preserve_goals_and_raw_sort(self):

        self.seed_goal_profile("Easy", (55, 10, 35, 35))
        self.seed_goal_profile("Hard", (40, 7, 26, 27))

        easy = str(self.seed_history_mock(
            "Practice Easy",
            difficulty="Easy",
            marks=(50, 9, 34, 35)
        ))

        hard = str(self.seed_history_mock(
            "Practice Hard",
            difficulty="Hard",
            marks=(42, 8, 27, 28)
        ))

        self.seed_history_mock(
            "Other mock",
            difficulty="Easy",
            marks=(60, 10, 40, 40)
        )

        before = self.db_path.read_bytes()

        page = self.parse_history_filters({
            "q": "Practice",
            "sort": "highest"
        })

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [easy, hard]
        )

        self.assertEqual(
            page.summary["history-count"],
            "Showing 2 of 3 results"
        )

        self.assertEqual(
            dict(page.rows)[easy][4:],
            [
                "128/150",
                "135/150 (Easy)",
                "-7",
                "94.81%"
            ]
        )

        self.assertEqual(
            dict(page.rows)[hard][4:],
            [
                "105/150",
                "100/150 (Hard)",
                "+5",
                "105.00%"
            ]
        )

        page = self.parse_history_filters({
            "q": "Practice",
            "difficulty": "Hard",
            "sort": "lowest"
        })

        self.assertEqual(
            [row_id for row_id, _ in page.rows],
            [hard]
        )

        self.assertEqual(
            page.rows[0][1][5],
            "100/150 (Hard)"
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_history_profile_comparison_selection_preserved(self):

        self.seed_goal_profile("General", (45, 8, 31, 32))
        self.seed_goal_profile("Easy", (55, 10, 35, 35))
        self.seed_goal_profile("Hard", (40, 7, 26, 27))

        easy = self.seed_history_mock(
            "Easy mock",
            difficulty="Easy"
        )

        hard = self.seed_history_mock(
            "Hard mock",
            difficulty="Hard"
        )

        before = self.db_path.read_bytes()

        response = self.get_comparison([easy, hard])

        self.assertEqual(response.status_code, 200)

        html = response.get_data(as_text=True)

        self.assertNotIn(
            "Comparison goal metrics currently use the General goal.",
            html
        )

        page = HistoryComparisonParser()
        page.feed(html)

        self.assertEqual(
            {
                choice["value"]
                for choice in page.choices
                if "checked" in choice
            },
            {str(easy), str(hard)}
        )

        self.assertEqual(
            page.values["comparison-total-change"],
            "0"
        )

        self.assertEqual(
            page.values["comparison-a-target"],
            "135/150"
        )

        self.assertEqual(
            page.values["comparison-b-target"],
            "100/150"
        )

        history = HistoryParser()
        history.feed(html)

        self.assertEqual(
            dict(history.rows)[str(easy)][5],
            "135/150 (Easy)"
        )

        self.assertEqual(
            dict(history.rows)[str(hard)][5],
            "100/150 (Hard)"
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_history_profile_loading_and_evaluation_failure(self):

        self.seed_history_mock("Original mock")

        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        before = self.db_path.read_bytes()

        for function, error in (
            (
                "get_current_goals",
                sqlite3.OperationalError("synthetic failure")
            ),
            (
                "evaluate_mock_goal",
                ValueError("synthetic failure")
            )
        ):

            with self.subTest(function=function):

                with patch(
                    "app." + function,
                    side_effect=error,
                    create=True
                ):

                    response = self.client.get("/mocks")

                self.assertEqual(
                    response.status_code,
                    503
                )

                html = response.get_data(as_text=True)

                self.assertIn(
                    "Unable to load mock history. Please try again.",
                    html
                )

                self.assertNotIn(
                    "synthetic failure",
                    html
                )

                self.assertEqual(
                    self.db_path.read_bytes(),
                    before
                )

        self.assertEqual(
            len(self.parse_history_filters().rows),
            1
        )

    def test_history_profile_theme_preserves_evaluations(self):

        self.seed_goal_profile("Hard", (40, 7, 26, 27))
        self.seed_goal_profile("General", (45, 8, 31, 32))

        self.seed_history_mock(
            "Hard mock",
            difficulty="Hard"
        )

        self.seed_history_mock(
            "Easy mock",
            difficulty="Easy"
        )

        query = {
            "difficulty": "Hard",
            "sort": "highest"
        }

        original = self.parse_history_filters(query)

        before = self.db_path.read_bytes()

        response = self.client.get(
            "/mocks",
            query_string=query
        )

        page = SettingsParser()
        page.feed(response.get_data(as_text=True))

        response = self.client.post(
            "/settings",
            data={
                "theme": "dark",
                "csrf_token": page.csrf_token,
                "return_to": page.return_destinations[0],
                **{
                    name: values[0]
                    for name, values in page.return_query.items()
                }
            }
        )

        self.assertEqual(response.status_code, 303)

        result = self.client.get(
            response.headers["Location"]
        )

        self.assertEqual(result.status_code, 200)

        current = HistoryFilterParser()
        current.feed(result.get_data(as_text=True))

        self.assertEqual(
            current.rows,
            original.rows
        )

        self.assertEqual(
            current.selected["difficulty"],
            "Hard"
        )

        self.assertEqual(
            current.selected["sort"],
            "highest"
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_mock_detail_profile_specific_goals(self):

        self.seed_goal_profile("General", (45, 8, 31, 32))

        fixtures = (
            (
                "Easy",
                (55, 10, 35, 35),
                (50, 9, 34, 35),
                (
                    "128/150",
                    "85.33%",
                    "135/150",
                    "-7",
                    "94.81%"
                ),
                (
                    ("-5", "90.91%"),
                    ("-1", "90.00%"),
                    ("-1", "97.14%"),
                    ("0", "100.00%")
                )
            ),
            (
                "Medium",
                (45, 8, 30, 32),
                (43, 7, 28, 32),
                (
                    "110/150",
                    "73.33%",
                    "115/150",
                    "-5",
                    "95.65%"
                ),
                (
                    ("-2", "95.56%"),
                    ("-1", "87.50%"),
                    ("-2", "93.33%"),
                    ("0", "100.00%")
                )
            ),
            (
                "Hard",
                (42, 7, 26, 27),
                (42, 8, 27, 28),
                (
                    "105/150",
                    "70.00%",
                    "102/150",
                    "+3",
                    "102.94%"
                ),
                (
                    ("0", "100.00%"),
                    ("+1", "114.29%"),
                    ("+1", "103.85%"),
                    ("+1", "103.70%")
                )
            )
        )

        cases = []

        for profile, targets, marks, overall, metrics in fixtures:

            self.seed_goal_profile(profile, targets)

            mock_id = self.seed_history_mock(
                profile + " mock",
                difficulty=profile,
                marks=marks
            )

            cases.append(
                (mock_id, profile, targets, marks, overall, metrics)
            )

        before = self.db_path.read_bytes()

        for mock_id, profile, targets, marks, overall, metrics in cases:

            with self.subTest(profile=profile):

                page = self.parse_mock_detail(mock_id)

                self.assertEqual(
                    page.values["detail-goal-scope"],
                    profile
                )

                for field, value in zip(
                    ("total", "percent", "target", "gap", "attainment"),
                    overall
                ):

                    self.assertEqual(
                        page.values[f"detail-{field}"],
                        value
                    )

                for code, maximum, score, target, pair in zip(
                    ("lr", "ar", "qa", "varc"),
                    (60, 10, 40, 40),
                    marks,
                    targets,
                    metrics
                ):

                    gap, attainment = pair

                    self.assertEqual(
                        page.values[f"detail-{code}-score"],
                        f"{score}/{maximum}"
                    )

                    self.assertEqual(
                        page.progress[f"detail-{code}-progress"],
                        (str(score), str(maximum))
                    )

                    self.assertEqual(
                        page.values[f"detail-{code}-target"],
                        str(target)
                    )

                    self.assertEqual(
                        page.values[f"detail-{code}-gap"],
                        gap
                    )

                    self.assertEqual(
                        page.values[f"detail-{code}-attainment"],
                        attainment
                    )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_mock_detail_profile_missing_and_general_fallback(self):

        mock_id = self.seed_history_mock(
            "Hard mock",
            difficulty="Hard"
        )

        self.seed_goal_profile("Easy", (55, 10, 35, 35))

        page = self.parse_mock_detail(mock_id)

        self.assertEqual(
            page.values["detail-goal-scope"],
            "Not set"
        )

        self.assertEqual(
            page.values["detail-target"],
            "Not set"
        )

        self.assertEqual(page.values["detail-gap"], "—")
        self.assertEqual(page.values["detail-attainment"], "—")

        for code in ("lr", "ar", "qa", "varc"):

            for field in ("target", "gap", "attainment"):

                self.assertEqual(
                    page.values[f"detail-{code}-{field}"],
                    "—"
                )

        self.seed_goal_profile("General", (45, 8, 31, 32))

        before = self.db_path.read_bytes()

        page = self.parse_mock_detail(mock_id)

        self.assertEqual(
            page.values["detail-goal-scope"],
            "General fallback"
        )

        self.assertEqual(page.values["detail-target"], "116/150")
        self.assertEqual(page.values["detail-gap"], "-1")
        self.assertEqual(page.values["detail-attainment"], "99.14%")

        self.assertEqual(page.values["detail-qa-target"], "31")
        self.assertEqual(page.values["detail-qa-gap"], "-1")
        self.assertEqual(page.values["detail-qa-attainment"], "96.77%")

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_mock_detail_profile_zero_and_partial_targets(self):

        mock_id = self.seed_history_mock(
            "Hard mock",
            difficulty="Hard"
        )

        self.seed_goal_profile("General", (45, 8, 31, 32))
        self.seed_goal_profile("Hard", (40, 0, 26, 27))

        page = self.parse_mock_detail(mock_id)

        self.assertEqual(page.values["detail-goal-scope"], "Hard")
        self.assertEqual(page.values["detail-target"], "93/150")
        self.assertEqual(page.values["detail-gap"], "+22")
        self.assertEqual(page.values["detail-attainment"], "123.66%")

        self.assertEqual(page.values["detail-ar-target"], "0")
        self.assertEqual(page.values["detail-ar-gap"], "+8")
        self.assertEqual(page.values["detail-ar-attainment"], "—")

        self.assertEqual(
            page.values["detail-lr-attainment"],
            "112.50%"
        )

        self.seed_goal_profile("Hard", (0, 0, 0, 0))

        before = self.db_path.read_bytes()

        page = self.parse_mock_detail(mock_id)

        self.assertEqual(page.values["detail-goal-scope"], "Hard")
        self.assertEqual(page.values["detail-target"], "0/150")
        self.assertEqual(page.values["detail-gap"], "+115")
        self.assertEqual(page.values["detail-attainment"], "—")

        for code, marks in zip(
            ("lr", "ar", "qa", "varc"),
            (45, 8, 30, 32)
        ):

            self.assertEqual(
                page.values[f"detail-{code}-target"],
                "0"
            )

            self.assertEqual(
                page.values[f"detail-{code}-gap"],
                f"+{marks}"
            )

            self.assertEqual(
                page.values[f"detail-{code}-attainment"],
                "—"
            )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_mock_detail_profile_zero_and_maximum_scores(self):

        self.seed_goal_profile("Hard", (42, 7, 26, 27))

        zero = self.seed_history_mock(
            "Zero score",
            difficulty="Hard",
            marks=(0, 0, 0, 0)
        )

        maximum = self.seed_history_mock(
            "Full score",
            difficulty="Hard",
            marks=(60, 10, 40, 40)
        )

        before = self.db_path.read_bytes()

        page = self.parse_mock_detail(zero)

        self.assertEqual(page.values["detail-total"], "0/150")
        self.assertEqual(page.values["detail-percent"], "0.00%")
        self.assertEqual(page.values["detail-gap"], "-102")
        self.assertEqual(page.values["detail-attainment"], "0.00%")

        for code in ("lr", "ar", "qa", "varc"):

            self.assertEqual(
                page.values[f"detail-{code}-attainment"],
                "0.00%"
            )

        page = self.parse_mock_detail(maximum)

        self.assertEqual(page.values["detail-total"], "150/150")
        self.assertEqual(page.values["detail-percent"], "100.00%")
        self.assertEqual(page.values["detail-gap"], "+48")
        self.assertEqual(page.values["detail-attainment"], "147.06%")
        self.assertEqual(page.values["detail-qa-attainment"], "153.85%")

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_mock_detail_profile_latest_goal_and_history_agreement(self):

        easy = self.seed_history_mock(
            "Easy mock",
            difficulty="Easy"
        )

        hard = self.seed_history_mock(
            "Hard mock",
            difficulty="Hard"
        )

        self.seed_goal_profile("General", (45, 8, 31, 32))
        self.seed_goal_profile("Hard", (40, 7, 26, 27))

        before = self.read_integration_mocks()

        self.seed_goal_profile("General", (50, 10, 35, 35))

        easy_page = self.parse_mock_detail(easy)
        hard_page = self.parse_mock_detail(hard)

        self.assertEqual(
            easy_page.values["detail-target"],
            "130/150"
        )

        self.assertEqual(
            easy_page.values["detail-attainment"],
            "88.46%"
        )

        self.assertEqual(
            hard_page.values["detail-target"],
            "100/150"
        )

        self.assertEqual(
            hard_page.values["detail-attainment"],
            "115.00%"
        )

        self.seed_goal_profile("Hard", (42, 7, 26, 27))

        rows = dict(
            self.parse_history_filters().rows
        )

        for mock_id in (easy, hard):

            detail = self.parse_mock_detail(mock_id).values

            self.assertEqual(
                rows[str(mock_id)][4:],
                [
                    detail["detail-total"],
                    f'{detail["detail-target"]} ({detail["detail-goal-scope"]})',
                    detail["detail-gap"],
                    detail["detail-attainment"]
                ]
            )

        self.assertEqual(
            self.parse_mock_detail(hard).values["detail-target"],
            "102/150"
        )

        self.assertEqual(
            self.read_integration_mocks(),
            before
        )

    def test_mock_detail_profile_resolves_after_difficulty_edit(self):

        mock_id = self.seed_history_mock(
            "Original mock",
            difficulty="Easy"
        )

        self.seed_goal_profile("Easy", (55, 10, 35, 35))
        self.seed_goal_profile("Hard", (40, 7, 26, 27))

        easy_versions = self.profile_goal_versions("Easy")
        hard_versions = self.profile_goal_versions("Hard")

        page = self.parse_mock_detail(mock_id)

        self.assertEqual(
            page.values["detail-goal-scope"],
            "Easy"
        )

        response = self.client.post(
            f"/mocks/{mock_id}/edit",
            data=self.edit_post_data(
                mock_id,
                difficulty="Hard"
            )
        )

        self.assertEqual(response.status_code, 303)

        self.assertEqual(
            response.headers["Location"],
            f"/mocks/{mock_id}"
        )

        page = self.parse_mock_detail(mock_id)

        self.assertEqual(page.values["detail-total"], "115/150")
        self.assertEqual(page.values["detail-difficulty"], "Hard")
        self.assertEqual(page.values["detail-goal-scope"], "Hard")
        self.assertEqual(page.values["detail-target"], "100/150")
        self.assertEqual(page.values["detail-gap"], "+15")
        self.assertEqual(page.values["detail-attainment"], "115.00%")

        self.assertEqual(
            self.profile_goal_versions("Easy"),
            easy_versions
        )

        self.assertEqual(
            self.profile_goal_versions("Hard"),
            hard_versions
        )

    def test_mock_detail_profile_cannot_be_overridden_by_query(self):

        mock_id = self.seed_history_mock(
            "Hard mock",
            difficulty="Hard"
        )

        old_id = self.seed_goal_profile(
            "Hard",
            (40, 7, 26, 27)
        )

        self.seed_goal_profile("Hard", (42, 7, 26, 27))

        foreign_id = self.seed_goal_profile(
            "Easy",
            (55, 10, 35, 35)
        )

        before = self.db_path.read_bytes()

        for goal_id in (old_id, foreign_id, 999999):

            response = self.client.get(
                f"/mocks/{mock_id}",
                query_string={
                    "profile": "Easy",
                    "goal_scope": "Easy",
                    "difficulty": "Easy",
                    "goal_id": str(goal_id)
                }
            )

            self.assertEqual(response.status_code, 200)

            page = MockDetailParser()
            page.feed(response.get_data(as_text=True))

            self.assertEqual(page.values["detail-difficulty"], "Hard")
            self.assertEqual(page.values["detail-goal-scope"], "Hard")
            self.assertEqual(page.values["detail-target"], "102/150")
            self.assertEqual(page.values["detail-gap"], "+13")
            self.assertEqual(page.values["detail-attainment"], "112.75%")

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_mock_detail_profile_theme_preserves_evaluation(self):

        mock_id = self.seed_history_mock(
            "Hard mock",
            difficulty="Hard"
        )

        self.seed_goal_profile("Hard", (40, 7, 26, 27))

        path = f"/mocks/{mock_id}"

        original = self.parse_mock_detail(mock_id)

        self.assertEqual(
            original.values["detail-goal-scope"],
            "Hard"
        )

        self.assertEqual(
            original.values["detail-attainment"],
            "115.00%"
        )

        before = self.db_path.read_bytes()

        for theme in (
            "dark",
            "high-contrast-light",
            "high-contrast-dark",
            "light"
        ):

            page = self.parse_settings_ui(path)

            response = self.client.post(
                "/settings",
                data={
                    "csrf_token": page.csrf_token,
                    "theme": theme,
                    "return_to": "mock_detail",
                    "return_mock_id": str(mock_id)
                }
            )

            self.assertEqual(response.status_code, 303)

            self.assertEqual(
                response.headers["Location"],
                path
            )

            current = self.parse_mock_detail(mock_id)

            self.assertEqual(
                current.values,
                original.values
            )

            self.assertEqual(
                current.progress,
                original.progress
            )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_mock_detail_profile_read_and_evaluation_failure(self):

        mock_id = self.seed_history_mock("Original mock")

        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        before = self.db_path.read_bytes()

        for function, error in (
            (
                "get_current_goals",
                sqlite3.OperationalError("synthetic failure")
            ),
            (
                "evaluate_mock_goal",
                ValueError("synthetic failure")
            )
        ):

            with self.subTest(function=function):

                with patch(
                    "app." + function,
                    side_effect=error
                ):

                    response = self.client.get(
                        f"/mocks/{mock_id}"
                    )

                self.assertEqual(response.status_code, 503)

                html = response.get_data(as_text=True)

                self.assertIn(
                    "Unable to load mock details. Please try again.",
                    html
                )

                self.assertNotIn(
                    "synthetic failure",
                    html
                )

                self.assertEqual(
                    self.db_path.read_bytes(),
                    before
                )

        page = self.parse_mock_detail(mock_id)

        self.assertEqual(
            page.values["detail-goal-scope"],
            "General fallback"
        )

        self.assertEqual(
            page.values["detail-attainment"],
            "99.14%"
        )

    def test_comparison_profile_cross_difficulty_metrics(self):

        self.seed_goal_profile("General", (45, 8, 31, 32))
        self.seed_goal_profile("Easy", (55, 10, 35, 35))
        self.seed_goal_profile("Hard", (42, 7, 26, 27))

        easy = self.seed_history_mock(
            "Easy mock",
            difficulty="Easy",
            marks=(50, 9, 34, 35)
        )

        hard = self.seed_history_mock(
            "Hard mock",
            difficulty="Hard",
            marks=(42, 8, 27, 28)
        )

        before = self.db_path.read_bytes()

        response = self.get_comparison([hard, easy])
        self.assertEqual(response.status_code, 200)

        page = HistoryComparisonParser()
        page.feed(response.get_data(as_text=True))

        expected = {
            "a-name": "Easy mock",
            "b-name": "Hard mock",
            "a-goal-scope": "Easy",
            "b-goal-scope": "Hard",
            "a-total": "128/150",
            "b-total": "105/150",
            "total-change": "-23",
            "a-percent": "85.33%",
            "b-percent": "70.00%",
            "pp-change": "-15.33 pp",
            "a-target": "135/150",
            "b-target": "102/150",
            "target-change": "-33",
            "a-goal-gap": "-7",
            "b-goal-gap": "+3",
            "gap-change": "+10",
            "a-attainment": "94.81%",
            "b-attainment": "102.94%",
            "attainment-change": "+8.13 pp"
        }

        for field, value in expected.items():
            self.assertEqual(
                page.values["comparison-" + field],
                value
            )

        section_expected = {
            "lr": (
                "50/60", "42/60", "-8 (-13.33 pp)",
                "55", "42", "-13",
                "-5", "0", "+5",
                "90.91%", "100.00%", "+9.09 pp"
            ),
            "ar": (
                "9/10", "8/10", "-1 (-10.00 pp)",
                "10", "7", "-3",
                "-1", "+1", "+2",
                "90.00%", "114.29%", "+24.29 pp"
            ),
            "qa": (
                "34/40", "27/40", "-7 (-17.50 pp)",
                "35", "26", "-9",
                "-1", "+1", "+2",
                "97.14%", "103.85%", "+6.70 pp"
            ),
            "varc": (
                "35/40", "28/40", "-7 (-17.50 pp)",
                "35", "27", "-8",
                "0", "+1", "+1",
                "100.00%", "103.70%", "+3.70 pp"
            )
        }

        fields = (
            "a-score", "b-score", "change",
            "a-target", "b-target", "target-change",
            "a-gap", "b-gap", "gap-change",
            "a-attainment", "b-attainment",
            "attainment-change"
        )

        for code, values in section_expected.items():
            for field, value in zip(fields, values):
                with self.subTest(section=code, field=field):
                    self.assertEqual(
                        page.values[f"comparison-{code}-{field}"],
                        value
                    )

        self.assertEqual(self.db_path.read_bytes(), before)


    def test_comparison_profile_missing_and_fallback(self):

        easy = self.seed_history_mock(
            "Easy mock", difficulty="Easy"
        )

        hard = self.seed_history_mock(
            "Hard mock", difficulty="Hard"
        )

        for configured in (False, True):

            if configured:
                self.seed_goal_profile(
                    "Easy", (55, 10, 35, 35)
                )

            page = HistoryComparisonParser()
            response = self.get_comparison([easy, hard])

            self.assertEqual(response.status_code, 200)
            page.feed(response.get_data(as_text=True))

            self.assertEqual(
                page.values["comparison-b-goal-scope"], "—"
            )
            self.assertEqual(
                page.values["comparison-b-target"], "—"
            )
            self.assertEqual(
                page.values["comparison-b-goal-gap"], "—"
            )
            self.assertEqual(
                page.values["comparison-b-attainment"], "—"
            )

            for field in (
                "target-change",
                "gap-change",
                "attainment-change"
            ):
                self.assertEqual(
                    page.values[f"comparison-{field}"], "—"
                )

            for code in ("lr", "ar", "qa", "varc"):
                for field in (
                    "b-target", "b-gap", "b-attainment",
                    "target-change", "gap-change",
                    "attainment-change"
                ):
                    self.assertEqual(
                        page.values[f"comparison-{code}-{field}"],
                        "—"
                    )

            self.assertEqual(
                page.values["comparison-a-target"],
                "135/150" if configured else "—"
            )

        self.seed_goal_profile(
            "General", (45, 8, 31, 32)
        )

        before = self.db_path.read_bytes()

        page = HistoryComparisonParser()
        response = self.get_comparison([easy, hard])

        self.assertEqual(response.status_code, 200)
        page.feed(response.get_data(as_text=True))

        expected = {
            "a-goal-scope": "Easy",
            "b-goal-scope": "General fallback",
            "a-target": "135/150",
            "b-target": "116/150",
            "target-change": "-19",
            "gap-change": "+19",
            "attainment-change": "+13.95 pp"
        }

        for field, value in expected.items():
            self.assertEqual(
                page.values[f"comparison-{field}"],
                value
            )

        self.assertEqual(self.db_path.read_bytes(), before)


    def test_comparison_profile_zero_targets_and_partial_sections(self):

        self.seed_goal_profile(
            "General", (45, 8, 31, 32)
        )

        self.seed_goal_profile("Easy", (0, 0, 0, 0))
        self.seed_goal_profile("Hard", (40, 0, 26, 27))

        easy = self.seed_history_mock(
            "Zero Easy",
            difficulty="Easy",
            marks=(0, 0, 0, 0)
        )

        hard = self.seed_history_mock(
            "Hard mock", difficulty="Hard"
        )

        before = self.db_path.read_bytes()

        response = self.get_comparison([easy, hard])
        self.assertEqual(response.status_code, 200)

        page = HistoryComparisonParser()
        page.feed(response.get_data(as_text=True))

        expected = {
            "a-goal-scope": "Easy",
            "a-target": "0/150",
            "a-goal-gap": "0",
            "a-attainment": "—",
            "b-target": "93/150",
            "b-goal-gap": "+22",
            "b-attainment": "123.66%",
            "target-change": "+93",
            "gap-change": "+22",
            "attainment-change": "—",
            "ar-a-target": "0",
            "ar-b-target": "0",
            "ar-a-gap": "0",
            "ar-b-gap": "+8",
            "ar-gap-change": "+8",
            "ar-a-attainment": "—",
            "ar-b-attainment": "—",
            "ar-attainment-change": "—",
            "lr-b-attainment": "112.50%"
        }

        for field, value in expected.items():
            self.assertEqual(
                page.values["comparison-" + field],
                value
            )

        self.assertEqual(self.db_path.read_bytes(), before)


    def test_comparison_profile_chronology_and_cross_institute(self):

        self.seed_goal_profile("Easy", (55, 10, 35, 35))
        self.seed_goal_profile("Hard", (40, 7, 26, 27))

        later = self.seed_history_mock(
            "Later Hard",
            test_date="2025-01-03",
            institute="Institute B",
            difficulty="Hard",
            marks=(42, 8, 27, 28)
        )

        earlier = self.seed_history_mock(
            "Earlier Easy",
            test_date="2025-01-01",
            institute="Institute A",
            difficulty="Easy",
            marks=(50, 9, 34, 35)
        )

        before = self.db_path.read_bytes()

        for ids in ([later, earlier], [earlier, later]):

            response = self.get_comparison(
                ids, sort="lowest"
            )

            self.assertEqual(response.status_code, 200)

            page = HistoryComparisonParser()
            page.feed(response.get_data(as_text=True))

            expected = {
                "a-name": "Earlier Easy",
                "b-name": "Later Hard",
                "a-goal-scope": "Easy",
                "b-goal-scope": "Hard",
                "total-change": "-23",
                "attainment-change": "+10.19 pp"
            }

            for field, value in expected.items():
                self.assertEqual(
                    page.values[f"comparison-{field}"],
                    value
                )

        self.assertEqual(self.db_path.read_bytes(), before)


    def test_comparison_profile_negative_and_zero_changes(self):

        self.seed_goal_profile("Hard", (40, 7, 26, 27))

        first = self.seed_history_mock(
            "First Hard", difficulty="Hard"
        )

        second = self.seed_history_mock(
            "Second Hard",
            difficulty="Hard",
            marks=(0, 0, 0, 0)
        )

        third = self.seed_history_mock(
            "Third Hard",
            difficulty="Hard",
            marks=(0, 0, 0, 0)
        )

        before = self.db_path.read_bytes()

        response = self.get_comparison([first, second])
        self.assertEqual(response.status_code, 200)

        page = HistoryComparisonParser()
        page.feed(response.get_data(as_text=True))

        expected = {
            "target-change": "0",
            "total-change": "-115",
            "gap-change": "-115",
            "b-attainment": "0.00%",
            "attainment-change": "-115.00 pp"
        }

        for field, value in expected.items():
            self.assertEqual(
                page.values[f"comparison-{field}"],
                value
            )

        response = self.get_comparison([second, third])
        self.assertEqual(response.status_code, 200)

        page = HistoryComparisonParser()
        page.feed(response.get_data(as_text=True))

        for field, value in (
            ("total-change", "0"),
            ("pp-change", "0.00 pp"),
            ("gap-change", "0"),
            ("attainment-change", "0.00 pp"),
            ("lr-change", "0 (0.00 pp)"),
            ("lr-attainment-change", "0.00 pp")
        ):
            self.assertEqual(
                page.values[f"comparison-{field}"],
                value
            )

        self.assertEqual(self.db_path.read_bytes(), before)


    def test_comparison_profile_current_versions_only(self):

        easy = self.seed_history_mock(
            "Easy mock", difficulty="Easy"
        )

        hard = self.seed_history_mock(
            "Hard mock", difficulty="Hard"
        )

        self.seed_goal_profile("General", (45, 8, 31, 32))

        old_id = self.seed_goal_profile(
            "Hard", (40, 7, 26, 27)
        )

        before = self.read_integration_mocks()
        hard_versions = self.profile_goal_versions("Hard")

        self.seed_goal_profile(
            "General", (50, 10, 35, 35)
        )

        response = self.get_comparison([easy, hard])
        self.assertEqual(response.status_code, 200)

        page = HistoryComparisonParser()
        page.feed(response.get_data(as_text=True))

        self.assertEqual(
            page.values["comparison-a-target"], "130/150"
        )

        self.assertEqual(
            page.values["comparison-b-target"], "100/150"
        )

        self.seed_goal_profile("Hard", (42, 7, 26, 27))

        response = self.get_comparison(
            [easy, hard],
            goal_id=str(old_id),
            profile="General",
            goal_scope="General"
        )

        self.assertEqual(response.status_code, 200)

        page = HistoryComparisonParser()
        page.feed(response.get_data(as_text=True))

        expected = {
            "a-target": "130/150",
            "b-target": "102/150",
            "total-change": "0",
            "b-goal-gap": "+13",
            "b-attainment": "112.75%"
        }

        for field, value in expected.items():
            self.assertEqual(
                page.values[f"comparison-{field}"],
                value
            )

        self.assertEqual(
            self.profile_goal_versions("Hard")[1:],
            hard_versions
        )

        self.assertEqual(
            self.read_integration_mocks(),
            before
        )


    def test_comparison_profile_agrees_with_history_and_details(self):

        self.seed_goal_profile(
            "General", (45, 8, 31, 32)
        )

        self.seed_goal_profile("Hard", (42, 7, 26, 27))

        first = self.seed_history_mock(
            "Easy mock", difficulty="Easy"
        )

        second = self.seed_history_mock(
            "Hard mock", difficulty="Hard"
        )

        before = self.db_path.read_bytes()

        response = self.get_comparison([first, second])
        self.assertEqual(response.status_code, 200)

        html = response.get_data(as_text=True)

        comparison = HistoryComparisonParser()
        comparison.feed(html)

        history = HistoryParser()
        history.feed(html)

        rows = dict(history.rows)

        for side, mock_id in (("a", first), ("b", second)):

            detail = self.parse_mock_detail(mock_id).values

            for field, detail_field in (
                ("total", "total"),
                ("percent", "percent"),
                ("goal-scope", "goal-scope"),
                ("target", "target"),
                ("goal-gap", "gap"),
                ("attainment", "attainment")
            ):
                self.assertEqual(
                    comparison.values[
                        f"comparison-{side}-{field}"
                    ],
                    detail[f"detail-{detail_field}"]
                )

            self.assertEqual(
                rows[str(mock_id)][4:],
                [
                    detail["detail-total"],
                    f'{detail["detail-target"]} ({detail["detail-goal-scope"]})',
                    detail["detail-gap"],
                    detail["detail-attainment"]
                ]
            )

            for code in ("lr", "ar", "qa", "varc"):
                for field in (
                    "score", "target", "gap", "attainment"
                ):
                    self.assertEqual(
                        comparison.values[
                            f"comparison-{code}-{side}-{field}"
                        ],
                        detail[f"detail-{code}-{field}"]
                    )

        self.assertEqual(self.db_path.read_bytes(), before)


    def test_comparison_profile_theme_preserves_metrics(self):

        self.seed_goal_profile("Easy", (55, 10, 35, 35))
        self.seed_goal_profile("Hard", (42, 7, 26, 27))

        easy = self.seed_history_mock(
            "Practice Easy", difficulty="Easy"
        )

        hard = self.seed_history_mock(
            "Practice Hard", difficulty="Hard"
        )

        response = self.get_comparison(
            [easy, hard],
            q="Practice",
            sort="highest"
        )

        self.assertEqual(response.status_code, 200)

        html = response.get_data(as_text=True)

        original = HistoryComparisonParser()
        original.feed(html)

        self.assertEqual(
            original.values["comparison-a-target"],
            "135/150"
        )

        self.assertEqual(
            original.values["comparison-b-target"],
            "102/150"
        )

        before = self.db_path.read_bytes()

        for theme in (
            "dark",
            "high-contrast-light",
            "high-contrast-dark",
            "light"
        ):

            page = SettingsParser()
            page.feed(html)

            response = self.client.post(
                "/settings",
                data={
                    "csrf_token": page.csrf_token,
                    "theme": theme,
                    "return_to": "mock_history",
                    "return_compare": [str(easy), str(hard)],
                    "return_q": "Practice",
                    "return_sort": "highest"
                }
            )

            self.assertEqual(response.status_code, 303)

            updated = self.client.get(
                response.headers["Location"]
            )

            self.assertEqual(updated.status_code, 200)

            html = updated.get_data(as_text=True)

            current = HistoryComparisonParser()
            current.feed(html)

            self.assertEqual(
                current.values,
                original.values
            )

            self.assertEqual(
                {
                    item["value"]
                    for item in current.choices
                    if "checked" in item
                },
                {str(easy), str(hard)}
            )

        self.assertEqual(self.db_path.read_bytes(), before)

    def assert_dashboard_overview(self, expected, **query):
        response = self.client.get(
            "/",
            query_string=query
        )

        self.assertEqual(response.status_code, 200)

        html = response.get_data(as_text=True)

        for field, value in expected.items():
            with self.subTest(field=field):
                self.assertIn(
                    f'id="dashboard-{field}">{value}</dd>',
                    html
                )

        return html

    def test_dashboard_overview_empty(self):

        before = self.db_path.read_bytes()

        html = self.assert_dashboard_overview({
            "recent-mean": "—",
            "best": "—",
            "count": "0",
            "general-target": "Not set",
            "latest": "—"
        })

        self.assertIn('id="dashboard-empty"', html)
        self.assertIn('id="dashboard-add"', html)
        self.assertIn('id="dashboard-goals"', html)
        self.assertNotIn(
            'id="dashboard-provisional"',
            html
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_dashboard_overview_general_reference_independent(self):

        self.seed_goal_profile(
            "Easy",
            (55, 10, 35, 35)
        )

        self.assert_dashboard_overview({
            "general-target": "Not set",
            "count": "0",
            "recent-mean": "—"
        })

        self.seed_goal_profile(
            "General",
            (0, 0, 0, 0)
        )

        self.assert_dashboard_overview({
            "general-target": "0/150",
            "count": "0",
            "recent-mean": "—"
        })

        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        self.seed_goal_profile(
            "Hard",
            (40, 7, 26, 27)
        )

        self.assert_dashboard_overview({
            "general-target": "116/150",
            "count": "0",
            "recent-mean": "—"
        })

        self.assertEqual(
            len(self.profile_goal_versions("General")),
            2
        )

    def test_dashboard_overview_combines_all_mock_results(self):

        self.seed_history_mock(
            "Easy mock",
            test_date="2026-12-01",
            institute="Institute A",
            difficulty="Easy",
            marks=(50, 9, 34, 35)
        )

        self.seed_history_mock(
            "Hard mock",
            test_date="2026-12-02",
            institute="Institute B",
            difficulty="Hard",
            marks=(42, 8, 27, 28)
        )

        self.seed_history_mock(
            "Zero mock",
            test_date="2026-12-03",
            institute="Institute B",
            difficulty="Medium",
            marks=(0, 0, 0, 0)
        )

        self.seed_goal_profile(
            "General",
            (50, 10, 35, 35)
        )

        before = self.db_path.read_bytes()

        html = self.assert_dashboard_overview({
            "recent-mean": "77.67/150",
            "best": "128/150",
            "count": "3",
            "general-target": "130/150",
            "latest": "0/150"
        })

        self.assertIn(
            "Latest 3 of 3 mocks",
            html
        )

        self.assertIn(
            "2026-12-01 to 2026-12-03",
            html
        )

        self.assertIn(
            'id="dashboard-provisional"',
            html
        )

        self.assertNotIn(
            'id="dashboard-empty"',
            html
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_dashboard_overview_latest_five_and_chronology(self):

        for name, day, marks in (
            (
                "Later",
                "2026-12-05",
                (44, 8, 27, 31)
            ),
            (
                "Earliest best",
                "2026-12-01",
                (60, 10, 40, 40)
            ),
            (
                "Second",
                "2026-12-02",
                (35, 5, 20, 20)
            ),
            (
                "Third",
                "2026-12-03",
                (40, 8, 25, 27)
            ),
            (
                "Fourth",
                "2026-12-04",
                (48, 8, 32, 32)
            ),
            (
                "Latest zero",
                "2026-12-05",
                (0, 0, 0, 0)
            )
        ):
            self.seed_history_mock(
                name,
                test_date=day,
                marks=marks
            )

        html = self.assert_dashboard_overview({
            "recent-mean": "82.00/150",
            "best": "150/150",
            "count": "6",
            "general-target": "Not set",
            "latest": "0/150"
        })

        self.assertIn(
            "Latest 5 of 6 mocks",
            html
        )

        self.assertIn(
            "2026-12-02 to 2026-12-05",
            html
        )

        self.assertNotIn(
            'id="dashboard-provisional"',
            html
        )

    def test_dashboard_overview_recalculates_after_mock_changes(self):

        first = self.seed_history_mock(
            "First",
            test_date="2026-12-01"
        )

        second = self.seed_history_mock(
            "Second",
            test_date="2026-12-02",
            marks=(0, 0, 0, 0)
        )

        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        self.assert_dashboard_overview({
            "recent-mean": "57.50/150",
            "best": "115/150",
            "count": "2",
            "latest": "0/150"
        })

        response = self.client.post(
            f"/mocks/{second}/edit",
            data=self.edit_post_data(
                second,
                qa_marks="20"
            )
        )

        self.assertEqual(response.status_code, 303)

        self.assert_dashboard_overview({
            "recent-mean": "67.50/150",
            "best": "115/150",
            "count": "2",
            "latest": "20/150"
        })

        response = self.client.post(
            f"/mocks/{first}/delete",
            data=self.delete_post_data(first)
        )

        self.assertEqual(response.status_code, 303)

        self.assert_dashboard_overview({
            "recent-mean": "20.00/150",
            "best": "20/150",
            "count": "1",
            "general-target": "116/150",
            "latest": "20/150"
        })

    def test_dashboard_overview_ignores_unapproved_filters(self):

        self.seed_history_mock(
            "First",
            difficulty="Easy"
        )

        self.seed_history_mock(
            "Second",
            difficulty="Hard",
            marks=(0, 0, 0, 0)
        )

        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        self.seed_goal_profile(
            "Hard",
            (40, 7, 26, 27)
        )

        before = self.db_path.read_bytes()

        self.assert_dashboard_overview(
            {
                "recent-mean": "57.50/150",
                "best": "115/150",
                "count": "2",
                "general-target": "116/150",
                "latest": "0/150"
            },
            difficulty="Hard",
            profile="Hard",
            recent="1",
            q="Nonexistent",
            goal_id="999"
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_dashboard_overview_handles_loading_failure(self):

        before = self.db_path.read_bytes()

        for symbol, error in (
            (
                "app.list_mocks",
                sqlite3.OperationalError("read failure")
            ),
            (
                "app.get_current_goals",
                sqlite3.OperationalError("goal failure")
            ),
            (
                "app.overall_summary",
                ValueError("calculation failure")
            )
        ):
            with self.subTest(symbol=symbol):

                with patch(
                    symbol,
                    side_effect=error,
                    create=True
                ):
                    response = self.client.get("/")

                self.assertEqual(
                    response.status_code,
                    503
                )

                self.assertIn(
                    "Unable to load dashboard. Please try again.",
                    response.get_data(as_text=True)
                )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def assert_dashboard_goal_progress(self, expected):

        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)

        html = response.get_data(as_text=True)

        for field, value in expected.items():

            with self.subTest(field=field):

                self.assertRegex(
                    html,
                    r'id="dashboard-goal-' + field
                    + r'">' + re.escape(value)
                    + r'</(?:dd|td)>'
                )

        return html

    def test_dashboard_goal_progress_empty(self):

        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        before = self.db_path.read_bytes()

        html = self.assert_dashboard_goal_progress({
            "attainment": "—",
            "target": "—",
            "observed": "—",
            "gap": "—",
            "improvement": "—",
            "hits": "—",
            "hit-rate": "—",
            "recent-defined": "0",
            "history-positive": "0"
        })

        self.assertNotIn(
            'id="dashboard-goal-bar"',
            html
        )

        self.assertIn(
            'id="dashboard-goal-empty"',
            html
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_dashboard_goal_progress_no_goals(self):

        self.seed_history_mock("No goal")

        html = self.assert_dashboard_goal_progress({
            "attainment": "—",
            "target": "—",
            "observed": "—",
            "gap": "—",
            "improvement": "—",
            "hits": "—",
            "hit-rate": "—",
            "recent-missing": "1",
            "recent-positive": "0",
            "recent-zero": "0",
            "recent-fallback": "0"
        })

        self.assertNotIn(
            'id="dashboard-goal-bar"',
            html
        )

        self.assertIn(
            'id="dashboard-goal-unavailable"',
            html
        )

        self.assertIn(
            'id="dashboard-recent-mean">115.00/150</dd>',
            html
        )

    def test_dashboard_goal_progress_mixed_difficulties(self):

        for name, difficulty, marks in (
            ("Easy result", "Easy", (50, 9, 34, 35)),
            ("Hard result", "Hard", (42, 8, 27, 28)),
            ("Zero result", "Medium", (0, 0, 0, 0))
        ):

            self.seed_history_mock(
                name,
                difficulty=difficulty,
                marks=marks
            )

        for profile, targets in (
            ("General", (50, 10, 35, 35)),
            ("Easy", (55, 10, 35, 35)),
            ("Hard", (42, 7, 26, 27)),
            ("Medium", (45, 8, 30, 32))
        ):

            self.seed_goal_profile(profile, targets)

        before = self.db_path.read_bytes()

        html = self.assert_dashboard_goal_progress({
            "attainment": "66.19%",
            "target": "117.33/150",
            "observed": "77.67/150",
            "gap": "-39.67",
            "improvement": "39.67",
            "hits": "1 of 3",
            "hit-rate": "—",
            "recent-defined": "3",
            "recent-positive": "3",
            "recent-zero": "0",
            "recent-missing": "0",
            "recent-fallback": "0"
        })

        self.assertIn(
            'id="dashboard-goal-bar"',
            html
        )

        self.assertIn(
            'id="dashboard-general-target">130/150</dd>',
            html
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_dashboard_goal_progress_partial_coverage(self):

        self.seed_history_mock(
            "Positive",
            difficulty="Easy",
            marks=(50, 9, 34, 35)
        )

        self.seed_history_mock(
            "Zero target",
            difficulty="Hard",
            marks=(42, 8, 27, 28)
        )

        self.seed_history_mock(
            "Missing target",
            difficulty="Medium",
            marks=(0, 0, 0, 0)
        )

        self.seed_goal_profile(
            "Easy",
            (55, 10, 35, 35)
        )

        self.seed_goal_profile(
            "Hard",
            (0, 0, 0, 0)
        )

        self.assert_dashboard_goal_progress({
            "attainment": "94.81%",
            "target": "67.50/150",
            "observed": "116.50/150",
            "gap": "+49.00",
            "improvement": "7.00",
            "hits": "0 of 1",
            "hit-rate": "—",
            "recent-defined": "2",
            "recent-positive": "1",
            "recent-zero": "1",
            "recent-missing": "1",
            "recent-fallback": "0"
        })

    def test_dashboard_goal_progress_zero_targets(self):

        self.seed_history_mock(
            "Zero goal",
            difficulty="Hard"
        )

        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        self.seed_goal_profile(
            "Hard",
            (0, 0, 0, 0)
        )

        html = self.assert_dashboard_goal_progress({
            "attainment": "—",
            "target": "0.00/150",
            "observed": "115.00/150",
            "gap": "+115.00",
            "improvement": "—",
            "hits": "—",
            "hit-rate": "—",
            "recent-defined": "1",
            "recent-positive": "0",
            "recent-zero": "1",
            "recent-fallback": "0"
        })

        self.assertNotIn(
            'id="dashboard-goal-bar"',
            html
        )

    def test_dashboard_goal_progress_fallback_and_current_versions(self):

        self.seed_history_mock(
            "Easy",
            difficulty="Easy",
            marks=(50, 9, 34, 35)
        )

        self.seed_history_mock(
            "Hard",
            difficulty="Hard",
            marks=(42, 8, 27, 28)
        )

        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        self.seed_goal_profile(
            "Hard",
            (40, 7, 26, 27)
        )

        html = self.assert_dashboard_goal_progress({
            "attainment": "107.87%",
            "target": "108.00/150",
            "gap": "+8.50",
            "improvement": "0.00",
            "hits": "2 of 2",
            "recent-fallback": "1"
        })

        self.assertRegex(
            html,
            r'<progress id="dashboard-goal-bar"[^>]*value="100"[^>]*>'
        )

        self.seed_goal_profile(
            "Easy",
            (55, 10, 35, 35)
        )

        html = self.assert_dashboard_goal_progress({
            "attainment": "99.15%",
            "target": "117.50/150",
            "gap": "-1.00",
            "improvement": "1.00",
            "hits": "1 of 2",
            "recent-fallback": "0"
        })

        self.assertIn(
            'id="dashboard-recent-mean">116.50/150</dd>',
            html
        )

    def test_dashboard_goal_progress_recent_window_and_history_rate(self):

        self.seed_goal_profile(
            "General",
            (40, 7, 26, 27)
        )

        for number, marks in enumerate((
            (60, 10, 40, 40),
            (35, 5, 20, 20),
            (40, 8, 25, 27),
            (48, 8, 32, 32),
            (40, 8, 25, 27),
            (0, 0, 0, 0)
        ), start=1):

            self.seed_history_mock(
                f"Mock {number}",
                test_date=f"2026-12-0{number}",
                marks=marks
            )

        self.assert_dashboard_goal_progress({
            "attainment": "80.00%",
            "target": "100.00/150",
            "observed": "80.00/150",
            "gap": "-20.00",
            "improvement": "20.00",
            "hits": "4 of 6",
            "hit-rate": "66.67%",
            "recent-positive": "5",
            "history-positive": "6",
            "recent-fallback": "5",
            "history-fallback": "6"
        })

    def test_dashboard_goal_progress_hit_rate_requires_eligible_sample(self):

        self.seed_goal_profile(
            "Easy",
            (40, 7, 26, 27)
        )

        self.seed_goal_profile(
            "Hard",
            (0, 0, 0, 0)
        )

        for number in range(6):

            self.seed_history_mock(
                f"Mock {number}",
                difficulty="Easy" if number < 4 else "Hard"
            )

        self.assert_dashboard_goal_progress({
            "hits": "4 of 4",
            "hit-rate": "—",
            "history-positive": "4",
            "history-zero": "2",
            "recent-positive": "3",
            "recent-zero": "2"
        })

        self.seed_history_mock(
            "Fifth eligible",
            difficulty="Easy"
        )

        self.assert_dashboard_goal_progress({
            "hits": "5 of 5",
            "hit-rate": "100.00%",
            "history-positive": "5"
        })

    def test_dashboard_goal_progress_calculation_failure(self):

        before = self.db_path.read_bytes()

        with patch(
            "app.combined_goal_summary",
            side_effect=ValueError("goal calculation failure"),
            create=True
        ):

            response = self.client.get("/")

        self.assertEqual(
            response.status_code,
            503
        )

        self.assertIn(
            "Unable to load dashboard. Please try again.",
            response.get_data(as_text=True)
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def dashboard_chart_data(self, **query):

        response = self.client.get(
            "/",
            query_string=query
        )

        self.assertEqual(response.status_code, 200)

        html = response.get_data(as_text=True)

        match = re.search(
            r'<script id="dashboard-chart-data" type="application/json">(.*?)</script>',
            html,
            re.DOTALL
        )

        self.assertIsNotNone(match)

        return json.loads(match.group(1)), html

    def test_dashboard_chart_empty(self):

        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)

        html = response.get_data(as_text=True)

        self.assertIn(
            'id="dashboard-chart-empty"',
            html
        )

        self.assertNotIn(
            'id="dashboard-score-chart"',
            html
        )

        self.assertNotIn(
            'id="dashboard-chart-data"',
            html
        )

        self.assertNotIn(
            '/static/vendor/chart.umd.min.js',
            html
        )

    def test_dashboard_chart_chronological_scores_and_profiles(self):

        later = self.seed_history_mock(
            "Hard",
            test_date="2026-12-02",
            institute="B",
            difficulty="Hard",
            marks=(42, 8, 27, 28)
        )

        first = self.seed_history_mock(
            "Easy",
            test_date="2026-12-01",
            institute="A",
            difficulty="Easy",
            marks=(50, 9, 34, 35)
        )

        zero = self.seed_history_mock(
            "Zero",
            test_date="2026-12-02",
            institute="A",
            difficulty="Medium",
            marks=(0, 0, 0, 0)
        )

        for scope, targets in (
            ("General", (50, 10, 35, 35)),
            ("Easy", (55, 10, 35, 35)),
            ("Hard", (42, 7, 26, 27)),
            ("Medium", (45, 8, 30, 32))
        ):

            self.seed_goal_profile(scope, targets)

        before = self.db_path.read_bytes()

        data, html = self.dashboard_chart_data()

        rows = data["rows"]

        self.assertEqual(data["maximum_marks"], 150)
        self.assertEqual(data["window"], 5)
        self.assertEqual(data["general_target"], 130)

        self.assertEqual(
            [r["id"] for r in rows],
            [first, later, zero]
        )

        self.assertEqual(
            [r["total"] for r in rows],
            [128, 105, 0]
        )

        self.assertEqual(
            [r["difficulty"] for r in rows],
            ["Easy", "Hard", "Medium"]
        )

        self.assertEqual(
            [r["institute"] for r in rows],
            ["A", "B", "A"]
        )

        self.assertEqual(
            [r["name"] for r in rows],
            ["Easy", "Hard", "Zero"]
        )

        self.assertEqual(
            [r["date"] for r in rows],
            ["2026-12-01", "2026-12-02", "2026-12-02"]
        )

        self.assertEqual(
            [r["target"] for r in rows],
            [135, 102, 115]
        )

        self.assertEqual(
            [r["scope"] for r in rows],
            ["Easy", "Hard", "Medium"]
        )

        self.assertAlmostEqual(
            rows[2]["mean"],
            233 / 3
        )

        for row in rows:

            self.assertIn(
                f'data-chart-mock-id="{row["id"]}"',
                html
            )

        self.assertIn(
            'id="dashboard-chart-table"',
            html
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_dashboard_chart_trailing_window(self):

        for i, marks in enumerate((
            (60, 10, 40, 40),
            (35, 5, 20, 20),
            (40, 8, 25, 27),
            (48, 8, 32, 32),
            (44, 8, 27, 31),
            (0, 0, 0, 0)
        ), start=1):

            self.seed_history_mock(
                f"Mock {i}",
                test_date=f"2026-12-0{i}",
                marks=marks
            )

        data, _ = self.dashboard_chart_data()

        rows = data["rows"]

        self.assertEqual(
            [r["mean"] for r in rows],
            [150, 115, 110, 112.5, 112, 82]
        )

        self.assertEqual(
            [r["count"] for r in rows],
            [1, 2, 3, 4, 5, 5]
        )

        self.assertEqual(
            [r["provisional"] for r in rows],
            [True, True, True, True, False, False]
        )

    def test_dashboard_chart_missing_zero_and_fallback_goals(self):

        for difficulty in ("Easy", "Medium", "Hard"):

            self.seed_history_mock(
                difficulty,
                difficulty=difficulty
            )

        self.seed_goal_profile(
            "Easy",
            (0, 0, 0, 0)
        )

        data, _ = self.dashboard_chart_data()

        self.assertIsNone(data["general_target"])

        self.assertEqual(
            [r["target"] for r in data["rows"]],
            [0, None, None]
        )

        self.assertEqual(
            [r["scope"] for r in data["rows"]],
            ["Easy", None, None]
        )

        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        self.seed_goal_profile(
            "Hard",
            (40, 7, 26, 27)
        )

        data, _ = self.dashboard_chart_data()

        self.assertEqual(
            data["general_target"],
            116
        )

        self.assertEqual(
            [r["target"] for r in data["rows"]],
            [0, 116, 100]
        )

        self.assertEqual(
            [r["scope"] for r in data["rows"]],
            ["Easy", "General fallback", "Hard"]
        )

    def test_dashboard_chart_recalculates_after_changes(self):

        first = self.seed_history_mock(
            "First",
            test_date="2026-12-01",
            difficulty="Easy"
        )

        second = self.seed_history_mock(
            "Second",
            test_date="2026-12-02",
            difficulty="Hard",
            marks=(0, 0, 0, 0)
        )

        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        data, _ = self.dashboard_chart_data()

        self.assertEqual(
            [r["mean"] for r in data["rows"]],
            [115, 57.5]
        )

        self.seed_goal_profile(
            "Hard",
            (40, 7, 26, 27)
        )

        response = self.client.post(
            f"/mocks/{second}/edit",
            data=self.edit_post_data(
                second,
                qa_marks="20"
            )
        )

        self.assertEqual(response.status_code, 303)

        data, _ = self.dashboard_chart_data()

        self.assertEqual(
            [r["target"] for r in data["rows"]],
            [116, 100]
        )

        self.assertEqual(
            [r["mean"] for r in data["rows"]],
            [115, 67.5]
        )

        response = self.client.post(
            f"/mocks/{first}/delete",
            data=self.delete_post_data(first)
        )

        self.assertEqual(response.status_code, 303)

        data, _ = self.dashboard_chart_data()

        self.assertEqual(
            [r["id"] for r in data["rows"]],
            [second]
        )

        self.assertEqual(
            data["rows"][0]["mean"],
            20
        )

    def test_dashboard_chart_serializes_user_text_safely(self):

        name = "</script><script>alert(1)</script>"
        institute = "Institute <A> & B"

        self.seed_history_mock(
            name,
            institute=institute,
            notes="private note"
        )

        data, html = self.dashboard_chart_data()

        self.assertEqual(
            data["rows"][0]["name"],
            name
        )

        self.assertEqual(
            data["rows"][0]["institute"],
            institute
        )

        self.assertNotIn(name, html)

        self.assertNotIn(
            "private note",
            json.dumps(data)
        )

        self.assertIn(
            "&lt;/script&gt;",
            html
        )

    def test_dashboard_chart_local_scripts_and_query_isolation(self):

        self.seed_history_mock(
            "Example",
            difficulty="Easy"
        )

        self.seed_history_mock(
            "Other",
            difficulty="Hard",
            marks=(0, 0, 0, 0)
        )

        data, html = self.dashboard_chart_data()

        scripts = [
            "/static/vendor/chart.umd.min.js",
            "/static/js/charts.js",
            "/static/js/dashboard_chart.js"
        ]

        for src in scripts:

            self.assertEqual(
                html.count(f'src="{src}"'),
                1
            )

        self.assertEqual(
            [html.index(src) for src in scripts],
            sorted(html.index(src) for src in scripts)
        )

        filtered, _ = self.dashboard_chart_data(
            difficulty="Hard",
            recent="1",
            q="Other",
            goal_id="999"
        )

        self.assertEqual(filtered, data)

    def test_dashboard_chart_calculation_failure(self):

        self.seed_history_mock("Failure sample")

        expected = self.db_path.read_bytes()

        for symbol in (
            "app.moving_average",
            "app.evaluate_mock_goal"
        ):

            with self.subTest(symbol=symbol):

                with patch(
                    symbol,
                    side_effect=ValueError("chart failure"),
                    create=True
                ):

                    response = self.client.get("/")

                self.assertEqual(
                    response.status_code,
                    503
                )

                self.assertIn(
                    "Unable to load dashboard. Please try again.",
                    response.get_data(as_text=True)
                )

                self.assertEqual(
                    self.db_path.read_bytes(),
                    expected
                )

    def assert_dashboard_sections(self, expected):

        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)

        html = response.get_data(as_text=True)

        for field, value in expected.items():

            with self.subTest(field=field):

                self.assertRegex(
                    html,
                    r'id="dashboard-section-' + field
                    + r'">' + re.escape(value)
                    + r'</(?:dd|span|strong)>'
                )

        return html

    def test_dashboard_sections_empty(self):

        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        before = self.db_path.read_bytes()

        html = self.assert_dashboard_sections({
            "lr-mean": "—",
            "ar-mean": "—",
            "qa-mean": "—",
            "varc-mean": "—",
            "lr-target": "—",
            "lr-attainment": "—",
            "lr-deficit": "—",
            "lr-positive": "0",
            "total-deficit": "—"
        })

        self.assertIn(
            'id="dashboard-section-empty"',
            html
        )

        self.assertNotIn(
            'id="dashboard-section-lr-bar"',
            html
        )

        self.assertNotIn(
            'id="dashboard-section-lr-marker"',
            html
        )

        self.assertNotIn(
            'id="dashboard-section-priority-list"',
            html
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_dashboard_sections_no_goals_and_sample_gates(self):

        self.seed_history_mock(
            "First",
            marks=(30, 5, 20, 20)
        )

        html = self.assert_dashboard_sections({
            "lr-mean": "30.00/60",
            "ar-mean": "5.00/10",
            "qa-mean": "20.00/40",
            "varc-mean": "20.00/40",
            "lr-percent": "50.00%",
            "lr-target": "—",
            "lr-missing": "1",
            "strengths": "—",
            "weaknesses": "—",
            "total-deficit": "—"
        })

        self.assertIn(
            'id="dashboard-section-provisional"',
            html
        )

        self.assertIn(
            'id="dashboard-section-lr-bar"',
            html
        )

        self.assertNotIn(
            'id="dashboard-section-lr-marker"',
            html
        )

        for name in ("Second", "Third"):

            self.seed_history_mock(
                name,
                marks=(30, 5, 20, 20)
            )

        html = self.assert_dashboard_sections({
            "strengths": "LR, AR, QA, VARC",
            "weaknesses": "LR, AR, QA, VARC"
        })

        self.assertNotIn(
            'id="dashboard-section-priority-list"',
            html
        )

    def test_dashboard_sections_mixed_recent_window(self):

        for i, (difficulty, marks) in enumerate((
            ("Easy", (60, 10, 40, 40)),
            ("Medium", (35, 5, 20, 20)),
            ("Hard", (40, 8, 25, 27)),
            ("Easy", (48, 8, 32, 32)),
            ("Medium", (44, 8, 27, 31)),
            ("Hard", (0, 0, 0, 0))
        ), start=1):

            self.seed_history_mock(
                f"Mock {i}",
                test_date=f"2026-12-0{i}",
                difficulty=difficulty,
                marks=marks
            )

        for scope, targets in (
            ("General", (45, 8, 31, 32)),
            ("Easy", (55, 10, 35, 35)),
            ("Hard", (42, 7, 26, 27))
        ):

            self.seed_goal_profile(scope, targets)

        before = self.db_path.read_bytes()

        html = self.assert_dashboard_sections({
            "lr-mean": "33.40/60",
            "ar-mean": "5.80/10",
            "qa-mean": "20.80/40",
            "varc-mean": "22.00/40",
            "lr-percent": "55.67%",
            "ar-percent": "58.00%",
            "qa-percent": "52.00%",
            "varc-percent": "55.00%",
            "lr-target": "45.80/60",
            "ar-target": "8.00/10",
            "qa-target": "29.80/40",
            "varc-target": "30.60/40",
            "lr-deficit": "12.40",
            "ar-deficit": "2.20",
            "qa-deficit": "9.00",
            "varc-deficit": "8.60",
            "lr-attainment": "72.93%",
            "lr-positive": "5",
            "lr-fallback": "2",
            "strengths": "AR",
            "weaknesses": "QA",
            "total-deficit": "32.20"
        })

        self.assertIn(
            "Latest 5 of 6 mocks",
            html
        )

        self.assertIn(
            "2026-12-02 to 2026-12-06",
            html
        )

        self.assertNotIn(
            'id="dashboard-section-provisional"',
            html
        )

        self.assertEqual(
            re.findall(
                r'data-section-priority="([^"]+)"',
                html
            ),
            ["LR", "QA", "VARC", "AR"]
        )

        self.assertRegex(
            html,
            r'<progress id="dashboard-section-lr-bar"[^>]*value="33.4"[^>]*max="60"'
        )

        self.assertRegex(
            html,
            r'id="dashboard-section-lr-marker"[^>]*--goal-mark: 45.8; --section-max: 60;'
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_dashboard_sections_partial_coverage(self):

        self.seed_history_mock(
            "Easy result",
            difficulty="Easy",
            marks=(50, 9, 34, 35)
        )

        self.seed_history_mock(
            "Hard result",
            difficulty="Hard",
            marks=(42, 8, 27, 28)
        )

        self.seed_history_mock(
            "Medium zero",
            difficulty="Medium",
            marks=(0, 0, 0, 0)
        )

        self.seed_goal_profile(
            "Easy",
            (55, 0, 35, 35)
        )

        self.seed_goal_profile(
            "Medium",
            (0, 8, 0, 32)
        )

        html = self.assert_dashboard_sections({
            "lr-mean": "30.67/60",
            "lr-target": "27.50/60",
            "lr-observed": "25.00/60",
            "lr-gap": "-2.50",
            "lr-attainment": "90.91%",
            "lr-deficit": "5.00",
            "lr-defined": "2",
            "lr-positive": "1",
            "lr-zero": "1",
            "lr-missing": "1",
            "ar-target": "4.00/10",
            "ar-attainment": "0.00%",
            "ar-deficit": "8.00",
            "qa-deficit": "1.00",
            "varc-deficit": "16.00",
            "total-deficit": "30.00"
        })

        self.assertIn(
            'id="dashboard-section-priorities-provisional"',
            html
        )

        self.assertNotIn(
            'id="dashboard-section-priority-list"',
            html
        )

    def test_dashboard_sections_explicit_zero_targets(self):

        self.seed_history_mock(
            "Hard zero target",
            difficulty="Hard",
            marks=(0, 0, 0, 0)
        )

        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        self.seed_goal_profile(
            "Hard",
            (0, 0, 0, 0)
        )

        html = self.assert_dashboard_sections({
            "lr-mean": "0.00/60",
            "lr-percent": "0.00%",
            "lr-target": "0.00/60",
            "lr-attainment": "—",
            "lr-deficit": "—",
            "lr-zero": "1",
            "lr-positive": "0",
            "lr-fallback": "0",
            "total-deficit": "—"
        })

        self.assertIn(
            'id="dashboard-section-lr-marker"',
            html
        )

        self.assertRegex(
            html,
            r'id="dashboard-section-lr-marker"[^>]*--goal-mark: 0; --section-max: 60;'
        )

    def test_dashboard_sections_total_deficit_is_not_overall_gap(self):

        for i in range(5):

            self.seed_history_mock(
                f"Surplus {i}",
                marks=(50, 8, 25, 35)
            )

        self.seed_goal_profile(
            "General",
            (45, 8, 30, 32)
        )

        html = self.assert_dashboard_sections({
            "lr-attainment": "111.11%",
            "lr-deficit": "0.00",
            "ar-deficit": "0.00",
            "qa-deficit": "5.00",
            "varc-deficit": "0.00",
            "total-deficit": "5.00",
            "overall-improvement": "0.00",
            "strengths": "VARC",
            "weaknesses": "QA"
        })

        self.assertEqual(
            re.findall(
                r'data-section-priority="([^"]+)"',
                html
            ),
            ["QA"]
        )

        self.seed_goal_profile(
            "General",
            (45, 8, 25, 32)
        )

        html = self.assert_dashboard_sections({
            "total-deficit": "0.00",
            "overall-improvement": "0.00"
        })

        self.assertIn(
            'id="dashboard-section-priorities-met"',
            html
        )

        self.assertNotIn(
            'id="dashboard-section-priority-list"',
            html
        )

    def test_dashboard_sections_priority_ties(self):

        for i in range(5):

            self.seed_history_mock(
                f"Tie {i}",
                marks=(40, 5, 25, 30)
            )

        self.seed_goal_profile(
            "General",
            (45, 10, 30, 35)
        )

        html = self.assert_dashboard_sections({
            "lr-deficit": "5.00",
            "ar-deficit": "5.00",
            "qa-deficit": "5.00",
            "varc-deficit": "5.00",
            "total-deficit": "20.00"
        })

        self.assertEqual(
            re.findall(
                r'data-section-priority="([^"]+)"',
                html
            ),
            ["LR", "AR", "QA", "VARC"]
        )

    def test_dashboard_sections_recalculate_after_changes(self):

        first = self.seed_history_mock(
            "First",
            difficulty="Easy",
            test_date="2026-12-01"
        )

        second = self.seed_history_mock(
            "Second",
            difficulty="Hard",
            test_date="2026-12-02",
            marks=(0, 0, 0, 0)
        )

        self.seed_goal_profile(
            "General",
            (45, 8, 31, 32)
        )

        self.assert_dashboard_sections({
            "qa-mean": "15.00/40",
            "qa-target": "31.00/40",
            "qa-deficit": "16.00"
        })

        self.seed_goal_profile(
            "Hard",
            (40, 7, 26, 27)
        )

        response = self.client.post(
            f"/mocks/{second}/edit",
            data=self.edit_post_data(
                second,
                qa_marks="20"
            )
        )

        self.assertEqual(response.status_code, 303)

        self.assert_dashboard_sections({
            "qa-mean": "25.00/40",
            "qa-target": "28.50/40",
            "qa-deficit": "3.50"
        })

        response = self.client.post(
            f"/mocks/{first}/delete",
            data=self.delete_post_data(first)
        )

        self.assertEqual(response.status_code, 303)

        self.assert_dashboard_sections({
            "qa-mean": "20.00/40",
            "qa-target": "26.00/40",
            "qa-deficit": "6.00"
        })

    def test_dashboard_sections_calculation_failure(self):

        self.seed_history_mock("Failure sample")

        before = self.db_path.read_bytes()

        with patch(
            "app.combined_section_summary",
            side_effect=ValueError("section calculation failure"),
            create=True
        ):

            response = self.client.get("/")

        self.assertEqual(
            response.status_code,
            503
        )

        self.assertIn(
            "Unable to load dashboard. Please try again.",
            response.get_data(as_text=True)
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def assert_dashboard_context(self, expected):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)

        for field, value in expected.items():
            with self.subTest(field=field):
                self.assertRegex(
                    html,
                    r'id="dashboard-context-' + field
                    + r'">' + re.escape(value)
                    + r'</(?:dd|td|span)>'
                )

        return html

    def seed_dashboard_context(self, count=10):
        samples = (
            ("Easy", (60, 10, 40, 40)),
            ("Medium", (35, 5, 20, 20)),
            ("Hard", (40, 8, 25, 27)),
            ("Easy", (48, 8, 32, 32)),
            ("Medium", (44, 8, 27, 31)),
            ("Hard", (0, 0, 0, 0)),
            ("Easy", (52, 9, 34, 35)),
            ("Hard", (35, 7, 23, 25)),
            ("Easy", (50, 9, 33, 33)),
            ("Medium", (46, 8, 30, 31))
        )

        for i, (difficulty, marks) in enumerate(
            samples[:count], 1
        ):
            self.seed_history_mock(
                f"Context Mock {i}",
                test_date=f"2026-12-{i:02d}",
                institute=(
                    "Institute A" if i % 2
                    else "Institute B"
                ),
                difficulty=difficulty,
                marks=marks
            )

    def test_dashboard_context_empty(self):
        html = self.assert_dashboard_context({
            "previous-mean": "—",
            "recent-mean": "—",
            "change": "—",
            "sd": "—",
            "easy-history": "0",
            "easy-recent": "0"
        })

        self.assertIn(
            'data-insight-code="no_data"', html
        )
        self.assertIn(
            'id="dashboard-context-change-unavailable"', html
        )
        self.assertIn(
            'id="dashboard-context-sd-unavailable"', html
        )

    def test_dashboard_context_four_mock_gate(self):
        self.seed_dashboard_context(4)

        self.assert_dashboard_context({
            "change": "—",
            "sd": "—",
            "lr-sd": "—",
            "easy-history": "2",
            "medium-recent": "1",
            "hard-recent": "1"
        })

    def test_dashboard_context_five_mock_consistency(self):
        from statistics import stdev

        self.seed_dashboard_context(5)

        html = self.assert_dashboard_context({
            "change": "—",
            "sd": (
                f"{stdev([150, 80, 100, 120, 110]):.2f}"
            ),
            "lr-sd": (
                f"{stdev([60, 35, 40, 48, 44]):.2f}"
            ),
            "ar-sd-percent": (
                f"{100 * stdev([10, 5, 8, 8, 8]) / 10:.2f}%"
            )
        })

        self.assertNotIn(
            'id="dashboard-context-sd-unavailable"', html
        )

    def test_dashboard_context_nine_mock_gate(self):
        self.seed_dashboard_context(9)

        self.assert_dashboard_context({
            "change": "—",
            "previous-mean": "—",
            "easy-history": "4",
            "hard-recent": "2"
        })

    def test_dashboard_context_ten_mock_change_and_mix(self):
        from statistics import stdev

        self.seed_dashboard_context()
        before = self.db_path.read_bytes()

        html = self.assert_dashboard_context({
            "previous-mean": "112.00/150",
            "recent-mean": "92.00/150",
            "change": "-20.00",
            "sd": (
                f"{stdev([0, 130, 90, 125, 115]):.2f}"
            ),
            "easy-history": "4",
            "medium-history": "3",
            "hard-history": "3",
            "easy-recent": "2",
            "medium-recent": "1",
            "hard-recent": "2"
        })

        self.assertRegex(
            html,
            r"Previous\s+5:\s+2026-12-01\s+to\s+2026-12-05"
        )
        self.assertRegex(
            html,
            r"Latest\s+5:\s+2026-12-06\s+to\s+2026-12-10"
        )
        self.assertIn(
            'id="dashboard-context-mix-changed"', html
        )
        self.assertIn(
            'data-insight-code="raw_change"', html
        )

        self.assertEqual(
            self.db_path.read_bytes(), before
        )

    def test_dashboard_context_zero_variability_and_unchanged_mix(self):
        for i in range(10):
            self.seed_history_mock(
                f"Zero {i}",
                difficulty="Hard",
                marks=(0, 0, 0, 0)
            )

        html = self.assert_dashboard_context({
            "previous-mean": "0.00/150",
            "recent-mean": "0.00/150",
            "change": "0.00",
            "sd": "0.00",
            "lr-sd": "0.00",
            "lr-sd-percent": "0.00%",
            "hard-recent": "5",
            "hard-history": "10"
        })

        self.assertIn(
            'id="dashboard-context-mix-unchanged"', html
        )
        self.assertNotIn(
            'id="dashboard-context-mix-changed"', html
        )

    def test_dashboard_context_insights_use_specific_profiles(self):
        for i in range(5):
            self.seed_history_mock(
                f"Hard {i}",
                difficulty="Hard",
                marks=(42, 8, 27, 28)
            )

        self.seed_goal_profile(
            "General", (60, 10, 40, 40)
        )
        self.seed_goal_profile(
            "Hard", (40, 7, 30, 23)
        )

        html = self.assert_dashboard_context({})

        self.assertIn(
            'data-insight-code="overall_section_shortfall"',
            html
        )
        self.assertIn(
            'data-insight-code="section_priority"', html
        )
        self.assertIn("QA: 3.00 marks", html)
        self.assertNotIn("LR: 18.00 marks", html)

        self.assertLessEqual(
            html.count('data-insight-code='), 4
        )

    def test_dashboard_context_insights_partial_and_zero_coverage(self):
        self.seed_dashboard_context(5)

        self.seed_goal_profile(
            "Hard", (0, 0, 0, 0)
        )

        html = self.assert_dashboard_context({})

        self.assertIn(
            'data-insight-code="no_positive_goal"', html
        )

        self.seed_goal_profile(
            "Easy", (55, 10, 35, 35)
        )

        html = self.assert_dashboard_context({})

        self.assertIn(
            'data-insight-code="partial_goal_coverage"',
            html
        )
        self.assertNotIn(
            'data-insight-code="no_positive_goal"', html
        )
        self.assertNotIn(
            'data-insight-code="no_goal"', html
        )

    def test_dashboard_context_calculation_failure(self):
        self.seed_dashboard_context(1)

        before = self.db_path.read_bytes()

        with patch(
            "app.variability_summary",
            side_effect=ValueError(
                "context calculation failure"
            ),
            create=True
        ):
            response = self.client.get("/")

        self.assertEqual(response.status_code, 503)

        self.assertEqual(
            self.db_path.read_bytes(), before
        )

    def analytics_selection(self, query=None, status=200):

        response = self.client.get(
            "/analytics", query_string=query or {}
        )

        self.assertEqual(response.status_code, status)

        html = response.get_data(as_text=True)

        ids = [
            int(value)
            for value in re.findall(
                r'data-analytics-mock-id="([0-9]+)"',
                html
            )
        ]

        return html, ids

    def seed_analytics_selection(self):

        ids = []

        samples = (
            ("01", "Analytics A", "Hard", (0, 0, 0, 0)),
            ("02", "Analytics B", "Easy", (40, 8, 30, 32)),
            ("03", "Analytics A", "Hard", (42, 7, 26, 27)),
            ("04", "Analytics A", "Medium", (45, 8, 30, 32)),
            ("05", "Analytics A", "Hard", (43, 7, 26, 27)),
            ("05", "Analytics A", "Hard", (44, 7, 26, 27)),
            ("06", "Analytics B", "Hard", (45, 8, 30, 32)),
            ("07", "Analytics A", "Hard", (46, 8, 30, 32))
        )

        for i, (
            day, institute, difficulty, marks
        ) in enumerate(samples, 1):

            ids.append(self.seed_history_mock(
                f"Analytics Mock {i}",
                test_date=f"2026-12-{day}",
                institute=institute,
                difficulty=difficulty,
                marks=marks
            ))

        with closing(connect_db(self.db_path)) as conn:

            institute_a = next(
                str(row["id"])
                for row in list_institutes(conn)
                if row["name"] == "Analytics A"
            )

        return ids, institute_a

    def test_analytics_selection_empty(self):

        html, ids = self.analytics_selection()

        self.assertEqual(ids, [])

        self.assertIn(
            'id="analytics-total-count">0</dd>',
            html
        )
        self.assertIn(
            'id="analytics-selected-count">0</dd>',
            html
        )
        self.assertIn(
            'id="analytics-empty"',
            html
        )

    def test_analytics_selection_all_chronological(self):

        ids, _ = self.seed_analytics_selection()

        before = self.db_path.read_bytes()

        html, actual = self.analytics_selection({
            "q": "nonexistent",
            "sort": "highest"
        })

        self.assertEqual(actual, ids)

        self.assertIn(
            'id="analytics-total-count">8</dd>',
            html
        )
        self.assertIn(
            'id="analytics-selected-count">8</dd>',
            html
        )
        self.assertIn(
            "2026-12-01 to 2026-12-07",
            html
        )
        for number, mock_id in enumerate(ids, 1):

            self.assertRegex(
                html,
                rf'<td>\s*<a\s+class="history-view-link"\s+'
                rf'href="/mocks/{mock_id}">\s*'
                rf'Analytics Mock {number}\s+\(#{mock_id}\)\s*'
                rf'</a>\s*</td>'
            )
        self.assertEqual(
            self.db_path.read_bytes(), before
        )

    def test_analytics_selection_filter_before_recent_limit(self):

        ids, institute = self.seed_analytics_selection()

        html, actual = self.analytics_selection({
            "institute": institute,
            "difficulty": "Hard",
            "date_from": "2026-12-01",
            "date_to": "2026-12-05",
            "recent": "3"
        })

        self.assertEqual(
            actual, [ids[2], ids[4], ids[5]]
        )

        self.assertIn(
            'id="analytics-total-count">8</dd>',
            html
        )
        self.assertIn(
            'id="analytics-selected-count">3</dd>',
            html
        )
        self.assertIn(
            "2026-12-03 to 2026-12-05",
            html
        )

    def test_analytics_selection_inclusive_dates_and_no_match(self):

        ids, _ = self.seed_analytics_selection()

        _, actual = self.analytics_selection({
            "date_from": "2026-12-05",
            "date_to": "2026-12-05"
        })

        self.assertEqual(
            actual, [ids[4], ids[5]]
        )

        html, actual = self.analytics_selection({
            "date_to": "2026-11-30"
        })

        self.assertEqual(actual, [])

        self.assertIn(
            'id="analytics-no-match"',
            html
        )

    def test_analytics_selection_invalid_parameters(self):

        self.seed_analytics_selection()

        for query in (
            {"tab": "wrong"},
            {"institute": "999999"},
            {"difficulty": "Extreme"},
            {"recent": "4"},
            {"date_from": "2026-02-30"},
            {
                "date_from": "2026-12-06",
                "date_to": "2026-12-01"
            },
            {"difficulty": ["Easy", "Hard"]},
            {"tab": ["overall", "sections"]}
        ):

            with self.subTest(query=query):

                html, actual = self.analytics_selection(
                    query, 400
                )

                self.assertEqual(actual, [])

                self.assertIn(
                    'id="analytics-filter-error"',
                    html
                )

                self.assertNotIn(
                    'id="analytics-no-match"',
                    html
                )

    def test_analytics_selection_single_view_preserves_cohort(self):

        ids, institute = self.seed_analytics_selection()

        query = {
            "institute": institute,
            "difficulty": "Hard",
            "recent": "3"
        }

        for params in (
            query,
            {**query, "tab": "overall"}
        ):

            html, actual = self.analytics_selection(params)

            self.assertEqual(
                actual,
                [ids[4], ids[5], ids[7]]
            )

            self.assertIn(
                'id="analytics-content" data-tab="overall"',
                html
            )

            self.assertIn(
                'id="analytics-overall-count">3</dd>',
                html
            )

            self.assertIn(
                'id="analytics-goal-attainment"',
                html
            )

            self.assertIn(
                'id="analytics-chart-data"',
                html
            )

            self.assertNotIn(
                'aria-label="Analytics views"',
                html
            )

            for tab in (
                "overall",
                "sections",
                "difficulty",
                "institutes"
            ):

                self.assertNotIn(
                    f'id="analytics-tab-{tab}"',
                    html
                )

            self.assertNotIn(
                "Detailed metrics for this view",
                html
            )

        for tab in (
            "sections",
            "difficulty",
            "institutes"
        ):

            html, actual = self.analytics_selection(
                {**query, "tab": tab},
                400
            )

            self.assertEqual(actual, [])

            self.assertIn(
                'id="analytics-filter-error"',
                html
            )

            self.assertNotIn(
                'aria-label="Analytics views"',
                html
            )

            self.assertNotIn(
                'id="analytics-chart-data"',
                html
            )

    def test_analytics_selection_date_presets(self):

        from datetime import date, timedelta
        from html import unescape

        _, institute = self.seed_analytics_selection()

        html, _ = self.analytics_selection({
            "tab": "overall",
            "institute": institute,
            "recent": "5"
        })

        today = date.today()

        for days in (30, 90):

            match = re.search(
                rf'id="analytics-preset-{days}"\s+href="([^"]+)"',
                html
            )

            self.assertIsNotNone(match)

            query = parse_qs(
                urlsplit(
                    unescape(match.group(1))
                ).query
            )

            self.assertEqual(query, {
                "tab": ["overall"],
                "institute": [institute],
                "recent": ["5"],
                "date_from": [
                    (
                        today - timedelta(days=days - 1)
                    ).isoformat()
                ],
                "date_to": [today.isoformat()]
            })

    def test_analytics_selection_theme_preserves_query(self):

        ids, institute = self.seed_analytics_selection()

        query = {
            "tab": "overall",
            "institute": institute,
            "difficulty": "Hard",
            "recent": "3"
        }

        before = self.db_path.read_bytes()

        page = self.parse_settings_ui(
            "/analytics?" + urlencode({
                **query,
                "utm_source": "ignored"
            })
        )

        self.assertEqual(
            page.return_query,
            {
                f"return_{name}": [value]
                for name, value in query.items()
            }
        )

        response = self.client.post(
            "/settings",
            data={
                "csrf_token": page.csrf_token,
                "theme": "dark",
                "return_to": "analytics_page",
                **{
                    name: values[0]
                    for name, values
                    in page.return_query.items()
                }
            }
        )

        self.assertEqual(response.status_code, 303)

        location = urlsplit(
            response.headers["Location"]
        )

        self.assertEqual(
            location.path, "/analytics"
        )

        self.assertEqual(
            parse_qs(location.query),
            {
                name: [value]
                for name, value in query.items()
            }
        )

        self.assertEqual(
            self.analytics_selection(query)[1],
            [ids[4], ids[5], ids[7]]
        )

        self.assertEqual(
            self.db_path.read_bytes(), before
        )

    def test_analytics_selection_reject_forged_theme_return(self):

        for fields in (
            {"return_tab": "../settings"},
            {"return_tab": "sections"},
            {"return_tab": "difficulty"},
            {"return_tab": "institutes"},
            {"return_q": "test"},
            {"return_recent": ["3", "5"]},
            {"return_url": "https://example.invalid"}
        ):

            with self.subTest(fields=fields):

                response = self.post_theme({
                    "theme": "dark",
                    "return_to": "analytics_page",
                    **fields
                })

                self.assertEqual(
                    response.status_code, 400
                )

    def test_analytics_selection_database_failure(self):

        before = self.db_path.read_bytes()

        with patch(
            "app.list_mocks",
            side_effect=sqlite3.Error("read failure")
        ):

            response = self.client.get("/analytics")

        self.assertEqual(response.status_code, 503)

        self.assertEqual(
            self.db_path.read_bytes(), before
        )

    def assert_analytics_overall(self, html, expected):
        for name, value in expected.items():
            with self.subTest(metric=name):
                self.assertIn(
                    f'id="analytics-overall-{name}">{value}</',
                    html
                )

    def test_analytics_overall_empty(self):
        html, ids = self.analytics_selection()

        self.assertEqual(ids, [])

        self.assert_analytics_overall(html, {
            "count": "0",
            "latest": "—",
            "latest-percent": "—",
            "current": "—",
            "average": "—",
            "median": "—",
            "best": "—",
            "worst": "—",
            "sd": "—",
            "change": "—"
        })

        self.assertIn('id="analytics-empty"', html)

    def test_analytics_overall_full_sample(self):
        self.seed_dashboard_context(10)

        before = self.db_path.read_bytes()

        html, ids = self.analytics_selection()

        self.assertEqual(len(ids), 10)

        self.assert_analytics_overall(html, {
            "count": "10",
            "latest": "115/150",
            "latest-percent": "76.67%",
            "current": "92.00/150",
            "average": "102.00/150",
            "median": "112.50/150",
            "best": "150/150",
            "worst": "0/150",
            "sd": "53.69",
            "previous-mean": "112.00/150",
            "recent-mean": "92.00/150",
            "change": "-20.00"
        })

        self.assertRegex(
            html,
            r"2026-12-01\s+to\s+2026-12-05"
        )

        self.assertRegex(
            html,
            r"2026-12-06\s+to\s+2026-12-10"
        )

        self.assertNotIn(
            'id="analytics-overall-provisional"',
            html
        )

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def test_analytics_overall_filtered_sample(self):
        self.seed_dashboard_context(10)

        html, ids = self.analytics_selection({
            "difficulty": "Easy"
        })

        self.assertEqual(len(ids), 4)

        self.assert_analytics_overall(html, {
            "count": "4",
            "current": "131.25/150",
            "average": "131.25/150",
            "median": "127.50/150",
            "latest": "125/150",
            "best": "150/150",
            "worst": "120/150",
            "sd": "—",
            "change": "—"
        })

        self.assertIn(
            'id="analytics-overall-provisional"',
            html
        )

        html, limited = self.analytics_selection({
            "difficulty": "Easy",
            "recent": "3"
        })

        self.assertEqual(limited, ids[-3:])

        self.assert_analytics_overall(html, {
            "count": "3",
            "current": "125.00/150",
            "average": "125.00/150",
            "median": "125.00/150",
            "best": "130/150",
            "worst": "120/150"
        })

    def test_analytics_overall_availability_gates(self):
        self.seed_dashboard_context(10)

        for count in (1, 2, 3, 4, 5, 9, 10):

            with self.subTest(count=count):

                html, _ = self.analytics_selection({
                    "date_to": f"2026-12-{count:02d}"
                })

                self.assert_analytics_overall(html, {
                    "count": str(count)
                })

                for metric, available in (
                    ("median", count >= 3),
                    ("sd", count >= 5),
                    ("change", count >= 10)
                ):
                    self.assertEqual(
                        f'id="analytics-overall-{metric}">—</'
                        not in html,
                        available
                    )

                self.assertEqual(
                    'id="analytics-overall-provisional"' in html,
                    count < 5
                )

    def test_analytics_overall_zero_only(self):
        self.seed_dashboard_context(10)

        html, ids = self.analytics_selection({
            "date_from": "2026-12-06",
            "date_to": "2026-12-06"
        })

        self.assertEqual(len(ids), 1)

        self.assert_analytics_overall(html, {
            "latest": "0/150",
            "latest-percent": "0.00%",
            "current": "0.00/150",
            "average": "0.00/150",
            "best": "0/150",
            "worst": "0/150",
            "median": "—",
            "sd": "—",
            "change": "—"
        })

    def test_analytics_overall_tied_extrema(self):
        ids = []

        for index, marks in enumerate((
            (40, 8, 30, 32),
            (0, 0, 0, 0),
            (40, 8, 30, 32),
            (0, 0, 0, 0)
        ), 1):

            ids.append(int(self.seed_history_mock(
                f"Tie {index}",
                test_date=f"2026-12-{index:02d}",
                institute=f"Tie Institute {index}",
                difficulty="Easy" if index % 2 else "Hard",
                marks=marks
            )))

        html, _ = self.analytics_selection()

        for kind, expected in (
            ("best", ids[::2]),
            ("worst", ids[1::2])
        ):
            self.assertEqual(
                [
                    int(value)
                    for value in re.findall(
                        rf'data-overall-extreme="{kind}" '
                        rf'data-mock-id="([0-9]+)"',
                        html
                    )
                ],
                expected
            )

        for index, mock_id in enumerate(ids, 1):

            match = re.search(
                rf'data-overall-extreme="(?:best|worst)" '
                rf'data-mock-id="{mock_id}">(.*?)</tr>',
                html,
                re.S
            )

            self.assertIsNotNone(match)

            row = match.group(1)

            for value in (
                f"Tie {index}",
                f"Tie Institute {index}",
                f"2026-12-{index:02d}",
                "Easy" if index % 2 else "Hard"
            ):
                self.assertIn(value, row)

    def test_analytics_overall_identical_scores(self):
        for index in range(10):

            self.seed_history_mock(
                f"Identical {index}",
                test_date=f"2026-12-{index + 1:02d}"
            )

        html, ids = self.analytics_selection()

        self.assert_analytics_overall(html, {
            "sd": "0.00",
            "change": "0.00"
        })

        self.assertEqual(
            html.count('data-overall-extreme="best"'),
            len(ids)
        )

        self.assertEqual(
            html.count('data-overall-extreme="worst"'),
            len(ids)
        )

    def test_analytics_overall_no_match(self):
        self.seed_dashboard_context(10)

        html, ids = self.analytics_selection({
            "date_to": "2026-11-30"
        })

        self.assertEqual(ids, [])

        self.assert_analytics_overall(html, {
            "count": "0",
            "current": "—",
            "best": "—",
            "change": "—"
        })

        self.assertIn('id="analytics-no-match"', html)

    def test_analytics_overall_inactive_or_invalid(self):
        self.seed_dashboard_context(1)

        with patch(
            "app.overall_summary",
            side_effect=ValueError("unexpected")
        ):

            for tab in ("sections", "difficulty", "institutes"):

                html, _ = self.analytics_selection({"tab": tab}, 400)

                self.assertNotIn(
                    'id="analytics-overall-count"',
                    html
                )

            html, _ = self.analytics_selection({
                "recent": "4"
            }, 400)

            self.assertNotIn(
                'id="analytics-overall-count"',
                html
            )

    def test_analytics_overall_calculation_failure(self):
        self.seed_dashboard_context(1)

        before = self.db_path.read_bytes()

        with patch(
            "app.overall_summary",
            side_effect=ValueError("failure")
        ):
            response = self.client.get("/analytics")

        self.assertEqual(response.status_code, 503)

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

    def analytics_progress(self, query=None, *, chart=True):

        html, ids = self.analytics_selection(query)

        match = re.search(
            r'<script id="analytics-chart-data" type="application/json">(.*?)</script>',
            html,
            re.S
        )

        if chart:
            self.assertIsNotNone(match)

            data = json.loads(match.group(1))

            self.assertEqual(
                [row["id"] for row in data["rows"]],
                ids
            )

        else:
            self.assertIsNone(match)

            data = None

        return data, html

    def assert_analytics_goal(self, html, expected):

        for name, value in expected.items():

            with self.subTest(metric=name):

                self.assertIn(
                    f'id="analytics-goal-{name}">{value}</',
                    html
                )

    def test_analytics_progress_empty(self):

        self.seed_goal_profile("General", (45, 8, 31, 32))

        _, html = self.analytics_progress(chart=False)

        self.assert_analytics_goal(html, {
            "general": "116/150",
            "attainment": "—",
            "target": "—",
            "gap": "—",
            "hits": "—",
            "history-defined": "0",
            "recent-missing": "0"
        })

        self.assertIn('id="analytics-chart-empty"', html)

        self.assertNotIn('id="analytics-score-chart"', html)

        self.assertNotIn(
            '/static/vendor/chart.umd.min.js',
            html
        )

    def test_analytics_progress_raw_trend_missing_goals(self):

        self.seed_dashboard_context(10)

        before = self.db_path.read_bytes()

        data, html = self.analytics_progress()

        rows = data["rows"]

        self.assertEqual(data["maximum_marks"], 150)
        self.assertEqual(data["window"], 5)
        self.assertIsNone(data["general_target"])

        self.assertEqual(
            [r["total"] for r in rows],
            [150, 80, 100, 120, 110, 0, 130, 90, 125, 115]
        )

        self.assertEqual(
            [r["mean"] for r in rows],
            [150, 115, 110, 112.5, 112, 82, 92, 90, 91, 92]
        )

        self.assertEqual(
            [r["count"] for r in rows],
            [1, 2, 3, 4] + [5] * 6
        )

        self.assertEqual(
            [r["provisional"] for r in rows],
            [True] * 4 + [False] * 6
        )

        self.assertTrue(
            all(
                r["target"] is None and r["scope"] is None
                for r in rows
            )
        )

        self.assert_analytics_goal(html, {
            "general": "—",
            "attainment": "—",
            "target": "—",
            "gap": "—",
            "hits": "—",
            "recent-missing": "5",
            "history-missing": "10",
            "history-positive": "0"
        })

        self.assertEqual(self.db_path.read_bytes(), before)

    def test_analytics_progress_filtered_chart_and_goals(self):

        self.seed_dashboard_context(10)

        self.seed_goal_profile("Easy", (55, 10, 35, 35))

        data, html = self.analytics_progress({
            "difficulty": "Easy",
            "recent": "3"
        })

        rows = data["rows"]

        self.assertEqual(
            [r["total"] for r in rows],
            [120, 130, 125]
        )

        self.assertEqual(
            [r["mean"] for r in rows],
            [120, 125, 125]
        )

        self.assertEqual(
            [r["count"] for r in rows],
            [1, 2, 3]
        )

        self.assertTrue(
            all(r["provisional"] for r in rows)
        )

        self.assertEqual(
            [r["target"] for r in rows],
            [135] * 3
        )

        self.assertEqual(
            [r["scope"] for r in rows],
            ["Easy"] * 3
        )

        self.assert_analytics_goal(html, {
            "attainment": "92.59%",
            "target": "135.00/150",
            "observed": "125.00/150",
            "gap": "-10.00",
            "improvement": "10.00",
            "hits": "0 of 3",
            "hit-rate": "—",
            "history-positive": "3"
        })

        self.assertEqual(
            [
                int(value)
                for value in re.findall(
                    r'data-chart-mock-id="([0-9]+)"',
                    html
                )
            ],
            [r["id"] for r in rows]
        )

        dashboard, _ = self.dashboard_chart_data()

        self.assertEqual(len(dashboard["rows"]), 10)

    def test_analytics_progress_combined_specific_and_fallback_goals(self):

        self.seed_dashboard_context(10)

        for scope, targets in (
            ("General", (45, 8, 31, 32)),
            ("Easy", (55, 10, 35, 35)),
            ("Hard", (42, 7, 26, 27))
        ):
            self.seed_goal_profile(scope, targets)

        before = self.db_path.read_bytes()

        data, html = self.analytics_progress()

        self.assertEqual(data["general_target"], 116)

        self.assertEqual(
            [r["target"] for r in data["rows"]],
            [135, 116, 102, 135, 116, 102, 135, 102, 135, 116]
        )

        self.assertEqual(
            data["rows"][-1]["scope"],
            "General fallback"
        )

        self.assert_analytics_goal(html, {
            "general": "116/150",
            "attainment": "77.97%",
            "target": "118.00/150",
            "observed": "92.00/150",
            "gap": "-26.00",
            "improvement": "26.00",
            "hits": "1 of 10",
            "hit-rate": "10.00%",
            "section-hits": "1 of 10",
            "section-hit-rate": "10.00%",
            "recent-defined": "5",
            "recent-positive": "5",
            "recent-fallback": "1",
            "history-fallback": "3"
        })

        self.assertEqual(self.db_path.read_bytes(), before)

    def test_analytics_progress_mixed_coverage(self):

        self.seed_dashboard_context(10)

        self.seed_goal_profile("Easy", (55, 10, 35, 35))
        self.seed_goal_profile("Hard", (0, 0, 0, 0))

        data, html = self.analytics_progress()

        self.assertEqual(
            [r["target"] for r in data["rows"]],
            [135, None, 0, 135, None, 0, 135, 0, 135, None]
        )

        self.assert_analytics_goal(html, {
            "target": "67.50/150",
            "observed": "86.25/150",
            "gap": "+18.75",
            "attainment": "94.44%",
            "improvement": "7.50",
            "hits": "1 of 4",
            "hit-rate": "—",
            "recent-defined": "4",
            "recent-positive": "2",
            "recent-zero": "2",
            "recent-missing": "1",
            "history-missing": "3"
        })

        self.seed_goal_profile("General", (45, 8, 31, 32))

        data, html = self.analytics_progress({
            "difficulty": "Hard"
        })

        self.assertEqual(
            [r["target"] for r in data["rows"]],
            [0, 0, 0]
        )

        self.assert_analytics_goal(html, {
            "general": "116/150",
            "target": "0.00/150",
            "gap": "+63.33",
            "attainment": "—",
            "improvement": "—",
            "hits": "—",
            "hit-rate": "—",
            "recent-fallback": "0"
        })

        self.assertNotIn('id="analytics-goal-bar"', html)

    def test_analytics_progress_current_versions(self):

        self.seed_dashboard_context(10)

        self.seed_goal_profile("General", (45, 8, 31, 32))

        before, _ = self.analytics_progress({
            "difficulty": "Medium"
        })

        self.seed_goal_profile("Medium", (45, 8, 30, 32))

        after, html = self.analytics_progress({
            "difficulty": "Medium",
            "goal_id": "999999"
        })

        self.assertEqual(
            [r["target"] for r in before["rows"]],
            [116] * 3
        )

        self.assertEqual(
            [r["target"] for r in after["rows"]],
            [115] * 3
        )

        for old, new in zip(before["rows"], after["rows"]):

            self.assertEqual(
                {
                    k: v for k, v in old.items()
                    if k not in ("target", "scope")
                },
                {
                    k: v for k, v in new.items()
                    if k not in ("target", "scope")
                }
            )

        self.assert_analytics_goal(html, {
            "recent-fallback": "0",
            "hits": "1 of 3"
        })

    def test_analytics_progress_hit_rate_gate_and_above_100(self):

        self.seed_goal_profile("General", (40, 7, 26, 27))

        for index in range(5):

            self.seed_history_mock(
                f"Goal {index}",
                test_date=f"2026-12-{index + 1:02d}"
            )

        _, html = self.analytics_progress({
            "recent": "3"
        })

        self.assert_analytics_goal(html, {
            "attainment": "115.00%",
            "hits": "3 of 3",
            "hit-rate": "—",
            "section-hit-rate": "—"
        })

        self.assertRegex(
            html,
            r'<progress id="analytics-goal-bar"[^>]*value="100"[^>]*>'
        )

        _, html = self.analytics_progress()

        self.assert_analytics_goal(html, {
            "hits": "5 of 5",
            "hit-rate": "100.00%",
            "section-hits": "5 of 5",
            "section-hit-rate": "100.00%"
        })

    def test_analytics_progress_safe_json_and_local_assets(self):

        name = "</script><script>alert(1)</script>"

        self.seed_history_mock(
            name,
            institute="Institute <A> & B",
            notes="private note"
        )

        data, html = self.analytics_progress()

        self.assertEqual(data["rows"][0]["name"], name)

        self.assertEqual(
            data["rows"][0]["institute"],
            "Institute <A> & B"
        )

        self.assertNotIn(name, html)

        self.assertNotIn(
            "private note",
            json.dumps(data)
        )

        scripts = [
            "/static/vendor/chart.umd.min.js",
            "/static/js/charts.js",
            "/static/js/dashboard_chart.js"
        ]

        for src in scripts:

            self.assertEqual(
                html.count(f'src="{src}"'),
                1
            )

        self.assertEqual(
            [html.index(src) for src in scripts],
            sorted(html.index(src) for src in scripts)
        )

        self.assertIn('id="analytics-chart-table"', html)
        self.assertIn('id="analytics-score-chart"', html)

    def test_analytics_progress_no_match_invalid_and_inactive(self):

        self.seed_dashboard_context(10)

        _, html = self.analytics_progress(
            {"date_to": "2026-11-30"},
            chart=False
        )

        self.assert_analytics_goal(html, {
            "history-positive": "0",
            "hits": "—"
        })

        for query, status in (
            ({"recent": "4"}, 400),
            ({"tab": "sections"}, 400),
            ({"tab": "difficulty"}, 400),
            ({"tab": "institutes"}, 400)
        ):

            html, _ = self.analytics_selection(
                query,
                status
            )

            self.assertNotIn(
                'id="analytics-chart-data"',
                html
            )

            self.assertNotIn(
                'id="analytics-goal-attainment"',
                html
            )

            self.assertNotIn(
                "/static/vendor/chart.umd.min.js",
                html
            )

    def test_analytics_progress_calculation_failure(self):

        self.seed_dashboard_context(1)

        before = self.db_path.read_bytes()

        for symbol in (
            "app.combined_goal_summary",
            "app.moving_average"
        ):

            with self.subTest(symbol=symbol):

                with patch(
                    symbol,
                    side_effect=ValueError("calculation failed")
                ):

                    response = self.client.get("/analytics")

                self.assertEqual(response.status_code, 503)

        self.assertEqual(
            self.db_path.read_bytes(),
            before
        )

if __name__ == "__main__":
    unittest.main()