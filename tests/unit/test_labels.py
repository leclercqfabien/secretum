# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Terms that the document itself names (FR-83). Every name is fictitious."""

import pytest

from secretum.detect.labels import (
    ESTABLISHMENT_METHOD,
    EXTENSION_METHOD,
    DocumentText,
    LabelledTerm,
    detect_establishments,
    label_category,
    labelled_terms,
    lower_case_words,
)
from secretum.detect.lists import Allowlist, Denylist
from secretum.detect.matching import Detection
from secretum.detect.pipeline import Detector
from secretum.review import Occurrence, review_items


def _establishments(text: str) -> list[str]:
    return [text[d.start : d.end] for d in detect_establishments(text)]


@pytest.mark.req("FR-83")
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "urologist at Centre hospitalier Sainte-Aubaine in Rennes",
            "Centre hospitalier Sainte-Aubaine",
        ),
        (
            "la Clinique urologique des Hauts-Tilleuls, Dijon",
            "Clinique urologique des Hauts-Tilleuls",
        ),
        ("à l'Institut pelvien de Valmorte.", "Institut pelvien de Valmorte"),
        ("Hôpital privé de l’Ormeau-Gris", "Hôpital privé de l’Ormeau-Gris"),
        ("suivi au CHU de Brévigny", "CHU de Brévigny"),
        ("treated at Thornley Infirmary since May", "Thornley Infirmary"),
        ("The Royal Thornley Hospital", "Royal Thornley Hospital"),
        ("at University Hospital of Thornley", "University Hospital of Thornley"),
        ("Thornley and Marsh Medical Centre", "Thornley and Marsh Medical Centre"),
    ],
)
def test_an_establishment_is_found_by_its_usual_word(text: str, expected: str) -> None:
    assert _establishments(text) == [expected]


@pytest.mark.req("FR-83")
@pytest.mark.parametrize(
    "text",
    [
        "L'étude clinique Ortolan commence en mai",
        "You will come to the hospital five times",
        "Each Hospital receives a box",
        "Participating Hospitals",
        "Le centre hospitalier reçoit les tablettes",
        "National Cancer Institute",
        "Centre 10",
    ],
)
def test_the_usual_word_alone_names_nothing(text: str) -> None:
    assert _establishments(text) == []


@pytest.mark.req("FR-83")
@pytest.mark.parametrize(
    ("label", "category"),
    [
        ("Sponsor", "SPONSOR"),
        ("Promoteur :", "SPONSOR"),
        ("Sponsor name and address", "SPONSOR"),
        ("CRO", "CRO"),
        ("Contract research organisation and legal representative in the European Union", "CRO"),
        ("Central laboratory", "VENDOR"),
        ("Laboratoire central", "VENDOR"),
        ("Site", "SITE"),
        ("Centre investigateur", "SITE"),
        ("Investigational site", "SITE"),
        ("Coordonnateur", "PERSON"),
        ("Investigateur coordonnateur", "PERSON"),
        ("Coordinating investigator", "PERSON"),
        ("Responsable médical du promoteur", "PERSON"),
        ("Sponsor protocol identifier", None),
        ("Site distribution and geographic scope", None),
        ("Blinded roles", None),
        ("Primary endpoint", None),
        ("", None),
        (None, None),
    ],
)
def test_a_label_gives_the_category_of_its_value(label: str | None, category: str | None) -> None:
    assert label_category(label) == category


def _terms(*texts: DocumentText, usual: str = "") -> list[tuple[str, str]]:
    return [(t.term, t.category) for t in labelled_terms(texts, lower_case_words([usual]))]


@pytest.mark.req("FR-83")
def test_the_value_beside_a_label_and_its_short_forms() -> None:
    assert _terms(
        DocumentText("Marelvane Medical SAS, 8 rue des Tilleuls, 69007 Lyon", None, "Sponsor"),
        DocumentText("Costerive Clinical Research", None, "Contract research organisation"),
        DocumentText("Dr Jeanne Valbrègue, Clinique des Ormes", None, "Coordonnateur"),
    ) == [
        ("Marelvane Medical SAS", "SPONSOR"),
        ("Marelvane Medical", "SPONSOR"),
        ("Marelvane", "SPONSOR"),
        ("Costerive Clinical Research", "CRO"),
        ("Costerive", "CRO"),
        ("Jeanne Valbrègue", "PERSON"),
    ]


