import json
import os
import tempfile

from pathlib import Path


DEFAULT_THEME = "light"

_THEME_NAMES = {
    "light": "Default (Light)",
    "dark": "Dark",
    "high-contrast-light": "High Contrast Light",
    "high-contrast-dark": "High Contrast Dark"
}


class ThemeManager:
    """Manage bundled themes and the saved local theme preference."""

    def __init__(self, *, settings_path=None, themes_dir=None):
        project_root = Path(__file__).resolve().parent

        self.settings_path = (
            Path(settings_path)
            if settings_path is not None
            else project_root / "settings.json"
        )

        self.themes_dir = (
            Path(themes_dir)
            if themes_dir is not None
            else project_root / "static" / "css" / "themes"
        )

        self._require_default()

    def _is_available(self, theme_id):
        return (
            isinstance(theme_id, str)
            and theme_id in _THEME_NAMES
            and (self.themes_dir / f"{theme_id}.css").is_file()
        )

    def _require_default(self):
        if not self._is_available(DEFAULT_THEME):
            raise FileNotFoundError(
                f"Default theme stylesheet is missing: "
                f"{self.themes_dir / (DEFAULT_THEME + '.css')}"
            )

    @staticmethod
    def _metadata(theme_id):
        return {
            "id": theme_id,
            "name": _THEME_NAMES[theme_id],
            "stylesheet": f"css/themes/{theme_id}.css"
        }

    def list_themes(self):
        """Return fresh metadata for registered, available stylesheets."""
        return [
            self._metadata(theme_id)
            for theme_id in _THEME_NAMES
            if self._is_available(theme_id)
        ]

    def _read_settings(self):
        try:
            with self.settings_path.open("r", encoding="utf-8") as file:
                settings = json.load(file)

        except (
            FileNotFoundError,
            json.JSONDecodeError,
            UnicodeDecodeError
        ):
            return {}

        return settings if isinstance(settings, dict) else {}

    def get_active_theme(self):
        """Read the saved preference, falling back to the default."""
        self._require_default()

        settings = self._read_settings()

        theme_id = settings.get("theme", DEFAULT_THEME)

        if not self._is_available(theme_id):
            theme_id = DEFAULT_THEME

        return self._metadata(theme_id)

    def _write_settings(self, settings):
        """Atomically replace the preference file after a successful write."""
        self.settings_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        temporary_path = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.settings_path.parent,
                prefix=".settings-",
                suffix=".tmp",
                delete=False
            ) as file:

                temporary_path = Path(file.name)

                json.dump(
                    settings,
                    file,
                    indent=2,
                    ensure_ascii=False
                )

                file.write("\n")

                file.flush()
                os.fsync(file.fileno())

            os.replace(
                temporary_path,
                self.settings_path
            )

        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def set_theme(self, theme_id):
        """Validate and persist a registered theme selection."""
        self._require_default()

        if not self._is_available(theme_id):
            raise ValueError("Unknown or unavailable theme.")

        settings = self._read_settings()
        settings["theme"] = theme_id

        self._write_settings(settings)