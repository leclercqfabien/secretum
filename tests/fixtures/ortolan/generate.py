# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Generate the third fictitious study of the STUDY-99 test set: a medical device CIP.

The document is a clinical investigation plan (CIP) of an invented wearable
tibial nerve stimulator, laid out under the section headings of Annex A of
ISO 14155. Every sentence was written for this test set: no text is taken or
paraphrased from the standard, from a public register or from any real plan.
Every organisation, product, study, site, person, address, number and date is
invented. Any resemblance to a real organisation, product or person is
coincidental.

Usage:
    python generate.py OUTPUT_DIR      # writes OUTPUT_DIR/source and OUTPUT_DIR/expected

The output is deterministic: two executions give byte-identical files. The
helpers and the inline markup (⟦CATEGORY|value⟧, ⟦KEEP|value⟧) are those of
the STUDY-99 generator, ../generate.py.
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path
from typing import Any

from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True  # no __pycache__ next to the STUDY-99 generator
_spec = importlib.util.spec_from_file_location("study99_generate", HERE.parent / "study99" / "generate.py")
assert _spec is not None and _spec.loader is not None
base: Any = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)
# TERM values (CRO name, firmware code name) come from this study's denylist.
base.DENYLIST_CATEGORIES.add("TERM")
base.SPECIAL["SIREN"] = ("ID", "SIREN (FR-68).")

Truth = base.Truth
add_par = base.add_par
add_heading = base.add_heading
add_table = base.add_table

FILE_NAME = "protocol-cip.docx"
PARTICIPANT_PATTERN = "301-NN-NNN"

# --------------------------------------------------------------------------
# Fictitious study data
# --------------------------------------------------------------------------

SIREN_SPONSOR = base.luhn_complete("00012345")
SIRET_SPONSOR = base.group_siret(base.luhn_complete(SIREN_SPONSOR + "0001"))
SIREN_SPONSOR_GROUPED = f"{SIREN_SPONSOR[:3]} {SIREN_SPONSOR[3:6]} {SIREN_SPONSOR[6:]}"
RPPS_COORDINATOR = base.luhn_complete("1099912345")

# Marked spans used throughout the text.
SP = "⟦SPONSOR|Pellavane Medical⟧"
SPS = "⟦SPONSOR|Pellavane Medical SAS⟧"
SPX = "⟦SPONSOR|Pellavane⟧"
DEV = "⟦PRODUCT|TIBRAVIA⟧"
CODE = "⟦PRODUCT|PLV-TS4⟧"
ELEC = "⟦PRODUCT|SURALINK⟧"
APP = "⟦PRODUCT|MICTEO⟧"
STUDY = "⟦STUDY|PLV-TS4-301⟧"
ACR = "⟦STUDY|ORTOLAN⟧"
IDRCB = "⟦STUDY|2027-A00418-52⟧"
CIV = "⟦STUDY|CIV-27-03-048211⟧"
PILOT = "⟦STUDY|PLV-TS3-101⟧"
PILOTA = "⟦STUDY|PINSON⟧"
CRO = "⟦TERM|Castelrive Clinical Research⟧"
CROX = "⟦TERM|Castelrive⟧"
FW = "⟦TERM|LORIOT⟧"
OAB = "⟦KEEP|overactive bladder⟧"
OABX = "⟦KEEP|OAB⟧"
DIARY = "⟦KEEP|bladder diary⟧"
TIB = "⟦KEEP|tibial nerve⟧"
KEGEL = "⟦KEEP|Kegel exercises⟧"
VALSALVA = "⟦KEEP|Valsalva manoeuvre⟧"
FOLEY = "⟦KEEP|Foley catheter⟧"
ISO = "⟦KEEP|ISO 14155⟧"
RISKISO = "⟦KEEP|ISO 14971⟧"
MEDDRA = "⟦KEEP|MedDRA⟧"
PAGE = "⟦KEEP|page⟧"

# Site code, name, city, postcode, street address, principal investigator, sub-investigator,
# investigator e-mail, site telephone.
SITES = [
    ("10", "Centre hospitalier Sainte-Ombeline", "Rennes", "35200", "14 allée des Guimauves",
     "Armelle Quintaval", "Bastien Morvillers", "a.quintaval@ste-ombeline.example", "02 61 91 37 40"),
    ("11", "Clinique urologique des Hauts-Prés", "Dijon", "21000", "3 rue du Docteur-Fargemont",
     "Noémie Kerjean-Duprat", None, "n.kerjean@hauts-pres.example", "03 53 01 22 81"),
    ("12", "Hôpital privé du Grand-Ormeau", "Angers", "49100", "52 boulevard des Ondines",
     "Raphaël Sauvignac", "Clémence Page", "r.sauvignac@grand-ormeau.example", "02 61 91 58 12"),
    ("13", "Institut pelvien de Valcourt", "Montpellier", "34000", "9 impasse des Tisserands-Bleus",
     "Hortense Lavaudieu", None, "h.lavaudieu@ipvalcourt.example", "04 65 71 09 33"),
    ("14", "Groupe hospitalier Sainte-Isaure", "Tours", "37100", "27 quai des Mésanges",
     "Yanis Bekhoucha", "Mathilde Kegel", "y.bekhoucha@gh-isaure.example", "02 61 91 74 06"),
    ("15", "Polyclinique de la Croix-Verdière", "Limoges", "87000", "61 avenue des Glycines-Hautes",
     "Lucas Ferrabouc", None, "l.ferrabouc@croix-verdiere.example", "05 36 49 81 15"),
]  # fmt: skip
TITLES = {"Armelle Quintaval": "Pr"}


def inv(name: str) -> str:
    return f"{TITLES.get(name, 'Dr')} ⟦INVESTIGATOR|{name}⟧"


def site(code: str) -> str:
    return f"⟦SITE|{next(s for s in SITES if s[0] == code)[1]}⟧"


def city(code: str) -> str:
    return f"⟦LOCATION|{next(s for s in SITES if s[0] == code)[2]}⟧"


def person(name: str) -> str:
    return f"⟦PERSON|{name}⟧"


def date(text: str) -> str:
    return f"⟦DATE|{text}⟧"


COORD = inv("Armelle Quintaval")
MEDICAL = person("Ophélie Danjou-Marceau")
CPM = person("Kévin Trébuchet")
STAT = person("Inès Varoquier")
VIGIL = person("Lorraine Abiven")
CEO = person("Gaspard Molinié-Roche")
CROLEAD = person("Théo Lambrecht")
SPONSOR_ADDRESS = "⟦ADDRESS|8 rue des Cerisiers-Gris⟧, ⟦POSTCODE|69007⟧ ⟦LOCATION|Lyon⟧"
CRO_ADDRESS = "⟦ADDRESS|40 cours des Tanneurs-Neufs⟧, ⟦POSTCODE|33300⟧ ⟦LOCATION|Bordeaux⟧"
V3 = date("9 March 2027")


# --------------------------------------------------------------------------
# Word parts that the STUDY-99 helpers do not write
# --------------------------------------------------------------------------


def add_custom_properties(doc: Any, t: Any, props: list[tuple[str, str]]) -> None:
    items = "".join(
        f'<property fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="{i + 2}" name="{name}">'
        f"<vt:lpwstr>{t.plain(value, 'properties')}</vt:lpwstr></property>"
        for i, (name, value) in enumerate(props)
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
        f'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">{items}</Properties>'
    )
    package = doc.part.package
    part = Part(
        PackURI("/docProps/custom.xml"),
        "application/vnd.openxmlformats-officedocument.custom-properties+xml",
        xml.encode("utf-8"),
        package,
    )
    package.relate_to(part, RT.CUSTOM_PROPERTIES)


def add_footnotes(doc: Any, notes: list[str]) -> None:
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = "".join(
        f'<w:footnote w:id="{i + 1}"><w:p><w:r><w:footnoteRef/></w:r>'
        f'<w:r><w:t xml:space="preserve"> {text}</w:t></w:r></w:p></w:footnote>'
        for i, text in enumerate(notes)
    )
    xml = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:footnotes xmlns:w="{w}">'
        '<w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote>'
        '<w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:r><w:continuationSeparator/>'
        f"</w:r></w:p></w:footnote>{body}</w:footnotes>"
    )
    part = Part(
        PackURI("/word/footnotes.xml"),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml",
        xml.encode("utf-8"),
        doc.part.package,
    )
    doc.part.relate_to(part, RT.FOOTNOTES)


def footnote_ref(par: Any, number: int) -> None:
    par._p.append(parse_xml(
        f'<w:r {nsdecls("w")}><w:rPr><w:vertAlign w:val="superscript"/></w:rPr>'
        f'<w:footnoteReference w:id="{number}"/></w:r>'
    ))


def add_page_field(par: Any) -> None:
    par.add_run(" – Page ")
    for xml in [
        '<w:r><w:fldChar w:fldCharType="begin"/></w:r>',
        '<w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>',
        '<w:r><w:fldChar w:fldCharType="separate"/></w:r>',
        "<w:r><w:t>1</w:t></w:r>",
        '<w:r><w:fldChar w:fldCharType="end"/></w:r>',
    ]:
        par._p.append(parse_xml(xml.replace("<w:r>", f'<w:r {nsdecls("w")}>', 1)))


def paragraphs(doc: Any, t: Any, texts: list[str]) -> None:
    for text in texts:
        add_par(doc, t, text)


def bullets(doc: Any, t: Any, texts: list[str]) -> None:
    for text in texts:
        add_par(doc, t, text, style="List Bullet")


# --------------------------------------------------------------------------
# The document
# --------------------------------------------------------------------------


