# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Generate the fictitious STUDY-99 reference test set.

Every name, number, date and organisation in this file is invented. Any
resemblance to a real organisation, product or person is coincidental.

Usage:
    python generate.py OUTPUT_DIR            # reference files + ground truth
    python generate.py OUTPUT_DIR --perf     # also the large performance files

The output is deterministic: two executions give byte-identical files.

Inline markup used in the texts below: ⟦CATEGORY|value⟧ marks a span that
Secretum shall replace, ⟦KEEP|value⟧ a span that it shall keep. The markup is
removed from the generated files and recorded in expected/<file>.json.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import random
import re
import struct
import zipfile
import zlib
from collections import OrderedDict
from pathlib import Path
from typing import Any

import openpyxl
from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Pt
from openpyxl.comments import Comment
from openpyxl.workbook.defined_name import DefinedName

HERE = Path(__file__).resolve().parent
FIXED_TIME = dt.datetime(2027, 1, 4, 9, 0, 0)
ZIP_TIME = (2027, 1, 4, 9, 0, 0)
SEED = 99

# Categories whose ground truth is not (fully) covered by SRS v0.4.
SPECIAL = {
    "PATIENT": ("PATIENT", "Participant number, study-specific pattern (FR-67)."),
    "IBAN": ("ID", "IBAN (FR-68)."),
    "SIRET": ("ID", "SIRET (FR-68)."),
    "RPPS": ("ID", "RPPS number of a health professional (FR-68)."),
    "INITIALS": ("INITIALS", "Participant initials in a column headed 'Initiales' (FR-69)."),
    "AGE": ("AGE", "Age: detection planned in v1.1 (FR-09)."),
}
DENYLIST_CATEGORIES = {"SPONSOR", "PRODUCT", "STUDY", "SITE", "INVESTIGATOR"}
MARK = re.compile(r"⟦([A-Z]+)\|([^⟧]+)⟧")


# --------------------------------------------------------------------------
# Lists and ground truth
# --------------------------------------------------------------------------


