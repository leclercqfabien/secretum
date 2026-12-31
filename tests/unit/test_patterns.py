# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Pattern detectors (FR-01, FR-02, FR-07, FR-67, FR-68, FR-69)."""

import pytest

from secretum.detect.lists import Allowlist, Denylist
from secretum.detect.patterns import (
    detect_addresses,
    detect_dates,
    detect_emails,
    detect_ids,
    detect_initials_cell,
    detect_initials_near,
    detect_nir,
    detect_participants,
    detect_patterns,
    detect_phones,
    detect_possible_rpps,
    detect_postcodes,
    iban_is_valid,
    luhn_is_valid,
    nir_is_valid,
    participant_regex,
)
from secretum.detect.pipeline import Detector


def values(detections: list, text: str) -> list[str]:  # type: ignore[type-arg]
    return [text[d.start : d.end] for d in detections]


@pytest.mark.req("FR-02")
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("le 12/01/2027.", "12/01/2027"),
        ("le 12.04.2027", "12.04.2027"),
        ("le 12-01-27", "12-01-27"),
        ("né le 1946-10-15", "1946-10-15"),
        ("le 12 janvier 2027", "12 janvier 2027"),
        ("le 1er février 2027", "1er février 2027"),
        ("le 18 Mars 2027", "18 Mars 2027"),
        ("le vendredi 9 avril 2027", "vendredi 9 avril 2027"),
        ("du 3 au 9 avril 2027", "3 au 9 avril 2027"),
        ("douze janvier deux mille vingt-sept", "douze janvier deux mille vingt-sept"),
        ("mercredi seize juin deux mille vingt-sept", "mercredi seize juin deux mille vingt-sept"),
        ("fin prévue en mars 2028.", "mars 2028"),
        ("visite 02/2027", "02/2027"),
        ("on January 12, 2027", "January 12, 2027"),
        ("on Friday, April 16, 2027", "Friday, April 16, 2027"),
        ("on 12 January 2027", "12 January 2027"),
        ("in March 2028", "March 2028"),
        ("le 12 sept. 2027", "12 sept. 2027"),
        ("on 04/16/2027", "04/16/2027"),
        ("on JANUARY 12, 2027", "JANUARY 12, 2027"),
        ("visit 12-JAN-2027", "12-JAN-2027"),
        ("visit 12JAN2027", "12JAN2027"),
        ("visit 12 JAN 2027", "12 JAN 2027"),
        ("visite 05-févr-2027", "05-févr-2027"),
        ("le 2027/01/12", "2027/01/12"),
        ("12 rue du 8 Mai 1945", "8 Mai 1945"),
    ],
)
def test_dates(text: str, expected: str) -> None:
    assert values(detect_dates(text), text) == [expected]


@pytest.mark.req("FR-02")
@pytest.mark.parametrize(
    ("first", "joint", "last"),
    [
        ("12/01/2027", "-", "15/01/2027"),
        ("12.01.2027", "-", "15.01.2027"),
        ("12-01-2027", "-", "15-01-2027"),
        ("12/01/27", "-", "15/01/27"),
        ("2027-01-12", "/", "2027-01-15"),
        ("2027-01-12", "-", "2027-01-15"),
        ("12/01/2027", "-", "03/2027"),
        ("01/2027", "-", "15/03/2027"),
        ("01/2027", " - ", "12/2027"),
        ("01/2027", " -", "12/2027"),
        ("12/01/2027", " -", "15/01/2027"),
        ("12/01/2027", "- ", "15/01/2027"),
    ],
)
def test_two_dates_joined(first: str, joint: str, last: str) -> None:
    text = f"from {first}{joint}{last}."
    found = sorted(detect_dates(text), key=lambda d: d.start)
    assert values(found, text) == [first, last]


