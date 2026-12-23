"""Self-test of the generation runs of the seagull-diameter-scenarios package.

Run: python tests/selftest.py (this module is imported there), or this file alone.

It holds the helpers of the generation, run_generator and run_external, the
arguments of the template and of the external data file, and the tests that
start Seagull: the dry runs of the generated scenarios and templates in the
Seagull image, and the handling of the dictionary input of the generator. The
dry runs skip unless SEAGULL_IMAGE names an image and `sh` and `docker` work.

Requires Python 3.9 or later.
"""

from __future__ import annotations

import importlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True  # keep __pycache__ out of the package
SKILLS = Path(__file__).resolve().parents[1] / ".apm" / "skills"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
GENERATE_DIR = SKILLS / "seagull-diameter-generate-scenarios" / "scripts"
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(GENERATE_DIR))
sys.path.insert(0, str(SKILLS / "seagull-diameter-externalize-scenarios" / "scripts"))
generate = importlib.import_module("generate_scenarios")
dictionary_tests = importlib.import_module("selftest_dictionaries")
to_external = importlib.import_module("scenario_to_external")
IMAGE = os.environ.get("SEAGULL_IMAGE", "")

TEMPLATE_ARGS = (
    "--option",
    "mode=template",
    "--placeholder",
    "Subscription-Id/Subscription-Id-Data=SUBSCRIBER_ID",
    "--placeholder",
    "3GPP-Charging-Id=CHARGING_ID_HEX",
    "--placeholder",
    "Auth-Application-Id=APP_ID",
)

EXTERNAL_ARGS = (
    "--placeholder",
    "Session-Id=SID",
    "--placeholder",
    "Subscription-Id-Data=MSISDN",
    "--placeholder",
    "3GPP-Charging-Id=CHARGING",
)


def run_generator(
    out: Path,
    steps: Path = FIXTURES / "steps",
    extra: tuple = (),
    dictionary: Path | None = None,
) -> tuple[int, str, str]:
    """Run the generator; return the exit status, its output, and its error output."""
    path = dictionary or dictionary_tests.converted_gy()
    argv = ["--steps", str(steps), "--dictionary", str(path)]
    argv += ["--out", str(out), *extra]
    stdout, stderr = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        status = generate.main(argv)
    return status, stdout.getvalue(), stderr.getvalue()


def run_external(source: Path, out: Path, *extra: str) -> tuple[int, str, str]:
    """Run the externalize script on a generation; return status, output, error."""
    argv = [str(source / "scenario"), "--out", str(out), *extra]
    stdout, stderr = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        status = to_external.main(argv)
    return status, stdout.getvalue(), stderr.getvalue()


@unittest.skipUnless(IMAGE, "set SEAGULL_IMAGE for the dry run")
class DryRunTest(unittest.TestCase):
    """The generated scenarios complete against the stub OCS in the Seagull image."""

    def dry_run(self, extra: tuple = ()) -> None:
        """Generate with the options, run dry-run.sh, and expect 1 call per scenario."""
        script = GENERATE_DIR / "dry-run.sh"
        with tempfile.TemporaryDirectory(prefix="seagull-selftest-") as folder:
            status, _, error = run_generator(Path(folder), extra=extra)
            self.assertEqual(status, 0, error)
            command = ["sh", str(script), folder, IMAGE]
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        line = "successful calls: 1, failed calls: 0"
        self.assertEqual(result.stdout.count(line), 2, result.stdout)

    def test_dry_run(self) -> None:
        """dry-run.sh exits with 0 and reports 1 successful call per scenario."""
        self.dry_run()

    def test_dry_run_with_tags(self) -> None:
        """Seagull accepts the default section, counters, log, presence, and pause."""
        options = (
            "log=true",
            "check-presence=true",
            "generated-session-id=true",
            "wait-ms=100",
        )
        extra: tuple = ()
        for option in options:
            extra += ("--option", option)
        self.dry_run(extra)

    def test_dry_run_of_a_rendered_template(self) -> None:
        """A template, rendered from its values file, runs like a ready scenario."""
        self.dry_run(TEMPLATE_ARGS)

    def test_dry_run_reading_from_the_data_file(self) -> None:
        """Three calls take three rows: Session-Id, MSISDN, and a hex value from the file."""
        script = GENERATE_DIR / "dry-run.sh"
        with tempfile.TemporaryDirectory(prefix="seagull-selftest-") as folder:
            source, out = Path(folder) / "gen", Path(folder) / "ext"
            self.assertEqual(run_generator(source)[0], 0)
            status, _, error = run_external(source, out, *EXTERNAL_ARGS, "--calls", "3")
            self.assertEqual(status, 0, error)
            data = out / "scenario" / "external-data.csv"
            rows = [
                '"TEST-A-2";"491700000002";"0x000000a2";',
                '"TEST-A-3";"491700000003";"0x000000a3";',
            ]
            data.write_text(data.read_text("ascii") + "\n".join(rows) + "\n", "ascii")
            command = ["sh", str(script), str(out), IMAGE]
            result = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        line = "successful calls: 3, failed calls: 0"
        self.assertEqual(result.stdout.count(line), 2, result.stdout)

    def test_dry_run_with_native_variables(self) -> None:
        """Native variables set once and restored in the next step run."""
        extra = ("--option", "mode=template", "--option", "substitution=native")
        self.dry_run((*extra, "--placeholder", "Origin-Realm=REALM"))


