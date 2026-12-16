"""The diff of two CSV files: a list of differences, each with its row and column.

The first row of each file is its header. The rows pair by the value of their key column
when the config or the command line names one, and positionally otherwise; the header row
always compares positionally. A cell that changed reports its row and its column, with
the name of the header when the rows are keyed: `R[42]:Cname`, or `R7:C3` positionally.

Every row is as long as the header: a row with fewer cells holds empty ones, and a header
with more columns than the other file shows the extra cells as added or removed.

The cells are text: `1` and `1.0` differ, and the quoting of the CSV format does not.

Python 3.9+, standard library only.
"""

import csv

from diff_common import difference, fail


def parse_file(path):
    """Parse one CSV file into (the header, the rows of cells), or fail."""
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))
    except OSError as exc:
        fail("file_unreadable", f"Cannot read {path}: {exc}")
    except csv.Error as exc:
        fail("parse_error", f"Cannot parse {path} as CSV: {exc}")
    if not rows:
        fail("parse_error", f"The CSV file {path} holds no rows, not even a header.")
    header, rows = rows[0], rows[1:]
    width = max(len(header), 1)
    return header, [row + [""] * (width - len(row)) for row in rows]


def compare_csv(header_a, rows_a, header_b, rows_b, key_column):
    """Compare two parsed CSV files and return the list of differences."""
    differences = []
    width = max(len(header_a), len(header_b))
    header_a, header_b = pad(header_a, width), pad(header_b, width)
    for column in range(width):
        if header_a[column] != header_b[column]:
            differences.append(difference("changed", f"R1:C{column + 1}", header_a[column], header_b[column]))
    if key_column:
        index = column_index(header_a, key_column)
        if index is None:
            fail(
                "invalid_value",
                f"The key column '{key_column}' is no header name and no column number up to {len(header_a)}.",
            )
        differences += compare_keyed_rows(header_a, rows_a, rows_b, index)
        return differences
    differences += compare_positional_rows(rows_a, rows_b)
    return differences


def pad(row, width):
    """Return a row as long as the width, with empty cells at the end."""
    return row + [""] * (width - len(row))


def column_index(header, key_column):
    """Return the index of the key column: its header name, or its 1-based number."""
    if key_column in header:
        return header.index(key_column)
    if key_column.isdigit() and 0 < int(key_column) <= len(header):
        return int(key_column) - 1
    return None


def compare_keyed_rows(header_a, rows_a, rows_b, index):
    """Compare the rows by the value of their key column: the order does not matter.

    The rows pair by the value of the key; the rows whose key is empty pair in order among
    themselves, at the line of their file.
    """
    differences = []
    groups_a, unkeyed_a = group_rows(rows_a, index)
    groups_b, unkeyed_b = group_rows(rows_b, index)
    for pairs in groups_a.values():
        others = groups_b.pop(pairs[0][1][index], [])
        for offset, (_, row) in enumerate(pairs):
            token = f"R[{row[index]}]"
            if offset < len(others):
                differences += changed_cells(row, others[offset][1], header_a, token)
            else:
                differences.append(difference("removed", token, row, None))
    for pairs in groups_b.values():
        for _, row in pairs:
            differences.append(difference("added", f"R[{row[index]}]", None, row))
    for offset, (position, row) in enumerate(unkeyed_a):
        token = f"R{position + 2}"
        if offset < len(unkeyed_b):
            differences += changed_cells(row, unkeyed_b[offset][1], header_a, token)
        else:
            differences.append(difference("removed", token, row, None))
    for offset, (position, row) in enumerate(unkeyed_b):
        if offset >= len(unkeyed_a):
            differences.append(difference("added", f"R{position + 2}", None, row))
    return differences


def group_rows(rows, index):
    """Split the rows into (the groups by the value of their key, the ones without it).

    A group holds (position, row) pairs in order, so duplicate keys pair in order; the
    positions are 0-based, and a report shows them as the line of the file.
    """
    groups, unkeyed = {}, []
    for position, row in enumerate(rows):
        if row[index]:
            groups.setdefault(row[index], []).append((position, row))
        else:
            unkeyed.append((position, row))
    return groups, unkeyed


def compare_positional_rows(rows_a, rows_b):
    """Compare the rows positionally: the i-th row of both sides, the extras at the end."""
    differences = []
    shared = min(len(rows_a), len(rows_b))
    for index in range(shared):
        differences += changed_cells(rows_a[index], rows_b[index], None, f"R{index + 2}")
    for index in range(shared, len(rows_a)):
        differences.append(difference("removed", f"R{index + 2}", rows_a[index], None))
    for index in range(shared, len(rows_b)):
        differences.append(difference("added", f"R{index + 2}", None, rows_b[index]))
    return differences


def changed_cells(row_a, row_b, header, row_token):
    """Return the differences of two paired rows, cell by cell."""
    differences = []
    for column in range(max(len(row_a), len(row_b))):
        cell_a = row_a[column] if column < len(row_a) else None
        cell_b = row_b[column] if column < len(row_b) else None
        if cell_a == cell_b:
            continue
        if header and column < len(header):
            column_token = f":C{header[column]}"
        else:
            column_token = f":C{column + 1}"
        differences.append(difference("changed", row_token + column_token, cell_a, cell_b))
    return differences
