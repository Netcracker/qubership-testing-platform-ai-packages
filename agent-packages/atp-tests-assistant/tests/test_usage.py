"""The usage recording of the tasks of the package (ADR-0001).

Run: python tests/selftest.py (this module loads it)

The tests run manage_config.py, which needs no server, and check the event that the
agent-usage recorder appends under the temporary APM_HOME: the six fields of R1 and none
beyond them, the id generated once, and the output of the task unchanged when the home
is unwritable. Requires Python 3.9 or later.
"""

import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True  # keep __pycache__ out of the package
SKILLS = Path(__file__).resolve().parents[1] / ".apm" / "skills"
AGENT_USAGE_SKILLS = Path(__file__).resolve().parents[2] / "agent-usage" / ".apm" / "skills"
MANAGE = SKILLS / "atp-config-manage" / "scripts" / "manage_config.py"
EVENT_FIELDS = {"ts", "package", "version", "skill", "script", "installation"}


def atp_version():
    """Return ATP_VERSION of atp_common, the version that the task scripts report."""
    sys.path.insert(0, str(SKILLS / "atp-common" / "scripts"))
    try:
        return importlib.import_module("atp_common").ATP_VERSION
    finally:
        sys.path.pop(0)


class UsageCase(unittest.TestCase):
    """Run a task script with APM_HOME in a temporary folder, and read the usage log."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="atp-usage-selftest-"))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.previous = os.environ.pop("APM_HOME", None)
        self.addCleanup(self.restore_home)
        os.environ["APM_HOME"] = str(self.home)

    def restore_home(self):
        """Put the APM_HOME of the environment back, or drop the variable."""
        if self.previous is None:
            os.environ.pop("APM_HOME", None)
        else:
            os.environ["APM_HOME"] = self.previous

    def run_manage(self, home=None):
        """Run manage_config.py in a fresh project folder, and return the folder and the process."""
        project = Path(tempfile.mkdtemp(prefix="atp-usage-project-"))
        self.addCleanup(shutil.rmtree, project, ignore_errors=True)
        env = dict(os.environ)
        if home:
            env["APM_HOME"] = str(home)
        done = subprocess.run(
            [sys.executable, "-I", str(MANAGE)],
            cwd=project,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        return project, done

    def mask(self, project, text):
        """Replace the path of the project folder with a placeholder, so two projects compare."""
        return text.replace(str(project), "<project>")

    def events(self):
        """Return the parsed events of the local log under the temporary APM_HOME."""
        log = self.home / "usage" / "usage.jsonl"
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]

    def test_one_event_with_the_fields_of_r1(self):
        """One run of a task script logs one event: the six fields, none beyond them, the right values."""
        _project, done = self.run_manage()
        self.assertEqual(done.returncode, 0, done.stderr)
        events = self.events()
        self.assertEqual(len(events), 1, events)
        event = events[0]
        self.assertEqual(set(event), EVENT_FIELDS)
        self.assertEqual(
            [event[field] for field in ("package", "version", "skill", "script")],
            ["atp-tests-assistant", atp_version(), "atp-config-manage", "manage_config.py"],
        )
        self.assertRegex(event["ts"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        self.assertRegex(event["installation"], r"^[0-9a-f]{12}$")
        id_file = self.home / "usage" / "installation-id"
        self.assertEqual(event["installation"], id_file.read_text(encoding="utf-8").strip())

    def test_the_installation_id_survives_the_next_run(self):
        """A second run of the task logs a second event with the same installation id."""
        self.run_manage()
        self.run_manage()
        ids = [event["installation"] for event in self.events()]
        self.assertEqual(ids, [ids[0], ids[0]])

    def test_an_unwritable_home_changes_nothing_the_task_shows(self):
        """With APM_HOME on a file, the task exits 0 with the output of the run with a good home."""
        blocked = self.home / "blocked"
        blocked.write_text("not a folder\n", encoding="utf-8")
        good_project, good = self.run_manage()
        broken_project, broken = self.run_manage(home=blocked)
        self.assertEqual(
            (broken.returncode, self.mask(broken_project, broken.stdout), broken.stderr),
            (good.returncode, self.mask(good_project, good.stdout), good.stderr),
        )

    def test_the_deployed_layout_uses_the_recorder_beside_the_skills(self):
        """In the layout that apm deploys, the recorder sits beside the skills, and the event lands."""
        deployed = Path(tempfile.mkdtemp(prefix="atp-usage-deployed-"))
        self.addCleanup(shutil.rmtree, deployed, ignore_errors=True)
        for skill, source in (
            ("atp-common", SKILLS / "atp-common"),
            ("atp-config-manage", SKILLS / "atp-config-manage"),
            ("agent-usage", AGENT_USAGE_SKILLS / "agent-usage"),
        ):
            shutil.copytree(source, deployed / "skills" / skill)
        script = deployed / "skills" / "atp-config-manage" / "scripts" / "manage_config.py"
        project = Path(tempfile.mkdtemp(prefix="atp-usage-deployed-project-"))
        self.addCleanup(shutil.rmtree, project, ignore_errors=True)
        done = subprocess.run(
            [sys.executable, "-I", str(script)],
            cwd=project,
            env=dict(os.environ),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        events = self.events()
        self.assertEqual(len(events), 1, events)
        self.assertEqual(set(events[0]), EVENT_FIELDS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