@pytest.mark.req("FR-02")
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("12/01/2027-15/01/2027-18/01/2027", ["12/01/2027", "15/01/2027", "18/01/2027"]),
        ("202-01-001-12/01/2027", ["12/01/2027"]),
        ("202-03-014-2027-01-12", ["2027-01-12"]),
        ("12/01/2027-202-01-001", ["12/01/2027"]),
        ("99/99/2027-15/01/2027", ["15/01/2027"]),
        # A shortened date goes with the complete one.
        ("12/01-15/01/2027", ["12/01-15/01/2027"]),
        ("12/01 - 15/01/2027", ["12/01 - 15/01/2027"]),
        ("12-15/01/2027", ["12-15/01/2027"]),
        ("12.01.-15.01.2027", ["12.01.-15.01.2027"]),
        ("12/01/2027-15/01", ["12/01/2027-15/01"]),
    ],
)
def test_a_date_joined_to_another_date_or_number(text: str, expected: list[str]) -> None:
    kept = Detector(Denylist(()), Allowlist(())).detect(f"stay {text}, then").detections
    assert [f"stay {text}, then"[d.start : d.end] for d in kept if d.category == "DATE"] == expected


@pytest.mark.req("FR-02")
@pytest.mark.parametrize(
    "text",
    [
        "version 1.2.3",
        "32/01/2027",
        "13/13/2027",
        "tel 06.39.98.20.11",
        "réf 06.12.04.20",
        "le 3 mai.",
        "planète mars",
        "you may 2027",
        "ratio 3/2027x",
        "between 01/2027-12/2027",  # a range of months stays in clear text (FR-02)
        "2027-511862-40-00",
        "CIV-27-03-048211",
        "version 1.2.3-4",
        "ratio 1/2-3/4",
        "2027-13-45/2027-01-32",
    ],
)
def test_not_dates(text: str) -> None:
    assert detect_dates(text) == []


@pytest.mark.req("FR-01")
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("écrire à e.strasser@velmorance.example.", "e.strasser@velmorance.example"),
        ("<o.delahaye-kervran@belle-rive.example>", "o.delahaye-kervran@belle-rive.example"),
        ("dpo@velmorance.example", "dpo@velmorance.example"),
    ],
)
def test_emails(text: str, expected: str) -> None:
    assert values(detect_emails(text), text) == [expected]


@pytest.mark.req("FR-01")
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("tél. 01 99 00 41 27", "01 99 00 41 27"),
        ("tél. 05.36.49.12.77", "05.36.49.12.77"),
        ("tél. 0639987014", "0639987014"),
        ("(+33 5 36 49 21 08)", "+33 5 36 49 21 08"),
        ("+33 (0)5 36 49 21 08", "+33 (0)5 36 49 21 08"),
        ("0033 6 39 98 55 03", "0033 6 39 98 55 03"),
        ("Geneva +41 22 123 45 67.", "+41 22 123 45 67"),
        ("Genève 0041 22 123 45 67.", "0041 22 123 45 67"),
        ("London 0044 20 7946 0958", "0044 20 7946 0958"),
    ],
)
def test_phones(text: str, expected: str) -> None:
    assert values(detect_phones(text), text) == [expected]


@pytest.mark.req("FR-01")
@pytest.mark.parametrize("text", ["3 200 pg/ml", "n° 12 34 56", "00 12 34", "+33"])
def test_not_phones(text: str) -> None:
    assert detect_phones(text) == []


@pytest.mark.req("FR-01")
def test_nir_with_key() -> None:
    assert nir_is_valid("2 52 07 44 999 123 36")
    assert not nir_is_valid("2 52 07 44 999 123 37")
    text = "NIR : 2 52 07 44 999 123 36 ; faux : 2 52 07 44 999 123 37"
    assert values(detect_nir(text), text) == ["2 52 07 44 999 123 36"]
    corsica = "1 85 05 2A 004 012"
    body = int("1850519004012") - 1_000_000
    assert nir_is_valid(f"{corsica} {97 - body % 97:02d}")


