"""Check a CV or cover letter's claims against your evidence_file, Evidence.md.

  ./rolecrawl check --claims "Acme"    any unique part of a role's folder name in documents_dir

Six checks, all on the HTML (what you'll render), sentence by sentence:

1. Numbers: every number in the draft (5,475 redirects, a 30% drop, 3x faster, £40k...) must
   appear in Evidence.md or the master CV. It is read as the document's language writes it, so
   "1.000" is a thousand in a German CV and a decimal in an English one. A number that makes
   a claim is always checked, however small: one with a % or "per cent", a multiplier ("3x"),
   money ("£50"), a size ("40k", "2m", "1bn", which match 40,000 and so on), or one after "by"
   ("cut it by 12 minutes"). Plain counts of one or two digits ("3 years", "2 teams"), years,
   dates and phone numbers are allowed. Numbers written as words ("seven sites") aren't checked.
   A number only the role's Ad note holds is the employer's, never yours: it fails on the CV
   and in a letter's sentence that says "I", "me" or "my", and is a warning in any other
   sentence of a letter ("your 300 staff"). So is a short decimal such as "1,5" that nothing
   holds, in a language that writes a comma there.
2. Tools: every technology the draft names must be in Evidence.md or the master CV, outside
   the "Known gaps" section. Naming a tool you've only heard of is the most common way an
   AI-tailored CV invents experience ("used X" turning into "built X"). Sentences that say
   you haven't used something ("new to", "haven't", "not yet") are skipped, because they claim
   nothing (check 6 looks at them). So are a letter's greeting and the employer's own name. In
   a letter, a name that opens a sentence as an ordinary word could ("Swift replies matter") is
   a warning, unless the advert names the tool or the sentence says "I", "my", "we" or "our".
3. Rules: the hard rules in config.toml "claim_rules" (tools you've only tried, wording
   you must never use, and so on).
4. The opening of a letter: when its first paragraph says how long one job or stretch lasted
   ("the last two years"), the letter gives a longer count of your years somewhere too.
5. Years beside a tool or a skill: "six years in React" is a warning when your evidence gives a
   skill of that name fewer years, or no line of it gives a tool that many. A total in your
   summary, even one with the tool right after it, or the dates of a job where you used the tool,
   don't count as years in it.
6. What a letter says you lack: "I haven't led a crew" is a warning, as it gives a reader a reason
   to stop. A limit on a piece of work ("nobody has used it yet") is not one.

Prints FAIL lines for anything that breaks a rule or has no source, and WARN lines for things
to read again. check_docs.py runs this too, among its other checks.
"""

from __future__ import annotations

import html
import math
import re
import sys
import threading
from collections.abc import Iterable, Iterator, Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, NoReturn

from . import files, roles, theme, ui
from .common import config, read_evidence
from .publish import Role
from .settings import rule_regex

# Read from the settings when first needed, not on import, so --help works whatever config.toml holds.
_cfg: dict[str, Any]
EVIDENCE: Path
MASTER: Path | None
NAME: str
SETTINGS_NAMES = ("_cfg", "EVIDENCE", "MASTER", "NAME")


_LOADING, _LOADED = threading.Lock(), threading.Event()


def load_settings() -> None:
    """Read the settings this module needs, once, before the first use of any of them."""
    global _cfg, EVIDENCE, MASTER, NAME  # noqa: PLW0603 - set once, here, instead of when the module is imported
    with _LOADING:  # drafts are checked in the watcher's threads: one reads the settings, the others wait
        if _LOADED.is_set():
            return
        _cfg = config()
        EVIDENCE = Path(_cfg["evidence_file"])
        MASTER = _cfg["master_cv_path"]
        NAME = _cfg["applicant_name"]
        _LOADED.set()


_load = load_settings


def forget_settings() -> None:
    """Read these settings again at their next use. The watcher asks for it once your settings have changed."""
    with _LOADING:
        _LOADED.clear()
        for name in SETTINGS_NAMES:
            globals().pop(name, None)


def __getattr__(name: str) -> Any:
    """A setting read by name from outside, such as verify_claims.EVIDENCE, read from config.toml on first use."""
    if name in SETTINGS_NAMES:
        _load()
        if name in globals():  # unittest.mock deletes a patched name, then asks for it, on its way out
            return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


_LIST = files.reference("tools", "tools")  # data/tools.toml
TOOLS: list[str] = _LIST["tools"]
# Those that are ordinary words too. Your own copy of the file may be older and have no such list.
ALSO_WORDS: frozenset[str] = frozenset(_LIST.get("also_words", []))
NEGATED = re.compile(
    r"haven't|have not|hasn't|not yet|new to|never|no experience|don't have|didn't|learning|"
    r"would be new|gap|unfamiliar|not used|isn't something",
    re.I,
)
# Years, and plain counts of one or two digits ("3 years", "2 teams"), which are ordinary prose.
ALLOWED_NUMBER = re.compile(r"^(19|20)\d\d$|^[0-9]{1,2}$")


def number_re(n: str) -> re.Pattern[str]:
    """A number, with what marks it as a claim: money before it, or a percentage, multiplier or size after it."""
    return re.compile(
        rf"(?<![\w.])(?P<money>[£$€]\s?)?(?P<n>{n})"
        r"(?P<unit>\s?%|\s?per\s?cent\b|[x×](?!\w)|(?:k|m|bn)(?!\w))?(?!\w)",
        re.I,
    )


