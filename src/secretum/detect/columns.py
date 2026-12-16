# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Table columns whose header says what every cell holds (FR-69, FR-71).

In a CSV file, an Excel sheet or a Word table, the text of the first row is the
column header of the cells below it. Two kinds of columns are recognised in v1.0:

- initials: a header that contains "initiales" or "initials" (FR-69);
- person names: a header that is exactly a surname or first-name label, such as
  ``NOM``, ``Prénom``, ``Nom de naissance``, ``Last name`` (FR-71). A header that
  only contains such a word (``Nom du centre``) is not a name column.
"""

import re
import unicodedata

__all__ = ["is_initials_header", "is_name_header"]

_INITIALS = re.compile(r"(?<![a-z])(?:initiales|initials)(?![a-z])", re.IGNORECASE)
_NAME = re.compile(
    r"(?:nom|prenom|nom de famille|nom de naissance|nom d'usage|nom de jeune fille"
    r"|nom marital|name|surname|last name|first name|given name|family name|forename)s?",
)


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.replace("’", "'"))
    plain = "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
    plain = re.sub(r"[_\s]+", " ", plain)
    return plain.strip(" :.*")


def is_initials_header(header: str | None) -> bool:
    """A column of participant initials (FR-69)."""
    return header is not None and _INITIALS.search(header) is not None


def is_name_header(header: str | None) -> bool:
    """A column of person names, surnames or first names (FR-71)."""
    return header is not None and _NAME.fullmatch(_fold(header)) is not None
