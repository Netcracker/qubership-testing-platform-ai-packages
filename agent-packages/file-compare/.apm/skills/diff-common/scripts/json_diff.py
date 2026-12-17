"""The diff of two JSON values: a list of differences, each with its JSONPath.

An array compares in one of three modes. `ordered` pairs the items by their similarity
(difflib.SequenceMatcher over their canonical form), so an item inserted in the middle
does not shift the tail; a paired pair of unequal items reports its change at the index of
the earlier file. `unordered` compares the items as a multiset: an item that one side
holds more often is added or removed, and a value that changed shows as a removal and an
addition. `keyed` pairs the items by a key, a property of the objects, or a tuple of
properties; it ignores the order, and reports a change under the key of the item, for
example `$.users[id=BB].name`.

The mode of an array comes from the rules of the config and the command line. A rule path
names the array: the path of the array, with an optional `[*]` at the end, and a `*` part
of the pattern matches any single part of the path.

The paths are JSONPath-like: `$.users[2].name` for a positional item, `$.users[id=BB].name`
for an item of a keyed array. A name that is not a bare identifier goes into brackets:
`$['weird name']`. The values compare the way Python compares them after parsing, so `1`
and `1.0` are equal, and the key order of an object does not matter.

Python 3.9+, standard library only.
"""

import re
from difflib import SequenceMatcher

from diff_common import BARE_NAME, MODES, canonical, difference, fail

PATH_PART = re.compile(r"\.(?P<name>\*|[A-Za-z_][A-Za-z0-9_]*)|\[(?P<index>\*|\d+)\]|\['(?P<qname>[^']+)'\]")

# The kinds of a path token: a name, an index, or the key of an item of a keyed array.
NAME, INDEX, KEYED = "name", "index", "keyed"


class Settings:
    """The rules and the defaults that give an array its mode and its key."""

    # pylint: disable=too-few-public-methods  # the settings hold two defaults and the rules

    def __init__(self, rules, default_mode, default_key=None):
        self.rules = rules
        self.default_mode = default_mode
        self.default_key = default_key

    def mode_and_key(self, tokens):
        """Return the mode and the key of an array: the first rule that matches it wins."""
        for rule in self.rules:
            if rule_matches(tokens, rule["pattern"]):
                return rule["mode"], rule.get("key")
        return self.default_mode, self.default_key


def render_path(tokens):
    """Return the JSONPath-like text of a list of path tokens."""
    path = "$"
    for token in tokens:
        if token[0] == NAME:
            path += f".{token[1]}" if BARE_NAME.match(token[1]) else f"['{token[1]}']"
        elif token[0] == INDEX:
            path += f"[{token[1]}]"
        else:
            path += "[" + ",".join(f"{key}={value}" for key, value in token[1]) + "]"
    return path


def parse_rule_path(pattern):
    """Parse a rule path into tokens, or return None when the pattern is wrong.

    A pattern starts with `$` and holds the parts of the path. A `*` matches any single
    part of the path. A trailing `[*]` is dropped: `$.users[*]` names the array of
    `$.users`, not an item of it.
    """
    text = pattern.strip()
    if not text.startswith("$"):
        return None
    tokens = []
    position = 0
    text = text[1:].removesuffix("[*]")
    while position < len(text):
        match = PATH_PART.match(text, position)
        if match is None:
            return None
        if match.group("name") is not None:
            tokens.append((NAME, match.group("name")))
        elif match.group("index") is not None:
            tokens.append((INDEX, match.group("index")))
        else:
            tokens.append((NAME, match.group("qname")))
        position = match.end()
    return [("*" in token[1],) + token for token in tokens]


def rule_matches(tokens, pattern_tokens):
    """Return whether the path tokens of an array match the tokens of a rule."""
    if len(tokens) != len(pattern_tokens):
        return False
    for token, pattern in zip(tokens, pattern_tokens):
        if not pattern[0] and (pattern[1], str(pattern[2])) != (token[0], str(token[1])):
            return False
    return True


