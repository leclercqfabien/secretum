# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Detection measurement on a new study, whose lists are empty (TR-17).

``measure.py`` measures STUDY-99 with complete lists, in French. A person who
starts a study has neither: this measurement takes one document per case, without
any term in the lists, and says what the review file would hold:

- **found**: expected occurrences no longer in the output when every proposal is
  accepted, per category (names of the sponsor, product or study have no format:
  without a list, most of them are missed, and the measurement shows it);
- **rows**: rows of the review file; **to decide**: rows that need a decision;
- **false rows**: rows whose value overlaps no expected value, with the number that
  would be replaced without a decision (**automatic false rows**).

Run ``uv run python -m tests.support.new_study`` to print the Markdown report. All
values are fictitious.
"""

import sys
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path

from secretum.check import file_language
from secretum.detect.lists import Allowlist, Denylist, parse_allowlist, parse_denylist
from secretum.detect.normalise import normalise_term
from secretum.detect.pipeline import Detector, NerBackend
from secretum.io.document import document_texts
from secretum.io.formats import identify
from secretum.neutralise import neutralise_name
from secretum.propose.document import propose_terms
from secretum.replace.mapping import CodeBook
from secretum.review import ReviewItem, review_items
from tests.support.measure import Tally, count, fold, neutralise, output_texts, versions
from tests.support.study99 import FIXTURE_ROOT, GroundTruth, load_ground_truth

FIXTURES = FIXTURE_ROOT.parent


@dataclass(frozen=True)
class Case:
    """A document of a fictitious study, read as the first document of a new study."""

    study: str
    file: str
    participant_pattern: str | None = None

    @property
    def source(self) -> Path:
        return FIXTURES / self.study / "source" / self.file

    @property
    def truth(self) -> GroundTruth:
        return load_ground_truth(FIXTURES / self.study / "expected" / f"{self.file}.json")

    def lists(self) -> tuple[Denylist, Allowlist]:
        """The lists of the study, for comparison with empty lists."""
        folder = FIXTURES / self.study / "lists"
        return (
            parse_denylist((folder / "denylist.txt").read_bytes(), "denylist.txt"),
            parse_allowlist((folder / "allowlist.txt").read_bytes(), "allowlist.txt"),
        )


CASES = (
    Case("calanque", "protocol-synopsis-en.docx", "304-NN-NNN"),
    Case("ortolan", "protocol-cip.docx", "301-NN-NNN"),
    Case("study99", "protocol-synopsis.docx", "202-NN-NNN"),
    # Written apart from the rules, which were frozen before its first measurement.
    Case("marjolaine", "protocol-ich-m11.docx", "305-NN-NNN"),
)


@dataclass
class Result:
    language: str
    items: list[ReviewItem]
    categories: dict[str, Tally] = field(default_factory=dict)
    false_rows: list[ReviewItem] = field(default_factory=list)
    misses: list[tuple[str, str, int, int]] = field(default_factory=list)

    @property
    def to_decide(self) -> int:
        return sum(item.to_decide for item in self.items)

    @property
    def false_automatic(self) -> list[ReviewItem]:
        return [item for item in self.false_rows if not item.to_decide]

    def rate(self, categories: Collection[str]) -> float:
        """Share found of the expected occurrences of *categories*."""
        tallies = [t for name, t in self.categories.items() if name in categories]
        expected = sum(t.expected for t in tallies)
        return sum(t.found for t in tallies) / expected if expected else 1.0


def measure_new_study(
    case: Case,
    ner: NerBackend | None,
    *,
    lists: tuple[Denylist, Allowlist] | None = None,
    french_places: bool = True,
) -> Result:
    denylist, allowlist = lists or (Denylist(()), Allowlist(()))
    data = case.source.read_bytes()
    language = file_language(data, identify(case.source))
    detector = Detector(
        denylist,
        allowlist,
        participant_pattern=case.participant_pattern,
        ner=ner,
        french_places=french_places,
    ).for_language(language)
    detector = detector.for_document(document_texts(data, identify(case.source)))
    book = CodeBook(denylist, record=True)
    output = neutralise(case.file, data, detector, book)
    texts = output_texts(neutralise_name(case.file, detector, book), output.data)
    result = Result(language, review_items(book.occurrences))
    truth = case.truth
    expected: dict[tuple[str, str], int] = {}
    for entity in truth.entities_for("v1.0"):
        key = (entity.category, entity.value)
        expected[key] = expected.get(key, 0) + entity.occurrences
    for (category, value), occurrences in sorted(expected.items()):
        left = min(count(value, texts), occurrences)
        tally = result.categories.setdefault(category, Tally())
        tally.expected += occurrences
        tally.missed += left
        if left:
            result.misses.append((category, value, left, occurrences))
    known = [fold(value) for _, value in expected]
    for item in result.items:
        shown = fold(item.value).strip()
        if not any(count(shown, [value]) or count(value, [shown]) for value in known):
            result.false_rows.append(item)
    return result


@dataclass
class Proposed:
    """What the creation of the study proposes from the document (FR-84)."""

    lines: int
    ticked: int
    terms: int
    """Terms of the study denylist that the document holds."""
    missed: list[str]
    other_family: list[str]
    unticked: list[str]


def measure_proposal(case: Case, ner: NerBackend | None) -> Proposed:
    file_format = identify(case.source)
    data = case.source.read_bytes()
    candidates = propose_terms([(data, file_format)], ner).candidates
    text = "\n".join(item.text for item in document_texts(data, file_format))
    forms = {normalise_term(form): item for item in candidates for form in item.forms}
    entries = [e for e in case.lists()[0].entries if count(e.term, [text])]
    found = {e.term: forms.get(normalise_term(e.term)) for e in entries}
    return Proposed(
        len(candidates),
        sum(item.ticked for item in candidates),
        len(entries),
        [term for term, item in found.items() if item is None],
        [e.term for e in entries if (c := found[e.term]) and c.category != e.category],
        [term for term, item in found.items() if item is not None and not item.ticked],
    )


def render_proposals(results: dict[str, Proposed]) -> str:
    lines = [
        "| Document | Lines | Ticked | Terms of the list in the document | Missed"
        " | In another family | Not ticked |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, r in results.items():
        named = (", ".join(terms) or "none" for terms in (r.missed, r.other_family, r.unticked))
        lines.append(f"| {name} | {r.lines} | {r.ticked} | {r.terms} | {' | '.join(named)} |")
    return "\n".join(lines) + "\n"


def render(results: dict[str, Result], environment: dict[str, str]) -> str:
    lines = [
        "| Document | Language | Rows | To decide | False rows | Automatic false rows |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name, r in results.items():
        lines.append(
            f"| {name} | {r.language} | {len(r.items)} | {r.to_decide} | {len(r.false_rows)} "
            f"| {len(r.false_automatic)} |"
        )
    for name, r in results.items():
        lines += ["", f"### {name}", "", "| Category | Expected | Found | Rate |"]
        lines.append("| --- | --- | --- | --- |")
        for category, t in sorted(r.categories.items()):
            lines.append(f"| {category} | {t.expected} | {t.found} | {100 * t.rate:.1f} % |")
        missed = ", ".join(f"{v} ({c}, {n} / {e})" for c, v, n, e in r.misses)
        false = ", ".join(
            f"{i.value} ({i.category}{'' if i.to_decide else ', automatic'})" for i in r.false_rows
        )
        lines += ["", f"Missed: {missed or 'none'}.", "", f"False rows: {false or 'none'}."]
    lines += ["", "### Environment", "", *(f"- {k}: {v}" for k, v in environment.items())]
    return "\n".join(lines) + "\n"


def measure_all(ner: NerBackend | None) -> dict[str, Result]:
    found = {}
    for case in CASES:
        name = f"{case.study}/{case.file}"
        found[f"{name}, empty lists"] = measure_new_study(case, ner)
        found[f"{name}, lists of the study"] = measure_new_study(case, ner, lists=case.lists())
    return found


if __name__ == "__main__":
    from secretum.detect.presidio import PresidioNer

    model = PresidioNer()
    proposals = {f"{c.study}/{c.file}": measure_proposal(c, model) for c in CASES}
    sys.stdout.write(render_proposals(proposals) + "\n")
    sys.stdout.write(render(measure_all(model), versions()))
