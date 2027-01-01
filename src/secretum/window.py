# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""What the window of Secretum.app asks for (FR-84 to FR-88): ``secretum window ACTION``.

The window holds no rule of its own: it sends a request, one JSON object on the
standard input, and shows the answer, one JSON object on the standard output.

- ``studies``: the studies, with the number of terms of each family, and the reviews
  that wait;
- ``study``: the terms and the settings of one study;
- ``propose``: the terms found in the documents chosen by the person;
- ``create`` and ``complete``: write what the person ticked and typed. They are
  human-only operations: macOS authenticates the person each time (SR-06, SR-07);
- ``neutralise``: the first step for a document, which replaces nothing: its text and
  the values proposed; ``review`` gives them again for a review that was not finished;
- ``locate``: where a term that the person adds stands in the text shown;
- ``decide``: keep the decisions taken so far in ``review.xlsx``; nothing is applied;
- ``apply``: replace, check and export (human-only);
- ``discard``: delete a review that is not applied, with its copies (human-only).

The answers hold original values: they go through a pipe to
the window, never to a terminal, a file or the log (SR-04).
"""

import json
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import TextIO

from secretum.auth import confirm_in_window
from secretum.check import Finding
from secretum.codes import CATEGORIES
from secretum.config import Config, ConfigError, DataRootLayout, load_study_config
from secretum.detect.lists import Denylist, ListError
from secretum.detect.normalise import normalise_term
from secretum.detect.pipeline import NerBackend
from secretum.environment import EnvironmentRefused
from secretum.host import Host
from secretum.io.formats import identify, require_supported_extension
from secretum.notice import NOTICE, Language
from secretum.propose.document import FAMILIES, propose_terms, terms_of_review
from secretum.replace.mapping import clean_value
from secretum.report import REPORT
from secretum.review import MAX_TERM, Addition, ReviewError, ReviewProgress, visible
from secretum.review_text import find_term
from secretum.runner import (
    ALREADY_RESTORED,
    SEVERAL_FILES,
    OpenReview,
    RunOutcome,
    apply_review,
    awaits_export,
    check_applicable,
    check_path,
    check_restorable,
    check_run,
    find_run,
    open_review,
    pending_reviews,
    prepare_review,
    purge_run,
    restorable_runs,
    restore_run,
    reviewed_run,
    run_in_name,
    save_review,
)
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
REMINDED = ("SPONSOR", "CRO", "VENDOR", "PRODUCT", "SITE", "INVESTIGATOR")
"""Families whose absence is recalled, without blocking anything (FR-86, FR-88)."""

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
    "a term must hold letters or digits, and hold no semicolon nor start with #": "un terme doit"
    " contenir des lettres ou des chiffres, sans point-virgule, et ne pas commencer par #",
    "a term cannot be both always neutralised and always kept in clear text; nothing was"
    " changed": "un terme ne peut pas être à la fois toujours neutralisé et toujours gardé en"
    " clair ; rien n'a été modifié",
    "the file is in the outputs folder; process the source file": "ce fichier est dans le dossier"
    " des fichiers neutralisés ; choisissez le document d'origine",
    "the file does not exist or is not a regular file": "ce fichier n'existe pas",
    "the file cannot be read": "ce fichier ne peut pas être lu",
    "select whole words of one paragraph, 200 characters at most, without braces": "sélectionnez"
    " des mots entiers d'un seul paragraphe, 200 caractères au plus, sans accolades",
    "some names or places have no decision yet": "des noms ou des lieux n'ont pas encore de"
    " décision",
    "the lists, the participant pattern or another setting of the study, the model or Secretum"
    " changed since the review file was written; start a new run": "les listes ou les réglages de"
    " l'étude, ou Secretum, ont changé depuis cette relecture ; neutralisez de nouveau le"
    " document",
    "the review decisions of this run were already applied": "les décisions de cette relecture ont"
    " déjà été appliquées",
    "this run was purged; start a new run": "cette relecture a été supprimée ; neutralisez de"
    " nouveau le document",
    "the source file already contains strings shaped like Secretum codes; the run is stopped"
    " because restore would be ambiguous (FR-25)": "ce document contient déjà des codes de"
    " Secretum : il a sans doute déjà été neutralisé ; choisissez le document d'origine",
    "no such run": "cette relecture n'existe plus",
    "the copy of the source is missing from the run folder": "la copie du document d'origine"
    " n'est plus dans le dossier de la relecture",
    "the copy of the source in the run folder was changed": "la copie du document d'origine a été"
    " modifiée depuis le début de la relecture",
    "the review file cannot be read": "le fichier review.xlsx ne peut pas être lu",
    "a spreadsheet in the run folder is newer than review.xlsx: the decisions may be in a copy,"
    " which is never read. Write them in review.xlsx itself and delete the copy; nothing was"
    " applied": "un tableur du dossier de la relecture est plus récent que review.xlsx : les"
    " décisions sont peut-être dans cette copie, qui n'est jamais lue. Supprimez-la ; rien n'a"
    " été appliqué",
    "the outputs folder cannot be written; nothing was exported, the transformed file and the"
    " report stay in the run folder": "le dossier des fichiers neutralisés n'accepte pas"
    " l'écriture ; rien n'a été exporté",
    "a file of the same name already exists in the outputs folder; nothing was exported, the"
    " transformed file and the report stay in the run folder": "un fichier du même nom existe"
    " déjà dans le dossier des fichiers neutralisés ; rien n'a été exporté",
    "this run was purged: its values can no longer be restored": "les valeurs de ce document ont"
    " été supprimées : elles ne peuvent plus être rétablies",
    "the review decisions of this run were not applied: there is nothing to restore": "la"
    " relecture de ce document n'est pas terminée : il n'y a rien à rétablir",
    "the returned file does not exist or is not a regular file": "ce fichier n'existe pas",
    ALREADY_RESTORED: "ce document a déjà été rétabli ; rien n'a été écrit. Déplacez ou renommez"
    " le fichier déjà rétabli pour recommencer",
    "the returned file cannot be read, or the restored folder cannot be written": "ce fichier ne"
    " peut pas être lu, ou le dossier des fichiers rétablis n'accepte pas l'écriture",
    "the restore report cannot be written in the run folder; nothing was restored": "le rapport ne"
    " peut pas être écrit ; rien n'a été rétabli",
    SEVERAL_FILES: "plusieurs fichiers portent le numéro de ce document dans le dossier des"
    " fichiers neutralisés : gardez-en un seul, déplacez les autres, puis recommencez",
    "this file format is not supported; Secretum reads .txt, .md, .csv, .docx and"
    " .xlsx files": "Secretum lit les documents Word,"
    " Excel, CSV et texte ; exportez ce fichier dans l'un de ces"
    " formats",
}
"""The messages that a person can meet in the window, in French (FR-76)."""


class WindowRequestError(Exception):
    """The request does not have the expected form. The message quotes nothing."""


Request = dict[str, object]


@dataclass(frozen=True)
class Needs:
    """What the actions need besides the request."""

    config: Config
    layout: DataRootLayout
    today: date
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
            listed.append({"name": name, "readable": False, "families": {}, "not_applicable": []})
            continue
        families = Counter(entry.category for entry in study.entries)
        listed.append(
            {
                "name": name,
                "readable": True,
                "families": dict(families),
                "not_applicable": list(study.not_applicable),
            }
        )
    return {
        "studies": listed,
        "set_aside": set_aside,
        "notice": NOTICE[needs.language],
        "reviews": [
            {
                "run": r.run_id,
                "study": r.study,
                "document": r.name,
                "undecided": r.undecided,
                "to_export": r.to_export,
                "outdated": r.copy is not None,
                "copy": "" if r.copy is None else str(r.copy),
            }
            for r in pending_reviews(needs.layout)
        ],
    }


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
    "complete-allowing": {
        "en": "complete the study {name}: {count} term(s) added or completed, and {allowed}"
        " always kept in clear text",
        "fr": "compléter l'étude {name} : {count} terme(s) ajouté(s) ou complété(s), et {allowed}"
        " toujours gardé(s) en clair",
    },
    "apply": {
        "en": "neutralise the document of run {name} (study {study}): {count} value(s) replaced,"
        " {allowed} kept in clear text",
        "fr": "neutraliser le document {name} (étude {study}) : {count} valeur(s) remplacée(s),"
        " {allowed} gardée(s) en clair",
    },
    "export": {
        "en": "export the neutralised document of run {name} (study {study})",
        "fr": "exporter le document neutralisé {name} (étude {study})",
    },
    "restore": {
        "en": "restore the original values of run {name} (study {study}) in the returned document",
        "fr": "rétablir les valeurs d'origine du document {name} (étude {study})",
    },
    "discard": {
        "en": "delete the review {name} (study {study}), without neutralising the document",
        "fr": "supprimer la relecture {name} (étude {study}), sans neutraliser le document",
    },
}


def _confirm(
    action: str, name: str, count: int, needs: Needs, *, study: str = "", allowed: int = 0
) -> None:
    reason = _REASON[action][needs.language].format(
        name=name, count=count, study=study, allowed=allowed
    )
    confirm_in_window(action, reason, host=needs.host)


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
        _texts(request.get("allowed", []), "allowed"),
        _texts(request.get("not_applicable", []), "not_applicable"),
    )
    if not set(change.not_applicable) <= set(FAMILIES):
        raise WindowRequestError("unknown category")
    complete_study(needs.layout, change, write=False)
    _confirm(
        "complete-allowing" if change.allowed else "complete",
        name,
        len(terms) + len(spellings),
        needs,
        allowed=len(change.allowed),
    )
    return {"name": name, "terms": complete_study(needs.layout, change)}


# ---------------------------------------------------------------- review of a document


def _shown(review: OpenReview) -> Request:
    rejected, accepted = review.decisions.rejected, review.decisions.accepted
    added = {normalise_term(addition.term) for addition in review.decisions.additions}
    text = review.text
    return {
        "run": review.run_id,
        "study": review.study,
        "document": review.name,
        "text": text.text,
        "sections": [asdict(section) for section in text.sections],
        "marks": [asdict(mark) for mark in text.marks],
        "inside": [asdict(mark) for mark in text.inside],
        "items": [
            {
                "id": item.item_id,
                "category": item.category,
                "code": item.code,
                "value": visible(" ".join(item.value.split())),
                "occurrences": item.occurrences,
                "locked": item.locked,
                "to_decide": item.to_decide,
                "decision": "reject"
                if item.code in rejected
                else "accept"
                if item.code in accepted
                else "",
                # Another family was given to the value: it stands among the additions.
                "moved": item.code in rejected and normalise_term(item.value) in added,
            }
            for item in review.items
        ],
        "additions": [
            {
                "term": addition.term,
                "category": addition.category,
                "places": find_term(addition.term, text.text),
            }
            for addition in review.decisions.additions
        ],
    }


def _neutralise(request: Request, needs: Needs) -> Request:
    source = Path(_text(request, "file"))
    study = read_study(needs.layout, _text(request, "study")).name
    prepared = prepare_review(
        source, study, needs.config, needs.layout, ner=needs.ner(), today=needs.today
    )
    assert prepared.review is not None  # noqa: S101 - always given by the first step
    return {
        **_shown(prepared.review),
        "in_icloud": needs.host.is_cloud_synchronised(source),
        "no_pattern": not prepared.participant_pattern_defined,
        "list_warnings": len(prepared.list_warnings),
    }


def _review(request: Request, needs: Needs) -> Request:
    return _shown(open_review(_text(request, "run"), needs.layout, ner=needs.ner()))


def _locate(request: Request, _needs: Needs) -> Request:
    """Where a term selected by the person stands. The window sends back the text that it
    shows, so that the document is not read again and the positions are its own."""
    term = " ".join(_text(request, "term").split())
    places = find_term(term, _text(request, "text")) if normalise_term(term) else []
    if not places or len(term) > MAX_TERM or any(char in term for char in "{}"):
        raise InvalidAnswer(
            "select whole words of one paragraph, 200 characters at most, without braces"
        )
    return {"term": term, "places": places}


def _keep(request: Request, needs: Needs) -> ReviewProgress:
    decisions, additions = request.get("decisions", {}), request.get("additions", [])
    if not isinstance(decisions, dict) or not all(
        key.isdecimal() and isinstance(value, str) for key, value in decisions.items()
    ):
        raise WindowRequestError("decisions must be texts by row number")
    if not isinstance(additions, list) or not all(isinstance(item, dict) for item in additions):
        raise WindowRequestError("additions must be a list of JSON objects")
    return save_review(
        _text(request, "run"),
        {int(key): value for key, value in decisions.items()},
        [Addition(_text(item, "term"), _text(item, "category")) for item in additions],
        needs.layout,
    )


def _decide(request: Request, needs: Needs) -> Request:
    return {"undecided": _keep(request, needs).undecided}


def _for_the_lists(outcome: RunOutcome, study: str, needs: Needs) -> Request:
    """What the person decided in this review, proposed for the lists of the study (FR-14,
    FR-75), and the families that the study still lacks (FR-88). Nothing is written."""
    content = read_study(needs.layout, study)
    common, allowlist = study_lists(needs.layout, study)
    known = Denylist(content.entries)
    listed = {normalise_term(f) for e in (*known.entries, *common.entries) for f in e.forms}
    listed |= {normalise_term(term) for term in allowlist.terms}
    values: list[tuple[str, str, bool]] = []
    others: list[tuple[str, str]] = []  # they may share a name with one that is proposed
    kept: dict[str, Request] = {}
    if outcome.decisions is not None:
        added = {normalise_term(a.term) for a in outcome.decisions.additions}
        for item in outcome.items:
            value, key = clean_value(item.value), normalise_term(item.value)
            if item.code in outcome.decisions.rejected and key in added:
                continue  # proposed below with the family that the person chose
            if item.code in outcome.decisions.accepted:
                values.append((item.category, value, item.everywhere))
                continue
            others.append((item.category, value))
            if item.code in outcome.decisions.rejected and item.category in FAMILIES:
                if key not in listed and ";" not in value and not value.startswith("#"):
                    kept.setdefault(key, {"category": item.category, "term": value})
        values += [(a.category, clean_value(a.term), True) for a in outcome.decisions.additions]
    terms = terms_of_review(values, known=known, common=common, others=others)
    found = {entry.category for entry in (*known.entries, *common.entries)}
    found |= {item.category for item in terms if item.ticked}
    return {
        "version": content.version,
        "terms": [{**asdict(item), "forms": list(item.forms)} for item in terms],
        "kept": list(kept.values()),
        "empty": [f for f in REMINDED if f not in found and f not in content.not_applicable],
    }


def _apply(request: Request, needs: Needs) -> Request:
    run_id = _text(request, "run")
    study, run_dir = find_run(needs.layout, run_id)
    ner = needs.ner()
    if awaits_export(run_id, needs.layout):
        _confirm("export", run_id, 0, needs, study=study)
    else:
        check_applicable(run_id, needs.layout, ner=ner)
        progress = _keep(request, needs)  # what is applied is what the window shows
        if progress.undecided:
            raise EnvironmentRefused("some names or places have no decision yet")
        additions = request.get("additions", [])
        added = len(additions) if isinstance(additions, list) else 0
        count = progress.accepted + added
        _confirm("apply", run_id, count, needs, study=study, allowed=progress.rejected)
    outcome = apply_review(run_id, needs.config, needs.layout, ner=ner)
    check = outcome.check
    findings = () if check is None else (*check.denylist_hits, *check.detections)
    return {
        "run": run_id,
        "study": study,
        "exported": outcome.exported,
        "shown": str(outcome.exported_to or run_dir / REPORT),
        "findings": _places(findings),
        "near_codes": 0 if check is None else len(check.near_codes),
        "list_warnings": len(outcome.list_warnings),
        **_for_the_lists(outcome, study, needs),
    }


def _discard(request: Request, needs: Needs) -> Request:
    """Delete a review that is not applied: the copy of the document and the review file.
    A run already applied has a mapping table: it is purged from the terminal only."""
    run_id = _text(request, "run")
    study, _ = find_run(needs.layout, run_id)
    waiting = {review.run_id for review in pending_reviews(needs.layout) if not review.to_export}
    if run_id not in waiting:
        raise EnvironmentRefused("the review decisions of this run were already applied")
    _confirm("discard", run_id, 0, needs, study=study)
    purge_run(run_id, needs.layout)
    return {"run": run_id}


# ------------------------------------------------- documents to restore or to check


def _document(request: Request, needs: Needs) -> Request:
    """What the name of a document says of its run, and the runs that can be restored."""
    path = Path(_text(request, "file"))
    require_supported_extension(path)
    runs = dict(restorable_runs(needs.layout))
    named = run_in_name(path.name) or ""
    return {
        "run": named if named in runs else "",
        "checked_as_run": reviewed_run(path, needs.config, needs.layout) is not None,
        "runs": [{"run": run, "study": study} for run, study in runs.items()],
    }


def _restore(request: Request, needs: Needs) -> Request:
    """Restore a returned file, human-only (FR-23, SR-07). The answer names codes only."""
    returned, run_id = Path(_text(request, "file")), _text(request, "run")
    require_supported_extension(returned)
    check_restorable(run_id, returned, needs.config, needs.layout)
    study, run_dir = find_run(needs.layout, run_id)
    _confirm("restore", run_id, 0, needs, study=study)
    outcome = restore_run(run_id, returned, needs.config, needs.layout)
    return {
        "run": run_id,
        "study": study,
        "shown": str(outcome.restored_to),
        "report": str(run_dir / outcome.report_name),
        "restored": sum(outcome.result.restored.values()),
        "anomalies": [
            {"kind": a.kind, "code": a.code or a.likely_code or "", "found": a.found or ""}
            for a in outcome.result.anomalies
        ],
        "absent_properties": len(outcome.result.absent_properties),
    }


def _check(request: Request, needs: Needs) -> Request:
    """Check a document before it is sent (FR-45); nothing is written. A file that
    Secretum exported is checked as the file of its run."""
    path = Path(_text(request, "file"))
    run_id = reviewed_run(path, needs.config, needs.layout)
    others: tuple[Finding, ...] = ()
    if run_id is not None:
        study, _ = find_run(needs.layout, run_id)
        of_run = check_run(run_id, needs.config, needs.layout, ner=needs.ner())
        result, others, warnings = of_run.check, of_run.detections, of_run.list_warnings
    else:
        study = read_study(needs.layout, _text(request, "study")).name
        outcome = check_path(path, study, needs.layout, ner=needs.ner())
        result, warnings = outcome.check, outcome.list_warnings
    return {
        "run": run_id or "",
        "study": study,
        "passed": result.passed,
        "findings": _places((*result.denylist_hits, *result.detections)),
        "to_look_at": _places((*others, *result.near_codes)),
        "features": [
            {"name": _FEATURES[needs.language].get(name, name), "count": count}
            for name, count in result.features.items()
        ],
        "codes": result.residual_codes,
        "list_warnings": len(warnings),
    }


def _places(findings: Sequence[Finding]) -> list[Request]:
    """Categories and places, never a value (SR-04)."""
    return [{"category": f.category, "part": f.where} for f in findings]


_FEATURES: dict[Language, dict[str, str]] = {
    "en": {},
    "fr": {
        "comments": "commentaires",
        "tracked changes": "modifications suivies",
        "hidden text": "texte masqué",
        "hidden sheets": "feuilles masquées",
        "hidden rows": "lignes masquées",
        "hidden columns": "colonnes masquées",
        "author property": "propriété « auteur »",
        "last modified by property": "propriété « modifié par »",
        "company property": "propriété « société »",
        "manager property": "propriété « responsable »",
        "possible RPPS numbers, not replaced": "numéros RPPS possibles, non remplacés",
        "values replaced only where detected, left elsewhere": "valeurs remplacées seulement là"
        " où elles ont été trouvées, laissées ailleurs",
    },
}


ACTIONS: dict[str, Callable[[Request, Needs], Request]] = {
    "studies": _studies,
    "study": _study,
    "propose": _propose,
    "create": _create,
    "complete": _complete,
    "neutralise": _neutralise,
    "review": _review,
    "locate": _locate,
    "decide": _decide,
    "apply": _apply,
    "discard": _discard,
    "document": _document,
    "restore": _restore,
    "check": _check,
}


def answer(action: str, request: Request, needs: Needs) -> Request:
    """The answer to one request of the window."""
    try:
        return ACTIONS[action](request, needs)
    except ReviewError as error:  # a sentence without any value, like the others
        raise EnvironmentRefused(str(error)) from None
