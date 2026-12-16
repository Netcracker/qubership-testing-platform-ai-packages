"""The diff of two XML files: a list of differences, each with its XPath.

The text of an element is trimmed, and the text between the elements is ignored, so the
indentation of the files does not show up as a difference. The children of an element
match by their tag, and within a tag by the value of a unique attribute when the config
names one and the elements hold it, and positionally otherwise, paired by their
similarity, so an element inserted in the middle does not shift the rest.

The paths are XPath-like: `/document/story/section[2]` for a positional element,
`/document/story/section[@ref='3']` for an element that a unique attribute keys, with
`@attr` for an attribute and `text()` for the text of an element.

Python 3.9+, standard library only.
"""

from difflib import SequenceMatcher
from typing import NamedTuple
from xml.etree import ElementTree

from diff_common import canonical, difference, fail


class Element(NamedTuple):
    """One element of a document: its tag, attributes, text, children, and node."""

    tag: str
    attributes: dict
    text: str
    children: list
    node: object


def parse_file(path, uniqueattrs):
    """Parse one XML file into its root Element, or fail with parse_error."""
    _ = uniqueattrs
    try:
        tree = ElementTree.parse(path)
    except ElementTree.ParseError as exc:
        fail("parse_error", f"Cannot parse {path} as XML: {exc}")
    except OSError as exc:
        fail("file_unreadable", f"Cannot read {path}: {exc}")
    return build_element(tree.getroot())


def build_element(node):
    """Return the Element of a node, with its text trimmed and its children built."""
    text = node.text.strip() if node.text and node.text.strip() else None
    return Element(node.tag, dict(node.attrib), text, [build_element(child) for child in node], node)


def canonical_element(element):
    """Return the text that stands for an element in matching."""
    return canonical(
        {
            "tag": element.tag,
            "attributes": element.attributes,
            "text": element.text,
            "children": [canonical_element(child) for child in element.children],
        }
    )


class Differ:
    """The comparison of two XML documents, with the unique attributes of the config."""

    def __init__(self, uniqueattrs):
        self.uniqueattrs = uniqueattrs

    def compare_documents(self, a, b):
        """Compare the roots of two documents and return the list of differences."""
        if a.tag != b.tag:
            return [difference("changed", "/", a.tag, b.tag)]
        return self.compare_elements(a, b, [(a.tag, "")])

    def compare_elements(self, a, b, ancestors):
        """Compare two paired elements: the attributes, the text, and the children.

        The ancestors are (tag, predicate) pairs from the root to the element itself.
        """
        path = element_path(ancestors)
        differences = attribute_differences(a, b, path)
        if a.text != b.text:
            differences.append(difference("changed", f"{path}/text()", a.text, b.text))
        return differences + self.compare_children(a, b, ancestors)

    def compare_children(self, a, b, ancestors):
        """Compare the children of two paired elements, tag by tag."""
        differences = []
        tags = list(dict.fromkeys(child.tag for child in a.children + b.children))
        for tag in tags:
            children_a = [child for child in a.children if child.tag == tag]
            children_b = [child for child in b.children if child.tag == tag]
            differences += self.compare_tag(children_a, children_b, tag, ancestors)
        return differences

    def compare_tag(self, children_a, children_b, tag, ancestors):
        """Compare the children of one tag, keyed when the config gives them a key.

        A key needs a value on at least one element of each side, so an element that holds
        the attribute alone does not turn the whole tag group into keyed matching.
        """
        key = self.find_key(children_a, children_b, tag)
        if key is not None:
            return self.compare_keyed(children_a, children_b, key, ancestors)
        return self.compare_positional(children_a, children_b, tag, ancestors)

    def find_key(self, children_a, children_b, tag):
        """Return the attribute that keys the children of a tag, when the elements hold it."""
        for attr_tag, attr in self.uniqueattrs:
            holds_key = any(attr in child.attributes for child in children_a) and any(
                attr in child.attributes for child in children_b
            )
            if attr_tag in (None, tag) and holds_key:
                return attr
        return None

    def compare_keyed(self, children_a, children_b, key, ancestors):
        """Compare the children of a tag by the value of their key: the order does not matter.

        The children pair by the value of the key; the ones without it pair in order among
        themselves, at their positions in their documents.
        """
        tag = children_a[0].tag
        groups_a, unkeyed_a = group_children(children_a, key)
        groups_b, unkeyed_b = group_children(children_b, key)
        differences = self.keyed_differences(groups_a, groups_b, tag, key, ancestors)
        return differences + self.unkeyed_differences(unkeyed_a, unkeyed_b, tag, ancestors)

    def keyed_differences(self, groups_a, groups_b, tag, key, ancestors):
        """Return the differences of the keyed children: paired, removed, and added."""
        differences = []
        for pairs in groups_a.values():
            others = groups_b.pop(pairs[0][1].attributes[key], [])
            for offset, (_, child) in enumerate(pairs):
                token = f"[@{key}='{child.attributes[key]}']"
                if offset < len(others):
                    differences += self.compare_elements(child, others[offset][1], ancestors + [(tag, token)])
                else:
                    differences.append(
                        difference("removed", element_path(ancestors) + f"/{tag}{token}", snippet(child), None)
                    )
        for pairs in groups_b.values():
            for _, child in pairs:
                token = f"[@{key}='{child.attributes[key]}']"
                differences.append(
                    difference("added", element_path(ancestors) + f"/{tag}{token}", None, snippet(child))
                )
        return differences

    def unkeyed_differences(self, unkeyed_a, unkeyed_b, tag, ancestors):
        """Return the differences of the children without a key, paired in order.

        The children hold their XPath predicates, so a paired pair compares, and the extras
        are removed or added at their own position.
        """
        differences = []
        for offset, (token, child) in enumerate(unkeyed_a):
            if offset < len(unkeyed_b):
                other = unkeyed_b[offset][1]
                differences += self.compare_elements(child, other, ancestors + [(tag, token)])
            else:
                differences.append(
                    difference("removed", element_path(ancestors) + f"/{tag}{token}", snippet(child), None)
                )
        for offset, (token, child) in enumerate(unkeyed_b):
            if offset >= len(unkeyed_a):
                differences.append(
                    difference("added", element_path(ancestors) + f"/{tag}{token}", None, snippet(child))
                )
        return differences

    def compare_positional(self, children_a, children_b, tag, ancestors):
        """Compare the children of a tag positionally, paired by their similarity.

        The elements pair by their canonical form, so an element inserted in the middle
        does not shift the rest. A paired pair of unequal elements compares again; the
        path of the change names the position of the element in the earlier file.
        """
        matcher = SequenceMatcher(
            a=[canonical_element(child) for child in children_a],
            b=[canonical_element(child) for child in children_b],
            autojunk=False,
        )
        differences = []
        for op, i1, i2, j1, j2 in matcher.get_opcodes():
            if op == "equal":
                continue
            paired = min(i2 - i1, j2 - j1)
            for offset in range(paired):
                token = positional_token(i1 + offset, tag, [child.tag for child in children_a])
                differences += self.compare_elements(
                    children_a[i1 + offset], children_b[j1 + offset], ancestors + [(tag, token)]
                )
            differences += removed_children(children_a, i1 + paired, i2, tag, ancestors)
            differences += added_children(children_b, j1 + paired, j2, tag, ancestors)
        return differences


