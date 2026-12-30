# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Generate the MARJOLAINE study: a complete protocol, in English, of a medicinal product trial.

The document is laid out under the section headings of the ICH M11 protocol template
(final version, November 2025) and covers the contents listed in Appendix B of ICH E6(R3).
Only the headings come from the template: every sentence was written for this test set.
Every organisation, product, study, site, person, address, number and date is invented;
the towns are real. Any resemblance to a real organisation, product or person is
coincidental.

Usage:
    python generate.py OUTPUT_DIR      # writes OUTPUT_DIR/source and OUTPUT_DIR/expected

The text is in ``protocol.md``. The values that Secretum shall replace are listed, one by
one, in ``VALUES`` below (and in ``lists/denylist.txt``): the generator marks them in the
text and counts them. It uses no pattern, so that the ground truth owes nothing to the
detection rules. The output is deterministic. The Word helpers are those of the STUDY-99
and ORTOLAN generators.
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import struct
import sys
import zlib
from pathlib import Path
from typing import Any

from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.text import WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("ortolan_generate", HERE.parent / "ortolan" / "generate.py")
assert _spec is not None and _spec.loader is not None
ortolan: Any = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ortolan)
base: Any = ortolan.base
base.DENYLIST_CATEGORIES.update({"CRO", "VENDOR"})

FILE_NAME = "protocol-ich-m11.docx"

# Values found by detection, one line per category, separated by " ; ".
VALUES = {
    "PERSON": "Joakim Rendtorff-Hale ; Rendtorff-Hale J ; Astrid Vintersborg ; Nanna Skovgreen ; "
    "Priyanka Wolstencroft ; Leopold Strandquist ; Declan Moorhurst ; Dorothea Klinkhöver ; "
    "Ffion Llanwarne ; Benoît Castagnoux ; Gethin Prysmore ; Imogen Tarrowby ; Katrijn Veldhoven-Maas ; "
    "Amaia Urrozola ; Benedikt Rosenhagel ; Oriane Pastourelle ; Yvonne Tadcaster ; Stellan Oakhampton ; "
    "Solveig Aumont",
    "PATIENT": "305-21-014 ; 305-24-003",
    "EMAIL": "j.rendtorff-hale@dravenholt.example ; safety-305@quillmere.example ; "
    "i.tarrowby@quillmere.example ; trials@ostervliet.example ; depot@hartsmoor.example ; "
    "privacy@dravenholt.example ; a.versepuech@ch-ste-aubierge.example ; "
    "g.torchebeuf@combe-aux-moines.example ; m.etcheverrigaray@vieux-moulinet.example ; "
    "r.oukhemanou@irvalmorin.example ; w.delforterie@st-ghislebert.example ; "
    "r.autenrieder@klinikum-wiesenbrueck.example ; n.barrientos@hvalmedilla.example ; "
    "t.baker@marrowfield.example",
    "PHONE": "+44 20 7946 0581 ; +44 20 7946 0644 ; +44 20 7946 0718 ; +44 20 7946 0127 ; "
    "+49 40 66969 418 ; 030 23125 736 ; 01 99 00 73 46 ; 06 39 98 21 57 ; 02 61 91 64 27 ; "
    "03 53 01 48 95 ; 05 36 49 37 52 ; 03 53 01 86 13 ; 07700 900 264 ; 07700 900 831",
    "ADDRESS": "Skovlyst Allé 141 ; 6 Tallow Wharf ; 24 rue des Drapiers-Blancs ; 11 chemin des Grandes-Vignes ; "
    "5 allée du Gave-Vert ; 93 boulevard des Hortillons ; 38 rue des Bateliers-du-Nord ; Lindenkamp 162 ; "
    "Calle de los Alfareros 208 ; 71 Larkspur Road ; Kaaiweg 57",
    "POSTCODE": "8210 ; 76000 ; 25000 ; 64000 ; 80090 ; 5004 ; 34117 ; 47003 ; 2018",
    "LOCATION": "Aarhus ; Bristol ; Rouen ; Besançon ; Pau ; Amiens ; Namur ; Kassel ; Valladolid ; Norwich ; "
    "Lisbon ; Leiden ; Antwerp ; Hamburg ; Uppsala ; Bruges",
    "DATE": "11 June 2027 ; 14-Jun-2027 ; 15-Jun-2027 ; 17-Jun-2027 ; 4 May 2027 ; 29 April 2027 ; 12 May 2027 ; "
    "September 2027 ; October 2029 ; 3 March 2025 ; 26 June 2026 ; 9 October 2026 ; 21 November 2026 ; "
    "18 November 2026 ; 22 October 2026 ; 20 September 2027 ; December 2028 ; 12 February 2027 ; "
    "14 December 2029 ; November 2028 ; 22 January 2027 ; 5 April 2027 ; 31 December 2030 ; 19 May 2027 ; "
    "15 January 2027 ; 26 March 2027 ; 25 May 2027 ; 2 June 2027 ; 1 July 2027 ; 8 June 2027 ; 10 June 2027",
    # Traps and allowlist terms: never to be replaced.
    "KEEP": "colchicine ; Colchicine ; allopurinol ; Allopurinol ; febuxostat ; Cockcroft-Gault ; Fridericia ; "
    "Good Clinical Practice ; Declaration of Helsinki ; MedDRA ; Baker's cyst ; Achilles tendon ; Hy's law ; "
    "Poisson ; Kaplan-Meier ; Hochberg",
}

