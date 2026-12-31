"""Dictionary comment sanitization (Seagull ruler lines with --)."""

from __future__ import annotations

import importlib
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

sys.dont_write_bytecode = True
SKILLS = Path(__file__).resolve().parents[1] / ".apm" / "skills" / "seagull-diameter-common" / "scripts"
sys.path.insert(0, str(SKILLS))
seagull_dictionary = importlib.import_module("seagull_dictionary")


class SeagullDictionaryCommentsTest(unittest.TestCase):
    """The dictionary reader repairs the XML-forbidden ``--`` in ruler comments."""

    def test_ruler_comment_with_double_hyphens(self) -> None:
        """A ruler comment with ``--`` is dropped, and the definition after it survives."""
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

    def test_unterminated_comment_raises_instead_of_dropping_data(self) -> None:
        """A comment without ``-->`` fails the parse loudly instead of swallowing the file."""
        # The unterminated ruler reaches the only --> of the file, which sits in
        # the values comment; dropping that span would hide the whole definition.
        xml = """<protocol name="diameter-v1" type="binary" padding="4">
  <dictionary>
    <avp>
      <!-- ---- <define name="CS-Service-Info" type="Grouped">
        <setfield name="avp-code" value="270"></setfield>
      </define>
      <!-- values: CS-Service-Info=1 -->
    </avp>
  </dictionary>
</protocol>"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "dictionary.xml"
            path.write_text(xml, encoding="iso-8859-1")
            with self.assertRaises(ElementTree.ParseError):
                seagull_dictionary.read_definitions(path)

    def test_double_hyphen_in_values_survives(self) -> None:
        """A ``--`` inside a values comment is kept as data, not treated as a comment end."""
        xml = """<protocol name="diameter-v1" type="binary" padding="4">
  <dictionary>
    <avp>
      <!-- values: A--B=1, X=2 -->
      <define name="Flags" type="Unsigned32">
        <setfield name="avp-code" value="700"></setfield>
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
            self.assertEqual(defs["Flags"][0].enums, [("A--B", "1"), ("X", "2")])

    def test_percent_in_values_survives(self) -> None:
        """A percent escape inside a values comment is handed to the reader unescaped."""
        xml = """<protocol name="diameter-v1" type="binary" padding="4">
  <dictionary>
    <avp>
      <!-- values: A%2DB=1 -->
      <define name="Flags" type="Unsigned32">
        <setfield name="avp-code" value="700"></setfield>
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
            self.assertEqual(defs["Flags"][0].enums, [("A%2DB", "1")])


class SeagullDictionaryConversionCommentsTest(unittest.TestCase):
    """The dictionary conversion reads the same sanitized comment handling."""

    def test_load_seagull_dictionary_reads_ruler_comments(self) -> None:
        """dict2seagull parses a dictionary with ruler comments instead of failing on them."""
        dict2seagull = importlib.import_module("dict2seagull")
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
            avps, commands = dict2seagull.load_seagull_dictionary(path)
            self.assertEqual([a.name for a in avps], ["CS-Service-Info"])
            self.assertEqual(commands, [])


if __name__ == "__main__":
    unittest.main()