def front_matter(doc: Any, t: Any) -> None:
    add_heading(doc, t, f"Clinical investigation plan {STUDY}", 0)
    add_par(doc, t, (
        f"A prospective, multicentre, randomised, sham-controlled pivotal clinical investigation of the "
        f"{DEV} wearable stimulator ({CODE}) in adults with refractory {OAB} ({ACR})"
    ))
    add_table(doc, t, [
        ["Item", "Content"],
        ["Plan number and version", f"{STUDY}, version 3.0 of {V3}"],
        ["Investigational device", f"{DEV} system: {CODE} stimulator, {ELEC} skin electrodes and {APP} companion application"],
        ["Sponsor", f"{SPS}, {SPONSOR_ADDRESS}"],
        ["Sponsor registration", f"SIRET ⟦SIRET|{SIRET_SPONSOR}⟧"],
        ["National registration number", f"ID-RCB {IDRCB}"],
        ["European investigation identifier", f"{CIV}"],
        ["Coordinating investigator", f"{COORD}, {site('10')}, {city('10')}, RPPS ⟦RPPS|{RPPS_COORDINATOR}⟧"],
        ["Sponsor medical expert", f"Dr {MEDICAL}, ⟦EMAIL|o.danjou-marceau@pellavane.example⟧, ⟦PHONE|01 99 00 52 18⟧"],
        ["Clinical project manager", f"{CPM}, ⟦EMAIL|k.trebuchet@pellavane.example⟧, ⟦PHONE|06 39 98 47 03⟧"],
        ["Contract research organisation", f"{CRO}, {CRO_ADDRESS}"],
        ["Vigilance contact", f"{VIGIL}, ⟦EMAIL|vigilance@pellavane.example⟧, ⟦PHONE|05 36 49 20 66⟧"],
    ])
    add_par(doc, t, (
        f"This plan contains confidential information of {SP}. It is provided to investigators, members of "
        f"the investigation site teams, ethics committees and the competent authority for the sole purpose of "
        f"conducting {ACR}. It may not be disclosed to any other party without the written consent of {SPX}."
    ))

    add_heading(doc, t, "Revision history", 1)
    add_table(doc, t, [
        ["Version", "Date", "Author", "Main changes"],
        ["1.0", date("14 October 2026"), person("Ophélie Danjou-Marceau"), "First version submitted to the ethics committee"],
        ["2.0", date("18 January 2027"), CPM, "Questions of the ethics committee answered; visit window at month 3 widened; sixth site added"],
        ["3.0", V3, CPM, f"Firmware release of the stimulator updated; device deficiency reporting timelines aligned with the vigilance procedure of {SPX}"],
    ])

    add_heading(doc, t, f"Signature {PAGE}", 1)
    add_par(doc, t, (
        f"By signing this {PAGE}, the signatories confirm that they have read version 3.0 of this plan, that "
        f"they agree with its content and that they will conduct the investigation in accordance with it, "
        f"with {ISO} and with the applicable French regulations."
    ))
    add_table(doc, t, [
        ["Role", "Name", "Date of signature"],
        ["Sponsor, President", f"M. {CEO}", date("10 March 2027")],
        ["Sponsor, medical expert", f"Dr {MEDICAL}", date("10 March 2027")],
        ["Biostatistician", f"Mme {STAT}", date("11 March 2027")],
        ["Coordinating investigator", COORD, date("15 March 2027")],
    ])

    add_heading(doc, t, "Contacts", 1)
    rows = [["Site", "City", "Principal investigator", "Sub-investigator", "Contact"]]
    for s in SITES:
        rows.append([
            f"⟦SITE|{s[1]}⟧",
            f"⟦LOCATION|{s[2]}⟧",
            inv(s[5]),
            inv(s[6]) if s[6] else "–",
            f"⟦EMAIL|{s[7]}⟧, ⟦PHONE|{s[8]}⟧",
        ])
    add_table(doc, t, rows)

    add_heading(doc, t, "Abbreviations", 1)
    add_table(doc, t, [
        ["Abbreviation", "Meaning"],
        ["ADE", "Adverse device effect"],
        ["AE", "Adverse event"],
        ["CIP", "Clinical investigation plan"],
        ["CRF", "Case report form"],
        ["DD", "Device deficiency"],
        ["DMC", "Data monitoring committee"],
        ["eCRF", "Electronic case report form"],
        ["FAS", "Full analysis set"],
        ["IFU", "Instructions for use"],
        [OABX, "Overactive bladder"],
        ["PPS", "Per-protocol set"],
        ["SADE", "Serious adverse device effect"],
        ["SAE", "Serious adverse event"],
        ["TTNS", f"Transcutaneous {TIB} stimulation"],
        ["USADE", "Unanticipated serious adverse device effect"],
    ])


def section_general(doc: Any, t: Any) -> None:
    add_heading(doc, t, "1. General information", 1)
    add_heading(doc, t, "1.1 Introduction", 2)
    paragraphs(doc, t, [
        f"Urinary urgency, with or without leakage, is a frequent and disabling complaint. Many patients with "
        f"{OAB} stop taking oral treatment within a year, because of dry mouth, constipation or a feeling that "
        f"the benefit is small. Bladder botulinum toxin injections and implanted sacral stimulators are effective "
        f"but invasive, and they are offered to a minority of patients.",
        f"Stimulation of the {TIB} at the ankle has been used for many years in hospital clinics, with a needle "
        f"electrode and weekly sessions. The need to travel to a clinic every week limits its use. A device that "
        f"the patient applies at home, without a needle, could make this approach available to a wider population.",
        f"The {DEV} system was designed by {SP} for this purpose. It is worn on the ankle for thirty minutes a "
        f"day. Its stimulation programme is set by the investigator at the first visit and cannot be changed by "
        f"the participant, who can only start, pause and stop a session and lower the intensity.",
        f"This plan describes {ACR}, the pivotal investigation that shall provide the clinical data for the "
        f"conformity assessment of the {DEV} system. It follows the first-in-human feasibility investigation "
        f"{PILOT} ({PILOTA}), completed in 2026 at two of the sites taking part in this investigation.",
    ])
    add_heading(doc, t, "1.2 Identification of the plan", 2)
    paragraphs(doc, t, [
        f"Title: pivotal investigation of the {DEV} wearable stimulator in adults with refractory {OAB}. "
        f"Short title: {ACR}. Plan number: {STUDY}. Version 3.0 of {V3}, which replaces version 2.0 of "
        f"{date('18 January 2027')}.",
        f"Each later version shall carry a new version number and date, and the list of changes shall be added "
        f"to the revision history at the beginning of this plan. Each {PAGE} of the plan carries its number and "
        f"the version in the footer.",
    ])
    add_heading(doc, t, "1.3 Sponsor", 2)
    p = add_par(doc, t, (
        f"{SPS}, a simplified joint-stock company registered under SIREN ⟦SIREN|{SIREN_SPONSOR_GROUPED}⟧ "
        f"with the ⟦LOCATION|Lyon⟧ trade and companies register, is the sponsor of this investigation"
    ))
    footnote_ref(p, 1)
    p.add_run(". Its registered office is at the address given on the first page.")
    t.add("body", "KEEP", "page")
    paragraphs(doc, t, [
        f"The sponsor has delegated the monitoring, the data management and the statistical analysis to "
        f"{CRO}, {CRO_ADDRESS}. The sponsor remains responsible for the investigation. The project lead at "
        f"{CROX} is M. {CROLEAD}.",
    ])
    add_heading(doc, t, "1.4 Coordinating investigator and investigation sites", 2)
    paragraphs(doc, t, [
        f"The coordinating investigator is {COORD}, urologist at {site('10')} in {city('10')}. She chairs the "
        f"steering committee and signs the clinical investigation report together with the sponsor.",
        f"The investigation is conducted at six sites in France. The list of sites, principal investigators and "
        f"sub-investigators is given in the contacts table above. A site may be added by an amendment; a site "
        f"that does not include any participant within four months of its initiation visit may be closed.",
    ])
    add_heading(doc, t, "1.5 Overall synopsis", 2)
    add_table(doc, t, [
        ["Heading", "Summary"],
        ["Design", "Prospective, multicentre, randomised (2:1), participant- and assessor-blinded, sham-controlled"],
        ["Population", f"Adults with {OAB} for at least six months, not relieved by at least one oral treatment"],
        ["Investigational arm", f"Daily 30-minute sessions with the active {DEV} stimulator for 12 weeks"],
        ["Control arm", "Daily 30-minute sessions with a sham stimulator identical in appearance, delivering a brief sensory ramp only"],
        ["Primary endpoint", f"Responder rate at week 12: at least 50 % fewer urgency episodes per day on a three-day {DIARY}"],
        ["Number of participants", "198 randomised (132 active, 66 sham)"],
        ["Duration per participant", "12 weeks of treatment followed by an open extension of 12 weeks"],
        ["Planned dates", f"First participant in {date('May 2027')}; last visit of the last participant in {date('November 2028')}"],
    ])


def section_device(doc: Any, t: Any) -> None:
    add_heading(doc, t, "2. Identification and description of the investigational device", 1)
    paragraphs(doc, t, [
        f"The {DEV} system has three components: the {CODE} stimulator, a single-use pair of {ELEC} hydrogel "
        f"electrodes, and the {APP} application installed on a tablet lent to each participant. The stimulator "
        f"is a battery-powered pulse generator held in an ankle strap. The electrodes are placed behind the inner "
        f"ankle bone and on the sole, following the marks printed on the strap.",
        f"The stimulator delivers biphasic, charge-balanced pulses. The frequency and pulse width are fixed. The "
        f"intensity is set at the first visit, at the highest level that the participant feels as comfortable, "
        f"and stored in the device. The participant can lower it during a session but cannot raise it above the "
        f"stored level.",
        f"The firmware of the stimulator is identified by its release number and by the internal code name "
        f"{FW}. Only release 2.4 shall be used in this investigation. The firmware is loaded at the factory and "
        f"cannot be updated at the site.",
        f"The {APP} application records the date, time, duration and intensity of each session. It does not "
        f"record any name. It sends no data over a network: the records are read at each visit by connecting the "
        f"tablet to the site computer with a cable, and exported to the electronic case report form.",
    ])
    add_heading(doc, t, "2.1 Technical characteristics", 2)
    add_table(doc, t, [
        ["Characteristic", "Value"],
        ["Pulse shape", "Biphasic, symmetric, charge-balanced"],
        ["Frequency", "20 Hz, fixed"],
        ["Pulse width", "200 µs, fixed"],
        ["Intensity range", "0.5 to 15 mA, in steps of 0.5 mA"],
        ["Session duration", "30 minutes, automatic stop"],
        ["Battery", "Rechargeable lithium-ion, at least 20 sessions per charge"],
        ["Electrode", f"{ELEC}, hydrogel, 40 × 50 mm, single use"],
        ["Ingress protection", "IP22"],
        ["Firmware", f"Release 2.4 ({FW})"],
        ["Classification", "Class IIa under the medical device regulation"],
    ])
    add_heading(doc, t, "2.2 Intended purpose and indication in this investigation", 2)
    paragraphs(doc, t, [
        f"In this investigation, the {DEV} system is used to reduce urgency episodes in adults with {OAB} who were "
        f"not relieved by, or did not tolerate, at least one oral treatment. It is used at home, by the "
        f"participant, after training at the site.",
        f"The device is not intended for use in children, in pregnant women, in people with an implanted "
        f"electronic device, or on skin that is broken or swollen.",
    ])
    add_heading(doc, t, "2.3 Training and experience", 2)
    paragraphs(doc, t, [
        f"Each investigator and each nurse who trains participants shall attend a two-hour session given by the "
        f"sponsor before the first inclusion at the site. The session covers the placement of the electrodes, the "
        f"setting of the intensity, the use of the {APP} application and the recording of device deficiencies.",
        f"Participants are trained at the randomisation visit. The nurse places the electrodes on one ankle, the "
        f"participant places them on the other ankle, and the nurse checks the placement. A printed leaflet and a "
        f"short film on the tablet repeat the steps.",
    ])
    add_heading(doc, t, "2.4 Traceability, labelling and supply", 2)
    paragraphs(doc, t, [
        f"Each stimulator carries a serial number and each box of electrodes a lot number. The label reads "
        f"\"Exclusively for clinical investigation\" in French and gives the name of the sponsor, the plan number "
        f"and the storage conditions. Active and sham stimulators carry the same label.",
        f"Stimulators are shipped to the sites by {CROX} in sealed boxes. The pharmacy or the investigation "
        f"unit of each site records receipt, allocation and return on the device accountability log.",
    ])


