# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Codes, mapping table and runs (FR-20, FR-21, FR-22, FR-25, FR-49, FR-62, SR-01)."""

import hashlib
import json
import os
import random
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import pytest

from secretum import runs
from secretum.codes import code_category, is_valid_code
from secretum.config import DataRootLayout
from secretum.detect.lists import combine, parse_denylist
from secretum.detect.matching import Detection, detect_denylist
from secretum.detect.normalise import normalise_term
from secretum.environment import EnvironmentRefused, ensure_private_dir
from secretum.replace.engine import CODE_LIKE, contains_code_like, replace_text
from secretum.replace.mapping import (
    CodeBook,
    CodeSpaceExhausted,
    MappingError,
    clean_value,
    load_mapping,
    save_mapping,
)
from secretum.runs import (
    RunInfo,
    RunInfoError,
    create_run,
    output_name,
    read_run_info,
    write_run_info,
)
from tests.support.study99 import FIXTURE_ROOT
from tests.support.study99 import code_is_valid as oracle_code_is_valid

DENYLIST, _, _ = combine(
    [parse_denylist((FIXTURE_ROOT / "lists/denylist.txt").read_bytes(), "STUDY-99/denylist.txt")],
    [],
)


def spans(text: str, *items: tuple[str, str]) -> list[Detection]:
    """Detections for the first occurrence of each (value, category) after the previous."""
    found: list[Detection] = []
    position = 0
    for value, category in items:
        start = text.index(value, position)
        found.append(Detection(start, start + len(value), category, "pattern:test"))
        position = start + len(value)
    return found


@pytest.mark.req("FR-21")
@pytest.mark.parametrize(
    "code",
    ["{SPONSOR}", "{SITE_01}", "{INVESTIGATOR_99}", "{PATIENT_0012}", "{DATE_9999}", "{TERM}",
     "{SITE_1}", "{SITE_001}", "{PERSON_12}", "{PERSON_00001}", "{DATE_0000}", "{Site_01}",
     "{ SITE_01 }", "{CENTRE_04}", "SITE_01}", "{SITE_01", "{SITE-01}"],
)  # fmt: skip
def test_code_syntax_agrees_with_the_independent_oracle(code: str) -> None:
    assert is_valid_code(code) == oracle_code_is_valid(code)
    assert (code_category(code) is not None) == is_valid_code(code)


@pytest.mark.req("FR-21")
def test_v11_categories_are_not_codes_in_v10() -> None:
    assert not is_valid_code("{AGE_0001}")


@pytest.mark.req("FR-20")
def test_same_value_same_code_and_distinct_values_distinct_codes() -> None:
    book = CodeBook(DENYLIST)
    a = book.code_for("Rémi Castaing", "PERSON")
    b = book.code_for("REMI  CASTAING", "PERSON")
    c = book.code_for("Hélène Vidal", "PERSON")
    assert a == b == "{PERSON_0001}"
    assert c == "{PERSON_0002}"
    table = book.table("2027-01-12_R0001", "STUDY-99")
    assert table.codes == {"{PERSON_0001}": "Rémi Castaing", "{PERSON_0002}": "Hélène Vidal"}


@pytest.mark.req("FR-20")
@pytest.mark.req("FR-17")
def test_denylist_values_keep_their_list_code() -> None:
    book = CodeBook(DENYLIST)
    assert book.code_for("Laboratoires Velmorance", "SPONSOR") == "{SPONSOR}"
    assert book.code_for("Pr Petit", "PERSON") == "{INVESTIGATOR_03}"
    # New values numbered after the list's own numbers.
    assert book.code_for("Clinique du Lac", "SITE") == "{SITE_07}"
    assert book.code_for("VLM-3001", "PRODUCT") == "{PRODUCT_0003}"
    assert book.code_for("Autre Pharma", "SPONSOR") == "{SPONSOR_0001}"
    table = book.table("r", "s")
    assert table.codes["{SPONSOR}"] == "Velmorance Pharma"
    assert table.codes["{INVESTIGATOR_03}"] == "Jean-Baptiste Petit"
    assert table.categories["{INVESTIGATOR_03}"] == "INVESTIGATOR"


