# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Person and location names with Presidio and the French spaCy model (FR-01, FR-04).

The spaCy model ``fr_core_news_md`` is installed once, as a pinned package, by the
installer (SR-08 (b), SR-09). Secretum loads it from the installed package and never
lets Presidio download a model. Only the spaCy recogniser is registered: Secretum's
own patterns detect e-mail addresses, telephone numbers and identifiers, so
Presidio's pattern recognisers are not loaded.

Presidio's e-mail recogniser, if any code loads it, uses ``tldextract``, which would
download the public suffix list at first use. :func:`disable_suffix_list_download`
makes ``tldextract`` use the copy of the list bundled with the package, without any
download (SR-08, CLAUDE.md rule 3).

The text is analysed line by line, so that a name never spans two paragraphs.
"""

from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

from secretum.detect.matching import Detection

if TYPE_CHECKING:
    from presidio_analyzer import AnalyzerEngine

__all__ = ["MODEL_NAME", "PresidioNer", "disable_suffix_list_download"]

MODEL_NAME = "fr_core_news_md"
ENTITIES = {"PERSON": "PERSON", "LOCATION": "LOCATION"}
LANGUAGE = "fr"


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


def _installed_model_version() -> str:
    """Version of the installed spaCy model, known before any text is analysed."""
    from importlib.metadata import PackageNotFoundError, version

    try:
        return f"{MODEL_NAME}-{version(MODEL_NAME)}"
    except PackageNotFoundError:
        return ""


class PresidioNer:
    """Named entity recognition through Presidio, loaded once per process."""

    def __init__(self) -> None:
        self._engine: AnalyzerEngine | None = None
        self.model_version = _installed_model_version()

    def _load(self) -> "AnalyzerEngine":
        if self._engine is not None:
            return self._engine
        disable_suffix_list_download()
        import spacy
        from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
        from presidio_analyzer.nlp_engine import NerModelConfiguration, SpacyNlpEngine
        from presidio_analyzer.predefined_recognizers import SpacyRecognizer

        nlp = spacy.load(MODEL_NAME)
        self.model_version = f"{MODEL_NAME}-{nlp.meta.get('version', 'unknown')}"
        configuration = NerModelConfiguration(
            model_to_presidio_entity_mapping={
                "PER": "PERSON",
                "PERSON": "PERSON",
                "LOC": "LOCATION",
                "GPE": "LOCATION",
            },
            labels_to_ignore=["ORG", "MISC"],
        )
        engine = SpacyNlpEngine(
            models=[{"lang_code": LANGUAGE, "model_name": MODEL_NAME}],
            ner_model_configuration=configuration,
        )
        # Loaded here, because SpacyNlpEngine.load() would download a missing model.
        engine.nlp = {LANGUAGE: nlp}  # type: ignore[assignment]
        registry = RecognizerRegistry(supported_languages=[LANGUAGE])
        registry.add_recognizer(
            SpacyRecognizer(supported_language=LANGUAGE, supported_entities=list(ENTITIES))
        )
        self._engine = AnalyzerEngine(
            nlp_engine=engine, registry=registry, supported_languages=[LANGUAGE]
        )
        return self._engine

    def detect(self, text: str) -> list[Detection]:
        """Person and location names in *text*."""
        engine = self._load()
        found: list[Detection] = []
        for offset, line in _lines(text):
            for result in engine.analyze(line, language=LANGUAGE, entities=list(ENTITIES)):
                start, end = result.start, result.end
                while start < end and not line[start].isalnum():
                    start += 1
                while end > start and not line[end - 1].isalnum():
                    end -= 1
                if end > start:
                    found.append(
                        Detection(
                            offset + start,
                            offset + end,
                            ENTITIES[result.entity_type],
                            f"presidio:{result.entity_type}",
                        )
                    )
        return found
