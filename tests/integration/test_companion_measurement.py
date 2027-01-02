# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Detection on the companion documents, with the lists of each study (TR-11, VMP 7.1)."""

import pytest

from secretum.detect.presidio import PresidioNer
from tests.support.companions import PATTERNS, companion_cases, measure_companions, totals
from tests.support.measure import IDENTIFIER_CATEGORIES
from tests.support.new_study import Result

NAMES_AND_DATES = frozenset(("PERSON", "LOCATION", "ADDRESS", "DATE"))


@pytest.fixture(scope="module", params=sorted(PATTERNS))
def measured(request: pytest.FixtureRequest) -> dict[str, Result]:
    return measure_companions(request.param, PresidioNer())


@pytest.mark.req("TR-11")
@pytest.mark.req("FR-01")
@pytest.mark.req("FR-02")
def test_companion_documents_meet_the_criteria(measured: dict[str, Result]) -> None:
    tallies = totals(measured)
    others = NAMES_AND_DATES | IDENTIFIER_CATEGORIES  # the rest comes from the lists
    complete = [name for name in tallies if name in IDENTIFIER_CATEGORIES or name not in others]
    assert (
        complete and {name: tallies[name].missed for name in complete if tallies[name].missed} == {}
    )
    names = [tally for name, tally in tallies.items() if name in NAMES_AND_DATES]
    assert sum(t.found for t in names) >= 0.90 * sum(t.expected for t in names)


@pytest.mark.req("TR-11")
@pytest.mark.req("FR-40")
def test_no_false_value_of_a_companion_document_is_replaced_without_a_decision(
    measured: dict[str, Result],
) -> None:
    assert [item.value for result in measured.values() for item in result.false_automatic] == []


@pytest.mark.req("TR-11")
def test_every_companion_document_is_measured() -> None:
    assert sum(len(companion_cases(study)) for study in PATTERNS) == 29