@pytest.mark.req("FR-21")
def test_code_space_exhausted() -> None:
    book = CodeBook(DENYLIST)
    for number in range(7, 100):
        assert book.code_for(f"Site {number}", "SITE") == f"{{SITE_{number:02d}}}"
    with pytest.raises(CodeSpaceExhausted):
        book.code_for("Site 100", "SITE")


@pytest.mark.req("FR-20")
def test_replace_text() -> None:
    text = "Le Dr Rémi Castaing (Toulouse) a vu le Dr Rémi Castaing à Albi."
    detections = spans(
        text,
        ("Rémi Castaing", "PERSON"),
        ("Toulouse", "LOCATION"),
        ("Rémi Castaing", "PERSON"),
        ("Albi", "LOCATION"),
    )
    book = CodeBook(DENYLIST)
    result = replace_text(text, detections, book)
    assert result == (
        "Le Dr {PERSON_0001} ({LOCATION_0001}) a vu le Dr {PERSON_0001} à {LOCATION_0002}."
    )


@pytest.mark.req("FR-20")
def test_replace_text_with_denylist_detections() -> None:
    text = "Étude VLM-2817-202 (PERSEE) de Velmorance, produit VLM 2817."
    result = replace_text(text, detect_denylist(text, DENYLIST), CodeBook(DENYLIST))
    assert result == "Étude {STUDY_0001} ({STUDY_0002}) de {SPONSOR}, produit {PRODUCT_0001}."


@pytest.mark.req("FR-20")
def test_overlapping_detections_are_refused() -> None:
    text = "Rémi Castaing"
    with pytest.raises(ValueError, match="overlapping"):
        replace_text(
            text,
            [Detection(0, 13, "PERSON", "p"), Detection(5, 13, "PERSON", "p")],
            CodeBook(DENYLIST),
        )


@pytest.mark.req("FR-25")
@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Voir {SITE_01}.", True),
        ("Template {PATIENT_12345}", True),
        ("{SPONSOR}", True),
        ("{UNKNOWNCAT_7}", True),
        ('JSON {"a": 1}', False),
        ("{site_01}", False),
        ("Aucun code ici", False),
    ],
)
def test_source_with_code_like_strings(text: str, found: bool) -> None:
    assert contains_code_like(text) is found


@pytest.mark.req("FR-25")
def test_study99_sources_hold_no_code_like_string() -> None:
    texts = [p for p in (FIXTURE_ROOT / "source").iterdir() if p.suffix in (".txt", ".md")]
    assert len(texts) == 2
    for path in texts:
        assert not CODE_LIKE.search(path.read_text(encoding="utf-8"))
    for name, encoding in (("utf8", "utf-8-sig"), ("cp1252", "cp1252")):
        listing = FIXTURE_ROOT / "source" / f"subject-listing-{name}.csv"
        assert not CODE_LIKE.search(listing.read_bytes().decode(encoding))
    assert CODE_LIKE.search((FIXTURE_ROOT / "source/restore/neutralised.md").read_text("utf-8"))


@pytest.mark.req("FR-49")
def test_replay_gives_the_same_codes_and_text() -> None:
    text = (FIXTURE_ROOT / "source" / "ae-narrative.txt").read_text(encoding="utf-8")
    extra = spans(text, ("Toulouse", "LOCATION"), ("Rémi Castaing", "PERSON"))
    results = []
    for _ in range(3):
        book = CodeBook(DENYLIST)
        detections = sorted(detect_denylist(text, DENYLIST) + extra, key=lambda d: d.start)
        results.append((replace_text(text, detections, book), book.table("r", "s")))
    assert results[0] == results[1] == results[2]


