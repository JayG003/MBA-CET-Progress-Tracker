import hashlib
import unittest

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

VENDOR_DIR = PROJECT_ROOT / "static" / "vendor"


EXPECTED_ASSETS = {
    "Chart.js-LICENSE.txt": (
        1093,
        "41a84aa2caba645f966a18d9c2056b73e6d3a81d80bc0046bc0011a2634d4cce"
    ),

    "chart.umd.min.js": (
        222343,
        "aa7281a46b2bee72d57d87f710ff7d4e085b6c44681b0eb79556dd2513c96ea8"
    ),

    "kurkle-color-LICENSE.txt": (
        1085,
        "89ba0032731489153d552db918b727feb05128cf9eca20092875a9ad14147671"
    )
}


class TestChartAssets(unittest.TestCase):

    def test_vendor_assets_match_verified_hashes(self):

        for filename, (size, sha256) in EXPECTED_ASSETS.items():

            with self.subTest(filename=filename):

                path = VENDOR_DIR / filename

                self.assertTrue(
                    path.is_file()
                )

                content = path.read_bytes()

                self.assertEqual(
                    len(content),
                    size
                )

                self.assertEqual(
                    hashlib.sha256(content).hexdigest(),
                    sha256
                )

    def test_bundle_has_expected_version_and_colour_notice(self):

        source = (
            VENDOR_DIR / "chart.umd.min.js"
        ).read_text(encoding="utf-8")

        self.assertIn(
            "Chart.js v4.6.3",
            source[:1000]
        )

        self.assertRegex(
            source,
            r"@kurkle/color\s+v0\.6\.6\b"
        )

    def test_chart_helper_has_content(self):

        path = PROJECT_ROOT / "static" / "js" / "charts.js"

        self.assertTrue(
            path.is_file()
        )

        self.assertTrue(
            path.read_text(encoding="utf-8").strip()
        )


if __name__ == "__main__":
    unittest.main()