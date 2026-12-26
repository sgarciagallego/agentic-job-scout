"""Add an advert you found yourself: fetch it, hold it to the rules, review it, find its pay and research it.

Usage:
  ./rolecrawl add <link> [<link> ...]   add each advert as a role under Shortlisted
  ./rolecrawl add --draft <link>        add it at To draft, the column for drafting, so the watcher drafts it
  ./rolecrawl add --text FILE <link>    use the advert's text from FILE when the page cannot be read
  ./rolecrawl add --dry-run <link>      fetch it and apply the rules only: nothing sent to Claude or written
  ./rolecrawl add -                     read the links from stdin, one a line

A hand-added advert is always published, even where a run would have left it out: its Index note
says which rule or threshold it would have failed, naming the setting and the entry behind it. `add_advert` does the
work for one advert, for this command and for the watcher (decision 0008).

stdout carries one result line per link, tab-separated: the outcome, then the Index note's path
or the link. Everything else goes to stderr. An advert's link is what the board's card calls
"Advert link" and the role's `advert` property holds: one name for it everywhere you meet it.
"""

from __future__ import annotations

import logging
import re
import sys
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from pathlib import Path

from . import (
    cards,
    changes,
    direct,
    evidence_file,
    files,
    gate,
    job_boards,
    liveness,
    llm,
    names,
    one_advert,
    pace,
    places,
    publish,
    reasons,
    research,
    roles,
    run,
    tracker,
    ui,
)
from .connections import MAX_BODY
from .listings import Job, key
from .log_lines import setup_logging
from .names import Reason
from .one_advert import Outcome, Route
from .pay import pay
from .review import review
from .saved_files import REVIEWS, StateBusyError, load_state, locked, update_state
from .settings_file import Config, config, keeps_settings

log = logging.getLogger(__name__)

# What each link's result line starts with. names.py holds them, beside the card's statuses for the same.
ADDED, TRACKED, WOULD_ADD, FAILED, SKIPPED = names.RESULTS

# Why an advert could not be added, in fixed words that quote nothing, so the watcher can write them in a note too. The
# short form of each is what an alert says after the name of its card.
BACK = f"move the card back into {names.TO_ADD}"
PASTE_IT = f"Paste the advert's text into the card, then move it back into {names.TO_ADD}."
READ_PROBLEMS = {
    Outcome.BAD_ADDRESS: Reason(
        "The link is not a web link. Give one that starts with https:// or http://.",
        f"its link has to start with https:// or http://. Correct it, then {BACK}.",
    ),
    Outcome.NEVER_READ: Reason(
        "The link is to a site rolecrawl never reads, as its terms ban automated reading.",
        f"rolecrawl never reads this site. {PASTE_IT}",
    ),
    Outcome.ROBOTS: Reason(
        "The site's robots.txt turns rolecrawl away, or could not be read, so the page was not read.",
        f"rolecrawl may not read this page. {PASTE_IT}",
    ),
    Outcome.TOO_LONG: Reason(
        "The link is too long, so the page was not read. "
        "Remove its tracking part (what follows the ?), if the page opens without it.",
        f"its link is too long. Take out what follows the ?, if the page still opens, then {BACK}.",
    ),
    Outcome.NOT_PUBLIC: Reason(
        "The link leads to a private or local network address, so it was not read: rolecrawl reads only public ones.",
        f"its link leads to a private network. {PASTE_IT}",
    ),
    Outcome.UNREACHED: Reason(
        "The site could not be reached. Check your internet connection and the link.",
        f"the site could not be reached. Check the link, then {BACK}.",
    ),
    Outcome.NO_ANSWER: Reason(
        "The page gave no answer, or an error. Check the link.",
        f"the page gave no answer, or an error. Check the link, or paste the advert's text, then {BACK}.",
    ),
    Outcome.NO_POSTING: Reason(
        "The page was read, and no advert on it matched the link.",
        f"no advert on the page matched the link. {PASTE_IT}",
    ),
    Outcome.EMPTY_TEXT: Reason(
        "The text given holds no words. Give the advert's text, with its title on the first line.",
        f"the text you gave has no words. Paste the advert's text, with its title first, then {BACK}.",
    ),
}
REVIEW_FAILED = Reason(
    "The AI's review of the advert failed. Try again later.",
    f"the AI's review failed. {BACK[0].upper()}{BACK[1:]} to try again.",
)

