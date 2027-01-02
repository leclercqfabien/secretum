# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Generate the companion documents of the four fictitious studies (TR-10).

A study produces more than a protocol: synopsis, list of investigators, monitoring visit
report, newsletter, progress report, participant information, slides of the site initiation
visit. Each study keeps the text of these documents in ``<study>/companion/text/``, in a light
markup, and the generator writes ``companion/source/`` and ``companion/expected/``.

Every organisation, product, study, site, person, address, number and date is invented; the
towns are real. The texts were written without running the detection on them.

Usage:
    python companion.py FIXTURES_DIR [STUDY ...]

The output is deterministic. How the values to replace are marked:

* ``<14 May 2027>`` is a date and ``{AGE:81 ans}`` a value of the category given;
* e-mail addresses and participant numbers are recognised by their form;
* the terms of the study denylist, the names, places and telephone numbers of the ground truth
  already approved for the study, and those of ``companion/values.txt`` are marked wherever
  they appear; the allowlist terms and the countries are marked as values to keep.

Lines of a text: ``%name: value`` sets a property, ``#`` to ``###`` are headings, ``- `` a
bullet, ``| a | b |`` a table row, ``!pagebreak``, ``!box text`` a text box, ``!comment author |
text`` a comment on the paragraph above, ``!tracked author | deleted | inserted``, and
``[[name -> address]]`` a hyperlink to an e-mail address. In a workbook, ``=== name`` starts a
sheet (``=== name | hidden``) and ``!note cell | author | text`` comments a cell.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any

import openpyxl
from docx.enum.section import WD_ORIENT
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("study99_generate", HERE / "study99" / "generate.py")
assert _spec is not None and _spec.loader is not None
base: Any = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)
base.DENYLIST_CATEGORIES.update({"CRO", "VENDOR", "TERM"})

# Study: (participant pattern, colour of the headings).
STUDIES = {
    "study99": (r"202-\d\d-\d{3}", "1F4E79"),
    "ortolan": (r"301-\d\d-\d{3}", "2E6B4F"),
    "calanque": (r"304-\d\d-\d{3}", "0F6C7A"),
    "marjolaine": (r"305-\d\d-\d{3}", "7A3E6B"),
}
APPROVED = ("PERSON", "PHONE", "ADDRESS", "POSTCODE", "LOCATION")
COUNTRIES = (
    "France", "United Kingdom", "Royaume-Uni", "Belgium", "Germany", "Spain", "Denmark",
    "Netherlands", "Ireland",
)  # fmt: skip
EMAIL = r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.example"
TOKEN = re.compile(r"<([^<>]+)>|\{([A-Z]+):([^{}]+)\}")
LINK = re.compile(r"\[\[(.+?) -> (.+?)\]\]")


# --------------------------------------------------------------------------
# Marking of the values
# --------------------------------------------------------------------------


def known_values(folder: Path) -> dict[str, str]:
    """Value -> category, for the values marked wherever they appear."""
    table = dict.fromkeys(COUNTRIES, "KEEP")
    for name in ("allowlist.txt", "common-allowlist.txt"):
        path = folder / "lists" / name
        for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else ():
            if line.strip() and not line.startswith("#"):
                table[line.strip()] = "KEEP"
    for path in sorted((folder / "expected").glob("*.json")):
        for entity in json.loads(path.read_text(encoding="utf-8")).get("entities", ()):
            if entity["category"] in APPROVED:
                table[entity["value"]] = entity["category"]
    for line in (folder / "companion" / "values.txt").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            category, values = line.split(":", 1)
            table.update(dict.fromkeys((v.strip() for v in values.split(" ; ")), category))
    for line in (folder / "lists" / "denylist.txt").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            fields = [f.strip() for f in line.split(";")]
            variants = [v.strip() for v in fields[3].split("|")] if len(fields) > 3 else []
            table.update(dict.fromkeys([fields[0], *variants], fields[1]))
    return table