NUMBER = number_re(r"\d[\d,]*(?:\.\d+)?")
STOPS = r"\d{1,3}(?:\.\d{3})+(?:,\d+)?"  # "1.000", "1.234.567", "1.200,50"
NUMBER_WITH_STOPS = number_re(rf"{STOPS}|\d[\d,]*(?:\.\d+)?")
# The languages that write a number unlike English, by the first part of their code: a comma as the decimal sign, and in
# those of THOUSANDS_STOP a full stop between thousands. From `decimal` and `group` in Unicode's CLDR 48
# (https://github.com/unicode-org/cldr-json), for the languages of Europe, Indonesian, Turkish and Vietnamese. It gives
# a few countries, such as Austria and Portugal, a space, but there too a full stop before three digits means thousands.
THOUSANDS_STOP = frozenset([
    "bs", "ca", "da", "de", "el", "es", "eu", "gl", "hr", "id", "is", "it", "lb", "mk", "nl", "pt", "ro", "sl", "sr",
    "tr", "vi",
])  # fmt: skip
DECIMAL_COMMA = THOUSANDS_STOP | {
    "be", "bg", "cs", "et", "fi", "fr", "hu", "lt", "lv", "nb", "nn", "no", "pl", "ru", "sk", "sq", "sv", "uk",
}  # fmt: skip
# Where those languages have the full stop as the decimal sign after all.
DECIMAL_STOP = frozenset([
    "de-ch", "de-li", "it-ch", "es-419", "es-br", "es-bz", "es-cu", "es-do", "es-gt", "es-hn", "es-mx", "es-ni",
    "es-pa", "es-pe", "es-pr", "es-sv", "es-us",
])  # fmt: skip
# "by 12" before a month is a date ("by 12 May"); before anything else it's a change ("by 12 minutes").
MONTH = (
    r"\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
    r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b"
)
SIZE = {"k": 1000, "m": 1000_000, "bn": 1000_000_000}
# A letter's sentence about you, in the words decision 0010 gives: "I" (with "I'm", "I've"...), "me", "my", "mine",
# "myself". Case matters for "I", so the "i" of "i.e." isn't it. A CV needs none: every line of it is about you.
FIRST_PERSON = re.compile(r"\bI\b|\b(?i:me|my|mine|myself)\b")
# The same with "we" and "our", which name a tool as yours as much as "I" does. "US" is the country.
SPEAKER = re.compile(rf"{FIRST_PERSON.pattern}|\b(?:(?i:we|our|ours|ourselves)|[Uu]s)\b")
# A greeting and nothing more: up to five words, with no comma or full stop before the end.
GREETING = re.compile(r"(?:Dear|Hello|Hi)(?: (?:Mr|Mrs|Ms|Dr|Prof)\.)?(?: [^\s,.!?:]+){1,5}\s?[,:!]?$")


NOT_A_TITLE = "".join(rf"(?<!\b{t}\.)" for t in ("Mr", "Mrs", "Ms", "Dr", "Prof"))  # "Ms. Lee" is no sentence end


def text_of(path: Path) -> list[str]:
    """Visible text of an HTML file, one sentence or list item per entry."""
    h = path.read_text(encoding="utf-8")
    h = re.sub(r"(?is)<(style|script|head)\b.*?</\1>", " ", h)
    if "Cover letter" in path.name:
        h = theme.OPENING.sub(" ", h, count=1)
    return sentences(h)


def sentences(h: str) -> list[str]:
    """The text of some HTML, one sentence or list item per entry."""
    h = re.sub(r'(?is)<span class="todo">.*?</span>', " ", h)
    h = re.sub(r"(?i)</(p|li|h\d|dd|dt|div|tr)>|<br[^>]*>", "\n", h)
    t = html.unescape(re.sub(r"<[^>]+>", " ", h))
    out = []
    for raw in t.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if line:
            out += [s.strip() for s in re.split(rf"{NOT_A_TITLE}(?<=[.!?])\s+(?=[A-Z])", line) if s.strip()]
    return out


def without_gaps(evidence: str) -> str:
    """Your evidence without its "Known gaps" section: that heading, and all below it up to one of its level or higher.

    A deeper heading belongs to the gaps. A # line in a code block never ends them, though it can start them, in case
    the block was left open. A heading in a quote (>) starts them too, and ends only gaps that began in one.
    """
    kept: list[str] = []
    gaps = 0  # the level of the Known gaps heading being left out, or 0 outside one
    gaps_quoted = False
    fence = ""
    for line in evidence.splitlines():
        if mark := re.match(r" {0,3}(`{3,}|~{3,})", line):
            if not fence:
                fence = mark[1]
            elif mark[1].startswith(fence) and not line.strip(" \t`~"):
                fence = ""
        elif heading := re.match(r"((?: {0,3}>)*) {0,3}(#{1,6})[ \t]+(.*)", line):
            quoted, level = bool(heading[1]), len(heading[2])
            named = re.match(r"known gaps\b", heading[3], re.I) is not None
            if (named and not gaps) or (not fence and level <= gaps and (gaps_quoted or not quoted)):
                gaps, gaps_quoted = (level if named else 0), quoted
        if not gaps:
            kept.append(line)
    return "\n".join(kept)