def section_justification(doc: Any, t: Any) -> None:
    add_heading(doc, t, "3. Justification for the design of the clinical investigation", 1)
    paragraphs(doc, t, [
        f"The design was chosen to answer one question: does daily home stimulation with the {DEV} system reduce "
        f"urgency more than a sham stimulation that the participant cannot tell apart from it? A sham control is "
        f"needed because urgency is a symptom reported by the participant, and a strong placebo response is "
        f"expected in any treatment of {OAB}.",
        f"The sham stimulator delivers a sensory ramp of thirty seconds at the start of each session and then "
        f"stops, while its display and its light behave as in the active device. In {PILOTA}, nine participants "
        f"out of ten given a sham device of this type could not say which device they had at the end of the "
        f"treatment period.",
        f"The randomisation ratio of two active participants for one sham participant gives more data on the "
        f"safety and use of the active device, and makes participation more acceptable. The sham participants are "
        f"offered the active device in the open extension.",
        f"Twelve weeks of treatment were chosen because the effect of {TIB} stimulation builds up over several "
        f"weeks, and because a longer sham period would raise ethical concerns for participants whose symptoms are "
        f"severe.",
    ])
    add_heading(doc, t, "3.1 Results of earlier investigations and bench testing", 2)
    p = add_par(doc, t, (
        f"Bench testing of the {CODE} stimulator covered electrical safety, electromagnetic compatibility, "
        f"battery life and the accuracy of the delivered intensity"
    ))
    footnote_ref(p, 2)
    p.add_run(".")
    paragraphs(doc, t, [
        f"The feasibility investigation {PILOT} included 24 participants at {site('10')} and {site('12')}. "
        f"Eighteen completed eight weeks of daily use. The median number of urgency episodes per day fell from "
        f"6.5 to 3.5. No serious adverse device effect occurred. Skin redness under the electrodes was reported "
        f"by five participants and resolved within a day.",
        f"The results of {PILOTA} were presented to the steering committee on {date('22 September 2026')}. The "
        f"committee recommended a sham control and an assessor who does not see the participant during "
        f"stimulation.",
    ])


def section_risks(doc: Any, t: Any) -> None:
    add_heading(doc, t, "4. Benefits and risks of the investigational device, clinical procedure and clinical investigation", 1)
    paragraphs(doc, t, [
        f"The expected benefit for participants in the active arm is a reduction of urgency and leakage, and an "
        f"improvement in sleep when night-time voiding decreases. Participants in the sham arm may benefit from "
        f"the closer follow-up, from the advice on fluid intake and {KEGEL} given to all participants, and from "
        f"the active device in the open extension.",
        f"The risks were identified in the risk management file of the {DEV} system, kept under {RISKISO}. The "
        f"main risks for participants and the measures that reduce them are listed below. No risk was judged "
        f"unacceptable after these measures.",
    ])
    add_table(doc, t, [
        ["Risk", "Cause", "Measure", "Residual risk"],
        ["Skin irritation or redness", "Electrode gel, repeated placement at the same spot", "Single-use electrodes; placement shifted by one centimetre each day; skin check at each visit", "Low"],
        ["Burn under an electrode", "Electrode partly detached during a session", "Impedance monitoring stops the pulse when contact is poor", "Very low"],
        ["Pain or discomfort", "Intensity too high", "Intensity capped at the stored level; participant can lower it at any time", "Low"],
        ["Fall", "Strap or cable caught while walking", "Sessions are done seated; leaflet advice", "Low"],
        ["Interference with another device", "Implanted pacemaker or defibrillator", "Implanted electronic devices are an exclusion criterion", "Very low"],
        ["Battery overheating", "Charger fault", "Charger supplied with the device; temperature cut-off in the stimulator", "Very low"],
        ["Loss of confidentiality", "Tablet lost or stolen", "No name recorded; tablet locked with a code; no network transmission", "Low"],
        ["Delay of an effective treatment", "Sham arm for 12 weeks", "Rescue treatment allowed after week 6 if symptoms worsen; open extension", "Low"],
        ["Urinary retention", "None expected from the mechanism", f"Post-void residual measured at screening; {FOLEY} never required by the procedures", "Very low"],
    ])
    paragraphs(doc, t, [
        f"The procedures of the investigation add little risk. Urine tests and a bladder scan are routine. A "
        f"blood sample is not required. The {DIARY} and questionnaires take about twenty minutes a week. The "
        f"cough and {VALSALVA} test at screening is done with a comfortably full bladder and is stopped at the "
        f"participant's request.",
        f"The steering committee, with the data monitoring committee, considers that the expected benefits "
        f"outweigh the residual risks, both for each participant and for the investigation as a whole.",
    ])


def section_objectives(doc: Any, t: Any) -> None:
    add_heading(doc, t, "5. Objectives and hypotheses", 1)
    add_heading(doc, t, "5.1 Primary objective and hypothesis", 2)
    paragraphs(doc, t, [
        f"The primary objective is to show that the proportion of responders at week 12 is higher with the active "
        f"{DEV} stimulator than with the sham stimulator. A responder is a participant whose mean number of "
        f"urgency episodes per day, on the three-day {DIARY} completed before the week 12 visit, is at least 50 % "
        f"lower than at baseline.",
        "Null hypothesis: the responder rates are equal. Alternative hypothesis: they differ. The test is two-sided "
        "at the 5 % level.",
    ])
    add_heading(doc, t, "5.2 Secondary objectives", 2)
    bullets(doc, t, [
        "To compare the change from baseline in the number of urgency episodes per day at weeks 6 and 12.",
        "To compare the change in the number of leakage episodes per day and in the number of voids per night.",
        "To compare the proportion of participants who rate their bladder as much better on the global impression item.",
        "To describe adherence: the share of planned sessions completed, as recorded by the application.",
        "To describe the safety of the device: adverse device effects, serious adverse device effects and device deficiencies.",
        "To describe the maintenance of the effect in the open extension up to week 24.",
    ])
    add_heading(doc, t, "5.3 Claims and performance to be verified", 2)
    paragraphs(doc, t, [
        f"The investigation shall verify the following claims of the instructions for use: the device reduces the "
        f"number of urgency episodes; the participant can apply the electrodes alone after training; the session "
        f"stops when the electrode contact is lost. The last claim is verified by the analysis of device "
        f"deficiencies and of the session records of the {APP} application.",
    ])


def visit_schedule(doc: Any, t: Any) -> None:
    add_heading(doc, t, "6.4 Schedule of visits and assessments", 2)
    visits = ["V0 screening", "V1 day 1", "V2 week 6", "V3 week 12", "V4 week 24"]
    rows = [["Assessment", *visits]]
    for name, marks in [
        ("Informed consent", "X - - - -"),
        ("Eligibility criteria", "X X - - -"),
        ("Medical history and treatments", "X X X X X"),
        ("Urine dipstick", "X - - X -"),
        ("Post-void residual by bladder scan", "X - - X -"),
        ("Three-day diary handed out", "X X X X -"),
        ("Diary collected and checked", "- X X X X"),
        ("Randomisation", "- X - - -"),
        ("Device training and intensity setting", "- X - - -"),
        ("Session records read from the tablet", "- - X X X"),
        ("Skin check at the electrode sites", "- - X X X"),
        ("Global impression item", "- - X X X"),
        ("Blinding question", "- - - X -"),
        ("Adverse events and device deficiencies", "- X X X X"),
        ("Device returned", "- - - - X"),
    ]:
        rows.append([name, *["✓" if m == "X" else "" for m in marks.split()]])
    add_table(doc, t, rows)
    paragraphs(doc, t, [
        "The window is plus or minus 3 days at week 6, plus or minus 7 days at week 12 and plus or minus 14 days "
        "at week 24. A visit outside its window is recorded as a deviation; the assessments are still done.",
        "An unscheduled visit may take place at any time for a device problem, a skin reaction or a worsening of "
        "symptoms. Its content is left to the investigator and recorded in the electronic case report form.",
    ])


