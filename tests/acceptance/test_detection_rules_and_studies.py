# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Acceptance: detection rules of the 0.1 beta and the creation of a study.

Written from the SRS (FR-74, FR-76 to FR-80, FR-82, FR-83, FR-89, TR-07), the user
guide (detection, new study, command line) and ``secretum --help`` only. Each case
writes a short fictitious text (STUDY-99 data or invented names) and reads the review
file of the first step, as a person does.
"""

from __future__ import annotations

import re
import stat

import pytest

from tests.acceptance.host import OK, REPO, STUDY, Host, needs_emulated_person
from tests.acceptance.oracle import read_review


def _first_step(host: Host, text: str, name: str = "visit-report.txt") -> tuple[str, list]:
    """Run the first step on ``text``; return the output and the review rows."""
    source = host.sources / name
    source.write_text(text, encoding="utf-8")
    before = host.run_ids()
    result = host.run("neutralise", "--json", "--study", STUDY, source)
    assert result.status == OK, result.output
    (run_id,) = host.run_ids() - before
    return result.output, read_review(host.run_dir(run_id) / "review.xlsx")


def _values(rows: list, category: str | None = None) -> set[str]:
    return {str(r["Value"]) for r in rows if category is None or r["Category"] == category}


def _row(rows: list, value: str) -> dict:
    matches = [r for r in rows if str(r["Value"]) == value]
    assert len(matches) == 1, f"one review row for a value of {len(value)} characters"
    return matches[0]


# French towns and hospitals (FR-82) ----------------------------------------------------

PLACES = """Compte rendu de visite de suivi

Le patient a été vu au centre de Rennes. Une seconde visite a eu lieu à RENNES puis à La Rochelle.
Le site de Tours a été ouvert. Les tours de garde sont organisés.
Le patient a été adressé au CHU de Rennes pour un bilan.
"""


@pytest.mark.req("FR-82")
@pytest.mark.req("FR-40")
def test_french_towns_and_hospitals_come_from_the_closed_list(host: Host) -> None:
    host.install_study()
    _, rows = _first_step(host, PLACES)
    for town in ("Rennes", "La Rochelle"):
        row = _row(rows, town)
        assert row["Category"] == "LOCATION"
        assert str(row["Methods"]).startswith("list:"), "found by the list, not the model"
        assert not row["Needs decision"], "a town of the list is replaced without a decision"
    tours = _row(rows, "Tours")
    assert tours["Needs decision"], "a town with another usual meaning needs a decision"
    assert "tours" not in _values(rows), "a word in lower case is not a town"
    hospital = _row(rows, "CHU de Rennes")
    assert hospital["Category"] == "SITE"
    assert not hospital["Needs decision"]


@pytest.mark.req("FR-82")
@pytest.mark.req("FR-83")
def test_words_after_a_hospital_of_the_list_are_proposed_apart(host: Host) -> None:
    """FR-83: "CHU de Rennes" is replaced without a decision and the words that follow
    it are proposed apart ("CHU de Rennes" and "Montclair")."""
    host.install_study()
    _, rows = _first_step(host, "Compte rendu\n\nPatient adressé au CHU de Rennes Montclair.\n")
    hospital = _row(rows, "CHU de Rennes")
    assert hospital["Category"] == "SITE" and not hospital["Needs decision"]
    assert _row(rows, "Montclair")["Needs decision"], "the words beside it need a decision"
    assert not any("Rennes" in v and v != "CHU de Rennes" for v in _values(rows))


@pytest.mark.req("FR-82")
def test_the_french_lists_can_be_turned_off_for_a_study(host: Host) -> None:
    host.install_study()
    (host.study_dir() / "study.toml").write_text(
        'participant_pattern = "202-NN-NNN"\nsites_in_france = false\n', encoding="utf-8"
    )
    _, rows = _first_step(host, PLACES)
    listed = [r["Category"] for r in rows if str(r["Methods"]).startswith("list:")]
    assert not listed, "sites_in_france = false: no town or hospital of the list"


# Countries (FR-77) ---------------------------------------------------------------------

COUNTRIES = """Synopsis

L'étude est conduite en France, en Belgique et au Royaume-Uni, puis aux États-Unis.
Le centre coordinateur est à Lyon, France.
"""


@pytest.mark.req("FR-77")
def test_country_names_stay_in_clear_text(host: Host) -> None:
    host.install_study()
    _, rows = _first_step(host, COUNTRIES)
    countries = {"France", "Belgique", "Royaume-Uni", "États-Unis"}
    assert not any(v in countries for v in _values(rows)), "a country alone is not proposed"
    assert "Lyon" in _values(rows, "LOCATION")
    assert not any("France" in v for v in _values(rows)), "the country after a comma is left out"


# Values beside a label (FR-83) ---------------------------------------------------------

LABELS = """Synopsis

