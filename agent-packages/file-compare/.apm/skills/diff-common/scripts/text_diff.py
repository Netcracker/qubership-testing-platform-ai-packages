"""The diff of two text files: a list of differences, each with its line and column.

The lines pair by their similarity, so a line inserted in the middle does not shift the
rest. Two paired lines that differ report their change at the first characters that
differ, for example `L12:C5-9`; a line that the other file does not have is added or
removed at its own line.

The whitespace that does not count comes from the config or the command line: `none`
compares the lines as they are, `leading` ignores the whitespace at the start of a line,
and `all` ignores every whitespace character. The report shows the lines as the mode
leaves them.

The line endings do not count: a file with `\\r\\n` and a file with `\\n` are equal.

Python 3.9+, standard library only.
"""

from difflib import SequenceMatcher

from diff_common import difference


def normalize(line, mode):
    """Return a line as the whitespace mode leaves it."""
    if mode == "leading":
        return line.lstrip()
    if mode == "all":
        return "".join(line.split())
    return line


def compare_lines(lines_a, lines_b, mode):
    """Compare two lists of lines and return the list of differences."""
    a = [normalize(line, mode) for line in lines_a]
    b = [normalize(line, mode) for line in lines_b]
    differences = []
    matcher = SequenceMatcher(a=a, b=b, autojunk=False)
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            continue
        if op == "delete":
            for index in range(i1, i2):
                differences.append(difference("removed", f"L{index + 1}", a[index], None))
        elif op == "insert":
            for index in range(j1, j2):
                differences.append(difference("added", f"L{index + 1}", None, b[index]))
        else:
            paired = min(i2 - i1, j2 - j1)
            for offset in range(paired):
                differences += changed_line(a[i1 + offset], b[j1 + offset], i1 + offset)
            for index in range(i1 + paired, i2):
                differences.append(difference("removed", f"L{index + 1}", a[index], None))
            for index in range(j1 + paired, j2):
                differences.append(difference("added", f"L{index + 1}", None, b[index]))
    return differences


def changed_line(a, b, index):
    """Return the differences of two paired lines: one entry with the first differing
    characters, or two entries when one of the lines holds only whitespace."""
    line = index + 1
    if not a:
        return [difference("added", f"L{line}", None, b)]
    if not b:
        return [difference("removed", f"L{line}", a, None)]
    start, stop = differing_range(a, b)
    return [difference("changed", f"L{line}:C{start}-{stop}", a, b)]


def differing_range(a, b):
    """Return the 1-based columns of the first and the last differing character.

    The columns are of the earlier line, and the common prefix and suffix of the two
    lines bound them.
    """
    matcher = SequenceMatcher(a=a, b=b, autojunk=False)
    blocks = matcher.get_matching_blocks()
    prefix = blocks[0].size
    suffix = blocks[-1].size if blocks[-1].size else 0
    start = prefix + 1
    stop = max(start, len(a) - suffix)
    return start, stop