def section_design(doc: Any, t: Any) -> None:
    add_heading(doc, t, "6. Design of the clinical investigation", 1)
    add_heading(doc, t, "6.1 General", 2)
    paragraphs(doc, t, [
        f"{ACR} is a prospective, multicentre, randomised, sham-controlled investigation with two parallel arms. "
        f"The participant and the assessor who reviews the diary are blinded. The investigator or nurse who sets "
        f"the intensity knows the allocation and does not take part in the assessment of the primary endpoint.",
        f"Randomisation is done in the electronic case report form, by blocks of variable size, stratified by "
        f"site and by the presence of urgency incontinence at baseline. The list is prepared by {STAT}, "
        f"biostatistician at {CROX}, and is not seen by the site teams.",
    ])
    add_heading(doc, t, "6.2 Participants", 2)
    add_par(doc, t, "Inclusion criteria:")
    bullets(doc, t, [
        "Age 18 years or more.",
        f"Symptoms of {OAB} for at least six months, with at least three urgency episodes per day on average on the screening diary.",
        "Oral treatment stopped for lack of effect or tolerance, or refused, and stopped for at least two weeks before screening.",
        "Able to apply the electrodes and to use the tablet, alone or with the help of a relative.",
        "Affiliated to a social security scheme, as French law requires.",
        "Written informed consent.",
    ])
    add_par(doc, t, "Exclusion criteria:")
    bullets(doc, t, [
        "Stress incontinence as the main complaint, as judged by the investigator after the cough test.",
        "Post-void residual above 150 mL.",
        "Urinary tract infection not treated at screening; it may be treated and the participant screened again.",
        "Implanted pacemaker, defibrillator, neurostimulator or any other implanted electronic device.",
        "Neuropathy of the lower limbs, ulcer, oedema or skin disease at the ankles.",
        "Pregnancy, or wish to become pregnant during the investigation.",
        "Bladder botulinum toxin injection within nine months, or previous sacral or tibial stimulation.",
        "Participation in another interventional investigation.",
    ])
    paragraphs(doc, t, [
        "A screening failure is recorded with its reason in the screening log, using the participant number "
        "only. A participant may be screened again once, with a new consent form and a new participant number.",
        f"Participant numbers have the form site code, hyphen, order number, preceded by the plan suffix 301 "
        f"(for example the fourth participant screened at {site('12')}). The number is assigned by the "
        f"electronic case report form at screening and never reused.",
    ])
    add_heading(doc, t, "6.3 Procedures", 2)
    paragraphs(doc, t, [
        f"At the screening visit the investigator explains the investigation, collects consent, takes the medical "
        f"history, does the cough and {VALSALVA} test, measures the post-void residual and hands out the "
        f"three-day {DIARY}. The participant returns within 21 days.",
        f"At the first visit, the diary is checked. If the participant is eligible, the nurse randomises the "
        f"participant, gives the stimulator, places the electrodes and sets the intensity. The participant does "
        f"the first session at the site, under supervision.",
        f"Between visits, the participant does one session a day, at home, seated, at a time of their choice. The "
        f"{APP} application reminds the participant of the session. The participant fills in the {DIARY} on the "
        f"three days before each visit.",
        f"At weeks 6 and 12, the assessor collects the diary and the session records, checks the skin and asks "
        f"the global impression item. At week 12, the participant is asked which device they think they had, "
        f"and the open extension starts: all participants receive an active stimulator.",
        f"At week 24, the device is returned and the participation ends. Participants may continue {KEGEL} and the "
        f"fluid intake advice. No device is left with the participant after the investigation.",
    ])
    visit_schedule(doc, t)
    add_heading(doc, t, "6.5 Monitoring arrangements", 2)
    paragraphs(doc, t, [
        f"Monitoring is done by {CROX} according to the monitoring plan. The first monitoring visit takes place "
        f"after the second participant is randomised at a site. Source data are verified for consent, eligibility, "
        f"the primary endpoint, serious adverse events and device deficiencies in every participant, and for a "
        f"sample of the other data.",
        f"Remote review of the electronic case report form is done every month. Monitoring reports are sent to the "
        f"clinical project manager, {CPM}, within 15 days of each visit.",
    ])


def section_statistics(doc: Any, t: Any) -> None:
    add_heading(doc, t, "7. Statistical design and analysis", 1)
    paragraphs(doc, t, [
        f"The statistical analysis plan is written by {STAT} and signed before the database lock. It details the "
        f"methods summarised here. Any change made after the unblinding is described as such in the clinical "
        f"investigation report.",
        "The primary analysis compares the responder rates in the full analysis set with a Cochran-Mantel-Haenszel "
        "test stratified by the randomisation strata. A participant whose week 12 diary is missing is counted as a "
        "non-responder. A sensitivity analysis uses multiple imputation.",
    ])
    add_heading(doc, t, "7.1 Sample size", 2)
    add_table(doc, t, [
        ["Assumed responder rate, sham", "Assumed responder rate, active", "Power", "Participants evaluable", "Participants randomised (10 % dropout)"],
        ["25 %", "50 %", "90 %", "180", "198"],
        ["30 %", "55 %", "85 %", "180", "198"],
        ["25 %", "45 %", "76 %", "180", "198"],
    ])
    paragraphs(doc, t, [
        "The first row is the basis of the sample size: with 120 active and 60 sham participants evaluable, the "
        "power is 90 % to detect a difference of 25 percentage points at the two-sided 5 % level. The other rows "
        "show the power under less favourable assumptions.",
    ])
    add_heading(doc, t, "7.2 Analysis sets", 2)
    bullets(doc, t, [
        "Full analysis set: every randomised participant, analysed in the arm allocated.",
        "Per-protocol set: participants of the full analysis set who completed at least 70 % of the planned sessions and have no major deviation.",
        "Safety set: every participant who started at least one session, analysed according to the device received.",
    ])
    add_heading(doc, t, "7.3 Secondary and safety analyses", 2)
    endpoints = [
        ("urgency episodes per day at week 6 and week 12", "a mixed model for repeated measures, adjusted for baseline"),
        ("leakage episodes per day", "the same model, restricted to participants with leakage at baseline"),
        ("voids per night", "a negative binomial model with the number of diary nights as offset"),
        ("global impression item", "a stratified comparison of proportions"),
        ("adherence", "descriptive statistics by arm and by month"),
        ("maintenance of the effect at week 24", "descriptive statistics, separately for participants who switched from sham"),
    ]
    for what, how in endpoints:
        add_par(doc, t, f"The {what} is analysed with {how}. Estimates are given with 95 % confidence intervals.")
    paragraphs(doc, t, [
        "Adverse events are coded with " + MEDDRA + " and tabulated by arm, by relationship to the device and to the "
        "procedures, and by seriousness. Device deficiencies are listed and classified by the sponsor.",
        "No interim analysis of efficacy is planned. The data monitoring committee reviews safety data every six "
        "months and may recommend stopping the investigation for safety reasons only.",
    ])


def section_data(doc: Any, t: Any) -> None:
    add_heading(doc, t, "8. Data management", 1)
    paragraphs(doc, t, [
        f"Data are recorded in an electronic case report form hosted by {CROX} in France. Access is personal, "
        f"protected by a password and a second factor, and limited to the role of each user. Every entry and "
        f"change is recorded in an audit trail.",
        "Participants are identified only by their participant number and initials. The investigator keeps the "
        "list linking the numbers to the identity of the participants. This list never leaves the site.",
        f"The session records of the {APP} application are exported to the electronic case report form at each "
        f"visit. The export file holds the serial number of the stimulator and the participant number, but no "
        f"name.",
    ])
    add_heading(doc, t, "8.1 Data review and validation", 2)
    add_table(doc, t, [
        ["Check", "Rule", "Action"],
        ["Diary completeness", "At least two complete days out of three", "Query to the site"],
        ["Visit date", "Within the window of the visit", "Deviation recorded"],
        ["Session records", "Exported at each visit", "Query if missing"],
        ["Intensity", "Between 0.5 and 15 mA", "Query and device deficiency check"],
        ["Adverse event dates", "Start date on or after consent", "Query"],
        ["Serious adverse event", "Reported to the sponsor within the timelines", "Escalated to the vigilance contact"],
    ])
    paragraphs(doc, t, [
        f"The data protection officer of the sponsor can be reached at ⟦EMAIL|dpo@pellavane.example⟧. The "
        f"processing is carried out under the reference methodology of the French data protection authority for "
        f"research involving the human person.",
        "Investigation records are kept for at least fifteen years after the end of the investigation, at the "
        "sites and by the sponsor.",
    ])


def section_admin(doc: Any, t: Any) -> None:
    add_heading(doc, t, "9. Amendments to the plan", 1)
    paragraphs(doc, t, [
        f"Any change to this plan is made by a written amendment, approved by the sponsor and the coordinating "
        f"investigator, and submitted to the ethics committee and to the competent authority when required. A "
        f"change made to remove an immediate hazard may be applied at once and submitted afterwards.",
    ])
    add_heading(doc, t, "10. Deviations from the plan", 1)
    paragraphs(doc, t, [
        "Investigators shall not deviate from this plan, except to protect a participant in an emergency. Every "
        "deviation is recorded in the electronic case report form, with its reason and its consequence. Deviations "
        "that may affect the rights, safety or well-being of a participant, or the reliability of the primary "
        "endpoint, are classified as major and reported to the sponsor within two working days.",
        "A site with repeated major deviations receives a corrective action plan. If the deviations continue, "
        "inclusion at the site is suspended.",
    ])
    add_heading(doc, t, "11. Device accountability", 1)
    paragraphs(doc, t, [
        f"Each site keeps a log of the stimulators and electrode boxes received, allocated, returned and sent back "
        f"to {CROX}. The serial number of the stimulator allocated to a participant is recorded in the electronic "
        f"case report form. At the end of the investigation, all devices are returned and reconciled.",
    ])
    section_device_handling(doc, t)
    add_heading(doc, t, "12. Statements of compliance", 1)
    paragraphs(doc, t, [
        f"The investigation is conducted in accordance with the ethical principles that have their origin in the "
        f"Declaration of Helsinki, with {ISO}, with the European regulation on medical devices and with the French "
        f"public health code. It starts only after the favourable opinion of the ethics committee and the "
        f"authorisation of the competent authority.",
        f"The sponsor holds an insurance policy covering its liability for the investigation, as French law "
        f"requires. The insurance certificate is kept in the investigator site file.",
    ])


def section_consent(doc: Any, t: Any) -> None:
    add_heading(doc, t, "13. Informed consent process", 1)
    paragraphs(doc, t, [
        "The investigator gives the participant the information sheet and explains the investigation, its "
        "constraints, the existence of a sham device and the right to withdraw at any time without any effect on "
        "care. The participant is given time to think and to ask questions, and may take the information sheet "
        "home.",
        "Consent is signed and dated by the participant and the investigator before any procedure of the "
        "investigation. One original is kept by the participant and one at the site. The process is recorded in "
        "the medical file.",
        "When new information may affect the willingness of participants to continue, the information sheet is "
        "updated and participants are asked to sign it again.",
    ])


