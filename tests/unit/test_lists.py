# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""List format (FR-10) and validation (FR-16)."""

import pytest

from secretum.detect.lists import ListError, combine, parse_allowlist, parse_denylist
from tests.support.study99 import FIXTURE_ROOT

DENYLIST = FIXTURE_ROOT / "lists" / "denylist.txt"
ALLOWLIST = FIXTURE_ROOT / "lists" / "allowlist.txt"
COMMON_ALLOWLIST = FIXTURE_ROOT / "lists" / "common-allowlist.txt"


@pytest.mark.req("FR-10")
def test_study99_lists_are_valid() -> None:
    denylist = parse_denylist(DENYLIST.read_bytes(), "STUDY-99/denylist.txt")
    allowlist = parse_allowlist(ALLOWLIST.read_bytes(), "STUDY-99/allowlist.txt")
    common = parse_allowlist(COMMON_ALLOWLIST.read_bytes(), "common/allowlist.txt")
    combined, allowed, warnings = combine([denylist], [common, allowlist])
    assert len(combined.entries) == 22
    assert "NYHA" in allowed.terms
    assert warnings == []
    sponsor = combined.entries[0]
    assert (sponsor.term, sponsor.category, sponsor.code) == (
        "Velmorance Pharma", "SPONSOR", "{SPONSOR}",
    )  # fmt: skip
    assert sponsor.variants == ("Velmorance Pharma SAS", "Laboratoires Velmorance", "Velmorance")


@pytest.mark.req("FR-10")
def test_format_details() -> None:
    data = (
        "﻿# comment\n"
        "\n"
        "  Acme Bio ; SPONSOR ; {SPONSOR}  \r\n"
        "   # indented comment\n"
        "AB-12 ; PRODUCT ; {PRODUCT_0001} ; AB12 | AB 12\n"
    ).encode()
    denylist = parse_denylist(data, "d")
    assert [(e.term, e.line) for e in denylist.entries] == [("Acme Bio", 3), ("AB-12", 5)]
    assert denylist.entries[1].variants == ("AB12", "AB 12")
    assert len(denylist.versions["d"]) == 64


@pytest.mark.req("FR-16")
@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("Acme Bio ; SPONSOR", "expected"),
        ("Acme ; SPONSOR ; {SPONSOR} ; a ; b", "expected"),
        (" ; SPONSOR ; {SPONSOR}", "empty term"),
        ("Acme ; SPONSOR ; {SPONSOR} ; a | ", "empty variant"),
        ("Acme ; SPONSORS ; {SPONSOR}", "unknown category"),
        ("Acme ; AGE ; {AGE_0001}", "unknown category"),
        ("Acme ; SPONSOR ; SPONSOR", "FR-21"),
        ("Acme ; SITE ; {SITE_1}", "FR-21"),
        ("Acme ; SITE ; {SITE_0001}", "FR-21"),
        ("Acme ; PERSON ; {PERSON_01}", "FR-21"),
        ("Acme ; SPONSOR ; {sponsor}", "FR-21"),
        ("Acme ; SPONSOR ; {PRODUCT_0001}", "differs"),
    ],
)
def test_syntax_errors_refuse_the_list(line: str, reason: str) -> None:
    with pytest.raises(ListError) as error:
        parse_denylist(f"# header\n{line}\n".encode(), "STUDY-99/denylist.txt")
    message = str(error.value)
    assert reason in message
    assert "line 2" in message
    assert "Acme" not in message, "a list error never quotes a term (SR-04)"


@pytest.mark.req("FR-16")
def test_invalid_utf8_is_refused() -> None:
    with pytest.raises(ListError, match="UTF-8"):
        parse_denylist("Hôpital ; SITE ; {SITE_01}\n".encode("cp1252"), "d")


@pytest.mark.req("FR-16")
def test_one_term_with_two_codes_is_refused() -> None:
    common = parse_denylist(b"Acme ; SPONSOR ; {SPONSOR}\n", "common/denylist.txt")
    study = parse_denylist("ACMÉ ; SPONSOR ; {SPONSOR_0002}\n".encode(), "S/denylist.txt")
    with pytest.raises(ListError) as error:
        combine([common, study], [])
    assert "another code" in str(error.value)
    assert "common/denylist.txt, line 1" in str(error.value)


@pytest.mark.req("FR-16")
def test_variant_with_another_code_is_refused() -> None:
    data = b"Acme ; SPONSOR ; {SPONSOR} ; AB\nAB ; PRODUCT ; {PRODUCT_0001}\n"
    with pytest.raises(ListError, match="another code"):
        combine([parse_denylist(data, "d")], [])


@pytest.mark.req("FR-16")
def test_one_code_on_several_lines_is_refused() -> None:
    # Decision of 16/12/2026: a code names one value; variants go on the same line.
    data = b"Acme ; SPONSOR ; {SPONSOR}\nAcme Holding ; SPONSOR ; {SPONSOR}\n"
    with pytest.raises(ListError, match=r"code already used on another line \(d, line 1\)"):
        combine([parse_denylist(data, "d")], [])
    common = parse_denylist(b"Acme ; SPONSOR ; {SPONSOR}\n", "common/denylist.txt")
    study = parse_denylist(b"Acme Holding ; SPONSOR ; {SPONSOR}\n", "S/denylist.txt")
    with pytest.raises(ListError, match=r"common/denylist\.txt, line 1"):
        combine([common, study], [])
    variants = b"Acme ; SPONSOR ; {SPONSOR} ; Acme Holding\n"
    combined, _, _ = combine([parse_denylist(variants, "d")], [])
    assert len(combined.entries) == 1


@pytest.mark.req("FR-16")
@pytest.mark.req("FR-05")
def test_term_in_both_lists_is_a_warning() -> None:
    denylist = parse_denylist(b"Belle-Rive ; SITE ; {SITE_05}\n", "S/denylist.txt")
    allowlist = parse_allowlist(b"belle rive\nBELLE-RIVE\n", "S/allowlist.txt")
    _, _, warnings = combine([denylist], [allowlist])
    assert len(warnings) == 1
    assert "denylist wins" in str(warnings[0])
    assert "Belle" not in str(warnings[0])


@pytest.mark.req("FR-10")
def test_allowlist_line_holds_the_term_only() -> None:
    with pytest.raises(ListError, match="term only"):
        parse_allowlist(b"NYHA ; TERM ; {TERM_0001}\n", "a")


@pytest.mark.req("FR-16")
def test_one_line_in_both_denylists_is_refused_with_a_clear_message() -> None:
    common = parse_denylist(b"Acme ; SPONSOR ; {SPONSOR}\n", "common/denylist.txt")
    study = parse_denylist(b"ACME ; SPONSOR ; {SPONSOR}\n", "S/denylist.txt")
    with pytest.raises(ListError) as error:
        combine([common, study], [])
    message = str(error.value)
    assert "in the common and the study denylists" in message
    assert "keep the line in one of them only" in message
    assert "Acme" not in message and "ACME" not in message
