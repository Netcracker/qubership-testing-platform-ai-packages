"""The renderers of a comparison: the Markdown report and the self-contained HTML report.

Both hold the verdict, the options of the comparison, the counts of the operations, and
one row per difference: the operation, the path, and the old and the new value. The cells
hold a shortened text of the values; the full values are in diff.json. The HTML colors
the added green and the removed red.

Python 3.9+, standard library only.
"""

import html

from diff_common import show_value

OP_TITLES = {"added": "Added", "removed": "Removed", "changed": "Changed"}


def markdown(meta, differences):
    """Return the Markdown report of a comparison."""
    verdict = "IDENTICAL" if not differences else "DIFFERENT"
    lines = [
        f"# Compare {meta['name_a']} and {meta['name_b']}",
        "",
        f"- Format: **{meta['format']}**",
        f"- File A: `{meta['a']}`",
        f"- File B: `{meta['b']}`",
        f"- Verdict: **{verdict}** ({len(differences)} difference(s))",
        f"- Options: {meta['options_text']}",
        "",
    ]
    if differences:
        lines += ["| Op | Path | Old | New |", "| --- | --- | --- | --- |"]
        for entry in differences:
            op = OP_TITLES[entry["op"]]
            lines.append(
                f"| {op} | `{show_value(entry['path'])}` | `{show_value(entry['old'])}` |"
                f" `{show_value(entry['new'])}` |"
            )
        lines += ["", "The full values of the cells are in `diff.json`, next to this report."]
    else:
        lines += ["The files hold the same data."]
    return "\n".join(lines) + "\n"


def html_report(meta, differences):
    """Return the HTML report of a comparison, as one self-contained page."""
    rows = []
    for entry in differences:
        op = OP_TITLES[entry["op"]]
        cells = "".join(
            (
                f"<td>{html.escape(op)}</td>",
                f"<td><code>{html.escape(show_value(entry['path'], 200))}</code></td>",
                f"<td><pre>{html.escape(show_value(entry['old'], 200))}</pre></td>",
                f"<td><pre>{html.escape(show_value(entry['new'], 200))}</pre></td>",
            )
        )
        rows.append(f'<tr class="{entry["op"]}">{cells}</tr>')
    verdict = "IDENTICAL" if not differences else f"DIFFERENT — {len(differences)} difference(s)"
    counts = " · ".join(
        f"{OP_TITLES[op].lower()}: {sum(1 for entry in differences if entry['op'] == op)}"
        for op in ("added", "removed", "changed")
    )
    table = (
        "<table><thead><tr><th>Op</th><th>Path</th><th>Old (A)</th><th>New (B)</th></tr></thead>"
        "<tbody>" + "".join(rows) + "</tbody></table>"
        if rows
        else "<p>The files hold the same data.</p>"
    )
    return """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Compare {name_a} and {name_b}</title>
<style>
body {{ font-family: sans-serif; margin: 1rem 2rem; }}
h1 {{ font-size: 1.3rem; }}
.meta {{ color: #555; }}
.verdict {{ padding: .4rem .8rem; border-radius: .3rem; display: inline-block; margin: 1rem 0; }}
.identical .verdict {{ background: #e6f6e6; }}
.different .verdict {{ background: #fbe9e7; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #ccc; padding: .3rem .5rem; text-align: left; vertical-align: top; }}
th {{ background: #f2f2f2; }}
td pre {{ margin: 0; white-space: pre-wrap; font-size: .85rem; }}
tr.added {{ background: #e6f6e6; }}
tr.removed {{ background: #fdecea; }}
tr.changed {{ background: #fff8e1; }}
</style>
</head>
<body class="{body_class}">
<h1>Compare {name_a} and {name_b}</h1>
<p class="meta">Format: {format_} · File A: <code>{a}</code> · File B: <code>{b}</code><br>
Options: {options}</p>
<p class="verdict">{verdict}</p>
<p class="meta">{counts}</p>
{table}
</body>
</html>
""".format(
        name_a=html.escape(meta["name_a"]),
        name_b=html.escape(meta["name_b"]),
        format_=html.escape(meta["format"]),
        a=html.escape(meta["a"]),
        b=html.escape(meta["b"]),
        options=html.escape(meta["options_text"]),
        verdict=html.escape(verdict),
        counts=html.escape(counts),
        table=table,
        body_class="identical" if not differences else "different",
    )
