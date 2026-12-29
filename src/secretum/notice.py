# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Notice of use shown at every launch (FR-63, protection measure P3)."""

from collections.abc import Mapping
from typing import Literal

Language = Literal["en", "fr"]

NOTICE: dict[Language, str] = {
    "en": (
        "Secretum helps detect confidential content and personal data. "
        "It guarantees neither completeness nor anonymisation, and it does not replace "
        "human review. The user remains responsible for the processing and for every "
        "document sent."
    ),
    "fr": (
        "Secretum aide à détecter les contenus confidentiels et les données personnelles. "
        "Il ne garantit ni l'exhaustivité ni l'anonymisation, et il ne remplace pas la "
        "relecture humaine. L'utilisateur reste responsable du traitement et de chaque "
        "document envoyé."
    ),
}

_LOCALE_VARIABLES = ("LC_ALL", "LC_MESSAGES", "LANG")


def select_language(environ: Mapping[str, str]) -> Language:
    """Choose the notice language from the POSIX locale variables.

    The first non-empty variable among ``LC_ALL``, ``LC_MESSAGES`` and ``LANG``
    decides, as in POSIX. French locales give French; anything else gives English.
    """
    for name in _LOCALE_VARIABLES:
        value = environ.get(name, "")
        if value:
            return "fr" if value.lower().startswith("fr") else "en"
    return "en"


def notice_title(language: Language) -> str:
    """Return the title that makes the notice recognisable in any output."""
    return f"Secretum – {'Notice of use' if language == 'en' else 'Avertissement'}"


def notice_text(language: Language) -> str:
    """Return the notice on one line, after its title."""
    return f"{notice_title(language)}: {NOTICE[language]}"
