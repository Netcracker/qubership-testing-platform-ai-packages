"""Find business identifiers in the text of a test log.

BUSINESS_ID_PATTERNS of the config maps the name of an identifier to a regular
expression. A pattern is matched line by line (re.MULTILINE) and takes the identifier
from the group named "value", or from the first group when it has no such name. Python
3.9+, standard library only.
"""

from __future__ import annotations

import re

PATTERNS_KEY = "BUSINESS_ID_PATTERNS"
MAX_VALUE_LENGTH = 200
FOUND_PREFIX = "FOUND"
LINK_PREFIX = "LINK"


class SettingsError(ValueError):
    """A setting of the search that is incomplete or wrong, with the error code to report."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def compile_pattern(key, pattern):
    """Return the compiled pattern, or raise SettingsError when it cannot be used."""
    if not isinstance(pattern, str):
        raise SettingsError("invalid_pattern", f"{key} must be a string")
    try:
        compiled = re.compile(pattern, re.MULTILINE)
    except re.error as exc:
        raise SettingsError(
            "invalid_pattern",
            f"{key} is not a regular expression: {exc}",
        ) from exc
    if "value" not in compiled.groupindex and compiled.groups < 1:
        raise SettingsError(
            "invalid_pattern",
            f"{key} needs a group that captures the identifier, such as (?P<value>...)",
        )
    return compiled


def compile_patterns(patterns):
    """Return {name: compiled pattern} of the value of BUSINESS_ID_PATTERNS, or raise SettingsError."""
    if not isinstance(patterns, dict):
        raise SettingsError(
            "invalid_pattern",
            f"{PATTERNS_KEY} must be an object: name -> regular expression",
        )
    return {str(name): compile_pattern(f"{PATTERNS_KEY}.{name}", pattern) for name, pattern in patterns.items()}


def find_values(pattern, text):
    """Return the distinct values the pattern captures in the text, in order.

    A log is untrusted, so a value that is empty, longer than MAX_VALUE_LENGTH, or
    holds a character that cannot be printed is left out.
    """
    group = "value" if "value" in pattern.groupindex else 1
    lines = text.replace("\r\n", "\n").replace("\r", "\n")
    values = []
    for match in pattern.finditer(lines):
        value = (match.group(group) or "").strip()
        usable = 0 < len(value) <= MAX_VALUE_LENGTH and value.isprintable()
        if usable and value not in values:
            values.append(value)
    return values
