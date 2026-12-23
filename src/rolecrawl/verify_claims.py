"""Check a CV or cover letter's claims against your evidence_file, Evidence.md.

  ./rolecrawl check --claims "Acme"    any unique part of a role's folder name in documents_dir

Four checks, all on the HTML (what you'll render), sentence by sentence:

1. Numbers: every number in the draft (5,475 redirects, a 30% drop, 3x faster, £40k...) must
   appear in Evidence.md or the master CV. A number that makes a claim is always checked,
   however small: one with a % or "per cent", a multiplier ("3x"), money ("£50"), a size
   ("40k", "2m", "1bn", which match 40,000 and so on), or one after "by" ("cut it by 12
   minutes"). Plain counts of one or two digits ("3 years", "2 teams"), years, dates and
   phone numbers are allowed. Numbers written as words ("seven sites") aren't checked. A
   number only the role's Ad note holds is the employer's, never yours: it fails on the CV
   and in a letter's sentence that says "I", "me" or "my", and is a warning in any other
   sentence of a letter ("your 300 staff").
2. Tools: every technology the draft names must be in Evidence.md or the master CV, outside
   the "Known gaps" section. Naming a tool you've only heard of is the most common way an
   AI-tailored CV invents experience ("used X" turning into "built X"). Sentences that say
   you haven't used something ("new to", "haven't", "not yet") are skipped, because naming a
   gap honestly is fine. So are a letter's greeting and the employer's own name. In a letter,
   a name that opens a sentence as an ordinary word could ("Swift replies matter") is a warning,
   unless the advert names the tool or the sentence says "I", "my", "we" or "our".
3. Rules: the hard rules in config.toml "claim_rules" (tools you've only tried, wording
   you must never use, and so on).
4. Length of experience, in a letter only: one that says how long one job or stretch lasted
   ("two years at Acme", "the last two years") also gives your whole length of experience.
   It is checked only when your evidence states that plainly ("Years of professional
   experience: 6"). It is never worked out from dates, and a doubtful case passes.

Prints FAIL lines for anything that breaks a rule or has no source, and WARN lines for things
to read again. check_docs.py runs this too, among its other checks.
"""

from __future__ import annotations

import html
import re
import sys
import threading
from decimal import Decimal
from pathlib import Path
from typing import Any, NoReturn

from . import files, roles, ui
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


def __getattr__(name: str) -> Any:
    """A setting read by name from outside, such as verify_claims.EVIDENCE, read from config.toml on first use."""
    if name in SETTINGS_NAMES:
        _load()
        if name in globals():  # unittest.mock deletes a patched name, then asks for it, on its way out
            return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


_LIST = files.reference("tools")  # data/tools.toml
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
# A number, with what marks it as a claim: money before it, or a percentage, multiplier or size after it.
NUMBER = re.compile(
    r"(?<![\w.])(?P<money>[£$€]\s?)?(?P<n>\d[\d,]*(?:\.\d+)?)"
    r"(?P<unit>\s?%|\s?per\s?cent\b|[x×](?!\w)|(?:k|m|bn)(?!\w))?(?!\w)",
    re.I,
)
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


def norm_num(s: str) -> str:
    return s.replace(",", "")


def value(m: re.Match[str]) -> str:
    """A matched number as one form, so "£40k", "40,000" and "40000" are the same number."""
    n = norm_num(m["n"])
    size = SIZE.get((m["unit"] or "").lower())
    if size is None:
        return n
    scaled = Decimal(n) * size
    return str(int(scaled)) if scaled == scaled.to_integral_value() else format(scaled.normalize(), "f")


def numbers_in(s: str) -> set[str]:
    return {value(m) for m in NUMBER.finditer(s)}


def unsupported_numbers(s: str, known: set[str]) -> set[str]:
    """The numbers in a sentence that aren't in `known` and aren't allowed as ordinary prose."""
    out = set()
    for m in NUMBER.finditer(s):
        n = norm_num(m["n"])
        if value(m) in known:
            continue
        if m["money"] or m["unit"]:
            out.add(n + (m["unit"] or "").lower() if m["unit"] and m["unit"].lower() in SIZE else n)  # "40k", "42"
        elif re.search(r"\bby\s+$", s[: m.start()], re.I) and not re.match(MONTH, s[m.end() :], re.I):
            if not re.match(r"^(19|20)\d\d$", n):
                out.add(n)  # "by 12 minutes", but not "by 2024" or "by 12 May"
        elif not ALLOWED_NUMBER.match(n):
            out.add(n)
    return out


def number_problems(s: str, own: set[str], known: set[str], about_you: bool) -> tuple[list[str], list[str]]:
    """Failures and warnings for a sentence's numbers. `own` is what your evidence holds, `known` adds the advert's.

    A number only the advert holds is the employer's. It fails when the sentence is about you, and is a
    warning otherwise. Both quote only the number and the draft's own sentence, never the advert.
    """
    fails = [
        f'number {n} is in none of Evidence.md, the master CV or the advert: "{s[:110]}"'
        for n in unsupported_numbers(s, known)
    ]
    warns = []
    for n in sorted(unsupported_numbers(s, own) - unsupported_numbers(s, known)):
        if about_you:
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


