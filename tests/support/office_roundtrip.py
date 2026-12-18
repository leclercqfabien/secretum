# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Round trip of the STUDY-99 Word and Excel files through neutralise and restore (FR-26).

Every ``.docx`` and ``.xlsx`` source of STUDY-99 is neutralised in light mode
(denylist, patterns, Presidio with the French spaCy model), every proposal kept,
then restored with the run's mapping table. The table counts, per file, the codes
of the mapping table, the codes restored, the anomalies of FR-23, the codes still
in the restored text, and the parts read back equal to the source. No value is
printed: a part that differs is counted, never shown.

Run with ``uv run python -m tests.support.office_roundtrip``.
"""

from secretum import cli
from secretum.detect.pipeline import Detector
from secretum.io.docx import WordPackage
from secretum.io.xlsx import ExcelPackage
from secretum.neutralise import neutralise_docx, neutralise_xlsx
from secretum.replace.mapping import CodeBook
from secretum.restore import codes_in, restore_package
from tests.support.study99 import FIXTURE_ROOT
from tests.unit.test_pipeline import ALLOWLIST, DENYLIST


def _texts(data: bytes, suffix: str) -> list[str]:
    package = WordPackage(data) if suffix == ".docx" else ExcelPackage(data)
    return [unit.text for unit in package.units()]


def main() -> None:
    ner = cli._presidio()
    print("| File | Codes in table | Codes restored | Anomalies | Codes left | Parts | Equal |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    sources = sorted((FIXTURE_ROOT / "source").iterdir())
    for source in (path for path in sources if path.suffix in (".docx", ".xlsx")):
        detector = Detector(DENYLIST, ALLOWLIST, participant_pattern="202-NN-NNN", ner=ner)
        book = CodeBook(DENYLIST)
        neutralise = neutralise_docx if source.suffix == ".docx" else neutralise_xlsx
        data = neutralise(source.read_bytes(), detector, book).data
        mapping = dict(book.table("2026-12-17_R0001", "STUDY-99").codes)
        restored, result = restore_package(data, source.suffix, mapping, mapping)
        texts = _texts(restored, source.suffix)
        originals = _texts(source.read_bytes(), source.suffix)
        left = sum(len(codes_in(text)) for text in texts)
        equal = sum(a == b for a, b in zip(texts, originals, strict=True))
        print(
            f"| `{source.name}` | {len(mapping)} | {sum(result.restored.values())} "
            f"| {len(result.anomalies)} | {left} | {len(texts)} | {equal} |"
        )


if __name__ == "__main__":
    main()
