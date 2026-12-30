# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""French towns that have a hospital, and French hospitals (FR-82).

A study with sites in France looks for these names with a closed list, kept in
``data/french_places.tsv`` and written by ``scripts/build_french_places.py`` from the
national register of health establishments (FINESS, open data). Nothing is
downloaded at run time (SR-08), and no model takes part: the result is the same at
every execution (FR-08).

- A town is found when each of its words starts with a capital letter ("Rennes",
  "RENNES", "La Rochelle", "du Mans"), and not after a courtesy title ("Dr Laval").
- A hospital is found when a word such as "CHU", "Hôpital" or "Clinique" stands
  before a town or the proper part of the name of a French hospital ("CHU de Rennes",
  "hôpital Pontchaillou"), or when an English "Hospital" stands after a town
  ("Rennes University Hospital").
- A town whose name is also a common word, a first name or an acronym ("Tours",
  "Nice", "Nancy", "Gap") has its own method: a person decides (FR-40).
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from importlib.resources import files

from secretum.detect.common_words import after_title
from secretum.detect.matching import Detection
from secretum.detect.normalise import LINE_BREAKS, normalise

__all__ = ["HOSPITAL_METHOD", "TOWN_METHOD", "UNSURE_TOWN_METHOD", "detect_french_places"]

TOWN_METHOD = "list:french-town"
UNSURE_TOWN_METHOD = "list:french-town-unsure"
HOSPITAL_METHOD = "list:french-hospital"

UNSURE_TOWNS = frozenset(
    name.strip()
    for name in """
    aiguilles|alban|albert|ales|angers|antony|apt|ares|avion|avon|baccarat|baud|beaumont
    beaurepaire|beauvais|belleville|bias|blain|bondy|bonneval|bonneville|bouillante|bruyeres
    bullion|cabris|cadillac|cannes|cavan|cayenne|chambon|change|chantilly|chatillon|cholet
    clapiers|cluses|cognac|colombes|colombiers|colpo|condom|contes|couches|crest|croix|crosne|die
    dole|dury|embrun|err|falaise|fontaine|fougeres|fronton|gan|ganges|gap|gorges|gourdon|granville
    grasse|gravieres|gray|guise|ham|ifs|isle|joinville|joyeuse|l aigle|l isle|la charite
    la couronne|la fleche|la force|la garde|la loupe|la possession|la rochette|la teste|la tour
    la trinite|la tronche|lamarche|laval|le blanc|le chambon|le francois|le liege|le lorrain
    le luc|le marin|le moule|le palais|le pellerin|le port|le quesnoy|le robert|le tampon|lens
    les angles|les herbiers|les lilas|loches|loos|lourdes|luce|lure|lux|macon|marines|mauriac
    melle|menton|montmorency|moulins|munster|murat|muret|nancy|nay|neville|nice|noyers|orange
    orgelet|ormes|pertuis|plaisir|pompey|pons|redon|revel|riez|rochefort|roques|roussillon|saintes
    sceaux|sedan|sees|sene|sens|stains|tende|thiers|tonnerre|toul|tours|trappes|tulle|uvea|valence
    vannes|vernon|verrieres|vienne|villeneuve|vire|vitre|vittel
    """.replace("\n", "|").split("|")
    if name.strip()
)
"""Towns whose name is also a usual word, a first name or a common surname, in French or
in English ("Vienne": « qu'il vienne »; "Melle": Mademoiselle; "Uvéa": part of the eye)."""

_WITHOUT_ACCENT = frozenset(("Change", "Sees", "Vitre"))
"""Usual words, in English or in French, that differ from a town (Changé, Sées, Vitré)
by their accent."""

