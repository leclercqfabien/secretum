# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Person and location names with Presidio and spaCy, in French and English (FR-01, FR-04).

The spaCy models ``fr_core_news_md`` and ``en_core_web_md`` are installed once, as
pinned packages, by the installer (SR-08 (b), SR-09). Secretum loads them from the
installed packages, each one when a text needs it, and never lets Presidio download a
model. Only the spaCy recogniser is registered: Secretum's
own patterns detect e-mail addresses, telephone numbers and identifiers, so
Presidio's pattern recognisers are not loaded.

Presidio's e-mail recogniser, if any code loads it, uses ``tldextract``, which would
download the public suffix list at first use. :func:`disable_suffix_list_download`
makes ``tldextract`` use the copy of the list bundled with the package, without any
download (SR-08, CLAUDE.md rule 3).

The text is analysed line by line, so that a name never spans two paragraphs. Each
line is read with the model of the language of the document, or of its own language
when that is clear (:mod:`secretum.detect.language`). The English model misses French
names in a list or a table; the French model reads English lines too, and only its
names of two proper nouns or more, as the English model tags them, are kept.
"""

import copy
from collections.abc import Iterator
from importlib.metadata import PackageNotFoundError, version
from typing import TYPE_CHECKING, Any

from secretum.detect.language import ENGLISH, FRENCH, line_language
from secretum.detect.matching import Detection

if TYPE_CHECKING:
    from presidio_analyzer import AnalyzerEngine

__all__ = ["MODELS", "PresidioNer", "disable_suffix_list_download"]

MODELS = {FRENCH: "fr_core_news_md", ENGLISH: "en_core_web_md"}
ENTITIES = {"PERSON": "PERSON", "LOCATION": "LOCATION"}
_LABELS = frozenset({"PER", "PERSON", "LOC", "GPE"})
"""Labels of the models that are read; every other one (organisation, date) is ignored."""


def disable_suffix_list_download() -> None:
    """Make every ``tldextract.extract`` call use the bundled public suffix list."""
    import tldextract

    offline: Any = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)
    tldextract.extract = offline


def _lines(text: str) -> Iterator[tuple[int, str]]:
    position = 0
    for line in text.splitlines(keepends=True):
        stripped = line.rstrip("\r\n")
        if stripped.strip():
            yield position, stripped
        position += len(line)


def _installed_model_versions() -> str:
    """Versions of the installed spaCy models, known before any text is analysed.

    Empty when one is missing: the report then says that the model is not known.
    """
    try:
        return ", ".join(f"{name}-{version(name)}" for name in MODELS.values())
    except PackageNotFoundError:
        return ""


def _engine(language: str) -> "AnalyzerEngine":
    disable_suffix_list_download()
    import spacy
    from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
    from presidio_analyzer.nlp_engine import NerModelConfiguration, SpacyNlpEngine
    from presidio_analyzer.predefined_recognizers import SpacyRecognizer

    nlp = spacy.load(MODELS[language])
    configuration = NerModelConfiguration(
        model_to_presidio_entity_mapping={
            "PER": "PERSON",
            "PERSON": "PERSON",
            "LOC": "LOCATION",
            "GPE": "LOCATION",
        },
        labels_to_ignore=[label for label in nlp.pipe_labels["ner"] if label not in _LABELS],
    )
    engine = SpacyNlpEngine(
        models=[{"lang_code": language, "model_name": MODELS[language]}],
        ner_model_configuration=configuration,
    )
    # Loaded here, because SpacyNlpEngine.load() would download a missing model.
    engine.nlp = {language: nlp}  # type: ignore[assignment]
    registry = RecognizerRegistry(supported_languages=[language])
    registry.add_recognizer(
        SpacyRecognizer(supported_language=language, supported_entities=list(ENTITIES))
    )
    return AnalyzerEngine(nlp_engine=engine, registry=registry, supported_languages=[language])


class PresidioNer:
    """Named entity recognition through Presidio; each model is loaded once."""

    def __init__(self) -> None:
        self._engines: dict[str, AnalyzerEngine] = {}
        self.language = FRENCH
        self.model_version = _installed_model_versions()

    def for_language(self, language: str) -> "PresidioNer":
        """The same models, for a document whose main language is *language*."""
        other = copy.copy(self)  # the engines are shared
        other.language = language
        return other

    def _load(self, language: str) -> "AnalyzerEngine":
        if language not in self._engines:
            self._engines[language] = _engine(language)
        return self._engines[language]

    def _spans(self, line: str, language: str, entities: list[str]) -> list[tuple[int, int, str]]:
        """(start, end, entity) of the names in *line*, trimmed to letters and digits."""
        found: list[tuple[int, int, str]] = []
        for result in self._load(language).analyze(line, language=language, entities=entities):
            start, end = result.start, result.end
            while start < end and not line[start].isalnum():
                start += 1
            while end > start and not line[end - 1].isalnum():
                end -= 1
            if end > start:
                found.append((start, end, result.entity_type))
        return found

    def _french_names(self, line: str) -> list[tuple[int, int, str]]:
        """Names of persons that the French model finds in an English *line*."""
        spans = self._spans(line, FRENCH, ["PERSON"])
        if not spans:
            return []
        nlp_engine = self._load(ENGLISH).nlp_engine
        assert nlp_engine is not None  # noqa: S101 - set by _engine
        words = [
            (token.idx, token.idx + len(token), token.pos_ == "PROPN" and token.text[0].isupper())
            for token in nlp_engine.process_text(line, ENGLISH).tokens
            if token.is_alpha
        ]
        kept = []
        for start, end, entity in spans:
            proper = [is_name for s, e, is_name in words if s < end and start < e]
            if len(proper) >= 2 and all(proper):
                kept.append((start, end, entity))
        return kept

    def detect(self, text: str) -> list[Detection]:
        """Person and location names in *text*."""
        found: dict[Detection, None] = {}  # in order, each once
        for offset, line in _lines(text):
            language = line_language(line, self.language)
            spans = self._spans(line, language, list(ENTITIES))
            if language == ENGLISH:
                spans += self._french_names(line)
            for start, end, entity in spans:
                method = f"presidio:{entity}"
                found[Detection(offset + start, offset + end, ENTITIES[entity], method)] = None
        return list(found)