@pytest.mark.req("FR-22")
@pytest.mark.req("SR-01")
def test_mapping_table_round_trip(tmp_path: Path) -> None:
    book = CodeBook(DENYLIST)
    book.code_for("Velmorance", "SPONSOR")
    book.code_for("Rémi Castaing", "PERSON")
    table = book.table("2027-01-12_R0001", "STUDY-99")
    path = tmp_path / "mapping.json"
    digest = save_mapping(table, path)
    assert digest == hashlib.sha256(path.read_bytes()).hexdigest()
    assert path.stat().st_mode & 0o777 == 0o600
    document = json.loads(path.read_text(encoding="utf-8"))
    assert document["codes"]["{PERSON_0001}"] == {"value": "Rémi Castaing", "category": "PERSON"}
    assert load_mapping(path, digest) == table


@pytest.mark.req("SR-01")
def test_altered_mapping_table_is_refused(tmp_path: Path) -> None:
    book = CodeBook(DENYLIST)
    book.code_for("Velmorance", "SPONSOR")
    path = tmp_path / "mapping.json"
    digest = save_mapping(book.table("r", "s"), path)
    path.write_text(path.read_text(encoding="utf-8").replace("Velmorance", "Autre"), "utf-8")
    with pytest.raises(MappingError) as error:
        load_mapping(path, digest)
    assert "Velmorance" not in str(error.value) and "Autre" not in str(error.value)
    with pytest.raises(MappingError, match="missing"):
        load_mapping(tmp_path / "absent.json", digest)


def _write_table(path: Path, codes: object, run_id: object = "r") -> str:
    data = json.dumps(
        {"format": "secretum-mapping/1", "run_id": run_id, "study": "s", "codes": codes}
    ).encode()
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


@pytest.mark.req("SR-01")
@pytest.mark.parametrize(
    ("codes", "run_id"),
    [
        ({"{SITE_01}": {"value": "Clinique des Tilleuls", "category": None}}, "r"),
        ({"{SITE_01}": {"value": "Clinique des Tilleuls", "category": 3}}, "r"),
        ({"{SITE_01}": {"value": "Clinique des Tilleuls", "category": ["SITE"]}}, "r"),
        ({"{SITE_01}": {"value": "Clinique des Tilleuls", "category": "PERSON"}}, "r"),
        ({"{SITE_01}": {"value": "Clinique des Tilleuls", "category": "LIEU"}}, "r"),
        ({"{SITE_01}": {"value": "Clinique des Tilleuls", "category": "SITE"}}, 12),
    ],
)
def test_mapping_table_with_bad_fields_is_refused(
    tmp_path: Path, codes: object, run_id: object
) -> None:
    path = tmp_path / "mapping.json"
    digest = _write_table(path, codes, run_id)
    with pytest.raises(MappingError, match="malformed") as error:
        load_mapping(path, digest)
    assert "Tilleuls" not in str(error.value)


@pytest.mark.req("FR-22")
def test_run_ids_and_folders(tmp_path: Path) -> None:
    layout = DataRootLayout(tmp_path / "Secretum")
    ensure_private_dir(layout.root, "data root")
    first = create_run(layout, "STUDY-99", date(2027, 1, 12))
    second = create_run(layout, "STUDY-99", date(2027, 1, 12))
    other = create_run(layout, "STUDY-42", date(2027, 1, 13))
    assert [first[0], second[0], other[0]] == [
        "2027-01-12_R0001",
        "2027-01-12_R0002",
        "2027-01-13_R0003",
    ]
    assert first[1] == layout.run("STUDY-99", "2027-01-12_R0001")
    for _, path in (first, second, other):
        assert path.stat().st_mode & 0o777 == 0o700


