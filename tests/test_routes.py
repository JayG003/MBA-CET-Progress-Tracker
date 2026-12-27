import unittest
import json
import shutil
import sqlite3
import tempfile

from flask import Flask
from app import create_app
from contextlib import closing
from pathlib import Path
from html.parser import HTMLParser
from theme_manager import ThemeManager
from unittest.mock import patch

from database import (
    connect_db,
    get_or_create_institute,
    list_institutes,
    list_mocks,
    get_current_goals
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

            self.assertEqual(version, 1)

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

        for path in ("/mocks/add", "/goals"):
            with self.subTest(path=path):
                response = self.client.post(path)

                self.assertEqual(
                    response.status_code,
                    405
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

if __name__ == "__main__":
    unittest.main()