def section_safety(doc: Any, t: Any) -> None:
    add_heading(doc, t, "14. Adverse events, adverse device effects and device deficiencies", 1)
    paragraphs(doc, t, [
        "Every adverse event, from the signature of the consent form to the last visit, is recorded in the "
        "electronic case report form, with its start and end dates, its severity, its seriousness and its "
        "relationship to the device and to the procedures, as assessed by the investigator.",
        "A device deficiency is any failure of the device to perform as intended, including a problem of "
        "labelling, of instructions or of use. Every device deficiency is recorded, whether or not it led to an "
        "adverse event.",
    ])
    add_table(doc, t, [
        ["Event", "Reported by the investigator to the sponsor", "Reported by the sponsor"],
        ["Serious adverse event", "Within 3 calendar days of awareness", "To the competent authority as required"],
        ["Device deficiency that might have led to a serious adverse event", "Within 3 calendar days", "To the competent authority as required"],
        ["New finding on an event already reported", "Within 3 calendar days", "With the follow-up report"],
        ["Non-serious adverse event", "In the electronic case report form", "In the annual and final reports"],
    ])
    p = add_par(doc, t, (
        f"Serious events are reported on the paper form to the vigilance contact, {VIGIL}, by e-mail to "
        f"⟦EMAIL|vigilance@pellavane.example⟧ or by telephone at ⟦PHONE|05 36 49 20 66⟧"
    ))
    footnote_ref(p, 3)
    p.add_run(".")
    paragraphs(doc, t, [
        f"The sponsor assesses each serious event and decides whether it is anticipated, using the list of "
        f"anticipated adverse device effects in the investigator's brochure of the {DEV} system.",
    ])
    add_heading(doc, t, "14.1 Data monitoring committee", 2)
    paragraphs(doc, t, [
        f"The data monitoring committee has three members independent of the sponsor and of the sites: two "
        f"urologists and a statistician. Its charter was approved on {date('2 February 2027')}. It receives "
        f"unblinded safety tables from {CROX} and gives its recommendations to the sponsor.",
    ])


def section_end(doc: Any, t: Any) -> None:
    add_heading(doc, t, "15. Vulnerable population", 1)
    paragraphs(doc, t, [
        "Persons under guardianship or curatorship, persons deprived of liberty and pregnant or breastfeeding "
        "women are not included. Elderly participants are included if they can use the device alone or with a "
        "relative, which the nurse checks at the first visit.",
    ])
    add_heading(doc, t, "16. Suspension or premature termination", 1)
    paragraphs(doc, t, [
        "The sponsor may suspend or stop the investigation, at one site or at all sites, for safety reasons, on "
        "the recommendation of the data monitoring committee, or when the conduct at a site puts participants or "
        "data at risk. The ethics committee and the competent authority are informed within the legal timelines.",
        "If the investigation is stopped early, participants are seen at a final visit, the devices are "
        "returned, and the investigator organises the further care of each participant.",
    ])
    add_heading(doc, t, "17. Publication policy", 1)
    paragraphs(doc, t, [
        f"The results are published whatever their outcome. The first publication is a multicentre publication "
        f"prepared by the steering committee, with {COORD} as first author. Investigators may publish data from "
        f"their site after the multicentre publication, or eighteen months after the end of the investigation.",
        f"Draft publications are sent to {SP} at least 45 days before submission. The sponsor may ask for "
        f"confidential information to be removed, but may not prevent publication.",
    ])
    add_heading(doc, t, "18. Bibliography", 1)
    bullets(doc, t, [
        f"Investigator's brochure of the {DEV} system, version 4.0.",
        f"Clinical investigation report of {PILOT}, final version.",
        f"Risk management file of the {DEV} system, under {RISKISO}.",
        f"{ISO}, clinical investigation of medical devices for human subjects.",
        "IEC 60601-1 and IEC 60601-2-10, safety of electrical medical equipment and of nerve and muscle stimulators.",
    ])


def annexes(doc: Any, t: Any) -> None:
    add_heading(doc, t, "Annex A. Extract of a completed screening log (training example)", 1)
    paragraphs(doc, t, [
        f"The extract below was completed by the team of {site('14')} during the site initiation visit on "
        f"{date('6 April 2027')}, with {inv('Mathilde Kegel')}, as an exercise. It shows the expected use of "
        f"participant numbers and initials.",
    ])
    add_table(doc, t, [
        ["Participant number", "Initials", "Screening date", "Outcome"],
        ["⟦PATIENT|301-14-001⟧", "⟦INITIALS|RTL⟧", date("12/05/2027"), "Randomised"],
        ["⟦PATIENT|301-14-002⟧", "⟦INITIALS|M-C⟧", date("14/05/2027"), "Screening failure: post-void residual"],
        ["⟦PATIENT|301-14-003⟧", "⟦INITIALS|J.B.⟧", date("19/05/2027"), "Randomised"],
        ["⟦PATIENT|301-14-004⟧", "⟦INITIALS|SLG⟧", date("26/05/2027"), "Withdrew consent before randomisation"],
    ])
    add_heading(doc, t, "Annex B. Example of a completed device deficiency report", 1)
    add_table(doc, t, [
        ["Field", "Entry"],
        ["Site", f"{site('12')}, {city('12')}"],
        ["Reporter", inv("Clémence Page")],
        ["Participant", "⟦PATIENT|301-12-007⟧"],
        ["Date of the deficiency", date("3 June 2027")],
        ["Device", f"{CODE} stimulator, firmware 2.4"],
        ["Description", "The session stopped after four minutes; the display showed the electrode contact symbol. New electrodes were placed and the session was completed."],
        ["Adverse event", "None"],
        ["Received by the sponsor", f"{CPM}, {date('4 June 2027')}"],
    ])
    add_heading(doc, t, "Annex C. Daily urgency rating used in the diary", 1)
    paragraphs(doc, t, [
        "For each void, the participant ticks one of five boxes, written for this investigation: 0, no need to "
        "rush; 1, a need that could wait; 2, a need that had to be met soon; 3, a need that had to be met at once; "
        "4, leakage before reaching the toilet. An urgency episode is a void rated 3 or 4.",
        f"The {DIARY} sheet has one line per void and one box for each night-time void. A worked example is shown "
        f"on the last {PAGE} of the diary booklet.",
    ])


SITE_STAFF = {
    # site code: (department, pharmacist, research nurse, pharmacy telephone)
    "10": ("Department of urology and andrology", "Solveig Marchetti-Ruiz", "Capucine Lévêque-Tardy", "02 61 91 37 52"),
    "11": ("Pelvic floor unit", "Anatole Brévignon", "Jordan Mabboux", "03 53 01 22 90"),
    "12": ("Department of urology", "Perrine Gaudrillet", "Sixtine Haudebourg", "02 61 91 58 27"),
    "13": ("Functional urology unit", "Maël Coatanéa", "Rodrigue Vallentin", "04 65 71 09 48"),
    "14": ("Department of urology and continence", "Ludivine Ostermeyer", "Albane Frémicourt", "02 61 91 74 19"),
    "15": ("Continence clinic", "Félicien Arbogast", "Wassim Djeradi", "05 36 49 81 30"),
}  # fmt: skip


def section_design_details(doc: Any, t: Any) -> None:
    add_heading(doc, t, "6.6 Blinding", 2)
    paragraphs(doc, t, [
        f"Active and sham stimulators look, weigh and sound the same. Both show the same display during a "
        f"session, including the remaining time and the intensity bar. The only difference is that the sham "
        f"stimulator stops delivering pulses after the initial ramp. The {APP} application cannot tell the two "
        f"apart: the allocation is stored only in a sealed register of serial numbers held by {CROX}.",
        "The nurse who sets the intensity at the first visit knows the allocation, because the participant does "
        "not feel any stimulation after the ramp with a sham device. This nurse does not collect the diary, does "
        "not ask the global impression item and does not discuss the device with the assessor.",
        "At week 12, before the open extension starts, the participant answers the blinding question: active "
        "device, sham device or does not know. The answers are summarised by arm, and the primary analysis is "
        "repeated in the participants who answered that they did not know.",
        "Emergency unblinding is not expected to be needed, because the knowledge of the allocation does not "
        "change the treatment of any adverse event. If an investigator still needs it, the investigator calls "
        "the unblinding line of the contract research organisation, gives the participant number and the "
        "reason, and records the unblinding in the electronic case report form.",
    ])
    add_heading(doc, t, "6.7 Concomitant treatments and rescue treatment", 2)
    paragraphs(doc, t, [
        "Oral treatments for urgency are not allowed from screening to week 12. Diuretics, alpha-blockers and "
        "vaginal oestrogens are allowed if the dose has been stable for at least four weeks before screening and "
        "is kept stable until week 12, unless a change is needed for the participant's health.",
        "Rescue treatment may be given from week 6 if the participant reports that the symptoms have become "
        "worse than at baseline. The rescue treatment is chosen by the investigator. A participant who receives "
        "rescue treatment stays in the investigation and is counted as a non-responder in the primary analysis.",
        f"Pelvic floor muscle training, including {KEGEL}, is allowed and recorded. Participants who start it "
        f"during the investigation are asked to keep the same routine until week 12.",
    ])
    add_heading(doc, t, "6.8 Withdrawal and lost to follow-up", 2)
    paragraphs(doc, t, [
        "A participant may withdraw at any time. The investigator may stop the participation for safety, for a "
        "major deviation or for a pregnancy. The reason is recorded. A participant who stops using the device "
        "is asked to keep coming to the visits, so that the endpoints can still be measured.",
        "A participant who misses a visit is contacted three times, by telephone and by letter, over four weeks. "
        "If there is no answer, the participant is recorded as lost to follow-up at the date of the last contact.",
        "Withdrawn participants are not replaced. The data collected before withdrawal are kept and analysed, "
        "unless the participant objects to their use, as French law allows.",
    ])
    add_heading(doc, t, "6.9 End of the investigation", 2)
    paragraphs(doc, t, [
        "The end of the investigation is the last visit of the last participant. The planned duration is 18 "
        "months of inclusion and 6 months of follow-up. The sponsor informs the ethics committee and the "
        "competent authority within the legal timelines, and submits the clinical investigation report within "
        "one year.",
    ])


def section_statistics_details(doc: Any, t: Any) -> None:
    add_heading(doc, t, "7.4 Missing data", 2)
    paragraphs(doc, t, [
        "A diary day is complete when the participant has recorded at least one void and has ticked the box "
        "confirming the end of the day. The mean number of urgency episodes per day is computed over the complete "
        "days. A visit with fewer than two complete days is treated as missing.",
        "For the primary analysis, missing data at week 12 are imputed as non-response. The multiple imputation "
        "used in the sensitivity analysis is based on the arm, the stratification factors, the baseline value "
        "and the week 6 value. A tipping-point analysis shows how far the imputed values in the active arm would "
        "have to be from the observed values for the conclusion to change.",
    ])
    add_heading(doc, t, "7.5 Multiplicity", 2)
    paragraphs(doc, t, [
        "The secondary endpoints are tested in a fixed order, each at the 5 % level, only if the primary "
        "endpoint and every endpoint before it in the order are significant: urgency episodes at week 12, "
        "leakage episodes at week 12, voids per night at week 12, and the global impression item at week 12. "
        "The other analyses are descriptive.",
    ])
    add_heading(doc, t, "7.6 Subgroups", 2)
    subgroups = [
        ("sex", "women and men"),
        ("age", "under 65 years and 65 years or more"),
        ("urgency incontinence at baseline", "present and absent"),
        ("number of earlier oral treatments", "one and two or more"),
        ("site", "each of the six sites"),
        ("adherence", "below and above 80 % of planned sessions"),
    ]
    for factor, levels in subgroups:
        add_par(doc, t, (
            f"Subgroup by {factor} ({levels}): the responder rate is given by arm in each subgroup, with the "
            f"difference and its confidence interval, and a test of interaction is reported for information."
        ))
    add_heading(doc, t, "7.7 Software and validation", 2)
    paragraphs(doc, t, [
        f"The analyses are programmed in a validated statistical software by the statistics team of {CROX}. The "
        f"primary analysis is programmed twice, independently, and the results are compared before release. The "
        f"tables are reviewed by {STAT} and by the sponsor's medical expert, Dr {MEDICAL}.",
    ])


