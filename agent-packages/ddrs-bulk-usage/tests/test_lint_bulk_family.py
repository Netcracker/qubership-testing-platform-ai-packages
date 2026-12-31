# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""Tests for adapt lint script (no ddrs.pyz)."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parents[1]
LINT_SCRIPT = PKG_ROOT / ".apm" / "skills" / "ddrs-adapt-template" / "scripts" / "lint_bulk_family.py"
FIXTURE = PKG_ROOT / "tests" / "fixtures" / "lint-bulk-family" / "voice-domestic"


class LintBulkFamilyTest(unittest.TestCase):
    def test_voice_domestic_fixture_ok(self) -> None:
        result = subprocess.run(
            [sys.executable, str(LINT_SCRIPT), "--family-dir", str(FIXTURE)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_missing_cc_time_fails(self) -> None:
        bad_dir = FIXTURE.parent / "_bad-voice"
        bad_dir.mkdir(exist_ok=True)
        try:
            (bad_dir / "family.json").write_text(
                '{"kind":"voice","mt":false,"variants":{"v":{"usage_types":["Voice"],"values":{}}}}',
                encoding="utf-8",
            )
            (bad_dir / "scenario.xml.tpl").write_text(
                '<?xml version="1.0"?><scenario><traffic><send><command name="CCR">'
                '<avp name="CC-Request-Type" value="1"/></command></send></traffic></scenario>',
                encoding="utf-8",
            )
            result = subprocess.run(
                [sys.executable, str(LINT_SCRIPT), "--family-dir", str(bad_dir)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("CC_TIME", result.stderr)
        finally:
            for name in ("family.json", "scenario.xml.tpl"):
                p = bad_dir / name
                if p.is_file():
                    p.unlink()
            if bad_dir.is_dir():
                bad_dir.rmdir()


if __name__ == "__main__":
    unittest.main()
