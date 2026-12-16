# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""STUDY-99 replay against the VMP acceptance criteria, light mode, before review (TR-11).

The dated reports are in ``docs/validation/test-reports/``; regenerate one with
``uv run python -m tests.support.measure``.
"""

import pytest

from secretum import netguard
from secretum.detect.presidio import PresidioNer
from tests.support.measure import CRITERIA, Measurement, count, fold, group_of, measure, render


@pytest.fixture(scope="module")
def measurement() -> Measurement:
    before = netguard.violation_count()
    result = measure(PresidioNer())
    assert netguard.violation_count() == before
    return result


def test_matching_rules() -> None:
    assert fold("Hô­pital Saint‑Aurèle") == "hopital saint-aurele"
    assert count("Petit", ["petit déjeuner", "Pr Petit", "Petitjean"]) == 2
    assert group_of("SITE", "denylist") == "denylist"
    assert group_of("PATIENT", "detection") == "identifiers"
    assert group_of("PERSON", "detection", "a.docx") == "names-dates"
    assert group_of("PERSON", "detection", "listing.csv") == "names-dates-listings"


@pytest.mark.req("TR-11")
@pytest.mark.req("FR-03")
def test_denylist_terms_all_replaced(measurement: Measurement) -> None:
    assert measurement.groups["denylist"].missed == 0
    assert measurement.passed("denylist")


@pytest.mark.req("TR-11")
@pytest.mark.req("FR-67")
@pytest.mark.req("FR-69")
def test_known_format_identifiers_all_replaced(measurement: Measurement) -> None:
    assert measurement.groups["identifiers"].missed == 0
    assert measurement.passed("identifiers")


@pytest.mark.req("TR-11")
def test_names_and_dates_reach_the_v10_threshold(measurement: Measurement) -> None:
    assert measurement.passed("names-dates"), f"criterion {CRITERIA['names-dates']:.0%}"


@pytest.mark.req("TR-11")
@pytest.mark.req("FR-71")
def test_names_and_dates_in_listings_reach_the_v10_threshold(measurement: Measurement) -> None:
    assert measurement.passed("names-dates-listings")


@pytest.mark.req("FR-17")
@pytest.mark.req("FR-70")
def test_investigators_keep_their_denylist_code(measurement: Measurement) -> None:
    assert measurement.absent_codes == []


def test_report_renders(measurement: Measurement) -> None:
    report = render(measurement, {"Python": "3"})
    assert "| denylist | 200 | 200 | 0 | 100.0 % | 100 % | pass |" in report