# Countries: always kept, also at the end of an address (FR-77, decision of Fabien Leclercq,
# 30 December 2026). They are counted without a run of their own in the Word file.
COUNTRIES = ("United Kingdom", "France", "Belgium", "Germany", "Spain", "Denmark", "Netherlands", "Ireland")

SCHEDULE = [
    ["Procedure", "Screening", "Day 1", "Week 1", "Week 2 (a)", "Week 4", "Week 12", "Week 24", "Week 36",
     "Early end (b)", "Week 42"],
    ["Day", "-28 to -1", "1", "8", "15", "29", "85", "169", "253", "-", "295"],
    ["Informed consent", *"X         "],
    ["Eligibility criteria", *"XX        "],
    ["Medical history", *"X         "],
    ["Physical examination", *"XXX XXXXXX"],
    ["Vital signs, weight", *"XXX XXXXXX"],
    ["12-lead electrocardiogram", *"XX   X XX "],
    ["Haematology, biochemistry (c)", *"XX  XXXXXX"],
    ["Serum urate, C-reactive protein (c)", *"XX  XXXXXX"],
    ["Virology, tuberculosis", *"X         "],
    ["Urine test", *"XX   XXXXX"],
    ["Pregnancy test (d)", *"XXX XXXXXX"],
    ["Randomisation", *" X        "],
    ["Injection at the site (g)", *" XX       "],
    ["Dispensing and count of pens", *" XX XXXXX "],
    ["Diary: training or review", *"XXXXXXXXXX"],
    ["Assessment of flares (e)", *" XXXXXXXXX"],
    ["Quality of life, work days lost", *" X   XXXX "],
    ["Talorsetide concentration (c)", *" X  XXXXXX"],
    ["Anti-drug antibodies (c)", *" X   XXXXX"],
    ["Stored sample for proteins (f)", *" X   X X  "],
    ["Genetic sample (f)", *" X        "],
    ["Concomitant treatments", *"XXXXXXXXXX"],
    ["Adverse events", *"XXXXXXXXXX"],
]  # fmt: skip

FOOTNOTES = [
    "Clinical trial report DVH-417-101, signed by Joakim Rendtorff-Hale on 12 February 2027.",
    "Rondelvane and Hartsmoor Logistics were audited by Dravenholt Biopharma before their contracts were signed.",
    "Messages sent to safety-305@quillmere.example at night are read by the physician on call in Bristol.",
]

