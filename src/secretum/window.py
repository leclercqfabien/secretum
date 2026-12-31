# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""What the window of Secretum.app asks for (FR-84, FR-85): ``secretum window ACTION``.

The window holds no rule of its own: it sends a request, one JSON object on the
standard input, and shows the answer, one JSON object on the standard output.

- ``studies``: the studies, with the number of terms of each family;
- ``study``: the terms and the settings of one study;
- ``propose``: the terms found in the documents chosen by the person;
- ``create`` and ``complete``: write what the person ticked and typed. They are
  human-only operations: macOS authenticates the person each time (SR-06, SR-07).

The answers of ``study`` and ``propose`` hold original values: they go through a pipe to
the window, never to a terminal, a file or the log (SR-04).
"""

import json
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TextIO

from secretum.auth import confirm_in_window
from secretum.codes import CATEGORIES
from secretum.config import ConfigError, DataRootLayout, load_study_config
from secretum.detect.lists import Denylist, ListError
from secretum.detect.pipeline import NerBackend
from secretum.environment import EnvironmentRefused
from secretum.host import Host
from secretum.io.formats import identify
from secretum.notice import NOTICE, Language
from secretum.propose.document import FAMILIES, propose_terms
from secretum.studies import (
    InvalidAnswer,
    StudyChange,
    StudyDraft,
    Term,
    check_draft,
    check_new_name,
    complete_study,
    create_study,
    find_studies,
    read_pattern,
    read_study,
    read_terms,
    study_lists,
)

__all__ = ["ACTIONS", "FRENCH", "WindowRequestError", "answer", "read_request"]

MAX_REQUEST = 4 * 1024 * 1024
MAX_DOCUMENTS = 20

FRENCH = {
    "the name must have 1 to 64 letters without accent, digits, dots, hyphens or"
    " underscores, start with a letter or a digit, and hold no space": "le nom doit avoir de 1 à"
    " 64 lettres sans accent, chiffres, points, tirets ou tirets bas, commencer par une lettre ou"
    " un chiffre, et ne contenir aucun espace",
    "a folder of this name already exists; it was not changed": "un dossier de ce nom existe"
    " déjà ; il n'a pas été modifié",
    "if there is nothing to give, leave the answer empty": "s'il n'y a rien à indiquer, laissez"
    " le champ vide",
    "the format must hold N for each digit, at least two, and may hold A for a"
    " capital letter, digits, spaces, dots, hyphens, slashes or underscores, for"
    " example 202-NN-NNN": "le format doit contenir N pour chaque chiffre, au moins deux, et peut"
    " contenir A pour une lettre majuscule, des chiffres, espaces, points, tirets, barres obliques"
    " ou tirets bas, par exemple 202-NN-NNN",
    "a term must hold letters or digits, and not start with #": "un terme doit contenir des"
    " lettres ou des chiffres, et ne pas commencer par #",
    "a term cannot hold a semicolon, a vertical bar or a line break": "un terme ne peut pas"
    " contenir de point-virgule, de barre verticale ni de retour à la ligne",
    "a spelling is given for two terms, or only some spellings of a term are in the common"
    " denylist": "une même écriture est donnée pour deux termes, ou la liste commune ne contient"
    " qu'une partie des écritures d'un terme",
    "a spelling is given for two terms, or is already in a list; nothing was changed": "une même"
    " écriture est donnée pour deux termes, ou figure déjà dans une liste ; rien n'a été modifié",
    "the list of this study changed in the meantime; open it again": "la liste de cette étude a"
    " été modifiée entre-temps ; rouvrez-la",
    "a term to complete is not in the list of this study": "un terme à compléter n'est pas dans la"
    " liste de cette étude",
    "the settings of this study cannot be completed: correct study.toml by hand; nothing was"
    " changed": "les réglages de cette étude ne peuvent pas être complétés : corrigez study.toml à"
    " la main ; rien n'a été modifié",
    "this study does not exist": "cette étude n'existe pas",
    "one of the documents cannot be read": "l'un des documents ne peut pas être lu",
    "too many documents at once: 20 at most": "trop de documents à la fois : 20 au plus",
}
"""The messages that a person can meet in the window, in French (FR-76)."""


class WindowRequestError(Exception):
    """The request does not have the expected form. The message quotes nothing."""


Request = dict[str, object]


@dataclass(frozen=True)
class Needs:
    """What the actions need besides the request."""

    layout: DataRootLayout
    ner: Callable[[], NerBackend | None]
    host: Host
    language: Language


def read_request(stdin: TextIO, stdout: TextIO) -> Request:
    """The JSON object sent by the window.

    Refused when the answer would be shown in a terminal: it may hold original values.
    """
    if stdout.isatty():
        raise WindowRequestError("this command only answers the window of Secretum.app")
    text = stdin.read(MAX_REQUEST + 1)
    if len(text) > MAX_REQUEST:
        raise WindowRequestError("the request is too long")
    try:
        request = json.loads(text) if text.strip() else {}
    except (json.JSONDecodeError, RecursionError):
        raise WindowRequestError("the request is not valid JSON") from None
    if not isinstance(request, dict):
        raise WindowRequestError("the request is not a JSON object")
    return request


def _text(request: Request, key: str) -> str:
    value = request.get(key, "")
    if not isinstance(value, str):
        raise WindowRequestError(f"{key} must be a text")
    return value


def _texts(value: object, what: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise WindowRequestError(f"{what} must be a list of texts")
    return tuple(value)


def _flag(request: Request, key: str) -> bool | None:
    value = request.get(key)
    if value is not None and not isinstance(value, bool):
        raise WindowRequestError(f"{key} must be true or false")
    return value


def _term(category: str, forms: tuple[str, ...]) -> Term:
    if any(char in form for form in forms for char in ";|\r\n"):
        raise InvalidAnswer("a term cannot hold a semicolon, a vertical bar or a line break")
    terms = read_terms(category, " | ".join(forms))
    if len(terms) != 1:
        raise InvalidAnswer("a term must hold letters or digits, and not start with #")
    return terms[0]


def _new_terms(request: Request) -> tuple[list[Term], list[tuple[str, tuple[str, ...]]]]:
    """The new terms, and the new spellings of terms that the study already has."""
    items = request.get("terms", [])
    if not isinstance(items, list):
        raise WindowRequestError("terms must be a list")
    terms: list[Term] = []
    spellings: list[tuple[str, tuple[str, ...]]] = []
    for item in items:
        if not isinstance(item, dict):
            raise WindowRequestError("a term must be a JSON object")
        category = _text(item, "category")
        if category not in CATEGORIES:
            raise WindowRequestError("unknown category")
        _, name, variants = _term(category, _texts(item.get("forms"), "forms"))
        known = _text(item, "known")
        if known:
            spellings.append((known, (name, *variants)))
        else:
            terms.append((category, name, variants))
    return terms, spellings


# ---------------------------------------------------------------- actions


def _studies(_request: Request, needs: Needs) -> Request:
    names, set_aside = find_studies(needs.layout)
    listed = []
    for name in names:
        try:
            study = read_study(needs.layout, name)
        except (EnvironmentRefused, ConfigError, ListError):
            # One study that cannot be read does not hide the others (FR-80).
            listed.append({"name": name, "readable": False, "families": {}})
            continue
        families = Counter(entry.category for entry in study.entries)
        listed.append({"name": name, "readable": True, "families": dict(families)})
    return {"studies": listed, "set_aside": set_aside, "notice": NOTICE[needs.language]}


def _study(request: Request, needs: Needs) -> Request:
    study = read_study(needs.layout, _text(request, "name"))
    return {
        "name": study.name,
        "version": study.version,
        "participant_pattern": study.participant_pattern or "",
        "sites_in_france": study.sites_in_france,
        "terms": [
            {"category": e.category, "code": e.code, "forms": [e.term, *e.variants]}
            for e in study.entries
        ],
    }


def _propose(request: Request, needs: Needs) -> Request:
    files = _texts(request.get("files"), "files")
    if len(files) > MAX_DOCUMENTS:
        raise EnvironmentRefused("too many documents at once: 20 at most")
    new_name = _text(request, "new_name")
    if new_name:  # said now, not after the person has read the terms
        check_new_name(needs.layout, new_name)
    formats = [identify(Path(file)) for file in files]  # before any of them is read
    try:
        documents = [(Path(f).read_bytes(), kind) for f, kind in zip(files, formats, strict=True)]
    except OSError:
        raise EnvironmentRefused("one of the documents cannot be read") from None
    name = _text(request, "study")
    study = read_study(needs.layout, name) if name else None
    common, allowlist = study_lists(needs.layout, name)
    in_france = _flag(request, "sites_in_france")
    if in_france is None:
        in_france = load_study_config(needs.layout, name).sites_in_france if name else True
    proposal = propose_terms(
        documents,
        needs.ner() if documents else None,
        french_places=in_france,
        known=None if study is None else Denylist(study.entries),
        common=common,
        allowlist=allowlist,
    )
    return {
        "families": list(FAMILIES),
        "languages": list(proposal.languages),
        "participant_pattern": proposal.participant_pattern or "",
        "participant_example": proposal.participant_example,
        "terms": [{**asdict(item), "forms": list(item.forms)} for item in proposal.candidates],
    }


_REASON: dict[str, dict[Language, str]] = {
    "create": {
        "en": "create the study {name}, with {count} term(s) in its denylist",
        "fr": "créer l'étude {name}, avec {count} terme(s) dans sa liste noire",
    },
    "complete": {
        "en": "complete the study {name}: {count} term(s) added or completed",
        "fr": "compléter l'étude {name} : {count} terme(s) ajouté(s) ou complété(s)",
    },
}


def _confirm(action: str, name: str, count: int, needs: Needs) -> None:
    reason = _REASON[action][needs.language].format(name=name, count=count)
    confirm_in_window(f"{action} a study", reason, host=needs.host)


def _create(request: Request, needs: Needs) -> Request:
    name = check_new_name(needs.layout, _text(request, "name"))
    pattern = read_pattern(_text(request, "participant_pattern"))
    terms, spellings = _new_terms(request)
    if spellings:
        raise WindowRequestError("a new study has no term to complete")
    draft = StudyDraft(
        name, pattern, tuple(terms), sites_in_france=_flag(request, "sites_in_france")
    )
    # Every reason to refuse comes before the authentication: nobody confirms for nothing.
    check_draft(needs.layout, draft)
    _confirm("create", name, len(terms), needs)
    return {"name": name, "terms": create_study(needs.layout, draft)}


def _complete(request: Request, needs: Needs) -> Request:
    name = _text(request, "name")
    pattern = read_pattern(_text(request, "participant_pattern"))
    terms, spellings = _new_terms(request)
    change = StudyChange(
        name,
        _text(request, "version"),
        tuple(terms),
        tuple(spellings),
        pattern,
        _flag(request, "sites_in_france"),
    )
    complete_study(needs.layout, change, write=False)
    _confirm("complete", name, len(terms) + len(spellings), needs)
    return {"name": name, "terms": complete_study(needs.layout, change)}


ACTIONS: dict[str, Callable[[Request, Needs], Request]] = {
    "studies": _studies,
    "study": _study,
    "propose": _propose,
    "create": _create,
    "complete": _complete,
}


def answer(action: str, request: Request, needs: Needs) -> Request:
    """The answer to one request of the window."""
    return ACTIONS[action](request, needs)