EXCLUDED, BELOW_FIT, CLOSED = "excluded by the review", "skills fit under tracker_min_fit", "closed to where you live"


# Text pasted without giving the employer's name is known by its link's host, which adverts from other employers there share.
SAME_TITLE = Reason(
    "The tracker has a role with this company and title already. If this one is another employer's, give that "
    f"employer's name ({names.COMPANY_OPTION}, or the card's title) and add it again.",
    "a role has this company and title already. The card says what to do.",
)
# Text you gave for a link that the tracker has, with other words than its role's advert. One careers page can list
# several adverts. The same one can also read differently, as a page has other words round it than a job board gives.
SAME_LINK = Reason(
    "The tracker has a role with this link already, and the text you gave differs from its advert. If it is another "
    "advert, give that advert's own link and add it again. If it is the same one, the role is there already, and you "
    "can delete the card if you used one.",
    "a role has this link already, with other text. The card says what to do.",
)
# A card with the link of one that was added before, whose role is gone since
ADDED_BEFORE = Reason(
    "An advert with this link was added before, and its role is no longer in the tracker. If a sync tool brought this "
    f"card back, delete it. To add the advert again, {BACK}.",
    f"it was added before. Delete the card, or move it back into {names.TO_ADD} to add it again.",
)
# The same reason, as versions up to 5.15.0 wrote it on a card. The watcher reads it there to know you want the role again.
ADDED_BEFORE_ONCE = ADDED_BEFORE.replace(f"back into {names.TO_ADD}", f"back to {names.TO_ADD}")


@dataclass
class Result:
    """How adding one advert ended.

    `outcome` is ADDED, TRACKED, WOULD_ADD or FAILED. `index` is the role's Index note when it was added
    or was already tracked. `problem` says why it failed, in fixed words that quote nothing. For a tracked role it is
    SAME_LINK, as what you gave differs from its advert, or SAME_TITLE, as it may be another employer's. `read` is how
    reading the advert ended, so a caller can ask for its text. `would_drop` names the rules and thresholds
    a run would have left it out by, and `because` says the same in words. `resting` is for a site that asked to be left
    alone, so waiting helps too.
    """

    outcome: str
    index: Path | None = None
    problem: str = ""
    read: Outcome | None = None
    would_drop: list[str] = field(default_factory=list)
    because: list[str] = field(default_factory=list)
    archived: bool = False
    resting: bool = False


def asked_to_wait() -> str:
    """What to say of an advert whose site is left alone, or "". It can be its job board's, though its page was read."""
    until = pace.rests_until(pace.refused_by())
    return f"site asked rolecrawl to wait until {pace.in_words(until)}." if until else ""


