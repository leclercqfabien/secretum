# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Generate the CALANQUE study: an English protocol synopsis of a medicinal product.

It measures the detection on a study that the detection rules were not written
with (TR-17): once the measurement is recorded, no rule is adjusted to this document
without saying so in the test report. Every sentence was written for this test set.
Every organisation, product, study, site, person, address, number and date is
invented; the towns are real. Any resemblance to a real organisation, product or
person is coincidental.

Usage:
    python generate.py OUTPUT_DIR      # writes OUTPUT_DIR/source and OUTPUT_DIR/expected

The output is deterministic. The helpers and the inline markup (⟦CATEGORY|value⟧,
⟦KEEP|value⟧) are those of the STUDY-99 generator.
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("study99_generate", HERE.parent / "study99" / "generate.py")
assert _spec is not None and _spec.loader is not None
base: Any = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)
base.DENYLIST_CATEGORIES.update({"CRO", "VENDOR"})

FILE_NAME = "protocol-synopsis-en.docx"

SP = "⟦SPONSOR|Orvandel Biosciences⟧"
SPL = "⟦SPONSOR|Orvandel Biosciences Ltd⟧"
SPX = "⟦SPONSOR|Orvandel⟧"
CRO = "⟦CRO|Brennmoor Clinical Services⟧"
CROX = "⟦CRO|Brennmoor⟧"
LAB = "⟦VENDOR|Lumiquay Laboratories⟧"
LABX = "⟦VENDOR|Lumiquay⟧"
EDC = "⟦VENDOR|Tessellis⟧"
CODE = "⟦PRODUCT|ORV-5120⟧"
INN = "⟦PRODUCT|nerulafant⟧"
STUDY = "⟦STUDY|ORV-5120-304⟧"
ACR = "⟦STUDY|CALANQUE⟧"
EUCT = "⟦STUDY|2027-509876-14-00⟧"
PREV = "⟦STUDY|ORV-5120-202⟧"
PREVA = "⟦STUDY|GOELAND⟧"
LCQ = "⟦KEEP|Leicester Cough Questionnaire⟧"
CHANGE = "⟦KEEP|Change from baseline⟧"
AE = "⟦KEEP|adverse events⟧"