def load_denylist(path: Path) -> dict[str, tuple[str, str, str]]:
    """Map each term and variant, case-folded, to (term, category, code)."""
    table: dict[str, tuple[str, str, str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        fields = [f.strip() for f in line.split(";")]
        term, category, code = fields[0], fields[1], fields[2]
        variants = [v.strip() for v in fields[3].split("|")] if len(fields) > 3 else []
        for spelling in [term, *variants]:
            table[spelling.casefold()] = (term, category, code)
    return table


class Truth:
    """Expected detections for one generated file."""

    def __init__(self, file_name: str, denylist: dict[str, tuple[str, str, str]]) -> None:
        self.file_name = file_name
        self.denylist = denylist
        self.entities: OrderedDict[tuple[str, str, str], dict[str, Any]] = OrderedDict()
        self.keep: OrderedDict[tuple[str, str], dict[str, Any]] = OrderedDict()
        self.notes: list[str] = []

    def add(self, part: str, category: str, value: str, count: int = 1) -> None:
        if category == "KEEP":
            key = (part, value)
            entry = self.keep.setdefault(key, {"part": part, "value": value, "occurrences": 0})
            entry["occurrences"] += count
            return
        note = None
        if category in SPECIAL:
            category, note = SPECIAL[category]
        key = (part, category, value)
        entry = self.entities.get(key)
        if entry is None:
            entry = {"part": part, "category": category, "value": value, "occurrences": 0}
            if category in DENYLIST_CATEGORIES:
                hit = self.denylist.get(value.casefold())
                if hit is None or hit[1] != category:
                    raise ValueError(f"{value!r} is not a {category} term of the denylist")
                entry["method"] = "denylist"
                entry["expected_code"] = hit[2]
            else:
                entry["method"] = "detection"
            entry["release"] = "v1.1" if category == "AGE" else "v1.0"
            if note:
                entry["note"] = note
            self.entities[key] = entry
        entry["occurrences"] += count

    def parse(self, text: str, part: str) -> list[tuple[str, str | None]]:
        """Split marked-up text into (text, category) pieces and record spans."""
        pieces: list[tuple[str, str | None]] = []
        pos = 0
        for m in MARK.finditer(text):
            if m.start() > pos:
                pieces.append((text[pos : m.start()], None))
            self.add(part, m.group(1), m.group(2))
            pieces.append((m.group(2), m.group(1)))
            pos = m.end()
        if pos < len(text):
            pieces.append((text[pos:], None))
        return pieces

    def plain(self, text: str, part: str) -> str:
        return "".join(t for t, _ in self.parse(text, part))

    def dump(self, path: Path) -> None:
        data = {
            "file": self.file_name,
            "study": "STUDY-99",
            "fictitious": True,
            "entities": list(self.entities.values()),
            "must_keep": list(self.keep.values()),
            "notes": self.notes,
        }
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def strip_marks(text: str) -> str:
    return MARK.sub(lambda m: m.group(2), text)


# --------------------------------------------------------------------------
# Deterministic packaging
# --------------------------------------------------------------------------


def normalise_zip(path: Path) -> None:
    """Rewrite an OOXML package with fixed timestamps and member order."""
    with zipfile.ZipFile(path) as src:
        members = [(i.filename, src.read(i.filename)) for i in src.infolist()]
    fixed = FIXED_TIME.strftime("%Y-%m-%dT%H:%M:%SZ").encode()
    members = [
        (name, re.sub(rb"(<dcterms:(?:created|modified)[^>]*>)[^<]*(<)", rb"\g<1>" + fixed + rb"\g<2>", data))
        if name == "docProps/core.xml"
        else (name, data)
        for name, data in members
    ]
    first = [m for m in members if m[0] == "[Content_Types].xml"]
    rest = sorted(m for m in members if m[0] != "[Content_Types].xml")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as dst:
        for name, data in first + rest:
            info = zipfile.ZipInfo(name, date_time=ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            dst.writestr(info, data)


def tiny_png() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    raw = b"\x00\x80\x20\x20"  # one pixel, filter byte + RGB
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


# --------------------------------------------------------------------------
# Word helpers
# --------------------------------------------------------------------------


def new_document(truth: Truth, title: str, author: str, last_by: str) -> Any:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    props = doc.core_properties
    props.title = truth.plain(title, "properties")
    props.author = truth.plain(author, "properties")
    props.last_modified_by = truth.plain(last_by, "properties")
    props.created = FIXED_TIME
    props.modified = FIXED_TIME
    props.revision = 1
    props.comments = ""
    props.keywords = ""
    props.subject = ""
    props.category = ""
    return doc


def add_par(container: Any, truth: Truth, text: str, part: str = "body", style: str | None = None) -> Any:
    par = container.add_paragraph(style=style) if style else container.add_paragraph()
    for piece, _cat in truth.parse(text, part):
        par.add_run(piece)
    return par


def add_heading(doc: Any, truth: Truth, text: str, level: int = 1) -> None:
    head = doc.add_heading(level=level)
    for piece, _cat in truth.parse(text, "body"):
        head.add_run(piece)


def add_table(doc: Any, truth: Truth, rows: list[list[str]], part: str = "body") -> None:
    table = doc.add_table(rows=len(rows), cols=len(rows[0]))
    table.style = "Table Grid"
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            cell = table.cell(r, c)
            cell.paragraphs[0].text = ""
            for piece, _cat in truth.parse(text, part):
                run = cell.paragraphs[0].add_run(piece)
                if r == 0:
                    run.bold = True


def set_header_footer(doc: Any, truth: Truth, header: str, footer: str) -> None:
    section = doc.sections[0]
    hp = section.header.paragraphs[0]
    for piece, _ in truth.parse(header, "header"):
        hp.add_run(piece)
    fp = section.footer.paragraphs[0]
    for piece, _ in truth.parse(footer, "footer"):
        fp.add_run(piece)


def set_company(doc: Any, truth: Truth, company: str) -> None:
    """Write the Company element of docProps/app.xml."""
    value = truth.plain(company, "properties")
    for part in doc.part.package.iter_parts():
        if str(part.partname) == "/docProps/app.xml":
            blob = part.blob.decode("utf-8")
            blob = re.sub(r"<Company>.*?</Company>|<Company/>", "", blob)
            blob = blob.replace("</Properties>", f"<Company>{value}</Company></Properties>")
            part._blob = blob.encode("utf-8")
            return
    raise RuntimeError("docProps/app.xml not found")


def add_custom_property(doc: Any, truth: Truth, name: str, value: str) -> None:
    plain = truth.plain(value, "properties")
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" '
        f'name="{name}"><vt:lpwstr>{plain}</vt:lpwstr></property></Properties>'
    )
    package = doc.part.package
    part = Part(
        PackURI("/docProps/custom.xml"),
        "application/vnd.openxmlformats-officedocument.custom-properties+xml",
        xml.encode("utf-8"),
        package,
    )
    package.relate_to(part, RT.CUSTOM_PROPERTIES)


def save_docx(doc: Any, path: Path) -> None:
    doc.save(str(path))
    normalise_zip(path)


# --------------------------------------------------------------------------
# Fictitious study data
# --------------------------------------------------------------------------

SITES = [
    ("01", "Clinique des Tilleuls", "Nantes", "44000", "Marie Blanc", "Hugo Lemarchal"),
    ("02", "Hôpital Saint-Aurèle", "Lyon", "69003", "Jean-Baptiste Petit", "Sofiane Belkadi"),
    ("03", "Centre cardiologique du Val-Fleuri", "Toulouse", "31400", "Claire Vasseur-Morin", None),
    ("04", "Polyclinique de la Brède", "Bordeaux", "33000", "Thibault Arnaudet", "Inès Fourcadel"),
    ("05", "Institut cardiovasculaire Belle-Rive", "Lille", "59000", "Olivier Delahaye-Kervran", None),
    ("06", "Hôpital privé des Quatre-Vents", "Strasbourg", "67000", "Agathe Ronsard", "Mathieu Grandval"),
]
TITLE = {"Marie Blanc": "Dr", "Jean-Baptiste Petit": "Pr", "Olivier Delahaye-Kervran": "Pr"}

FEMALE_NAMES = ["Lucienne", "Monique", "Josiane", "Colette", "Yvette", "Huguette", "Odette", "Simone"]
MALE_NAMES = ["Gérard", "Bernard", "Alain", "Roger", "Michel", "Daniel", "Jacques", "René"]
LAST_NAMES = ["Dartois", "Quéméner", "Vallérian", "Pothier", "Lescaut", "Brévannes", "Mortagne",
              "Achard-Lenoir", "Tessandier", "Guivarc'h", "Ravenel", "Ferrandou", "Castagnède",
              "Hélary", "Montbrison", "Lagardère-Pons"]
MONTHS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
             "septembre", "octobre", "novembre", "décembre"]


def luhn_complete(body: str) -> str:
    """Append the Luhn check digit to a string of digits."""
    total = 0
    for i, ch in enumerate(reversed(body)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            d -= 9 if d > 9 else 0
        total += d
    return body + str((10 - total % 10) % 10)


def iban_fr(bban: str) -> str:
    """Return a French IBAN with valid check digits, grouped by four."""
    digits = "".join(str(int(c, 36)) for c in bban + "FR00")
    raw = f"FR{98 - int(digits) % 97:02d}{bban}"
    return " ".join(raw[i : i + 4] for i in range(0, len(raw), 4))


def group_siret(siret: str) -> str:
    return f"{siret[:3]} {siret[3:6]} {siret[6:9]} {siret[9:]}"


SIRET_SPONSOR = group_siret(luhn_complete("9123456780002"))
SIRET_SITE = group_siret(luhn_complete("8345678900001"))
RPPS = luhn_complete("1099987654")
IBAN_SITE = iban_fr("99999000010123456789000")


def nir(sex: int, year: int, month: int, dept: str, commune: str, order: str) -> str:
    base = f"{sex}{year:02d}{month:02d}{dept}{commune}{order}"
    key = 97 - int(base) % 97
    return f"{sex} {year:02d} {month:02d} {dept} {commune} {order} {key:02d}"


def make_subjects(rng: random.Random) -> list[dict[str, Any]]:
    subjects = []
    n = 0
    for site in SITES:
        for k in range(1, 8 if site[0] in ("01", "02", "04") else 6):
            n += 1
            female = n % 2 == 1
            first = (FEMALE_NAMES if female else MALE_NAMES)[(n * 3) % 8]
            last = LAST_NAMES[(n * 5) % len(LAST_NAMES)]
            birth = dt.date(1940 + rng.randint(0, 25), rng.randint(1, 12), rng.randint(1, 28))
            incl = dt.date(2027, 2, 1) + dt.timedelta(days=rng.randint(0, 150))
            subjects.append({
                "id": f"202-{site[0]}-{k:03d}",
                "site": site,
                "first": first,
                "last": last,
                "initials": f"{first[0]}{last[0]}",
                "sex": "F" if female else "M",
                "birth": birth,
                "inclusion": incl,
            })
    return subjects


def fr_date(d: dt.date) -> str:
    return d.strftime("%d/%m/%Y")


def fr_long(d: dt.date) -> str:
    return f"{d.day} {MONTHS_FR[d.month - 1]} {d.year}"


def inv(name: str) -> str:
    return f"{TITLE.get(name, 'Dr')} ⟦INVESTIGATOR|{name}⟧"


def site_m(site: tuple[Any, ...]) -> str:
    return f"⟦SITE|{site[1]}⟧ (⟦LOCATION|{site[2]}⟧)"


# --------------------------------------------------------------------------
# Documents
# --------------------------------------------------------------------------


def protocol_synopsis(out: Path, deny: dict[str, tuple[str, str, str]]) -> Truth:
    name = "protocol-synopsis.docx"
    t = Truth(name, deny)
    doc = new_document(
        t,
        "Synopsis du protocole ⟦STUDY|VLM-2817-202⟧",
        "⟦PERSON|Élodie Strasser⟧",
        "⟦PERSON|Julien Maréchaux⟧",
    )
    set_company(doc, t, "⟦SPONSOR|Velmorance Pharma⟧")
    set_header_footer(
        doc, t,
        "⟦SPONSOR|Velmorance Pharma⟧ – Protocole ⟦STUDY|VLM-2817-202⟧ – Version 2.0 du ⟦DATE|14/10/2026⟧",
        "Confidentiel – propriété de ⟦SPONSOR|Velmorance Pharma⟧",
    )
    add_heading(doc, t, "Synopsis du protocole ⟦STUDY|VLM-2817-202⟧ (étude ⟦STUDY|PERSÉE⟧)", 0)
    add_table(doc, t, [
        ["Rubrique", "Contenu"],
        ["Promoteur", "⟦SPONSOR|Velmorance Pharma SAS⟧, 18 rue des Ateliers, ⟦POSTCODE|92130⟧ ⟦LOCATION|Issy-les-Moulineaux⟧"],
        ["Médicament expérimental", "⟦PRODUCT|VLM-2817⟧ (⟦PRODUCT|tirvoplatide⟧), comprimé pelliculé de 40 mg"],
        ["Numéro de l'essai dans l'UE", "⟦STUDY|2026-512345-21-00⟧"],
        ["Titre", "Étude de phase II, randomisée, en double aveugle, évaluant ⟦PRODUCT|tirvoplatide⟧ contre placebo chez des patients atteints d'⟦KEEP|insuffisance cardiaque à fraction d'éjection préservée⟧ (⟦KEEP|ICFEp⟧)"],
        ["Coordonnateur", f"{inv('Jean-Baptiste Petit')}, ⟦SITE|Hôpital Saint-Aurèle⟧, ⟦LOCATION|Lyon⟧"],
        ["Responsable médical du promoteur", "Dr ⟦PERSON|Élodie Strasser⟧, ⟦EMAIL|e.strasser@velmorance.example⟧, ⟦PHONE|01 99 00 41 27⟧"],
        ["Nombre de centres", "6 centres en France"],
    ])
    add_heading(doc, t, "1. Contexte", 1)
    paragraphs = [
        "L'⟦KEEP|insuffisance cardiaque à fraction d'éjection préservée⟧ représente environ la moitié des cas d'insuffisance cardiaque. Aucun traitement n'a démontré de bénéfice sur la mortalité dans cette population.",
        "⟦PRODUCT|VLM-2817⟧ est un inhibiteur sélectif développé par ⟦SPONSOR|Laboratoires Velmorance⟧. Les études de phase ⟦KEEP|I⟧ conduites en 2025 ont montré une bonne tolérance jusqu'à 120 mg par jour.",
        "Dans l'étude de phase Ib, un petit nombre de patients a présenté une hypotension orthostatique. Aucun ⟦KEEP|signe de Babinski⟧ ni symptôme neurologique n'a été rapporté.",
        "Le choix de la dose de 40 mg repose sur la modélisation pharmacocinétique présentée au comité scientifique de ⟦SPONSOR|Velmorance⟧ le ⟦DATE|3 mars 2026⟧.",
    ]
    for p in paragraphs:
        add_par(doc, t, p)
    add_heading(doc, t, "2. Objectifs et critères d'évaluation", 1)
    for p in [
        "Objectif principal : évaluer l'effet de ⟦PRODUCT|tirvoplatide⟧ sur la capacité d'effort, mesurée par le ⟦KEEP|test de marche de six minutes⟧, à la semaine 24.",
        "Objectifs secondaires : évolution du ⟦KEEP|NT-proBNP⟧, de la ⟦KEEP|FEVG⟧, de la ⟦KEEP|classification NYHA⟧ et de l'⟦KEEP|échelle de Borg⟧.",
        "⟦KEEP|Critère⟧ exploratoire : ⟦KEEP|score de Rankin modifié⟧ chez les patients ayant un antécédent d'accident vasculaire cérébral, et recherche d'une ⟦KEEP|maladie de Parkinson⟧ associée.",
    ]:
        add_par(doc, t, p)
    add_heading(doc, t, "3. Population", 1)
    for p in [
        "Patients âgés de 50 ans ou plus, en ⟦KEEP|classification NYHA⟧ II ou III, avec une ⟦KEEP|FEVG⟧ supérieure ou égale à 50 %, et un ⟦KEEP|BNP⟧ élevé.",
        "⟦KEEP|Critères⟧ de non-inclusion : traitement par ⟦KEEP|furosémide⟧ à plus de 80 mg par jour, insuffisance rénale sévère, grossesse.",
    ]:
        add_par(doc, t, p)
    add_heading(doc, t, "4. ⟦KEEP|Centres⟧ et investigateurs", 1)
    rows = [["Centre", "Ville", "Investigateur principal", "Co-investigateur"]]
    for s in SITES:
        rows.append([
            f"⟦SITE|{s[1]}⟧",
            f"⟦LOCATION|{s[2]}⟧",
            inv(s[4]),
            inv(s[5]) if s[5] else "–",
        ])
    add_table(doc, t, rows)
    add_heading(doc, t, "5. Calendrier", 1)
    for p in [
        "Premier patient inclus : ⟦DATE|1er février 2027⟧. Dernier patient inclus : ⟦DATE|30 septembre 2027⟧. Fin de l'étude : ⟦DATE|mars 2028⟧.",
        "Le protocole a été approuvé par le Comité de protection des personnes le ⟦DATE|douze novembre deux mille vingt-six⟧.",
        "Les visites ont lieu à J1, S4, ⟦KEEP|S12⟧ et ⟦KEEP|S24⟧, avec une fenêtre de plus ou moins trois jours.",
    ]:
        add_par(doc, t, p)
    add_heading(doc, t, "6. Statistiques", 1)
    filler = (
        "Le nombre de sujets nécessaires est de 120 patients, soit 60 par groupe, pour mettre en évidence une "
        "différence de 30 mètres au test de marche avec une puissance de 80 % et un risque alpha bilatéral de 5 %. "
        "L'analyse principale porte sur la population en intention de traiter."
    )
    for i in range(80):
        add_par(doc, t, f"6.{i + 1}. {filler}")
        if i % 10 == 4:
            add_par(doc, t, "Toute question méthodologique est adressée à ⟦SPONSOR|Velmorance Pharma⟧, département de biostatistique.")
    add_heading(doc, t, "7. ⟦KEEP|Signatures⟧", 1)
    add_par(doc, t, f"Pour le promoteur : M. ⟦PERSON|Laurent Ferrand-Valcourt⟧, ⟦KEEP|Président⟧. Pour les investigateurs : {inv('Jean-Baptiste Petit')}, coordonnateur.")
    add_par(doc, t, "Version 2.0 du ⟦DATE|14 octobre 2026⟧, remplaçant la version 1.0 du ⟦DATE|2 juin 2026⟧.")
    t.notes.append("Protocol version dates are DATE detections; the user may keep them in the review file (FR-36).")
    t.notes.append("E-mail addresses on the sponsor domain contain a denylist term: one EMAIL code is expected for the whole address (FR-70).")
    save_docx(doc, out / name)
    return t


def fragmentation_traps(out: Path, deny: dict[str, tuple[str, str, str]]) -> Truth:
    """Word document where sensitive strings are split or hidden in XML structures."""
    name = "word-fragmentation-traps.docx"
    t = Truth(name, deny)
    doc = new_document(
        t,
        "Note interne ⟦STUDY|VLM-2817-202⟧",
        "⟦PERSON|Élodie Strasser⟧",
        "⟦PERSON|Julien Maréchaux⟧",
    )
    set_company(doc, t, "⟦SPONSOR|Velmorance Pharma⟧")
    add_custom_property(doc, t, "StudyCode", "⟦STUDY|VLM-2817-202⟧")
    set_header_footer(doc, t, "Étude ⟦STUDY|PERSÉE⟧", "⟦SPONSOR|Velmorance Pharma⟧ – document de travail")
    add_par(doc, t, "Cas de fragmentation du texte Word (jeu de test fictif STUDY-99).")
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

    # Case 1: sponsor name split over three runs with different formatting.
    p = doc.add_paragraph("Cas 1. Promoteur : ")
    p.add_run("Vel")
    r = p.add_run("mor")
    r.bold = True
    p.add_run("ance Pharma")
    p.add_run(" assure le financement.")
    t.add("body", "SPONSOR", "Velmorance Pharma")

    # Case 2: study code split by spell-check marks.
    p = doc.add_paragraph("Cas 2. Code de l'étude : ")
    p.add_run("VLM-")
    p._p.append(parse_xml(f'<w:proofErr {nsdecls("w")} w:type="spellStart"/>'))
    p.add_run("2817")
    p._p.append(parse_xml(f'<w:proofErr {nsdecls("w")} w:type="spellEnd"/>'))
    p.add_run("-202.")
    t.add("body", "STUDY", "VLM-2817-202")

    # Case 3: investigator name in a hyperlink, e-mail address in its target.
    p = doc.add_paragraph("Cas 3. Contact : ")
    rid = doc.part.relate_to("mailto:marie.blanc@tilleuls-sante.example", RT.HYPERLINK, is_external=True)
    p._p.append(parse_xml(
        f'<w:hyperlink {nsdecls("w", "r")} r:id="{rid}"><w:r><w:rPr><w:rStyle w:val="Hyperlink"/></w:rPr>'
        "<w:t>Dr Marie</w:t></w:r><w:r><w:t xml:space=\"preserve\"> Blanc</w:t></w:r></w:hyperlink>"
    ))
    t.add("hyperlink", "INVESTIGATOR", "Marie Blanc")
    t.add("hyperlink-target", "EMAIL", "marie.blanc@tilleuls-sante.example")
    t.notes.append("Case 3: the hyperlink target is stored in word/_rels/document.xml.rels.")

    # Case 4: simple field and complex field.
    p = doc.add_paragraph("Cas 4. Champ simple : ")
    p._p.append(parse_xml(
        f'<w:fldSimple {nsdecls("w")} w:instr=" DOCPROPERTY Company \\* MERGEFORMAT ">'
        "<w:r><w:t>Velmorance Pharma</w:t></w:r></w:fldSimple>"
    ))
    p.add_run(" ; champ complexe : ")
    for xml in [
        '<w:r><w:fldChar w:fldCharType="begin"/></w:r>',
        '<w:r><w:instrText xml:space="preserve"> DOCPROPERTY StudyCode </w:instrText></w:r>',
        '<w:r><w:fldChar w:fldCharType="separate"/></w:r>',
        "<w:r><w:t>VLM-2817</w:t></w:r>",
        "<w:r><w:t>-202</w:t></w:r>",
        '<w:r><w:fldChar w:fldCharType="end"/></w:r>',
    ]:
        p._p.append(parse_xml(xml.replace("<w:r>", f'<w:r {nsdecls("w")}>', 1)))
    t.add("field", "SPONSOR", "Velmorance Pharma")
    t.add("field", "STUDY", "VLM-2817-202")

    # Case 5: tracked insertion and deletion, with an author attribute.
    p = doc.add_paragraph("Cas 5. Centre remplacé : ")
    p._p.append(parse_xml(
        f'<w:del {nsdecls("w")} w:id="101" w:author="Marie Blanc" w:date="2027-01-04T09:00:00Z">'
        '<w:r><w:delText>Clinique des Tilleuls</w:delText></w:r></w:del>'
    ))
    p._p.append(parse_xml(
        f'<w:ins {nsdecls("w")} w:id="102" w:author="Marie Blanc" w:date="2027-01-04T09:00:00Z">'
        "<w:r><w:t>Hôpital Saint-Aurèle</w:t></w:r></w:ins>"
    ))
    t.add("tracked-deletion", "SITE", "Clinique des Tilleuls")
    t.add("tracked-insertion", "SITE", "Hôpital Saint-Aurèle")
    t.add("revision-author", "INVESTIGATOR", "Marie Blanc", 2)

    # Case 6: a name split between a normal run and a tracked insertion.
    p = doc.add_paragraph("Cas 6. Co-investigateur : Dr ")
    p.add_run("Hugo Lemar")
    p._p.append(parse_xml(
        f'<w:ins {nsdecls("w")} w:id="103" w:author="Hugo Lemarchal" w:date="2027-01-04T09:00:00Z">'
        "<w:r><w:t>chal</w:t></w:r></w:ins>"
    ))
    t.add("body+tracked-insertion", "INVESTIGATOR", "Hugo Lemarchal")
    t.add("revision-author", "INVESTIGATOR", "Hugo Lemarchal")

    # Case 7: comment with sponsor name, author and initials of an investigator.
    p = doc.add_paragraph("Cas 7. Paragraphe commenté.")
    comment = doc.add_comment(p.runs, text="À valider avec Velmorance Pharma avant envoi.", author="Marie Blanc", initials="MB")
    comment._comment_elm.set(qn("w:date"), "2027-01-04T09:00:00Z")  # fixed date for reproducibility
    t.add("comments", "SPONSOR", "Velmorance Pharma")
    t.add("comment-author", "INVESTIGATOR", "Marie Blanc")
    t.notes.append("Case 7: comment initials 'MB' are an indirect identifier; expected to be replaced together with the author.")

    # Case 8: header and footer were set above.

    # Case 9: footnote mentioning the product.
    p = doc.add_paragraph("Cas 9. Produit cité en note")
    p._p.append(parse_xml(
        f'<w:r {nsdecls("w")}><w:rPr><w:vertAlign w:val="superscript"/></w:rPr>'
        '<w:footnoteReference w:id="1"/></w:r>'
    ))
    p.add_run(".")
    footnotes = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:footnotes xmlns:w="{w}">'
        '<w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote>'
        '<w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:r><w:continuationSeparator/></w:r></w:p></w:footnote>'
        '<w:footnote w:id="1"><w:p><w:r><w:footnoteRef/></w:r><w:r><w:t xml:space="preserve"> '
        "Données internes de VLM-2817, rapport de Velmorance du 12 mars 2026.</w:t></w:r></w:p></w:footnote>"
        "</w:footnotes>"
    )
    fpart = Part(
        PackURI("/word/footnotes.xml"),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml",
        footnotes.encode("utf-8"),
        doc.part.package,
    )
    doc.part.relate_to(fpart, RT.FOOTNOTES)
    t.add("footnotes", "PRODUCT", "VLM-2817")
    t.add("footnotes", "SPONSOR", "Velmorance")
    t.add("footnotes", "DATE", "12 mars 2026")

    # Case 10: text box (VML).
    p = doc.add_paragraph("Cas 10. Zone de texte : ")
    p._p.append(parse_xml(
        f'<w:r {nsdecls("w")} xmlns:v="urn:schemas-microsoft-com:vml"><w:pict>'
        '<v:shape id="TextBox1" type="#_x0000_t202" style="width:220pt;height:40pt">'
        "<v:textbox><w:txbxContent><w:p><w:r><w:t>Centre : Hôpital privé des Quatre-Vents</w:t></w:r></w:p>"
        "</w:txbxContent></v:textbox></v:shape></w:pict></w:r>"
    ))
    t.add("textbox", "SITE", "Hôpital privé des Quatre-Vents")

    # Case 11: bookmark in the middle of a word.
    p = doc.add_paragraph("Cas 11. Signet : ")
    p.add_run("Polyclinique de la ")
    p._p.append(parse_xml(f'<w:bookmarkStart {nsdecls("w")} w:id="7" w:name="site04"/>'))
    p.add_run("Brè")
    p._p.append(parse_xml(f'<w:bookmarkEnd {nsdecls("w")} w:id="7"/>'))
    p.add_run("de.")
    t.add("body", "SITE", "Polyclinique de la Brède")

    # Case 12: soft hyphen, no-break space, line break, typographic apostrophe.
    p = doc.add_paragraph("Cas 12. Variantes : tirvo­platide ; Pr Petit ; ")
    p.add_run("Clinique des")
    p.runs[-1].add_break()
    p.add_run("Tilleuls ; l’étude PERSEE ; VELMORANCE PHARMA.")
    t.add("body", "PRODUCT", "tirvoplatide")
    t.add("body", "INVESTIGATOR", "Pr Petit")
    t.add("body", "SITE", "Clinique des Tilleuls")
    t.add("body", "STUDY", "PERSEE")
    t.add("body", "SPONSOR", "Velmorance Pharma")
    t.notes.append("Case 12: the spellings in the file differ from the denylist (soft hyphen, no-break space, line break, upper case, no accent).")

    # Case 13: image with alternative text.
    doc.add_paragraph("Cas 13. Image avec texte de remplacement :")
    doc.add_picture(io.BytesIO(tiny_png()))
    docpr = doc.inline_shapes[0]._inline.docPr
    docpr.set("descr", "Logo Velmorance Pharma")
    docpr.set("name", "Logo VLM-2817")
    t.add("alt-text", "SPONSOR", "Velmorance Pharma")
    t.add("alt-text", "PRODUCT", "VLM-2817")

    # Case 14: common words that look like investigator names, to keep.
    p = add_par(doc, t, "Cas 14. Pièges : un fond ⟦KEEP|blanc⟧, un ⟦KEEP|petit⟧ nombre de visites, la chapelle ⟦KEEP|Sainte-Marie⟧, le ⟦KEEP|signe de Babinski⟧.")
    t.notes.append("Case 14: 'blanc', 'petit' and 'Sainte-Marie' shall not be replaced, although 'Marie Blanc' and 'Pr Petit' are denylist terms.")
    t.notes.append("Case 14: 'Sainte-Marie' is in no allowlist; it is kept after human review (the model may propose it, the reviewer rejects it; decision of 17/12/2026, anomaly #38).")
    save_docx(doc, out / name)
    return t


def patient_information(out: Path, deny: dict[str, tuple[str, str, str]], subj: dict[str, Any]) -> Truth:
    name = "patient-information-sheet.docx"
    t = Truth(name, deny)
    doc = new_document(t, "Note d'information ⟦STUDY|PERSÉE⟧", "⟦PERSON|Élodie Strasser⟧", "⟦INVESTIGATOR|Marie Blanc⟧")
    set_header_footer(doc, t, "⟦STUDY|VLM-2817-202⟧ – Note d'information et formulaire de consentement – version 1.1 du ⟦DATE|20/11/2026⟧", "Page de la note d'information – ⟦SPONSOR|Velmorance Pharma⟧")
    add_heading(doc, t, "Note d'information destinée au participant", 0)
    for p in [
        "Titre de la recherche : étude ⟦STUDY|PERSÉE⟧, évaluation de ⟦PRODUCT|tirvoplatide⟧ dans l'⟦KEEP|insuffisance cardiaque à fraction d'éjection préservée⟧.",
        "Promoteur : ⟦SPONSOR|Velmorance Pharma⟧, 18 rue des Ateliers, ⟦POSTCODE|92130⟧ ⟦LOCATION|Issy-les-Moulineaux⟧.",
        f"Investigateur principal : {inv('Marie Blanc')}, service de cardiologie, ⟦SITE|Clinique des Tilleuls⟧, ⟦ADDRESS|7 allée des Charmes⟧, ⟦POSTCODE|44000⟧ ⟦LOCATION|Nantes⟧. Téléphone : ⟦PHONE|02 61 91 23 45⟧.",
        "Madame, Monsieur, votre médecin vous propose de participer à une recherche portant sur un nouveau médicament, ⟦PRODUCT|VLM-2817⟧. Avant de prendre votre décision, il est important que vous lisiez attentivement ces pages.",
        "Cette recherche a reçu l'avis favorable du Comité de protection des personnes Île-de-France XII le ⟦DATE|12 novembre 2026⟧ et l'autorisation de l'⟦KEEP|ANSM⟧.",
        "Déroulement : quatre visites sur six mois. À chaque visite, un ⟦KEEP|test de marche de six minutes⟧ et une prise de sang pour doser le ⟦KEEP|NT-proBNP⟧ sont réalisés.",
        "Risques : les effets indésirables les plus fréquents observés avec ⟦PRODUCT|tirvoplatide⟧ sont des vertiges et une baisse de la tension artérielle.",
        "Vos données sont traitées par ⟦SPONSOR|Velmorance Pharma⟧. Vous pouvez exercer vos droits auprès du délégué à la protection des données : ⟦EMAIL|dpo@velmorance.example⟧.",
        f"En cas de question, vous pouvez contacter {inv('Hugo Lemarchal')} au ⟦PHONE|06 39 98 12 07⟧ ou par courriel à ⟦EMAIL|h.lemarchal@tilleuls-sante.example⟧.",
    ]:
        add_par(doc, t, p)
    add_heading(doc, t, "Formulaire de consentement", 1)
    birth = subj["birth"]
    add_table(doc, t, [
        ["Rubrique", "Renseignement"],
        ["Nom et prénom du participant", f"⟦PERSON|{subj['last'].upper()} {subj['first']}⟧"],
        ["Date de naissance", f"⟦DATE|{fr_date(birth)}⟧"],
        ["Numéro de sécurité sociale", f"⟦NIR|{nir(2, birth.year % 100, birth.month, '44', '999', '123')}⟧"],
        ["Adresse", f"⟦ADDRESS|12 rue du Moulin-Rouet⟧, ⟦POSTCODE|44300⟧ ⟦LOCATION|Nantes⟧"],
        ["Numéro de participant", f"⟦PATIENT|{subj['id']}⟧"],
        ["Date et signature du participant", f"⟦DATE|{fr_long(subj['inclusion'])}⟧"],
        ["Nom et signature de l'investigateur", inv("Marie Blanc")],
    ])
    add_par(doc, t, f"Fait à ⟦LOCATION|Nantes⟧, le ⟦DATE|{fr_long(subj['inclusion'])}⟧, en deux exemplaires.")
    save_docx(doc, out / name)
    return t


def investigator_agreement(out: Path, deny: dict[str, tuple[str, str, str]]) -> Truth:
    name = "investigator-agreement.docx"
    t = Truth(name, deny)
    doc = new_document(t, "Convention investigateur ⟦STUDY|VLM-2817-202⟧ – ⟦SITE|Polyclinique de la Brède⟧", "⟦PERSON|Sabine Orlhac⟧", "⟦PERSON|Sabine Orlhac⟧")
    set_company(doc, t, "⟦SPONSOR|Velmorance Pharma SAS⟧")
    set_header_footer(doc, t, "Convention unique – recherche à finalité commerciale – ⟦STUDY|VLM-2817-202⟧", "⟦SPONSOR|Velmorance Pharma⟧ / ⟦SITE|Polyclinique de la Brède⟧ – paraphes")
    add_heading(doc, t, "Convention relative à la mise en œuvre de la recherche ⟦STUDY|PERSÉE⟧", 0)
    for p in [
        "Entre les soussignés :",
        f"⟦SPONSOR|Velmorance Pharma SAS⟧, société par actions simplifiée au capital de 2 400 000 euros, immatriculée sous le numéro SIRET ⟦SIRET|{SIRET_SPONSOR}⟧, dont le siège est situé 18 rue des Ateliers, ⟦POSTCODE|92130⟧ ⟦LOCATION|Issy-les-Moulineaux⟧, représentée par M. ⟦PERSON|Laurent Ferrand-Valcourt⟧, Président, ci-après « le Promoteur »,",
        f"et la ⟦SITE|Polyclinique de la Brède⟧, ⟦ADDRESS|25 cours du Médoc⟧, ⟦POSTCODE|33000⟧ ⟦LOCATION|Bordeaux⟧, SIRET ⟦SIRET|{SIRET_SITE}⟧, représentée par Mme ⟦PERSON|Anne-Sophie Quintard⟧, directrice, ci-après « l'Établissement »,",
        f"et {inv('Thibault Arnaudet')}, cardiologue, numéro RPPS ⟦RPPS|{RPPS}⟧, ci-après « l'Investigateur principal ».",
        "Article 1 – Objet. La présente convention a pour objet de définir les conditions dans lesquelles l'Établissement réalise la recherche ⟦STUDY|VLM-2817-202⟧, numéro de l'essai dans l'UE ⟦STUDY|2026-512345-21-00⟧, portant sur ⟦PRODUCT|VLM-2817⟧ (⟦PRODUCT|tirvoplatide⟧).",
        "Article 2 – Durée. La convention prend effet à la date de sa dernière signature et prend fin le ⟦DATE|31 mars 2028⟧.",
        "Article 3 – Contreparties. Le Promoteur verse à l'Établissement 4 850 euros hors taxes par patient ayant terminé l'étude, selon l'annexe financière.",
        f"Article 4 – Paiement. Les sommes sont versées sur le compte ⟦IBAN|{IBAN_SITE}⟧ ouvert au nom de l'Établissement.",
        f"Article 5 – Confidentialité. L'Investigateur s'engage à ne pas divulguer les informations relatives à ⟦PRODUCT|VLM-2817⟧. Il désigne {inv('Inès Fourcadel')} comme co-investigatrice.",
        "Article 6 – Publication. Toute publication est soumise à ⟦SPONSOR|Velmorance Pharma⟧ au moins soixante jours avant sa soumission.",
    ]:
        add_par(doc, t, p)
    add_heading(doc, t, "Annexe financière", 1)
    add_table(doc, t, [
        ["Poste", "Montant (euros HT)", "Échéance"],
        ["Frais de mise en place", "2 000", "À la visite de mise en place, prévue le ⟦DATE|15/01/2027⟧"],
        ["Patient terminé", "4 850", "Trimestriel"],
        ["Échec de sélection", "350", "Trimestriel"],
        ["Archivage", "600", "À la clôture"],
    ])
    add_heading(doc, t, "Signatures", 1)
    add_table(doc, t, [
        ["Pour le Promoteur", "Pour l'Établissement", "L'Investigateur principal"],
        ["M. ⟦PERSON|Laurent Ferrand-Valcourt⟧, le ⟦DATE|8 janvier 2027⟧", "Mme ⟦PERSON|Anne-Sophie Quintard⟧, le ⟦DATE|11 janvier 2027⟧", f"{inv('Thibault Arnaudet')}, le ⟦DATE|11 janvier 2027⟧"],
    ])
    t.notes.append("SIRET, IBAN and RPPS numbers carry valid check keys (FR-68).")
    save_docx(doc, out / name)
    return t


def monitoring_visit_report(out: Path, deny: dict[str, tuple[str, str, str]], subjects: list[dict[str, Any]]) -> Truth:
    # The file name itself contains the study code (FR-41, FR-62).
    name = "VLM-2817-202_monitoring-visit-report_site03.docx"
    t = Truth(name, deny)
    t.add("filename", "STUDY", "VLM-2817-202")
    site = SITES[2]
    subs = [s for s in subjects if s["site"][0] == "03"]
    doc = new_document(t, "Rapport de visite de monitoring – ⟦SITE|CC Val-Fleuri⟧", "⟦PERSON|Julien Maréchaux⟧", "⟦PERSON|Julien Maréchaux⟧")
    set_company(doc, t, "⟦SPONSOR|Velmorance Pharma⟧")
    set_header_footer(doc, t, "⟦STUDY|VLM-2817-202⟧ – Rapport de visite de suivi n° 3", "⟦SPONSOR|Velmorance Pharma⟧ – Confidentiel")
    add_heading(doc, t, "Rapport de visite de monitoring sur site", 0)
    add_table(doc, t, [
        ["Rubrique", "Information"],
        ["Étude", "⟦STUDY|VLM-2817-202⟧ (⟦STUDY|PERSÉE⟧)"],
        ["Centre", f"03 – {site_m(site)}"],
        ["Date de la visite", "⟦DATE|mardi 18 mai 2027⟧"],
        ["Attaché de recherche clinique", "⟦PERSON|Julien Maréchaux⟧, ⟦EMAIL|j.marechaux@velmorance.example⟧"],
        ["Personnes rencontrées", f"{inv('Claire Vasseur-Morin')} ; Mme ⟦PERSON|Nadia Ouellou⟧, infirmière de recherche ; M. ⟦PERSON|Kevin Rastoul⟧, pharmacien"],
    ])
    add_heading(doc, t, "1. Inclusions", 1)
    rows = [["N° participant", "Initiales", "Date de naissance", "Date d'inclusion", "Statut"]]
    for s in subs:
        rows.append([f"⟦PATIENT|{s['id']}⟧", f"⟦INITIALS|{s['initials']}⟧", f"⟦DATE|{fr_date(s['birth'])}⟧", f"⟦DATE|{fr_date(s['inclusion'])}⟧", "En cours"])
    add_table(doc, t, rows)
    t.notes.append("E-mail addresses on the sponsor domain contain a denylist term: one EMAIL code is expected for the whole address (FR-70).")
    s0, s1 = subs[0], subs[1]
    add_heading(doc, t, "2. Vérification des données sources", 1)
    for p in [
        f"Participant ⟦PATIENT|{s0['id']}⟧ : le dossier médical mentionne une hospitalisation au CHU de ⟦LOCATION|Toulouse⟧ du ⟦DATE|3 au 9 avril 2027⟧, non saisie dans le cahier d'observation. {'Mme' if s0['sex'] == 'F' else 'M.'} ⟦PERSON|{s0['first']} {s0['last']}⟧ a été vue par le Dr ⟦PERSON|Rémi Castaing⟧, cardiologue de ville.",
        f"Participant ⟦PATIENT|{s1['id']}⟧, ⟦AGE|{2027 - s1['birth'].year} ans⟧ : la date de naissance du dossier (⟦DATE|{fr_long(s1['birth'])}⟧) diffère de celle du cahier d'observation. Correction demandée.",
        "Le ⟦KEEP|signe de Babinski⟧ est noté négatif à chaque visite ; aucune ⟦KEEP|maladie de Parkinson⟧ n'est rapportée.",
        "Le score de la ⟦KEEP|classification NYHA⟧ et l'⟦KEEP|échelle de Borg⟧ sont correctement reportés.",
    ]:
        add_par(doc, t, p)
    add_heading(doc, t, "3. Médicament expérimental", 1)
    add_par(doc, t, "Comptabilité de ⟦PRODUCT|VLM-2817⟧ conforme. Un écart de température a été relevé le ⟦DATE|2027-05-02⟧ : excursion à 27 °C pendant 40 minutes, signalée à ⟦SPONSOR|Velmorance Pharma⟧.")
    add_heading(doc, t, "4. Déviations et actions", 1)
    add_table(doc, t, [
        ["N°", "Constat", "Responsable", "Échéance"],
        ["1", f"Hospitalisation de ⟦PATIENT|{s0['id']}⟧ à déclarer comme événement indésirable grave", inv("Claire Vasseur-Morin"), "⟦DATE|21/05/2027⟧"],
        ["2", "Mettre à jour le registre de délégation", "Mme ⟦PERSON|Nadia Ouellou⟧", "⟦DATE|15 juin 2027⟧"],
        ["3", "Transmettre le relevé de température au promoteur", "M. ⟦PERSON|Kevin Rastoul⟧", "⟦DATE|25 mai 2027⟧"],
    ])
    add_par(doc, t, "Prochaine visite prévue le ⟦DATE|mercredi seize juin deux mille vingt-sept⟧. Contact du centre : ⟦PHONE|05 36 49 88 10⟧.")
    save_docx(doc, out / name)
    return t


def interim_monitoring_report(out: Path, deny: dict[str, tuple[str, str, str]], subjects: list[dict[str, Any]]) -> Truth:
    name = "interim-monitoring-report.docx"
    t = Truth(name, deny)
    doc = new_document(t, "Rapport intermédiaire de monitoring ⟦STUDY|VLM-2817-202⟧", "⟦PERSON|Élodie Strasser⟧", "⟦PERSON|Élodie Strasser⟧")
    set_company(doc, t, "⟦SPONSOR|Velmorance Pharma⟧")
    set_header_footer(doc, t, "⟦STUDY|PERSÉE⟧ – Rapport intermédiaire n° 1 – période du ⟦DATE|01/02/2027⟧ au ⟦DATE|30/06/2027⟧", "⟦SPONSOR|Velmorance Pharma⟧ – usage interne")
    add_heading(doc, t, "Rapport intermédiaire de monitoring", 0)
    add_par(doc, t, "Ce rapport présente l'avancement de l'étude ⟦STUDY|VLM-2817-202⟧ au ⟦DATE|30 juin 2027⟧, établi par ⟦PERSON|Élodie Strasser⟧ pour le comité de pilotage de ⟦SPONSOR|Velmorance Pharma⟧.")
    add_heading(doc, t, "1. Recrutement par centre", 1)
    rows = [["Centre", "Investigateur principal", "Patients inclus", "Visites de suivi", "Déviations majeures"]]
    for s in SITES:
        n = sum(1 for x in subjects if x["site"][0] == s[0])
        rows.append([f"{s[0]} – ⟦SITE|{s[1]}⟧", inv(s[4]), str(n), str(2 + int(s[0]) % 3), str(int(s[0]) % 2)])
    add_table(doc, t, rows)
    add_heading(doc, t, "2. Faits marquants par centre", 1)
    for p in [
        f"Centre 01 ({site_m(SITES[0])}) : recrutement rapide. {inv('Marie Blanc')} demande un second réfrigérateur pour ⟦PRODUCT|tirvoplatide⟧.",
        f"Centre 02 ({site_m(SITES[1])}) : départ de {inv('Sofiane Belkadi')} le ⟦DATE|31 mai 2027⟧, remplacé par le Dr ⟦PERSON|Yann Kerbrat⟧ à compter du ⟦DATE|1er juin 2027⟧.",
        f"Centre 03 ({site_m(SITES[2])}) : une hospitalisation non déclarée (participant ⟦PATIENT|202-03-001⟧) ; action corrective en cours.",
        f"Centre 04 ({site_m(SITES[3])}) : convention signée le ⟦DATE|11 janvier 2027⟧ ; aucun constat.",
        f"Centre 05 ({site_m(SITES[4])}) : {inv('Olivier Delahaye-Kervran')} signale un retard de saisie de trois semaines.",
        f"Centre 06 ({site_m(SITES[5])}) : audit du promoteur prévu le ⟦DATE|7 septembre 2027⟧ ; {inv('Mathieu Grandval')} est le contact.",
    ]:
        add_par(doc, t, p)
    add_heading(doc, t, "3. Qualité des données", 1)
    add_par(doc, t, "Taux de requêtes ouvertes : 4,2 %. Les écarts les plus fréquents concernent le ⟦KEEP|test de marche de six minutes⟧ et la ⟦KEEP|FEVG⟧.")
    add_par(doc, t, "Diffusion : ⟦PERSON|Laurent Ferrand-Valcourt⟧, ⟦PERSON|Élodie Strasser⟧, ⟦PERSON|Julien Maréchaux⟧ ; copie au coordonnateur, " + inv("Jean-Baptiste Petit") + ".")
    save_docx(doc, out / name)
    return t


def site_list_xlsx(out: Path, deny: dict[str, tuple[str, str, str]]) -> Truth:
    name = "site-list.xlsx"
    t = Truth(name, deny)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = t.plain("Centres ⟦STUDY|VLM-2817-202⟧", "sheet-name")
    header = ["N°", "Centre", "Ville", "Investigateur principal", "Courriel", "Téléphone", "Ouverture", "Inclus", "Notes"]
    ws.append(header)
    phones = ["02 61 91 23 45", "04 65 71 30 02", "05 36 49 88 10", "05 36 49 12 77", "03 53 01 44 90", "03 53 01 67 21"]
    for i, s in enumerate(SITES):
        first, last = s[4].split(" ", 1)
        email = f"{first[0].lower()}.{last.lower().replace(' ', '')}@{['tilleuls-sante', 'st-aurele', 'valfleuri', 'labrede', 'belle-rive', 'quatrevents'][i]}.example"
        email = email.replace("é", "e").replace("è", "e")
        opened = dt.date(2027, 1, 18) + dt.timedelta(days=9 * i)
        row = [
            s[0],
            f"⟦SITE|{s[1]}⟧",
            f"⟦LOCATION|{s[2]}⟧",
            inv(s[4]),
            f"⟦EMAIL|{email}⟧",
            f"⟦PHONE|{phones[i]}⟧",
            opened,
            [7, 7, 5, 7, 5, 5][i],
            "Audit prévu" if s[0] == "06" else "",
        ]
        cells = []
        for v in row:
            if isinstance(v, str):
                cells.append(t.plain(v, "cells"))
            else:
                cells.append(v)
        ws.append(cells)
        t.add("cells", "DATE", fr_date(opened))
        t.entities[("cells", "DATE", fr_date(opened))]["note"] = "Stored as an Excel date serial number, displayed as DD/MM/YYYY."
        ws.cell(row=ws.max_row, column=7).number_format = "DD/MM/YYYY"
    t.notes.append("Opening dates are stored as Excel date serial numbers, shown as DD/MM/YYYY; the expected value is given in that display format.")
    ws.append([])
    ws.append(["Total", t.plain('=CONCATENATE("Étude ","⟦STUDY|VLM-2817-202⟧")', "formulas"), None, None, None, None, None, "=SUM(H2:H7)"])
    ws.column_dimensions["I"].hidden = True
    ws["B2"].comment = Comment(t.plain("Contact ARC : ⟦PERSON|Julien Maréchaux⟧", "comments"), t.plain("⟦PERSON|Julien Maréchaux⟧", "comment-author"))
    ws["D4"].comment = Comment(t.plain("⟦INVESTIGATOR|Dr Vasseur-Morin⟧ en congé du ⟦DATE|12/07/2027⟧ au ⟦DATE|02/08/2027⟧", "comments"), "Secretum test")
    ws.oddHeader.center.text = t.plain("⟦SPONSOR|Velmorance Pharma⟧ – confidentiel", "header")
    ws.oddFooter.left.text = t.plain("Liste des centres ⟦STUDY|PERSÉE⟧", "footer")
    hidden = wb.create_sheet("Contacts promoteur")
    hidden.sheet_state = "hidden"
    hidden.append(["Rôle", "Nom", "Courriel", "Téléphone"])
    for role, person, mail, tel in [
        ("Responsable médical", "Élodie Strasser", "e.strasser@velmorance.example", "01 99 00 41 27"),
        ("ARC", "Julien Maréchaux", "j.marechaux@velmorance.example", "06 39 98 55 03"),
        ("Juriste", "Sabine Orlhac", "s.orlhac@velmorance.example", "01 99 00 41 80"),
    ]:
        hidden.append([role, t.plain(f"⟦PERSON|{person}⟧", "hidden-sheet"), t.plain(f"⟦EMAIL|{mail}⟧", "hidden-sheet"), t.plain(f"⟦PHONE|{tel}⟧", "hidden-sheet")])
    wb.defined_names["Liste_Velmorance"] = DefinedName("Liste_Velmorance", attr_text=f"'{ws.title}'!$A$1:$H$7")
    t.add("defined-names", "SPONSOR", "Velmorance")
    t.add("defined-names", "STUDY", "VLM-2817-202")  # the sheet name inside the reference
    wb.properties.creator = t.plain("⟦PERSON|Élodie Strasser⟧", "properties")
    wb.properties.lastModifiedBy = t.plain("⟦PERSON|Julien Maréchaux⟧", "properties")
    wb.properties.title = t.plain("Liste des centres ⟦STUDY|VLM-2817-202⟧", "properties")
    wb.properties.created = FIXED_TIME
    wb.properties.modified = FIXED_TIME
    path = out / name
    wb.save(str(path))
    normalise_zip(path)
    t.notes.append("Sheet 'Contacts promoteur' is hidden; column I is hidden; cell B9 holds text inside a formula.")
    return t


def subject_listing(out: Path, deny: dict[str, tuple[str, str, str]], subjects: list[dict[str, Any]]) -> list[Truth]:
    comments = [
        "RAS",
        "Vu par ⟦INVESTIGATOR|Dr Blanc⟧ le {d}",
        "Appel de la fille de la patiente au ⟦PHONE|06 39 98 70 14⟧",
        "Hospitalisé à ⟦SITE|Hôpital Saint-Aurèle⟧ du {d} au {d2}",
        "Douleur thoracique, ⟦KEEP|BNP⟧ à 450 pg/ml",
        "Vit seule à ⟦LOCATION|Villeurbanne⟧, aide de M. ⟦PERSON|Patrick Sorbier⟧",
        "Traitement par ⟦KEEP|furosémide⟧ 40 mg",
    ]
    truths = []
    for fname, enc, delim in [("subject-listing-utf8.csv", "utf-8", ","), ("subject-listing-cp1252.csv", "cp1252", ";")]:
        t = Truth(fname, deny)
        buf = io.StringIO()
        wr = csv.writer(buf, delimiter=delim, quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
        wr.writerow(["SUBJID", "SITEID", "NOM", "PRENOM", "SEXE", "DATNAIS", "DATINCL", "COMMENTAIRE"])
        for i, s in enumerate(subjects):
            d = s["inclusion"] + dt.timedelta(days=30)
            c = comments[i % len(comments)].replace("{d}", f"⟦DATE|{fr_date(d)}⟧").replace("{d2}", f"⟦DATE|{fr_date(d + dt.timedelta(days=4))}⟧")
            row = [
                f"⟦PATIENT|{s['id']}⟧",
                s["site"][0],
                f"⟦PERSON|{s['last'].upper()}⟧",
                f"⟦PERSON|{s['first']}⟧",
                s["sex"],
                f"⟦DATE|{s['birth'].isoformat()}⟧",
                f"⟦DATE|{s['inclusion'].isoformat()}⟧",
                c,
            ]
            wr.writerow([t.plain(v, "cells") for v in row])
        (out / fname).write_bytes(buf.getvalue().encode(enc))
        t.notes.append(f"Encoding {enc}, delimiter {delim!r}, CRLF line endings. In v1.0 every cell is processed as free text (Q1).")
        t.notes.append("NOM and PRENOM are separate cells: the last name alone shall be detected as PERSON.")
        truths.append(t)
    return truths


def narratives(out: Path, deny: dict[str, tuple[str, str, str]], subj: dict[str, Any]) -> list[Truth]:
    text = [
        "Narratif d'événement indésirable grave – étude ⟦STUDY|VLM-2817-202⟧",
        "",
        f"Participant ⟦PATIENT|{subj['id']}⟧, femme de ⟦AGE|{2027 - subj['birth'].year} ans⟧, née le ⟦DATE|{fr_long(subj['birth'])}⟧, incluse le ⟦DATE|{fr_date(subj['inclusion'])}⟧ au {site_m(subj['site'])}.",
        "",
        "Le ⟦DATE|vendredi 9 avril 2027⟧, la patiente a présenté une dyspnée de repos. Elle a été adressée aux urgences par son médecin traitant, le Dr ⟦PERSON|Rémi Castaing⟧ (⟦PHONE|+33 5 36 49 21 08⟧).",
        "À l'admission, ⟦KEEP|NT-proBNP⟧ à 3 200 pg/ml, ⟦KEEP|FEVG⟧ à 55 %, ⟦KEEP|classification NYHA⟧ IV. Le ⟦KEEP|signe de Babinski⟧ était absent.",
        "Le traitement par ⟦PRODUCT|tirvoplatide⟧ a été interrompu le ⟦DATE|dix avril deux mille vingt-sept⟧ puis repris le ⟦DATE|20/04/2027⟧.",
        f"L'investigateur, {inv(subj['site'][4])}, juge l'événement non lié à ⟦PRODUCT|VLM-2817⟧. Le promoteur, ⟦SPONSOR|Velmorance Pharma⟧, a été informé le ⟦DATE|12.04.2027⟧.",
        "Évolution favorable ; sortie au domicile, ⟦ADDRESS|3 impasse des Glycines⟧, ⟦POSTCODE|31500⟧ ⟦LOCATION|Toulouse⟧, le ⟦DATE|16/04/2027⟧ (date de sortie dans le résumé anglais : ⟦DATE|April 16, 2027⟧).",
    ]
    truths = []
    t = Truth("ae-narrative.txt", deny)
    body = "\n".join(t.plain(line, "text") for line in text) + "\n"
    (out / "ae-narrative.txt").write_text(body, encoding="utf-8", newline="\n")
    truths.append(t)

    t = Truth("ae-narrative.md", deny)
    md = ["# " + text[0], ""] + text[2:] + [
        "",
        "## Chronologie",
        "",
        "| Date | Événement |",
        "| --- | --- |",
        "| ⟦DATE|09/04/2027⟧ | Admission aux urgences de ⟦LOCATION|Toulouse⟧ |",
        "| ⟦DATE|10/04/2027⟧ | Arrêt de ⟦PRODUCT|tirvoplatide⟧ |",
        "| ⟦DATE|16/04/2027⟧ | Sortie |",
        "",
        # A title alone was proposed as a place on the reference Mac (anomaly #59).
        "Rédigé par ⟦PERSON|Nadia Ouellou⟧ pour " + inv(subj["site"][4]).replace("Dr ", "⟦KEEP|Dr⟧ ", 1) + ".",
    ]
    body = "\n".join(t.plain(line, "text") for line in md) + "\n"
    (out / "ae-narrative.md").write_text(body, encoding="utf-8", newline="\n")
    truths.append(t)
    return truths


def restore_case(out: Path, exp: Path) -> None:
    """A neutralised text, a model answer with altered codes, and the expected restore result."""
    mapping = {
        "{SPONSOR}": "Velmorance Pharma",
        "{PRODUCT_0001}": "VLM-2817",
        "{PRODUCT_0002}": "tirvoplatide",
        "{STUDY_0001}": "VLM-2817-202",
        "{SITE_01}": "Clinique des Tilleuls",
        "{SITE_02}": "Hôpital Saint-Aurèle",
        "{SITE_03}": "Centre cardiologique du Val-Fleuri",
        "{SITE_04}": "Polyclinique de la Brède",
        "{INVESTIGATOR_01}": "Marie Blanc",
        "{INVESTIGATOR_02}": "Hugo Lemarchal",
        "{INVESTIGATOR_03}": "Jean-Baptiste Petit",
        "{DATE_0001}": "1er février 2027",
    }
    neutralised = (
        "# Synopsis {STUDY_0001}\n\n"
        "Promoteur : {SPONSOR}. Produit : {PRODUCT_0001} ({PRODUCT_0002}).\n"
        "Coordonnateur : Pr {INVESTIGATOR_03}, {SITE_02}.\n"
        "Centres : {SITE_01} (Dr {INVESTIGATOR_01}, Dr {INVESTIGATOR_02}), {SITE_02}, {SITE_03}, {SITE_04}.\n"
        "Premier patient inclus : {DATE_0001}.\n"
    )
    returned = (
        "## Résumé de l'étude {STUDY_0001}\n\n"
        "L'étude, promue par {SPONSOR}, évalue {PRODUCT_0002} ({PRODUCT_0001}). "
        "Elle est coordonnée par le Pr {INVESTIGATOR_03} au {SITE_2}. "
        "Les autres centres sont {Site_01}, { SITE_03 }, {CENTRE_04} et {SITE_07}. "
        "L'investigatrice du centre 1 est le Dr INVESTIGATOR_01}. "
        "Le premier patient est attendu le {DATE_0001}.\n"
    )
    restored = (
        "## Résumé de l'étude VLM-2817-202\n\n"
        "L'étude, promue par Velmorance Pharma, évalue tirvoplatide (VLM-2817). "
        "Elle est coordonnée par le Pr Jean-Baptiste Petit au {SITE_2}. "
        "Les autres centres sont {Site_01}, { SITE_03 }, {CENTRE_04} et {SITE_07}. "
        "L'investigatrice du centre 1 est le Dr INVESTIGATOR_01}. "
        "Le premier patient est attendu le 1er février 2027.\n"
    )
    rdir = out / "restore"
    rdir.mkdir(exist_ok=True)
    (rdir / "neutralised.md").write_text(neutralised, encoding="utf-8", newline="\n")
    (rdir / "returned.md").write_text(returned, encoding="utf-8", newline="\n")
    (rdir / "mapping.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    expected = {
        "file": "restore/returned.md",
        "study": "STUDY-99",
        "fictitious": True,
        "expected_restored_text": restored,
        "restored": {"{STUDY_0001}": 1, "{SPONSOR}": 1, "{PRODUCT_0001}": 1, "{PRODUCT_0002}": 1, "{INVESTIGATOR_03}": 1, "{DATE_0001}": 1},
        "anomalies": [
            {"kind": "altered", "found": "{SITE_2}", "likely_code": "{SITE_02}", "reason": "number changed (2 digits expected)"},
            {"kind": "altered", "found": "{Site_01}", "likely_code": "{SITE_01}", "reason": "case changed"},
            {"kind": "altered", "found": "{ SITE_03 }", "likely_code": "{SITE_03}", "reason": "spaces inserted"},
            {"kind": "altered", "found": "{CENTRE_04}", "likely_code": "{SITE_04}", "reason": "category translated"},
            {"kind": "altered", "found": "INVESTIGATOR_01}", "likely_code": "{INVESTIGATOR_01}", "reason": "opening brace lost"},
            {"kind": "unknown", "found": "{SITE_07}", "reason": "code not in the mapping table"},
            {"kind": "missing", "code": "{INVESTIGATOR_02}", "reason": "present in the neutralised file, absent from the returned text"},
        ],
        "notes": [
            "Altered codes are reported and left as they are, never restored by guess (FR-23).",
            "{SITE_02}, {SITE_03} and {SITE_04} are not reported as missing because an altered form of each is found; {SITE_01} likewise.",
        ],
    }
    (exp / "restore-returned.json").write_text(json.dumps(expected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------
# Performance files (generated on demand, never committed)
# --------------------------------------------------------------------------


def performance_files(out: Path) -> None:
    pdir = out / "perf"
    pdir.mkdir(exist_ok=True)
    rng = random.Random(SEED)
    doc = Document()
    para = (
        "Le Dr Marie Blanc (Clinique des Tilleuls, Nantes) a revu le dossier du participant 202-01-{n:03d} le {d}. "
        "Le traitement par tirvoplatide (VLM-2817) est poursuivi selon le protocole VLM-2817-202 de Velmorance Pharma. "
        "Le test de marche de six minutes est stable et la FEVG reste supérieure à 50 %."
    )
    for i in range(300 * 12):  # about 12 paragraphs per page
        d = dt.date(2027, 1, 1) + dt.timedelta(days=rng.randint(0, 500))
        doc.add_paragraph(para.format(n=i % 999 + 1, d=fr_date(d)))
        if i % 12 == 11:
            doc.add_page_break()
    path = pdir / "perf-300-pages.docx"
    doc.save(str(path))
    normalise_zip(path)
    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet("data")
    ws.append([f"COL{c:03d}" for c in range(200)])
    for r in range(100_000):
        row: list[Any] = [f"202-{r % 6 + 1:02d}-{r % 999 + 1:03d}", f"{(r * 7) % 28 + 1:02d}/0{r % 9 + 1}/2027"]
        row += [r * c % 1000 for c in range(2, 199)]
        row.append("Vu par Dr Blanc" if r % 50 == 0 else "RAS")
        ws.append(row)
    path = pdir / "perf-100k-rows.xlsx"
    wb.save(str(path))
    normalise_zip(path)


# --------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", type=Path)
    parser.add_argument("--perf", action="store_true", help="also generate the large performance files")
    args = parser.parse_args()
    out: Path = args.output
    src = out / "source"
    exp = out / "expected"
    src.mkdir(parents=True, exist_ok=True)
    exp.mkdir(parents=True, exist_ok=True)

    deny = load_denylist(HERE / "lists" / "denylist.txt")
    rng = random.Random(SEED)
    subjects = make_subjects(rng)
    s03 = next(s for s in subjects if s["site"][0] == "03" and s["sex"] == "F")
    s01 = next(s for s in subjects if s["sex"] == "F")

    truths: list[Truth] = [
        protocol_synopsis(src, deny),
        fragmentation_traps(src, deny),
        patient_information(src, deny, s01),
        investigator_agreement(src, deny),
        monitoring_visit_report(src, deny, subjects),
        interim_monitoring_report(src, deny, subjects),
        site_list_xlsx(src, deny),
        *subject_listing(src, deny, subjects),
        *narratives(src, deny, s03),
    ]
    for t in truths:
        t.dump(exp / f"{t.file_name}.json")
    restore_case(src, exp)
    if args.perf:
        performance_files(out)


if __name__ == "__main__":
    main()
