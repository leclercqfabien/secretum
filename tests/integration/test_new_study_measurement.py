# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Detection on a new study, whose lists are empty (TR-17, VMP section 7.1).

The trial of 30/12/2026 (English protocol, almost empty lists) was outside the
measurement on STUDY-99, which is in French and has complete lists.
"""

import pytest

from secretum.detect.presidio import PresidioNer
from tests.support.measure import IDENTIFIER_CATEGORIES
from tests.support.new_study import (
    CASES,
    Case,
    Result,
    measure_new_study,
    measure_proposal,
    render,
    render_proposals,
)

NAMES_AND_DATES = ("PERSON", "INVESTIGATOR", "LOCATION", "DATE")

OUTSIDE_FR_01 = {
    "marjolaine": {"030 23125 736", "07700 900 264", "07700 900 831", "2018", "5004", "8210"}
}
"""National telephone numbers and postcodes of other countries: outside the criterion of
the VMP during the beta (DEV-2026-008, decision of 30/12/2026)."""


@pytest.fixture(scope="module")
def ner() -> PresidioNer:
    return PresidioNer()


@pytest.fixture(scope="module", params=CASES, ids=lambda case: case.study)
def measured(request: pytest.FixtureRequest, ner: PresidioNer) -> tuple[Case, Result]:
    return request.param, measure_new_study(request.param, ner)


@pytest.mark.req("TR-17")
@pytest.mark.req("FR-01")
@pytest.mark.req("FR-04")
def test_names_and_dates_of_a_new_study_reach_the_v10_threshold(
    measured: tuple[Case, Result],
) -> None:
    _, result = measured
    for category in NAMES_AND_DATES:
        assert category in result.categories
    assert result.rate(NAMES_AND_DATES) >= 0.90


@pytest.mark.req("TR-17")
@pytest.mark.req("FR-01")
def test_known_formats_of_a_new_study_are_all_found(measured: tuple[Case, Result]) -> None:
    case, result = measured
    missed = {value for category, value, *_ in result.misses if category in IDENTIFIER_CATEGORIES}
    assert missed == OUTSIDE_FR_01.get(case.study, set())


@pytest.mark.req("TR-17")
@pytest.mark.req("FR-40")
def test_no_false_name_or_place_is_replaced_without_a_decision(
    measured: tuple[Case, Result],
) -> None:
    _, result = measured
    names = {"PERSON", "LOCATION", "SITE"}
    assert [i.value for i in result.false_automatic if i.category in names] == []


@pytest.mark.req("TR-17")
def test_the_measurement_is_rendered(measured: tuple[Case, Result]) -> None:
    case, result = measured
    report = render({case.study: result}, {"Python": "3"})
    assert f"| {case.study} | {result.language} | {len(result.items)} |" in report


@pytest.mark.req("FR-84")
@pytest.mark.req("TR-17")
@pytest.mark.parametrize("case", CASES, ids=lambda case: case.study)
def test_the_terms_of_the_study_are_proposed(case: Case, ner: PresidioNer) -> None:
    result = measure_proposal(case, ner)
    # First measurement of MARJOLAINE, rules frozen before (report of 30/12/2026).
    known = {"marjolaine": ["Quillmere Clinical Research", "Hartsmoor Logistics", "Osbert May"]}
    assert result.missed == known.get(case.study, []), render_proposals({case.study: result})
    # A list that a person can read: not much longer than the terms to find.
    assert result.lines <= 3 * result.terms, render_proposals({case.study: result})
