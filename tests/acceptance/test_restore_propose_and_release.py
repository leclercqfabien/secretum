# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Acceptance: restore (FR-23, FR-26, FR-27, SR-01, SR-13), proposals (FR-12, FR-13,
SR-12), agent skills (FR-44), network (SR-08), repository and release (TR-03, TR-06,
SR-09)."""

from __future__ import annotations

import ast
import http.server
import json
import os
import re
import shutil
import stat
import subprocess
import threading
import time
from pathlib import Path
from typing import ClassVar

import pytest

from tests.acceptance.host import (
    FINDINGS,
    FIXTURES,
    OK,
    REAL_MACOS,
    REPO,
    STUDY,
    Host,
    needs_emulated_person,
)
from tests.acceptance.oracle import codes_in, decide, entities, read_review, searchable_texts

RESTORE = FIXTURES / "source" / "restore"
RESTORE_TRUTH = json.loads((FIXTURES / "expected" / "restore-returned.json").read_text("utf-8"))


def _neutralised_synopsis(host: Host) -> str:
    """Neutralise the source of ``restore/neutralised.md`` and return the run ID.

    The source is rebuilt from the fixture's mapping table; the reviewer rejects any
    proposal that is not in it, so that the exported text is the fixture's text and
    the codes of the run are those of the fixture.
    """
    mapping = json.loads((RESTORE / "mapping.json").read_text("utf-8"))
    neutralised = (RESTORE / "neutralised.md").read_text("utf-8")
    text = neutralised
    for code, value in mapping.items():
        text = text.replace(code, value)
    source = host.sources / "synopsis.md"
    source.write_text(text, "utf-8")
    run_id = host.first_step(source)
    review = host.run_dir(run_id) / "review.xlsx"
    extra = {
        str(row["Value"]): "reject"
        for row in read_review(review)
        if row["Proposed code"] not in mapping
    }
    decide(review, extra)
    assert host.second_step(run_id).status == OK
    exported = host.outputs_of(run_id)[0].read_text("utf-8")
    assert exported == neutralised, "precondition: the run gives the fixture's text"
    return run_id


@needs_emulated_person
@pytest.mark.req("FR-17")
@pytest.mark.req("FR-20")
def test_neutralising_the_restore_fixture_gives_its_codes(host: Host) -> None:
    _neutralised_synopsis(host)


@needs_emulated_person
@pytest.mark.req("FR-23")
@pytest.mark.req("FR-26")
@pytest.mark.req("FR-27")
@pytest.mark.req("SR-13")
@pytest.mark.req("SR-04")
def test_restore_puts_values_back_and_reports_altered_unknown_and_missing_codes(
    host: Host,
) -> None:
    run_id = _neutralised_synopsis(host)
    returned = host.sources / "returned.md"
    returned.write_bytes((RESTORE / "returned.md").read_bytes())
    result = host.run_at_terminal("restore", "--run", run_id, returned)
    assert result.status == FINDINGS, "anomalies found: status 1, file written all the same"
    restored = host.sources / "restored" / f"returned.restored-{run_id}.md"
    assert restored.read_text("utf-8") == RESTORE_TRUTH["expected_restored_text"]
    assert stat.S_IMODE(restored.stat().st_mode) == 0o600
    assert not any(run_id in p.name and "restored" in p.name for p in host.outputs.iterdir())
    reports = list(host.run_dir(run_id).glob("restore-*.md"))
    assert len(reports) == 1, "the restore report is written to the run folder"
    report = reports[0].read_text("utf-8")
    assert run_id in report
    for anomaly in RESTORE_TRUTH["anomalies"]:
        shown = anomaly.get("found") or anomaly.get("code")
        assert shown in report, f"{anomaly['kind']} code reported"
        if "likely_code" in anomaly:
            assert anomaly["likely_code"] in report, "the likely code is given"
    for value in json.loads((RESTORE / "mapping.json").read_text("utf-8")).values():
        assert value not in result.output and value not in report, "codes only (FR-27)"


@needs_emulated_person
@pytest.mark.req("FR-26")
@pytest.mark.parametrize("name", ["protocol-synopsis.docx", "site-list.xlsx"])
def test_word_and_excel_files_are_restored(host: Host, name: str) -> None:
    run_id = host.first_step(host.add_source(FIXTURES / "source" / name))
    assert host.second_step(run_id).status == OK
    exported = host.outputs_of(run_id)[0]
    returned = host.add_source(exported, f"returned{exported.suffix}")
    result = host.run_at_terminal("restore", "--run", run_id, returned)
    assert result.status == OK, "a returned file with every code intact restores cleanly"
    restored = host.sources / "restored" / f"returned.restored-{run_id}{exported.suffix}"
    texts = searchable_texts(restored)
    assert codes_in(texts) == set(), "every code is restored"


@needs_emulated_person
@pytest.mark.req("SR-01")
@pytest.mark.req("SR-11")
def test_restore_refuses_a_changed_mapping_table(host: Host) -> None:
    run_id = _neutralised_synopsis(host)
    mapping = host.run_dir(run_id) / "mapping.json"
    mapping.write_bytes(mapping.read_bytes().replace(b"Tilleuls", b"Tilleul"))
    returned = host.sources / "returned.md"
    returned.write_bytes((RESTORE / "returned.md").read_bytes())
    result = host.run_at_terminal("restore", "--run", run_id, returned)
    assert result.status != 5, "refused, not unavailable"
    assert result.status not in (OK, 1), "a mapping table whose hash changed is refused"
    assert not (host.sources / "restored").exists() or not any(
        (host.sources / "restored").iterdir()
    )


# Proposals --------------------------------------------------------------------------


class _FakeOllama(http.server.BaseHTTPRequestHandler):
    """Answers like the documented Ollama HTTP API, with a fixed proposal."""

    answer = json.dumps(
        {"denylist": [{"term": "Hôpital Saint-Aurèle", "category": "SITE"}], "allowlist": ["NYHA"]}
    )
    requests: ClassVar[list[str]] = []

    def _reply(self, payload: dict[str, object]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        self.requests.append(self.path)
        self._reply({"models": [{"name": "gemma4:26b-a4b-agent", "digest": "acceptance0001"}]})

    def do_POST(self) -> None:
        self.requests.append(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        model = json.loads(self.rfile.read(length) or b"{}").get("model", "")
        self._reply(
            {
                "model": model,
                "digest": "acceptance0001",
                "response": self.answer,
                "message": {"role": "assistant", "content": self.answer},
                "done": True,
            }
        )

    def log_message(self, *args: object) -> None:
        return None


@pytest.fixture
def ollama() -> object:
    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 11434), _FakeOllama)
    except OSError:
        pytest.skip("the Ollama port 127.0.0.1:11434 is in use")
    _FakeOllama.requests.clear()  # no request left from another test
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.mark.xfail(strict=True, reason="v1.1 (issue #40): the propose command is not available yet")
@pytest.mark.req("FR-12")
@pytest.mark.req("FR-13")
@pytest.mark.req("SR-12")
@pytest.mark.req("TR-09")
def test_propose_stores_proposals_and_changes_no_list(host: Host, ollama: object) -> None:
    source = host.add_source(FIXTURES / "source" / "protocol-synopsis.docx")
    lists = {p: p.read_bytes() for p in host.study_dir().glob("*list.txt")}
    before = {p for p in host.data.rglob("*") if p.is_file()}
    result = host.run("propose", "--json", "--study", STUDY, source)
    assert result.status == OK, result.output
    assert {p: p.read_bytes() for p in lists} == lists, "proposals are never applied"
    new = {p for p in host.data.rglob("*") if p.is_file()} - before
    proposals = host.study_dir() / "proposals"
    stored = [p for p in new if proposals in p.parents]
    assert stored, "proposals are stored in <STUDY>/proposals/"
    assert all(proposals in p.parents or "logs" in p.parts or "history" in p.parts for p in new)
    raw = "".join(p.read_text("utf-8", "replace") for p in stored)
    assert "Saint-Aurèle" in raw and "gemma4:26b-a4b-agent" in raw and "acceptance0001" in raw, (
        "the raw output, the model name and its digest are kept (FR-13)"
    )
    assert _FakeOllama.requests, "the local model on the loopback address was asked"


# Agent skills -----------------------------------------------------------------------

SKILLS = REPO / "integrations" / "anythingllm" / "agent-skills"


@pytest.mark.xfail(strict=True, reason="v1.1 (issue #41): the agent skills are not written yet")
@pytest.mark.req("FR-44")
@pytest.mark.req("SR-07")
@pytest.mark.parametrize("skill", ["secretum-propose", "secretum-neutralise", "secretum-check"])
def test_agent_skill_calls_only_operations_open_to_an_agent(skill: str) -> None:
    handler = (SKILLS / skill / "handler.js").read_text("utf-8")
    assert "secretum" in handler and "--json" in handler
    for forbidden in ("--run", "--override", "--validate", "restore", "purge"):
        assert forbidden not in handler, f"{skill} gives access to {forbidden}"


# Network ----------------------------------------------------------------------------

LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def _loopback(line: str) -> bool:
    """A witness line (kind, tab, repr of the target) aimed at the loopback address or at
    a local socket file. The host is compared whole: "evil-localhost.com" is outside."""
    kind, _, target = line.partition("\t")
    value = ast.literal_eval(target)
    if isinstance(value, tuple):
        value = value[0]
    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    if kind == "connect" and isinstance(value, str) and value.startswith("/"):
        return True  # AF_UNIX socket file, not the network
    return value in LOOPBACK


@pytest.mark.skipif(REAL_MACOS, reason="the network witness is part of the emulated host")
@needs_emulated_person
@pytest.mark.req("SR-08")
@pytest.mark.parametrize("name", ["patient-information-sheet.docx", "site-list.xlsx"])
def test_neutralise_makes_no_network_connection(host: Host, tmp_path: Path, name: str) -> None:
    witness = tmp_path / "network.log"
    host.extra_env["ACCEPTANCE_NET_LOG"] = str(witness)
    run_id = host.first_step(host.add_source(FIXTURES / "source" / name))
    assert host.second_step(run_id).status == OK
    attempts = witness.read_text("utf-8").splitlines() if witness.exists() else []
    outside = [line for line in attempts if not _loopback(line)]
    assert not outside, f"{len(outside)} connection attempts outside the loopback address"
    assert any(e.category == "EMAIL" for e in entities(name)), "the file holds e-mail addresses"


# Repository and installation ----------------------------------------------------------


@pytest.mark.req("TR-06")
def test_repository_holds_no_list_run_file_or_log_outside_the_fixtures() -> None:
    git = shutil.which("git")
    assert git is not None
    tracked = subprocess.run(
        [git, "ls-files"], cwd=REPO, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    # Closed list of the fictitious studies of the test set (CLAUDE.md, rule 1): one
    # folder per study. A new study is added here by the acceptance session.
    studies = ("study99", "ortolan", "calanque", "marjolaine")
    fixtures = tuple(f"tests/fixtures/{study}/" for study in studies)
    forbidden = re.compile(
        r"(^|/)(denylist\.txt|allowlist\.txt|mapping\.json|date-keys\.json|review\.xlsx|"
        r"override\.txt|state\.json|run\.json|secretum\.log)$|\.log$"
    )
    found = [path for path in tracked if forbidden.search(path) and not path.startswith(fixtures)]
    assert not found, f"run-time files committed: {found}"


@pytest.mark.req("SR-09")
def test_every_locked_package_has_a_hash_and_the_model_is_pinned() -> None:
    lock = (REPO / "uv.lock").read_text("utf-8")
    packages = lock.split("[[package]]")[1:]
    unhashed = [
        p.split("\n")[1] for p in packages if "source = { registry" in p and "hash = " not in p
    ]
    assert not unhashed, f"locked packages without a hash: {len(unhashed)}"
    pyproject = (REPO / "pyproject.toml").read_text("utf-8")
    assert re.search(r"fr_core_news_md-[\d.]+-py3-none-any\.whl#sha256=[0-9a-f]{64}", pyproject)


PERF = pytest.mark.skipif(
    not os.environ.get("ACCEPTANCE_PERF"),
    reason="performance run: set ACCEPTANCE_PERF=1 (long; OQ on the reference workstation)",
)


@PERF
@needs_emulated_person
@pytest.mark.req("TR-03")
@pytest.mark.parametrize(
    ("name", "limit"), [("perf-300-pages.docx", 5 * 60), ("perf-5k-rows.xlsx", 10 * 60)]
)
def test_large_files_are_processed_in_time(
    host: Host, tmp_path: Path, name: str, limit: int
) -> None:
    out = tmp_path / "generated"
    uv = shutil.which("uv")
    assert uv is not None, "the generator runs with uv and python-docx"
    subprocess.run(
        [
            uv,
            "run",
            "--with",
            "python-docx",
            "python",
            str(FIXTURES / "generate.py"),
            str(out),
            "--perf",
        ],
        check=True,
        capture_output=True,
    )
    source = host.add_source(out / "perf" / name)
    start = time.monotonic()
    run_id = host.first_step(source)
    second = host.second_step(run_id)
    elapsed = time.monotonic() - start
    assert second.status in (OK, 1)
    assert elapsed < limit, f"{name}: {elapsed:.0f} s, limit {limit} s"
    # Exported, or kept in the run folder after a failed check (FR-47): never the source.
    folder = host.run_dir(run_id)
    produced = host.outputs_of(run_id) or [
        p for p in folder.iterdir() if p.is_file() and run_id in p.name
    ]
    assert produced, "the transformed file is exported or kept in the run folder"
    assert searchable_texts(produced[0])