def build_rules(specs):
    """Turn the rule specs of the command line and the config into checked rules."""
    rules = []
    for spec, source in specs:
        pattern, mode, key = rule_of_spec(spec, source)
        parsed = parse_rule_path(pattern or "")
        if parsed is None:
            fail(
                "bad_argument" if isinstance(spec, str) else "invalid_value",
                f"The rule path '{pattern}' of {source} is not a JSONPath with $, parts, and optional [*].",
            )
        rules.append({"pattern": parsed, "path": pattern, "mode": mode, "key": key})
    return rules


def rule_of_spec(spec, source):
    """Return (the pattern, the mode, the key) of one rule spec, or fail."""
    if isinstance(spec, str):
        match = re.match(r"^([^=]+)=(ordered|unordered|keyed)(?::(.+))?$", spec.strip())
        if match is None:
            fail("bad_argument", f"'{spec}' is not PATTERN=MODE[:KEY] with MODE one of {', '.join(MODES)}.")
        pattern, mode, key = match.groups()
        return pattern, mode, key.split("+") if key else None
    pattern, mode, key = spec.get("path"), spec.get("mode"), spec.get("key")
    if mode not in MODES:
        fail("invalid_value", f"A rule of {source} holds the mode {mode!r}, not one of {', '.join(MODES)}.")
    return pattern, mode, key


def compare_values(a, b, tokens, settings):
    """Compare two values and return the differences under the path of the tokens."""
    if isinstance(a, dict) and isinstance(b, dict):
        return compare_objects(a, b, tokens, settings)
    if isinstance(a, list) and isinstance(b, list):
        return compare_array(a, b, tokens, settings)
    if a != b:
        return [difference("changed", render_path(tokens), a, b)]
    return []


def compare_objects(a, b, tokens, settings):
    """Compare two objects: the keys of both, with the values of the common ones."""
    differences = []
    for name in a.keys() - b.keys():
        differences.append(difference("removed", render_path(tokens + [(NAME, name)]), a[name], None))
    for name in b.keys() - a.keys():
        differences.append(difference("added", render_path(tokens + [(NAME, name)]), None, b[name]))
    for name in a.keys() & b.keys():
        differences += compare_values(a[name], b[name], tokens + [(NAME, name)], settings)
    return differences


def compare_array(a, b, tokens, settings):
    """Compare two arrays in the mode that the rules and the default give it."""
    mode, key = settings.mode_and_key(tokens)
    if mode == "unordered":
        return compare_unordered(a, b, tokens)
    if mode == "keyed":
        return compare_keyed(a, b, tokens, key, settings)
    return compare_ordered(a, b, tokens, settings)


def compare_ordered(a, b, tokens, settings):
    """Compare two arrays positionally, with the smallest set of edits.

    The items pair by their canonical form, so an item inserted in the middle does not
    shift the tail. A paired pair of unequal items compares again at the index of the
    earlier file, which holds the paired pair.
    """
    matcher = SequenceMatcher(a=[canonical(item) for item in a], b=[canonical(item) for item in b], autojunk=False)
    differences = []
    for opcode in matcher.get_opcodes():
        if opcode[0] == "equal":
            continue
        differences += edit_differences(opcode, a, b, tokens, settings)
    return differences


def edit_differences(opcode, a, b, tokens, settings):
    """Return the differences of one edit block of an ordered array, but the equal ones."""
    tag, i1, i2, j1, j2 = opcode
    if tag == "delete":
        return [
            difference("removed", render_path(tokens + [(INDEX, index)]), a[index], None) for index in range(i1, i2)
        ]
    if tag == "insert":
        return [difference("added", render_path(tokens + [(INDEX, index)]), None, b[index]) for index in range(j1, j2)]
    paired = min(i2 - i1, j2 - j1)
    differences = []
    for offset in range(paired):
        pair = compare_values(a[i1 + offset], b[j1 + offset], tokens + [(INDEX, i1 + offset)], settings)
        if pair:
            differences += pair
    differences += [
        difference("removed", render_path(tokens + [(INDEX, index)]), a[index], None)
        for index in range(i1 + paired, i2)
    ]
    differences += [
        difference("added", render_path(tokens + [(INDEX, index)]), None, b[index]) for index in range(j1 + paired, j2)
    ]
    return differences


