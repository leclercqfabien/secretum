# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Acceptance: lists (FR-10, FR-11, FR-16), Word content that stops a run (FR-52) and
the light-mode installation (FR-04)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path

import pytest

from tests.acceptance.host import FINDINGS, FIXTURES, OK, STUDY, Host, needs_emulated_person
from tests.acceptance.oracle import read_review
from tests.acceptance.test_check_command import _write_docx

NARRATIVE = FIXTURES / "source" / "ae-narrative.txt"
DENYLIST = (FIXTURES / "lists" / "denylist.txt").read_text("utf-8")


def _with_denylist(host: Host, extra: str) -> None:
    (host.study_dir() / "denylist.txt").write_text(DENYLIST + extra, "utf-8")


@pytest.mark.req("FR-16")
@pytest.mark.req("SR-04")
@pytest.mark.parametrize(
    "line",
    [
        "Clinique du Lac ; SITE\n",  # no code
        "Clinique du Lac ; CLINIC ; {CLINIC_01}\n",  # unknown category
        "Clinique du Lac ; SITE ; {SITE_7}\n",  # code against FR-21
        "Clinique du Lac ; SITE ; {PERSON_0007}\n",  # code of another category
        "Clinique du Lac ; PERSON ; {SITE_01}\n",  # one code, two categories
        "Clinique des Tilleuls ; SITE ; {SITE_07}\n",  # one term, two codes
        "Clinique du Lac ; SITE ; {SITE_07} ; CC Val-Fleuri\n",  # variant with two codes
    ],
)
def test_invalid_denylist_is_refused_without_quoting_the_term(host: Host, line: str) -> None:
    _with_denylist(host, line)
    source = host.add_source(NARRATIVE)
    for command in (("neutralise", "--study", STUDY), ("check", "--study", STUDY)):
        result = host.run(*command, source)
        assert result.status not in (OK, FINDINGS), f"{command[0]} refuses the list"
        assert "Lac" not in result.output and "Tilleuls" not in result.output
    assert host.run_ids() == set()


def _run_with_term_in_both_lists(host: Host) -> tuple[str, str]:
    with (host.study_dir() / "allowlist.txt").open("a", encoding="utf-8") as handle:
        handle.write("tirvoplatide\n")
    source = host.add_source(NARRATIVE)
    first = host.run("neutralise", "--study", STUDY, source)
    assert first.status == OK, "a term in both lists is accepted"
    (run_id,) = host.run_ids()
    second = host.second_step(run_id)
    assert second.status == OK, second.output
    report = (host.run_dir(run_id) / "report.md").read_text("utf-8")
    return run_id, first.output + second.output + report


@needs_emulated_person
@pytest.mark.req("FR-05")
@pytest.mark.req("FR-16")
def test_term_in_both_lists_is_replaced(host: Host) -> None:
    run_id, _ = _run_with_term_in_both_lists(host)
    exported = host.outputs_of(run_id)[0].read_text("utf-8")
    assert "tirvoplatide" not in exported, "the denylist wins"


@needs_emulated_person
@pytest.mark.xfail(strict=True, reason="issue #42: the conflict is reported nowhere")
@pytest.mark.req("FR-05")
@pytest.mark.req("FR-16")
def test_term_in_both_lists_is_reported_as_a_warning(host: Host) -> None:
    _, shown = _run_with_term_in_both_lists(host)
    assert "warning" in shown.lower(), "the conflict is reported (terminal and run report)"
    assert "tirvoplatide" not in shown, "without the term itself"


@pytest.mark.req("FR-10")
@pytest.mark.req("FR-06")
def test_variants_comments_and_blank_lines_are_read(host: Host) -> None:
    _with_denylist(
        host, "\n# a comment line\nRémi Castaing ; PERSON ; {PERSON_0042} ; Dr R. Castaing\n"
    )
    run_id = host.first_step(host.add_source(NARRATIVE))
    rows = read_review(host.run_dir(run_id) / "review.xlsx")
    assert any(
        r["Proposed code"] == "{PERSON_0042}" and "denylist" in str(r["Methods"]) for r in rows
    )


@pytest.mark.req("FR-11")
def test_each_list_version_is_kept_dated_attributed_and_recorded_by_the_run(host: Host) -> None:
    run_id = host.first_step(host.add_source(NARRATIVE))
    history = host.study_dir() / "history"
    denylist = host.study_dir() / "denylist.txt"
    digest = hashlib.sha256(denylist.read_bytes()).hexdigest()
    kept = [p for p in history.iterdir() if p.name.startswith("denylist")]
    assert any(p.read_bytes() == denylist.read_bytes() for p in kept)
    changes = (history / "changes.tsv").read_text("utf-8")
    assert digest[:12] in changes
    assert json.dumps(digest) in (host.run_dir(run_id) / "run.json").read_text("utf-8")
    _with_denylist(host, "Clinique du Lac ; SITE ; {SITE_07}\n")
    host.first_step(host.add_source(NARRATIVE, "again.txt"))
    assert any(p.read_bytes() == DENYLIST.encode("utf-8") for p in history.iterdir()), (
        "the previous version is kept"
    )
    assert len((history / "changes.tsv").read_text("utf-8").splitlines()) > len(
        changes.splitlines()
    )


@pytest.mark.req("FR-52")
@pytest.mark.req("SR-11")
def test_word_file_with_an_embedded_object_stops_the_run(host: Host) -> None:
    source = host.sources / "with-object.docx"
    _write_docx(source, body="Compte rendu.", custom_property="Note")
    with zipfile.ZipFile(source, "a") as package:
        package.writestr("word/embeddings/oleObject1.bin", b"\xd0\xcf\x11\xe0" + b"\0" * 60)
    _add_embedding(source)
    result = host.run("neutralise", "--study", STUDY, source)
    assert result.status not in (OK, FINDINGS)
    assert "embedded" in result.output.lower() or "object" in result.output.lower()
    assert list(host.outputs.iterdir()) == []


@pytest.mark.req("FR-04")
def test_light_mode_installs_no_pytorch_eds_pseudo_or_hugging_face() -> None:
    for module in ("torch", "eds_pseudo", "edsnlp", "transformers", "huggingface_hub"):
        assert importlib.util.find_spec(module) is None, f"{module} is installed"


def _add_embedding(path: Path) -> None:
    """Declare the embedded object in the package, as Word does."""
    with zipfile.ZipFile(path) as package:
        parts = {name: package.read(name) for name in package.namelist()}
    types = parts["[Content_Types].xml"].decode("utf-8")
    parts["[Content_Types].xml"] = types.replace(
        "</Types>",
        '<Default Extension="bin" '
        'ContentType="application/vnd.openxmlformats-officedocument.oleObject"/></Types>',
    ).encode("utf-8")
    parts["word/_rels/document.xml.rels"] = (
        b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        b'<Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/'
        b'2006/relationships/oleObject" Target="embeddings/oleObject1.bin"/></Relationships>'
    )
    document = parts["word/document.xml"].decode("utf-8")
    parts["word/document.xml"] = document.replace(
        "</w:body>",
        '<w:p><w:r><w:object><o:OLEObject xmlns:o="urn:schemas-microsoft-com:office:office" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'ProgID="Excel.Sheet.12" r:id="rId9"/></w:object></w:r></w:p></w:body>',
    ).encode("utf-8")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as package:
        for name, data in parts.items():
            package.writestr(name, data)