Promoteur : Castelrive Clinical Research
CRO : Norvane Recherche SAS
Investigateur coordonnateur : Dr Hélène Vasseur
Sponsor protocol identifier : CR-2027-14
Prestataire : N/A
Centre investigateur : Clinique Belvédère Madame Durand
"""


@pytest.mark.req("FR-83")
@pytest.mark.req("FR-40")
def test_values_beside_a_label_are_proposed_and_need_a_decision(host: Host) -> None:
    host.install_study()
    _, rows = _first_step(host, LABELS)
    by_label = [r for r in rows if "rule:" in str(r["Methods"])]
    categories = {str(r["Category"]) for r in by_label}
    assert {"SPONSOR", "CRO", "PERSON"} <= categories, "sponsor, CRO and investigator"
    assert all(r["Needs decision"] for r in by_label), "these proposals need a decision"
    sponsors = _values(rows, "SPONSOR")
    assert any("Castelrive" in v for v in sponsors)
    assert not any("CR-2027-14" in v for v in sponsors), "a label of unlisted words is not one"
    assert not any("N/A" in str(r["Value"]) for r in by_label), "a missing-value marker"
    sites = _values(rows, "SITE")
    assert any(v.startswith("Clinique Belvédère") for v in sites)
    assert not any("Madame" in v or "Durand" in v for v in sites), "no person in a site code"


# Foreign telephone numbers and postcodes (FR-89) ----------------------------------------

FOREIGN = """Site contacts