def compare_unordered(a, b, tokens):
    """Compare two arrays as multisets: the count of every item must be the same.

    An item that one side holds more often is removed or added. A value that changed shows
    as a removal and an addition; the keyed mode says what changed in an object.
    """
    counts_a, counts_b = counts_of(a), counts_of(b)
    return surplus_differences(a, counts_b, tokens, "removed") + surplus_differences(b, counts_a, tokens, "added")


def surplus_differences(items, counts, tokens, op):
    """Return the differences of the items that the other side holds less often."""
    differences, seen = [], {}
    for item in items:
        form = canonical(item)
        if seen.get(form, 0) >= counts.get(form, 0):
            old, new = (item, None) if op == "removed" else (None, item)
            differences.append(difference(op, render_path(tokens), old, new))
        seen[form] = seen.get(form, 0) + 1
    return differences


def counts_of(items):
    """Return how often every canonical form occurs in the items."""
    counts = {}
    for item in items:
        form = canonical(item)
        counts[form] = counts.get(form, 0) + 1
    return counts


def compare_keyed(a, b, tokens, key, settings):
    """Compare two arrays by the key of their items: the order does not matter.

    The key is the name of a property, or several names joined with `+`. The items pair by
    the value of the key; the items that have no key pair in order among themselves. A
    change reports under the key of the item: `$.users[id=BB].name`.
    """
    names = [key] if isinstance(key, str) else list(key or ())
    if not names:
        fail(
            "invalid_value",
            f"The keyed array at {render_path(tokens)} needs a key: name the property with /diff-config or --array.",
        )
    groups_a, unkeyed_a = group_by_key(a, names)
    groups_b, unkeyed_b = group_by_key(b, names)
    differences = grouped_differences(groups_a, groups_b, names, tokens, settings)
    differences += unkeyed_differences(unkeyed_a, unkeyed_b, tokens, settings)
    return differences


def grouped_differences(groups_a, groups_b, names, tokens, settings):
    """Return the differences of the keyed items: paired, removed, and added."""
    differences = []
    for pairs in groups_a.values():
        items_b = groups_b.pop(group_form(key_of(pairs[0][1], names)), [])
        for offset, (_, item) in enumerate(pairs):
            token = token_for(item, names)
            if offset < len(items_b):
                differences += compare_values(item, items_b[offset][1], tokens + [token], settings)
            else:
                differences.append(difference("removed", render_path(tokens + [token]), item, None))
    for pairs in groups_b.values():
        for _, item in pairs:
            token = token_for(item, names)
            differences.append(difference("added", render_path(tokens + [token]), None, item))
    return differences


def unkeyed_differences(unkeyed_a, unkeyed_b, tokens, settings):
    """Return the differences of the items without a key, paired in order."""
    differences = []
    for offset, item in enumerate(unkeyed_a):
        if offset < len(unkeyed_b):
            differences += compare_values(item, unkeyed_b[offset], tokens + [(INDEX, offset)], settings)
        else:
            differences.append(difference("removed", render_path(tokens + [(INDEX, offset)]), item, None))
    for offset in range(len(unkeyed_a), len(unkeyed_b)):
        differences.append(difference("added", render_path(tokens + [(INDEX, offset)]), None, unkeyed_b[offset]))
    return differences


def token_for(item, names):
    """Return the path token that names an item by its key."""
    return (KEYED, tuple((name, str(item[name])) for name in names))


def key_of(item, names):
    """Return the key of an item as a tuple of values, or None when the item has no key."""
    if not isinstance(item, dict):
        return None
    try:
        if all(name in item for name in names):
            return tuple(item[name] for name in names)
    except TypeError:  # a value that cannot hash, for example a list
        return None
    return None


def group_by_key(items, names):
    """Split the items into (the groups by the form of their key, the items without a key).

    A group keeps the items in order, as (index, item) pairs, so duplicate keys pair in
    order. A key of `1` and `1.0` matches, the way a Python dictionary matches them.
    """
    groups, unkeyed = {}, []
    for index, item in enumerate(items):
        key = key_of(item, names)
        if key is None:
            unkeyed.append(item)
            continue
        groups.setdefault(group_form(key), []).append((index, item))
    return groups, unkeyed


def group_form(key):
    """Return the hashable form of a key tuple: `1` and `1.0` match, and `"1"` does not."""
    if key is None:
        return None
    return tuple((type(value).__name__ if isinstance(value, bool) else "", value) for value in key)
