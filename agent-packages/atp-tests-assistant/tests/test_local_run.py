"""Tests of the local run of the tests.

A stand-in for the command line of Playwright reports its arguments and variables, so the
tests need Node.js and no Playwright. selftest.py imports this module. Python 3.9+.
"""

import importlib
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath

from test_run import run_isolated

sys.dont_write_bytecode = True  # keep __pycache__ out of the package
SKILLS = Path(__file__).resolve().parents[1] / ".apm" / "skills"
SCRIPT = SKILLS / "atp-local-tests-run" / "scripts" / "run_local_tests.py"
TESTS = "TestGeneration/tests/TestScenario"
CONFIGURATIONS = "TestGeneration/environment-configuration"
ENVIRONMENT = {"systems": [{"crm": {"connections": [{"HTTP": {"url": "https://crm.example.com/"}}]}}], "p": "hunter2"}
# The variable "MODE" of the run chooses what the stand-in does after its report.
STAND_IN = """
const given = (name) => process.env[name] === undefined ? null : process.env[name];
console.log('Running 1 test using 1 worker');
require('fs').writeFileSync('seen.json', JSON.stringify({
  args: process.argv.slice(2),
  cwd: process.cwd(),
  environment: JSON.parse(given('ATP_ENVGENE_CONFIGURATION') || 'null'),
  token: given('GITLAB_TOKEN'),
  report: given('PLAYWRIGHT_HTML_OPEN'),
}));
console.log('\\u001b[32mcustomerId: 42\\u001b[39m');
console.log('customerId: 42');
if (given('MODE') === 'fail') {
  console.log("browserType.launch: Executable doesn't exist at /ms-playwright/chrome");
  console.log('  1 failed');
  process.exit(1);
}
if (given('MODE') === 'hang') setTimeout(() => {}, 60000);
else console.log('  1 passed (1s)');
"""
PATTERNS = {"customerId": "^customerId: (?P<value>\\d+)$"}


@unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
class LocalRunCase(unittest.TestCase):
    """run_local_tests.py: the selection, the plan, the confirmation, and the run."""

    def setUp(self):
        self.project = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.project, ignore_errors=True)
        self.root = self.project / "my tests"
        self.work = self.root / "TestGeneration"
        self.save()
        self.add("TestGeneration/playwright.config.ts")
        self.add("TestGeneration/node_modules/@playwright/test/cli.js", STAND_IN)
        for name in ("create.spec.ts", "recreate.spec.ts", "Billing (new)/create.test.ts", "types.d.ts"):
            self.add(f"{TESTS}/{name}")
        for name in ("CI-Ivory", "CI-Ivory-2", "dev"):
            self.add(f"{CONFIGURATIONS}/{name}.json", "\ufeff" + json.dumps(ENVIRONMENT))

    def save(self, **settings):
        """Write the config of the project."""
        path = self.project / ".atp-assistant" / "config.json"
        path.parent.mkdir(exist_ok=True)
        config = {"LOCAL_ROOT_FOLDER": str(self.root), "BUSINESS_ID_PATTERNS": PATTERNS, **settings}
        path.write_text(json.dumps(config), encoding="utf-8")

    def add(self, name, text=""):
        """Create a file of the folder of the local tests."""
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def result(self, *args, code=0):
        """Return the JSON result of a run and its progress output."""
        done = run_isolated(SCRIPT, args, self.project, "secret-token")
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        self.assertNotIn("hunter2", done.stdout + done.stderr)
        self.assertNotIn("secret-token", done.stdout + done.stderr)
        return json.loads(done.stdout), done.stderr

    def seen(self):
        """Return what the stand-in saw in its last run."""
        return json.loads((self.work / "seen.json").read_text(encoding="utf-8"))

    def test_the_plan_names_the_run_and_starts_nothing(self):
        """The test and the environment are found by name, and the content of the file is not shown."""
        plan, _ = self.result("--test", "recreate", "--env", "dev", "--var", "API_KEY=hunter2", "--var", "A=b c")
        self.assertEqual((plan["started"], plan["confirm"], plan["same_as_last"]), (False, True, False))
        self.assertEqual((plan["tests"], plan["environment"]), (["recreate.spec.ts"], "dev.json"))
        self.assertEqual(plan["variables"], {"API_KEY": "hidden", "A": "b c"})
        self.assertEqual(plan["discovery"], {"enabled": True, "searches": ["customerId"]})
        self.assertFalse((self.project / ".atp-assistant" / "logs").exists())

    def test_a_run_gets_the_environment_and_reports_the_identifiers(self):
        """One file is selected, the tests get the environment and not the token, and a value counts once."""
        self.save(BUSINESS_IDS_AS_LINKS=True)
        wanted = ("--test", "create.spec.ts", "--env", "ci-ivory", "--repeat", "3", "--yes")
        result, progress = self.result(*wanted)
        self.assertTrue(result["succeeded"])
        self.assertEqual(result["summary"], ["1 passed (1s)"])
        link = "https://crm.example.com/ncobject.jsp?id=42"
        self.assertEqual(result["links"], {"customerId": {"42": [link]}})
        self.assertEqual(progress.count("FOUND customerId=42"), 1)
        self.assertIn(f"LINK customerId=42 {link}", progress)
        self.assertNotIn("tail", result)
        self.assertIn("customerId: 42", Path(result["log_file"]).read_text(encoding="utf-8"))
        seen = self.seen()
        self.assertEqual(seen["environment"], ENVIRONMENT)
        self.assertEqual((seen["token"], seen["report"]), (None, "never"))
        self.assertEqual(Path(seen["cwd"]).resolve(), self.work)
        self.assertEqual((seen["args"][0], seen["args"][2:]), ("test", ["--repeat-each=3"]))
        files = [f"{self.work}/tests/TestScenario/{name}" for name in ("create.spec.ts", "recreate.spec.ts")]
        self.assertEqual([bool(re.search(seen["args"][1], name)) for name in files], [True, False])

    def test_a_scope_a_failure_and_the_other_variable(self):
        """A scope is a tag; a failed run has the tail and the hint, and the search can be off."""
        self.save(BUSINESS_ID_PATTERNS={})
        result, _ = self.result("--scope", "smoke", "--env", "dev", "--var", "MODE=fail", "--yes")
        self.assertEqual((result["succeeded"], result["exit_code"]), (False, 1))
        self.assertIn("  1 failed", result["tail"])
        self.assertIn("npx playwright install", result["hint"])
        self.assertFalse(result["discovery"]["enabled"])
        self.assertNotIn("found", result)
        seen = self.seen()
        self.assertEqual((seen["args"], seen["environment"]), (["test", "-g", "@smoke"], ENVIRONMENT))

    def test_ui_mode_searches_nothing(self):
        """The option goes to Playwright, and nothing is searched."""
        result, _ = self.result("--scope", "@smoke", "--env", "dev", "--ui", "--yes")
        self.assertEqual(self.seen()["args"], ["test", "-g", "@smoke", "--ui"])
        self.assertIn("UI mode", result["discovery"]["message"])

    def test_only_a_repeated_run_needs_no_confirmation(self):
        """Another parameter, or another content of the environment file, asks again."""
        wanted = ("--test", "recreate", "--env", "dev")
        self.result(*wanted, "--yes")
        plan, _ = self.result(*wanted)
        self.assertEqual((plan["confirm"], plan["same_as_last"]), (False, True))
        for changed in (("--var", "A=1"), ("--repeat", "2"), ("--ui",)):
            self.assertTrue(self.result(*wanted, *changed)[0]["confirm"], changed)
        self.add(f"{CONFIGURATIONS}/dev.json", json.dumps({**ENVIRONMENT, "new": 1}))
        self.assertTrue(self.result(*wanted)[0]["confirm"])
        self.save(RUN_TESTS_CONFIRM=False)
        self.assertFalse(self.result(*wanted)[0]["confirm"])

    def test_a_run_that_takes_too_long_is_stopped(self):
        """The error keeps the log and what was found until then."""
        error, _ = self.result(
            "--test", "recreate", "--env", "dev", "--var", "MODE=hang", "--timeout", "3", "--yes", code=1
        )
        self.assertEqual((error["error"], error["found"]), ("timeout", {"customerId": ["42"]}))
        self.assertTrue(Path(error["log_file"]).is_file())

    def test_what_does_not_name_one_thing_runs_nothing(self):
        """A name that fits several files or none, and the same for an environment."""
        cases = (
            (("--test", "create", "--env", "dev"), "test_ambiguous"),
            (("--test", "creat", "--env", "dev"), "test_not_found"),
            (("--test", "types", "--env", "dev"), "test_not_found"),
            (("--test", "recreate"), "environment_missing"),
            (("--test", "recreate", "--env", "ivor"), "environment_ambiguous"),
            (("--test", "recreate", "--env", "prod"), "environment_not_found"),
            (("--test", "recreate", "--env", "dev", "--var", "ATP_ENVGENE_CONFIGURATION={}"), "bad_argument"),
        )
        for args, code in cases:
            self.assertEqual(self.result(*args, "--yes", code=1)[0]["error"], code, args)
        found = self.result("--test", "Billing (new)/create", "--env", "CI-Ivory.json")[0]
        self.assertEqual(found["tests"], ["Billing (new)/create.test.ts"])

    def test_a_folder_that_is_not_ready_runs_nothing(self):
        """The environment file, Playwright, its config, the subfolders, and the folder itself."""
        wanted = ("--test", "recreate", "--env", "dev", "--yes")

        def error():
            return self.result(*wanted, code=1)[0]["error"]

        self.add(f"{CONFIGURATIONS}/dev.json", "{")
        self.assertEqual(error(), "environment_unreadable")
        shutil.rmtree(self.work / "node_modules")
        self.assertEqual(error(), "playwright_missing")
        (self.work / "playwright.config.ts").unlink()
        self.assertEqual(error(), "playwright_config_missing")
        shutil.rmtree(self.root / CONFIGURATIONS)
        self.assertEqual(error(), "local_root_invalid")
        shutil.rmtree(self.root)
        self.assertEqual(error(), "local_root_invalid")
        self.save(LOCAL_ROOT_FOLDER="")
        self.assertEqual(error(), "local_root_missing")

    def test_a_pattern_that_cannot_be_used_runs_nothing(self):
        """The same check as for the pipeline."""
        self.save(BUSINESS_ID_PATTERNS={"customerId": "no group"})
        error, _ = self.result("--test", "recreate", "--env", "dev", "--yes", code=1)
        self.assertEqual(error["error"], "invalid_pattern")

    def test_extra_vars_names_the_environment_that_the_request_leaves_out(self):
        """--env wins; a file of EXTRA_VARS that the folder lacks runs nothing, and nothing replaces it."""

        def extra(filename):
            pair = f"A=1,ENV_CONFIGURATION_TEMPLATE_FILENAME={filename}"
            self.save(variables={"EXTRA_VARS": pair})

        extra("CI-Ivory.json")
        plan = self.result("--test", "recreate")[0]
        self.assertEqual((plan["environment"], plan["environment_source"]), ("CI-Ivory.json", "EXTRA_VARS"))
        plan = self.result("--test", "recreate", "--env", "dev")[0]
        self.assertEqual((plan["environment"], plan["environment_source"]), ("dev.json", "--env"))
        for filename, code in (("CI.json", "environment_not_found"), ("../dev.json", "env_config_unresolved")):
            extra(filename)
            self.assertEqual(self.result("--test", "recreate", code=1)[0]["error"], code, filename)
        self.save(variables={"EXTRA_VARS": "A=1"})
        for name in ("CI-Ivory", "CI-Ivory-2"):
            (self.root / CONFIGURATIONS / f"{name}.json").unlink()
        plan = self.result("--test", "recreate")[0]
        self.assertEqual((plan["environment"], plan["environment_source"]), ("dev.json", "only file"))


class FilePatternCase(unittest.TestCase):
    """The expression that selects one test file."""

    def test_it_matches_that_file_with_either_separator(self):
        """Characters of the name that mean something in an expression stand for themselves."""
        sys.path.insert(0, str(SCRIPT.parent))
        self.addCleanup(sys.path.remove, str(SCRIPT.parent))
        pattern = importlib.import_module("run_local_tests").file_pattern(PurePosixPath("tests/a (1)+.spec.ts"))
        self.assertTrue(re.search(pattern, "/home/x/tests/a (1)+.spec.ts"))
        self.assertTrue(re.search(pattern, "C:\\x\\tests\\a (1)+.spec.ts"))
        self.assertFalse(re.search(pattern, "/home/x/tests/a (1)+.spec.tsx"))
        self.assertFalse(re.search(pattern, "/home/x/othertests/a (1)+.spec.ts"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