@pytest.mark.req("FR-22")
def test_run_numbers_are_reserved_once_for_the_data_root(tmp_path: Path) -> None:
    layout = DataRootLayout(tmp_path / "Secretum")
    ensure_private_dir(layout.root, "data root")
    _, path = create_run(layout, "STUDY-99", date(2027, 1, 12))
    # A purge removes the run's files: the number stays taken.
    shutil.rmtree(path)
    assert create_run(layout, "STUDY-99", date(2027, 1, 12))[0] == "2027-01-12_R0002"
    counter = layout.root / runs.COUNTER
    assert counter.read_text() == "0002\n" and counter.stat().st_mode & 0o777 == 0o600
    # Even without the counter, a number in use is not given again.
    counter.unlink()
    assert create_run(layout, "STUDY-42", date(2027, 1, 12))[0] == "2027-01-12_R0003"


@pytest.mark.req("FR-22")
def test_runs_started_together_get_different_numbers(tmp_path: Path) -> None:
    layout = DataRootLayout(tmp_path / "Secretum")
    ensure_private_dir(layout.root, "data root")
    studies = [f"STUDY-{number % 4}" for number in range(40)]
    for study in studies[:4]:
        ensure_private_dir(layout.study(study), "study folder")
        ensure_private_dir(layout.runs(study), "runs folder")
    with ThreadPoolExecutor(8) as pool:
        created = list(pool.map(lambda s: create_run(layout, s, date(2027, 1, 12))[0], studies))
    assert sorted(run_id[-4:] for run_id in created) == [f"{n:04d}" for n in range(1, 41)]


@pytest.mark.req("FR-22")
def test_the_former_markers_are_taken_over_then_removed(tmp_path: Path) -> None:
    layout = DataRootLayout(tmp_path / "Secretum")
    former = layout.root / runs.FORMER_MARKERS
    former.mkdir(parents=True)
    for number in (1, 2, 11):
        (former / f"R{number:04d}").write_text("2026-12-30\n")
    assert create_run(layout, "STUDY-99", date(2027, 1, 12))[0] == "2027-01-12_R0012"
    assert not former.exists()
    assert create_run(layout, "STUDY-99", date(2027, 1, 12))[0] == "2027-01-12_R0013"
    # A file that Secretum did not write is kept, and its folder with it.
    former.mkdir()
    (former / "R0050").touch()
    (former / "notes.txt").touch()
    assert create_run(layout, "STUDY-99", date(2027, 1, 12))[0] == "2027-01-12_R0051"
    assert [p.name for p in former.iterdir()] == ["notes.txt"]


@pytest.mark.req("FR-22")
def test_a_counter_that_is_damaged_full_or_a_link_is_refused(tmp_path: Path) -> None:
    layout = DataRootLayout(tmp_path / "Secretum")
    ensure_private_dir(layout.root, "data root")
    counter = layout.root / runs.COUNTER
    for content, message in (("12", "damaged"), ("9999\n", "start a new data root")):
        counter.write_text(content)
        with pytest.raises(EnvironmentRefused, match=message):
            create_run(layout, "STUDY-99", date(2027, 1, 12))
        assert counter.read_text() == content
    counter.unlink()
    counter.symlink_to(tmp_path / "elsewhere")
    with pytest.raises(EnvironmentRefused, match="cannot be opened"):
        create_run(layout, "STUDY-99", date(2027, 1, 12))
    assert not (tmp_path / "elsewhere").exists()


@pytest.mark.req("FR-23")
@pytest.mark.parametrize(
    ("value", "stored"),
    [
        ("Rémi\nCastaing", "Rémi Castaing"),
        ("Jean-\nBaptiste Petit", "Jean-Baptiste Petit"),
        ("Hô\u00adpital  Saint-Aurèle", "Hôpital Saint-Aurèle"),
        ("Clinique\u200b des\r\nTilleuls", "Clinique des Tilleuls"),
    ],
)
def test_stored_value_is_a_clean_spelling(value: str, stored: str) -> None:
    assert clean_value(value) == stored
    book = CodeBook(combine([], [])[0])
    code = book.code_for(value, "PERSON")
    assert book.table("2027-01-12_R0001", "STUDY-99").codes[code] == stored


