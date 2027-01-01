import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from changelogcheck.cli import MAX_INPUT, main, valid_semver, validate


class ValidationTests(unittest.TestCase):
    def codes(self, text):
        return [issue["code"] for issue in validate(text)["issues"]]

    def test_valid(self):
        report = validate("# Changelog\n\n## [Unreleased]\n### Added\n- One\n## [1.2.0] - 2026-12-01\n### Fixed\n## 1.1.1-rc.1+build.001 - 2026-10-01\n### Security\n")
        self.assertTrue(report["valid"])
        self.assertEqual(report["releases"], 2)
        self.assertTrue(report["unreleased"])

    def test_unreleased_only_and_optional(self):
        self.assertTrue(validate("# Changelog\n## Unreleased\n")["valid"])
        self.assertTrue(validate("# Changelog\n## 0.1.0 - 2025-01-01\n")["valid"])

    def test_heading_closing_hashes(self):
        self.assertTrue(validate("# Changelog ###\n ## [Unreleased] ##\n  ### Added ###")["valid"])

    def test_fences_ignored(self):
        report = validate("# Changelog\n## [Unreleased]\n````md\n## bogus\n```\n### Unknown\n````\n~~~\n## another bogus\n~~~\n### Added")
        self.assertTrue(report["valid"])

    def test_fence_unclosed(self):
        self.assertIn("unclosed-fence", self.codes("# Changelog\n## Unreleased\n```\n## bad"))

    def test_missing_title_release(self):
        self.assertEqual(set(self.codes("notes")), {"missing-title", "missing-release"})
        self.assertIn("missing-title", self.codes("## 1.0.0 - 2026-01-01"))

    def test_wrong_or_duplicate_title(self):
        self.assertIn("title", self.codes("# Wrong\n## Unreleased"))
        self.assertIn("title-order", self.codes("# Changelog\n# Changelog\n## Unreleased"))

    def test_unreleased_order(self):
        self.assertIn("unreleased-order", self.codes("# Changelog\n## 1.0.0 - 2026-01-01\n## [Unreleased]"))
        self.assertIn("unreleased-order", self.codes("# Changelog\n## Unreleased\n## [Unreleased]"))

    def test_release_heading_and_duplicate(self):
        self.assertIn("release-heading", self.codes("# Changelog\n## [1.0.0]"))
        self.assertIn("duplicate-version", self.codes("# Changelog\n## [1.0.0] - 2026-01-01\n## 1.0.0 - 2025-01-01"))

    def test_calendar_and_order(self):
        self.assertIn("date", self.codes("# Changelog\n## 1.0.0 - 2027-02-29"))
        self.assertTrue(validate("# Changelog\n## 1.0.0 - 2028-02-29\n## 0.9.0 - 2028-02-29")["valid"])
        self.assertIn("date-order", self.codes("# Changelog\n## 1.0.0 - 2026-01-01\n## 0.9.0 - 2027-01-01"))

    def test_semver(self):
        for value in ("0.0.0", "1.2.3-alpha.1+build.001", "1.2.3+000", "1.2.3--"):
            self.assertTrue(valid_semver(value))
        for value in ("v1.2.3", "01.2.3", "1.2", "1.2.3-01", "1.2.3-a_1", "1.2.3+"):
            self.assertFalse(valid_semver(value))
        self.assertIn("semver", self.codes("# Changelog\n## 1.2.3-01 - 2025-01-01"))

    def test_categories(self):
        self.assertIn("category-order", self.codes("# Changelog\n### Added\n## Unreleased"))
        self.assertIn("category", self.codes("# Changelog\n## Unreleased\n### Other"))
        self.assertIn("duplicate-category", self.codes("# Changelog\n## Unreleased\n### Added\n### Added"))
        self.assertTrue(validate("# Changelog\n## Unreleased\n### Added\n## 1.0.0 - 2025-01-01\n### Added")["valid"])

    def test_diagnostics_bounded(self):
        report = validate("# Changelog\n## Unreleased\n" + "### Invalid\n"*101)
        self.assertEqual(report["error_count"], 101)
        self.assertEqual(len(report["issues"]), 100)
        self.assertTrue(report["issues_truncated"])


class CliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.file = Path(temp.name) / "CHANGELOG.md"

    def run_cli(self, args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(args)
        return code, out.getvalue(), err.getvalue()

    def test_valid_json_utf8_bom_crlf(self):
        original = b"\xef\xbb\xbf# Changelog\r\n## [Unreleased]\r\n"
        self.file.write_bytes(original)
        code, out, err = self.run_cli([str(self.file), "--json"])
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["valid"])
        self.assertEqual(self.file.read_bytes(), original)
        self.assertEqual(err, "")

    def test_error_no_content(self):
        self.file.write_text("# Changelog\n## [Unreleased]\n### KEY_SECRET_VALUE", encoding="utf-8")
        code, out, err = self.run_cli([str(self.file), "--json"])
        self.assertEqual(code, 1)
        self.assertNotIn("KEY_SECRET_VALUE", out+err)
        self.assertEqual(json.loads(out)["issues"][0]["line"], 3)

    def test_invalid_encoding_size_and_missing(self):
        self.assertEqual(self.run_cli([str(self.file)])[0], 2)
        self.file.write_bytes(b"\xff")
        self.assertEqual(self.run_cli([str(self.file)])[0], 2)
        self.file.write_bytes(b" "*(MAX_INPUT+1))
        self.assertEqual(self.run_cli([str(self.file)])[0], 2)


if __name__ == "__main__":
    unittest.main()