def attribute_differences(a, b, path):
    """Return the differences of the attributes of two paired elements."""
    differences = []
    for name in sorted(a.attributes.keys() - b.attributes.keys()):
        differences.append(difference("removed", f"{path}/@{name}", a.attributes[name], None))
    for name in sorted(b.attributes.keys() - a.attributes.keys()):
        differences.append(difference("added", f"{path}/@{name}", None, b.attributes[name]))
    for name in sorted(a.attributes.keys() & b.attributes.keys()):
        if a.attributes[name] != b.attributes[name]:
            differences.append(difference("changed", f"{path}/@{name}", a.attributes[name], b.attributes[name]))
    return differences


def removed_children(children, start, stop, tag, ancestors):
    """Return the removed entries of the children from start to stop."""
    return [
        difference(
            "removed",
            element_path(ancestors) + f"/{tag}{positional_token(index, tag, [child.tag for child in children])}",
            snippet(children[index]),
            None,
        )
        for index in range(start, stop)
    ]


def added_children(children, start, stop, tag, ancestors):
    """Return the added entries of the children from start to stop."""
    return [
        difference(
            "added",
            element_path(ancestors) + f"/{tag}{positional_token(index, tag, [child.tag for child in children])}",
            None,
            snippet(children[index]),
        )
        for index in range(start, stop)
    ]


def positional_token(index, tag, tags):
    """Return the XPath predicate of the child at an index: its 1-based position among its
    same-tag siblings, as the list of the tags of the siblings shows it."""
    position = 1 + sum(1 for offset in range(index) if tags[offset] == tag)
    return f"[{position}]"


def group_children(children, key):
    """Split the children into (the groups by the value of their key, the ones without it).

    A group holds (position, child) pairs in order, so duplicate keys pair in order. A
    child without the key holds its XPath predicate, from its position among its same-tag
    siblings, so the caller needs no list of the siblings.
    """
    groups, unkeyed = {}, []
    for index, child in enumerate(children):
        if key in child.attributes:
            groups.setdefault(child.attributes[key], []).append((index, child))
        else:
            unkeyed.append((positional_token(index, child.tag, [item.tag for item in children]), child))
    return groups, unkeyed


def element_path(ancestors):
    """Return the XPath of an element: the tag of the root, then tag and predicate each."""
    path = f"/{ancestors[0][0]}"
    for tag, token in ancestors[1:]:
        path += f"/{tag}{token}"
    return path


def snippet(element):
    """Return a short XML text that stands for an element in the report."""
    node = ElementTree.Element(element.tag, element.attributes)
    if element.text:
        node.text = element.text
    text = ElementTree.tostring(node, encoding="unicode")
    return text if len(text) < 200 else text[:199] + "…"