def add_advert(
    cfg: Config,
    url: str,
    text: str = "",
    company: str = "",
    draft: bool = False,
    dry_run: bool = False,
    reviewed: Callable[[], None] = lambda: None,
) -> Result:
    """Fetch one advert, run the stages for it and publish it as a role, whatever a run would have made of it.

    In order: the checks before work; reading the advert; the duplicate check; the gate's rules; with
    `dry_run`, a stop there. Then Claude's review, the run's thresholds, the pay and light research, and,
    under the state lock, the role's notes, the listings seen, the advert's fingerprint, the day's
    verdicts and the board. Raises llm.UnavailableError when Claude is out of reach, with nothing
    remembered, and StateBusyError when the lock stays busy. A stop before work raises SystemExit.
    `reviewed` is called once Claude's review is paid for.
    """
    run.stop_for_flat_notes(cfg)
    if not dry_run:
        evidence_file.stop_for_unfilled_evidence(cfg)
    pace.refused_by()  # what an earlier advert left there
    found = one_advert.advert(url, text, company)
    if found.outcome != Outcome.FOUND or found.job is None:
        if wait := asked_to_wait():
            why = Reason(f"This {wait}", f"its {wait} Paste the advert's text, or wait until then. Then {BACK}.")
            return Result(FAILED, problem=why, read=found.outcome, resting=True)
        return Result(FAILED, problem=READ_PROBLEMS[found.outcome], read=found.outcome)
    j, given = found.job, url.strip()
    j["by_hand"] = True
    if index := already_tracked(cfg, j, given, dry_run):
        return tracked(cfg, index, found, given, company)
    broke = gate_it(j, cfg, found.others)
    if dry_run:
        return Result(WOULD_ADD, read=found.outcome, would_drop=list(j["would_drop"]), because=broke)
    roles.board_can_be_written(cfg)  # reading the advert took a while, and the review is paid for
    load_state("seen.json", [])  # one of these that is damaged stops it here too, before the AI is paid
    load_state("market_pay.json", {})
    if found.route != Route.PASTED:  # as in remember, so that no advert waits for a file that it does not need
        load_state("fingerprints.json", {})
    if found.board:
        job_boards.load_companies()
    review([j], cfg)  # llm.UnavailableError goes up to the caller: nothing is remembered
    reviewed()
    if run.decision(j) not in ("include", "exclude"):
        return Result(FAILED, problem=REVIEW_FAILED, read=found.outcome)
    hold_to_thresholds(j, cfg)
    j["pay_info"] = pay(j, found.others or [j], cfg)
    research_it(j, cfg)
    j["off_board"] = found.board is None  # the address is on no board rolecrawl reads: the note suggests watchlist
    with locked():
        index = publish.publish(j, cfg, names.TO_DRAFT if draft else names.SHORTLISTED, (given,))
        if index is None:  # another process added it since the check above
            return tracked(cfg, publish.tracked_as(cfg, j, (given,)), found, given, company)
        remember(j, given, found)
    because = [*broke, *(why for why in j["would_drop"] if why in (EXCLUDED, BELOW_FIT, CLOSED))]
    return Result(ADDED, index, read=found.outcome, would_drop=list(j["would_drop"]), because=because)


def tracked(cfg: Config, index: Path | None, found: one_advert.Advert, given: str, company: str) -> Result:
    """The result for a role the tracker has already, with where its Index note is and whether it is archived."""
    # A role with this very link comes first: one that only shares its title may be another employer's
    j = found.job or {}
    by_link = with_link(cfg, {given, j["url"]})
    index = by_link or index
    archived = index is not None and roles.archive_dir(cfg) in index.parents
    problem = ""
    if found.route == Route.PASTED:
        if by_link:
            problem = "" if has_advert(by_link, j) else SAME_LINK
        elif not found.board and not company.strip():
            problem = SAME_TITLE
    return Result(TRACKED, index, problem, found.outcome, archived=archived)


def with_link(cfg: Config, links: Collection[str]) -> Path | None:
    """The Index note of the role with one of these links, as its advert's or as the employer's own page, or None."""
    known = ((r.index, (r.get(names.ADVERT.key), liveness.employer_page(r.text))) for r in publish.tracked_roles(cfg))
    return next((index for index, its in known if any(link in links for link in its)), None)


def has_advert(index: Path, j: Job) -> bool:
    """Whether the Ad note of a role holds the advert of this listing, by its words. `index` is the role's Index note.

    Both are compared as a note holds them, so what cleaning a text takes out of it makes no difference.
    """
    ad = index.with_name(f"{roles.AD}.md")
    text = files.note_text(ad) if ad.is_file() else ""
    return cards.same_words(roles.ad_text(text), roles.ad_text(roles.ad_note(j)))


def has_pasted(index: Path, link: str, text: str) -> bool:
    """Whether the Ad note of a role holds the text you pasted into a card with this link. No text is always there."""
    if not text.strip():
        return True
    j = one_advert.advert(link, text).job  # nothing is fetched, as the text is given
    return j is not None and has_advert(index, j)