KNOWN_SITES = frozenset(
    tuple(name.split())
    for name in """
    ambroise pare|antoine beclere|archet|arnaud villeneuve|avicenne|beaujon|bicetre
    bichat claude bernard|bocage|brabois|bretonneau|caremeau|cavale blanche|charles nicolle
    claude huriez|cochin|conception|croix rousse|dupuytren|edouard herriot|estaing
    europeen georges pompidou|francois mitterrand|gabriel montpied|georges pompidou
    gui chauliac|haut leveque|hautepierre|henri mondor|hotel dieu|huriez|jean minjoz
    jean verdier|jeanne flandre|kremlin bicetre|laennec|lapeyronie|lariboisiere|louis pradel
    maison blanche|michallon|miletrie|morvan|necker|necker enfants malades|paul brousse
    pellegrin|pitie|pitie salpetriere|pontchaillou|purpan|rangueil|raymond poincare
    robert debre|roger salengro|saint andre|saint antoine|saint eloi|saint louis|salpetriere
    tenon|timone|trousseau
    """.replace("\n", "|").split("|")
    if name.strip()
)
"""Sites of the French university hospitals, which the register often leaves out (it
lists the hospital, not the site) or cuts. Same form as the file."""
KNOWN_FULL = frozenset({("gustave", "roussy"), ("hospices", "civils", "lyon"), ("hotel", "dieu")})
"""Hospitals named without a word such as "Hôpital" before."""

_LINKS = frozenset("a au aux d de des du en et l la le les of sous sur the".split())
"""Words that may stand between two words of a name; same list as in the script."""
_ARTICLES = {"le": ("le", "du", "au"), "la": ("la",), "les": ("les", "des", "aux"), "l": ("l",)}
_FULL_FORMS = {"st": "saint", "ste": "sainte", "dr": "docteur", "pr": "professeur"}
_WORD = re.compile(r"[^\W_]+")
_GAP = re.compile(r"[ .'-]{1,3}")
_HOSPITAL = re.compile(
    r"\b(?:hopital|hopitaux|clinique|polyclinique|ch|chu|chru|chr|chi|chs"
    r"|centres? hospitaliers?(?: (?:et )?(?:universitaires?|regional|regionaux|intercommunal"
    r"|specialise|general))*"
    r"|(?:(?:university|general|regional|teaching) )*hospitals?(?: cent(?:re|er))?)"
    r"(?=[ '-])"
)
_HOSPITAL_AFTER = re.compile(
    r"[ -](?:(?:university|general|regional|teaching) )*hospitals?(?: cent(?:re|er))?\b"
)


@dataclass(frozen=True)
class _Names:
    towns: dict[tuple[str, ...], frozenset[str]]
    """Words of a town without its article, and the articles that it may have ("" for
    none)."""
    sites: frozenset[tuple[str, ...]]
    full: frozenset[tuple[str, ...]]
    longest: int


@cache
def _names() -> _Names:
    data = files("secretum.detect").joinpath("data/french_places.tsv").read_text("utf-8")
    towns: dict[tuple[str, ...], set[str]] = {}
    others: dict[str, set[tuple[str, ...]]] = {"site": set(), "full": set()}
    longest = 1
    for line in data.splitlines():
        if line.startswith("#"):
            continue
        kind, _, name = line.partition("\t")
        words = tuple(name.split())
        if kind == "town":
            article = words[0] if words[0] in _ARTICLES and len(words) > 1 else ""
            words = words[1:] if article else words
            towns.setdefault(words, set()).add(article)
        else:
            others[kind].add(words)
        longest = max(longest, len(words))
    return _Names(
        {words: frozenset(articles) for words, articles in towns.items()},
        KNOWN_SITES | others["site"],
        KNOWN_FULL | others["full"],
        longest,
    )


@dataclass(frozen=True)
class _Word:
    text: str
    """Normalised, saints in full."""
    start: int
    end: int
    """Position in the normalised text."""
    capital: bool
    joined: bool
    """True if only a space, a hyphen, an apostrophe or a full stop, on the same line,
    stands between the word before and this one."""


def _words(text: str) -> tuple[list[_Word], str, Sequence[int]]:
    normalised = normalise(text)
    origin = normalised.origin
    found: list[_Word] = []
    previous = 0
    for match in _WORD.finditer(normalised.text):
        start, end = match.span()
        between = text[origin[previous - 1] + 1 : origin[start]] if previous else ""
        joined = (
            previous > 0
            and _GAP.fullmatch(normalised.text, previous, start) is not None
            and not any(char in LINE_BREAKS for char in between)
        )
        capital = not text[origin[start]].islower()
        word = _FULL_FORMS.get(match.group(), match.group())
        found.append(_Word(word, start, end, capital, joined))
        previous = end
    return found, normalised.text, origin