# Page of each heading of the table of contents, read once from a rendering of the document.
TOC_PAGES: tuple[int, ...] = (
    6, 6, 6, 6, 7, 8, 10, 10, 11, 11, 11, 11, 11, 11, 11, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12,
    13, 13, 13, 13, 13, 13, 13, 13, 13, 14, 14, 14, 14, 14, 14, 14, 14, 15, 16, 16, 16, 16, 16, 16,
    16, 16, 16, 17, 17, 17, 17, 17, 18, 18, 18, 18, 18, 18, 18, 18, 18, 19, 19, 19, 19, 19, 19, 19,
    19, 19, 20, 20, 20, 20, 20, 20, 20, 21, 21, 21, 21, 21, 21, 22, 22, 22, 22, 22, 22, 22, 22, 22,
    22, 22, 23, 23, 23, 23, 23, 23, 23, 23, 23, 24, 24, 24, 24, 24, 24, 25, 25, 25, 25, 25, 25, 25,
    26, 26, 26, 26, 26, 26, 26, 26, 27, 27, 27, 27, 27, 27, 27, 28, 28, 28, 28, 28, 29, 29, 29, 29,
    29, 30, 30, 31, 31, 31, 32, 32, 32, 33, 33,
)


# --------------------------------------------------------------------------
# Marking of the values
# --------------------------------------------------------------------------


def build_marker() -> Any:
    """Return a function that wraps every listed value in ⟦CATEGORY|value⟧, longest first."""
    table = {v.strip(): cat for cat, line in VALUES.items() for v in line.split(" ; ")}
    for line in (HERE / "lists" / "denylist.txt").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            fields = [f.strip() for f in line.split(";")]
            variants = [v.strip() for v in fields[3].split("|")] if len(fields) > 3 else []
            table.update(dict.fromkeys([fields[0], *variants], fields[1]))
    table["Talorsetide"] = "PRODUCT"
    ordered = sorted(table, key=len, reverse=True)
    values = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, ordered)) + r")(?!\w)")
    return lambda text: values.sub(lambda m: f"⟦{table[m.group()]}|{m.group()}⟧", text)


# --------------------------------------------------------------------------
# Word building
# --------------------------------------------------------------------------