def added_before(cfg: Config, link: str, role: str, text: str = "") -> Result:
    """The result for a card with a link that was added before, as `role`: that role, with nothing read or asked.

    A sync tool can bring back a card that is done with, and it must not be paid for again. When the role is gone,
    only you can say whether you want it again. With `text` that differs from the role's advert, the result says so.
    """
    archive = roles.archive_dir(cfg)
    by_name = (home / role / f"{roles.INDEX}.md" for home in (Path(cfg["roles_dir"]), archive))
    index = with_link(cfg, {link}) or next((index for index in by_name if index.is_file()), None)
    if index is None:
        return Result(FAILED, problem=ADDED_BEFORE)
    problem = "" if has_pasted(index, link, text) else SAME_LINK
    return Result(TRACKED, index, problem, archived=archive in index.parents)


def already_tracked(cfg: Config, j: Job, given: str, dry_run: bool) -> Path | None:
    """The Index note of the role already tracked for this advert, checked under the lock, or None.

    A dry run reads without the lock, so it writes nothing, not even the lock's own file.
    """
    if dry_run:
        return publish.tracked_as(cfg, j, (given,))
    with locked():
        return publish.tracked_as(cfg, j, (given,))


def gate_it(j: Job, cfg: Config, others: list[Job]) -> list[str]:
    """Hold the listing to the gate's rules, keeping what it breaks in would_drop instead of dropping it.

    would_drop gets the first rule, as a run counts it. What comes back, and what the note says, is every one it breaks.
    An advert that gives no location skips the rules that read the location, as missing information is
    never a reason to drop. A job listed once for each place is judged by its entries among `others`, and the one that
    counts is the one a run would keep: the first that passes with no doubt, else the first that passes. When none does,
    it is the first whose place passes, as another rule says more than a place that is not yours, else the first.
    """
    rules = gate.Rules(cfg)
    j["location_unchecked"] = not j["loc"].strip()
    judged = [
        (
            gate.broken(e, rules, check_location=not j["location_unchecked"]),
            gate.where_doubt(e, rules),
            gate.location_reason(e, rules),
        )
        for e in one_advert.entries_of(j, others) or [j]
    ]
    broke, j["where_doubt"], _ = min(judged, key=lambda e: (3 if e[2] else 2) if e[0] else bool(e[1]))
    gate.requirements(j, rules)  # off_stack and years, whichever rule broke
    gate.score(j, rules)
    j["would_drop"] = [broke[0].rule] if broke else []
    j["left_out_because"] = publish.rules_broken(broke)
    return reasons.said(broke)


def hold_to_thresholds(j: Job, cfg: Config) -> None:
    """Add the run's own reasons for leaving the role out to would_drop: an exclude, then a fit under tracker_min_fit.

    The checks run.sort_verdicts makes, without calling it, as it saves and logs the batch as a run's.
    """
    v = j["verdict"]
    if run.decision(j) == "exclude":
        j["would_drop"].append(EXCLUDED)
        j["left_out_because"].append(f"the AI's review excluded it: {publish.quoted(v.get('reason'))}")
    floor = cfg["tracker_min_fit"]
    if run.FIT_RANK.get(v.get("skills_fit"), 0) < run.FIT_RANK[floor]:
        fit = v.get("skills_fit") if v.get("skills_fit") in run.FIT_RANK else "not rated"
        j["would_drop"].append(BELOW_FIT)
        j["left_out_because"].append(f"its skills fit, {fit}, is under `tracker_min_fit` ({floor})")


def research_it(j: Job, cfg: Config) -> None:
    """Light research for the one role, then what it found about where the employer hires.

    max_research_per_run caps a run, not an add. research.closed_to_home is never called: it would
    replace Claude's reason, which the note shows as the skills reason. The finding goes in would_drop.
    """
    for problem in research.research_jobs([j], cfg | {"max_research_per_run": 1}):
        log.warning("%s", problem)
    found = j.get("research") or {}
    if found.get("open_to_home") == "No":
        country = places.country(cfg)["name"]  # country itself is not named, as no change to it would open the role
        j["would_drop"].append(CLOSED)
        j["left_out_because"].append(
            f"research found it closed to someone living in {country}: "
            f"{publish.quoted(roles.without_links(found.get('hires_from') or ''))}"
        )