@pytest.mark.req("FR-83")
def test_the_value_after_a_label_on_a_line_or_after_a_phrase() -> None:
    text = (
        "Promoteur : Marelvane Pharma\nCRO: Costerive\nCentre investigateur : Hauts-Tilleuls\n"
        "The trial is sponsored by Orvilane Biosciences Ltd and hosted by Tessevane."
    )
    assert _terms(DocumentText(text)) == [
        ("Marelvane Pharma", "SPONSOR"),
        ("Marelvane", "SPONSOR"),
        ("Costerive", "CRO"),
        ("Hauts-Tilleuls", "SITE"),
        ("Orvilane Biosciences Ltd", "SPONSOR"),
        ("Orvilane Biosciences", "SPONSOR"),
        ("Orvilane", "SPONSOR"),
        ("Tessevane", "VENDOR"),
    ]


@pytest.mark.req("FR-83")
def test_the_values_below_a_column_header() -> None:
    assert _terms(
        DocumentText("Thornley Infirmary", "Hospital"),
        DocumentText("Pr Hugues Lemarival", "Investigator"),
        # A table of tasks: what stands below "Sponsor" is not a company.
        DocumentText("Approves", "Sponsor"),
        DocumentText("Reports to the sponsor", "Investigator"),
    ) == [("Thornley Infirmary", "SITE"), ("Hugues Lemarival", "PERSON")]


@pytest.mark.req("FR-83")
@pytest.mark.parametrize(
    "value",
    ["Not applicable", "N/A", "To be determined", "Responsible", "Sponsor", "Clinical Research",
     "01 99 00 52 18", "Dr Jeanne Valbrègue", ""],
)  # fmt: skip
def test_a_value_that_is_not_a_name_is_left_out(value: str) -> None:
    assert _terms(DocumentText(value, None, "Sponsor"), usual="the responsible person") == []


@pytest.mark.req("FR-83")
def test_an_address_does_not_make_a_company_name_a_usual_word() -> None:
    assert lower_case_words(["write to dpo@marelvane.example or www.marelvane.example"]) == {
        "write", "to", "or",
    }  # fmt: skip


def _detector(*texts: DocumentText, allowed: tuple[str, ...] = ()) -> Detector:
    return Detector(Denylist(()), Allowlist(allowed)).for_document(texts)


@pytest.mark.req("FR-83")
@pytest.mark.req("FR-40")
def test_a_labelled_term_is_proposed_everywhere_and_needs_a_decision() -> None:
    detector = _detector(DocumentText("Premier Clinical Research", None, "CRO"))
    assert [t.term for t in detector.labelled] == ["Premier Clinical Research", "Premier"]
    text = "Le premier envoi de Premier arrive chez premier clinical research."
    found = detector.detect(text).detections
    # A single word is found with a capital letter only.
    assert [(text[d.start : d.end], d.category, d.method) for d in found] == [
        ("Premier", "CRO", "rule:label-short"),
        ("premier clinical research", "CRO", "rule:label"),
    ]
    items = review_items(
        Occurrence(text, d.start, d.end, d.category, d.method, f"{{CRO_000{i}}}")
        for i, d in enumerate(found, start=1)
    )
    assert [(item.to_decide, item.everywhere) for item in items] == [(True, False), (True, True)]


@pytest.mark.req("FR-83")
@pytest.mark.req("FR-05")
def test_the_allowlist_applies_to_a_labelled_term() -> None:
    detector = _detector(DocumentText("Costerive", None, "CRO"), allowed=("Costerive",))
    assert detector.detect("Costerive sends the report").detections == ()


@pytest.mark.req("FR-83")
@pytest.mark.req("FR-82")
@pytest.mark.parametrize(
    ("text", "certain", "beside"),
    [
        ("Le CHU Rennes Investigateur Principal Jean Dupont", "CHU Rennes", []),
        ("CHU de Rennes Madame Lefort", "CHU de Rennes", []),
        ("CHU de Rennes Dr Paul Martin", "CHU de Rennes", []),
        ("CHU de Rennes Cardiologue", "CHU de Rennes", []),
        ("CHU de Rennes Adverse Events Reported", "CHU de Rennes", ["Adverse Events Reported"]),
        ("H\u00d4PITAL RENNES PATIENTS TRAIT\u00c9S PAR ASPIRINE", "H\u00d4PITAL RENNES", []),
        ("CHU de Rennes Montclair", "CHU de Rennes", ["Montclair"]),
        ("Groupe hospitalier CHU de Rennes", "Groupe hospitalier CHU de Rennes", []),
    ],
)
def test_the_words_beside_a_listed_hospital_never_enter_its_code(
    text: str, certain: str, beside: list[str]
) -> None:
    detector = Detector(Denylist(()), Allowlist(()), french_places=True)
    found = [
        (text[d.start : d.end], d.method)
        for d in detector.detect(text).detections
        if d.category == "SITE"
    ]
    assert found == [
        (certain, "list:french-hospital"),
        *((words, EXTENSION_METHOD) for words in beside),
    ]