class Builder:
    def __init__(self, doc: Any, truth: Any, mark: Any) -> None:
        self.doc, self.truth, self.mark = doc, truth, mark
        self.spans = 0
        self.tables = 0
        self.headings: list[tuple[int, str]] = []

    def runs(self, par: Any, text: str, *, bold: bool = False, size: int | None = None) -> None:
        """Add marked text; one value in four is split over two runs, as Word often does."""
        for piece, category in self.truth.parse(self.mark(text), "body"):
            parts = [piece]
            for country in COUNTRIES if category is None else ():
                if count := len(re.findall(rf"(?<!\w){country}(?!\w)", piece)):
                    self.truth.add("body", "KEEP", country, count)
            if category not in (None, "KEEP"):
                self.spans += 1
                if self.spans % 4 == 0 and len(piece) > 5:
                    parts = [piece[: len(piece) // 2], piece[len(piece) // 2 :]]
            for part in parts:
                run = par.add_run(part)
                run.bold = bold or None
                if size:
                    run.font.size = Pt(size)

    def paragraph(self, text: str, style: str | None = None) -> Any:
        par = self.doc.add_paragraph(style=style)
        for i, chunk in enumerate(re.split(r"\[\^(\d)\]", text)):
            if i % 2:
                ortolan.footnote_ref(par, int(chunk))
            elif chunk:
                self.runs(par, chunk)
        return par

    def heading(self, text: str, level: int) -> None:
        head = self.doc.add_heading(level=level)
        self.runs(head, text)

    def caption(self, text: str) -> None:
        self.tables += 1
        par = self.paragraph(f"Table {self.tables}. {text}", "Caption")
        par.paragraph_format.keep_with_next = True

    def table(self, rows: list[list[str]], size: int = 9, widths: list[float] | None = None) -> Any:
        table = self.doc.add_table(rows=len(rows), cols=len(rows[0]))
        table.style = "Table Grid"
        table.autofit = False
        if widths is None:  # share the 16.6 cm of the page according to the length of the texts
            weight = [min(max(max(len(row[c]) for row in rows), 14), 70) for c in range(len(rows[0]))]
            widths = [16.6 * w / sum(weight) for w in weight]
        for column, width in zip(table.columns, widths, strict=True):
            column.width = Cm(width)
        for r, row in enumerate(rows):
            assert len(row) == len(rows[0]), row
            for c, text in enumerate(row):
                cell = table.cell(r, c)
                cell.width = Cm(widths[c])
                par = cell.paragraphs[0]
                par.paragraph_format.space_after = Pt(2)
                self.runs(par, text.strip(), bold=r == 0, size=size)
                if r == 0:
                    cell._tc.get_or_add_tcPr().append(
                        parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="DCE6F1"/>')
                    )
            props = table.rows[r]._tr.get_or_add_trPr()
            props.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
            if r == 0:
                props.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
        self.doc.add_paragraph().paragraph_format.space_after = Pt(4)
        return table

    # Special blocks -------------------------------------------------------

    def pagebreak(self) -> None:
        self.doc.add_page_break()

    def turn(self, landscape: bool) -> None:
        section = self.doc.add_section(WD_SECTION.NEW_PAGE)
        section.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
        section.page_width, section.page_height = (Cm(29.7), Cm(21)) if landscape else (Cm(21), Cm(29.7))

    def landscape(self) -> None:
        self.turn(True)

    def portrait(self) -> None:
        self.turn(False)

    def soa(self) -> None:
        self.table(SCHEDULE, size=8, widths=[5.6] + [1.9] * 10)

    def schema(self) -> None:
        self.table([
            ["Screening", "Randomisation", "Double-blind treatment, once a week", "End of treatment", "Safety follow-up"],
            ["Week -4 to Day -1", "Day 1", "Arm A: talorsetide 60 mg (n = 160)", "Week 36", "Week 42"],
            ["Consent, eligibility, diary training", "1:1:1, stratified", "Arm B: talorsetide 30 mg (n = 160)",
             "Primary analysis", "No trial treatment"],
            ["Urate-lowering treatment unchanged", "n = 480", "Arm C: placebo (n = 160)",
             "Urate-lowering treatment unchanged", "Last visit"],
        ])

    def toc(self) -> None:
        """Table of contents: a complex field whose result is one paragraph per heading."""
        w = nsdecls("w")
        entries = [h for h in self.headings if h[0] <= 3 and h[1][:1].isdigit()]
        for i, (level, text) in enumerate(entries):
            par = self.doc.add_paragraph()
            par.paragraph_format.left_indent = Cm(0.6 * (level - 1))
            par.paragraph_format.space_after = Pt(0)
            par.paragraph_format.tab_stops.add_tab_stop(Cm(16.4), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
            if i == 0:
                par._p.append(parse_xml(f'<w:r {w}><w:fldChar w:fldCharType="begin"/></w:r>'))
                par._p.append(parse_xml(
                    f'<w:r {w}><w:instrText xml:space="preserve"> TOC \\o "1-3" \\h \\z \\u </w:instrText></w:r>'
                ))
                par._p.append(parse_xml(f'<w:r {w}><w:fldChar w:fldCharType="separate"/></w:r>'))
            par.add_run(text).font.size = Pt(9)
            if i < len(TOC_PAGES):
                par.add_run(f"\t{TOC_PAGES[i]}").font.size = Pt(9)
            if i == len(entries) - 1:
                par._p.append(parse_xml(f'<w:r {w}><w:fldChar w:fldCharType="end"/></w:r>'))

    def owner(self) -> None:
        par = self.doc.add_paragraph("Document owner: ")
        par._p.append(parse_xml(
            f'<w:fldSimple {nsdecls("w")} w:instr=" DOCPROPERTY Company \\* MERGEFORMAT ">'
            "<w:r><w:t>Dravenholt Biopharma A/S</w:t></w:r></w:fldSimple>"
        ))
        self.truth.add("field", "SPONSOR", "Dravenholt Biopharma A/S")

    def contact(self) -> None:
        par = self.doc.add_paragraph("Questions about the conduct of the trial: ")
        rid = self.doc.part.relate_to("mailto:i.tarrowby@quillmere.example", RT.HYPERLINK, is_external=True)
        par._p.append(parse_xml(
            f'<w:hyperlink {nsdecls("w", "r")} r:id="{rid}"><w:r><w:t>Imogen</w:t></w:r>'
            '<w:r><w:t xml:space="preserve"> Tarrowby</w:t></w:r></w:hyperlink>'
        ))
        self.truth.add("hyperlink", "PERSON", "Imogen Tarrowby")
        self.truth.add("hyperlink-target", "EMAIL", "i.tarrowby@quillmere.example")

    def depot(self) -> None:
        par = self.doc.add_paragraph("Address for returned pens: ")
        text = self.truth.plain(self.mark("Hartsmoor Logistics, Kaaiweg 57, 2018 Antwerp"), "textbox")
        par._p.append(parse_xml(
            f'<w:r {nsdecls("w")} xmlns:v="urn:schemas-microsoft-com:vml"><w:pict>'
            '<v:shape id="ReturnBox" type="#_x0000_t202" style="width:260pt;height:34pt">'
            f"<v:textbox><w:txbxContent><w:p><w:r><w:t>{text}</w:t></w:r></w:p>"
            "</w:txbxContent></v:textbox></v:shape></w:pict></w:r>"
        ))

    def figure(self) -> None:
        self.doc.add_picture(base.io.BytesIO(pen_picture()), width=Cm(12))
        docpr = self.doc.inline_shapes[-1]._inline.docPr
        docpr.set("name", "Pen drawing")
        docpr.set("descr", self.truth.plain(self.mark("OLVIPEN pen of Dravenholt Biopharma"), "alt-text"))
        self.paragraph("Figure 1. The pen, with its cap on the left and its window in the middle.", "Caption")

    def tracked(self) -> None:
        w = nsdecls("w")
        first, second = 'w:author="Nanna Skovgreen"', 'w:author="Apolline Versepuech"'
        par = self.doc.add_paragraph("Last review of this table: ")
        for xml in [
            f'<w:del {w} w:id="301" {first} w:date="2027-06-10T09:00:00Z">'
            "<w:r><w:delText>8 June 2027</w:delText></w:r></w:del>",
            f'<w:ins {w} w:id="302" {first} w:date="2027-06-10T09:00:00Z">'
            "<w:r><w:t>10 June 2027</w:t></w:r></w:ins>",
        ]:
            par._p.append(parse_xml(xml))
        par.add_run(", with the agreement of ")
        par._p.append(parse_xml(
            f'<w:ins {w} w:id="303" {second} w:date="2027-06-10T14:00:00Z">'
            "<w:r><w:t>Dr Malaterne</w:t></w:r></w:ins>"
        ))
        par.add_run(".")
        add = self.truth.add
        add("tracked-deletion", "DATE", "8 June 2027")
        add("tracked-insertion", "DATE", "10 June 2027")
        add("tracked-insertion", "INVESTIGATOR", "Dr Malaterne")
        add("revision-author", "PERSON", "Nanna Skovgreen", 2)
        add("revision-author", "INVESTIGATOR", "Apolline Versepuech")


def pen_picture() -> bytes:
    """A grey drawing of a pen, 600 x 100 pixels."""
    rows = []
    for y in range(100):
        row = bytearray(b"\xff" * 600)
        if 25 <= y < 75:
            row[40:560] = b"\xc8" * 520
            row[40:170] = b"\x70" * 130
            if 38 <= y < 62:
                row[270:370] = b"\xf4" * 100
        rows.append(b"\x00" + bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", 600, 100, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b"")
    )


def build(builder: Builder, text: str) -> None:
    """Read protocol.md: # headings, - bullets, | tables, @ captions, ! special blocks."""
    lines = text.splitlines()
    builder.headings = [(len(m[1]), m[2]) for m in (re.match(r"(#+) (.*)", line) for line in lines) if m]
    rows: list[list[str]] = []
    for line in [*lines, ""]:
        if rows and not line.startswith("|"):
            builder.table(rows)
            rows = []
        if not line.strip():
            continue
        if line.startswith("|"):
            rows.append([c.strip() for c in line.strip()[1:-1].split("|")])
        elif line.startswith("#"):
            marks, title = line.split(" ", 1)
            builder.heading(title, 0 if title == "Clinical trial protocol" else len(marks))
        elif line.startswith("- "):
            builder.paragraph(line[2:], "List Bullet")
        elif line.startswith("@ "):
            builder.caption(line[2:])
        elif line.startswith("!"):
            getattr(builder, line[1:].strip())()
        else:
            par = builder.paragraph(line)
            if re.match(r"\d+\. ", line):
                par.paragraph_format.left_indent = Cm(0.8)
                par.paragraph_format.first_line_indent = Cm(-0.6)


def protocol(out: Path, deny: dict[str, tuple[str, str, str]]) -> Any:
    truth = base.Truth(FILE_NAME, deny)
    mark = build_marker()
    doc = base.new_document(
        truth, mark("Clinical trial protocol DVH-417-305 MARJOLAINE"), mark("Nanna Skovgreen"),
        mark("Imogen Tarrowby"),
    )
    doc.styles["Normal"].font.size = Pt(10.5)
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(2.2)
    base.set_company(doc, truth, mark("Dravenholt Biopharma A/S"))
    ortolan.add_custom_properties(
        doc, truth, [("StudyCode", mark("DVH-417-305")), ("Contractor", mark("Quillmere Clinical Research"))]
    )
    base.set_header_footer(
        doc, truth,
        mark("Dravenholt Biopharma – DVH-417-305 (MARJOLAINE) – Protocol, version 3.0 of 11 June 2027"),
        mark("Confidential – property of Dravenholt Biopharma A/S"),
    )
    ortolan.add_page_field(section.footer.paragraphs[0])

    build(Builder(doc, truth, mark), (HERE / "protocol.md").read_text(encoding="utf-8"))

    ortolan.add_footnotes(doc, [truth.plain(mark(note), "footnotes") for note in FOOTNOTES])
    target = next(p for p in doc.paragraphs if p.text.startswith("The randomisation list was prepared"))
    comment = doc.add_comment(
        target.runs,
        text=truth.plain(mark("Rondelvane to confirm the test of the strata with Dr Torchebeuf before 1 July 2027."), "comments"),
        author="Imogen Tarrowby",
        initials="IT",
    )
    comment._comment_elm.set(qn("w:date"), "2027-06-09T10:00:00Z")
    truth.add("comment-author", "PERSON", "Imogen Tarrowby")

    truth.notes.extend([
        "MARJOLAINE study: complete protocol, in English, of an invented medicinal product, laid out under the "
        "headings of the ICH M11 template. Written for this test set (30 December 2026); no sentence is taken from "
        "the template, a public register or a real protocol.",
        "Participant numbers follow the pattern 305-NN-NNN (FR-67).",
        "Counts are exclusive: a value inside a longer listed value of the same part is not counted again "
        "(for example DVH-417 inside DVH-417-305).",
        "The values written in the hyperlink, the field, the text box, the footnotes and the tracked changes are "
        "not counted in body.",
        "Traps to keep: 'Baker's cyst' (investigator Thelonia Baker), the verb 'may' and the month of May "
        "(investigator Osbert May), and the eponyms 'Achilles tendon', 'Hy's law', 'Fridericia', 'Poisson', "
        "'Kaplan-Meier' and 'Hochberg', which are in no allowlist: a person decides.",
        "Country names are kept everywhere, also at the end of an address (FR-77).",
        "The comment initials 'IT' are an indirect identifier, replaced with the comment author.",
    ])
    base.save_docx(doc, out / FILE_NAME)
    return truth


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    src = args.output / "source"
    exp = args.output / "expected"
    src.mkdir(parents=True, exist_ok=True)
    exp.mkdir(parents=True, exist_ok=True)
    truth = protocol(src, base.load_denylist(HERE / "lists" / "denylist.txt"))
    truth.dump(exp / f"{truth.file_name}.json")


if __name__ == "__main__":
    main()