def remember(j: Job, given: str, found: one_advert.Advert) -> None:
    """What a run remembers of a role it reviewed: the listings seen, the fingerprint, the verdict and the board.

    Called under the state lock, just after the role's notes are written. Pasted text keeps no
    fingerprint: its words differ from the board's, and would read as an edit.
    """
    seen = {j["url"], given, key(j)}
    update_state("seen.json", lambda now: sorted(set(now) | seen), [])
    if found.route != Route.PASTED:
        fingerprints: dict[str, dict[str, str]] = {}
        changes.remember([j], fingerprints)
        changes.save(fingerprints, {})
    files.make_dir(REVIEWS)
    run.save_verdicts([j])
    if found.board:
        direct.add_boards([found.board])


# ---------- the command ----------


def options() -> tuple[list[str], str, str, bool, bool]:
    """The links, the pasted text, the company, --draft and --dry-run, from the command line."""
    me = files.program()
    ap = ui.parser(
        "Add adverts you found yourself: each is reviewed, priced, researched and added to the tracker.",
        [
            f"{me} add https://jobs.example.com/acme/123",
            f"{me} add {names.DRAFT_OPTION} https://jobs.example.com/acme/123",
            f"{me} add {names.TEXT_OPTION} advert.txt https://jobs.example.com/acme/123",
            f"{me} add - < adverts.txt          # one link a line",
            f"{me} add {names.DRY_RUN} https://jobs.example.com/acme/123",
        ],
    )
    ap.add_argument("urls", nargs="+", metavar=names.LINK, help="an advert's link; - reads links from stdin")
    ap.add_argument(
        names.DRAFT_OPTION,
        action="store_true",
        help=f"draft each role once it is added: it is added at {names.TO_DRAFT}, the column whose cards the watcher drafts",
    )
    ap.add_argument(
        names.TEXT_OPTION, metavar="FILE", help="the advert's text, from FILE or from stdin with -, for one link"
    )
    ap.add_argument(
        names.COMPANY_OPTION, metavar="NAME", help="the company's name, where the page does not give it, for one link"
    )
    ap.add_argument(
        names.DRY_RUN, action="store_true", help="fetch and apply the rules only: nothing is sent to the AI or written"
    )
    args = ap.parse_args()
    if args.urls.count("-") > 1:
        ap.error("give - once: stdin can be read only once")
    if args.text is not None and "-" in args.urls:
        ap.error(f"{names.TEXT_OPTION} describes one advert, so give its link on the command line, not with -")
    urls = addresses(args.urls)
    if not urls:
        ap.error("no links were given: stdin held only blank lines and comments")
    if (args.text is not None or args.company) and len(urls) > 1:
        ap.error(f"{names.TEXT_OPTION} and {names.COMPANY_OPTION} describe one advert: give one link with them")
    text = pasted(args.text) if args.text is not None else ""
    if text is None:
        ap.error(f"{names.TEXT_OPTION} {args.text}: no file there, or it cannot be read")
    elif len(text) > MAX_BODY:
        ap.error(f"{names.TEXT_OPTION} {args.text}: the text is over {MAX_BODY >> 20} MB")
    return urls, text or "", args.company or "", args.draft, args.dry_run


def addresses(given: list[str]) -> list[str]:
    """The links given, with - replaced by stdin's lines, skipping blank lines and lines starting with #."""
    out: list[str] = []
    for u in given:
        if u == "-":
            ui.say_paste("the links, one a line")
        lines = sys.stdin.read().splitlines() if u == "-" else [u]
        out += [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]
    return out


def pasted(source: str) -> str | None:
    """The text from `source` (a file, or - for stdin), read up to just past MAX_BODY, or None if unreadable."""
    if source == "-":
        ui.say_paste("the advert's text, with its title on the first line")
        return sys.stdin.read(MAX_BODY + 1)
    try:
        with Path(source).expanduser().open(encoding="utf-8-sig", errors="replace") as f:
            return f.read(MAX_BODY + 1)
    except OSError:
        return None