def sources(folder: Path) -> tuple[str, str]:
    """What claims may rest on (Evidence.md outside Known gaps, the master CV and your own words), and the advert."""
    _load()
    supported = without_gaps(read_evidence(EVIDENCE))
    master = "\n".join(text_of(MASTER)) if MASTER and MASTER.is_file() else ""
    # Your own words in config.toml count as evidence too: an interest or value may name a tool or a number.
    own = [_cfg.get("elevator_pitch", ""), *_cfg.get("personal_values", []), *_cfg.get("personal_interests", [])]
    master += "\n" + "\n".join([*own, _cfg.get("right_to_work", "")])
    # The advert is the role's Ad note in the vault; older application folders kept their own copy.
    candidates = [_cfg["roles_dir"] / folder.name / f"{roles.AD}.md", folder / "Job advert.md"]
    advert = next((p.read_text(encoding="utf-8") for p in candidates if p.exists()), "")
    index = candidates[0].with_name(f"{roles.INDEX}.md")
    if index.is_file():  # the company and the job title: the Ad note has had no title since 5.1.0
        role = Role(index, False, index.read_text(encoding="utf-8"))
        advert = f"{role.value('company')}: {role.value('role')}\n{advert}"
    return supported + "\n" + master, advert


def number_signs(lang: str) -> str:
    """What a language, by its code, writes unlike English in a number: ".," for "1.000,5", "," for "0,5", or ""."""
    language, *more = re.split("[-_]", lang.lower())
    if more and f"{language}-{more[-1]}" in DECIMAL_STOP:
        return ""
    return ".," if language in THOUSANDS_STOP else "," if language in DECIMAL_COMMA else ""


def norm_num(s: str) -> str:
    return s.replace(",", "")


def readings(n: str, signs: str) -> set[str]:
    """Each number that `n` can be in a document with these `number_signs`: always one in English.

    In German "1.000" is 1000. Its evidence can be in English, where that is a decimal and "1,000" is 1000, and
    nothing says which. So a number that makes sense both ways is read both ways, in the document and in the evidence.
    """
    n = n.rstrip(",")
    out = set()
    if ("," in signs and re.fullmatch(r"\d+,\d+", n)) or ("." in signs and re.fullmatch(STOPS, n)):
        out.add(n.replace(".", "").replace(",", "."))
    if not out or re.fullmatch(r"\d{1,3}(?:,\d{3})+|\d+\.\d+", n):
        out.add(norm_num(n))
    return out


def values(m: re.Match[str], signs: str) -> set[str]:
    """A matched number as one form for each reading, so "£40k", "40,000" and "40000" are the same number."""
    size = SIZE.get((m["unit"] or "").lower())
    if size is None:
        return readings(m["n"], signs)
    scaled = [Decimal(n) * size for n in readings(m["n"], signs)]
    return {str(int(x)) if x == x.to_integral_value() else format(x.normalize(), "f") for x in scaled}


def numbers(s: str, signs: str) -> Iterator[re.Match[str]]:
    return (NUMBER_WITH_STOPS if "." in signs else NUMBER).finditer(s)


def numbers_in(s: str, signs: str) -> set[str]:
    return {n for m in numbers(s, signs) for n in values(m, signs)}


def unsupported_numbers(s: str, known: set[str], signs: str) -> dict[str, bool]:
    """The numbers in a sentence that aren't in `known` and aren't allowed as ordinary prose, and if each is sure.

    A short decimal with a comma, such as "1,5", is never sure: the word after it can make it a size ("1,5 Mio."). No
    list of such words is read, as they start like ordinary ones ("tis" is a thousand in Czech, and "Tische" are tables).
    """
    out: dict[str, bool] = {}
    for m in numbers(s, signs):
        # As written where it can be read two ways, so "2.000" and "3,5" are no year and no count of two digits.
        n = m["n"].rstrip(",") if signs else norm_num(m["n"])
        if values(m, signs) & known:
            continue
        if m["money"] or m["unit"]:
            # "40k", "42"
            out[n + (m["unit"] or "").lower() if m["unit"] and m["unit"].lower() in SIZE else n] = True
        elif re.search(r"\bby\s+$", s[: m.start()], re.I) and not re.match(MONTH, s[m.end() :], re.I):
            if not re.match(r"^(19|20)\d\d$", n):
                out[n] = True  # "by 12 minutes", but not "by 2024" or "by 12 May"
        elif not ALLOWED_NUMBER.match(n):
            out[n] = out.get(n, False) or not ALLOWED_NUMBER.match(norm_num(n))
    return out


def number_problems(s: str, own: set[str], known: set[str], about_you: bool, signs: str) -> tuple[list[str], list[str]]:
    """Failures and warnings for a sentence's numbers. `own` is what your evidence holds, `known` adds the advert's.

    A number only the advert holds is the employer's. It fails when it is sure and the sentence is about
    you, and is a warning otherwise. Both quote only the number and the draft's own sentence, never the advert.
    """
    fails: list[str] = []
    warns: list[str] = []
    missing = unsupported_numbers(s, known, signs)
    for n, sure in missing.items():
        (fails if sure else warns).append(
            f'number {n} is in none of Evidence.md, the master CV or the advert: "{s[:110]}"'
        )
    theirs = {n: sure for n, sure in unsupported_numbers(s, own, signs).items() if n not in missing}
    for n, sure in sorted(theirs.items()):
        if about_you and sure:
            fails.append(
                f"number {n} comes only from the advert, so it is the employer's, not yours: "
                "remove it or use a figure from your evidence, or quote the employer without I, me or my: "
                f'"{s[:110]}"'
            )
        else:
            warns.append(
                f"number {n} comes only from the advert: reread that this sentence quotes the employer "
                f'and claims nothing for you: "{s[:110]}"'
            )
    return fails, warns


def as_written(name: str) -> str:
    """A tool's name as a pattern: with a capital where a line starts ("Pandas") or a version after it ("C++17").

    Otherwise as it is spelt in the list: "remix" and "express" in prose are not tools.
    """
    first = f"[{name[0].upper()}{name[0]}]" if name[0].islower() else re.escape(name[0])
    version = "" if name[-1].isdigit() else r"\d*"  # "D365" is not D3
    return rf"{first}{re.escape(name[1:])}{version}"


