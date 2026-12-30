# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Generate the CALANQUE study: the synopsis, in English, of a medicinal product trial.

The headings are those that a trial synopsis usually has; the elements of the design follow
the synopsis of the ICH M11 protocol template. It is a synopsis, not a protocol.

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

from docx.shared import Cm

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


def synopsis(out: Path, deny: dict[str, tuple[str, str, str]]) -> Any:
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

    def bullets(*texts: str) -> None:
        for text in texts:
            base.add_par(doc, t, text, style="List Bullet")

    def head(text: str, level: int = 1) -> None:
        base.add_heading(doc, t, text, level)

    def table(*rows: list[str]) -> None:
        base.add_table(doc, t, list(rows))

    head("Protocol synopsis", 0)
    table(
        ["Trial identification", ""],
        ["Full title", f"A randomised, double-blind, placebo-controlled, parallel-group, phase III trial of the "
                       f"efficacy and safety of {INN} ({CODE}) over 24 weeks in adults with refractory chronic cough"],
        ["Short title", f"{INN} in refractory chronic cough"],
        ["Trial acronym", ACR],
        ["Sponsor protocol identifier", STUDY],
        ["Version number and date", "2.0, ⟦DATE|14 May 2027⟧"],
        ["EU CT number", EUCT],
        ["Trial phase", "Phase III"],
        ["Sponsor name and address", f"{SPL}, ⟦ADDRESS|17 Fennel Street⟧, ⟦LOCATION|Leeds⟧, United Kingdom"],
        ["Contract research organisation and legal representative in the European Union",
         f"{CRO}, ⟦LOCATION|Ghent⟧, Belgium"],
        ["Central laboratory", LAB],
        ["Medical expert contact", "Dr ⟦PERSON|Rosalind Peverhurst⟧, ⟦EMAIL|r.peverhurst@orvandel.example⟧"],
        ["Coordinating investigator", "Prof. ⟦INVESTIGATOR|Solène Archambeault⟧, "
         "⟦SITE|Centre hospitalier des Trois-Balmes⟧, ⟦LOCATION|Grenoble⟧"],
        ["Planned trial period", "First participant, first visit: ⟦DATE|September 2027⟧. "
                                 "Last participant, last visit: ⟦DATE|March 2029⟧."],
    )

    head("1. Background and rationale")
    par(f"Chronic cough that persists despite treatment of its causes has a heavy impact on daily life. {INN}, "
        f"developed by {SPX} under the code {CODE}, blocks a receptor of the airway sensory nerves.")
    par(f"In the phase II trial {PREV} ({PREVA}), 24-hour cough frequency fell by a third at the highest dose. "
        "Taste disturbance was the most frequent complaint and led two participants to stop. The results were "
        "presented by ⟦PERSON|Rosalind Peverhurst⟧ in ⟦LOCATION|Nice⟧ on ⟦DATE|11 October 2026⟧. The benefit "
        "expected on cough is considered to outweigh this reversible effect.")

    head("2. Objectives, endpoints and estimands")
    table(
        ["Objective", "Endpoint"],
        ["Primary: to show that the active treatment reduces cough frequency more than placebo",
         f"{CHANGE} in 24-hour cough frequency at Week 24, measured with an ambulatory recorder"],
        ["Secondary: to assess the effect on quality of life", f"{CHANGE} in the {LCQ} total score at Week 24"],
        ["Secondary: to assess the effect on cough severity",
         f"{CHANGE} in the weekly mean of a 100 mm visual analogue scale at Week 24"],
        ["Secondary: to assess safety and tolerability",
         f"Frequency and severity of {AE}, vital signs, electrocardiograms and laboratory values up to Week 26"],
    )
    par("Primary estimand:")
    bullets(
        "Population: adults with refractory chronic cough who meet the eligibility criteria.",
        "Treatment: 45 mg twice daily compared with matching placebo.",
        "Variable: ratio to baseline of 24-hour cough frequency at Week 24.",
        "Intercurrent events: early discontinuation of treatment is handled by a treatment policy strategy; "
        "use of a prohibited antitussive by a hypothetical strategy.",
        "Population-level summary: ratio of the geometric means of the two groups.",
    )

    head("3. Overall design")
    table(
        ["Element", "Description"],
        ["Intervention model", "Parallel group"],
        ["Control type", "Placebo"],
        ["Control description", "Tablet identical in appearance and taste, without active substance"],
        ["Intervention assignment method",
         f"Central randomisation in a 1:1 ratio, by permuted blocks, through the randomisation module of {EDC}"],
        ["Stratification", "Country; 24-hour cough frequency at baseline (below 20 coughs per hour, 20 or more)"],
        ["Number of arms", "Two"],
        ["Trial blind schema", "Double-blind"],
        ["Blinded roles", "Participants, investigators, site staff, laboratory staff, outcome assessors, sponsor"],
        ["Adaptive trial design", "No"],
        ["Master protocol", "No"],
        ["Drug/device combination product", "No"],
        ["Number of participants", "420 randomised, 210 per arm"],
        ["Site distribution and geographic scope", "Multicentre, in France and in the United Kingdom; "
                                                   "the first five sites are listed in section 11"],
        ["Duration for each participant", "Up to 30 weeks: screening 2 weeks, run-in 2 weeks, treatment 24 weeks, "
                                          "safety follow-up 2 weeks"],
        ["Committees", "Independent data monitoring committee; steering committee"],
        ["Participant numbers", "Each participant receives a number such as ⟦PATIENT|304-12-007⟧, never used again "
                                "after a withdrawal"],
    )

    head("4. Trial population")
    par("Main inclusion criteria:")
    bullets(
        "Age 18 to 80 years.",
        "Cough for more than one year, refractory to the treatment of its causes or unexplained.",
        "Score of 40 mm or more on the cough severity scale at screening and at baseline.",
        "Effective contraception for women of childbearing potential, up to 4 weeks after the last dose.",
        "Written informed consent.",
    )
    par("Main exclusion criteria:")
    bullets(
        "Current smoking, or cessation less than 12 months before screening.",
        "Respiratory infection in the 4 weeks before screening.",
        "Treatment with an angiotensin-converting enzyme inhibitor in the 3 months before screening.",
        "Creatinine clearance below 30 mL/min (⟦KEEP|Cockcroft-Gault⟧).",
        "Pregnancy or breast-feeding.",
    )

    head("5. Trial intervention")
    table(
        ["", "Active arm", "Control arm"],
        ["Product", CODE, "Placebo"],
        ["Pharmaceutical form", "Film-coated tablet", "Film-coated tablet"],
        ["Dose and regimen", "45 mg twice daily", "One tablet twice daily"],
        ["Route", "Oral", "Oral"],
        ["Duration", "24 weeks", "24 weeks"],
    )
    par(f"The dose is not modified during the trial. {CROX} ships the tablets to the pharmacies at a controlled "
        "temperature. Returned tablets are counted at each visit and destroyed after reconciliation. Opioid "
        "antitussives, gabapentin and pregabalin are prohibited from the run-in period to Week 24.")

    head("6. Trial schema")
    table(
        ["Screening", "Run-in", "Randomisation", "Double-blind treatment", "Follow-up"],
        ["Week -4 to Week -2", "Week -2 to Day 1", "Day 1", "Day 1 to Week 24", "Week 24 to Week 26"],
        ["Eligibility", "Placebo, single-blind", "1:1", "Active arm (n = 210) or control arm (n = 210)", "No treatment"],
    )

    head("7. Schedule of activities")
    table(
        ["Activity", "Week -4", "Week -2", "Day 1", "Week 4", "Week 12", "Week 24", "Week 26"],
        ["Informed consent", "X", "", "", "", "", "", ""],
        ["Eligibility criteria", "X", "X", "X", "", "", "", ""],
        ["Randomisation", "", "", "X", "", "", "", ""],
        ["24-hour cough recording", "", "X", "", "X", "X", "X", ""],
        ["Quality of life questionnaire", "", "", "X", "X", "X", "X", ""],
        ["Physical examination, vital signs", "X", "", "X", "X", "X", "X", "X"],
        ["12-lead electrocardiogram", "X", "", "X", "", "X", "X", ""],
        ["Haematology and biochemistry", "X", "", "X", "X", "X", "X", "X"],
        ["Pregnancy test", "X", "", "X", "X", "X", "X", "X"],
        ["Dispensing and count of tablets", "", "X", "X", "X", "X", "X", ""],
        ["Safety reporting", "X", "X", "X", "X", "X", "X", "X"],
    )
    schedule = doc.tables[-1]
    schedule.autofit = False
    for column, width in zip(schedule.columns, [5.0] + [1.5] * 7, strict=True):
        for cell in column.cells:
            cell.width = Cm(width)

    head("8. Safety")
    par(f"Investigators report serious {AE} within 24 hours to ⟦EMAIL|safety@orvandel.example⟧. Taste disturbance is "
        "an event of special interest. The data monitoring committee is chaired by Prof. ⟦PERSON|Cornelius Aldebrink⟧, "
        "of ⟦LOCATION|Utrecht⟧; its other members are ⟦PERSON|Ingeborg Stavnes⟧ and ⟦PERSON|Thaddeus Okonjima⟧.")
    par("The committee may recommend that the trial be stopped if more than 5 % of participants have severe taste loss.")

    head("9. Statistical considerations")
    par("Sample size: with 210 participants per arm and 10 % of early withdrawals, the trial has 90 % power, at a "
        "two-sided significance level of 5 %, to show a relative reduction of 25 %, for a standard deviation of 0.86 "
        "on the logarithmic scale.")
    par("Primary analysis: the logarithm of the ratio to baseline is analysed in all randomised participants with a "
        "mixed model for repeated measures, with treatment, visit, country and baseline value as covariates. Missing "
        "values are imputed under a missing-at-random assumption, then under less favourable ones.")
    par("Multiplicity: the secondary endpoints are tested in a fixed order, so that no ⟦KEEP|Bonferroni⟧ correction is "
        "needed. No interim analysis of efficacy is planned. Subgroups are described by age, sex and duration of cough.")
    par("Analyses follow the plan signed by ⟦PERSON|Wen-Hui Tsakiris⟧ before the database lock, expected on "
        "⟦DATE|30 April 2029⟧.")

    head("10. Ethics, data and samples")
    par(f"The trial follows the protocol, ⟦KEEP|Good Clinical Practice⟧, Regulation (EU) No 536/2014 and the General "
        f"Data Protection Regulation. Data are entered in {EDC}. Blood samples go to {LABX} within 48 hours, labelled "
        "with the participant number and the visit only.")

    head("11. Trial organisation")
    table(
        ["Role", "Name", "Organisation", "Contact"],
        ["Clinical project manager", "⟦PERSON|Loïc Gwernig⟧", CRO, "⟦EMAIL|l.gwernig@brennmoor.example⟧"],
        ["Biostatistician", "⟦PERSON|Wen-Hui Tsakiris⟧", CRO, "⟦PHONE|+44 20 7946 0312⟧"],
        ["Data manager", "⟦PERSON|Océane Marzelière⟧", CRO, "⟦PHONE|+33 1 99 00 63 18⟧"],
        ["Pharmacovigilance officer", "⟦PERSON|Fergus Allanby⟧", SP, "⟦EMAIL|safety@orvandel.example⟧"],
        ["Laboratory project lead", "⟦PERSON|Beatriz Quintanar⟧", LAB, "⟦PHONE|+44 20 7946 0377⟧"],
    )
    par("First sites:")
    table(
        ["Site", "Hospital", "City", "Principal investigator"],
        ["11", "⟦SITE|Centre hospitalier des Trois-Balmes⟧", "⟦LOCATION|Grenoble⟧", "Prof. ⟦INVESTIGATOR|Solène Archambeault⟧"],
        ["12", "⟦SITE|Hôpital du Haut-Lieuvray⟧", "⟦LOCATION|Nancy⟧", "Dr ⟦INVESTIGATOR|Tanguy Le Floc'hlay⟧"],
        ["13", "⟦SITE|Clinique des Embruns-Gris⟧", "⟦LOCATION|Brest⟧", "Dr ⟦INVESTIGATOR|Mireille Cazaubiel⟧"],
        ["14", "⟦SITE|Institut thoracique de Merlevent⟧", "⟦LOCATION|Clermont-Ferrand⟧", "Dr ⟦INVESTIGATOR|Idriss Benkerrou⟧"],
        ["15", "⟦SITE|Thornwick Infirmary⟧", "⟦LOCATION|Leeds⟧", "Dr ⟦INVESTIGATOR|Harriet Olverson⟧"],
    )
    par("⟦INVESTIGATOR|Prof. Archambeault⟧ signs the final report. Her team at ⟦SITE|CH des Trois-Balmes⟧ "
        "(⟦ADDRESS|8 avenue des Gentianes⟧, ⟦POSTCODE|38000⟧ ⟦LOCATION|Grenoble⟧) trains the other sites in the use of "
        "the cough recorder. Two sub-investigators, ⟦PERSON|Edmée Vaucorbeil⟧ and ⟦PERSON|Piotr Zalewicki⟧, replace "
        "her when she is away. The investigator meeting takes place in ⟦LOCATION|Clermont-Ferrand⟧ on "
        "⟦DATE|2 July 2027⟧.")

    head("12. Résumé en français")
    par(f"Cette étude randomisée en double aveugle évalue le {INN} chez des adultes atteints d'une toux chronique "
        "réfractaire. Elle est menée en France et au Royaume-Uni, avec le soutien du promoteur, et la "
        "coordination est assurée par le ⟦INVESTIGATOR|Dr Benkerrou⟧ pour les centres de la région.")
    par("Les participants peuvent poser leurs questions à ⟦PERSON|Maëlys Kerdraon⟧, infirmière de recherche à "
        "⟦LOCATION|Brest⟧, au ⟦PHONE|02 61 91 45 72⟧.")

    head("Approval")
    table(
        ["Name", "Function", "Date"],
        ["⟦PERSON|Philippa Dunmarrow⟧", "Head of clinical development", "⟦DATE|17 May 2027⟧"],
        ["⟦INVESTIGATOR|Solène Archambeault⟧", "Coordinating investigator", "⟦DATE|19 May 2027⟧"],
    )
    t.notes.extend([
        "CALANQUE study: English protocol synopsis of an invented medicinal product, written for this test set "
        "(30 December 2026), laid out as a trial synopsis, to measure the detection on a study whose lists are empty (TR-17).",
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
    truth = synopsis(src, base.load_denylist(HERE / "lists" / "denylist.txt"))
    truth.dump(exp / f"{truth.file_name}.json")


if __name__ == "__main__":
    main()
