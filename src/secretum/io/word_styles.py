# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Names of Word's own styles (FR-74).

A closed list: the built-in styles that Word declares in its files, always in
English. A name outside the list is read like any text, also when the file does not
mark the style as custom: another program may leave that mark out.
"""

__all__ = ["BUILT_IN_STYLES", "is_built_in_name"]

_SINGLE = """
Normal|Normal Indent|footnote text|annotation text|header|footer|index heading|caption
table of figures|envelope address|envelope return|footnote reference|annotation reference
line number|page number|endnote reference|endnote text|table of authorities|macro
toa heading|List|List Bullet|List Number|Title|Closing|Signature|Default Paragraph Font
Body Text|Body Text Indent|List Continue|Message Header|Subtitle|Salutation|Date
Body Text First Indent|Body Text First Indent 2|Note Heading|Body Text 2|Body Text 3
Body Text Indent 2|Body Text Indent 3|Block Text|Hyperlink|FollowedHyperlink|Strong
Emphasis|Document Map|Plain Text|E-mail Signature|HTML Top of Form|HTML Bottom of Form
Normal (Web)|HTML Acronym|HTML Address|HTML Cite|HTML Code|HTML Definition|HTML Keyboard
HTML Preformatted|HTML Sample|HTML Typewriter|HTML Variable|Normal Table|Table Normal
annotation subject|No List|Balloon Text|Table Grid|Table Theme|Table Contemporary
Table Elegant|Table Professional|Placeholder Text|No Spacing|Revision|List Paragraph|Quote
Intense Quote|Subtle Emphasis|Intense Emphasis|Subtle Reference|Intense Reference
Book Title|Bibliography|TOC Heading|Grid Table Light|Mention|Smart Hyperlink|Hashtag
Unresolved Mention|Smart Link
"""
_NUMBERED = {
    "heading": range(1, 10),
    "index": range(1, 10),
    "toc": range(1, 10),
    "List": range(2, 6),
    "List Bullet": range(2, 6),
    "List Number": range(2, 6),
    "List Continue": range(2, 6),
    "Outline List": range(1, 4),
    "Table Simple": range(1, 4),
    "Table Classic": range(1, 5),
    "Table Colorful": range(1, 4),
    "Table Columns": range(1, 6),
    "Table Grid": range(1, 9),
    "Table List": range(1, 9),
    "Table 3D effects": range(1, 4),
    "Table Subtle": range(1, 3),
    "Table Web": range(1, 4),
    "Plain Table": range(1, 6),
}
_TABLES = """
Light Shading|Light List|Light Grid|Medium Shading 1|Medium Shading 2|Medium List 1
Medium List 2|Medium Grid 1|Medium Grid 2|Medium Grid 3|Dark List|Colorful Shading
Colorful List|Colorful Grid
"""
_GRIDS = ("1 Light", "2", "3", "4", "5 Dark", "6 Colorful", "7 Colorful")


def _names(text: str) -> list[str]:
    return [name for line in text.split("\n") for name in line.split("|") if name]


def _all() -> set[str]:
    names = {*_names(_SINGLE)}
    names |= {f"{name} {number}" for name, numbers in _NUMBERED.items() for number in numbers}
    tables = _names(_TABLES) + [f"{kind} Table {g}" for kind in ("Grid", "List") for g in _GRIDS]
    for table in tables:
        names |= {table, *(f"{table} Accent {n}" for n in range(1, 7))}
        names |= {f"{table} - Accent {n}" for n in range(1, 7)}
    return names


BUILT_IN_STYLES = frozenset(name.casefold() for name in _all())


def is_built_in_name(name: str) -> bool:
    """True if *name* is the name of one of Word's own styles, whatever its case."""
    return name.casefold() in BUILT_IN_STYLES