def section_data_details(doc: Any, t: Any) -> None:
    add_heading(doc, t, "8.2 Coding, queries and database lock", 2)
    paragraphs(doc, t, [
        f"Medical history and adverse events are coded with the current version of {MEDDRA} at the time of the "
        f"database lock. Concomitant treatments are coded with a drug dictionary. Coding is reviewed by the "
        f"sponsor's medical expert.",
        "Queries are raised in the electronic case report form, by automatic checks at data entry and by the "
        "data managers and monitors. The site answers each query within ten working days. A query is closed by "
        "the person who raised it.",
        "The database is locked when every query is closed, every serious adverse event is reconciled with the "
        "vigilance database, every device is reconciled and the blind data review meeting has taken place. The "
        "lock is documented and signed by the sponsor and the contract research organisation.",
    ])
    add_heading(doc, t, "8.3 Source documents", 2)
    paragraphs(doc, t, [
        "The medical file of the participant, the paper diary, the signed consent form and the session records "
        "exported from the tablet are source documents. The electronic case report form is the source for the "
        "data entered directly into it, which are listed in the monitoring plan.",
        "The paper diaries are kept at the site. A copy, on which the participant's name does not appear, is "
        "used by the assessor. The investigator gives the monitors, auditors and inspectors direct access to the "
        "source documents.",
    ])
    add_heading(doc, t, "8.4 Quality assurance and audits", 2)
    paragraphs(doc, t, [
        "The sponsor may audit any site, the contract research organisation and its own activities. An audit "
        "plan is written before the first inclusion. The competent authority may inspect any site; the "
        "investigator informs the sponsor at once if an inspection is announced.",
        "Findings of audits and inspections are followed by corrective and preventive actions, recorded in the "
        "quality system of the party concerned.",
    ])


def section_admin_details(doc: Any, t: Any) -> None:
    add_heading(doc, t, "12.1 Financing and insurance", 2)
    paragraphs(doc, t, [
        f"The investigation is financed by {SP}. Each site receives a fee per participant, set in the agreement "
        f"signed between the sponsor, the institution and the investigator. Participants receive no payment; "
        f"their travel expenses are reimbursed on presentation of receipts, up to a limit set in the "
        f"information sheet.",
    ])
    add_heading(doc, t, "12.2 Confidentiality", 2)
    paragraphs(doc, t, [
        "Investigators, site staff and the members of the committees keep confidential all information on the "
        "device and the investigation that is not public, and use it only for the investigation. This duty "
        "continues after the end of the investigation.",
        "The identity of participants is known only to the site team. Monitors, auditors and inspectors who see "
        "the source documents are bound by professional secrecy.",
    ])


def annex_sites(doc: Any, t: Any) -> None:
    add_heading(doc, t, "Annex D. Site details", 1)
    paragraphs(doc, t, [
        "This annex gives the practical details of each site. It is updated without an amendment when a member "
        "of a site team changes; the current version is kept in the investigator site file.",
    ])
    for s in SITES:
        dept, pharmacist, nurse, phone = SITE_STAFF[s[0]]
        add_heading(doc, t, f"⟦SITE|{s[1]}⟧", 2)
        add_table(doc, t, [
            ["Item", "Detail"],
            ["Department", dept],
            ["Address", f"⟦ADDRESS|{s[4]}⟧, ⟦POSTCODE|{s[3]}⟧ ⟦LOCATION|{s[2]}⟧"],
            ["Principal investigator", inv(s[5])],
            ["Sub-investigator", inv(s[6]) if s[6] else "None"],
            ["Pharmacist", f"⟦PERSON|{pharmacist}⟧, ⟦PHONE|{phone}⟧"],
            ["Research nurse", f"⟦PERSON|{nurse}⟧"],
        ])


def annex_committees(doc: Any, t: Any) -> None:
    add_heading(doc, t, "Annex E. Committees", 1)
    add_par(doc, t, "Steering committee:")
    add_table(doc, t, [
        ["Member", "Role"],
        [COORD, "Chair, coordinating investigator"],
        [inv("Raphaël Sauvignac"), "Investigator"],
        [inv("Hortense Lavaudieu"), "Investigator"],
        [f"Dr {MEDICAL}", f"Sponsor, {SP}"],
        [f"Mme {STAT}", f"Biostatistician, {CRO}"],
    ])
    add_par(doc, t, "Data monitoring committee, independent of the sponsor and of the sites:")
    add_table(doc, t, [
        ["Member", "Expertise"],
        [f"Pr {person('Bérénice Aufrère')}", "Urologist, chair"],
        [f"Dr {person('Corentin Halbwachs')}", "Urologist"],
        [f"M. {person('Joachim Siberchicot')}", "Statistician"],
    ])
    paragraphs(doc, t, [
        f"The data monitoring committee meets by video conference. Its first meeting is planned after the "
        f"randomisation of the fiftieth participant. The secretary of the committee, {CROLEAD}, sends the "
        f"minutes of the open session to the sponsor; the minutes of the closed session are kept by the chair.",
    ])


def annex_participant_instructions(doc: Any, t: Any) -> None:
    add_heading(doc, t, "Annex F. Summary of the instructions given to participants", 1)
    paragraphs(doc, t, [
        "The instructions below summarise the leaflet given to participants. They are written in plain language "
        "and were tested with five volunteers who were not taking part in the investigation.",
    ])
    steps = [
        "Sit down in a comfortable chair, with the foot flat on the floor.",
        "Wash and dry the skin of the inner ankle. Do not use cream on that day.",
        "Take a new pair of electrodes from the sealed bag and remove the plastic film.",
        "Place the round electrode behind the inner ankle bone, on the mark of the strap.",
        "Place the long electrode under the arch of the foot.",
        "Close the strap so that it holds the electrodes without being tight.",
        "Connect the cable to the stimulator and press the start button for two seconds.",
        "Wait for the intensity to rise. You may feel tingling in the sole or the toes.",
        "If the tingling becomes unpleasant, press the minus button until it is comfortable.",
        "Stay seated until the stimulator beeps three times and stops, after thirty minutes.",
        "Remove the strap and the electrodes. Throw the electrodes away with household waste.",
        "Look at the skin. Some redness is normal and should go within an hour.",
        "Put the stimulator back on its charger once a week, or when the battery symbol blinks.",
        "Write down in your diary any problem with the device and call the site if it happens again.",
    ]
    for i, step in enumerate(steps, 1):
        add_par(doc, t, f"Step {i}. {step}")
    paragraphs(doc, t, [
        "Do not use the device while driving, while standing or in the bath. Do not use it on the other ankle "
        "on the same day. Do not lend it to anyone.",
        "Call the site at once if the skin is blistered, burnt or broken, if you feel pain that does not stop "
        "when the stimulation stops, or if you notice swelling of the ankle.",
    ])


def annex_anticipated(doc: Any, t: Any) -> None:
    add_heading(doc, t, "Annex G. Anticipated adverse device effects", 1)
    add_table(doc, t, [
        ["Effect", "Expected frequency", "Usual course"],
        ["Redness at the electrode site", "Common", "Resolves within hours"],
        ["Itching at the electrode site", "Common", "Resolves within a day"],
        ["Tingling persisting after the session", "Uncommon", "Resolves within an hour"],
        ["Discomfort or pain during stimulation", "Uncommon", "Stops when the intensity is lowered"],
        ["Cramp of the foot or toes", "Uncommon", "Stops when the session stops"],
        ["Skin blister or superficial burn", "Rare", "Heals within one to two weeks"],
        ["Contact allergy to the hydrogel", "Rare", "Resolves when the electrodes are no longer used"],
        ["Ankle swelling", "Rare", "Assessed by the investigator; device paused"],
    ])
    paragraphs(doc, t, [
        "An event listed here is anticipated when its nature and severity match the description. An event that "
        "is more severe, more frequent or longer than described is unanticipated and is reported as such.",
    ])


def annex_changes(doc: Any, t: Any) -> None:
    add_heading(doc, t, "Annex H. Summary of changes from version 2.0 to version 3.0", 1)
    add_table(doc, t, [
        ["Section", "Change", "Reason"],
        ["2. Device", f"Firmware release 2.4 ({FW}) replaces release 2.3", "Correction of the battery level display"],
        ["2.1 Technical characteristics", "Intensity step reduced from 1 mA to 0.5 mA", "Finer setting requested by investigators"],
        ["6.4 Schedule", "Week 12 window widened to 7 days", "Holiday periods"],
        ["14. Adverse events", "Device deficiencies that might have led to a serious event reported within 3 days", "Alignment with the vigilance procedure"],
        ["Annex D", "Pharmacist of a site changed", "Staff change"],
    ])



