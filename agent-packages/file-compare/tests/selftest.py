"""Self-test of the scripts of the file-compare package.

Run: python tests/selftest.py

It writes sample files into a temporary folder, runs manage_config.py and compare_files.py
against them, and checks the output, the comparison folder, and the engines of the modes:
the identical pair, the changed value with its coordinate, the keyed array that ignores
the order and reports under the key, the unordered array of primitives, the ordered array
that keeps an inserted item in place, the rules of the config and of the command line, the
XPath of the XML text and attribute changes, the columns of a changed text line, the keyed
rows of a CSV file, and the errors: a missing file, a format mismatch, a parse error, and
the wrong values of the config. The module selftest_commands compares the command files of
.apm/prompts/ with the command skills of the package. How the agent reads a request is not
tested.

Requires Python 3.9 or later.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import selftest_commands

sys.dont_write_bytecode = True  # keep __pycache__ out of the package
PACKAGE = Path(__file__).resolve().parents[1]
SKILLS = PACKAGE / ".apm" / "skills"
CONFIG_SCRIPT = SKILLS / "diff-config-manage" / "scripts" / "manage_config.py"
COMPARE_SCRIPT = SKILLS / "diff-files-compare" / "scripts" / "compare_files.py"


class Harness(unittest.TestCase):
    """A workspace with sample files in a temporary folder, and one script run per call."""

    def setUp(self):
        self.workspace = Path(tempfile.mkdtemp(prefix="file-compare-selftest-"))
        self.files = self.workspace / "files"
        self.output = self.workspace / "out"
        self.files.mkdir()

    def tearDown(self):
        shutil.rmtree(self.workspace, ignore_errors=True)

    def write(self, name, text):
        """Write one sample file and return its path, with its line endings as they are."""
        path = self.files / name
        with path.open("w", encoding="utf-8", newline="") as stream:
            stream.write(text)
        return path

    def run_script(self, script, *arguments):
        """Run one script from the workspace, and return (code, stdout, stderr)."""
        process = subprocess.run(
            [sys.executable, str(script), *arguments],
            cwd=self.workspace,
            capture_output=True,
            check=False,
            text=True,
            encoding="utf-8",
        )
        return process.returncode, process.stdout, process.stderr

    def configure(self, **values):
        """Set the keys of the config in one call of manage_config.py."""
        arguments = []
        for key, value in values.items():
            arguments += ["--set", f"{key}={value}"]
        code, _, stderr = self.run_script(CONFIG_SCRIPT, *arguments)
        self.assertEqual(code, 0, stderr)
        return self.workspace / ".file-compare" / "config.json"

    def compare(self, *arguments):
        """Run compare_files.py, and return (code, stdout, stderr)."""
        return self.run_script(COMPARE_SCRIPT, *arguments)

    def compare_pair(self, name, text_a, text_b, *arguments):
        """Write the two files of a format, compare them, and return the result."""
        path_a = self.write(f"a.{name}", text_a)
        path_b = self.write(f"b.{name}", text_b)
        return self.compare("--a", str(path_a), "--b", str(path_b), *arguments)

    def read_json(self, path):
        """Read one JSON file of the comparison folder."""
        return json.loads(path.read_text(encoding="utf-8"))

    def latest_folder(self):
        """Return the one comparison folder of the output, for the tests that compare once."""
        folders = [path for path in self.output.iterdir() if path.is_dir()]
        self.assertEqual(len(folders), 1, [path.name for path in folders])
        return folders[0]

    def diff_of_identical(self):
        """Return the diff.json of the last comparison, whatever its exit code."""
        return self.read_json(self.latest_folder() / "diff.json")

    def assert_error(self, code, stdout, stderr, error):
        """Assert that one run of a script failed with the error code."""
        self.assertEqual(code, 2, stdout)
        payload = json.loads(stderr)
        self.assertEqual(payload["error"], error, payload)

    def assert_differences(self, differences, expected):
        """Assert that the differences hold the (op, path) pairs of the expectation."""
        self.assertEqual([(entry["op"], entry["path"]) for entry in differences], expected)


class TestConfig(Harness):
    """The creation and the change of the config."""

    def test_creates_the_config_when_there_is_none(self):
        """A missing config is created in the working directory, with the defaults."""
        code, output, _ = self.run_script(CONFIG_SCRIPT)
        self.assertEqual(code, 0)
        self.assertIn("Created", output)
        self.assertIn("| `OUTPUT_DIR` | not set |", output)
        self.assertIn("| `ARRAY_MODE` | `ordered` |", output)
        self.assertTrue((self.workspace / ".file-compare" / "config.json").is_file())

    def test_sets_and_removes_a_value(self):
        """A set value is written, and an empty value removes the key again."""
        self.run_script(CONFIG_SCRIPT)
        code, output, _ = self.run_script(
            CONFIG_SCRIPT, "--set", f"OUTPUT_DIR={self.output}", "--set", "ARRAY_MODE=unordered"
        )
        self.assertEqual(code, 0)
        self.assertIn("`ARRAY_MODE`", output)
        self.assertIn("| `ARRAY_MODE` | `unordered` |", output)
        code, output, _ = self.run_script(CONFIG_SCRIPT, "--set", "ARRAY_MODE=")
        self.assertEqual(code, 0)
        self.assertIn("| `ARRAY_MODE` | `ordered` |", output)

    def test_sets_the_rules_of_the_arrays(self):
        """A rule list is checked and stored as JSON."""
        self.run_script(CONFIG_SCRIPT)
        rules = '[{"path": "$.users[*]", "mode": "keyed", "key": "id"}]'
        code, output, _ = self.run_script(CONFIG_SCRIPT, "--set", f"ARRAYS={rules}")
        self.assertEqual(code, 0)
        self.assertIn("| `ARRAYS` |", output)
        code, _, stderr = self.run_script(CONFIG_SCRIPT, "--set", "ARRAYS={}")
        self.assertEqual(code, 2, stderr)
        self.assertEqual(json.loads(stderr)["error"], "invalid_value")

    def test_rejects_a_wrong_mode(self):
        """A mode outside the three is refused, and the config keeps its value."""
        self.run_script(CONFIG_SCRIPT)
        code, _, stderr = self.run_script(CONFIG_SCRIPT, "--set", "ARRAY_MODE=sorted")
        self.assertEqual(code, 2, stderr)
        self.assertEqual(json.loads(stderr)["error"], "invalid_value")
        _, output, _ = self.run_script(CONFIG_SCRIPT)
        self.assertIn("| `ARRAY_MODE` | `ordered` |", output)

    def test_rejects_an_unknown_key(self):
        """A key that the config does not hold is refused, and nothing is written."""
        self.run_script(CONFIG_SCRIPT)
        code, _, stderr = self.run_script(CONFIG_SCRIPT, "--set", "GITLAB_URL=x")
        self.assertEqual(code, 2, stderr)
        self.assertEqual(json.loads(stderr)["error"], "unknown_key")


class TestJson(Harness):
    """The comparison of two JSON files."""

    def test_reports_no_difference_for_identical_files(self):
        """Identical files exit with 0, and the diff holds no differences."""
        text = '{"name": "x", "items": [1, 2, 3]}'
        code, output, _ = self.compare_pair("json", text, text, "--output", str(self.output))
        self.assertEqual(code, 0, output)
        self.assertIn("IDENTICAL", output)
        self.assertEqual(self.diff_of_identical()["differences"], [])

    def diff_of_identical(self):
        """Return the diff.json of the last comparison, whatever its exit code."""
        return self.read_json(self.latest_folder() / "diff.json")

    def test_reports_a_changed_value_with_its_jsonpath(self):
        """A changed value reports at its JSONPath, with the old and the new value."""
        _, _, _ = self.compare_pair("json", '{"name": "x"}', '{"name": "y"}', "--output", str(self.output))
        data = self.diff_of_identical()
        self.assert_differences(data["differences"], [("changed", "$.name")])
        self.assertEqual(data["differences"][0]["old"], "x")
        self.assertEqual(data["differences"][0]["new"], "y")

    def test_reports_the_added_and_removed_keys(self):
        """A key that one side holds alone is added or removed at its path."""
        _, _, _ = self.compare_pair("json", '{"a": 1, "b": 2}', '{"a": 1, "c": 3}', "--output", str(self.output))
        data = self.diff_of_identical()
        self.assert_differences(data["differences"], [("removed", "$.b"), ("added", "$.c")])

    def test_the_ordered_mode_reports_a_rearranged_array(self):
        """The order counts by default: a rearranged array of primitives reports."""
        _, _, _ = self.compare_pair("json", '{"tags": [1, 2, 3]}', '{"tags": [3, 2, 1]}', "--output", str(self.output))
        data = self.diff_of_identical()
        self.assertTrue(data["differences"])

    def test_the_unordered_mode_ignores_the_order(self):
        """With the unordered mode the same pair holds no differences."""
        code, _, _ = self.compare_pair(
            "json",
            '{"tags": [1, 2, 3]}',
            '{"tags": [3, 2, 1]}',
            "--array",
            "$.tags[*]=unordered",
            "--output",
            str(self.output),
        )
        self.assertEqual(code, 0)
        self.assertEqual(self.diff_of_identical()["differences"], [])

    def test_a_keyed_array_reports_under_the_key(self):
        """The keyed mode pairs by the key and reports the change under it."""
        text_a = '{"users": [{"id": "AA", "name": "Joe"}, {"id": "BB", "name": "James"}]}'
        text_b = '{"users": [{"id": "BB", "name": "Brown"}, {"id": "AA", "name": "Joe"}]}'
        _, _, _ = self.compare_pair(
            "json", text_a, text_b, "--array", "$.users[*]=keyed:id", "--output", str(self.output)
        )
        data = self.diff_of_identical()
        self.assert_differences(data["differences"], [("changed", "$.users[id=BB].name")])
        self.assertEqual(data["differences"][0]["old"], "James")

    def test_a_keyed_array_reports_the_added_and_removed_items(self):
        """An item that one side holds alone is added or removed under its key."""
        text_a = '{"users": [{"id": "AA", "name": "Joe"}, {"id": "BB", "name": "James"}]}'
        text_b = '{"users": [{"id": "AA", "name": "Joe"}, {"id": "CC", "name": "Mike"}]}'
        _, _, _ = self.compare_pair(
            "json", text_a, text_b, "--mode", "keyed", "--key", "id", "--output", str(self.output)
        )
        data = self.diff_of_identical()
        self.assert_differences(data["differences"], [("removed", "$.users[id=BB]"), ("added", "$.users[id=CC]")])

    def test_the_rules_of_the_config_apply(self):
        """A rule of the config sets the mode of the array it names."""
        self.configure(ARRAYS='[{"path": "$.tags[*]", "mode": "unordered"}]')
        code, _, _ = self.compare_pair(
            "json", '{"tags": [1, 2, 3]}', '{"tags": [3, 2, 1]}', "--output", str(self.output)
        )
        self.assertEqual(code, 0)

    def test_an_inserted_item_does_not_shift_the_tail(self):
        """An item inserted in the middle reports once, and the tail stays in place."""
        _, _, _ = self.compare_pair(
            "json", '{"n": [1, 2, 3, 4]}', '{"n": [1, 2, 9, 3, 4]}', "--output", str(self.output)
        )
        data = self.diff_of_identical()
        self.assert_differences(data["differences"], [("added", "$.n[2]")])

    def test_a_changed_array_item_reports_at_its_index(self):
        """A paired pair of unequal items reports the change at its index."""
        _, _, _ = self.compare_pair("json", '{"n": [1, 2, 3]}', '{"n": [1, 8, 3]}', "--output", str(self.output))
        data = self.diff_of_identical()
        self.assert_differences(data["differences"], [("changed", "$.n[1]")])

    def test_fails_when_a_keyed_array_has_no_key(self):
        """The keyed mode without a key fails, and names the array."""
        code, _, stderr = self.compare_pair(
            "json", '{"users": [{"id": 1}]}', '{"users": [{"id": 1}]}', "--mode", "keyed"
        )
        self.assert_error(code, "", stderr, "invalid_value")
        self.assertIn("$.users", json.loads(stderr)["message"])


class TestXml(Harness):
    """The comparison of two XML files."""

    def test_reports_a_changed_text_with_its_xpath(self):
        """A changed text reports at the text() of its element."""
        _, _, _ = self.compare_pair(
            "xml",
            "<document><para>one</para><para>two</para></document>",
            "<document><para>one</para><para>three</para></document>",
            "--output",
            str(self.output),
        )
        data = self.diff_of_identical()
        self.assert_differences(data["differences"], [("changed", "/document/para[2]/text()")])
        self.assertEqual(data["differences"][0]["old"], "two")

    def test_reports_a_changed_attribute_with_its_xpath(self):
        """A changed attribute reports at the @attr of its element."""
        _, _, _ = self.compare_pair(
            "xml",
            '<document><section ref="1"/></document>',
            '<document><section ref="2"/></document>',
            "--output",
            str(self.output),
        )
        data = self.diff_of_identical()
        self.assert_differences(data["differences"], [("changed", "/document/section[1]/@ref")])

    def test_ignores_the_indentation_of_the_files(self):
        """Pretty-printed and single-line XML with the same data are identical."""
        pretty = '<document>\n  <section ref="1">\n    <para>one</para>\n  </section>\n</document>\n'
        flat = '<document><section ref="1"><para>one</para></section></document>'
        code, _, _ = self.compare_pair("xml", pretty, flat, "--output", str(self.output))
        self.assertEqual(code, 0)

    def test_the_unique_attribute_keys_the_elements(self):
        """Elements that a unique attribute keys compare wherever they stand."""
        text_a = '<doc><section id="1">a</section><section id="2">b</section></doc>'
        text_b = '<doc><section id="2">b</section><section id="1">a</section></doc>'
        code, _, _ = self.compare_pair("xml", text_a, text_b, "--uniqueattrs", "id", "--output", str(self.output))
        self.assertEqual(code, 0)

    def test_a_keyed_element_reports_under_its_key(self):
        """A change of a keyed element reports at its attribute predicate, wherever the
        element stands."""
        text_a = '<doc><section id="1">a</section><section id="2">b</section></doc>'
        text_b = '<doc><section id="2">b</section><section id="1">c</section></doc>'
        _, _, _ = self.compare_pair("xml", text_a, text_b, "--uniqueattrs", "id", "--output", str(self.output))
        data = self.diff_of_identical()
        self.assert_differences(data["differences"], [("changed", "/doc/section[@id='1']/text()")])
        self.assertEqual(data["differences"][0]["old"], "a")

    def test_reports_an_added_element(self):
        """An element that one side holds alone is added or removed at its position."""
        _, _, _ = self.compare_pair(
            "xml",
            "<doc><para>one</para></doc>",
            "<doc><para>one</para><para>two</para></doc>",
            "--output",
            str(self.output),
        )
        data = self.diff_of_identical()
        self.assert_differences(data["differences"], [("added", "/doc/para[2]")])

    def test_fails_on_broken_xml(self):
        """A file that holds no XML is a parse error."""
        code, _, stderr = self.compare_pair("xml", "<doc></not-xml>", "<doc/>")
        self.assert_error(code, "", stderr, "parse_error")


class TestText(Harness):
    """The comparison of two text files."""

    def test_reports_a_changed_line_with_its_columns(self):
        """A changed line reports at its number and its first differing characters."""
        _, _, _ = self.compare_pair("txt", "alpha\nbeta one\n", "alpha\nbeta two\n", "--output", str(self.output))
        data = self.diff_of_identical()
        self.assert_differences(data["differences"], [("changed", "L2:C6-8")])
        self.assertEqual(data["differences"][0]["old"], "beta one")

    def test_reports_the_added_and_removed_lines(self):
        """A line that one side holds alone is added or removed at its line."""
        _, _, _ = self.compare_pair("txt", "one\ntwo\n", "one\nmid\ntwo\n", "--output", str(self.output))
        data = self.diff_of_identical()
        self.assert_differences(data["differences"], [("added", "L2")])

    def test_the_whitespace_modes_ignore_the_indentation(self):
        """With the leading mode the indentation of the lines does not count."""
        code, _, _ = self.compare_pair(
            "txt", "one\n  two\n", "one\ntwo\n", "--whitespace", "leading", "--output", str(self.output)
        )
        self.assertEqual(code, 0)

    def test_the_line_endings_do_not_count(self):
        """A file with CRLF and a file with LF hold the same lines."""
        code, _, _ = self.compare_pair("txt", "one\r\ntwo\r\n", "one\ntwo\n", "--output", str(self.output))
        self.assertEqual(code, 0)


class TestCsv(Harness):
    """The comparison of two CSV files."""

    def test_reports_a_changed_cell_with_its_row_and_column(self):
        """A changed cell reports at its row and its column number."""
        _, _, _ = self.compare_pair(
            "csv", "id,name\n1,alpha\n2,beta\n", "id,name\n1,alpha\n2,gamma\n", "--output", str(self.output)
        )
        data = self.diff_of_identical()
        self.assert_differences(data["differences"], [("changed", "R3:C2")])

    def test_the_key_column_keys_the_rows(self):
        """With a key column the rows compare wherever they stand, and the path shows the
        key and the header name."""
        text_a = "id,name\n1,alpha\n2,beta\n"
        text_b = "id,name\n2,gamma\n1,alpha\n"
        _, _, _ = self.compare_pair("csv", text_a, text_b, "--csv-key", "id", "--output", str(self.output))
        data = self.diff_of_identical()
        self.assert_differences(data["differences"], [("changed", "R[2]:Cname")])
        self.assertEqual(data["differences"][0]["old"], "beta")

    def test_the_rows_of_a_keyed_file_can_move(self):
        """Reordering the rows of a keyed file holds no differences."""
        text_a = "id,name\n1,alpha\n2,beta\n"
        text_b = "id,name\n2,beta\n1,alpha\n"
        code, _, _ = self.compare_pair("csv", text_a, text_b, "--csv-key", "1", "--output", str(self.output))
        self.assertEqual(code, 0)

    def test_fails_on_an_unknown_key_column(self):
        """A key column that no header holds is an invalid value."""
        code, _, stderr = self.compare_pair("csv", "id,name\n1,a\n", "id,name\n1,a\n", "--csv-key", "nope")
        self.assert_error(code, "", stderr, "invalid_value")


class TestErrors(Harness):
    """The errors of the comparison."""

    def test_fails_on_a_missing_file(self):
        """A file that does not exist is an error."""
        path = self.write("a.txt", "one\n")
        self.assert_error(*self.compare("--a", str(path), "--b", str(path) + ".gone"), "file_missing")

    def test_fails_on_a_format_mismatch(self):
        """Files of two formats are an error."""
        path_a = self.write("a.json", "{}")
        path_b = self.write("b.txt", "{}")
        self.assert_error(*self.compare("--a", str(path_a), "--b", str(path_b)), "format_mismatch")

    def test_fails_on_an_unsupported_extension(self):
        """An extension that names no format is an error."""
        path_a = self.write("a.docx", "one")
        path_b = self.write("b.docx", "one")
        self.assert_error(*self.compare("--a", str(path_a), "--b", str(path_b)), "format_unsupported")

    def test_fails_on_broken_json(self):
        """A JSON file that holds no JSON is a parse error."""
        code, _, stderr = self.compare_pair("json", "{not json", "{}")
        self.assert_error(code, "", stderr, "parse_error")

    def test_fails_without_an_output_folder(self):
        """Without OUTPUT_DIR the script asks for the folder by failing."""
        path = self.write("a.txt", "one\n")
        self.assert_error(*self.compare("--a", str(path), "--b", str(path)), "output_dir_missing")

    def test_the_option_wins_over_the_config_for_the_output(self):
        """An output folder of the command line holds the comparison without the config."""
        path = self.write("a.txt", "one\n")
        code, _, _ = self.compare("--a", str(path), "--b", str(path), "--output", str(self.output))
        self.assertEqual(code, 0)
        self.assertTrue((self.latest_folder() / "diff.json").is_file())


class TestArtifacts(Harness):
    """The folder of a comparison."""

    def test_the_folder_holds_the_three_files(self):
        """The folder holds the report, the diff, and the HTML page."""
        self.configure(OUTPUT_DIR=str(self.output))
        self.compare_pair("txt", "one\n", "two\n")
        folder = self.latest_folder()
        for name in ("report.md", "diff.json", "report.html"):
            self.assertTrue((folder / name).is_file(), name)
        report = (folder / "report.md").read_text(encoding="utf-8")
        self.assertIn("DIFFERENT", report)
        self.assertIn("| Changed | `L1", report)
        page = (folder / "report.html").read_text(encoding="utf-8")
        self.assertIn("<!DOCTYPE html>", page)
        self.assertIn("L1", page)
        data = self.read_json(folder / "diff.json")
        self.assertFalse(data["identical"])
        self.assertEqual(data["format"], "text")
        self.assertEqual(data["options"]["whitespace"], "none")

    def test_the_report_holds_the_options(self):
        """The report names the options the comparison applied."""
        self.configure(OUTPUT_DIR=str(self.output), ARRAYS='[{"path": "$.a[*]", "mode": "unordered"}]')
        self.compare_pair("json", '{"a": [1]}', '{"a": [2]}')
        report = (self.latest_folder() / "report.md").read_text(encoding="utf-8")
        self.assertIn("1 array rule(s)", report)


def load_tests(loader, tests, _pattern):
    """Add the tests of selftest_commands to the tests of this module."""
    tests.addTests(loader.loadTestsFromModule(selftest_commands))
    return tests


if __name__ == "__main__":
    unittest.main(verbosity=2)