def protocol(out: Path, deny: dict[str, tuple[str, str, str]]) -> Any:
    t = base.Truth(FILE_NAME, deny)
    doc = base.new_document(
        t, f"{STUDY} protocol synopsis", "⟦PERSON|Philippa Dunmarrow⟧", "⟦PERSON|Loïc Gwernig⟧"
    )
    base.set_company(doc, t, SPL)
    base.set_header_footer(
        doc, t,
        f"{SP} – {STUDY} – Protocol synopsis, version 2.0 of ⟦DATE|14 May 2027⟧",
        f"Confidential – property of {SPL}",
    )

    def par(text: str) -> None:
        base.add_par(doc, t, text)

    def head(text: str, level: int = 1) -> None:
        base.add_heading(doc, t, text, level)

    head(f"Protocol synopsis – {ACR}")
    base.add_table(doc, t, [
        ["Item", "Description"],
        ["Title", f"A randomised, double-blind, placebo-controlled trial of {INN} ({CODE}) in adults "
                  "with refractory chronic cough"],
        ["Protocol number", STUDY],
        ["EU CT number", EUCT],
        ["Sponsor", f"{SPL}, ⟦ADDRESS|17 Fennel Street⟧, ⟦LOCATION|Leeds⟧, United Kingdom"],
        ["Contract research organisation", f"{CRO}, ⟦LOCATION|Ghent⟧, Belgium"],
        ["Central laboratory", LAB],
        ["Phase", "Phase III"],
        ["Planned period", "First visit in ⟦DATE|September 2027⟧, last visit in ⟦DATE|March 2029⟧"],
    ])

    head("1. Contacts")
    base.add_table(doc, t, [
        ["Role", "Name", "Organisation", "Contact"],
        ["Medical monitor", "Dr ⟦PERSON|Rosalind Peverhurst⟧", SP, "⟦EMAIL|r.peverhurst@orvandel.example⟧"],
        ["Clinical project manager", "⟦PERSON|Loïc Gwernig⟧", CRO, "⟦EMAIL|l.gwernig@brennmoor.example⟧"],
        ["Biostatistician", "⟦PERSON|Wen-Hui Tsakiris⟧", CRO, "⟦PHONE|+44 20 7946 0312⟧"],
        ["Data manager", "⟦PERSON|Océane Marzelière⟧", CRO, "⟦PHONE|+33 1 99 00 63 18⟧"],
        ["Pharmacovigilance officer", "⟦PERSON|Fergus Allanby⟧", SP, "⟦EMAIL|safety@orvandel.example⟧"],
        ["Laboratory project lead", "⟦PERSON|Beatriz Quintanar⟧", LAB, "⟦PHONE|+44 20 7946 0377⟧"],
    ])

    head("2. Background and rationale")
    par(f"Chronic cough that persists despite treatment of its causes has a heavy impact on daily life. {INN}, "
        f"developed by {SPX} under the code {CODE}, blocks a receptor of the airway sensory nerves.")
    par(f"In the phase II trial {PREV} ({PREVA}), 24-hour cough frequency fell by a third at the highest dose. "
        "Taste disturbance was the most frequent complaint and led two participants to stop. The results were "
        "presented by ⟦PERSON|Rosalind Peverhurst⟧ in ⟦LOCATION|Nice⟧ on ⟦DATE|11 October 2026⟧.")

    head("3. Objectives and endpoints")
    base.add_table(doc, t, [
        ["Objective", "Endpoint"],
        ["Primary: effect on cough frequency", f"{CHANGE} in 24-hour cough frequency at Week 24"],
        ["Secondary: quality of life", f"{CHANGE} in the {LCQ} total score at Week 24"],
        ["Secondary: safety", f"Frequency and severity of {AE}, vital signs, laboratory values"],
    ])
    par("Subgroups are described by age, sex and duration of cough. No other subgroup is planned.")

    head("4. Design")
    par(f"{ACR} is a parallel-group trial with a two-week run-in period. Participants are allocated in a 1:1 "
        f"ratio to {INN} 45 mg or placebo, twice daily for 24 weeks, through the randomisation module of {EDC}. "
        "Neither the participants nor the site staff know the treatment.")
    par("About 420 participants will be included at five sites. Each participant receives a number such as "
        "⟦PATIENT|304-12-007⟧, never used again after a withdrawal.")

    head("5. Population")
    par("Adults aged 18 to 80 years with cough for more than one year may take part. Current smokers and persons "
        "with a creatinine clearance below 30 mL/min (⟦KEEP|Cockcroft-Gault⟧) may not.")
    par("Women who may become pregnant must use effective contraception. Travel to sites is reimbursed on receipt.")

    head("6. Sites and investigators")
    base.add_table(doc, t, [
        ["Site", "Hospital", "City", "Principal investigator"],
        ["11", "⟦SITE|Centre hospitalier des Trois-Balmes⟧", "⟦LOCATION|Grenoble⟧", "Prof. ⟦INVESTIGATOR|Solène Archambeault⟧"],
        ["12", "⟦SITE|Hôpital du Haut-Lieuvray⟧", "⟦LOCATION|Nancy⟧", "Dr ⟦INVESTIGATOR|Tanguy Le Floc'hlay⟧"],
        ["13", "⟦SITE|Clinique des Embruns-Gris⟧", "⟦LOCATION|Brest⟧", "Dr ⟦INVESTIGATOR|Mireille Cazaubiel⟧"],
        ["14", "⟦SITE|Institut thoracique de Merlevent⟧", "⟦LOCATION|Clermont-Ferrand⟧", "Dr ⟦INVESTIGATOR|Idriss Benkerrou⟧"],
        ["15", "⟦SITE|Thornwick Infirmary⟧", "⟦LOCATION|Leeds⟧", "Dr ⟦INVESTIGATOR|Harriet Olverson⟧"],
    ])
    par("⟦INVESTIGATOR|Prof. Archambeault⟧ is the coordinating investigator and signs the final report. Her team at "
        "⟦SITE|CH des Trois-Balmes⟧ (⟦ADDRESS|8 avenue des Gentianes⟧, ⟦POSTCODE|38000⟧ ⟦LOCATION|Grenoble⟧) trains the "
        "other sites in the use of the cough recorder. Two sub-investigators, ⟦PERSON|Edmée Vaucorbeil⟧ and "
        "⟦PERSON|Piotr Zalewicki⟧, replace her when she is away.")
    par("The kick-off meeting takes place in ⟦LOCATION|Clermont-Ferrand⟧ on ⟦DATE|2 July 2027⟧; investigators who "
        "cannot attend are trained remotely by ⟦PERSON|Océane Marzelière⟧.")

    head("7. Treatments")
    par(f"Tablets of {CODE} and placebo are identical. {CROX} ships them to the pharmacies at a controlled "
        "temperature. Returned tablets are counted at each visit and destroyed after reconciliation.")

    head("8. Safety")
    par(f"Investigators report serious {AE} within 24 hours to ⟦EMAIL|safety@orvandel.example⟧. The data monitoring "
        "committee is chaired by Prof. ⟦PERSON|Cornelius Aldebrink⟧, of ⟦LOCATION|Utrecht⟧; its other members are "
        "⟦PERSON|Ingeborg Stavnes⟧ and ⟦PERSON|Thaddeus Okonjima⟧.")
    par("The committee may recommend that the trial be stopped if more than 5 % of participants have severe taste loss.")

    head("9. Statistics")
    par("With 210 participants per group, the trial has 90 % power to show a relative reduction of 25 %. Two doses "
        "are not compared, so that no ⟦KEEP|Bonferroni⟧ correction is needed. Missing values are imputed under a "
        "missing-at-random assumption, then under less favourable ones.")
    par("Analyses follow the plan signed by ⟦PERSON|Wen-Hui Tsakiris⟧ before the database lock, expected on "
        "⟦DATE|30 April 2029⟧.")

    head("10. Data and samples")
    par(f"Data are entered in {EDC}. Blood samples go to {LABX} within 48 hours, labelled with the participant "
        "number and the visit only. The trial follows ⟦KEEP|Good Clinical Practice⟧ and the General Data Protection "
        "Regulation.")

    head("11. Résumé en français")
    par(f"Cette étude randomisée en double aveugle évalue le {INN} chez des adultes atteints d'une toux chronique "
        "réfractaire. Elle est menée en France et au Royaume-Uni, avec le soutien du promoteur, et la "
        "coordination est assurée par le ⟦INVESTIGATOR|Dr Benkerrou⟧ pour les centres de la région.")
    par("Les participants peuvent poser leurs questions à ⟦PERSON|Maëlys Kerdraon⟧, infirmière de recherche à "
        "⟦LOCATION|Brest⟧, au ⟦PHONE|02 61 91 45 72⟧.")

    head("Signatures")
    base.add_table(doc, t, [
        ["Name", "Function", "Date"],
        ["⟦PERSON|Philippa Dunmarrow⟧", "Head of clinical development", "⟦DATE|17 May 2027⟧"],
        ["⟦INVESTIGATOR|Solène Archambeault⟧", "Coordinating investigator", "⟦DATE|19 May 2027⟧"],
    ])
    t.notes.extend([
        "CALANQUE study: English protocol synopsis of an invented medicinal product, written for this test set "
        "(30 December 2026) to measure the detection on a study whose lists are empty (TR-17).",
        "Participant numbers follow the pattern 304-NN-NNN (FR-67).",
        "Counts are exclusive: a value inside a longer listed value of the same part is not counted again.",
        "Nice and Nancy are towns whose name has another usual meaning: a person decides (FR-40, FR-82).",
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
    truth = protocol(src, base.load_denylist(HERE / "lists" / "denylist.txt"))
    truth.dump(exp / f"{truth.file_name}.json")


if __name__ == "__main__":
    main()