def section_background(doc: Any, t: Any) -> None:
    add_heading(doc, t, "1.6 Background", 2)
    paragraphs(doc, t, [
        f"The syndrome of {OAB} is defined by urgency, usually with frequency and night-time voiding, "
        f"with or without urgency incontinence, in the absence of infection or other obvious cause. Its "
        f"frequency rises with age. Many people do not seek care, because they think the symptoms are a normal "
        f"part of ageing or because they are embarrassed to talk about them.",
        "The first steps of care are advice on fluid intake, caffeine and timed voiding, and pelvic floor muscle "
        "training. When these are not enough, oral treatments are offered. A large share of patients stop them "
        "within months, and the next options involve repeated injections into the bladder wall under cystoscopy "
        "or the surgical implantation of a stimulator.",
        f"Electrical stimulation of the {TIB} acts on the same spinal segments as the nerves of the bladder. The "
        f"exact mechanism is not settled; the leading explanation is a change in the reflexes that control the "
        f"bladder, which builds up with repeated sessions and fades when the sessions stop.",
        "Until now, stimulation has mostly been given in clinics with a fine needle inserted near the ankle. "
        "Surface electrodes avoid the needle, but they need a correct placement and a sufficient intensity, "
        "which is harder to achieve without a trained person. The investigational device was designed to make "
        "the placement simple and to keep the setting chosen at the site.",
        "Home treatment also changes the dose: daily sessions instead of weekly ones. Whether this gives a "
        "larger or faster effect is not known, and is one of the questions that the extension phase will "
        "describe, without a formal test.",
    ])
    add_heading(doc, t, "1.7 Definitions used in this plan", 2)
    add_table(doc, t, [
        ["Term", "Definition used in this plan"],
        ["Urgency episode", "A void, or a leakage, that the participant rates 3 or 4 on the daily urgency rating of Annex C"],
        ["Leakage episode", "Any involuntary loss of urine recorded in the diary, whatever the amount"],
        ["Night-time void", "A void after the participant has gone to bed with the intention to sleep and before getting up for the day"],
        ["Session", "One period of stimulation started by the participant, recorded by the application, lasting up to 30 minutes"],
        ["Completed session", "A session that lasted at least 25 minutes"],
        ["Adherence", "Number of completed sessions divided by the number of days since the first visit"],
        ["Baseline", "The mean of the complete days of the diary completed before the first visit"],
        ["Responder", "A participant whose mean number of urgency episodes per day falls by at least 50 % from baseline"],
        ["Adverse event", "Any untoward medical occurrence, illness, injury or clinical sign in a participant, whether or not related to the device"],
        ["Adverse device effect", "An adverse event related to the use of the device, including events due to a use error"],
        ["Serious adverse event", "An adverse event that led to death, to a serious deterioration in health, to hospitalisation or its prolongation, or to a medical or surgical intervention to prevent such a result"],
        ["Device deficiency", "Any shortfall of the device in identity, quality, durability, reliability, safety or performance, including a malfunction, a use error or inadequate labelling"],
    ])


def section_endpoints_rationale(doc: Any, t: Any) -> None:
    add_heading(doc, t, "5.4 Choice of the endpoints", 2)
    paragraphs(doc, t, [
        f"Urgency is the symptom that defines the condition and the one that participants describe as the most "
        f"bothersome. It is measured with a diary rather than a questionnaire, because a diary records each "
        f"episode when it happens and is less affected by recall. The three-day {DIARY} is a compromise between "
        f"accuracy and the burden on the participant.",
        "A responder threshold of 50 % was chosen because a reduction of this size is noticed by most patients "
        "and changes daily life. The continuous change in urgency episodes is analysed as a secondary endpoint, "
        "so that a smaller but consistent effect is not missed.",
        "The global impression item asks the participant to compare the bladder now with the bladder before "
        "treatment, on a seven-point scale from much worse to much better. It was written for this investigation "
        "and is not a published instrument.",
        "Adherence is recorded by the device and not by the participant, because self-reported use is often "
        "overestimated. The share of completed sessions is used to define the per-protocol set and to describe "
        "the relationship between use and effect.",
    ])


def section_responsibilities(doc: Any, t: Any) -> None:
    add_heading(doc, t, "6.10 Responsibilities", 2)
    add_table(doc, t, [
        ["Task", "Sponsor", "Contract research organisation", "Investigator"],
        ["Submission to the ethics committee and the competent authority", "Responsible", "Prepares the file", "Informed"],
        ["Site selection and initiation", "Approves", "Responsible", "Takes part"],
        ["Training of site teams on the device", "Responsible", "Attends", "Attends"],
        ["Information and consent of participants", "Provides the documents", "Checks at monitoring", "Responsible"],
        ["Randomisation list and blinding register", "Approves", "Responsible", "No access"],
        ["Supply and reconciliation of devices", "Provides the devices", "Responsible for shipping", "Keeps the log"],
        ["Data entry", "–", "Provides the system", "Responsible"],
        ["Monitoring", "Oversees", "Responsible", "Gives access"],
        ["Recording of adverse events", "–", "Checks", "Responsible"],
        ["Assessment and reporting of serious events to authorities", "Responsible", "Supports", "Reports to the sponsor"],
        ["Statistical analysis", "Approves the plan", "Responsible", "Steering committee reviews"],
        ["Clinical investigation report", "Responsible", "Writes the statistical part", "Coordinating investigator signs"],
        ["Archiving", "Sponsor files", "Transfers its files to the sponsor", "Site files"],
    ])
    paragraphs(doc, t, [
        "The principal investigator of each site may delegate tasks to qualified members of the site team. "
        "Each delegated task is recorded on the delegation log, signed by the principal investigator before the "
        "staff member performs the task. The principal investigator remains responsible for the conduct of the "
        "investigation at the site.",
        "A member of the site team who leaves is removed from the log and loses access to the electronic case "
        "report form on the same day. A new member is trained before being added to the log.",
    ])


def section_training_monitoring(doc: Any, t: Any) -> None:
    add_heading(doc, t, "6.11 Site initiation and training content", 2)
    topics = [
        ("plan overview", "objectives, design, eligibility criteria and schedule of visits", 30),
        ("device handling", "placement of the electrodes on a volunteer, intensity setting, charging and cleaning", 40),
        ("application", "pairing of the tablet, reading of the session records and export to the case report form", 20),
        ("blinding", "separation of the roles of the nurse who sets the device and of the assessor", 10),
        ("diary", "explanation of the daily urgency rating to participants and checks at each visit", 15),
        ("safety", "recording and reporting of adverse events and device deficiencies, with worked examples", 20),
        ("data protection", "use of participant numbers and initials, storage of the identification list", 5),
    ]
    rows = [["Topic", "Content", "Duration (minutes)"]]
    for topic, content, minutes in topics:
        rows.append([topic.capitalize(), content.capitalize(), str(minutes)])
    add_table(doc, t, rows)
    paragraphs(doc, t, [
        "Training is recorded on a training log signed by the trainer and the trainee. Staff who join after the "
        "initiation visit are trained by the monitor or by a trained member of the site team, using the same "
        "material.",
    ])
    add_heading(doc, t, "6.12 Monitoring visits", 2)
    visits = [
        ("Initiation visit", "Before the first screening", "Training, check of the premises, of the device storage and of the investigator site file"),
        ("First monitoring visit", "After the second randomisation", "Consent, eligibility, randomisation, device training records and first diaries"),
        ("Routine visits", "Every eight weeks while participants are active", "Source data verification, device accountability, adverse events and deviations"),
        ("Remote reviews", "Every month", "Missing data, open queries, visit windows, session records"),
        ("Close-out visit", "After the last visit of the last participant at the site", "Reconciliation of devices, archiving, open queries and final checks"),
    ]
    rows = [["Visit", "Timing", "Main content"]]
    rows += [list(v) for v in visits]
    add_table(doc, t, rows)
    paragraphs(doc, t, [
        "The frequency of routine visits may be increased at a site with a high rate of inclusion, a high rate "
        "of queries or a major deviation, and decreased at a site with a low rate of inclusion and good data "
        "quality. Any change is recorded in the monitoring plan.",
    ])


def section_device_handling(doc: Any, t: Any) -> None:
    add_heading(doc, t, "11.1 Storage, handling and returns", 2)
    paragraphs(doc, t, [
        "Stimulators and electrodes are stored at the site in a locked room or cupboard, at room temperature, "
        "away from direct sunlight. Electrodes are used before their expiry date. Damaged boxes are not used and "
        "are reported as device deficiencies.",
        "At the first visit the participant receives one stimulator, one charger, one strap, one tablet and a "
        "supply of electrodes for six weeks. At week 6 a new supply is given. Unused electrodes are returned at "
        "each visit and counted.",
        "A stimulator that fails is returned to the site, which exchanges it from its stock and sends the "
        "failed device back with the device deficiency form. The failed device is analysed by the sponsor, and "
        "the result of the analysis is sent to the site.",
        "At the end of the participation, the stimulator, the charger and the tablet are returned. The site "
        "checks that the session records were exported before sending the tablet back, and then erases it "
        "following the procedure in the investigator site file.",
    ])



def annex_information_sheet(doc: Any, t: Any) -> None:
    add_heading(doc, t, "Annex I. Participant information sheet (model for the sites)", 1)
    paragraphs(doc, t, [
        "Each site completes the boxes of this model with its own details before submission. The model below "
        f"shows the version completed for {site('11')}.",
    ])
    add_heading(doc, t, "Why are we asking you to take part?", 2)
    paragraphs(doc, t, [
        "You have bladder symptoms: a sudden need to pass urine that is hard to put off, and perhaps leaks "
        "before you reach the toilet. You have already tried at least one medicine, and it did not help enough "
        "or you could not take it. We are testing a small device that you wear on the ankle at home for half an "
        "hour a day. We want to know whether it reduces your symptoms.",
        "Taking part is your choice. If you say no, or if you stop later, your care will not change and you do "
        "not have to give a reason.",
    ])
    add_heading(doc, t, "What does the device do?", 2)
    paragraphs(doc, t, [
        "The device sends small electrical pulses through two sticky pads placed on the inner ankle and the sole "
        "of the foot. The pulses reach a nerve that runs from the ankle up to the lower back, where it meets the "
        "nerves of the bladder. Most people feel a tingling in the foot. It should not hurt.",
        "There are two kinds of devices in this investigation. One sends pulses during the whole session. The "
        "other sends pulses for a short time and then stops. You will not know which one you have, and neither "
        "will the person who looks at your diary. A computer chooses at random: two people out of three receive "
        "the first kind. After twelve weeks, everyone receives the first kind for twelve more weeks.",
    ])
    add_heading(doc, t, "What will happen if you take part?", 2)
    paragraphs(doc, t, [
        "You will come to the hospital five times over about six months. The first visit lasts about an hour, "
        "the others about thirty minutes. At home, you will use the device once a day and fill in a diary for "
        "three days before each visit. The diary asks you to note each time you pass urine and how urgent it was.",
        "We will test your urine and measure, with a small scanner placed on your belly, how much urine stays in "
        "your bladder after you have passed urine. No needle is used and no blood test is needed.",
    ])
    add_heading(doc, t, "What are the possible risks and discomforts?", 2)
    paragraphs(doc, t, [
        "The skin under the pads may become red or itchy. Rarely, a blister may appear if a pad comes off during "
        "a session. The tingling may be unpleasant; you can lower it at any time. If you have the device that "
        "stops sending pulses, your symptoms may stay the same for twelve weeks. If they get worse, your doctor "
        "can give you another treatment.",
    ])
    add_heading(doc, t, "What happens to your information?", 2)
    paragraphs(doc, t, [
        f"Your name will not appear on any document sent to the sponsor, {SP}. Your information will be "
        f"recorded under a number and your initials. Only the hospital team knows which number is yours. You "
        f"may ask to see your information, to correct it, or to object to its use, by writing to your doctor or "
        f"to the data protection officer of the sponsor at ⟦EMAIL|dpo@pellavane.example⟧.",
        "Your information will be kept for fifteen years after the end of the investigation, and then destroyed. "
        "The results of the investigation will be published without any information that could identify you.",
    ])
    add_heading(doc, t, "Who can you contact?", 2)
    paragraphs(doc, t, [
        f"Your doctor for this investigation is {inv('Noémie Kerjean-Duprat')}, {site('11')}, "
        f"⟦ADDRESS|3 rue du Docteur-Fargemont⟧, ⟦POSTCODE|21000⟧ ⟦LOCATION|Dijon⟧. You can call the research "
        f"nurse, M. ⟦PERSON|Jordan Mabboux⟧, on ⟦PHONE|03 53 01 22 81⟧ from Monday to Friday, or e-mail "
        f"⟦EMAIL|n.kerjean@hauts-pres.example⟧.",
        "In an emergency, call the emergency services as usual and show the card given to you at the first "
        "visit, which says that you are taking part in an investigation of a device.",
        f"This investigation received a favourable opinion from an ethics committee on {date('24 February 2027')} "
        f"and was authorised by the competent authority on {date('3 March 2027')}. It is registered under the "
        f"number {IDRCB}.",
    ])