def tool_re(name: str) -> re.Pattern[str]:
    return re.compile(
        rf"(?<![\w.-]){as_written(name)}(?![\w-])" + ("" if name != "Go" else r"(?!\s+(?:live|deep|to|through|beyond))")
    )


def may_be_a_word(name: str, s: str, hits: list[re.Match[str]]) -> bool:
    """Whether this tool's name in `s` could be an ordinary word, as in "Swift replies matter".

    Only for the names in ALSO_WORDS, and only when its one place in `s` (`hits`) is the first word, where the
    capital says nothing.
    check_file asks only about a letter's sentence that is not about you, for a tool the advert never names.
    """
    return (
        name in ALSO_WORDS
        and len(hits) == 1
        and hits[0].group(0) == name  # "Swift5" is only the tool
        and re.fullmatch(r"\W*", s[: hits[0].start()]) is not None
        and re.match(r"\s+[a-z]", s[hits[0].end() :]) is not None
    )


def tool_problems(s: str, supported: str, advert: str, employer: str, cv: bool) -> tuple[list[str], list[str]]:
    """Failures and warnings for the tools a sentence names and your evidence does not.

    A letter's greeting is left out, since a surname can be a tool's name ("Dear Ms Jenkins,"). So is one
    that stands inside the employer's name, there only: at Grafana Labs, "I ran Grafana" is still a claim.
    """
    if NEGATED.search(s) or (not cv and GREETING.match(s) and not SPEAKER.search(s)):
        return [], []
    fails, warns = [], []
    named = [m.span() for m in re.finditer(rf"(?<!\w){re.escape(employer)}(?!\w)", s, re.I)] if employer else []
    for tool in TOOLS:
        hits = [m for m in tool_re(tool).finditer(s) if not any(a <= m.start() and m.end() <= b for a, b in named)]
        if not hits or tool_re(tool).search(supported):
            continue
        if tool_re(tool).search(advert):
            fails.append(f'names {tool}, which your evidence never mentions (it is in the advert): "{s[:110]}"')
        elif not cv and not SPEAKER.search(s) and may_be_a_word(tool, s, hits):
            warns.append(f'"{tool}" is a tool your evidence never mentions, or an ordinary word here: "{s[:110]}"')
        else:
            fails.append(f'names {tool}, which your evidence never mentions: "{s[:110]}"')
    return fails, warns


# How to reach you: a web address with http or www, an email address, or a phone number with its country code. An
# email's domain ends in letters: svelte@4.2.1 is a version.
REACH = re.compile(
    r"(?:https?://|\bwww\.)[^\s|·•<>]+|[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}"
    r"|(?<![\w.])\+(?=(?:\D{0,3}\d){9})\d{1,3}[\s.-]?(?:\(\d{1,4}\)[\s.-]?)?\d(?:[\s.-]?\d){5,11}(?!\w|\s?%|,\d)"
)
# A web address with neither, such as github.com/you. Only in lower case and never ending in .js, since Socket.io,
# ASP.NET and Next.js are tools.
BARE = re.compile(r"(?<![\w@.-])(?:[a-z\d-]+\.)+(?!js\b)[a-z]{2,}\b(?:/[^\s|·•<>]*)?")
# Tools named like a web address, beside those in TOOLS: "socket.io/Svelte" is two tools, not a page.
ADDRESS_NAMES = frozenset({"socket.io"})
# The words a contact line can hold in lower case.
LABEL = re.compile(r"\b(?:e-?mail|phone|tel|mobile|web|website|portfolio|password|and|or|de|la)\b")


def names_a_tool(address: str) -> bool:
    """Whether what reads as a web address is a tool's name, such as ASP.NET."""
    return address.partition("/")[0].lower() in ADDRESS_NAMES | {t.lower() for t in TOOLS}


def without_contacts(s: str) -> str:
    """A sentence without its addresses and phone numbers, which claim nothing."""
    return BARE.sub(lambda m: m[0] if names_a_tool(m[0]) else " ", REACH.sub(" ", s))


def contact_line(s: str) -> bool:
    """Whether a line only says how to reach you, so its numbers are a postal address or a local phone number."""
    return len(s) < 120 and bool(REACH.search(s)) and not re.search(r"\b[a-z]", LABEL.sub(" ", without_contacts(s)))


