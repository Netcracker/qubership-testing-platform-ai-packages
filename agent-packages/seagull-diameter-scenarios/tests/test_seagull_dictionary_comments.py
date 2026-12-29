"""Dictionary comment sanitization (Seagull ruler lines with --)."""

from __future__ import annotations

import importlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
SKILLS = Path(__file__).resolve().parents[1] / ".apm" / "skills" / "seagull-diameter-common" / "scripts"
sys.path.insert(0, str(SKILLS))
seagull_dictionary = importlib.import_module("seagull_dictionary")


class SeagullDictionaryCommentsTest(unittest.TestCase):
    def test_ruler_comment_with_double_hyphens(self) -> None:
        xml = """<protocol name="diameter-v1" type="binary" padding="4">
  <dictionary>
    <avp>
      <!-- -------------------------------------------------------------- -->
      <define name="CS-Service-Info" type="Grouped">
        <setfield name="avp-code" value="270"></setfield>
        <setfield name="Vendor-ID" value="13421"></setfield>
        <setfield name="flags" value="192"></setfield>
      </define>
    </avp>
  </dictionary>
</protocol>"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "dictionary.xml"
            path.write_text(xml, encoding="iso-8859-1")
            defs = seagull_dictionary.read_definitions(path)
            self.assertIn("CS-Service-Info", defs)
            self.assertEqual(defs["CS-Service-Info"][0].code, 270)


if __name__ == "__main__":
    unittest.main()
