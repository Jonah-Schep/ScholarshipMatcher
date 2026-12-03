"""Deterministic scam / spam screen (R7). Runs at ingest, before anything reaches an LLM.

levels:  block -> never shown to students      warn -> shown with a caution flag      ok
Sources vetted upstream (school portals, state agencies, USDOL) can never be *blocked* by a
keyword (e.g. "SC Education Lottery" is not gambling); they can still be flagged `warn`.
"""
from __future__ import annotations

import re

from ..models import Scholarship
from ..textutil import norm

TRUSTED_PREFIXES = ("academicworks_", "sc_che", "schev", "ncseaa", "careeronestop", "sc_tuition_grants")

_BLOCK = [
    ("application or processing fee", r"(?<!no )(?<!without an )\b(application|processing|entry|registration|handling) fee\b(?! (is |are )?(required|waived)? ?(:)? ?(none|no|\$0))"),
    ("pay to apply", r"\b(pay|payment|purchase) (is )?(required )?to (apply|enter|be considered)\b"),
    ("gambling / betting promotion", r"\b(casino|sportsbook|sports betting|online betting|poker|gambling|slot machines?|wager(ing)?)\b"),
    ("sweepstakes / random drawing", r"\b(sweepstakes|random(ly)? (drawing|draw|selected|chosen)|winners? (is|are|will be) (drawn|chosen|selected) at random|prize draw|giveaway)\b"),
    ("guaranteed award", r"\bguaranteed (scholarship|award|winner|money)\b|\byou('ve| have) (been selected|won)\b"),
    ("asks for payment details", r"\b(credit card|debit card|bank account|routing) (number|information|details)\b"),
]
_WARN = [
    ("asks for Social Security number", r"\bsocial security (number|no\.?)\b|\bSSN\b"),
    ("marketing opt-in / lead generation", r"\b(agree to (be contacted|receive)|marketing partners?|sponsors? may contact|opt[- ]in to receive|third[- ]party offers?)\b"),
    ("no-effort monthly drawing", r"\b(monthly|weekly|daily) (drawing|winner|scholarship giveaway)\b|\bno essay\b.*\b(drawing|register to win)\b"),
    ("urgency pressure", r"\b(act now|limited time offer|hurry)\b"),
]
_NEGATED = re.compile(r"\b(no|never|not|without|free of|don't|do not|does not|should not)\b[^.]{0,40}$")


def screen(s: Scholarship) -> tuple[str, list[str]]:
    text = norm(s.full_text() + " " + s.raw_text)
    trusted = s.source.startswith(TRUSTED_PREFIXES)
    block, warn = [], []
    for label, rx in _BLOCK:
        for m in re.finditer(rx, text):
            if _NEGATED.search(text[max(0, m.start() - 60): m.start()]):
                continue      # "there is no application fee", "you should not pay to apply"
            block.append(f"{label}: “{m.group(0)}”")
            break
    for label, rx in _WARN:
        m = re.search(rx, text)
        if m:
            warn.append(f"{label}: “{m.group(0)}”")
    if block and not trusted:
        return "block", block + warn
    if block or warn:
        return "warn", block + warn
    return "ok", []


# --- not a scholarship at all (WP8): AcademicWorks portals also host forms, e.g. "VT News Survey and FERPA Release"
# ("This application is a survey to express interest in being interviewed for a news story"). They carry no money,
# so they are tagged aid_type "form" and the SQL stage drops them like loans. Kept narrow on purpose.
_FORM = re.compile(r"\bthis application is (?:a|only a) (?:survey|form)\b|\b(?:news|media) survey\b|\bFERPA release\b",
                   re.I)


def is_form(s: Scholarship) -> bool:
    return bool(_FORM.search(f"{s.name}\n{s.description}"))


# --- not a single award (rules-11). Counselor pages also link to scholarship search sites, lists, tips and scam
# warnings; those rows are link-only (no amount, no description). A link-only row is an award only when its name ends
# like one ("… Scholarship", "… Award", "… Grant", "… Fellowship", "… Fund") and reads like a name, not a site or list.
# University funds whose whole text is support for a program ("To provide support for the Program in Real Estate")
# carry no student wording at all. Both are checked when matching, so the stored catalog needs no re-ingest.
_AWARD_NAME_END = re.compile(r"\b(?:scholarship|award|grant|fellowship|fund)\s*[\u200b\s]*$", re.I)
_RESOURCE_WORDS = re.compile(r"\b(?:list|lists|search|tips|mistakes|scams?|website|websites|information|database|"
                             r"directory|points|sign ?up)\b|www\.|\.(?:org|com|net)\b|\?|!|^\d+\s", re.I)
_PROGRAM_SUPPORT = re.compile(r"^\s*(?:the purpose of this fund is )?to provide (?:general )?support (?:for|to) (?:the )?"
                              r"(?:program|department|center|centre|institute|lab|laboratory|initiative)\b", re.I)
_STUDENT_WORDS = re.compile(r"\b(?:students?|recipients?|scholars?|scholarships?|award(?:ed|s)?|applicants?|"
                            r"majors?|undergraduates?|graduates?)\b", re.I)


def not_an_award(s: Scholarship) -> str:
    """Why a catalog row is not one award a student can apply for, or "" when it is (or might be)."""
    name = (s.name or "").strip()
    if s.extra.get("parse") == "link_only" and not s.amount_raw and not s.description:
        if _RESOURCE_WORDS.search(name) or not _AWARD_NAME_END.search(name):
            return "A link to a scholarship list, search site or advice page, not a single award."
    body = (s.description or "").strip()
    if body and _PROGRAM_SUPPORT.search(body) and not _STUDENT_WORDS.search(body):
        return "Funding for a university program, not a scholarship students apply for."
    return ""