def protocol_cip(out: Path, deny: dict[str, tuple[str, str, str]]) -> Any:
    t = Truth(FILE_NAME, deny)
    doc = base.new_document(
        t,
        f"Clinical investigation plan {STUDY} {ACR}",
        person("Kévin Trébuchet"),
        person("Inès Varoquier"),
    )
    base.set_company(doc, t, SPS)
    add_custom_properties(doc, t, [("StudyCode", STUDY), ("Contractor", CRO)])
    base.set_header_footer(
        doc, t,
        f"{SP} – {STUDY} ({ACR}) – Clinical investigation plan, version 3.0 of {V3}",
        f"Confidential – property of {SPS}",
    )
    add_page_field(doc.sections[0].footer.paragraphs[0])

    front_matter(doc, t)
    section_general(doc, t)
    section_background(doc, t)
    section_device(doc, t)
    section_justification(doc, t)
    section_risks(doc, t)
    section_objectives(doc, t)
    section_endpoints_rationale(doc, t)
    section_design(doc, t)
    section_design_details(doc, t)
    section_responsibilities(doc, t)
    section_training_monitoring(doc, t)
    section_statistics(doc, t)
    section_statistics_details(doc, t)
    section_data(doc, t)
    section_data_details(doc, t)
    section_admin(doc, t)
    section_admin_details(doc, t)
    section_consent(doc, t)
    section_safety(doc, t)
    section_end(doc, t)
    annexes(doc, t)
    annex_sites(doc, t)
    annex_committees(doc, t)
    annex_participant_instructions(doc, t)
    annex_anticipated(doc, t)
    annex_changes(doc, t)
    annex_information_sheet(doc, t)

    # Footnotes (referenced in sections 1.3, 3.1 and 14).
    add_footnotes(doc, [
        "Pellavane Medical SAS, extract of the trade and companies register, issued on 4 January 2027.",
        "Bench test report of the PLV-TS4 stimulator, firmware LORIOT 2.4, signed by Inès Varoquier.",
        "Out of office hours, the vigilance line is answered by the on-call physician at vigilance@pellavane.example.",
    ])
    t.add("footnotes", "SPONSOR", "Pellavane Medical SAS")
    t.add("footnotes", "DATE", "4 January 2027")
    t.add("footnotes", "PRODUCT", "PLV-TS4")
    t.add("footnotes", "TERM", "LORIOT")
    t.add("footnotes", "PERSON", "Inès Varoquier")
    t.add("footnotes", "EMAIL", "vigilance@pellavane.example")

    # Comment on the first paragraph of section 6.1, by the clinical project manager.
    target = next(p for p in doc.paragraphs if p.text.startswith("Randomisation is done"))
    comment = doc.add_comment(
        target.runs,
        text="Block sizes to be confirmed with Castelrive before the database is opened on 20 April 2027.",
        author="Kévin Trébuchet",
        initials="KT",
    )
    comment._comment_elm.set(qn("w:date"), "2027-03-08T10:00:00Z")
    t.add("comments", "TERM", "Castelrive")
    t.add("comments", "DATE", "20 April 2027")
    t.add("comment-author", "PERSON", "Kévin Trébuchet")
    t.notes.append("The comment initials 'KT' are an indirect identifier, replaced with the comment author.")

    add_heading(doc, t, "Document control", 1)
    # Tracked changes: the review date and the reviewer of the plan.
    p = doc.add_paragraph("Last review of this section: ")
    p._p.append(parse_xml(
        f'<w:del {nsdecls("w")} w:id="201" w:author="Ophélie Danjou-Marceau" w:date="2027-03-08T09:00:00Z">'
        "<w:r><w:delText>18 January 2027</w:delText></w:r></w:del>"
    ))
    p._p.append(parse_xml(
        f'<w:ins {nsdecls("w")} w:id="202" w:author="Ophélie Danjou-Marceau" w:date="2027-03-08T09:00:00Z">'
        "<w:r><w:t>8 March 2027</w:t></w:r></w:ins>"
    ))
    p.add_run(", checked by ")
    p._p.append(parse_xml(
        f'<w:ins {nsdecls("w")} w:id="203" w:author="Armelle Quintaval" w:date="2027-03-09T15:00:00Z">'
        "<w:r><w:t>Pr Quintaval</w:t></w:r></w:ins>"
    ))
    p.add_run(".")
    t.add("tracked-deletion", "DATE", "18 January 2027")
    t.add("tracked-insertion", "DATE", "8 March 2027")
    t.add("tracked-insertion", "INVESTIGATOR", "Pr Quintaval")
    t.add("revision-author", "PERSON", "Ophélie Danjou-Marceau", 2)
    t.add("revision-author", "INVESTIGATOR", "Armelle Quintaval")

    # Hyperlink with the project manager's name, e-mail address in its target.
    p = doc.add_paragraph("Questions on this plan: ")
    rid = doc.part.relate_to("mailto:k.trebuchet@pellavane.example", RT.HYPERLINK, is_external=True)
    p._p.append(parse_xml(
        f'<w:hyperlink {nsdecls("w", "r")} r:id="{rid}"><w:r><w:rPr><w:rStyle w:val="Hyperlink"/></w:rPr>'
        "<w:t>Kévin</w:t></w:r><w:r><w:t xml:space=\"preserve\"> Trébuchet</w:t></w:r></w:hyperlink>"
    ))
    t.add("hyperlink", "PERSON", "Kévin Trébuchet")
    t.add("hyperlink-target", "EMAIL", "k.trebuchet@pellavane.example")

    # Simple field holding the sponsor name.
    p = doc.add_paragraph("Document owner: ")
    p._p.append(parse_xml(
        f'<w:fldSimple {nsdecls("w")} w:instr=" DOCPROPERTY Company \\* MERGEFORMAT ">'
        "<w:r><w:t>Pellavane Medical SAS</w:t></w:r></w:fldSimple>"
    ))
    t.add("field", "SPONSOR", "Pellavane Medical SAS")

    # Text box with the CRO address.
    p = doc.add_paragraph("Shipping address for returned devices: ")
    p._p.append(parse_xml(
        f'<w:r {nsdecls("w")} xmlns:v="urn:schemas-microsoft-com:vml"><w:pict>'
        '<v:shape id="ReturnBox" type="#_x0000_t202" style="width:260pt;height:48pt">'
        "<v:textbox><w:txbxContent><w:p><w:r><w:t>Castelrive Clinical Research, "
        "40 cours des Tanneurs-Neufs, 33300 Bordeaux</w:t></w:r></w:p>"
        "</w:txbxContent></v:textbox></v:shape></w:pict></w:r>"
    ))
    t.add("textbox", "TERM", "Castelrive Clinical Research")
    t.add("textbox", "ADDRESS", "40 cours des Tanneurs-Neufs")
    t.add("textbox", "POSTCODE", "33300")
    t.add("textbox", "LOCATION", "Bordeaux")

    # Picture with a name and an alternative text.
    doc.add_paragraph("Figure 1. The stimulator on the ankle strap.")
    doc.add_picture(base.io.BytesIO(base.tiny_png()))
    docpr = doc.inline_shapes[0]._inline.docPr
    docpr.set("descr", "TIBRAVIA stimulator by Pellavane Medical")
    docpr.set("name", "Drawing PLV-TS4")
    t.add("alt-text", "PRODUCT", "TIBRAVIA")
    t.add("alt-text", "SPONSOR", "Pellavane Medical")
    t.add("alt-text", "PRODUCT", "PLV-TS4")

    t.notes.extend([
        "Third fictitious study of the test set: clinical investigation plan of an invented medical device, "
        "laid out under the section headings of Annex A of ISO 14155. Written for this test set (18 December "
        "2026), generated by cip/generate.py; no text is taken from the standard, a public register or a real "
        "plan. Every organisation, product, study, site, person, address, identifier and date is invented.",
        f"Participant numbers follow the study pattern {PARTICIPANT_PATTERN} (FR-67).",
        "Counts are exclusive: a value inside a longer listed value of the same part is not counted again "
        "(for example Pellavane Medical inside Pellavane Medical SAS, PLV-TS4 inside PLV-TS4-301).",
        "E-mail addresses on the sponsor domain contain a denylist term: one EMAIL code is expected for the "
        "whole address (FR-70).",
        "Traps to keep: 'page' (investigator Clémence Page), 'Kegel exercises' (investigator Mathilde Kegel), "
        "and the eponyms 'Valsalva manoeuvre' and 'Foley catheter'.",
        "The values written in the hyperlink, the field, the text box and the tracked changes are not counted "
        "in body.",
    ])
    base.save_docx(doc, out / FILE_NAME)
    return t


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    src = args.output / "source"
    exp = args.output / "expected"
    src.mkdir(parents=True, exist_ok=True)
    exp.mkdir(parents=True, exist_ok=True)
    deny = base.load_denylist(HERE / "lists" / "denylist.txt")
    truth = protocol_cip(src, deny)
    truth.dump(exp / f"{truth.file_name}.json")


if __name__ == "__main__":
    main()
