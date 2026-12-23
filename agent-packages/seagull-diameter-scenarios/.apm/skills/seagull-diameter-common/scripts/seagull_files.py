"""Write a text file with LF line ends, on every Python the package supports.

The scripts run on Python 3.9, whose Path.write_text takes no newline argument,
so the writers of the package go through open(). Seagull reads its files with
LF line ends on every system, and a character that the encoding cannot carry is
replaced when the caller asks for it.
"""

from __future__ import annotations

from pathlib import Path


def write_text(path: Path, text: str, encoding: str, errors: str | None = None) -> None:
    """Write text to the file, with LF line ends, on every supported Python."""
    with path.open("w", encoding=encoding, errors=errors, newline="\n") as handle:
        handle.write(text)