WORDS = [
    "", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
    "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty", "forty",
]  # fmt: skip
COUNT = rf"(?P<n>\d{{1,2}}|(?:twenty|thirty|forty)-\w+|{'|'.join(WORDS[1:])})"
YEARS = (
    r"(?:(?:just|over|about|around|almost|nearly|more than)\s+){0,2}"
    rf"(?<![\w-]){COUNT}\+?[\s-]years?\b"
    r"(?P<whole>['’]?\s+(?:of\s+)?(?:\w+\s+){0,2}experience\b)?"  # how someone gives all the years they have
)
YEARS_LINE = (
    rf"\byears['’]?\s+(?:of\s+)?(?:\w+\s+){{0,2}}experience\W{{1,6}}{COUNT}\b"  # as Evidence.md's template has it
)
LAST = r"(?:the|my)\s+(?:last|past)\s+"
# How an opening says how long one job or stretch lasted. The sentence is always about you.
STRETCHES = [
    re.compile(p, re.I)
    for p in (
        rf"\b(?:for\s+(?:{LAST})?|(?:over|in)\s+{LAST}){YEARS},?\s+(?-i:I)\b",
        rf"(?-i:\bI\b)[^,;:]*?\b(?:(?:for|over|in)\s+{LAST}|(?:spent|finished)\s+(?:{LAST})?){YEARS}",
        rf"{YEARS}\s+(?:at|with)\s+(?-i:(?P<name>[A-Z][\w.+#]*))",
    )
]
# Before the years: someone else did it ("your" is fine in "your platform role").
SOMEONE_ELSE = re.compile(
    r"\b(?:how|that|which|who|you|they|he|she|their|his|her|your(?!(?: \w+){0,3} (?:role|job|post|position)\b)"
    r"|(?:and|as|while|because|where) (?-i:(?!I\b)[A-Z])\w*|admir\w+|watch\w*|notic\w+|saw|seen?|enjoy\w*|(?<!['’]d )(?<!would )liked?)\b",
    re.I,
)
# On either side: the years went on a course, a plan, time away from work, or something read, followed or used.
NOT_WORK = re.compile(
    r"\b(?:follow\w*|read|(?-i:I)(?:['’]ve| have)? used?|degree|course|university|college|school|bootcamp"
    r"|stud(?:y|ied|ying)|learn(?:t|ed|ing)?|plan|roadmap|budget|contract|caring|cared|away from|career break|parental leave)\b",
    re.I,
)


def count(m: re.Match[str]) -> int:
    """The years a match of YEARS gives, in digits or words. "Twenty-five" counts as more than twenty."""
    n = m["n"].lower()
    return int(n) if n.isdigit() else WORDS.index(n.partition("-")[0]) + ("-" in n)


def one_job_long(opening: str, letter: list[str], supported: str) -> str:
    """The sentence of a letter's first paragraph that gives the length of one job, or "" when there is none.

    Also "" when a sentence about you gives a longer count of years, or the count is one your evidence gives as years of
    experience. A doubtful case passes: a failure costs a draft.
    """
    yours = " ".join(s for s in letter if FIRST_PERSON.search(s) or "experience" in s)
    if re.search(r"\bdecades?\b|\bsince (?:19|20)\d\d\b", yours):
        return ""
    longest = max((count(m) + bool(m["whole"]) for m in re.finditer(YEARS, yours, re.I)), default=0)
    totals = {count(m) for m in re.finditer(YEARS, supported, re.I) if m["whole"]}
    totals |= {count(m) for m in re.finditer(YEARS_LINE, supported, re.I)}
    for s in filter(FIRST_PERSON.search, re.split(rf"{NOT_A_TITLE}(?<=[.!?])\s+", opening)):
        for m in filter(None, (p.search(s) for p in STRETCHES)):
            before = re.sub(r"\bI(?:['’]m| am) an? .*? who\b", "I", re.split(r"[,;:]", s[: m.start("n")])[-1])
            clause = before + re.split(r"[,;:]| and | but ", s[m.start("n") :])[0]
            tool = m.groupdict().get("name") in {t.split()[0] for t in TOOLS}  # "two years with React" is a skill
            if not (
                m["whole"]
                or tool
                or count(m) in totals
                or longest > count(m)
                or SOMEONE_ELSE.search(before)
                or NOT_WORK.search(clause)
            ):
                return s
    return ""


# A line of your evidence with a label, as its template lists a skill: "- React: two years, at Acme".
LABELLED = re.compile(r"(?m)^\s*(?:[-*+]\s+)?\**(?P<label>[A-Za-z][^:\n]{1,60}?)\**:\**\s+(?P<rest>.+)$")
# A label that gives a whole career, as the template's "Years of professional experience" does.
WHOLE_CAREER = re.compile(r"\b(?:experience|years|career|total)\b", re.I)
# One that can only be the total: "Years", "Years of professional experience", not "Years in payroll".
TOTAL = re.compile(
    r"(?:(?:total|years|of|in|whole|professional|commercial|relevant|work(?:ing)?|industry)\s+)*"
    r"(?:experience|years|career|total)\s*",
    re.I,
)
# Each amount of time a line gives: "2 years", "8.5 years", "18 months", "a decade". The unit can be left out where the
# number still reads as years ("two years as a commis, three as a chef"), but "40 pages" is no amount of time.
AMOUNT = re.compile(
    rf"(?<![\w.])(?P<n>\d{{1,2}}(?:\.\d+)?|(?:twenty|thirty|forty)-\w+|an?|{'|'.join(WORDS[1:])})(?P<half>\s+and\s+a\s+half)?"
    r"\+?(?:[\s-](?P<unit>years?|months?|decades?)\b|(?=\s+(?:at|as|in|on|for|with|full|part|running)\b|\s*(?:[,;)]|\.?\s*$)))",
    re.I,
)
# Dates that say how long: "2018 to 2024", "January 2018 to now", "since 2021". A year alone only says when.
DATES = re.compile(
    r"\b(?:(?P<open>since|started|began)\s+(?:in\s+)?(?:[a-z]+\s+)?)?(?P<start>(?:19|20)\d\d)\b"
    r"(?:\s*(?:to|until|[-\u2013\u2014])\s*(?:[a-z]+\s+)?(?:(?P<end>(?:19|20)\d\d)|(?P<now>now|today|present|date|current))\b)?",
    re.I,
)
# What stands between the years and the skill they are years of: "of", "in", "of using", "working with".
YEARS_OF = re.compile(
    YEARS + r"\s+(?:(?:of|in|with|on|across)\s+)?(?:(?:hands-on|daily)\s+)?"
    r"(?:(?:using|writing|teaching)\s+|(?:working|building|developing|coding)\s+(?:in|with|on)\s+)?",
    re.I,
)
FOR_YEARS = re.compile(rf"\s+(?:for\s+(?:{LAST})?|(?:over|in)\s+{LAST}){YEARS}", re.I)
NEXT_SKILL = re.compile(r"\s*(?:,\s*and|,|/|&|and)\s+|/", re.I)
# After a skill's name: nothing more of a name. "React Native" is not React, nor "sales leadership" sales.
NAME_ENDS = r"(?=\W*$|\s*[,.;:()&/]|\s+(?:and|or|at|on|for|in|with|as|across|to|from|since|through|while|but|by)\b)"
# A skill later in a list with a count of its own: "eight years in accounts, payroll for two".
OWN_COUNT = re.compile(
    rf"\W*(?:(?:for|since|over|in|the|last|past|about|just)\s+)*(?:\d|(?:{'|'.join(WORDS[1:])})\b)", re.I
)
# A name as a tool is written: "Xero", "Power BI", "SystmOne".
PRODUCT = re.compile(r"(?<![\w.])[A-Z][\w+#]*(?:[.-]\w+)*(?: [A-Z][\w+#]*)*" + NAME_ENDS)
ASKED = re.compile(
    r"\byou(?:['’](?:d|re|ve))?\s+(?:\w+\s+)?(?:ask|want|need|look|prefer|require|mention|hope|list)\w*", re.I
)