@pytest.mark.req("FR-23")
def test_stored_value_keeps_the_normalised_key() -> None:
    """clean_value and normalise_term agree, so a stored value has the same key (FR-06)."""
    alphabet = "aéB-\u2010\u2011\u2013\u2212 \t\n\r\u00a0\u2028\u0085\u00ad\u200b\ufeff'\u2019"
    draw = random.Random(20261216)  # noqa: S311 - reproducible test data
    samples = ["".join(draw.choices(alphabet, k=draw.randint(0, 12))) for _ in range(5000)]
    for value in samples:
        assert normalise_term(clean_value(value)) == normalise_term(value), repr(value)


RUN_INFO: dict[str, object] = {
    "run_id": "2027-01-12_R0001",
    "study": "STUDY-99",
    "source_sha256": "a" * 64,
    "mapping_sha256": "b" * 64,
    "list_versions": {"STUDY-99/denylist.txt": "c" * 64},
    "secretum_version": "0.0.1",
}


@pytest.mark.req("FR-22")
@pytest.mark.req("SR-01")
def test_run_info_holds_hashes_and_no_value(tmp_path: Path) -> None:
    info = RunInfo(
        run_id="2027-01-12_R0001",
        study="STUDY-99",
        source_sha256="a" * 64,
        mapping_sha256="b" * 64,
        list_versions={"STUDY-99/denylist.txt": "c" * 64},
    )
    write_run_info(tmp_path, info)
    assert read_run_info(tmp_path) == info
    assert (tmp_path / "run.json").stat().st_mode & 0o777 == 0o600


@pytest.mark.req("FR-22")
@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"\xff\xfe",
        b"[]",
        b'{"run_id": "2027-01-12_R0001"}',
        json.dumps({**RUN_INFO, "study": None}).encode(),
        json.dumps({**RUN_INFO, "list_versions": {"a": 1}}).encode(),
        json.dumps({**RUN_INFO, "run_id": "Clinique des Tilleuls"}).encode(),
        json.dumps({**RUN_INFO, "extra": "Clinique des Tilleuls"}).encode(),
    ],
)
def test_malformed_run_info_is_refused(tmp_path: Path, content: bytes) -> None:
    (tmp_path / "run.json").write_bytes(content)
    with pytest.raises(RunInfoError, match="malformed") as error:
        read_run_info(tmp_path)
    assert "Tilleuls" not in str(error.value)
    with pytest.raises(RunInfoError, match="missing"):
        read_run_info(tmp_path / "absent")


@pytest.mark.req("FR-22")
def test_run_info_is_written_whole_or_not_at_all(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    info = RunInfo(**RUN_INFO)
    write_run_info(tmp_path, info)
    before = (tmp_path / "run.json").read_bytes()

    def broken_replace(*args: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", broken_replace)
    with pytest.raises(OSError, match="disk full"):
        write_run_info(tmp_path, RunInfo(**{**RUN_INFO, "study": "STUDY-42"}))
    assert (tmp_path / "run.json").read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ["run.json"]


@pytest.mark.req("FR-22")
def test_output_name_carries_the_run_id() -> None:
    assert (
        output_name("{STUDY_0001}-protocol.docx", "2027-01-12_R0001")
        == "{STUDY_0001}-protocol.2027-01-12_R0001.docx"
    )
    with pytest.raises(ValueError):
        output_name("folder/file.docx", "2027-01-12_R0001")


def test_folder_flush_is_skipped_outside_posix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from secretum import storage

    def refuse(*args: object) -> int:
        raise PermissionError("a folder cannot be opened here")

    monkeypatch.setattr(storage.os, "open", refuse)
    monkeypatch.setattr(storage.os, "name", "nt")
    storage.sync_dir(tmp_path)  # no error: nothing to flush outside POSIX
