"""Self-test of the command prompts of the seagull-diameter-scenarios package.

Run: python tests/selftest.py (this module is imported there), or this file alone.

It compares .apm/prompts/ with the command skills of the package: one prompt for
each skill that only the user starts, the skill named as its folder, the argument
hint of the skill in the front matter of its prompt, and the load of the skill
from the prompt. APM turns
the prompts into the slash commands of OpenCode and every other harness that
reads commands. How the commands behave in a harness is not tested.

Requires Python 3.9 or later.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
PROMPTS = PACKAGE / ".apm" / "prompts"


def front_matter(path: Path, key: str) -> str:
    """Return the line of the front matter that starts with key, or "" when there is none."""
    block = path.read_text(encoding="utf-8").split("---", 2)[1]
    match = re.search(rf"^{key}: .*$", block, re.MULTILINE)
    return match.group(0) if match else ""


def command_skills() -> dict[str, Path]:
    """Return {name: SKILL.md} of the skills that the user starts by name.

    The support skill seagull-diameter-common is hidden from the user too, so it is not one.
    """
    return {
        path.parent.name: path
        for path in sorted((PACKAGE / ".apm" / "skills").glob("*/SKILL.md"))
        if front_matter(path, "disable-model-invocation") == "disable-model-invocation: true"
        and not front_matter(path, "user-invocable")
    }


class CommandCase(unittest.TestCase):
    """The command prompts and the command skills."""

    def test_there_is_one_command_prompt_for_each_command_skill(self) -> None:
        """A command skill without a prompt, or a prompt without a command skill, fails."""
        names = sorted(path.name.removesuffix(".prompt.md") for path in PROMPTS.glob("*.prompt.md"))
        self.assertTrue(names, f"no *.prompt.md files in {PROMPTS}")
        self.assertEqual(names, list(command_skills()))

    def test_each_command_skill_is_named_as_its_folder(self) -> None:
        """A prompt loads its skill by the folder name, so the front matter has to agree with it."""
        for name, skill in command_skills().items():
            self.assertEqual(front_matter(skill, "name"), f"name: {name}", name)

    def test_each_command_prompt_passes_the_arguments_to_its_skill(self) -> None:
        """The prompt has the argument hint of the skill, loads that skill, and passes $ARGUMENTS."""
        for name, skill in command_skills().items():
            prompt = PROMPTS / f"{name}.prompt.md"
            text = prompt.read_text(encoding="utf-8")
            self.assertEqual(front_matter(prompt, "argument-hint"), front_matter(skill, "argument-hint"), name)
            self.assertTrue(front_matter(prompt, "description"), name)
            self.assertIn(f"Load the `{name}` skill", text, name)
            self.assertIn("\n$ARGUMENTS\n", text, name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