def amounts(text: str) -> float:
    """The years a line gives as amounts, all together: 5 for "a year on a course, then four at work"."""
    found = list(AMOUNT.finditer(text))
    if not any(m["unit"] for m in found):  # with no unit in the line, only a number it opens with can be years
        found = [m for m in found if not text[: m.start()].strip()]
    years = 0.0
    for m in found:
        word, unit = m["n"].lower(), (m["unit"] or "").lower()
        if word in ("a", "an") and not unit:
            continue
        n = 1.0 if word in ("a", "an") else float(word) if word[0].isdigit() else float(count(m))
        n += 0.5 if m["half"] else 0
        years += n / 12 if unit.startswith("month") else n * 10 if unit.startswith("decade") else n
    return years


def dated(text: str) -> set[int]:
    """Every calendar year inside the dates a line gives."""
    out: set[int] = set()
    for m in DATES.finditer(text):
        if m["end"] or m["now"] or m["open"]:
            out |= set(range(int(m["start"]), int(m["end"] or date.today().year) + 1))
    return out


def skill_years(supported: str) -> dict[str, float]:
    """The most years your evidence can be read to give each skill it lists, all its lines together."""
    given: dict[str, float] = {}
    dates: dict[str, set[int]] = {}
    for line in LABELLED.finditer(supported):
        if WHOLE_CAREER.search(line["label"]):
            continue
        label = line["label"].strip()
        parts = [p.strip() for p in re.split(r",|/|&|\band\b", label)]
        for name in {label.lower(), *(p.lower() for p in parts if p in TOOLS)}:
            given[name] = given.get(name, 0) + amounts(line["rest"])
            dates.setdefault(name, set()).update(dated(line["rest"]))
    return {n: most for n, years in given.items() if (most := max(years, len(dates[n])))}


def total_years(label: str, rest: str) -> int:
    """The years a line for your whole career gives, by the first count in it: 6 for "6 (web development)".

    A label without "years" needs them after the count: "Experience: one agency and two charities" gives none.
    """
    first = re.search(rf"\b{COUNT}\b(?!\s+(?:month|decade))", rest, re.I)
    if first and ("year" in label.lower() or re.match(r"\+?\s*(?:years?\b|[,.;(]|$)", rest[first.end() :], re.I)):
        return count(first)
    return int(amounts(rest))


def career_years(supported: str, named: re.Pattern[str]) -> float:
    """The years of your whole career, as in "Years of experience: 6", where they say nothing about a tool.

    Infinity when no line gives them, or when a line gives the tool (`named`) as many in any words: "Years: 6, in React",
    "React (six years)", "Six years' experience in React". Only "engineer with six years' experience in React" gives the
    tool none: a summary puts its writer's total there. Of several such lines the highest counts.
    """
    career = told = 0
    for line in supported.splitlines():
        labelled = LABELLED.match(line)
        total = labelled if labelled and TOTAL.fullmatch(labelled["label"]) else None
        if named.search(line):
            if total:
                return math.inf
            for m in re.finditer(YEARS, line, re.I):
                before = line[: m.start()]
                if not m["whole"] or not re.search(r"\w", before) or named.search(before):
                    told = max(told, count(m))
        elif total:
            career = max(career, total_years(total["label"], total["rest"]))
    return career if career > told else math.inf


def line_years(name: str, supported: str, skills: dict[str, float], totals: bool = False) -> float:
    """The most years any one line of your evidence gives a tool or skill.

    Never several lines together, nor the headings above: a long file names a tool in many projects, and their numbers
    and dates would add up to any count. Your master CV can repeat the total beside a skill, and a draft takes its words
    from there. So beside a list that gives the skill fewer years, only a line about the whole career settles it, and
    a summary's total is never the skill's (`career_years`), unless `totals` asks for it.
    """
    named = re.compile(rf"(?i)(?<!\w){re.escape(name)}(?!\w)")
    career_total = math.inf if totals else career_years(supported, named)
    most = 0.0
    for line in supported.splitlines():
        if not named.search(line):
            continue
        labelled = LABELLED.match(line)
        career = labelled and WHOLE_CAREER.search(labelled["label"])
        if labelled and career and re.search(r"\ball\b", labelled["rest"], re.I):  # "9, all in teaching"
            most = max(most, amounts(labelled["rest"]))
        if name.lower() in skills and not career:
            continue
        for part in re.split(r"(?<=[.;])\s", line):
            if named.search(part):
                claimed = years_claimed(part, {*skills, name.lower()}, career_total)
                joined = [years for n, years, _ in claimed if n.lower() == name.lower()]
                # a count elsewhere in the line, "six years of building sites with React", is the career's
                most = max([most, len(dated(part)), *joined])
    return most


