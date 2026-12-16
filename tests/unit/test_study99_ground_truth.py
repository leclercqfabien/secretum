# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""STUDY-99 ground truth reader and consistency of the test set (TR-10)."""

import json
from pathlib import Path

import pytest

from tests.support.study99 import (
    FIXTURE_ROOT,
    GroundTruthError,
    all_entities,
    code_is_valid,
    load_all,
    load_ground_truth,
    load_restore_expectation,
    normalise_term,
    read_denylist,
    source_files,
)

DENYLIST = read_denylist(FIXTURE_ROOT / "lists" / "denylist.txt")


@pytest.mark.req("TR-10")
def test_every_source_file_has_a_ground_truth() -> None:
    truths = load_all()
    assert sorted(truths) == source_files()
    for truth in truths.values():
        assert truth.source.is_file()
        assert truth.entities


@pytest.mark.req("TR-10")
def test_denylist_entities_match_the_denylist() -> None:
    by_code = {line.code: line for line in DENYLIST}
    for truth, entity in all_entities(load_all().values()):
        if entity.method != "denylist":
            continue
        assert entity.expected_code in by_code, (truth.file, entity.expected_code)
        line = by_code[entity.expected_code]
        assert line.category == entity.category
        forms = {normalise_term(form) for form in line.forms}
        assert normalise_term(entity.value) in forms, (truth.file, entity.part)


@pytest.mark.req("TR-10")
def test_denylist_codes_are_unique() -> None:
    codes = [line.code for line in DENYLIST]
    assert len(codes) == len(set(codes))


@pytest.mark.req("TR-10")
def test_release_filter() -> None:
    truth = load_all()["ae-narrative.txt"]
    v10 = truth.entities_for("v1.0")
    v11 = truth.entities_for("v1.1")
    assert all(entity.release == "v1.0" for entity in v10)
    assert {e.category for e in v11} - {e.category for e in v10} == {"AGE"}
    assert len(v11) == len(truth.entities)


@pytest.mark.req("TR-10")
def test_restore_expectation_is_consistent() -> None:
    expectation = load_restore_expectation()
    mapping = json.loads((FIXTURE_ROOT / "source/restore/mapping.json").read_text("utf-8"))
    assert set(expectation.restored) <= set(mapping)
    assert {a.kind for a in expectation.anomalies} == {"altered", "unknown", "missing"}
    for anomaly in expectation.anomalies:
        if anomaly.likely_code is not None:
            assert code_is_valid(anomaly.likely_code)
        if anomaly.kind == "missing":
            assert anomaly.code in mapping
        if anomaly.kind == "unknown":
            assert anomaly.found not in mapping


@pytest.mark.req("TR-10")
@pytest.mark.parametrize(
    ("code", "valid"),
    [
        ("{SPONSOR}", True),
        ("{SITE_01}", True),
        ("{INVESTIGATOR_03}", True),
        ("{PATIENT_0012}", True),
        ("{SITE_2}", False),
        ("{SITE_0002}", False),
        ("{PATIENT_12}", False),
        ("{Site_01}", False),
        ("{CENTRE_04}", False),
        ("{ SITE_03 }", False),
        ("INVESTIGATOR_01}", False),
        ("{DATE_0000}", False),
    ],
)
def test_code_syntax(code: str, valid: bool) -> None:
    assert code_is_valid(code) is valid


def _write(tmp_path: Path, name: str, data: object) -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _valid() -> dict[str, object]:
    return {
        "file": "x.txt",
        "study": "STUDY-99",
        "fictitious": True,
        "entities": [
            {
                "part": "text",
                "category": "SPONSOR",
                "value": "Velmorance",
                "occurrences": 1,
                "method": "denylist",
                "expected_code": "{SPONSOR}",
                "release": "v1.0",
            }
        ],
        "must_keep": [{"part": "text", "value": "NYHA", "occurrences": 1}],
        "notes": [],
    }


@pytest.mark.req("TR-10")
def test_reader_accepts_a_valid_file(tmp_path: Path) -> None:
    truth = load_ground_truth(_write(tmp_path, "x.txt.json", _valid()))
    assert truth.entities[0].expected_code == "{SPONSOR}"
    assert truth.must_keep[0].value == "NYHA"


def _entity_change(**change: object) -> dict[str, object]:
    data = _valid()
    entities = data["entities"]
    assert isinstance(entities, list)
    entities[0] = {**entities[0], **change}
    return data


@pytest.mark.req("TR-10")
@pytest.mark.parametrize(
    "data",
    [
        {**_valid(), "fictitious": False},
        {**_valid(), "study": "VLM-2817-202"},
        {**_valid(), "extra": 1},
        {**_valid(), "file": "y.txt"},
        _entity_change(category="NAME"),
        _entity_change(part="appendix"),
        _entity_change(method="guess"),
        _entity_change(release="v2.0"),
        _entity_change(occurrences=0),
        _entity_change(occurrences=True),
        _entity_change(expected_code="{SITE_01}"),
        _entity_change(expected_code=None),
        _entity_change(method="detection"),
        _entity_change(category="AGE", method="detection", expected_code=None),
        _entity_change(unexpected="x"),
    ],
    ids=[
        "not-fictitious", "other-study", "unknown-key", "file-name-mismatch", "category",
        "part", "method", "release", "zero-occurrences", "bool-occurrences",
        "code-of-other-category", "denylist-without-code", "detection-with-code",
        "age-in-v1.0", "unknown-entity-key",
    ],
)  # fmt: skip
def test_reader_rejects_malformed_files(data: object, tmp_path: Path) -> None:
    with pytest.raises(GroundTruthError):
        load_ground_truth(_write(tmp_path, "x.txt.json", data))
