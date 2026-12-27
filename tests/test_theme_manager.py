import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from theme_manager import ThemeManager


class TestThemeManager(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)
        self.settings_path = self.root / "settings.json"
        self.themes_dir = self.root / "themes"
        self.themes_dir.mkdir()

        self.expected = [
            {
                "id": "light",
                "name": "Default (Light)",
                "stylesheet": "css/themes/light.css"
            },
            {
                "id": "dark",
                "name": "Dark",
                "stylesheet": "css/themes/dark.css"
            },
            {
                "id": "high-contrast-light",
                "name": "High Contrast Light",
                "stylesheet": "css/themes/high-contrast-light.css"
            },
            {
                "id": "high-contrast-dark",
                "name": "High Contrast Dark",
                "stylesheet": "css/themes/high-contrast-dark.css"
            }
        ]

        for theme in self.expected:
            (
                self.themes_dir / (theme["id"] + ".css")
            ).write_text(
                "/* Test stylesheet */",
                encoding="utf-8"
            )

        self.manager = self.new_manager()

    def new_manager(self):
        return ThemeManager(
            settings_path=self.settings_path,
            themes_dir=self.themes_dir
        )

    def write_settings(self, value):
        self.settings_path.write_text(
            json.dumps(value),
            encoding="utf-8"
        )

    def read_settings(self):
        return json.loads(
            self.settings_path.read_text(encoding="utf-8")
        )

    def test_default_theme_on_first_launch(self):
        self.assertEqual(
            self.manager.get_active_theme(),
            self.expected[0]
        )

        self.assertFalse(self.settings_path.exists())

    def test_lists_registered_themes(self):
        self.assertEqual(
            self.manager.list_themes(),
            self.expected
        )

    def test_selection_persists_across_launches(self):
        for theme in self.expected:
            with self.subTest(theme=theme["id"]):
                self.manager.set_theme(theme["id"])

                self.assertEqual(
                    self.read_settings()["theme"],
                    theme["id"]
                )

                self.assertEqual(
                    self.new_manager().get_active_theme(),
                    theme
                )

    def test_preserves_unrelated_settings(self):
        self.write_settings({
            "theme": "light",
            "future_preference": {"value": 42}
        })

        self.manager.set_theme("dark")

        self.assertEqual(
            self.read_settings(),
            {
                "theme": "dark",
                "future_preference": {"value": 42}
            }
        )

    def test_invalid_saved_theme_falls_back_without_rewriting(self):
        for value in (
            {},
            {"theme": None},
            {"theme": "unknown"},
            {"theme": "Dark"},
            {"theme": "../dark"},
            {"theme": 123},
            {"theme": []},
            {"theme": True}
        ):
            with self.subTest(value=value):
                self.write_settings(value)

                before = self.settings_path.read_bytes()

                self.assertEqual(
                    self.manager.get_active_theme(),
                    self.expected[0]
                )

                self.assertEqual(
                    self.settings_path.read_bytes(),
                    before
                )

    def test_corrupt_settings_fall_back_without_rewriting(self):
        for content in (
            b"",
            b"{broken JSON",
            b"[]",
            b"null",
            b"\xff"
        ):
            with self.subTest(content=content):
                self.settings_path.write_bytes(content)

                self.assertEqual(
                    self.manager.get_active_theme(),
                    self.expected[0]
                )

                self.assertEqual(
                    self.settings_path.read_bytes(),
                    content
                )

    def test_unavailable_theme_falls_back_and_is_not_selectable(self):
        self.manager.set_theme("dark")

        before = self.settings_path.read_bytes()

        (self.themes_dir / "dark.css").unlink()

        self.assertEqual(
            self.manager.get_active_theme(),
            self.expected[0]
        )

        self.assertEqual(
            [
                theme["id"]
                for theme in self.manager.list_themes()
            ],
            [
                "light",
                "high-contrast-light",
                "high-contrast-dark"
            ]
        )

        with self.assertRaises(ValueError):
            self.manager.set_theme("dark")

        self.assertEqual(
            self.settings_path.read_bytes(),
            before
        )

    def test_missing_default_stylesheet_fails_clearly(self):
        (self.themes_dir / "light.css").unlink()

        with self.assertRaises(FileNotFoundError):
            self.new_manager()

        self.assertFalse(self.settings_path.exists())

    def test_rejects_invalid_selection_without_overwriting(self):
        self.manager.set_theme("dark")

        before = self.settings_path.read_bytes()

        for value in (
            "",
            "Dark",
            "unknown",
            "../dark",
            "css/themes/dark.css",
            None,
            1,
            [],
            True
        ):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.manager.set_theme(value)

                self.assertEqual(
                    self.settings_path.read_bytes(),
                    before
                )

                self.assertEqual(
                    self.manager.get_active_theme(),
                    self.expected[1]
                )

    def test_invalid_selection_does_not_create_settings(self):
        with self.assertRaises(ValueError):
            self.manager.set_theme("unknown")

        self.assertFalse(self.settings_path.exists())

    def test_explicit_selection_repairs_corrupt_settings(self):
        self.settings_path.write_bytes(b"{broken JSON")

        self.manager.set_theme("dark")

        self.assertEqual(
            self.read_settings(),
            {"theme": "dark"}
        )

        self.assertEqual(
            self.new_manager().get_active_theme(),
            self.expected[1]
        )

    def test_atomic_write_failure_preserves_previous_settings(self):
        self.manager.set_theme("light")

        before = self.settings_path.read_bytes()
        existing_entries = set(self.root.iterdir())

        with patch(
            "theme_manager.os.replace",
            side_effect=OSError("Simulated write failure")
        ):
            with self.assertRaises(OSError):
                self.manager.set_theme("dark")

        self.assertEqual(
            self.settings_path.read_bytes(),
            before
        )

        self.assertEqual(
            set(self.root.iterdir()),
            existing_entries
        )

        self.assertEqual(
            self.new_manager().get_active_theme(),
            self.expected[0]
        )

    def test_creates_settings_parent_only_on_save(self):
        self.settings_path = (
            self.root / "user" / "preferences" / "settings.json"
        )

        manager = self.new_manager()

        self.assertEqual(
            manager.get_active_theme(),
            self.expected[0]
        )

        self.assertFalse(self.settings_path.parent.exists())

        manager.set_theme("dark")

        self.assertEqual(
            self.read_settings(),
            {"theme": "dark"}
        )

    def test_returned_theme_metadata_cannot_mutate_registry(self):
        themes = self.manager.list_themes()
        themes[0]["name"] = "Modified"

        active = self.manager.get_active_theme()

        active["stylesheet"] = (
            "https://example.invalid/style.css"
        )

        self.assertEqual(
            self.manager.list_themes(),
            self.expected
        )

        self.assertEqual(
            self.manager.get_active_theme(),
            self.expected[0]
        )

    def test_unexpected_settings_io_error_is_not_silently_ignored(self):
        self.settings_path.mkdir()

        with self.assertRaises(OSError):
            self.manager.get_active_theme()