@pytest.mark.req("FR-68")
@pytest.mark.parametrize(
    ("text", "expected", "method"),
    [
        ("SIRET 834 567 890 00019", "834 567 890 00019", "pattern:siret"),
        ("SIRET 91234567800029", "91234567800029", "pattern:siret"),
        ("SIREN 732 829 320", "732 829 320", "pattern:siren"),
        ("RPPS 10999876542", "10999876542", "pattern:rpps"),
        ("IBAN FR12 9999 9000 0101 2345 6789 000", "FR12 9999 9000 0101 2345 6789 000",
         "pattern:iban"),
        ("IBAN FR1299999000010123456789000", "FR1299999000010123456789000", "pattern:iban"),
    ],
)  # fmt: skip
def test_identifiers_with_keys(text: str, expected: str, method: str) -> None:
    found = detect_ids(text)
    assert {(text[d.start : d.end], d.method) for d in found} == {(expected, method)}
    assert all(d.category == "ID" for d in found)


@pytest.mark.req("FR-68")
@pytest.mark.parametrize(
    "text",
    ["SIRET 834 567 890 00018", "SIREN 732 829 321", "IBAN FR12 9999 9000 0101 2345 6789 001",
     "10999876543"],
)  # fmt: skip
def test_identifiers_with_wrong_keys(text: str) -> None:
    assert detect_ids(text) == []


@pytest.mark.req("FR-68")
def test_key_algorithms() -> None:
    assert luhn_is_valid("79927398713")
    assert not luhn_is_valid("79927398710")
    assert iban_is_valid("GB82 WEST 1234 5698 7654 32")
    assert not iban_is_valid("GB82 WEST 1234 5698 7654 33")


@pytest.mark.req("FR-01")
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("3 impasse des Glycines, 31500 Toulouse", ["31500"]),
        ("CP : 44300", ["44300"]),
        ("code postal 92130", ["92130"]),
        ("dose de 12500 mg", []),
        ("31500 patients", []),
    ],
)
def test_postcodes(text: str, expected: list[str]) -> None:
    assert values(detect_postcodes(text), text) == expected


@pytest.mark.req("FR-01")
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("au 3 impasse des Glycines, 31500", "3 impasse des Glycines"),
        ("12 rue du Moulin-Rouet", "12 rue du Moulin-Rouet"),
        ("25 cours du Médoc, Bordeaux", "25 cours du Médoc"),
        ("7 allée des Charmes", "7 allée des Charmes"),
        ("14 bis avenue Jean Jaurès", "14 bis avenue Jean Jaurès"),
    ],
)
def test_addresses(text: str, expected: str) -> None:
    assert values(detect_addresses(text), text) == [expected]


@pytest.mark.req("FR-67")
def test_participant_numbers() -> None:
    pattern = participant_regex("202-NN-NNN")
    text = "Participants 202-03-001, 202-01-007 ; pas 202-03-0011 ni 1202-03-001 ni 203-03-001."
    found = detect_participants(text, pattern)
    assert values(found, text) == ["202-03-001", "202-01-007"]
    assert {d.category for d in found} == {"PATIENT"}


@pytest.mark.req("FR-67")
@pytest.mark.parametrize("pattern", ["", "X" * 65])
def test_invalid_participant_pattern(pattern: str) -> None:
    with pytest.raises(ValueError):
        participant_regex(pattern)


@pytest.mark.req("FR-69")
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Participant 202-03-001 (M.L.) inclus", ["M.L."]),
        ("Participant 202-03-001, initiales HF.", ["HF"]),
        ("JR - 202-04-002", ["JR"]),
        ("202-03-001 inclus. Le patient du centre de Lyon a vu le Dr", []),
        ("202-03-001 : statut final : RANDOMISE", []),
        ("EIG du participant 202-03-001", []),
        ("Participant 202-03-001 (ECG normal)", []),
        ("202-03-001 : RAS", []),
    ],
)
def test_initials_near_a_participant(text: str, expected: list[str]) -> None:
    pattern = participant_regex("202-NN-NNN")
    participants = detect_participants(text, pattern)
    assert values(detect_initials_near(text, participants), text) == expected


