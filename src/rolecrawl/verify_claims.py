"""Check a CV or cover letter's claims against Profile/Evidence.md.

  ./rolecrawl check --claims "Acme"    any unique part of a role's folder name in documents_dir

Four checks, all on the HTML (what you'll render), sentence by sentence:

1. Numbers: every number in the draft (5,475 redirects, a 30% drop, 3x faster, £40k...) must
   appear in Evidence.md or the master CV. A number that makes a claim is always checked,
   however small: one with a % or "per cent", a multiplier ("3x"), money ("£50"), a size
   ("40k", "2m", "1bn", which match 40,000 and so on), or one after "by" ("cut it by 12
   minutes"). Plain counts of one or two digits ("3 years", "2 teams"), years, dates, phone
   numbers and WCAG versions (which check 3 reads) are allowed. Numbers written as words ("seven sites") aren't
   checked. A number only the role's Ad note holds is the employer's, never yours: it fails
   on the CV and in a letter's sentence that says "I", "me" or "my", and is a warning in any
   other sentence of a letter ("your 300 staff").
2. Tools: every technology the draft names must be in Evidence.md or the master CV, outside
   the "Known gaps" section. Naming a tool you've only heard of is the most common way an
   AI-tailored CV invents experience ("used X" turning into "built X"). Sentences that say
   you haven't used something ("new to", "haven't", "not yet") are skipped, because naming a
   gap honestly is fine.
3. Accessibility standard: a WCAG version or level ("WCAG 2.2 AA") claimed as yours must be
   in Evidence.md or the master CV, or be covered by one that is: 2.2 covers 2.1, and AA
   covers A. It fails on the CV, and in a letter's sentence that says "I", "me" or "my" and
   names nobody else. A sentence in doubt is a warning.
4. Rules: the hard rules in config.toml "claim_rules" (tools you've only tried, wording
   you must never use, and so on).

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


TOOLS: list[str] = files.reference("tools")["tools"]  # data/tools.toml
NEGATED = re.compile(
    r"haven't|have not|hasn't|not yet|new to|never|no experience|don't have|didn't|learning|"
    r"would be new|gap|unfamiliar|not used|isn't something",
    re.I,
)
# Years, WCAG 2.x, and plain counts of one or two digits ("3 years", "2 teams"), which are ordinary prose.
ALLOWED_NUMBER = re.compile(r"^(19|20)\d\d$|^2\.[0-2]$|^[0-9]{1,2}$")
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


# WCAG with the versions and levels beside it, in either order: "WCAG 2.2 AA", "wcag AA 2.2", "level AA of WCAG 2.2".
# A whole number counts only straight after the name, and "WCAG 1.4.3" is a success criterion, not a version.
WCAG = re.compile(
    r"(?P<head>(?:\b(?:version\s+\d(?:\.\d)?|level\s+A{1,3}|A{2,3})\s+(?:of|in|under)\s+(?:the\s+)?){0,2})"
    r"\b(?:WCAG|Web Content Accessibility Guidelines(?:\s*\(WCAG\))?)"
    r"(?P<tail>(?:[\s-]*(?:version\s*|v\.?\s*)?\d(?!\.?\d))?"
    r"(?:[\s,/()-]*(?:(?:and|or|to|at)\s+)?(?:version\s*|v\.?\s*)?"
    r"(?:\d\.\d(?!\.?\d)|level\s+A{1,3}\b|A{2,3}\b|(?-i:A)\b))*)",
    re.I,
)
WCAG_LEVEL = re.compile(r"\blevel\s+(A{1,3})\b|\b(A{2,3})\b", re.I)
# Said outright: you have not worked to the standard named next, or it would be new to you.
NOT_DONE = re.compile(
    r"(?:\b(?:not|never|yet to|no (?:experience|knowledge)|learning|unfamiliar with|(?<!not )new to)|n[’']t)"
    r"(?:\s+(?:yet|been|work|worked|test|tested|audit|audited|use|used|meet|met|reach|reached|to|against|with|of|in|the))*\s+$",
    re.I,
)
NO_EXPERIENCE = re.compile(r"\s*(?:experience|knowledge)\b", re.I)  # after "no WCAG 2.2 AA"
NEW_TO_ME = re.compile(r"\s*(?:is|are|would be)\s+(?:still\s+)?new to me\b", re.I)
NO = re.compile(r"(?:\b(?:not|never|no|without)|n[’']t)\b(?!\s+(?:only|just)\b)", re.I)
CLAUSE = re.compile(r"[,;:()—]|\b(?:and|but|so)\b", re.I)
# Words for the employer, and words that may mean them or a team you were in.
EMPLOYER = re.compile(r"\b(?:you|your|yours|advert)\b", re.I)
OTHERS = re.compile(r"\b(?:they|their|(?:the|this) (?:team|company|role|job))\b", re.I)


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
            out += [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", line) if s.strip()]
    return out


def sources(folder: Path) -> tuple[str, str]:
    """What claims may rest on (Evidence.md outside Known gaps, the master CV and your own words), and the advert."""
    _load()
    ev = read_evidence(EVIDENCE)
    supported = ev.split("## Known gaps")[0]
    master = " ".join(text_of(MASTER)) if MASTER and MASTER.is_file() else ""
    # Your own words in config.toml count as evidence too: an interest or value may name a tool or a number.
    own = [_cfg.get("elevator_pitch", ""), *_cfg.get("personal_values", []), *_cfg.get("personal_interests", [])]
    master += "\n" + "\n".join([*own, _cfg.get("right_to_work", "")])
    # The advert is the role's Ad note in the vault; older application folders kept their own copy.
    candidates = [_cfg["roles_dir"] / folder.name / f"{roles.AD}.md", folder / "Job advert.md"]
    advert = next((p.read_text(encoding="utf-8") for p in candidates if p.exists()), "")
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


def wcag_named(s: str) -> list[tuple[re.Match[str], list[str], str]]:
    """Each mention of WCAG in a sentence, with the versions and the highest level it names ("" for none).

    A level that stands apart from the name ("WCAG 2.2 checks, to level AA") goes with the mention before it.
    """
    out = []
    mentions = list(WCAG.finditer(s))
    for i, m in enumerate(mentions):
        beside = f"{m['head']} {m['tail']}"
        levels = re.findall(r"(?<![A-Z])A{1,3}\b", beside.upper())
        if not levels:
            end = mentions[i + 1].start() if i + 1 < len(mentions) else len(s)
            levels = [(a or b).upper() for a, b in WCAG_LEVEL.findall(s[m.start() if i else 0 : end])]
        out.append((m, re.findall(r"\d(?:\.\d)?", beside), max(levels, key=len, default="")))
    return out


def wcag_missing(versions: list[str], level: str, supported: str) -> tuple[str, bool]:
    """What a mention names that the evidence does not cover, or "", and whether the evidence names no such thing.

    Content that conforms to WCAG 2.2 also conforms to 2.1 and 2.0, and a page at AA satisfies level A
    (https://www.w3.org/TR/WCAG22/), so a higher version or level covers a lower one. The second value is
    False when the evidence has the version and the level, but never says they go together.
    """
    lines = re.split(r"\n|(?<=[.!?])\s+", supported)
    held = [(max(map(float, v), default=0.0), len(lv)) for line in lines for _, v, lv in wcag_named(line)]
    version = max(map(float, versions), default=0.0)
    if (not versions and not level) or any(v >= version and lv >= len(level) for v, lv in held):
        return "", False
    top = max((v for v, _ in held), default=0.0)
    top_level = max([lv for _, lv in held] + [len(a or b) for a, b in WCAG_LEVEL.findall(supported)], default=0)
    above = [v for v in versions if float(v) > top]
    parts = [" and ".join(above)] if above else []
    if len(level) > top_level:
        parts.append(level)
    if parts:
        return f"WCAG {' '.join(parts)}", True
    return " ".join(["WCAG", " and ".join(versions), level]), False


def wcag_problems(s: str, supported: str, cv: bool, employer: str) -> tuple[list[str], list[str]]:
    """Failures and warnings for the WCAG versions and levels a sentence names that the evidence does not cover.

    Saying outright that you have not worked to it is no claim, nor is a sentence that names the employer
    and never says "I", "me" or "my". A CV line fails, and so does a sentence that says "I", "me" or "my" and
    names nobody else, as an unsupported number or tool does. Anything in doubt is a warning: a sentence
    with nobody in it or with somebody else too, and a "not" in the same clause that is not that plain.
    """
    fails: list[str] = []
    warns: list[str] = []
    theirs = bool(EMPLOYER.search(s)) or bool(employer and re.search(rf"(?<!\w){re.escape(employer)}(?!\w)", s, re.I))
    mine = cv or bool(FIRST_PERSON.search(s))
    for m, versions, level in wcag_named(s):
        missing, sure = wcag_missing(versions, level, supported)
        before, after = s[: m.start()], s[m.end() :]
        said_no = NOT_DONE.search(before) or NEW_TO_ME.match(after)
        said_no = said_no or (re.search(r"\bno\s+$", before, re.I) and NO_EXPERIENCE.match(after))
        # "The pages did not meet it until I rebuilt them" claims it after all, and so may a "not" on the CV
        plain_no = said_no and not cv and not re.search(r"\bI\b|\b(?:my|until)\b", after)
        if not missing or plain_no or (theirs and not mine):
            continue
        clause = f"{CLAUSE.split(before)[-1]} {CLAUSE.split(after)[0]}"
        plain = cv or (mine and not theirs and not OTHERS.search(s))
        if sure and plain and not said_no and not NO.search(clause):
            fails.append(
                f"{missing} is in neither Evidence.md nor the master CV: "
                f'remove it, or name only the standard your evidence does: "{s[:110]}"'
            )
        else:
            warns.append(
                f"{missing} is in neither Evidence.md nor the master CV: "
                f'reread that this sentence claims no more than your evidence: "{s[:110]}"'
            )
    return fails, warns


def tool_re(name: str) -> re.Pattern[str]:
    # Case-sensitive: tool names have fixed capitals, and "remix" or "express" in prose aren't tools.
    return re.compile(
        r"(?<![\w.-])"
        + re.escape(name)
        + r"(?![\w-])"
        + ("" if name != "Go" else r"(?!\s+(?:live|deep|to|through|beyond))")
    )


def check_file(
    path: Path, supported: str, advert: str, rules: list[dict[str, Any]], employer: str = ""
) -> tuple[list[str], list[str]]:
    """Failures and warnings for one HTML document's claims."""
    fails: list[str] = []
    warns: list[str] = []
    own_nums = numbers_in(supported)
    known_nums = own_nums | numbers_in(advert)
    cv = "Cover letter" not in path.name  # as check_docs tells them apart; a CV line is about you, "I" left out
    for s in text_of(path):
        # A phone number is a plus, a country code and at least 6 more digits or separators: "+44 7700 900123",
        # never "+35%". Anything looser lets a sentence with a figure skip every check.
        if re.search(r"\+\d{1,3}[\s\d()-]{6,}|@|https?://|www\.|\.com\b", s) and len(s) < 120:
            continue  # contact lines
        # 1. numbers
        num_fails, num_warns = number_problems(s, own_nums, known_nums, cv or bool(FIRST_PERSON.search(s)))
        fails += num_fails
        warns += num_warns
        # 2. tools
        if not NEGATED.search(s):
            for tool in TOOLS:
                if tool.lower() == employer.lower():
                    continue  # the employer's own name in its own application
                if tool_re(tool).search(s) and not tool_re(tool).search(supported):
                    in_ad = bool(tool_re(tool).search(advert))
                    fails.append(
                        f'names {tool}, which your evidence never mentions{" (it is in the advert)" if in_ad else ""}: "{s[:110]}"'
                    )
        # 3. the accessibility standard
        wcag_fails, wcag_warns = wcag_problems(s, supported, cv, employer)
        fails += wcag_fails
        warns += wcag_warns
        # 4. rules
        for r in rules:
            if r.get("skip_if_gap") and NEGATED.search(s):
                continue
            if rule_regex(r).search(s) and not (r.get("unless") and re.search(r["unless"], s, re.I)):
                (fails if r.get("level", "fail") == "fail" else warns).append(f'{r["message"]}: "{s[:110]}"')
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
