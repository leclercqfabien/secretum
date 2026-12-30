# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Language of a document, French or English, to choose the language model (FR-04).

The French model reads the words of an English sentence as names ("Adverse", "with"),
and the English model misses French names. The language comes from a count of the
most frequent small words of each language: no model takes part, and the same text
always gives the same answer (FR-08).

The language of the document is the default for its headings and cells, which are
often too short to tell. A line that is clearly in the other language (a French
summary in an English protocol) is read with the model of that language.
"""

import re
from collections.abc import Iterable

__all__ = ["ENGLISH", "FRENCH", "document_language", "line_language"]

FRENCH = "fr"
ENGLISH = "en"

# Words of one language only: "on", "a", "as", "or" and "me" exist in both.
_FRENCH_WORDS = frozenset(
    "au aux avec ce ces cette dans de des du elle en est et il ils la le les leur leurs mais ne"
    " nous ou par pas pour qui que sa se ses son sont sous sur un une vous à été être".split()
)
_ENGLISH_WORDS = frozenset(
    "all an and any are at be been by for from has have if in is it its may must no not of"
    " shall should that the their there these they this to was were which will with you".split()
)
_WORD = re.compile(r"[^\W\d_]+")
MIN_WORDS = 4
"""Small words of the other language that a line must hold to be read in it."""
RATIO = 3
"""How many times more of them than of the language of the document."""


def _count(text: str) -> tuple[int, int]:
    words = [word.lower() for word in _WORD.findall(text)]
    return sum(w in _FRENCH_WORDS for w in words), sum(w in _ENGLISH_WORDS for w in words)


def document_language(texts: Iterable[str]) -> str:
    """The main language of *texts*; French when nothing tells."""
    french = english = 0
    for text in texts:
        in_french, in_english = _count(text)
        french += in_french
        english += in_english
    return ENGLISH if english > french else FRENCH


def line_language(line: str, default: str) -> str:
    """The language of *line*: *default* unless it is clearly in the other language."""
    french, english = _count(line)
    ours, other = (french, english) if default == FRENCH else (english, french)
    if other >= MIN_WORDS and other >= RATIO * ours:
        return ENGLISH if default == FRENCH else FRENCH
    return default