class DictionaryInputTest(unittest.TestCase):
    """The generator takes one Seagull dictionary, and stops when it has none."""

    def run_without_setting(self, *extra: str) -> tuple[int, Path, str]:
        """Generate with no setting; return the status, the output folder, and the error."""
        out = Path(tempfile.mkdtemp(prefix="seagull-selftest-")) / "out"
        self.addCleanup(shutil.rmtree, out.parent, ignore_errors=True)
        argv = ["--steps", str(FIXTURES / "steps"), "--out", str(out), *extra]
        stderr = io.StringIO()
        patch = mock.patch.object(generate.seagull_config, "resolve", return_value=("", ""))
        with patch, redirect_stdout(io.StringIO()), redirect_stderr(stderr):
            status = generate.main(argv)
        return status, out, stderr.getvalue()

    def test_no_dictionary_stops_and_says_how_to_get_one(self) -> None:
        """Without --dictionary and a setting nothing is written; the error names the way out."""
        status, out, error = self.run_without_setting()
        self.assertEqual(status, 1)
        self.assertIn("there is no Seagull dictionary", error)
        self.assertIn("/seagull-diameter-dictionary-convert", error)
        self.assertFalse(out.exists())

    def test_a_folder_is_not_a_dictionary(self) -> None:
        """A folder stops the run: the generator takes one file."""
        status, _, error = self.run_without_setting("--dictionary", str(FIXTURES))
        self.assertEqual(status, 1)
        self.assertIn("is a folder; give the one Seagull dictionary file", error)

    def test_a_missing_file_stops_the_run(self) -> None:
        """A path that is no file stops the run."""
        status, out, error = self.run_without_setting("--dictionary", str(FIXTURES / "none.xml"))
        self.assertEqual(status, 1)
        self.assertIn("does not exist", error)
        self.assertFalse(out.exists())

    def test_the_setting_supplies_the_dictionary(self) -> None:
        """SEAGULL_DICTIONARY_PATH is used when --dictionary is absent."""
        out = Path(tempfile.mkdtemp(prefix="seagull-selftest-")) / "out"
        self.addCleanup(shutil.rmtree, out.parent, ignore_errors=True)
        path = str(dictionary_tests.converted_gy())
        argv = ["--steps", str(FIXTURES / "steps"), "--out", str(out)]
        patch = mock.patch.object(generate.seagull_config, "resolve", return_value=(path, "test"))
        with patch, redirect_stdout(io.StringIO()):
            self.assertEqual(generate.main(argv), 0)
        self.assertTrue((out / "dictionary" / "diameter-dictionary.xml").is_file())

    def test_enumeration_names_need_the_values_in_the_dictionary(self) -> None:
        """A dictionary converted with --no-comments lists no values, so a name is refused."""
        dictionary = dictionary_tests.converted_gy("--no-comments")
        status, _, error = run_generator(
            Path(tempfile.mkdtemp(prefix="seagull-selftest-")) / "out", dictionary=dictionary
        )
        self.assertEqual(status, 1)
        self.assertIn("the dictionary lists no values for Enumerated", error)


if __name__ == "__main__":
    unittest.main()
