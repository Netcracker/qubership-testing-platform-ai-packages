"""Self-test of the scripts of the allure-results-compare package.

Run: python tests/selftest.py

It writes a synthetic results tree into a temporary folder, runs list_results.py,
manage_config.py, and compare_results.py against it, and checks the output and the
comparison folder: the table of the runs, the date filter, the creation and the change of
the config, the comparison of identical runs, the report of one failed testcase with its
failed step and message, the rejection of unrelated testcase sets, the contents of the
comparison folder, and the errors: a missing output folder, a missing run, a run that
matches several, and a wrong threshold. The module selftest_s3 checks the S3 source
against a fake S3 endpoint, and the module selftest_golden checks the snapshot format
against the golden vector of docs/qa/data/Snapshot. The module selftest_commands
compares the command files of .apm/prompts/ with the command skills of the package. How
the agent reads a request is not tested.

Requires Python 3.9 or later.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

import selftest_commands
import selftest_golden
import selftest_s3

s3_source = selftest_s3.s3_source

sys.dont_write_bytecode = True  # keep __pycache__ out of the package
PACKAGE = Path(__file__).resolve().parents[1]
SKILLS = PACKAGE / ".apm" / "skills"
LIST_SCRIPT = SKILLS / "allure-results-list" / "scripts" / "list_results.py"
CONFIG_SCRIPT = SKILLS / "allure-config-manage" / "scripts" / "manage_config.py"
COMPARE_SCRIPT = SKILLS / "allure-results-compare" / "scripts" / "compare_results.py"

DAY_1, TIME_1 = "2027-01-01", "01-00-00"
DAY_2, TIME_2 = "2027-01-02", "01-00-00"
DAY_3, TIME_3 = "2027-01-03", "01-00-00"
DAY_4, TIME_4 = "2027-01-04", "01-00-00"
RUN_1, RUN_2, RUN_3, RUN_4 = (
    f"{DAY_1}/{TIME_1}",
    f"{DAY_2}/{TIME_2}",
    f"{DAY_3}/{TIME_3}",
    f"{DAY_4}/{TIME_4}",
)

DYNAMIC_STEP = "Prepare ${db} = backup-test-%s"


def step(name, status="passed", children=None, message=None):
    """Return one step of a testcase, with children and an optional failure message."""
    entry = {"name": name, "status": status, "steps": children or []}
    if message:
        entry["statusDetails"] = {"message": message}
    return entry


def result(full_name, display_name, status, steps, message=None):
    """Return one Allure result file content, as the runner writes it."""
    entry = {
        "uuid": str(uuid.uuid4()),
        "name": display_name,
        "fullName": full_name,
        "historyId": uuid.uuid4().hex,
        "testCaseId": uuid.uuid4().hex,
        "status": status,
        "start": 1797299152402,
        "stop": 1797299152419,
        "steps": steps,
    }
    if message:
        entry["statusDetails"] = {"message": message}
    return entry


def base_tests(token, failed=False):
    """Return 20 testcases; the seventh fails in a nested step when failed is true."""
    tests = []
    for index in range(1, 21):
        full_name = f"Tests.Suite.Test {index:02d}"
        steps = [
            step(DYNAMIC_STEP % token, children=[step("RequestsLibrary.POST On Session")]),
            step(f"Do Work {index}"),
            step(f"Verify Result {index}"),
        ]
        if failed and index == 7:
            steps = [
                step(DYNAMIC_STEP % token, children=[step("RequestsLibrary.POST On Session")]),
                step(
                    "Connect To Database",
                    children=[
                        step("RequestsLibrary.POST On Session", status="failed", message="expected 200, got 500")
                    ],
                ),
            ]
            tests.append((full_name, f"Test {index:02d}", "failed", steps, "expected 200, got 500"))
        else:
            tests.append((full_name, f"Test {index:02d}", "passed", steps, None))
    return tests


def renamed_tests(token):
    """Return the base testcases with 12 of them renamed, so the sets become unrelated."""
    tests = []
    for index, (full_name, display_name, status, steps, message) in enumerate(base_tests(token)):
        if index < 12:
            full_name, display_name = f"Tests.Suite.Renamed {index:02d}", f"Renamed {index:02d}"
        tests.append((full_name, display_name, status, steps, message))
    return tests


class Harness(unittest.TestCase):
    """A results tree in a temporary folder, and one script run per call."""

    def setUp(self):
        self.workspace = Path(tempfile.mkdtemp(prefix="allure-compare-selftest-"))
        self.results = self.workspace / "Results"
        self.output = self.workspace / "out"
        # The oldest run holds renamed testcases, so that a comparison with it is unrelated.
        self.write_run(DAY_1, TIME_1, renamed_tests("aaaaaaaaaaaa"))
        self.write_run(DAY_2, TIME_2, base_tests("bbbbbbbbbbbb"))
        self.write_run(DAY_3, TIME_3, base_tests("cccccccccccc", failed=True))
        self.write_run(DAY_4, TIME_4, base_tests("dddddddddddd"))

    def tearDown(self):
        shutil.rmtree(self.workspace, ignore_errors=True)

    def write_run(self, day, time_dir, tests):
        """Write the *-result.json files of one run into the results tree."""
        folder = self.results / day / time_dir / "allure-results"
        folder.mkdir(parents=True, exist_ok=True)
        for full_name, display_name, status, steps, message in tests:
            content = result(full_name, display_name, status, steps, message)
            (folder / f"{content['uuid']}-result.json").write_text(
                json.dumps(content, ensure_ascii=False), encoding="utf-8"
            )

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
        return self.workspace / ".allure-results-compare" / "config.json"

    def compare(self, *arguments):
        """Run compare_results.py, and return (code, stdout, stderr)."""
        return self.run_script(COMPARE_SCRIPT, *arguments)

    def compare_folder(self, run_a, run_b):
        """Return the comparison folder of two runs."""
        slug_a, slug_b = run_a.replace("/", "-"), run_b.replace("/", "-")
        return self.output / f"Compare_{slug_a}-vs-{slug_b}"

    def read_json(self, path):
        """Read one JSON file of the comparison folder."""
        return json.loads(path.read_text(encoding="utf-8"))

    def assert_error(self, code, stdout, stderr, error):
        """Assert that one run of a script failed with the error code."""
        self.assertEqual(code, 1, stdout)
        payload = json.loads(stderr.strip().splitlines()[-1])
        self.assertEqual(payload["error"], error, payload)


class TestList(Harness):
    """The list of the runs."""

    def test_lists_every_run_with_counts(self):
        """Every run is one row, with its counts and pass rate, newest first."""
        code, output, _ = self.run_script(LIST_SCRIPT, f"--dir={self.results}")
        self.assertEqual(code, 0)
        self.assertIn(f"| `{RUN_1}` | 20 | 20 | 0 | 0 | 0 | 100.0 |", output)
        self.assertIn(f"| `{RUN_2}` | 20 | 20 | 0 | 0 | 0 | 100.0 |", output)
        self.assertIn(f"| `{RUN_3}` | 20 | 19 | 1 | 0 | 0 | 95.0 |", output)
        self.assertIn("4 run(s) in the tree, newest first", output)
        self.assertLess(output.index(f"`{RUN_4}`"), output.index(f"`{RUN_1}`"))

    def test_the_newest_run_comes_first(self):
        """The table opens with the newest run of the tree."""
        code, output, _ = self.run_script(LIST_SCRIPT, f"--dir={self.results}")
        self.assertEqual(code, 0)
        rows = [line for line in output.splitlines() if line.startswith("| `20")]
        self.assertEqual(rows[0].split("`")[1], RUN_4)

    def test_the_list_is_paged(self):
        """A page holds the newest runs of the tree, and the footer names the way to the next one."""
        code, output, _ = self.run_script(LIST_SCRIPT, f"--dir={self.results}", "--page-size=2")
        self.assertEqual(code, 0)
        self.assertIn(f"| `{RUN_4}` | 20 | 20 | 0 | 0 | 0 | 100.0 |", output)
        self.assertIn(f"| `{RUN_3}` | 20 | 19 | 1 | 0 | 0 | 95.0 |", output)
        self.assertNotIn(f"`{RUN_1}`", output)
        self.assertIn("Page 1 of 2 (2 runs on a page). The next page: page=2.", output)
        code, output, _ = self.run_script(LIST_SCRIPT, f"--dir={self.results}", "--page=2", "--page-size=2")
        self.assertEqual(code, 0)
        self.assertIn(f"| `{RUN_2}` | 20 | 20 | 0 | 0 | 0 | 100.0 |", output)
        self.assertIn(f"| `{RUN_1}` | 20 | 20 | 0 | 0 | 0 | 100.0 |", output)
        self.assertIn("Page 2 of 2 (2 runs on a page). This is the last page.", output)

    def test_a_page_beyond_the_end_is_reported(self):
        """A page past the last one is reported, and the exit code stays 0."""
        code, output, _ = self.run_script(LIST_SCRIPT, f"--dir={self.results}", "--page=3", "--page-size=2")
        self.assertEqual(code, 0)
        self.assertIn("Page 3 is beyond the end: the tree holds 2 pages of 2 runs.", output)

    def test_a_page_of_zero_shows_every_run(self):
        """A page size of 0 shows the whole tree on one page, without the paging line."""
        code, output, _ = self.run_script(LIST_SCRIPT, f"--dir={self.results}", "--page-size=0")
        self.assertEqual(code, 0)
        self.assertIn(f"`{RUN_1}`", output)
        self.assertIn(f"`{RUN_4}`", output)
        self.assertNotIn("Page 1 of", output)

    def test_the_page_size_comes_from_the_config(self):
        """PAGE_SIZE of the config holds the size of a page, when no option names one."""
        self.configure(RESULTS_DIR=str(self.results), PAGE_SIZE=3)
        code, output, _ = self.run_script(LIST_SCRIPT)
        self.assertEqual(code, 0)
        self.assertIn(f"`{RUN_2}`", output)
        self.assertNotIn(f"`{RUN_1}`", output)
        self.assertIn("Page 1 of 2 (3 runs on a page).", output)

    def test_filters_by_date(self):
        """A filter keeps the runs whose id contains the text."""
        code, output, _ = self.run_script(LIST_SCRIPT, f"--dir={self.results}", "--date=2027-01-02")
        self.assertEqual(code, 0)
        self.assertIn(f"`{RUN_2}`", output)
        self.assertNotIn(f"`{RUN_1}`", output)
        self.assertNotIn(f"`{RUN_3}`", output)

    def test_reports_no_match(self):
        """A filter that matches no run is reported, and the exit code stays 0."""
        code, output, _ = self.run_script(LIST_SCRIPT, f"--dir={self.results}", "--date=nothing")
        self.assertEqual(code, 0)
        self.assertIn("No run matches", output)

    def test_reads_the_results_dir_from_the_config(self):
        """Without --dir the script reads RESULTS_DIR of the config."""
        self.configure(RESULTS_DIR=str(self.results))
        code, output, _ = self.run_script(LIST_SCRIPT)
        self.assertEqual(code, 0)
        self.assertIn(f"`{RUN_1}`", output)


class TestConfig(Harness):
    """The creation and the change of the config."""

    def test_creates_the_config_when_there_is_none(self):
        """A missing config is created in the working directory, with the defaults."""
        code, output, _ = self.run_script(CONFIG_SCRIPT)
        self.assertEqual(code, 0)
        self.assertIn("Created", output)
        self.assertIn("| `RESULTS_DIR` | not set |", output)
        self.assertIn("| `THRESHOLD` | `0.7` |", output)
        self.assertTrue((self.workspace / ".allure-results-compare" / "config.json").is_file())

    def test_rejects_a_wrong_page_size(self):
        """A page size that is no whole number of 1 or more is refused, and the config keeps its value."""
        self.run_script(CONFIG_SCRIPT)
        self.assert_error(*self.run_script(CONFIG_SCRIPT, "--set", "PAGE_SIZE=abc"), "invalid_value")
        self.assert_error(*self.run_script(CONFIG_SCRIPT, "--set", "PAGE_SIZE=0"), "invalid_value")
        self.assert_error(*self.run_script(CONFIG_SCRIPT, "--set", "PAGE_SIZE=-2"), "invalid_value")
        _, output, _ = self.run_script(CONFIG_SCRIPT)
        self.assertIn("| `PAGE_SIZE` | not set |", output)

    def test_rejects_a_wrong_source(self):
        """SOURCE accepts only local and s3, and an empty value removes it."""
        self.run_script(CONFIG_SCRIPT)
        self.assert_error(*self.run_script(CONFIG_SCRIPT, "--set", "SOURCE=git"), "invalid_value")
        code, output, _ = self.run_script(CONFIG_SCRIPT, "--set", "SOURCE=s3")
        self.assertEqual(code, 0)
        self.assertIn("| `SOURCE` | `s3` |", output)
        code, output, _ = self.run_script(CONFIG_SCRIPT, "--set", "SOURCE=")
        self.assertEqual(code, 0)
        self.assertIn("| `SOURCE` | not set |", output)

    def test_sets_and_removes_a_value(self):
        """A set value is written, and an empty value removes the key again."""
        self.run_script(CONFIG_SCRIPT, "--set", f"RESULTS_DIR={self.results}")
        code, output, _ = self.run_script(
            CONFIG_SCRIPT, "--set", f"OUTPUT_DIR={self.output}", "--set", "THRESHOLD=0.8", "--set", "PAGE_SIZE=10"
        )
        self.assertEqual(code, 0)
        self.assertIn("`RESULTS_DIR`", output)
        self.assertIn("| `THRESHOLD` | `0.8` |", output)
        self.assertIn("| `PAGE_SIZE` | `10` |", output)
        code, output, _ = self.run_script(CONFIG_SCRIPT, "--set", "OUTPUT_DIR=")
        self.assertEqual(code, 0)
        self.assertIn("| `OUTPUT_DIR` | not set |", output)
        self.assertIn("| `PAGE_SIZE` | `10` |", output)

    def test_rejects_a_wrong_threshold(self):
        """A threshold outside 0 to 1 is refused, and the config keeps its value."""
        self.run_script(CONFIG_SCRIPT)
        self.assert_error(*self.run_script(CONFIG_SCRIPT, "--set", "THRESHOLD=5"), "invalid_value")
        _, output, _ = self.run_script(CONFIG_SCRIPT)
        self.assertIn("| `THRESHOLD` | `0.7` |", output)

    def test_rejects_an_unknown_key(self):
        """A key that the config does not hold is refused, and nothing is written."""
        self.run_script(CONFIG_SCRIPT)
        self.assert_error(*self.run_script(CONFIG_SCRIPT, "--set", "GITLAB_URL=x"), "unknown_key")


class TestCompare(Harness):
    """The comparison of two runs."""

    def test_compares_the_two_newest_runs(self):
        """Without run ids the script compares the two newest runs."""
        self.configure(RESULTS_DIR=str(self.results), OUTPUT_DIR=str(self.output))
        code, output, _ = self.compare()
        self.assertEqual(code, 0, output)
        self.assertIn("COMPARABLE", output)
        self.assertIn(f"Compare_{RUN_3.replace('/', '-')}-vs-{RUN_4.replace('/', '-')}", output)

    def test_compares_a_run_with_the_one_before_it(self):
        """With --run only, the other run is the one right before it."""
        self.configure(RESULTS_DIR=str(self.results), OUTPUT_DIR=str(self.output))
        code, output, _ = self.compare(f"--run={RUN_4}")
        self.assertEqual(code, 0)
        self.assertIn(f"- Run A (earlier): **{RUN_3}**", output)
        self.assertIn(f"- Run B (later): **{RUN_4}**", output)

    def test_compares_two_named_runs_in_any_order(self):
        """Of two named runs, the earlier one becomes run A."""
        self.configure(RESULTS_DIR=str(self.results), OUTPUT_DIR=str(self.output))
        code, output, _ = self.compare(f"--run={RUN_4}", f"--vs={RUN_2}")
        self.assertEqual(code, 0)
        self.assertIn(f"- Run A (earlier): **{RUN_2}**", output)
        self.assertIn(f"- Run B (later): **{RUN_4}**", output)

    def test_finds_a_run_by_a_part_of_the_id(self):
        """A part of an id names the run when it is unique."""
        self.configure(RESULTS_DIR=str(self.results), OUTPUT_DIR=str(self.output))
        code, output, _ = self.compare("--run=2027-01-04")
        self.assertEqual(code, 0)
        self.assertIn(f"- Run B (later): **{RUN_4}**", output)

    def test_reports_one_failed_testcase_with_its_step(self):
        """A testcase that failed is reported with its failed step and message."""
        self.configure(RESULTS_DIR=str(self.results), OUTPUT_DIR=str(self.output))
        code, output, _ = self.compare(f"--run={RUN_3}")
        self.assertEqual(code, 0)
        self.assertIn("| `Tests.Suite.Test 07` | passed | failed |", output)
        self.assertIn("Connect To Database", output)
        self.assertIn("expected 200, got 500", output)
        data = self.read_json(self.compare_folder(RUN_2, RUN_3) / "diff.json")
        self.assertEqual(len(data["status_changes"]), 1)
        self.assertEqual(data["status_changes"][0]["testcase"], "Tests.Suite.Test 07")
        # The failed testcase stops at another step, and the masked steps of the
        # common testcases stay equal.
        self.assertEqual([diff["testcase"] for diff in data["step_diffs"]], ["Tests.Suite.Test 07"])

    def test_writes_the_comparison_folder(self):
        """The folder holds the report, the diff, and the two snapshots."""
        self.configure(RESULTS_DIR=str(self.results), OUTPUT_DIR=str(self.output))
        self.compare(f"--run={RUN_3}")
        folder = self.compare_folder(RUN_2, RUN_3)
        for name in (
            "report.md",
            "diff.json",
            f"snapshot_{RUN_2.replace('/', '-')}.json",
            f"snapshot_{RUN_3.replace('/', '-')}.json",
        ):
            self.assertTrue((folder / name).is_file(), name)
        snapshot = self.read_json(folder / f"snapshot_{RUN_2.replace('/', '-')}.json")
        self.assertEqual(snapshot["run_id"], RUN_2)
        self.assertEqual(len(snapshot["testcases"]), 20)
        report = (folder / "report.md").read_text(encoding="utf-8")
        self.assertIn("COMPARABLE", report)

    def test_rejects_unrelated_testcase_sets(self):
        """Below the threshold the verdict is UNRELATED, with exit code 2."""
        self.configure(RESULTS_DIR=str(self.results), OUTPUT_DIR=str(self.output))
        code, output, _ = self.compare(f"--run={RUN_2}")  # the oldest run holds renamed testcases
        self.assertEqual(code, 2, output)
        self.assertIn("UNRELATED", output)
        data = self.read_json(self.compare_folder(RUN_1, RUN_2) / "diff.json")
        self.assertTrue(data["unrelated"])
        self.assertLess(data["set_similarity"], data["threshold"])
        self.assertTrue((self.compare_folder(RUN_1, RUN_2) / "report.md").is_file())

    def test_takes_the_threshold_from_the_options_and_the_config(self):
        """The option wins over the config, and an empty config key restores 0.7."""
        self.configure(RESULTS_DIR=str(self.results), OUTPUT_DIR=str(self.output))
        code, _, _ = self.compare(f"--run={RUN_2}", "--threshold=0.1")
        self.assertEqual(code, 0)  # the option of 0.1 lets the unrelated pair through
        self.run_script(CONFIG_SCRIPT, "--set", "THRESHOLD=0.2")
        code, _, _ = self.compare(f"--run={RUN_2}")
        self.assertEqual(code, 0)  # the config of 0.2 lets it through too
        self.run_script(CONFIG_SCRIPT, "--set", "THRESHOLD=")
        code, _, _ = self.compare(f"--run={RUN_2}")
        self.assertEqual(code, 2)  # the default of 0.7 rejects the same pair

    def test_fails_without_an_output_folder(self):
        """Without OUTPUT_DIR the script asks for the folder by failing."""
        self.configure(RESULTS_DIR=str(self.results))
        self.assert_error(*self.compare(f"--run={RUN_2}"), "output_dir_missing")

    def test_fails_without_a_results_dir(self):
        """Without RESULTS_DIR the script says where the folder goes."""
        self.run_script(CONFIG_SCRIPT)
        self.assert_error(*self.compare(f"--run={RUN_2}", f"--output={self.output}"), "results_dir_missing")

    def test_fails_on_an_unknown_run(self):
        """A run spec that matches nothing is an error."""
        self.configure(RESULTS_DIR=str(self.results), OUTPUT_DIR=str(self.output))
        self.assert_error(*self.compare("--run=nothing"), "run_not_found")

    def test_fails_on_an_ambiguous_run(self):
        """A run spec that matches several runs is an error."""
        self.configure(RESULTS_DIR=str(self.results), OUTPUT_DIR=str(self.output))
        self.assert_error(*self.compare("--run=01-00-00"), "ambiguous_run")

    def test_fails_on_the_oldest_run_without_a_previous_one(self):
        """The oldest run has no previous run to compare with."""
        self.configure(RESULTS_DIR=str(self.results), OUTPUT_DIR=str(self.output))
        self.assert_error(*self.compare(f"--run={RUN_1}"), "no_previous_run")

    def test_fails_when_both_options_name_one_run(self):
        """The two runs of a comparison must differ."""
        self.configure(RESULTS_DIR=str(self.results), OUTPUT_DIR=str(self.output))
        self.assert_error(*self.compare(f"--run={RUN_2}", f"--vs={RUN_2}"), "same_run")

    def test_fails_when_vs_comes_without_run(self):
        """--vs without --run is a wrong command line."""
        self.configure(RESULTS_DIR=str(self.results), OUTPUT_DIR=str(self.output))
        self.assert_error(*self.compare(f"--vs={RUN_2}"), "bad_argument")


class TestS3(Harness):
    """The scripts against the results tree on a fake S3 endpoint."""

    def setUp(self):
        """Start the harness, and name the bucket and the prefix of the fake endpoint."""
        super().setUp()
        self.bucket = f"bucket-{uuid.uuid4().hex[:8]}"
        self.prefix = selftest_s3.PREFIX
        self.sources = []

    def tearDown(self):
        """Remove the cache folders of the fake sources, and the workspace."""
        for source in self.sources:
            shutil.rmtree(s3_source.cache_root(source), ignore_errors=True)
        super().tearDown()

    def store_of_tree(self):
        """Return the S3 store of the local results tree, its raw files as the objects."""
        store = {}
        for path in sorted(self.results.rglob("*")):
            if path.is_file():
                key = f"{self.prefix}{path.relative_to(self.results).as_posix()}"
                store[key] = path.read_bytes()
        return store

    def endpoint(self, store, **settings):
        """Start a fake S3 endpoint for the store, and return (its URL of the tree, its handler)."""
        _, server, handler = selftest_s3.start_s3(store, bucket=self.bucket, **settings)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_address[1]}"
        self.sources.append(s3_source.S3Source(self.bucket, self.prefix, base, "us-east-1"))
        return f"{base}/{self.bucket}/{self.prefix}", handler

    def test_lists_the_runs_of_s3_with_counts(self):
        """The table comes from S3, with the counts of the snapshot or the email file, and no raw download."""
        store = self.store_of_tree()
        email = json.dumps(
            {
                "test_results": {
                    "total_count": 20,
                    "passed_count": 20,
                    "failed_count": 0,
                    "broken_count": 0,
                    "skipped_count": 0,
                    "pass_rate": 100.0,
                }
            }
        )
        store[f"{self.prefix}{RUN_2}/allure-results/{selftest_s3.s3_source.EMAIL_FILE}"] = email.encode("utf-8")
        url, handler = self.endpoint(store)
        code, output, errors = self.run_script(LIST_SCRIPT, f"--source={url}")
        self.assertEqual(code, 0, output)
        self.assertIn(f"Runs of `s3://{self.bucket}/{self.prefix}`", output)
        self.assertIn(f"| `{RUN_2}` | 20 | 20 | 0 | 0 | 0 | 100.0 |", output)
        self.assertIn(f"| `{RUN_3}` | - | - | - | - | - | - |", output)
        self.assertFalse(any(request["path"].endswith("-result.json") for request in handler.requests))
        self.assertIn("S3: listing the runs", errors)
        self.assertIn("S3: fetching the counts of 4 runs", errors)

    def test_lists_the_runs_from_the_source_of_the_config(self):
        """S3_URL of the config names the source, when no --dir is given."""
        url, _ = self.endpoint(self.store_of_tree())
        self.configure(OUTPUT_DIR=str(self.output), S3_URL=url)
        code, output, _ = self.run_script(LIST_SCRIPT)
        self.assertEqual(code, 0, output)
        self.assertIn(f"`{RUN_1}`", output)

    def test_an_explicit_dir_wins_over_the_source_of_the_config(self):
        """A --dir of the command reads the local tree, while the config names S3."""
        url, _ = self.endpoint(self.store_of_tree())
        self.configure(RESULTS_DIR=str(self.results), OUTPUT_DIR=str(self.output), S3_URL=url)
        code, output, _ = self.run_script(LIST_SCRIPT, f"--dir={self.results}")
        self.assertEqual(code, 0, output)
        self.assertIn(f"| `{RUN_1}` | 20 | 20 | 0 | 0 | 0 | 100.0 |", output)
        self.assertNotIn("s3://", output)

    def test_a_source_together_with_a_dir_is_an_error(self):
        """A local folder and an S3 source on one command line are an error."""
        url, _ = self.endpoint(self.store_of_tree())
        self.assert_error(*self.run_script(LIST_SCRIPT, f"--dir={self.results}", f"--source={url}"), "s3_bad_source")

    def test_the_counts_come_only_for_the_page(self):
        """A page of the list fetches the counts of its runs alone: the page comes before the downloads."""
        store = self.store_of_tree()
        email = json.dumps({"test_results": {"total_count": 20, "passed_count": 20, "pass_rate": 100.0}})
        for run in (RUN_3, RUN_4):
            store[f"{self.prefix}{run}/allure-results/{s3_source.EMAIL_FILE}"] = email.encode("utf-8")
        url, handler = self.endpoint(store)
        code, output, _ = self.run_script(LIST_SCRIPT, f"--source={url}", "--page-size=2")
        self.assertEqual(code, 0, output)
        self.assertIn(f"| `{RUN_4}` | 20 | 20 | - | - | - | 100.0 |", output)
        fetched = [
            request["path"]
            for request in handler.requests
            if request["path"].endswith(f"allure-results/{s3_source.EMAIL_FILE}")
        ]
        self.assertTrue(fetched, "the two newest runs should have their counts fetched")
        self.assertFalse(any(f"{RUN_1}/" in path or f"{RUN_2}/" in path for path in fetched))

    def test_a_config_with_both_sources_asks_for_the_source(self):
        """RESULTS_DIR and S3_URL together need the current source named: the script refuses to pick."""
        url, _ = self.endpoint(self.store_of_tree())
        self.configure(RESULTS_DIR=str(self.results), OUTPUT_DIR=str(self.output), S3_URL=url)
        self.assert_error(*self.run_script(LIST_SCRIPT), "source_ambiguous")
        self.assert_error(*self.compare(f"--run={RUN_4}"), "source_ambiguous")
        code, output, _ = self.run_script(LIST_SCRIPT, f"--source={url}")
        self.assertEqual(code, 0, output)
        code, output, _ = self.run_script(LIST_SCRIPT, f"--dir={self.results}")
        self.assertEqual(code, 0, output)

    def test_the_current_source_comes_from_the_config(self):
        """SOURCE of the config picks between the two sources without an explicit one in the request."""
        url, _ = self.endpoint(self.store_of_tree())
        self.configure(RESULTS_DIR=str(self.results), OUTPUT_DIR=str(self.output), S3_URL=url, SOURCE="s3")
        code, output, _ = self.run_script(LIST_SCRIPT)
        self.assertEqual(code, 0, output)
        self.assertIn("s3://", output)
        self.configure(SOURCE="local")
        code, output, _ = self.run_script(LIST_SCRIPT)
        self.assertEqual(code, 0, output)
        self.assertNotIn("s3://", output)

    def test_compares_two_runs_of_s3_through_the_raw_files(self):
        """Runs without a published snapshot come from their raw files, and the cache keeps the snapshots only."""
        url, handler = self.endpoint(self.store_of_tree())
        self.configure(OUTPUT_DIR=str(self.output))
        source = self.sources[0]
        code, output, _ = self.compare(f"--source={url}", f"--run={RUN_4}")
        self.assertEqual(code, 0, output)
        self.assertIn("COMPARABLE", output)
        raw = list(s3_source.cache_root(source).glob("**/*-result.json"))
        self.assertEqual(raw, [])
        self.assertEqual(len(list(s3_source.cache_root(source).glob("**/snapshot.json"))), 2)
        self.assertTrue(any(request["path"].endswith("-result.json") for request in handler.requests))

    def test_compares_two_runs_by_their_published_snapshots(self):
        """Runs with a published snapshot compare by the snapshots alone: no raw file leaves S3."""
        store = self.store_of_tree()
        testcases = {
            f"Tests.Suite.Test {index:02d}": {"name": f"Test {index:02d}", "status": "passed", "steps": []}
            for index in range(1, 11)
        }
        for run in (RUN_3, RUN_4):
            snapshot = {
                "schema": "run-snapshot/v1",
                "run_id": run,
                "aggregate": {
                    "total": 10,
                    "passed": 10,
                    "failed": 0,
                    "broken": 0,
                    "skipped": 0,
                    "pass_rate": 100.0,
                },
                "testcases": testcases,
            }
            store[f"{self.prefix}{run}/allure-results/{selftest_s3.s3_source.SNAPSHOT_FILE}"] = json.dumps(
                snapshot
            ).encode("utf-8")
        url, handler = self.endpoint(store)
        self.configure(OUTPUT_DIR=str(self.output))
        code, output, _ = self.compare(f"--source={url}", f"--run={RUN_4}", f"--vs={RUN_3}")
        self.assertEqual(code, 0, output)
        self.assertIn("COMPARABLE", output)
        self.assertIn("The testcase sets are identical", output)
        self.assertFalse(any(request["path"].endswith("-result.json") for request in handler.requests))

    def test_reports_an_unusable_published_snapshot(self):
        """A published snapshot that fails the check falls back to the raw files, with a note."""
        store = self.store_of_tree()
        for run in (RUN_3, RUN_4):
            snapshot = {"schema": "run-snapshot/v1", "run_id": "another-run", "aggregate": {}, "testcases": {}}
            store[f"{self.prefix}{run}/allure-results/{selftest_s3.s3_source.SNAPSHOT_FILE}"] = json.dumps(
                snapshot
            ).encode("utf-8")
        url, _ = self.endpoint(store)
        self.configure(OUTPUT_DIR=str(self.output))
        code, output, _ = self.compare(f"--source={url}", f"--run={RUN_4}")
        self.assertEqual(code, 0, output)
        self.assertIn("COMPARABLE", output)
        self.assertIn("- Note: the published snapshot is not usable: the run_id", output)

    def test_fails_on_an_unknown_run_on_s3(self):
        """A run spec that matches nothing on S3 is an error."""
        url, _ = self.endpoint(self.store_of_tree())
        self.configure(OUTPUT_DIR=str(self.output))
        self.assert_error(*self.compare(f"--source={url}", "--run=nothing"), "run_not_found")

    def test_rejects_a_wrong_s3_url(self):
        """A config value that is no S3 URL is refused, and the config keeps its value."""
        self.run_script(CONFIG_SCRIPT)
        self.assert_error(*self.run_script(CONFIG_SCRIPT, "--set", "S3_URL=not-a-url"), "invalid_value")
        _, output, _ = self.run_script(CONFIG_SCRIPT)
        self.assertIn("| `S3_URL` | not set |", output)


if __name__ == "__main__":
    loader = unittest.defaultTestLoader
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromModule(sys.modules[__name__]))
    suite.addTests(loader.loadTestsFromModule(selftest_s3))
    suite.addTests(loader.loadTestsFromModule(selftest_golden))
    suite.addTests(loader.loadTestsFromModule(selftest_commands))
    unittest.TextTestRunner(verbosity=2).run(suite)
