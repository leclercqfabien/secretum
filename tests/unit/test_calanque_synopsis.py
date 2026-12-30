# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""CALANQUE, the English trial synopsis of the "new study" measurement (TR-10, TR-17)."""

import pytest

from secretum.detect.lists import combine, parse_allowlist, parse_denylist
from secretum.detect.pipeline import Detector
from secretum.neutralise import neutralise_docx
from secretum.replace.mapping import CodeBook
from tests.support.measure import count, output_texts
from tests.support.study99 import (
    FIXTURE_ROOT,
    load_ground_truth,
    normalise_term,
    read_denylist,
)
from tests.unit.test_cip_protocol import _body_text, _exclusive_counts

ROOT = FIXTURE_ROOT.parent / "calanque"
SOURCE = ROOT / "source" / "protocol-synopsis-en.docx"
TRUTH = load_ground_truth(ROOT / "expected" / "protocol-synopsis-en.docx.json")


@pytest.mark.req("TR-10")
@pytest.mark.req("TR-17")
def test_calanque_ground_truth_counts_match_the_body() -> None:
    text = _body_text(SOURCE)
    body = [e for e in TRUTH.entities if e.part == "body"]
    counts = _exclusive_counts(text, [e.value for e in body])
    for entity in body:
        assert counts[entity.value] == entity.occurrences, entity.value
    for keep in TRUTH.must_keep:
        assert _exclusive_counts(text, [keep.value])[keep.value] == keep.occurrences, keep.value


@pytest.mark.req("TR-10")
def test_calanque_denylist_entities_match_its_denylist() -> None:
    lines = {line.code: line for line in read_denylist(ROOT / "lists" / "denylist.txt")}
    for entity in TRUTH.entities:
        if entity.method == "denylist":
            line = lines[entity.expected_code or ""]
            assert line.category == entity.category
            assert normalise_term(entity.value) in {normalise_term(f) for f in line.forms}


@pytest.mark.req("FR-21")
@pytest.mark.req("FR-03")
def test_service_providers_have_their_own_codes() -> None:
    denylist, allowlist, _ = combine(
        [parse_denylist((ROOT / "lists/denylist.txt").read_bytes(), "CALANQUE/denylist.txt")],
        [parse_allowlist((ROOT / "lists/allowlist.txt").read_bytes(), "CALANQUE/allowlist.txt")],
    )
    result = neutralise_docx(SOURCE.read_bytes(), Detector(denylist, allowlist), CodeBook(denylist))
    texts = output_texts(SOURCE.name, result.data)
    assert count("{CRO_0001}", texts) and count("{VENDOR_0001}", texts)
    for entity in TRUTH.entities:
        if entity.method == "denylist":
            assert not count(entity.value, texts), entity.value
