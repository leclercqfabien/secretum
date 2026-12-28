# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Country names, which are not proposed as places (FR-77, decision of 28/12/2026).

A closed list, in French and in English. It applies to a place proposed by the
language model whose whole span is a country: denylists, patterns, name columns and
terms added in the review are never filtered.

Safeguard: a country can also be a first name or a surname ("Mme France", "France
Martin", "MARTIN France"). The proposal is kept when what stands beside it looks like
a name: a title, an initial, a word with a capital letter just before or after, a
surname in capitals and a comma, or a label such as "Prénom :". In doubt, the place
is proposed, and the reviewer can reject it. A few
countries whose name is above all a first name are left out of the list, and so
are still proposed: Chad, Dominique, Georgia, Jordan, Maurice, and Saint Lucia,
which is also the name of hospitals.
"""

import re

from secretum.detect.common_words import after_title
from secretum.detect.normalise import normalise_term

__all__ = ["COUNTRIES", "is_country"]

_FRENCH = """
Afghanistan|Afrique du Sud|Albanie|Algérie|Allemagne|Andorre|Angola|Antigua-et-Barbuda
Arabie saoudite|Argentine|Arménie|Australie|Autriche|Azerbaïdjan|Bahamas|Bahreïn|Bangladesh
Barbade|Belgique|Belize|Bénin|Bhoutan|Biélorussie|Bélarus|Birmanie|Bolivie
Bosnie-Herzégovine|Bosnie|Botswana|Brésil|Brunei|Bulgarie|Burkina Faso|Burundi|Cambodge
Cameroun|Canada|Cap-Vert|Centrafrique|République centrafricaine|Chili|Chine|Chypre|Colombie
Comores|Congo|République du Congo|République démocratique du Congo|RDC|Corée|Corée du Nord
Corée du Sud|République de Corée|Costa Rica|Côte d'Ivoire|Croatie|Cuba|Danemark|Djibouti
Égypte|Émirats arabes unis|Équateur|Érythrée|Espagne|Estonie|Eswatini|État de Palestine
États-Unis|États-Unis d'Amérique|Éthiopie|Fidji|Finlande|France|République française|Gabon
Gambie|Géorgie|Ghana|Grèce|Grenade|Guatemala|Guinée|Guinée-Bissau|Guinée équatoriale|Guyana
Haïti|Honduras|Hongrie|Île Maurice|Îles Marshall|Îles Salomon|Inde|Indonésie|Irak|Iran
Irlande|Islande|Israël|Italie|Jamaïque|Japon|Jordanie|Kazakhstan|Kenya|Kirghizistan|Kiribati
Kosovo|Koweït|Laos|Lesotho|Lettonie|Liban|Liberia|Libye|Liechtenstein|Lituanie|Luxembourg
Macédoine du Nord|Madagascar|Malaisie|Malawi|Maldives|Mali|Malte|Maroc|Mauritanie|Mexique
Micronésie|Moldavie|Monaco|Mongolie|Monténégro|Mozambique|Namibie|Nauru|Népal|Nicaragua
Niger|Nigeria|Norvège|Nouvelle-Zélande|Oman|Ouganda|Ouzbékistan|Pakistan|Palaos|Palestine
Panama|Papouasie-Nouvelle-Guinée|Paraguay|Pays-Bas|Pérou|Philippines|Pologne|Portugal|Qatar
République dominicaine|République tchèque|Tchéquie|Roumanie|Royaume-Uni|Grande-Bretagne
Angleterre|Écosse|Pays de Galles|Irlande du Nord|Russie|Fédération de Russie|Rwanda
Saint-Christophe-et-Niévès|Saint-Marin|Saint-Vincent-et-les-Grenadines|Salvador|Samoa
Sao Tomé-et-Principe|Sénégal|Serbie|Seychelles|Sierra Leone|Singapour|Slovaquie|Slovénie
Somalie|Soudan|Soudan du Sud|Sri Lanka|Suède|Suisse|Suriname|Syrie|Tadjikistan|Taïwan
Tanzanie|Tchad|Thaïlande|Timor oriental|Togo|Tonga|Trinité-et-Tobago|Tunisie|Turkménistan
Turquie|Tuvalu|Ukraine|Uruguay|Vanuatu|Vatican|Venezuela|Viêt Nam|Vietnam|Yémen|Zambie
Zimbabwe
"""
_ENGLISH = """
South Africa|Albania|Algeria|Germany|Andorra|Antigua and Barbuda|Saudi Arabia|Argentina
Armenia|Australia|Austria|Azerbaijan|The Bahamas|Bahrain|Barbados|Belgium|Benin|Bhutan
Belarus|Burma|Myanmar|Bolivia|Bosnia and Herzegovina|Bosnia|Brazil|Bulgaria|Cambodia
Cameroon|Cape Verde|Cabo Verde|Central African Republic|Chile|China|Cyprus|Colombia|Comoros
Republic of the Congo|Democratic Republic of the Congo|DRC|Korea|North Korea|South Korea
Republic of Korea|Ivory Coast|Croatia|Denmark|Egypt|United Arab Emirates|UAE|Ecuador
Eritrea|Spain|Estonia|State of Palestine|United States|United States of America|USA|U.S.A.
US|U.S.|Ethiopia|Fiji|Finland|The Gambia|Gambia|Greece|Grenada|Guinea|Guinea-Bissau
Equatorial Guinea|Haiti|Hungary|Mauritius|Marshall Islands|Solomon Islands|India|Indonesia
Iraq|Ireland|Iceland|Israel|Italy|Jamaica|Japan|Kyrgyzstan|Kuwait|Latvia|Lebanon|Libya
Lithuania|North Macedonia|Malaysia|Malta|Morocco|Mauritania|Mexico|Micronesia|Moldova
Mongolia|Montenegro|Namibia|Nepal|Norway|New Zealand|Uganda|Uzbekistan|Palau
Papua New Guinea|Netherlands|Peru|Poland|Dominica|Dominican Republic|Czech Republic|Czechia
Romania|United Kingdom|UK|U.K.|Great Britain|England|Scotland|Wales|Northern Ireland|Russia
Russian Federation|Saint Kitts and Nevis|San Marino|Saint Vincent and the Grenadines
El Salvador|Sao Tome and Principe|Senegal|Serbia|Singapore|Slovakia|Slovenia|Somalia|Sudan
South Sudan|Sweden|Switzerland|Syria|Tajikistan|Tanzania|Thailand|Timor-Leste|East Timor
Trinidad and Tobago|Tunisia|Turkmenistan|Turkey|Türkiye|Vatican City|Yemen|Zambia
"""

_ARTICLE = re.compile(r"^(?:the|la|le|les)\s+|^l['’]\s*", re.IGNORECASE)


def _key(text: str) -> str:
    """*text* without article, case, accent or hyphen, for the comparison."""
    text = text.strip(" \t\r\n\u00a0\u202f,;:()[]")
    return " ".join(normalise_term(_ARTICLE.sub("", text, count=1)).replace("-", " ").split())


COUNTRIES = frozenset(
    _key(name)
    for part in (_FRENCH, _ENGLISH)
    for line in part.split("\n")
    for name in line.split("|")
    if name
)

_NEXT_WORD = re.compile(r"[ \u00a0\u202f]*-?[ \u00a0\u202f]*([^\W\d_][\w'’-]*)")
_INITIAL_BEFORE = re.compile(r"\b[A-Z]\.[ \u00a0\u202f-]*$")

_SPACE = r"[ \t\u00a0\u202f]"
_WORD_BEFORE = re.compile(rf"(?<![\w'’-])([^\W\d_][\w'’-]*){_SPACE}+$")
_LIST_BEFORE = re.compile(rf"(?<![\w'’-])([^\W\d_][\w'’-]*){_SPACE}*[,;]{_SPACE}*$")
_SMALL_WORDS = frozenset(
    "a à au aux d' dans de des du en et l' la le les ou vers"
    " and at for from in of or outside the to within".split()
)
"""Before a country, in a title written in capitals: "EN FRANCE"."""
_NAME_LABEL = re.compile(
    rf"\b(?:(?:pr[ée])?nom|(?:first|last|given|family|middle)?{_SPACE}?name|surname|forename)"
    rf"(?:s|\(s\))?{_SPACE}*(?:[:=]{_SPACE}*)?$",
    re.IGNORECASE,
)


def _after_a_name(before: str) -> bool:
    """True if *before* ends with what may be a surname, or with the label of a name."""
    if _NAME_LABEL.search(before):
        return True
    word = _WORD_BEFORE.search(before)
    if word is not None:
        return word.group(1)[0].isupper() and word.group(1).casefold() not in _SMALL_WORDS
    listed = _LIST_BEFORE.search(before)  # "MARTIN, France", but not "BELGIQUE, FRANCE"
    if listed is None:
        return False
    name = listed.group(1)
    return len(name) > 1 and name.isupper() and _key(name) not in COUNTRIES


def is_country(text: str, start: int, end: int, persons: list[tuple[int, int]]) -> bool:
    """True if the place ``text[start:end]`` is only a country, used as such.

    *persons* are the spans that the model takes for persons in *text*.
    """
    if _key(text[start:end]) not in COUNTRIES:
        return False
    before, after = text[max(0, start - 40) : start], text[end : end + 40]
    if after_title(before) or _INITIAL_BEFORE.search(before) or before.endswith("-"):
        return False
    if _after_a_name(before):
        return False
    if any(
        (s < end and start < e) or not text[min(e, end) : max(s, start)].strip(" \u00a0\u202f")
        for s, e in persons
    ):
        return False  # within a person, or beside one ("Martin France")
    following = _NEXT_WORD.match(after)
    # A word in capitals or with an initial capital: "France Martin".
    return following is None or not following.group(1)[0].isupper()
