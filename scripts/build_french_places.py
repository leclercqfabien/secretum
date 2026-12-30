# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Build ``src/secretum/detect/data/french_places.tsv`` from the FINESS extract (FR-82).

FINESS is the French national register of health establishments, open data under
the Licence Ouverte: "Extraction du fichier des établissements", structures file
``etalab-cs1100502-stock-<date>.csv``, on https://www.data.gouv.fr/datasets/
finess-extraction-du-fichier-des-etablissements.

    python scripts/build_french_places.py EXTRACT.csv EXTRACT-DATE

A development tool, run by hand when the list is updated: Secretum never runs it and
never downloads the extract (SR-08). The output holds names of public hospitals and
clinics and of the towns where they are.

Lines of the output: ``town<TAB>words``, or ``site<TAB>words`` for the proper part
of the name of a hospital ("Hôpital Pontchaillou": ``pontchaillou``), or
``full<TAB>words`` for a name that is kept whole ("Institut Bergonié"). The words are
in lower case, without accent, apostrophe or hyphen, and without linking words, except
the article at the start of the name of a town ("la rochelle").
"""

import csv
import re
import sys
import unicodedata
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "src/secretum/detect/data/french_places.tsv"
SOURCE = "https://www.data.gouv.fr/datasets/finess-extraction-du-fichier-des-etablissements"

HOSPITAL_CATEGORIES = frozenset("101 106 109 115 122 128 129 131 161 292 355 365 697 698".split())
"""FINESS categories of the hospitals, clinics and cancer centres."""
TOWN_WIDTH = 32
"""Width of the "postcode and town" field: a value this long may be cut."""

LINKS = frozenset("a au aux d de des du en et l la le les sous sur".split())
NOT_A_TOWN = frozenset({"eu"})
"""Eu (Seine-Maritime): in a trial document, "EU" is the European Union."""

_SITE = re.compile(
    r"\b(?:hopital|hopitaux|hop|clinique|clin|cl|polyclinique|ch|chu|chru|chr|chi|chs"
    r"|centre hospitalier(?: (?:universitaire|regional|intercommunal|specialise|general))*)\b"
)
_FULL = re.compile(r"\b(?:institut|fondation)\b")
# Words that end the proper part of a name, or that are not proper to one hospital.
GENERIC = frozenset(
    """
    accueil activite activites addictologie administratif adolescent adolescents ado ados adulte
    adultes adult aigu ambulatoire annexe antenne aphm aphp appartement association autonomie
    bat batiment cabinet cancer cancerologie cardio cardiologie cardiologique cardiovasculaire
    cattg cattp centre centres cegidd chirurgical chirurgicale chirurgie cite cmp cmpp conge
    consultation consultations contre convalescence cooperation court crf ctre cure curietherapie
    dentaire departemental departementale dialyse direction domicile douleur ea education eml enfant
    enfants enf epsan epsm equipe espace est et etablissement etablissements ex exploitation
    fonctionnel fonctionnelle gcs general generale geriatrie geriatrique gerontologie
    gerontologique ghu gie groupe groupement had hc hdj hj hosp hospitalier hospitaliere
    hospitaliers hospitalisation hospitaliere hospices imagerie infanto inicea institut
    intercommunal irm jour juvenile legal legale liaison lit lits local locale long longue lutte
    maison maladies maternite medecine medecins medical medicale medicales medico mental mentale
    mere mineurs mobile moyen mutualiste nephrologie neurologie neurologique nfc nord nouveau
    nouvel nouvelle nuclaire nucleaire nuit obstetrique oncologie ophtalmologie
    ophtalmologique orthopedique ouest ouverte partiel patients pavillon pediatrie pediatrique
    penitentiaire permanent personnes physique plaies planification plateau pmsi
    pole polyvalent polyvalente post postcure pour precarite principal prive privee protege
    proximite psy psychiatrie psychiatrique psychologique psychotherapeutique psychotherapie
    psychotherapique public radiologie radiotherapie readaptation reeducation reanimation regional
    regionale repos rythmologie sa sans sante sarl sas scan scanner scm secteur sejour selarl
    selas service services siege site smr smur societe soins somatique specialise specialisee ssr
    ssc suite sud surveillance sante temps tep therapeutique therapeutiques traitement ucc uhcd
    uhtcd un unite unites universitaire universite urgence urgences usld usmp val vers veterans
    arrondissement basse calme campus cardiovasc civil dpt ecole euro femme fictif formation grand
    haut helio hnfc hospitalo jury juge med neuro pediatriques pneumologie priv prives
    psychiatriq psychologie radiologique readapt spe sport ster tlse
    """.split()
)


def fold(text: str) -> str:
    """Lower case, without accent; every other sign becomes a space."""
    plain = unicodedata.normalize("NFKD", text.replace("œ", "oe").replace("Œ", "OE").casefold())
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain).split())


def words(text: str) -> list[str]:
    """The words of a folded name, saints written in full, without linking words."""
    full = {"st": "saint", "ste": "sainte", "dr": "docteur", "pr": "professeur"}
    return [full.get(w, w) for w in text.split() if w not in LINKS]


def town(field: str) -> str | None:
    cut = len(field) >= TOWN_WIDTH
    text = fold(re.sub(r"^\s*\w+\s+", "", field))
    text = re.sub(r"\s+(?:cedex?|cede|ced|\d+\w*)\b.*$", "", text)
    parts = text.split()
    if cut and len(parts) > 1:
        parts.pop()
    if not parts or parts == ["l"] or " ".join(parts) in NOT_A_TOWN:
        return None
    article = [parts[0]] if parts[0] in ("l", "la", "le", "les") else []
    return " ".join([*article, *words(" ".join(parts))])


def _proper(text: str) -> list[str]:
    """The proper words at the start of *text*, up to a word that is not proper."""
    kept: list[str] = []
    for word in words(text):
        if word in GENERIC or any(c.isdigit() for c in word) or _SITE.fullmatch(word):
            break
        kept.append(word)
    saint_alone = kept in (["saint"], ["sainte"])
    return kept if any(len(word) > 3 for word in kept) and not saint_alone else []


def sites(name: str) -> set[tuple[str, str]]:
    """(kind, words) of each hospital named in an establishment name."""
    found: set[tuple[str, str]] = set()
    for piece in re.split(r"\s-\s|[()/,;:]|\s-|-\s", name):
        text = fold(piece)
        for match in _SITE.finditer(text):
            if proper := _proper(text[match.end() :]):
                found.add(("site", " ".join(proper)))
        for match in _FULL.finditer(text):
            if proper := _proper(text[match.end() :]):
                found.add(("full", " ".join([match.group(), *proper])))
    return found


def main() -> int:
    if len(sys.argv) != 3:
        sys.stderr.write("usage: build_french_places.py EXTRACT.csv EXTRACT-DATE\n")
        return 2
    lines: set[tuple[str, str]] = set()
    with open(sys.argv[1], encoding="utf-8", newline="") as handle:
        for row in csv.reader(handle, delimiter=";"):
            if len(row) <= 20 or row[18] not in HOSPITAL_CATEGORIES:
                continue
            if name := town(row[15]):
                lines.add(("town", name))
            for text in (row[3], row[4]):
                lines |= sites(text)
    towns = {name for kind, name in lines if kind == "town"}
    # "CHU Rennes Pontchaillou": the part after the town is also the name of a site.
    for kind, name in sorted(lines):
        parts = name.split()
        for cut in range(1, len(parts)):
            rest = parts[cut:]
            if kind == "site" and " ".join(parts[:cut]) in towns and _proper(" ".join(rest)):
                lines.add(("site", " ".join(rest)))
    lines = {(kind, name) for kind, name in lines if kind != "site" or name not in towns}
    header = (
        "# French towns with a hospital, and names of French hospitals (FR-82).\n"
        f"# Source: FINESS, French Ministry of Health, extract of {sys.argv[2]}, Licence Ouverte\n"
        f"# / Open Licence, {SOURCE}\n"
        "# Written by scripts/build_french_places.py. Do not edit by hand.\n"
    )
    body = "".join(f"{kind}\t{name}\n" for kind, name in sorted(lines))
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(header + body, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