def build_marker(folder: Path, participant: str) -> Any:
    """Return the function that writes the markup of the STUDY-99 generator."""
    table = known_values(folder)
    listed = "|".join(re.escape(v) for v in sorted(table, key=len, reverse=True))
    values = re.compile(rf"(?<!\w)(?:(?P<mail>{EMAIL})|(?P<id>{participant})|(?:{listed}))(?!\w)")

    def wrap(match: re.Match[str]) -> str:
        category = "EMAIL" if match["mail"] else "PATIENT" if match["id"] else table[match.group()]
        return f"⟦{category}|{match.group()}⟧"

    def mark(text: str) -> str:
        out, position = [], 0
        for token in TOKEN.finditer(text):
            out.append(values.sub(wrap, text[position : token.start()]))
            out.append(f"⟦DATE|{token[1]}⟧" if token[1] else f"⟦{token[2]}|{token[3]}⟧")
            position = token.end()
        return "".join([*out, values.sub(wrap, text[position:])])

    return mark


def read_text(path: Path) -> tuple[dict[str, str], list[str]]:
    props, lines = {}, []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("%"):
            name, value = line[1:].split(":", 1)
            props[name] = value.strip()
        elif line.strip():
            lines.append(line.strip())
    return props, lines


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip()[1:-1].split("|")]


# --------------------------------------------------------------------------
# Word
# --------------------------------------------------------------------------