@pytest.mark.req("FR-69")
@pytest.mark.parametrize(
    ("cell", "expected"),
    [("HF", ["HF"]), (" M.L. ", ["M.L."]), ("J-R", ["J-R"]), ("ABCD", []), ("Non", [])],
)
def test_initials_in_a_column(cell: str, expected: list[str]) -> None:
    assert values(detect_initials_cell(cell), cell) == expected


@pytest.mark.req("FR-07")
def test_detections_record_category_method_and_position() -> None:
    text = "Contact : e.strasser@velmorance.example, tél. 01 99 00 41 27, le 12/01/2027."
    for detection in detect_patterns(text):
        assert detection.method.startswith("pattern:")
        assert detection.category in {"EMAIL", "PHONE", "DATE"}
        assert 0 <= detection.start < detection.end <= len(text)


@pytest.mark.req("FR-01")
@pytest.mark.req("FR-68")
@pytest.mark.parametrize("space", ["\u00a0", "\u202f"])
def test_identifiers_grouped_with_no_break_spaces(space: str) -> None:
    nir = space.join(["2", "52", "07", "44", "999", "123", "36"])
    assert nir_is_valid(nir.replace(space, ""))
    assert values(detect_nir(f"NIR {nir}"), f"NIR {nir}") == [nir]
    siret = space.join(["834", "567", "890", "00019"])
    if luhn_is_valid(siret.replace(space, "")):
        assert values(detect_ids(f"SIRET {siret}"), f"SIRET {siret}") == [siret]
    iban = space.join(["FR76", "3000", "6000", "0112", "3456", "7890", "189"])
    assert values(detect_ids(f"IBAN {iban}"), f"IBAN {iban}") == [iban]
    assert values(detect_postcodes(f"75011{space}Paris"), f"75011{space}Paris") == ["75011"]


@pytest.mark.req("FR-68")
@pytest.mark.parametrize(
    ("text", "iban"),
    [
        ("IBAN BE68 5390 0754 7034 BIC GEBABEBB", "BE68 5390 0754 7034"),
        ("IBAN ES91 2100 0418 4502 0005 1332 EUR", "ES91 2100 0418 4502 0005 1332"),
    ],
)
def test_iban_followed_by_a_word(text: str, iban: str) -> None:
    assert iban_is_valid(iban)
    assert values(detect_ids(text), text) == [iban]


def _with_luhn_key(body: str) -> str:
    return next(body + str(k) for k in range(10) if luhn_is_valid(body + str(k)))


@pytest.mark.req("FR-68")
@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("RPPS 10003456789", True),
        ("n° RPPS : 10003456789", True),
        ("10003456789 (RPPS)", True),
        ("Dr X, RPPS n° 100 034 567 89", True),
        ("lot 10003456789", False),
        ("RPPS du centre.\n10003456789", False),
        ("RPPS : voir annexe, lot de production numéro 10003456789", False),
    ],
)
def test_rpps_only_with_the_word_rpps_nearby(text: str, found: bool) -> None:
    assert bool(detect_ids(text)) is found


@pytest.mark.req("FR-67")
@pytest.mark.parametrize("text", ["ECG_202-03-001.pdf", "S202-03-001", "visite202-03-001"])
def test_participant_number_next_to_letters(text: str) -> None:
    found = detect_participants(text, participant_regex("202-NN-NNN"))
    assert values(found, text) == ["202-03-001"]


@pytest.mark.req("FR-68")
def test_possible_rpps_is_signalled_not_detected() -> None:
    rpps = _with_luhn_key("1000345678")
    other = _with_luhn_key("3456789012")
    text = f"praticien {rpps}, lot {other}\nRPPS {rpps}"
    assert values(detect_possible_rpps(text), text) == [rpps]
    assert all(d.method == "pattern:rpps-possible" for d in detect_possible_rpps(text))
    assert values(detect_ids(f"praticien {rpps}"), f"praticien {rpps}") == []