def names_beside_years(s: str, supported: str) -> set[str]:
    """Names a sentence gives years of experience in, that your evidence has too: tools no list of ours holds, as "Xero".

    "Six years in Leeds" and an employer your evidence names with "at" or "for" are left out.
    """
    out = set()
    for m in YEARS_OF.finditer(s):
        if m["whole"] or not re.search(r"(?i)years?['’]?\s+(?:in|with|on)?\s*$", m[0]):
            out |= set(PRODUCT.findall(s[m.end() :]))
    return {
        n
        for n in out
        if re.search(rf"(?<!\w){re.escape(n)}(?!\w)", supported)
        and not re.search(rf"\b(?:at|for|near|joined)\s+(?:the\s+)?{re.escape(n)}(?!\w)", supported)
    }


def years_claimed(s: str, skills: Iterable[str], career: float = math.inf) -> list[tuple[str, int, str]]:
    """Each skill or tool a sentence joins to a count of years, with the count and its words: "six years in React and CSS".

    A count of `career`, or one year more, is left out as the years of a whole career (`career_years`). One further
    from it stays: the line taken for the career's can be about one job.
    """
    tools = {t.lower() for t in TOOLS}  # a tool is matched as the list spells it, any other skill in any case
    names = sorted([*TOOLS, *(n for n in skills if n not in tools)], key=len, reverse=True)
    here = [
        (n, re.compile((as_written(n) if n in TOOLS else rf"(?i:{re.escape(n)})") + NAME_ENDS))
        for n in names
        if n.lower() in s.lower()
    ]
    found = []
    for m in YEARS_OF.finditer(s):
        if career <= count(m) <= career + 1:
            continue
        at, listed = m.end(), False
        while hit := next(((n, h) for n, p in here if (h := p.match(s, at))), None):
            if listed and OWN_COUNT.match(s, hit[1].end()):
                break
            found.append((hit[0], count(m), m["n"].lower()))
            following = NEXT_SKILL.match(s, hit[1].end())
            at, listed = following.end() if following else len(s), True
    for m in FOR_YEARS.finditer(s):
        if name := next((n for n, _ in here if re.search(rf"(?i)(?<![\w-]){re.escape(n)}$", s[: m.start()])), None):
            found.append((name, count(m), m["n"].lower()))
    return found


def years_warnings(s: str, supported: str, skills: dict[str, float], cv: bool) -> list[str]:
    """Warnings for years a sentence gives a skill or tool, when your evidence seems to give fewer or none.

    Never a failure: people write their years in too many ways for code to be sure, and a true count must pass. One
    year more is let through, as your file may be a year old.
    """
    if ASKED.search(s) or NEGATED.search(s) or not (cv or FIRST_PERSON.search(s)):
        return []
    warns = []
    for name, years, words in years_claimed(s, {*skills, *(n.lower() for n in names_beside_years(s, supported))}):
        given = skills.get(name.lower())
        most = max(given or 0, line_years(name, supported, skills))
        if years > most + 1:
            has = f"your evidence seems to give it {given:.0f}" if given else "your evidence gives it no such count"
            if line_years(name, supported, skills, totals=True) >= years:
                has = (
                    "only a summary gives it that many, which may be your whole career's. If they are true, add "
                    f'"{name}: {words} years" to Evidence.md'
                )
            warns.append(f'gives {name} {words} years, and {has}: "{s[:110]}"')
    return warns


def years_to_mend(markup: str, supported: str, cv: bool) -> list[str]:
    """What to tell an AI of each sentence in its HTML that gives a tool or skill more years than your evidence does."""
    skills, found = skill_years(supported), []
    for s in sentences(markup):
        warnings = years_warnings(without_contacts(s), supported, skills, cv)
        # What follows the years in a warning is advice for you, on what to add to Evidence.md.
        if gives := " and ".join(w.partition(" years, and ")[0] + " years" for w in warnings):
            found.append(
                f'"{s}" {gives}, and the evidence does not seem to. Give the count to the career, as in "six years of '
                'experience, including work with React", or leave it out. If the evidence does give that tool or skill '
                "that many years, leave the sentence as it is."
            )
    return found


# A letter that says what its writer lacks: a few plain forms, in the first person. It has no exceptions, since it only
# warns, and you can tell at a glance whether the advert or your notes ask for the sentence. "I haven't used it", or
# "the app", is about a piece of work, so what follows "used" is never "it" or "the".
_HAD = r"(?:experience|background|training|qualifications?|degree|licen[cs]e|certificate)\b"
LACKS = re.compile(
    r"(?:\bI(?: have not| haven['\u2019]t| have never|['\u2019]ve not|['\u2019]ve never)|\bn(?:or|either) have I)"
    r"(?: yet| ever)? (?:(?:led|managed|run|held|taught|built) (?:a|an|any)\b|worked (?:in|with|as|on an?)\b"
    r"|used (?!(?:it|them|this|that|these|those|the|my|our)\b)|been (?:trained|responsible|in charge)\b)"
    rf"|\bI have (?:no|little|(?:only )?limited)(?: (?!gaps?\b)[\w-]+)? {_HAD}"
    rf"|\bI (?:don['\u2019]t|do not)(?: yet)? have (?:an?|any|much)(?: (?!gaps?\b)[\w-]+){{0,2}} {_HAD}"
    r"|\bI lack\b|\bI(?:['\u2019]m| am) not (?:yet )?(?:an? )?(?:qualified|registered|certified|trained|licensed)\b"
    r"|\bthe (?:nearest|closest) (?:thing )?I(?:['\u2019]ve| have)\b",
    re.I,
)
# "I've never led a project that ran late" and "I haven't run a shift without a talk" are strengths. Only the clause
# with the lack is read for it, as the next one can be about other work: "I haven't led a crew, but I have run jobs
# without a supervisor".
NO_LACK = re.compile(r"\bnever\b.* (?:that|who|which)\b|\b(?:without|since)\b", re.I)
CLAUSE_ENDS = re.compile(r"[,;:]|\s(?:but|though|although|while|and (?:I|have|am))\b", re.I)