class Word:
    def __init__(self, truth: Any, mark: Any, props: dict[str, str], colour: str) -> None:
        self.truth, self.mark, self.colour = truth, mark, colour
        self.slides = props.get("layout") == "slides"
        self.spans = self.changes = 0
        author = mark(props["author"])
        self.doc = base.new_document(truth, mark(props["title"]), author, mark(props.get("editor", props["author"])))
        base.set_company(self.doc, truth, mark(props["company"]))
        base.set_header_footer(self.doc, truth, mark(props["header"]), mark(props["footer"]))
        section = self.doc.sections[0]
        section.page_width, section.page_height = Cm(21), Cm(29.7)
        if self.slides:
            section.orientation = WD_ORIENT.LANDSCAPE
            section.page_width, section.page_height = Cm(29.7), Cm(21)
        section.left_margin = section.right_margin = Cm(2)
        section.top_margin = section.bottom_margin = Cm(2)
        self.width = 25.7 if self.slides else 17.0
        self.size = 16 if self.slides else 11
        self.last: Any = None

    def runs(self, par: Any, text: str, *, bold: bool = False, size: int | None = None, colour: str = "") -> None:
        """Add marked text; one value in four is split over two runs, as Word often does."""
        for piece, category in self.truth.parse(self.mark(text), "body"):
            parts = [piece]
            if category not in (None, "KEEP"):
                self.spans += 1
                if self.spans % 4 == 0 and len(piece) > 5:
                    parts = [piece[: len(piece) // 2], piece[len(piece) // 2 :]]
            for part in parts:
                run = par.add_run(part)
                run.bold = bold or None
                if size:
                    run.font.size = Pt(size)
                if colour:
                    run.font.color.rgb = RGBColor.from_string(colour)

    def paragraph(self, text: str, style: str | None = None) -> None:
        par = self.doc.add_paragraph(style=style)
        position = 0
        for link in LINK.finditer(text):
            self.runs(par, text[position : link.start()], size=self.size)
            self.link(par, link[1], link[2])
            position = link.end()
        self.runs(par, text[position:], size=self.size)
        self.last = par

    def link(self, par: Any, name: str, address: str) -> None:
        shown = self.truth.plain(self.mark(name), "hyperlink")
        target = self.truth.plain(self.mark(address), "hyperlink-target")
        rid = self.doc.part.relate_to(f"mailto:{target}", RT.HYPERLINK, is_external=True)
        par._p.append(parse_xml(
            f'<w:hyperlink {nsdecls("w", "r")} r:id="{rid}"><w:r><w:rPr><w:u w:val="single"/>'
            f'<w:sz w:val="{2 * self.size}"/></w:rPr><w:t>{shown}</w:t></w:r></w:hyperlink>'
        ))

    def heading(self, text: str, level: int) -> None:
        head = self.doc.add_heading(level=level)
        if self.slides and level == 1:
            head.paragraph_format.page_break_before = True
        size = (30, 24, 18)[level] if self.slides else (22, 14, 12)[level]
        self.runs(head, text, size=size, colour=self.colour)

    def table(self, rows: list[list[str]]) -> None:
        count = len(rows[0])
        table = self.doc.add_table(rows=len(rows), cols=count)
        table.style = "Table Grid"
        table.autofit = False
        weight = [min(max(max(len(row[c]) for row in rows), 9), 60) for c in range(count)]
        widths = [self.width * w / sum(weight) for w in weight]
        for column, width in zip(table.columns, widths, strict=True):
            column.width = Cm(width)
        for r, row in enumerate(rows):
            assert len(row) == count, row
            for c, text in enumerate(row):
                cell = table.cell(r, c)
                cell.width = Cm(widths[c])
                par = cell.paragraphs[0]
                par.paragraph_format.space_after = Pt(2)
                self.runs(par, text, bold=r == 0, size=14 if self.slides else 9, colour="FFFFFF" if r == 0 else "")
                if r == 0:
                    cell._tc.get_or_add_tcPr().append(
                        parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{self.colour}"/>')
                    )
            row_props = table.rows[r]._tr.get_or_add_trPr()
            row_props.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
            if r == 0:
                row_props.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
        self.last = self.doc.add_paragraph()
        self.last.paragraph_format.space_after = Pt(4)

    def box(self, text: str) -> None:
        plain = self.truth.plain(self.mark(text), "textbox")
        par = self.doc.add_paragraph()
        par._p.append(parse_xml(
            f'<w:r {nsdecls("w")} xmlns:v="urn:schemas-microsoft-com:vml"><w:pict>'
            '<v:shape id="Box" type="#_x0000_t202" style="width:440pt;height:54pt">'
            f"<v:textbox><w:txbxContent><w:p><w:r><w:t>{plain}</w:t></w:r></w:p>"
            "</w:txbxContent></v:textbox></v:shape></w:pict></w:r>"
        ))

    def comment(self, text: str) -> None:
        author, body = (part.strip() for part in text.split("|"))
        comment = self.doc.add_comment(
            self.last.runs, self.truth.plain(self.mark(body), "comments"),
            author=self.truth.plain(self.mark(author), "comment-author"), initials="",
        )
        comment._comment_elm.set(qn("w:date"), base.FIXED_TIME.strftime("%Y-%m-%dT%H:%M:%SZ"))

    def tracked(self, text: str) -> None:
        author, before, after = (part.strip() for part in text.split("|"))
        for tag, inner, part, value in [
            ("del", "delText", "tracked-deletion", before), ("ins", "t", "tracked-insertion", after),
        ]:
            self.changes += 1
            shown = self.truth.plain(self.mark(value), part)
            name = self.truth.plain(self.mark(author), "revision-author")
            stamp = base.FIXED_TIME.strftime("%Y-%m-%dT%H:%M:%SZ")
            self.last._p.append(parse_xml(
                f'<w:{tag} {nsdecls("w")} w:id="{900 + self.changes}" w:author="{name}" w:date="{stamp}">'
                f'<w:r><w:{inner} xml:space="preserve"> {shown}</w:{inner}></w:r></w:{tag}>'
            ))

    def build(self, lines: list[str]) -> None:
        rows: list[list[str]] = []
        for line in [*lines, ""]:
            if line.startswith("|"):
                rows.append(cells(line))
                continue
            if rows:
                self.table(rows)
                rows = []
            if head := re.match(r"(#{1,3}) (.+)", line):
                self.heading(head[2], len(head[1]) - 1)
            elif line.startswith("- "):
                self.paragraph(line[2:], "List Bullet")
            elif line == "!pagebreak":
                self.doc.add_page_break()
            elif line.startswith("!"):
                name, _, rest = line[1:].partition(" ")
                {"box": self.box, "comment": self.comment, "tracked": self.tracked}[name](rest)
            elif line:
                self.paragraph(line)


# --------------------------------------------------------------------------
# Excel
# --------------------------------------------------------------------------


def workbook(truth: Any, mark: Any, props: dict[str, str], colour: str, lines: list[str], path: Path) -> None:
    book = openpyxl.Workbook()
    book.remove(book.active)
    sheet: Any = None
    part = "cells"
    for line in lines:
        if line.startswith("=== "):
            name, _, state = line[4:].partition(" | ")
            part = "hidden-sheet" if state == "hidden" else "cells"
            sheet = book.create_sheet(truth.plain(mark(name), "sheet-name"))
            sheet.sheet_state = "hidden" if state else "visible"
            sheet.oddHeader.center.text = truth.plain(mark(props["header"]), "header")
            sheet.oddFooter.left.text = truth.plain(mark(props["footer"]), "footer")
            sheet.page_setup.orientation = "landscape"
            sheet.page_setup.fitToHeight = 0
            sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
        elif line.startswith("!note "):
            cell, author, text = (p.strip() for p in line[6:].split("|"))
            note = Comment(truth.plain(mark(text), "comments"), truth.plain(mark(author), "comment-author"))
            note.width, note.height = 320, 90
            sheet[cell].comment = note
        elif line.startswith("|"):
            row = 1 if sheet.max_row == 1 and sheet["A1"].value is None else sheet.max_row + 1
            for column, text in enumerate(cells(line), start=1):
                cell = sheet.cell(row=row, column=column)
                value: Any = truth.plain(mark(text), part)
                if re.fullmatch(r"<\d\d/\d\d/\d{4}>", text):
                    value = dt.datetime.strptime(text[1:-1], "%d/%m/%Y")
                    cell.number_format = "DD/MM/YYYY"
                elif re.fullmatch(r"\d{1,3}", text) and not text.startswith("0"):
                    value = int(text)
                cell.value = value
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if row == 1:
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = PatternFill("solid", fgColor=colour)
                letter = get_column_letter(column)
                longest = max(sheet.column_dimensions[letter].width if row > 1 else 0, min(len(str(text)) + 2, 42))
                sheet.column_dimensions[letter].width = longest
            sheet.freeze_panes = "A2"
    book.properties.creator = truth.plain(mark(props["author"]), "properties")
    book.properties.lastModifiedBy = truth.plain(mark(props.get("editor", props["author"])), "properties")
    book.properties.title = truth.plain(mark(props["title"]), "properties")
    book.properties.created = book.properties.modified = base.FIXED_TIME
    book.save(str(path))
    base.normalise_zip(path)
    truth.notes.append(
        "Dates alone in a cell are stored as Excel date serial numbers, shown as DD/MM/YYYY; "
        "the expected value is given in that display format."
    )


def generate(root: Path, study: str) -> None:
    folder = root / study
    participant, colour = STUDIES[study]
    mark = build_marker(folder, participant)
    deny = base.load_denylist(folder / "lists" / "denylist.txt")
    source, expected = folder / "companion" / "source", folder / "companion" / "expected"
    for directory in (source, expected):
        directory.mkdir(parents=True, exist_ok=True)
        for old in directory.iterdir():
            old.unlink()
    for path in sorted((folder / "companion" / "text").glob("*.txt")):
        props, lines = read_text(path)
        name = props["file"]
        truth = base.Truth(name, deny)
        truth.plain(mark(name.replace("_", " ")), "filename")
        if name.endswith(".xlsx"):
            workbook(truth, mark, props, colour, lines, source / name)
        else:
            word = Word(truth, mark, props, colour)
            word.build(lines)
            base.save_docx(word.doc, source / name)
        truth.notes.append("Counts are exclusive: a value inside a longer listed value of the same part is not counted again.")
        truth.dump(expected / f"{name}.json")


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("studies", nargs="*", choices=[[], *STUDIES], default=[])
    args = parser.parse_args()
    for study in args.studies or STUDIES:
        generate(args.fixtures, study)


if __name__ == "__main__":
    main()