def result_line(outcome: str, where: str) -> None:
    """One result on stdout, tab-separated: the outcome, then the Index note's path or the link."""
    colour = {ADDED: ui.GREEN, FAILED: ui.RED, SKIPPED: ui.YELLOW}.get(outcome)
    shown = ui.paint(outcome, colour, stream=sys.stdout) if colour else outcome
    ui.out(f"{shown}\t{where}")


def tell(url: str, r: Result) -> None:
    """What happened to one advert, on stderr: the problem and its fix, or where the role is."""
    if r.outcome == FAILED:
        fix = " Then run this again." if r.read == Outcome.UNREACHED else ""
        if one_advert.text_helps(r.read):
            fix = f" Give its text with {names.TEXT_OPTION} FILE."
        if r.resting:
            fix = f" To go ahead now, give the advert's text with {names.TEXT_OPTION} FILE, or run this again then."
        log.error("%s: %s%s", url, r.problem, fix)
    elif r.outcome == TRACKED and r.index:
        restore = (
            f" It is archived: {files.program()} restore {files.argument(r.index.parent.name)} brings it back."
            if r.archived
            else ""
        )
        log.info("%s is already tracked, in %s.%s Nothing was written.", url, ui.short(r.index.parent), restore)
        if r.problem:
            log.warning("%s", r.problem)
    if r.would_drop and r.outcome in (ADDED, WOULD_ADD):
        where = "Its Index note says so too." if r.outcome == ADDED else "Nothing was written."
        log.warning("a run would have left %s out: %s. %s", url, "; ".join(r.because), where)
    elif r.outcome == WOULD_ADD:
        log.info("%s would be added. Without %s, the AI reviews and researches it.", url, names.DRY_RUN)


def board_hint(cfg: Config) -> None:
    """On stderr, while your board has no To add column: how to add one, so adverts can be added from the board too."""
    base = tracker.base_path(cfg)
    try:
        text = base.read_text(encoding="utf-8") if base.is_file() else None
    except (OSError, ValueError):
        return
    if text is not None and not re.search(rf'^\s*- "?{names.TO_ADD}"?$', text, re.M):
        log.info(
            "Your board has no %s column yet. %s tracker adds it, so you can add adverts from the board too.",
            names.TO_ADD,
            files.program(),
        )


@keeps_settings
def main() -> None:
    urls, text, company, draft, dry_run = options()
    setup_logging()
    cfg = config()
    roles.stop_without_vault(cfg, preview=dry_run)
    board_hint(cfg)
    run.stop_for_flat_notes(cfg)  # a stop before any address is tried, so stdout stays empty
    if not dry_run:
        evidence_file.stop_for_unfilled_evidence(cfg)
        llm.stop_if_signed_out(cfg, "review")
    failed = 0
    for n, url in enumerate(urls):
        try:
            r = add_advert(cfg, url, text, company, draft, dry_run)
        except llm.UnavailableError as e:
            result_line(FAILED, url)
            for rest in urls[n + 1 :]:
                result_line(SKIPPED, rest)
            sys.exit(
                f"Stopped: {str(e).rstrip('.')}. Nothing was remembered for {url}, and {len(urls) - n - 1} more "
                f"{'link was' if len(urls) - n - 1 == 1 else 'links were'} skipped. Run the command again once the AI can be reached."
            )
        except roles.VaultAwayError as e:
            raise roles.VaultAwayStop(e, f"nothing was added for {url} or any link after it") from e
        except StateBusyError as e:
            log.error("%s: %s", url, e)
            r = Result(FAILED)
        if r.outcome != FAILED or r.problem:
            tell(url, r)
        failed += r.outcome == FAILED
        result_line(r.outcome, str(r.index) if r.index and r.outcome in (ADDED, TRACKED) else url)
    if failed:
        sys.exit(f"{failed} of {len(urls)} adverts could not be added. The messages above say why.")