def lacks(letter: list[str]) -> list[str]:
    """Warnings for a letter's sentences that say what you lack in plain words, each quoted."""
    warns = []
    for s in letter:
        found = LACKS.search(s)
        if not found:
            continue
        ends = CLAUSE_ENDS.search(s, found.end())
        if NO_LACK.search(s[found.start() : ends.start() if ends else len(s)]):
            continue
        start = max(0, found.start() - 30)
        quote = ("…" if start else "") + s[start : found.end() + 60].strip(" .")
        warns.append(
            f'says what you lack: "{quote}". Leave it out, unless the advert or your notes ask for it, or the law needs '
            "it for this job"
        )
    return warns


PAGE_LANG = re.compile(r"""<html\b[^>]*?\slang\s*=\s*["']?([\w-]+)""", re.I)


def language_of(path: Path, cv: bool, locale: str) -> str:
    """The code of a document's language: a CV keeps your master CV's, and a letter is written in the one of `locale`.

    A letter's page has your master CV's `lang` too, as it borrows its head, so that says nothing about the letter.
    """
    tag = PAGE_LANG.search(path.read_text(encoding="utf-8")) if cv else None
    return tag[1] if tag else locale


def check_file(
    path: Path, supported: str, advert: str, rules: list[dict[str, Any]], employer: str = "", locale: str = ""
) -> tuple[list[str], list[str]]:
    """Failures and warnings for one HTML document's claims."""
    fails: list[str] = []
    warns: list[str] = []
    cv = "Cover letter" not in path.name  # as check_docs tells them apart; a CV line is about you, "I" left out
    signs = number_signs(language_of(path, cv, locale))
    own_nums = numbers_in(supported, signs)
    known_nums = own_nums | numbers_in(advert, signs)
    skills = skill_years(supported)
    letter = text_of(path)
    for sentence in letter:
        s = without_contacts(sentence)
        # 1. numbers
        counted = "" if contact_line(sentence) else s
        num_fails, num_warns = number_problems(counted, own_nums, known_nums, cv or bool(FIRST_PERSON.search(s)), signs)
        fails += num_fails
        warns += num_warns
        # 2. tools
        tool_fails, tool_warns = tool_problems(s, supported, advert, employer, cv)
        fails += tool_fails
        warns += tool_warns
        warns += years_warnings(s, supported, skills, cv)
        # 3. rules
        for r in rules:
            if r.get("skip_if_gap") and NEGATED.search(s):
                continue
            if rule_regex(r).search(s) and not (r.get("unless") and re.search(r["unless"], s, re.I)):
                (fails if r.get("level", "fail") == "fail" else warns).append(f'{r["message"]}: "{s[:110]}"')
    # 4. the opening of a letter, and 6. what it says you lack
    if not cv:
        warns += lacks(letter)
        from .draft import letter_paragraphs  # imported here: draft imports check_docs, which imports this module

        opening = letter_paragraphs(path.read_text(encoding="utf-8"))[:1]
        if s := one_job_long(" ".join(" ".join(opening).split()), letter, supported):
            fails.append(
                "the opening says how long one job lasted, which can make a career look that short: say what you did "
                f'there, and give your total experience if your evidence states it: "{s[:110]}"'
            )
    return sorted(set(fails)), sorted(set(warns))


def check_folder(folder: Path, only: Sequence[Path] | None = None) -> dict[str, tuple[list[str], list[str]]]:
    """Claim check results for every CV and letter HTML in an application folder, or for `only` those given."""
    _load()
    supported, advert = sources(folder)
    employer = folder.name.split(",")[0]
    return {
        p.name: check_file(p, supported, advert, _cfg.get("claim_rules", []), employer, _cfg.get("locale", ""))
        for p in (files.named(folder, NAME, " - *.html") if only is None else only)
    }


def check_roles(names: list[str]) -> NoReturn:
    """The claim check alone on each named role's documents, then exit 1 if any claim fails, else 0."""
    from .check_docs import find, no_cv  # imported here: check_docs imports this module

    bad = False
    for name in names:
        folder = find(name)
        checked = check_folder(folder)
        with ui.result():  # the report is what was asked for: stdout; anything said while checking stays on stderr
            ui.heading(folder.name)
            if not checked:  # pages under another name than applicant_name: nothing was read, so nothing passed
                ui.fail(no_cv())
                bad = True
            for f, (fails, warns) in checked.items():
                if fails:
                    ui.fail(f, f"{len(fails)} claim{'s' if len(fails) != 1 else ''} to fix")
                else:
                    ui.ok(f)
                for x in fails:
                    ui.item(x)
                for x in warns:
                    ui.item(f"reread: {x}")
                bad |= bool(fails)
    sys.exit(1 if bad else 0)
