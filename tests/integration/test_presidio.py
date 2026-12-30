# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Presidio with the French and English spaCy models, offline (FR-01, FR-04, SR-08)."""

from pathlib import Path

import pytest

from secretum import netguard
from secretum.detect.lists import combine, parse_allowlist, parse_denylist
from secretum.detect.pipeline import Detector
from secretum.detect.presidio import PresidioNer, disable_suffix_list_download
from tests.support.study99 import FIXTURE_ROOT, load_all

REPO_ROOT = Path(__file__).resolve().parents[2]
LISTS = FIXTURE_ROOT / "lists"
DENYLIST, ALLOWLIST, _ = combine(
    [parse_denylist((LISTS / "denylist.txt").read_bytes(), "STUDY-99/denylist.txt")],
    [
        parse_allowlist((LISTS / "common-allowlist.txt").read_bytes(), "common/allowlist.txt"),
        parse_allowlist((LISTS / "allowlist.txt").read_bytes(), "STUDY-99/allowlist.txt"),
    ],
)


@pytest.fixture(scope="module")
def ner() -> PresidioNer:
    return PresidioNer()


@pytest.mark.req("FR-01")
@pytest.mark.req("SR-08")
def test_names_and_places_offline(ner: PresidioNer) -> None:
    before = netguard.violation_count()
    text = "Le Dr Rémi Castaing a reçu la patiente à Toulouse."
    found = {(text[d.start : d.end], d.category) for d in ner.detect(text)}
    assert ("Rémi Castaing", "PERSON") in found
    assert ("Toulouse", "LOCATION") in found
    assert netguard.violation_count() == before, "loading and running NER used no network"
    assert ner.model_version.startswith("fr_core_news_md-3.8")


@pytest.mark.req("FR-01")
def test_ner_spans_stay_within_one_line(ner: PresidioNer) -> None:
    text = "Étude VLM-2817-202\n\nParticipant 202-03-001 à Toulouse"
    for detection in ner.detect(text):
        assert "\n" not in text[detection.start : detection.end]


@pytest.mark.req("FR-01")
@pytest.mark.req("FR-04")
@pytest.mark.req("SR-08")
def test_an_english_document_is_read_with_the_english_model(ner: PresidioNer) -> None:
    before = netguard.violation_count()
    english = ner.for_language("en")

    def found(backend: PresidioNer, text: str) -> set[tuple[str, str]]:
        return {(text[d.start : d.end], d.category) for d in backend.detect(text)}

    # A heading that the French model takes for a name (trial of 30/12/2026).
    assert found(english, "Adverse device effects") == set()
    assert ("Rosalind Peverhurst", "PERSON") in found(
        english, "The report was signed by Rosalind Peverhurst in London."
    )
    # A French name alone in a cell: found by the French model only.
    assert found(english, "Albane Frémicourt") == {("Albane Frémicourt", "PERSON")}
    # A French sentence in an English document is read with the French model.
    french = "Le Dr Rémi Castaing a reçu la patiente dans le service et il est à Toulouse."
    assert found(english, french) == found(ner, french)
    # The French backend is unchanged, and the models are loaded once.
    assert ner.language == "fr" and english._engines is ner._engines
    assert "en_core_web_md-3.8" in ner.model_version
    assert netguard.violation_count() == before


@pytest.mark.req("SR-08")
def test_public_suffix_list_is_never_downloaded() -> None:
    """Presidio's e-mail recogniser uses tldextract; the bundled list is used instead."""
    from presidio_analyzer.predefined_recognizers import EmailRecognizer

    disable_suffix_list_download()
    before = netguard.violation_count()
    results = EmailRecognizer().analyze("écrire à dpo@exemple.fr", ["EMAIL_ADDRESS"])
    assert results
    assert netguard.violation_count() == before


@pytest.mark.req("FR-04")
def test_light_mode_has_no_pytorch_or_eds_pseudo() -> None:
    lock = (REPO_ROOT / "uv.lock").read_text(encoding="utf-8").lower()
    for forbidden in ('name = "torch"', "eds-pseudo", "edsnlp", "huggingface", "transformers"):
        assert forbidden not in lock, forbidden


@pytest.mark.req("FR-03")
@pytest.mark.req("FR-04")
@pytest.mark.req("FR-08")
def test_study99_narrative(ner: PresidioNer) -> None:
    truth = load_all()["ae-narrative.txt"]
    text = truth.source.read_text(encoding="utf-8")
    detector = Detector(DENYLIST, ALLOWLIST, participant_pattern="202-NN-NNN", ner=ner)
    result = detector.detect(text)
    assert result == detector.detect(text)
    found = [text[d.start : d.end] for d in result.detections]
    for entity in truth.entities_for("v1.0"):
        if entity.method == "denylist":
            assert found.count(entity.value) == entity.occurrences, entity.value
    for keep in truth.must_keep:
        assert all(keep.value not in value for value in found), keep.value
    # Detection recall before review, against the v1.0 criterion (SRS section 7).
    detected = [e for e in truth.entities_for("v1.0") if e.method == "detection"]
    covered = sum(min(e.occurrences, sum(e.value in value for value in found)) for e in detected)
    assert covered / sum(e.occurrences for e in detected) >= 0.90