@pytest.mark.req("FR-83")
@pytest.mark.req("FR-40")
def test_the_hospital_is_replaced_even_if_the_words_beside_it_are_rejected() -> None:
    text = "CHU de Rennes Montclair"
    detector = Detector(
        Denylist(()), Allowlist(()), french_places=True, rejected=[("SITE", "montclair")]
    )
    (found,) = detector.detect(text).detections
    assert found == Detection(0, 13, "SITE", "list:french-hospital")


class _Model:
    """A language model that finds the given values."""

    model_version = ""

    def __init__(self, *values: tuple[str, str]) -> None:
        self.values = values

    def for_language(self, language: str) -> "_Model":
        return self

    def detect(self, text: str) -> list[Detection]:
        return [
            Detection(text.index(v), text.index(v) + len(v), category, f"presidio:{category}")
            for v, category in self.values
        ]


@pytest.mark.req("FR-82")
@pytest.mark.req("FR-83")
@pytest.mark.parametrize(
    ("text", "model", "expected"),
    [
        (  # anomaly #11: the town of the hospital joined to the word that follows
            "vu au CHU de Rennes Montclair.",
            ("Rennes Montclair", "LOCATION"),
            [("CHU de Rennes", "SITE", False), ("Montclair", "SITE", True)],
        ),
        (
            "CHU Rennes Jean Dupont",
            ("Jean Dupont", "PERSON"),
            [("CHU Rennes", "SITE", False), ("Jean Dupont", "PERSON", True)],
        ),
        (
            "Hôpital Pontchaillou Rennes Montclair",
            ("Rennes Montclair", "LOCATION"),
            [
                ("Hôpital Pontchaillou", "SITE", False),
                ("Rennes", "LOCATION", False),
                ("Montclair", "SITE", True),
            ],
        ),
        (  # after a comma, another item starts: a person is not cut
            "CHU de Nantes, Lorient Martin",
            ("Lorient Martin", "PERSON"),
            [("CHU de Nantes", "SITE", False), ("Lorient Martin", "PERSON", True)],
        ),
    ],
)
def test_a_listed_hospital_and_town_stay_certain_whatever_the_model_joins(
    text: str, model: tuple[str, str], expected: list[tuple[str, str, bool]]
) -> None:
    detector = Detector(Denylist(()), Allowlist(()), french_places=True, ner=_Model(model))
    assert [
        (text[d.start : d.end], d.category, not d.method.startswith("list:"))
        for d in detector.detect(text).detections
    ] == expected


@pytest.mark.req("FR-83")
def test_usual_words_of_the_document_do_not_follow_a_hospital() -> None:
    text = "CHU de Rennes Adverse Events Reported"
    detector = Detector(Denylist(()), Allowlist(()), french_places=True)
    detector = detector.for_document([DocumentText(text), DocumentText("the adverse events")])
    (found,) = detector.detect(text).detections
    assert text[found.start : found.end] == "CHU de Rennes"


@pytest.mark.req("FR-83")
def test_an_establishment_stops_before_a_person() -> None:
    assert _establishments("Clinique des Hauts-Tilleuls Madame Lefort") == [
        "Clinique des Hauts-Tilleuls"
    ]
    assert _establishments("Clinique du Docteur Marnaud") == ["Clinique du Docteur Marnaud"]


@pytest.mark.req("FR-83")
@pytest.mark.req("FR-40")
def test_an_establishment_out_of_the_list_needs_a_decision() -> None:
    detector = Detector(Denylist(()), Allowlist(()), french_places=True)
    (other,) = detector.detect("Clinique des Hauts-Tilleuls").detections
    assert other.method == ESTABLISHMENT_METHOD


def test_a_labelled_term_of_one_word_is_short() -> None:
    assert LabelledTerm("Costerive", "CRO").short
    assert not LabelledTerm("Costerive Research", "CRO").short
