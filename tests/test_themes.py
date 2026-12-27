import re
import tempfile
import unittest

from pathlib import Path

from theme_manager import ThemeManager


THEME_IDS = (
    "light",
    "dark",
    "high-contrast-light",
    "high-contrast-dark"
)


DIRECT_TOKENS = set("""
accent accent-hover accent-pressed accent-text
background panel-background card-background sidebar border table-grid
table-outer-border-size text-primary text-secondary text-light timestamp-text
button-primary-text button-primary-hover-text button-primary-pressed-text
button-secondary button-secondary-hover button-secondary-pressed
button-secondary-text button-secondary-hover-text button-secondary-pressed-text
input-border input-success-background input-error-background
table-header-text table-selection
status-success status-warning status-error status-info
status-success-background status-warning-background status-error-background
status-info-background status-success-text status-warning-text
status-error-text status-info-text summary-border disabled-background warning-light
focus-ring focus-on-sidebar
chart-raw chart-moving-average chart-target chart-easy chart-medium chart-hard
""".split())


ALIASES = {
    "button-primary": "accent",
    "button-primary-hover": "accent-hover",
    "button-primary-pressed": "accent-pressed",

    "sidebar-text": "text-light",
    "sidebar-active-background": "accent",
    "sidebar-active-text": "button-primary-text",

    "input-background": "card-background",
    "input-text": "text-primary",
    "input-placeholder": "text-secondary",
    "input-caret": "accent",

    "table-header": "accent",
    "table-background": "card-background",
    "table-text": "text-primary",

    "summary-background": "status-success-background",
    "summary-text": "status-success-text",

    "stat-card-background": "card-background",
    "stat-card-border": "border",
    "stat-card-title": "text-primary",
    "stat-card-value": "accent-text",
    "stat-card-description": "text-secondary",

    "status-available": "status-success",

    "chart-text": "text-secondary",
    "chart-grid": "table-grid"
}


def read_tokens(css):
    pairs = re.findall(
        r"(?m)^\s*--([a-z0-9-]+)\s*:\s*([^;\r\n]+);",
        css
    )

    tokens = {
        name: value.strip()
        for name, value in pairs
    }

    if len(tokens) != len(pairs):
        raise AssertionError("Duplicate CSS color token.")

    return tokens


def resolve(tokens, name):
    seen = set()

    while True:
        if name in seen:
            raise AssertionError("Circular theme token reference.")

        seen.add(name)
        value = tokens[name]

        alias = re.fullmatch(
            r"var\(--([a-z0-9-]+)\)",
            value
        )

        if alias is None:
            return value

        name = alias.group(1)


def luminance(color):
    rgb = [
        int(color[index:index + 2], 16) / 255
        for index in (1, 3, 5)
    ]

    linear = [
        value / 12.92 if value <= 0.04045
        else ((value + 0.055) / 1.055) ** 2.4
        for value in rgb
    ]

    return sum(
        weight * value
        for weight, value in zip(
            (0.2126, 0.7152, 0.0722),
            linear
        )
    )


def contrast(first, second):
    low, high = sorted((
        luminance(first),
        luminance(second)
    ))

    return (high + 0.05) / (low + 0.05)