def _candidates(
    words: Sequence[_Word], first: int, longest: int, *, small: bool = False
) -> list[tuple[int, list[str]]]:
    """(index of the last word, words) of each name that may start at *first*, the
    longest first. The words that link two words of a name are left out. With *small*,
    only the last word needs a capital letter ("hôpital européen Georges-Pompidou")."""
    found: list[tuple[int, list[str]]] = []
    kept: list[str] = []
    for index in range(first, len(words)):
        word = words[index]
        if index > first and not word.joined:
            break
        if word.text in _LINKS and not (index == first and word.text not in _ARTICLES):
            if index == first:
                break
            continue
        if not word.capital and not small:
            break
        kept.append(word.text)
        if word.capital:
            found.append((index, list(kept)))
        if len(kept) == longest:
            break
    return found[::-1]


def _usual_word(text: str) -> bool:
    """True for a usual word that only its accent tells from a town ("Change", "Sees").

    In capitals the accent is often left out: "CHANGE" may be the town.
    """
    return not text.isupper() and unicodedata.normalize("NFC", text) in _WITHOUT_ACCENT


def _town_at(words: Sequence[_Word], first: int, names: _Names) -> tuple[int, int, bool] | None:
    """(first word, last word, unsure) of the town whose name starts at *first*.

    The first word is the article when it has a capital letter ("La Rochelle"); in the
    middle of a sentence, the name starts after it ("du Mans", "le Havre").
    """
    for last, kept in _candidates(words, first, names.longest):
        articles = names.towns.get(tuple(kept))
        if articles is None:
            continue
        name = " ".join(kept)
        before = words[first - 1] if first and words[first].joined else None
        for article in sorted(articles - {""}):
            if before is None or before.text not in _ARTICLES[article]:
                continue
            unsure = f"{article} {name}" in UNSURE_TOWNS
            if before.text == article and before.capital:
                return first - 1, last, unsure
            if not unsure:
                return first, last, False
        if "" in articles:
            return first, last, name in UNSURE_TOWNS
    return None


def _site_after(words: Sequence[_Word], end: int, names: _Names) -> int | None:
    """Index of the last word of the hospital name whose first words end at *end*."""
    index = next((i for i, word in enumerate(words) if word.start >= end), len(words))
    while index < len(words) and words[index].joined and words[index].text in _LINKS:
        index += 1
    if index == len(words) or not words[index].joined:
        return None
    town = _town_at(words, index, names)
    ends = [] if town is None else [town[1]]
    ends += [
        last
        for last, kept in _candidates(words, index, names.longest, small=True)
        if tuple(kept) in names.sites
    ]
    return max(ends, default=None)


def detect_french_places(text: str) -> list[Detection]:
    """The French towns and hospitals of the list named in *text*."""
    names = _names()
    words, normalised, origin = _words(text)
    found: list[Detection] = []

    def add(start: int, end: int, category: str, method: str) -> None:
        found.append(Detection(origin[start], origin[end - 1] + 1, category, method))

    for match in _HOSPITAL.finditer(normalised):
        last = _site_after(words, match.end(), names)
        if last is not None:
            add(match.start(), words[last].end, "SITE", HOSPITAL_METHOD)
    index = 0
    while index < len(words):
        for last, kept in _candidates(words, index, names.longest):
            if tuple(kept) in names.full:
                add(words[index].start, words[last].end, "SITE", HOSPITAL_METHOD)
                break
        town = _town_at(words, index, names)
        if town is None:
            index += 1
            continue
        first, last, unsure = town
        start, end = words[first].start, words[last].end
        after = _HOSPITAL_AFTER.match(normalised, end)
        if after is not None:
            add(start, after.end(), "SITE", HOSPITAL_METHOD)
        elif not _usual_word(text[origin[start] : origin[end - 1] + 1]) and not after_title(
            text[max(0, origin[start] - 40) : origin[start]]
        ):
            add(start, end, "LOCATION", UNSURE_TOWN_METHOD if unsure else TOWN_METHOD)
        index = last + 1
    return found