def without_contacts(s: str) -> str:
    """A sentence without its addresses and phone numbers, which claim nothing."""
    tools = ADDRESS_NAMES | {t.lower() for t in TOOLS}
    return BARE.sub(lambda m: m[0] if m[0].partition("/")[0] in tools else " ", REACH.sub(" ", s))


def contact_line(s: str) -> bool:
    """Whether a line only says how to reach you, so its numbers are a postal address or a local phone number."""
    return len(s) < 120 and bool(REACH.search(s)) and not re.search(r"\b[a-z]", LABEL.sub(" ", without_contacts(s)))


_UNITS = [
    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
    "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen",
]  # fmt: skip
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}
YEARS_IN_WORDS = {w: n for n, w in enumerate(_UNITS, 1)} | _TENS
YEARS_IN_WORDS |= {f"{t}-{w}": n + u for t, n in _TENS.items() for u, w in enumerate(_UNITS[:9], 1)}
_COUNT = rf"(?<![\w.,£$€-])(?P<n>\d{{1,2}}|{'|'.join(sorted(YEARS_IN_WORDS, key=len, reverse=True))})"
_ABOUT = r"(?:(?:the|my|these|past|last|about|around|almost|nearly|over|just|more than|at least|full)\s+)*"
_KIND = r"(?:(?:professional|commercial|industry|paid|work|working|total|overall)\s+)*"
# Where your evidence states your whole experience: the template's line, with what comes after its number...
TOTAL_LINE = re.compile(rf"\byears['’]?\s+(?:of\s+)?{_KIND}experience\s*[:|]\s*(?P<rest>[^\n]*)", re.I)
TOTAL_COUNT = re.compile(rf"{_ABOUT}{_COUNT}(?![\w.-]*\d)\+?", re.I)
# ...or "six years of commercial experience" with nothing after it that narrows it to one tool, subject or job.
TOTAL_PHRASE = re.compile(
    rf"{_COUNT}\+?\s+years?['’]?\s+(?:of\s+)?{_KIND}experience\b(?=\s*(?:[.,;)|]|$))", re.I | re.M
)
# Words before such a phrase that make it someone else's experience.
NOT_YOURS = re.compile(
    r"\b(?:mentored|managed|hired|trained|supported|teams?|colleagues?|they|he|she|who|requires?)\b", re.I
)
_I = r"(?-i:\bI\b)(?:['’]ve|\s+have)?"
_SPAN = rf"{_COUNT}\+?\s+years?\b(?!\s+at (?:least|most|a time)\b)"
# How a letter says how long one job or stretch lasted. "I doubled sales in two years" is a result, so "in", "over"
# and "during" count only before "the last" or "the past", or where the job is named with "at". "I kept it up for two
# years" may be a result too, so after "I" a plain "for" counts only with "I've" or "I have".
_LAST = r"\b(?:for|in|over|during)\s+(?=(?:the|my)\s+(?:last|past)\b)"
AT_ONE_JOB = re.compile(
    rf"(?:^|\b(?:for|after|in|over|during|with|my|the)\s|{_I}(?:\s+spent)?\s)\s*{_ABOUT}{_SPAN}"
    r"(?:['’]?\s+(?:of\s+)?experience)?\s+at\b",
    re.I,
)
ONE_STRETCH = (
    re.compile(rf"(?:\bfor\s+|{_LAST}){_ABOUT}{_SPAN}(?:\s+now)?,?\s+(?-i:I\b)", re.I),
    re.compile(rf"(?-i:\bI\b)[^,;:.]{{0,100}}?(?:{_LAST}|\bspent\s+){_ABOUT}{_SPAN}", re.I),
    re.compile(rf"(?-i:\bI)(?:['’]ve|\s+have)\b[^,;:.]{{0,100}}?\bfor\s+{_ABOUT}{_SPAN}", re.I),
)
# Words that make the years something other than time at work: someone else's, a hobby's, a course's or a plan's.
NOT_A_JOB = re.compile(
    r"\b(?:they|he|she|who|founders?|follow(?:ed|ing)?|us(?:e|ed|ing)|read(?:ing)?|play(?:ed|ing)?|liv(?:e|ed|ing)"
    r"|volunteer\w*|stud(?:y|ied|ying)|learn\w*|customer|subscriber|member|college|university|school"
    r"|plan(?:s|ned)?|roadmaps?|budgets?|contracts?|funding)\b",
    re.I,
)
NOT_A_STRETCH = re.compile(rf"{NOT_A_JOB.pattern}|\b(?:you|your|that|which|it|its)\b", re.I)


def years(m: re.Match[str]) -> int:
    """The number of years a match gives, in digits or in words."""
    n = m["n"].lower()
    return int(n) if n.isdigit() else YEARS_IN_WORDS[n]


