"""Tests of the SKILL.md frontmatter of the ddrs-bulk-usage package.

The description is the trigger the agent harness reads, so its frontmatter has to parse as YAML. The
descriptions span several lines; the scalar is folded (`description: >-`) with every continuation line
indented, which is what the plain multiline form used to get wrong and PyYAML reported as
`could not find expected ':'`.

Needs the pyyaml package; tests/selftest.py runs this file only when it is installed.
"""

from __future__ import annotations

import unittest
from pathlib import Path

import yaml

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
SKILLS = PACKAGE_ROOT / ".apm" / "skills"


def skill_names() -> list[str]:
    """Return the folder names of all skills of the package."""
    return sorted(path.parent.name for path in SKILLS.glob("*/SKILL.md"))


def read_frontmatter(name: str) -> dict:
    """Parse the YAML frontmatter of one SKILL.md."""
    text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
    head, separator, _ = text.removeprefix("---\n").partition("\n---\n")
    if not separator:
        raise AssertionError(f"{name}/SKILL.md has no closing frontmatter delimiter")
    return yaml.safe_load(head)


class SkillFrontmatterTest(unittest.TestCase):
    """Every SKILL.md parses as YAML and names its own folder."""

    def test_frontmatter_is_yaml(self) -> None:
        """The frontmatter of each SKILL.md loads as a mapping with the expected keys."""
        for name in skill_names():
            with self.subTest(skill=name):
                keys = read_frontmatter(name)
                self.assertIsInstance(keys, dict)
                self.assertEqual(keys.get("name"), name)
                self.assertTrue(keys.get("description"), "the description is empty")

    def test_description_is_one_logical_line(self) -> None:
        """A folded scalar folds into one string, so the trigger text holds no line break."""
        for name in skill_names():
            with self.subTest(skill=name):
                keys = read_frontmatter(name)
                self.assertNotIn("\n", keys["description"])


if __name__ == "__main__":
    unittest.main()
