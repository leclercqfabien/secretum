# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""First terms of a study, proposed from its documents, without a model (FR-84).

Every name is fictitious. The measurement with the models is in
``tests/integration/test_new_study_measurement.py``.
"""

import pytest

from secretum.detect.lists import parse_allowlist, parse_denylist
from secretum.io.formats import FileFormat
from secretum.propose.document import Candidate, Proposal, propose_terms

SYNOPSIS = """Sponsor: Orvance Pharma SAS
CRO: Castelvert Clinical Research
Protocol number: ORV-1234-301
Acronym: PELICAN
Registration: NCT09999999
Orvance Pharma and Castelvert run the PELICAN study.
ORV-1234 (orvatinib) is given as tablets. The orvatinib dose is fixed.
Coordinating investigator: Dr Anne Tessier
Site: Clinique du Lac, Vauban
Clinique du Lac includes participants 77-01-001 and 77-01-002.
The HERON word stands here, and HERON again.
"""


def _propose(*texts: str, known: str = "", kept: str = "", common: str = "") -> Proposal:
    return propose_terms(
        [(text.encode(), FileFormat.TEXT) for text in texts],
        None,
        known=parse_denylist(known.encode(), "denylist.txt") if known else None,
        common=parse_denylist(common.encode(), "common/denylist.txt") if common else None,
        allowlist=parse_allowlist(kept.encode(), "allowlist.txt"),
    )


def _by_term(proposal: Proposal) -> dict[str, Candidate]:
    return {form: item for item in proposal.candidates for form in item.forms}


@pytest.mark.req("FR-84")
def test_each_family_is_found_with_its_spellings() -> None:
    proposal = _propose(SYNOPSIS)
    found = _by_term(proposal)
    families = {
        "Orvance Pharma SAS": "SPONSOR",
        "Castelvert Clinical Research": "CRO",
        "ORV-1234-301": "STUDY",
        "PELICAN": "STUDY",
        "NCT09999999": "STUDY",
        "ORV-1234": "PRODUCT",
        "orvatinib": "PRODUCT",
        "Clinique du Lac": "SITE",
        "Anne Tessier": "INVESTIGATOR",
    }
    assert {term: found[term].category for term in families} == families
    assert all(found[term].ticked for term in families)
    assert found["Castelvert"] is found["Castelvert Clinical Research"]
    assert found["Orvance Pharma"] is found["Orvance Pharma SAS"]
    # In capitals, without a word that says what it is: shown, not ticked.
    assert (found["HERON"].category, found["HERON"].ticked) == ("TERM", False)
    assert (proposal.participant_pattern, proposal.participant_example) == (
        "77-NN-NNN",
        "77-01-001",
    )
    pelican = found["PELICAN"]
    assert pelican.occurrences == 2 and pelican.shown == "PELICAN"


@pytest.mark.req("FR-84")
@pytest.mark.req("FR-89")
@pytest.mark.parametrize(
    ("first", "second", "pattern"),
    [
        ("01-003-0045", "01-004-0007", "01-NNN-NNNN"),
        ("01-0034-005", "01-0041-007", "01-NNNN-NNN"),
        ("0301-14-001", "0301-02-007", "0301-NN-NNN"),
    ],
)
def test_a_participant_number_that_starts_with_a_zero(
    first: str, second: str, pattern: str
) -> None:
    proposal = _propose(f"Participant {first} was seen.\nParticipant {second} was not.\n")
    assert (proposal.participant_pattern, proposal.participant_example) == (pattern, first)


@pytest.mark.req("FR-84")
@pytest.mark.req("FR-89")
def test_a_telephone_number_is_not_a_participant_number() -> None:
    proposal = _propose("Reception 030-231-2573.\nPharmacy 030-231-2574.\n")
    assert proposal.participant_pattern is None


@pytest.mark.req("FR-84")
def test_a_surname_alone_is_not_a_spelling() -> None:
    text = "Investigator: Dr Anne Tessier\nTessier decides.\nInvestigator: Dr Tessier\n"
    (line,) = [c for c in _propose(text).candidates if c.category == "INVESTIGATOR"]
    assert line.term == "Anne Tessier"
    assert "Tessier" not in line.forms and "Dr Tessier" in line.forms


@pytest.mark.req("FR-84")
def test_several_documents_are_read_together() -> None:
    sites = "Site: Centre hospitalier de Valmorte\nInvestigator: Dr Paul Maubrun\n"
    found = _by_term(_propose(SYNOPSIS, sites))
    assert {"ORV-1234", "Centre hospitalier de Valmorte", "Paul Maubrun"} <= set(found)


@pytest.mark.req("FR-84")
@pytest.mark.req("FR-86")
def test_the_terms_of_the_study_are_not_proposed_again() -> None:
    known = (
        "Castelvert Clinical Research ; CRO ; {CRO}\n"
        "ORV-1234 ; PRODUCT ; {PRODUCT}\n"
        "PELICAN ; STUDY ; {STUDY}\n"
    )
    proposal = _propose(SYNOPSIS, known=known, kept="HERON\n")
    found = _by_term(proposal)
    assert not {"ORV-1234", "PELICAN", "Castelvert Clinical Research"} & set(found)
    assert found["Castelvert"].known == "Castelvert Clinical Research"
    assert found["ORV-1234-301"].known == ""


@pytest.mark.req("FR-84")
def test_nothing_is_proposed_for_a_plain_text() -> None:
    proposal = _propose("The dose is given in the morning, with water.\n")
    assert proposal == Proposal((), ("en",))


@pytest.mark.req("FR-77")
@pytest.mark.req("FR-84")
def test_a_country_is_never_proposed() -> None:
    text = "Sponsor: France\nSite: Germany\nSite: Clinique du Lac, Vauban, Spain\n"
    assert [item.term for item in _propose(text).candidates] == ["Clinique du Lac"]


@pytest.mark.req("FR-84")
@pytest.mark.req("FR-83")
def test_a_person_never_joins_the_line_of_a_hospital() -> None:
    proposal = _propose("Site: CHU de Rennes Dr Paul Martin\nCHU de Rennes Adverse Montclair\n")
    sites = {i.term: i.ticked for i in proposal.candidates if i.category == "SITE"}
    assert sites["CHU de Rennes"]
    assert not any("Martin" in form for i in proposal.candidates if i.category == "SITE"
                   for form in i.forms)  # fmt: skip
    assert not any(ticked for term, ticked in sites.items() if "Montclair" in term)


@pytest.mark.req("FR-84")
@pytest.mark.parametrize("known", ["", "ORV-1234 ; PRODUCT ; {PRODUCT}\n"])
def test_a_term_of_the_common_list_is_not_proposed_again(known: str) -> None:
    common = "Castelvert Clinical Research ; CRO ; {CRO}\n"
    found = _by_term(_propose(SYNOPSIS, known=known, common=common))
    assert "Castelvert Clinical Research" not in found
    # Its other spelling would stay in clear text: it becomes a term of the study.
    assert (found["Castelvert"].known, found["Castelvert"].ticked) == ("", True)