def total_experience(supported: str) -> int | None:
    """Your whole experience in years, where your evidence states it plainly and in one way. None is "do not judge"."""
    text = re.sub(r"[*_`]", "", supported)
    found: set[int | None] = set()
    for line in TOTAL_LINE.finditer(text):
        m = TOTAL_COUNT.match(line["rest"])
        # "10 in teaching, 1 in web work" and "10 in teaching, new to web work" leave open which years count.
        clear = m and not re.search(rf"{_COUNT}(?!\d)|\bnew\b|\bnone\b", line["rest"][m.end() :], re.I)
        found.add(years(m) if m and clear else None)
    if not found:
        for m in TOTAL_PHRASE.finditer(text):
            before = re.split(r"[.!?\n]", text[: m.start()])[-1]
            if not NOT_YOURS.search(before):
                found.add(years(m))
    return found.pop() if len(found) == 1 else None


def gives_total(letter: str, total: int) -> bool:
    """Whether a letter gives this length of experience anywhere: the number, one rounded to it, or a starting year."""
    if re.search(r"\bdecades?\b|\bsince (?:19|20)\d\d\b", letter, re.I):
        return True
    for m in re.finditer(rf"(?P<about>{_ABOUT}){_COUNT}(?P<plus>\+?)[\s-]+years?\b", letter, re.I):
        under = m["plus"] or re.search(r"over|more than|at least", m["about"], re.I)
        above = re.search(r"almost|nearly", m["about"], re.I)
        if years(m) == total or (under and years(m) == total - 1) or (above and years(m) == total + 1):
            return True
    return False


def one_job_only(sentences: list[str], supported: str) -> list[str]:
    """Failures for a letter that says how long one job or stretch lasted, and never how long you have worked in all."""
    total = total_experience(supported)
    if total is None or gives_total(" ".join(sentences), total):
        return []
    fails = []
    for s in sentences:
        if not FIRST_PERSON.search(s):
            continue
        for pattern in (AT_ONE_JOB, *ONE_STRETCH):
            m = pattern.search(s)
            if not m or years(m) >= total:
                continue
            # The clause it stands in: "and your editor ..." after it is about something else.
            start = max(s.rfind(c, 0, m.start()) for c in ",;:") + 1
            clause = s[start : m.end()] + re.split(r"[,;:]|\s(?:and|but)\s", s[m.end() :])[0]
            if not (NOT_A_JOB if pattern is AT_ONE_JOB else NOT_A_STRETCH).search(clause):
                fails.append(
                    f"says how long one job or stretch lasted, and never the {total} years of experience your evidence "
                    f'gives: say what you did there, and give the {total} years once: "{s[:110]}"'
                )
                break
    return fails


def check_file(
    path: Path, supported: str, advert: str, rules: list[dict[str, Any]], employer: str = ""
) -> tuple[list[str], list[str]]:
    """Failures and warnings for one HTML document's claims."""
    fails: list[str] = []
    warns: list[str] = []
    own_nums = numbers_in(supported)
    known_nums = own_nums | numbers_in(advert)
    cv = "Cover letter" not in path.name  # as check_docs tells them apart; a CV line is about you, "I" left out
    sentences = text_of(path)
    for sentence in sentences:
        s = without_contacts(sentence)
        # 1. numbers
        counted = "" if contact_line(sentence) else s
        num_fails, num_warns = number_problems(counted, own_nums, known_nums, cv or bool(FIRST_PERSON.search(s)))
        fails += num_fails
        warns += num_warns
        # 2. tools
        tool_fails, tool_warns = tool_problems(s, supported, advert, employer, cv)
        fails += tool_fails
        warns += tool_warns
        # 3. rules
        for r in rules:
            if r.get("skip_if_gap") and NEGATED.search(s):
                continue
            if rule_regex(r).search(s) and not (r.get("unless") and re.search(r["unless"], s, re.I)):
                (fails if r.get("level", "fail") == "fail" else warns).append(f'{r["message"]}: "{s[:110]}"')
    # 4. length of experience: read across the whole letter, since the total may be in any sentence
    if not cv:
        fails += one_job_only(sentences, supported)
    return sorted(set(fails)), sorted(set(warns))


def check_folder(folder: Path) -> dict[str, tuple[list[str], list[str]]]:
    """Claim check results for every CV and letter HTML in an application folder."""
    _load()
    supported, advert = sources(folder)
    employer = folder.name.split(",")[0]
    return {
        p.name: check_file(p, supported, advert, _cfg.get("claim_rules", []), employer)
        for p in files.named(folder, NAME, " - *.html")
    }


def check_roles(names: list[str]) -> NoReturn:
    """The claim check alone on each named role's documents, then exit 1 if any claim fails, else 0."""
    from .check_docs import find  # imported here: check_docs imports this module

    bad = False
    for name in names:
        folder = find(name)
        checked = check_folder(folder)
        with ui.result():  # the report is what was asked for: stdout; anything said while checking stays on stderr
            ui.heading(folder.name)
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