class TestThemes(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]

        cls.css_dir = root / "static" / "css"
        cls.themes_dir = cls.css_dir / "themes"

        cls.shared_css = (
            cls.css_dir / "themes.css"
        ).read_text(encoding="utf-8")

        cls.shared_tokens = read_tokens(cls.shared_css)

        cls.stylesheets = {
            theme_id: (
                cls.themes_dir / f"{theme_id}.css"
            ).read_text(encoding="utf-8")
            for theme_id in THEME_IDS
        }

        cls.theme_tokens = {
            theme_id: read_tokens(css)
            for theme_id, css in cls.stylesheets.items()
        }

    def tokens(self, theme_id):
        return {
            **self.shared_tokens,
            **self.theme_tokens[theme_id]
        }

    def test_theme_manager_finds_all_four_stylesheets(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = ThemeManager(
                settings_path=Path(directory) / "settings.json",
                themes_dir=self.themes_dir
            )

            self.assertEqual(
                [
                    theme["id"]
                    for theme in manager.list_themes()
                ],
                list(THEME_IDS)
            )

    def test_all_themes_define_same_required_tokens(self):
        for theme_id in THEME_IDS:
            with self.subTest(theme=theme_id):
                self.assertEqual(
                    set(self.theme_tokens[theme_id]),
                    DIRECT_TOKENS
                )

    def test_shared_stylesheet_contains_aliases_only(self):
        self.assertEqual(
            self.shared_tokens,
            {
                name: f"var(--{target})"
                for name, target in ALIASES.items()
            }
        )

        self.assertIsNone(
            re.search(
                r"#[0-9a-fA-F]{3,8}\b",
                self.shared_css
            )
        )

    def test_all_tokens_resolve_to_valid_values(self):
        for theme_id in THEME_IDS:
            tokens = self.tokens(theme_id)

            for name in tokens:
                with self.subTest(theme=theme_id, token=name):
                    value = resolve(tokens, name)

                    if name == "table-outer-border-size":
                        self.assertRegex(value, r"^\d+px$")
                    else:
                        self.assertRegex(
                            value,
                            r"^#[0-9A-Fa-f]{6}$"
                        )

    def test_original_java_palettes(self):
        originals = {
            "accent": ("2E7D32", "4CAF50"),
            "accent-hover": ("4CAF50", "66BB6A"),
            "accent-pressed": ("1B5E20", "2E7D32"),
            "background": ("F2F2F2", "1E1E1E"),
            "panel-background": ("FFFFFF", "2D2D2D"),
            "card-background": ("FFFFFF", "373737"),
            "sidebar": ("212121", "141414"),
            "border": ("DCDCDC", "5A5A5A"),
            "table-grid": ("EBEBEB", "464646"),
            "text-primary": ("282828", "EBEBEB"),
            "text-secondary": ("646464", "B4B4B4"),
            "text-light": ("FFFFFF", "FFFFFF"),
            "timestamp-text": ("3C3C3C", "B4B4B4"),

            "button-secondary": ("2E7D32", "2E6932"),
            "button-secondary-hover": ("4CAF50", "4C9B50"),
            "button-secondary-pressed": ("1B5E20", "1B4A20"),

            "input-success-background": ("E8F5E9", "2D462D"),
            "input-error-background": ("FFEBEE", "502828"),
            "table-selection": ("DCF0DC", "466446"),

            "status-success": ("2E7D32", "66BB6A"),
            "status-warning": ("E65100", "FFA726"),
            "status-error": ("B71C1C", "EF5350"),
            "status-info": ("0277BD", "4FC3F7"),

            "status-success-background": ("E8F5E9", "2D462D"),
            "status-warning-background": ("FFF3E0", "503C19"),
            "status-error-background": ("FFCDD2", "502828"),

            "summary-border": ("C8E6C9", "66BB6A"),
            "disabled-background": ("F5F5F5", "414141"),
            "warning-light": ("FFFF00", "FFC107")
        }

        for name, values in originals.items():
            for theme_id, expected in zip(
                ("light", "dark"), values
            ):
                with self.subTest(theme=theme_id, token=name):
                    self.assertEqual(
                        resolve(
                            self.tokens(theme_id),
                            name
                        ).upper(),
                        "#" + expected
                    )

        self.assertEqual(
            resolve(
                self.tokens("light"),
                "table-outer-border-size"
            ),
            "3px"
        )

        self.assertEqual(
            resolve(
                self.tokens("dark"),
                "table-outer-border-size"
            ),
            "0px"
        )

    def test_high_contrast_base_palettes(self):
        for theme_id, bg, fg, accent in (
            (
                "high-contrast-light",
                "#FFFFFF",
                "#000000",
                "#0039A6"
            ),
            (
                "high-contrast-dark",
                "#000000",
                "#FFFFFF",
                "#FACC15"
            )
        ):
            tokens = self.tokens(theme_id)

            self.assertEqual(
                resolve(tokens, "background").upper(), bg
            )

            self.assertEqual(
                resolve(tokens, "text-primary").upper(), fg
            )

            self.assertEqual(
                resolve(tokens, "accent").upper(), accent
            )

    def assert_contrast(
        self,
        theme_id,
        foreground,
        background,
        minimum
    ):
        tokens = self.tokens(theme_id)

        ratio = contrast(
            resolve(tokens, foreground),
            resolve(tokens, background)
        )

        self.assertGreaterEqual(
            ratio,
            minimum,
            f"{theme_id}: {foreground} on "
            f"{background}: {ratio:.2f}:1"
        )

    def test_text_and_interactive_states_meet_contrast(self):
        pairs = [
            (text, surface)
            for text in (
                "text-primary",
                "text-secondary"
            )
            for surface in (
                "background",
                "panel-background",
                "card-background"
            )
        ]

        pairs += [
            ("timestamp-text", "card-background"),
            ("sidebar-text", "sidebar"),
            ("sidebar-active-text", "sidebar-active-background"),
            ("input-text", "input-background"),
            ("input-placeholder", "input-background"),
            ("table-header-text", "table-header"),
            ("table-text", "table-background"),
            ("table-text", "table-selection"),
            ("summary-text", "summary-background"),
            ("stat-card-value", "stat-card-background"),
            ("chart-text", "card-background")
        ]

        for kind in ("primary", "secondary"):
            for state in ("", "-hover", "-pressed"):
                name = f"button-{kind}{state}"

                pairs.append((
                    name + "-text",
                    name
                ))

        for status in (
            "success", "warning", "error", "info"
        ):
            pairs.append((
                f"status-{status}-text",
                f"status-{status}-background"
            ))

            pairs.append((
                f"status-{status}-text",
                "card-background"
            ))

        for theme_id in THEME_IDS:
            for foreground, background in pairs:
                with self.subTest(
                    theme=theme_id,
                    foreground=foreground,
                    background=background
                ):
                    self.assert_contrast(
                        theme_id,
                        foreground,
                        background,
                        4.5
                    )

    def test_controls_focus_and_chart_colors_meet_contrast(self):
        pairs = [
            ("input-border", "input-background"),
            ("input-caret", "input-background"),
            ("focus-ring", "background"),
            ("focus-ring", "card-background"),
            ("focus-on-sidebar", "sidebar")
        ]

        pairs += [
            (name, "card-background")
            for name in (
                "chart-raw",
                "chart-moving-average",
                "chart-target",
                "chart-easy",
                "chart-medium",
                "chart-hard"
            )
        ]

        for theme_id in THEME_IDS:
            for foreground, background in pairs:
                with self.subTest(
                    theme=theme_id,
                    foreground=foreground,
                    background=background
                ):
                    self.assert_contrast(
                        theme_id,
                        foreground,
                        background,
                        3
                    )

    def test_high_contrast_text_has_stronger_contrast(self):
        for theme_id in (
            "high-contrast-light",
            "high-contrast-dark"
        ):
            for foreground in (
                "text-primary",
                "text-secondary"
            ):
                for background in (
                    "background",
                    "panel-background",
                    "card-background"
                ):
                    self.assert_contrast(
                        theme_id,
                        foreground,
                        background,
                        7
                    )

    def test_stylesheets_use_local_tokens_and_native_color_scheme(self):
        for css in [
            self.shared_css,
            *self.stylesheets.values()
        ]:
            self.assertNotRegex(
                css,
                r"(?i)@import|url\s*\(|https?://"
            )

        for theme_id, css in self.stylesheets.items():
            scheme = (
                "dark"
                if theme_id.endswith("dark")
                else "light"
            )

            self.assertRegex(
                css,
                rf"color-scheme:\s*{scheme};"
            )