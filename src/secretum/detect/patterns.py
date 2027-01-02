# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Regular-expression detectors for identifiers of known format (FR-01, FR-02, FR-67 to FR-69).

Every detector is a pure function ``text -> list[Detection]``. The method of each
detection is ``pattern:<name>`` (FR-07). Identifiers with a check key (NIR, SIREN,
SIRET, IBAN, RPPS) are kept only when the key is valid.
"""

import re
from collections.abc import Callable, Iterable

from secretum.detect.matching import Detection

__all__ = [
    "BIRTH_YEAR_METHOD",
    "CLINICAL_ACRONYMS",
    "PATTERN_DETECTORS",
    "POSTCODE_COLUMN_METHOD",
    "YEAR_COLUMN_METHOD",
    "detect_addresses",
    "detect_birth_years",
    "detect_dates",
    "detect_emails",
    "detect_ids",
    "detect_initials_cell",
    "detect_initials_near",
    "detect_name_cell",
    "detect_nir",
    "detect_participants",
    "detect_patterns",
    "detect_phones",
    "detect_possible_rpps",
    "detect_postcode_cell",
    "detect_postcodes",
    "detect_year_cell",
    "iban_is_valid",
    "luhn_is_valid",
    "nir_is_valid",
    "participant_regex",
]

Detector = Callable[[str], list[Detection]]


def _detections(
    matches: Iterable[re.Match[str]], category: str, name: str, group: int | str = 0
) -> list[Detection]:
    return [Detection(m.start(group), m.end(group), category, f"pattern:{name}") for m in matches]


# --- E-mail ---------------------------------------------------------------------------

_EMAIL = re.compile(
    r"(?<![\w.+-])[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*\.[A-Za-z]{2,}(?![\w-])"
)


def detect_emails(text: str) -> list[Detection]:
    """E-mail addresses."""
    return _detections(_EMAIL.finditer(text), "EMAIL", "email")


# Spaces that group digits: ASCII, no-break and narrow no-break (Word, French typography).
_GS = "[ \u00a0\u202f]?"
_GROUP_SPACES = str.maketrans("", "", " \u00a0\u202f")


def _compact(value: str) -> str:
    return value.translate(_GROUP_SPACES)


# --- Telephone ------------------------------------------------------------------------

_SEP = r"[ .\-\u00a0\u202f]?"
_PHONE_FR = re.compile(
    rf"(?<![\w+])(?:(?:\+|00)33{_SEP}(?:\(0\){_SEP})?|0)[1-9](?:{_SEP}\d{{2}}){{4}}(?!\d)"
)
_PHONE_INTL = re.compile(
    r"(?<![\w+])(?:\+|00)(?!33)[1-9]\d{0,2}(?:[ .\-]?\(?\d{1,4}\)?){2,6}(?!\d)"
)


def detect_phones(text: str) -> list[Detection]:
    """French telephone numbers (national and +33) and international numbers."""
    found = _detections(_PHONE_FR.finditer(text), "PHONE", "phone-fr")
    for match in _PHONE_INTL.finditer(text):
        digits = sum(c.isdigit() for c in match.group(0))
        if 8 <= digits <= 15:
            found.append(Detection(match.start(), match.end(), "PHONE", "pattern:phone-intl"))
    return found


# --- NIR (French social security number) ----------------------------------------------

_NIR = re.compile(
    rf"(?<![\w])[12]{_GS}\d{{2}}{_GS}\d{{2}}{_GS}(?:\d{{2}}|2[AaBb]){_GS}\d{{3}}{_GS}\d{{3}}{_GS}\d{{2}}"
    r"(?![\w])"
)


def nir_is_valid(value: str) -> bool:
    """Check the NIR key: 97 - (13 first digits mod 97), Corsica 2A and 2B handled."""
    compact = _compact(value).upper()
    if len(compact) != 15:
        return False
    body, key = compact[:13], compact[13:]
    if body[5:7] == "2A":
        number = int(body.replace("2A", "19", 1)) - 1_000_000
    elif body[5:7] == "2B":
        number = int(body.replace("2B", "18", 1)) - 2_000_000
    elif body.isdigit():
        number = int(body)
    else:
        return False
    return key.isdigit() and 97 - number % 97 == int(key)


def detect_nir(text: str) -> list[Detection]:
    """French social security numbers with a valid key (FR-01)."""
    return _detections((m for m in _NIR.finditer(text) if nir_is_valid(m.group(0))), "NIR", "nir")


# --- Identifiers with keys (FR-68) -----------------------------------------------------


def luhn_is_valid(digits: str) -> bool:
    """Luhn check (SIREN, SIRET, RPPS)."""
    if not digits.isdigit():
        return False
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def iban_is_valid(value: str) -> bool:
    """ISO 13616 check: the rearranged number modulo 97 is 1."""
    compact = _compact(value).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", compact):
        return False
    rearranged = compact[4:] + compact[:4]
    number = "".join(str(int(c, 36)) for c in rearranged)
    return int(number) % 97 == 1


_SIRET = re.compile(rf"(?<![\w])\d{{3}}{_GS}\d{{3}}{_GS}\d{{3}}{_GS}\d{{5}}(?![\w])")
_SIREN = re.compile(rf"(?<![\w])\d{{3}}{_GS}\d{{3}}{_GS}\d{{3}}(?![\w]|{_GS}\d)")
# An RPPS number is taken only with the word "RPPS" nearby on the same line
# (decision of 16 December 2026): 11 digits, groups separated by spaces allowed.
_RPPS = re.compile(rf"(?<![\w])\d(?:{_GS}\d){{10}}(?![\w])")
_RPPS_WORD = re.compile(r"(?i:\bRPPS\b)")
_RPPS_NEAR = 30
_IBAN = re.compile(
    rf"(?<![\w])[A-Z]{{2}}\d{{2}}(?:{_GS}[A-Z0-9]{{4}}){{2,7}}(?:{_GS}[A-Z0-9]{{1,3}})?(?![\w])"
)
_IBAN_GROUP_END = re.compile(r"[A-Z0-9](?=[ \u00a0\u202f]|$)")


def _iban_candidates(text: str) -> list[tuple[int, int]]:
    """IBAN spans: for each match, the longest prefix ending at a group that is valid.

    The regex can swallow a short word that follows (``BIC``, ``EUR``); trying the
    shorter prefixes keeps the valid IBAN before it.
    """
    spans: list[tuple[int, int]] = []
    for match in _IBAN.finditer(text):
        value = match.group(0)
        ends = sorted((m.end() for m in _IBAN_GROUP_END.finditer(value)), reverse=True)
        for end in ends:
            if iban_is_valid(value[:end]):
                spans.append((match.start(), match.start() + end))
                break
    return spans


def _rpps_near(text: str, start: int, end: int) -> bool:
    """Whether the word "RPPS" is within a short distance, on the same line."""
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    line = text[line_start : len(text) if line_end == -1 else line_end]
    first, last = start - line_start, end - line_start
    for word in _RPPS_WORD.finditer(line):
        gap = first - word.end() if word.end() <= first else word.start() - last
        if 0 <= gap <= _RPPS_NEAR:
            return True
    return False


def detect_possible_rpps(text: str) -> list[Detection]:
    """11-digit numbers starting with 10 with a valid Luhn key, without "RPPS" nearby.

    They may be RPPS numbers, without certainty: they are reported for a human
    check and never replaced (decision of 16 December 2026, FR-68).
    """
    return [
        Detection(m.start(), m.end(), "ID", "pattern:rpps-possible")
        for m in _RPPS.finditer(text)
        if _compact(m.group(0)).startswith("10")
        and luhn_is_valid(_compact(m.group(0)))
        and not _rpps_near(text, m.start(), m.end())
    ]


def detect_ids(text: str) -> list[Detection]:
    """SIREN, SIRET, IBAN and RPPS numbers with a valid key (FR-68)."""
    found: list[Detection] = []
    for match in _SIRET.finditer(text):
        if luhn_is_valid(_compact(match.group(0))):
            found.append(Detection(match.start(), match.end(), "ID", "pattern:siret"))
    for match in _SIREN.finditer(text):
        if luhn_is_valid(_compact(match.group(0))):
            found.append(Detection(match.start(), match.end(), "ID", "pattern:siren"))
    for start, end in _iban_candidates(text):
        found.append(Detection(start, end, "ID", "pattern:iban"))
    for match in _RPPS.finditer(text):
        if _rpps_near(text, match.start(), match.end()):
            found.append(Detection(match.start(), match.end(), "ID", "pattern:rpps"))
    return found


# --- Postcodes and addresses -------------------------------------------------------------

_UPPER = "A-ZÀÂÄÇÉÈÊËÎÏÔÖÙÛÜŸ"
_POSTCODE = re.compile(
    rf"(?<![\w-])(?:0[1-9]|[1-8]\d|9[0-8])\d{{3}}(?![\w-])(?=[ \u00a0\u202f]+[{_UPPER}])"
    r"|(?i:\b(?:CP|code postal)\s*:?\s*)(?P<labelled>\d{5})(?!\d)"
)


def detect_postcodes(text: str) -> list[Detection]:
    """French postcodes followed by a town name, or labelled as a postcode (FR-01)."""
    found: list[Detection] = []
    for match in _POSTCODE.finditer(text):
        group = "labelled" if match.group("labelled") else 0
        found.append(
            Detection(match.start(group), match.end(group), "POSTCODE", "pattern:postcode")
        )
    return found


_STREET_TYPES = (
    "rue|avenue|av\\.|boulevard|bd|impasse|allée|allee|chemin|place|route|quai|cours|square|"
    "voie|passage|cité|cite|résidence|residence|lotissement|rond-point|sentier|faubourg|"
    "esplanade|parvis|promenade|hameau|lieu-dit"
)
_ADDRESS = re.compile(
    rf"(?<![\w])\d{{1,4}}(?:[ ]?(?:bis|ter|[A-D]))?,?[ \u00a0]+(?i:{_STREET_TYPES})[ \u00a0]+"
    r"(?:(?i:de la|de l'|de l’|du|des|de|d'|d’|la|le|les|l'|l’)[ \u00a0]*)?"
    rf"[{_UPPER}0-9][\w'’\-]*"
    rf"(?:[ \u00a0]+(?:(?i:de|du|des|la|le|les)[ \u00a0]+)?[{_UPPER}0-9][\w'’\-]*)*"
)


def detect_addresses(text: str) -> list[Detection]:
    """Street addresses: number, street type and name (FR-01)."""
    return _detections(_ADDRESS.finditer(text), "ADDRESS", "address")


# --- Dates (FR-02) ---------------------------------------------------------------------

_FR_MONTHS = (
    "janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|"
    "novembre|décembre|decembre|janv\\.|févr\\.|fevr\\.|avr\\.|juil\\.|sept\\.|oct\\.|"
    "nov\\.|déc\\.|dec\\."
)
_EN_MONTHS = (
    "January|February|March|April|May|June|July|August|September|October|November|December|"
    "Jan\\.?|Feb\\.?|Mar\\.?|Apr\\.?|Jun\\.?|Jul\\.?|Aug\\.?|Sept\\.?|Sep\\.?|Oct\\.?|"
    "Nov\\.?|Dec\\.?"
)
# A month and a year alone must be written with a capital ("May 2027", not "may").
_EN_MONTH_NAMES = "|".join(form for name in _EN_MONTHS.split("|") for form in (name, name.upper()))
# Three- or four-letter months of clinical data (12-JAN-2027, 12JAN2027, 12 févr. 2027).
_SHORT_MONTHS = (
    "jan|janv|feb|fev|fevr|fév|févr|mar|mars|apr|avr|may|mai|jun|juin|jul|juil|aug|aou|"
    "aout|aoû|août|sep|sept|oct|nov|dec|déc"
)
_FR_DAYS = "lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche"
_EN_DAYS = "Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday"
_FR_NUMBER_WORD = (
    "zéro|un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|quatorze|"
    "quinze|seize|vingts?|trente|quarante|cinquante|soixante|cents?|mille|mil|et|premier"
)
_FR_NUMBER = rf"(?:{_FR_NUMBER_WORD})(?:[ \-](?:{_FR_NUMBER_WORD}))*"
_FR_YEAR_WORDS = rf"(?:(?:{_FR_NUMBER_WORD})[ \-])*(?:mille|mil)(?:[ \-](?:{_FR_NUMBER_WORD}))*"
_DAY = r"(?:[12]\d|3[01]|0?[1-9])(?:er)?"
_SP = r"[ \u00a0\u202f]+"

_DATE_WORDS_FR = re.compile(
    rf"(?<![\w])(?i:(?:(?:{_FR_DAYS}){_SP})?"
    rf"(?:(?:{_DAY}|{_FR_NUMBER})(?:{_SP}(?:au|à|a|-){_SP}(?:{_DAY}|{_FR_NUMBER}))?{_SP})?"
    rf"(?:{_FR_MONTHS}){_SP}(?:\d{{4}}|{_FR_YEAR_WORDS}))(?![\w])"
)
_DATE_WORDS_EN = re.compile(
    rf"(?<![\w])(?:(?i:(?:(?:{_EN_DAYS}),?{_SP})?"
    rf"(?:(?:{_EN_MONTHS}){_SP}\d{{1,2}}(?:st|nd|rd|th)?,?{_SP}\d{{4}}"
    rf"|\d{{1,2}}(?:st|nd|rd|th)?{_SP}(?:of{_SP})?(?:{_EN_MONTHS}),?{_SP}\d{{4}}))"
    rf"|(?:{_EN_MONTH_NAMES}){_SP}\d{{4}})(?![\w])"
)
_DATE_CLINICAL = re.compile(
    rf"(?<![\w])(?i:(?:[12]\d|3[01]|0?[1-9])[\-/]?(?:{_SHORT_MONTHS})\.?[\-/]?(?:19|20)\d{{2}})"
    r"(?![\w])"
)
_DATE_NUMERIC = re.compile(
    r"(?<![\d./-])(?P<d>\d{1,2})(?P<s>[/.\-])(?P<m>\d{1,2})(?P=s)(?P<y>\d{4}|\d{2})(?![\d]|[./-]\d)"
)
_DATE_ISO = re.compile(
    r"(?<![\d./-])(?P<y>\d{4})(?P<s>[-/])(?P<m>\d{2})(?P=s)(?P<d>\d{2})(?![\d]|[./-]\d)"
)
_DATE_MONTH_YEAR = re.compile(
    r"(?<![\d./-])(?P<m>0[1-9]|1[0-2])/(?P<y>(?:19|20)\d{2})(?![\d]|[./-]\d)"
)

_JOINT = r"[ \u00a0\u202f]?[-/–—][ \u00a0\u202f]?"
_JOINED_DATE = (  # a complete date, or a month and a year
    r"(?:\d{1,2}/\d{1,2}/\d{4}|\d{1,2}\.\d{1,2}\.\d{4}|\d{1,2}-\d{1,2}-\d{4}"
    r"|\d{1,2}/\d{1,2}/\d{2}(?!\d)|\d{1,2}\.\d{1,2}\.\d{2}(?!\d)"
    r"|\d{4}-\d{2}-\d{2}|\d{4}/\d{2}/\d{2}|\d{2}/\d{4})(?!\d)"
)
_JOINED_DATES = re.compile(rf"(?<![\d./]){_JOINED_DATE}(?:{_JOINT}{_JOINED_DATE})+")
"""Numeric dates that follow with one joint: "12/01/2027-15/01/2027"."""
_ONE_DATE = re.compile(_JOINED_DATE)
_AFTER_NUMBER = re.compile(
    r"(?<=-)(?:\d{1,2}/\d{1,2}/\d{4}|\d{1,2}\.\d{1,2}\.\d{4}|(?:19|20)\d{2}-\d{2}-\d{2})(?!\d)"
    r"|(?<![\d./-])(?:\d{1,2}/\d{1,2}/\d{4}|\d{1,2}\.\d{1,2}\.\d{4}|(?:19|20)\d{2}-\d{2}-\d{2})"
    r"(?=-\d)"
)
"""A complete date joined to another number: "202-01-001-12/01/2027"."""
_FULL = r"\d{1,2}(?P<s>[/.])\d{1,2}(?P=s)(?:\d{4}|\d{2})(?!\d|[./]\d)"
_SHORT_START = re.compile(
    rf"(?<![\d./-])(?P<short>\d{{1,2}}[/.]\d{{1,2}}\.?{_JOINT}|\d{{1,2}}\.?[-–—])(?P<full>{_FULL})"
)
"""A range whose first date is shortened: "12/01-15/01/2027", "12-15/01/2027"."""
_SHORT_END = re.compile(
    rf"(?<![\d./-])(?P<full>{_FULL}){_JOINT}(?P<short>\d{{1,2}}[/.]\d{{1,2}})(?!\d|[./]\d)"
)
"""A range whose last date is shortened: "12/01/2027-15/01"."""
_MONTH_YEAR = "pattern:date-month-year"


def _valid_day_month(day: str, month: str) -> bool:
    return 1 <= int(day) <= 31 and 1 <= int(month) <= 12


def _valid_either_order(first: str, second: str) -> bool:
    """Day/month (French) or month/day (American): the date is replaced either way."""
    return _valid_day_month(first, second) or _valid_day_month(second, first)


def _numeric_date(text: str) -> str | None:
    """The method that reads *text*, whole, as a numeric date; ``None`` if none does."""
    if (match := _DATE_NUMERIC.fullmatch(text)) and _valid_either_order(match["d"], match["m"]):
        return "pattern:date-numeric"
    if (match := _DATE_ISO.fullmatch(text)) and _valid_day_month(match["d"], match["m"]):
        return "pattern:date-iso"
    return _MONTH_YEAR if _DATE_MONTH_YEAR.fullmatch(text) else None


def _joined_dates(text: str) -> list[Detection]:
    """Dates that touch another date or number, which hides them from the other rules.

    Months joined without a space ("01/2027-12/2027") stay in clear text (FR-02).
    """
    found: list[Detection] = []
    for chain in _JOINED_DATES.finditer(text):
        dates = [
            Detection(chain.start() + m.start(), chain.start() + m.end(), "DATE", method)
            for m in _ONE_DATE.finditer(chain.group())
            if (method := _numeric_date(m.group())) is not None
        ]
        if re.search(r"\s", chain.group()) or any(d.method != _MONTH_YEAR for d in dates):
            found += dates
    for match in _AFTER_NUMBER.finditer(text):
        if (method := _numeric_date(match.group())) is not None:
            found.append(Detection(match.start(), match.end(), "DATE", method))
    for pattern in (_SHORT_START, _SHORT_END):
        for match in pattern.finditer(text):
            parts = [int(n) for n in re.findall(r"\d+", match["short"])]
            possible = 1 <= min(parts) and max(parts) <= 31 and (len(parts) < 2 or min(parts) <= 12)
            if possible and _numeric_date(match["full"]):
                found.append(Detection(match.start(), match.end(), "DATE", "pattern:date-range"))
    return found


BIRTH_YEAR_METHOD = "pattern:date-birth-year"
_YEAR_END = r"(?P<y>(?:19|20)\d\d)(?![\w/]|[.,]\d)"
# A word of birth, then only a few words that say whose birth it is or that the year is
# near: "née en 1950", "Année de naissance du patient (année) : 1950".
_BIRTH_YEAR = re.compile(
    r"(?<!\w)(?i:née?s?(?:\(e\))?|naissance|born|birth|yob|dob|ddn)(?!\w)"
    r"(?:[ \u00a0\u202f\t:=,()–-]|(?<!\w)(?i:en|in|vers|around|about|circa|year|année"
    r"|approximative|approximate|estimée|estimated|du|de|la|of|the|patiente?|participante?"
    r"|sujet|subject|enfant|child|mère|mother|père|father)(?!\w)|(?<!\w)[lL]['’]){1,20}"
    r"(?<!de[ \u00a0\u202f])" + _YEAR_END  # "naissance de 1950 enfants" is a number
)
# A name or a place between the two: "née Martin en 1950", "né à La Rochelle (17) en
# 1950", "born in Lyon in 1950". No other word, so that "née à Brest, suivie depuis 2019"
# keeps its year.
_GAP = r"[ \u00a0\u202f\t]"
_PROPER = (
    rf"(?:(?:de|du|des|la|le|les|sur|sous|of|upon){_GAP}|[dlDL]['’]){{0,3}}"
    r"[A-ZÀ-ÖØ-ÞŒ][\w'’.\-]{0,40}(?<!\.)"  # not the end of a sentence
)
_PROPERS = rf"{_PROPER}(?:{_GAP}{_PROPER}){{0,4}}"
_BIRTH_PLACE_YEAR = re.compile(
    rf"(?<!\w)(?i:née?(?:\(e\))?|born){_GAP}"
    rf"(?:{_PROPERS}|(?:{_PROPERS}{_GAP})?(?i:à|au|aux|en|in|at){_GAP}{_PROPERS})"
    rf"(?:{_GAP}?\([\w ]{{2,30}}\))?"
    rf"(?:{_GAP}(?i:en|in|vers|around|about|circa){_GAP}|,{_GAP}|{_GAP}\()" + _YEAR_END
)


def detect_birth_years(text: str) -> list[Detection]:
    """A year of birth alone in a sentence; any other year alone stays in clear text."""
    found = {
        m.span("y") for regex in (_BIRTH_YEAR, _BIRTH_PLACE_YEAR) for m in regex.finditer(text)
    }
    return [Detection(start, end, "DATE", BIRTH_YEAR_METHOD) for start, end in sorted(found)]


def detect_dates(text: str) -> list[Detection]:
    """Numeric dates, partial dates and dates in words, in French and English (FR-02)."""
    found = _detections(_DATE_WORDS_FR.finditer(text), "DATE", "date-words-fr")
    found += _detections(_DATE_WORDS_EN.finditer(text), "DATE", "date-words-en")
    found += _detections(_DATE_CLINICAL.finditer(text), "DATE", "date-clinical")
    for match in _DATE_NUMERIC.finditer(text):
        if _valid_either_order(match["d"], match["m"]):
            found.append(Detection(match.start(), match.end(), "DATE", "pattern:date-numeric"))
    for match in _DATE_ISO.finditer(text):
        if _valid_day_month(match["d"], match["m"]):
            found.append(Detection(match.start(), match.end(), "DATE", "pattern:date-iso"))
    found += _detections(_DATE_MONTH_YEAR.finditer(text), "DATE", "date-month-year")
    found += _joined_dates(text)
    found += detect_birth_years(text)
    unique: dict[tuple[int, int], Detection] = {}
    for detection in found:
        unique.setdefault((detection.start, detection.end), detection)
    return list(unique.values())


# --- Participants and initials (FR-67, FR-69) ------------------------------------------


def participant_regex(pattern: str) -> re.Pattern[str]:
    """Regex for a study participant pattern: ``N`` is a digit, ``A`` a capital letter,
    any other character is literal (for example ``202-NN-NNN``)."""
    if not pattern or len(pattern) > 64:
        raise ValueError("invalid participant pattern")
    parts = [r"\d" if c == "N" else "[A-Z]" if c == "A" else re.escape(c) for c in pattern]
    # Bound the number only by characters that would extend it: a digit before or
    # after a digit, a capital before or after a capital. ECG_202-03-001 and
    # S202-03-001 hold a participant number.
    return re.compile(f"(?<!{_bound(pattern[0])}){''.join(parts)}(?!{_bound(pattern[-1])})")


def _bound(element: str) -> str:
    """Characters that would extend a participant number at this end."""
    if element == "N" or element.isdigit():
        return r"\d"
    if element == "A" or element.isalpha():
        return "[A-Za-z]"
    return re.escape(element)


def detect_participants(text: str, pattern: re.Pattern[str]) -> list[Detection]:
    """Participant numbers following the study pattern (FR-67)."""
    return _detections(pattern.finditer(text), "PATIENT", "participant")


_INITIALS = r"[A-Z](?:\.[A-Z]){1,2}\.?|[A-Z](?:-?[A-Z]){1,2}"
_INITIALS_CELL = re.compile(rf"\s*(?P<i>{_INITIALS})\s*")
_NEAR = 20
# Clinical acronyms of two or three capitals that are not initials (FR-69).
CLINICAL_ACRONYMS = frozenset(
    {
        "AE", "AI", "AINS", "ALAT", "ARC", "ASAT", "AVC", "BMI", "BNP", "BPCO", "CHU", "CPP",
        "CR", "CRF", "CRP", "DFG", "DM", "ECG", "EI", "EIG", "EMA", "ETT", "FA", "FC", "FEVG",
        "FR", "HAS", "HBA", "HDL", "HTA", "IC", "ICF", "IDM", "IMC", "INR", "IRM", "ITT", "IV",
        "LDL", "NA", "ND", "NFS", "OK", "PA", "PAD", "PAS", "PP", "RAS", "RCP", "SAE", "SC",
        "SOP", "TA", "TDM", "TSH", "UI", "VS",
    }
)  # fmt: skip


def detect_initials_near(text: str, participants: Iterable[Detection]) -> list[Detection]:
    """Initials within a short distance of a participant number, on the same line (FR-69)."""
    found: list[Detection] = []
    pattern = re.compile(rf"(?<![\w.\-])(?:{_INITIALS})(?![\w])")
    for participant in participants:
        line_start = text.rfind("\n", 0, participant.start) + 1
        line_end = text.find("\n", participant.end)
        line_end = len(text) if line_end == -1 else line_end
        # The whole line is searched, so that a word that goes on past the window
        # (RANDOMISE) is never cut into initials; only near matches are kept.
        for match in pattern.finditer(text[:line_end], line_start):
            near = (
                participant.start - _NEAR <= match.start() and match.end() <= participant.start
            ) or (participant.end <= match.start() and match.end() <= participant.end + _NEAR)
            if near and match.group(0).replace(".", "").replace("-", "") not in CLINICAL_ACRONYMS:
                found.append(
                    Detection(match.start(), match.end(), "INITIALS", "pattern:initials-near")
                )
    return found


def detect_initials_cell(value: str) -> list[Detection]:
    """Initials in a table cell whose column is headed "initiales" or "initials" (FR-69)."""
    match = _INITIALS_CELL.fullmatch(value)
    if match is None:
        return []
    return [Detection(match.start("i"), match.end("i"), "INITIALS", "pattern:initials-column")]


POSTCODE_COLUMN_METHOD = "pattern:column-postcode"
YEAR_COLUMN_METHOD = "pattern:column-year"
_POSTCODE_CELL = re.compile(r"\s*(?P<v>(?=[^\d]*\d[^\d]*\d)[A-Z\d](?:[ \u00a0\-]?[A-Z\d]){3,9})\s*")
_YEAR_CELL = re.compile(r"\s*(?P<v>(?:19|20)\d\d)\s*")


def detect_postcode_cell(value: str) -> list[Detection]:
    """The whole value of a cell whose column holds postcodes, of any country (FR-01, FR-89).

    Four to ten capitals and digits, with two digits at least: ``35200``, ``5004``,
    ``NR9 9ZZ``, ``D-34117``. A cell with other words is left to the other detectors.
    """
    return [
        Detection(m.start("v"), m.end("v"), "POSTCODE", POSTCODE_COLUMN_METHOD)
        for m in [_POSTCODE_CELL.fullmatch(value)]
        if m is not None
    ]


def detect_year_cell(value: str) -> list[Detection]:
    """A year alone in a cell whose column holds dates or years (FR-02)."""
    return [
        Detection(m.start("v"), m.end("v"), "DATE", YEAR_COLUMN_METHOD)
        for m in [_YEAR_CELL.fullmatch(value)]
        if m is not None
    ]


NULL_MARKERS = frozenset(
    "n/a na nd nr nc ns inconnu inconnue unknown oui non yes no neant néant aucun aucune"
    " none nil null - -- ? x".split()
) | {
    "non renseigné",
    "non renseigne",
    "non applicable",
    "sans objet",
    "à compléter",
    "a completer",
    "not applicable",
    "not available",
    "not known",
}
_NAME_CELL = re.compile(r"\s*(?P<n>[^\W\d_][^\d@{}<>|;]{0,79}?)\s*")


def detect_name_cell(value: str) -> list[Detection]:
    """The whole value of a cell whose column holds person names (FR-71).

    Only a value of letters, spaces and name punctuation, at most 80 characters, is
    taken: a longer cell, or one with a digit, an e-mail address or a code, is left
    to the other detectors. Markers of a missing value (``N/A``, ``Inconnu``,
    ``Oui``…) are not names.
    """
    match = _NAME_CELL.fullmatch(value)
    if match is None or not any(c.isalpha() for c in match["n"]):
        return []
    if " ".join(match["n"].casefold().replace(".", "").split()) in NULL_MARKERS:
        return []
    return [Detection(match.start("n"), match.end("n"), "PERSON", "pattern:name-column")]


PATTERN_DETECTORS: tuple[Detector, ...] = (
    detect_emails,
    detect_phones,
    detect_nir,
    detect_ids,
    detect_postcodes,
    detect_addresses,
    detect_dates,
)


def detect_patterns(text: str, participant: re.Pattern[str] | None = None) -> list[Detection]:
    """Every pattern detection in *text*, overlaps included (resolved later, FR-70)."""
    found = [d for detector in PATTERN_DETECTORS for d in detector(text)]
    if participant is not None:
        participants = detect_participants(text, participant)
        found += participants
        found += detect_initials_near(text, participants)
    return found