London site: telephone 020 7946 0018, postcode SW1A 1AA.
Berlin site: Tel. 030 12345678, postal code 10115.
Brussels site: phone 02 123 45 67, postal code 1000.
Aarhus site: Phone 32 12 34 56.
Aarhus University Hospital
8210 Aarhus, Denmark
Antwerp site: Kaaiweg 57, 2018 Antwerpen.
Amsterdam site: 1012 AB Amsterdam.
Enrolment period: 01/2027-12/2027. Heparin 5000 IU was given once.
"""


@pytest.mark.req("FR-89")
def test_foreign_telephone_numbers_and_postcodes_are_detected(host: Host) -> None:
    host.install_study()
    _, rows = _first_step(host, FOREIGN)
    phones = _values(rows, "PHONE")
    postcodes = _values(rows, "POSTCODE")
    for phone in ("020 7946 0018", "030 12345678", "02 123 45 67", "32 12 34 56"):
        assert phone in phones, f"telephone number of {len(phone)} characters"
    # A range of months is never a telephone number; a dose is not a postcode.
    assert not {v for v in phones if "2027" in v}
    assert not {v for v in _values(rows) if v.startswith("5000")}
    # Found without a decision: the British form, digits after a label, digits that
    # start an address before a town that a country follows.
    for postcode in ("SW1A 1AA", "10115", "1000", "8210"):
        assert postcode in postcodes, f"postcode of {len(postcode)} characters"
        assert not _row(rows, postcode)["Needs decision"], f"{len(postcode)} characters"
    # Proposed with a decision: digits with only a street before them, the Dutch
    # form alone before a town.
    for postcode in ("2018", "1012 AB"):
        assert postcode in postcodes, f"postcode of {len(postcode)} characters"
        assert _row(rows, postcode)["Needs decision"], f"{len(postcode)} characters"


# Study settings and folders (FR-78, FR-80) ---------------------------------------------

NARRATIVE = "Compte rendu\n\nLe patient 202-01-001 a été vu le 3 mars 2027.\n"


@pytest.mark.req("FR-80")
@pytest.mark.req("FR-67")
def test_a_study_without_participant_pattern_gives_a_warning(host: Host) -> None:
    (host.study_dir() / "study.toml").unlink()  # the study has no participant pattern
    output, _ = _first_step(host, NARRATIVE)
    assert "participant" in output.lower(), "the first step says that numbers are not found"


@pytest.mark.req("FR-80")
def test_a_refused_study_setting_is_explained_with_the_expected_form(host: Host) -> None:
    host.install_study()
    (host.study_dir() / "study.toml").write_text(
        'participant_pattern = "two digits"\n', encoding="utf-8"
    )
    source = host.sources / "visit-report.txt"
    source.write_text(NARRATIVE, encoding="utf-8")
    result = host.run("neutralise", "--study", STUDY, source)
    assert result.status not in (OK, 1)
    assert "study.toml" in result.output
    assert "N for each digit" in result.output, "the expected form is given"
    assert "two digits" not in result.output


@pytest.mark.req("FR-78")
@pytest.mark.req("SR-04")
def test_a_document_in_icloud_drive_is_neutralised_with_a_warning(host: Host) -> None:
    host.install_study()
    icloud = host.home / "Library" / "Mobile Documents" / "com~apple~CloudDocs" / "Velmorance"
    icloud.mkdir(parents=True)
    source = icloud / "monitoring-visit-0427.txt"
    source.write_text(NARRATIVE, encoding="utf-8")
    result = host.run("neutralise", "--json", "--study", STUDY, source)
    assert result.status == OK, "the run is not stopped"
    assert "icloud" in result.output.lower(), "a warning says that the folder is synchronised"
    assert "monitoring-visit-0427" not in result.output and "Velmorance" not in result.output


@pytest.mark.req("FR-78")
def test_a_document_of_the_outputs_folder_is_refused(host: Host) -> None:
    host.install_study()
    source = host.outputs / "visit-report.txt"
    source.write_text(NARRATIVE, encoding="utf-8")
    result = host.run("neutralise", "--study", STUDY, source)
    assert result.status not in (OK, 1)
    assert host.run_ids() == set()


# Terminal layout (FR-76) ----------------------------------------------------------------

DASHES = re.compile(r"^-{10,}\s*$", re.MULTILINE)


@needs_emulated_person
@pytest.mark.req("FR-76")
def test_messages_are_laid_out_at_a_terminal_and_plain_otherwise(host: Host) -> None:
    host.install_study()
    source = host.sources / "visit-report.txt"
    source.write_text(NARRATIVE, encoding="utf-8")
    plain = host.run("neutralise", "--study", STUDY, source)
    assert plain.status == OK
    assert not DASHES.search(plain.output), "no layout when the output is not a terminal"
    (run_id,) = host.run_ids()
    laid_out = host.second_step(run_id)
    assert laid_out.status == OK
    assert DASHES.search(laid_out.output), "titles between lines of dashes at a terminal"
    assert "export" in laid_out.output.lower().split("-" * 10)[-1], "the result comes last"


# Creation of a study at the terminal (FR-79) --------------------------------------------

ANSWERS = [
    "STUDY-97",  # name of the study folder
    "301-NN-NNN",  # participant numbers
    "Castelrive Clinical Research | Castelrive",  # sponsor
    "N/A",  # product: "none" is asked again...
    "",  # ...and left empty
    "CR-2027-14 | ALBATROS",  # study number and acronym
    "Clinique Belvédère ; Hôpital Saint-Amour",  # sites
    "Hélène Vasseur | Dr Vasseur",  # investigators
]


def _new_study(host: Host, answers: list[str]) -> object:
    host.install_study()  # data folder and common lists
    return host.run_at_terminal("new-study", typed="".join(a + "\n" for a in answers))


@needs_emulated_person
@pytest.mark.req("FR-79")
@pytest.mark.req("SR-02")
def test_new_study_creates_a_private_folder_with_the_typed_terms(host: Host) -> None:
    result = _new_study(host, ANSWERS)
    assert result.status == OK, result.output
    folder = host.data / "STUDY-97"
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    denylist = (folder / "denylist.txt").read_text("utf-8")
    assert "{SPONSOR}" in denylist and "Castelrive" in denylist
    assert "{STUDY}" in denylist and "ALBATROS" in denylist
    assert "{SITE_01}" in denylist and "{SITE_02}" in denylist
    assert "{INVESTIGATOR_01}" in denylist and "Dr Vasseur" in denylist
    assert "N/A" not in denylist and "{PRODUCT" not in denylist, "'none' is never a term"
    assert (folder / "allowlist.txt").read_text("utf-8").strip("\n") == "" or all(
        line.startswith("#") for line in (folder / "allowlist.txt").read_text("utf-8").splitlines()
    ), "the allowlist is empty"
    assert "301-NN-NNN" in (folder / "study.toml").read_text("utf-8")
    assert (folder / "history").is_dir()


@needs_emulated_person
@pytest.mark.req("FR-79")
def test_new_study_never_changes_an_existing_folder(host: Host) -> None:
    host.install_study()
    folder = host.study_dir()
    before = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    result = host.run_at_terminal("new-study", typed=f"{STUDY}\n" * 3)  # asked 3 times at most
    assert result.status != OK
    assert sorted(p.name for p in host.data.iterdir()) == ["STUDY-99", "common", "logs"]
    assert {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()} == before


@pytest.mark.req("FR-79")
@pytest.mark.req("SR-07")
def test_new_study_is_refused_without_a_terminal(host: Host) -> None:
    host.install_study()
    result = host.run("new-study")
    assert result.status not in (OK, 1)
    assert not (host.data / "STUDY-97").exists()


# Source headers (TR-07) -----------------------------------------------------------------


@pytest.mark.req("TR-07")
def test_every_source_file_starts_with_the_licence_header() -> None:
    header = "# SPDX-License-Identifier: EUPL-1.2\n# Copyright (c) Fabien Leclercq\n"
    files = sorted((REPO / "src").rglob("*.py"))
    assert files
    missing = [p.name for p in files if not p.read_text("utf-8").startswith(header)]
    assert not missing, f"{len(missing)} source files without the header"
