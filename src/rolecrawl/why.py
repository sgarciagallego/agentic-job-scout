#!/usr/bin/env python3
"""What became of an advert: on your board, left out by a rule or by the AI, not read yet, or never seen.

`why` looks where each step leaves its word: the tracker and its archive, the bin, the AI's verdicts, and the adverts
of the last days with what your rules dropped. It says what is on record, with its day, and names a cause only where the
record proves it. It reads files on this computer alone, and writes nothing.

Strangers wrote the adverts, and the AI its reasons, so every line is shown through `say` or `point`, which take the
characters out that could act on a terminal or turn a line round, and a link or a name in a command to type goes through `typed` or files.argument.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections import Counter
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import date
from functools import cache, lru_cache
from pathlib import Path
from typing import Any
from urllib import parse

from . import (
    binned,
    changes,
    files,
    gate,
    index_note,
    job_boards,
    listings,
    liveness,
    names,
    one_advert,
    publish,
    reasons,
    roles,
    saved_files,
    settings_file,
    sites,
    status,
    ui,
    yaml_text,
)
from .listings import Job, key
from .run import FIT_RANK, watchlist_boards
from .saved_files import LISTINGS, REVIEWS
from .settings import SETTINGS
from .settings_file import Config

WHOLE = 5  # adverts told of in full; with more, each gets one line
LISTED = 25  # those lines at a terminal: a longer list is not read. A pipe gets them all, to search
SHOWN = 3  # titles named of the adverts that have none of yours
UNKNOWN = "?"  # for the setting behind a rule that a file from an older version names alone
BY_LINK, BY_COMPANY, BY_WORDS = 3, 2, 1  # how well an advert fits what you asked about
ON_BOARD = "It is in neither your tracker nor its archive now"


@dataclass
class Fate:
    """What became of one advert, or of one card."""

    day: str  # when, as YYYY-MM-DD, so the newest comes first
    name: str
    where: str  # what its headline says of it
    said: list[str] = field(default_factory=list)
    broken: list[gate.Broken] = field(default_factory=list)  # the rules that are said to have left it out
    lead: str = ""  # what comes before `others`
    others: list[gate.Broken] = field(default_factory=list)  # those it breaks by your settings now
    after: list[str] = field(default_factory=list)  # what you can do
    short: str = ""  # the same in a few words, for a list
    job: str = ""  # its company and title, without the place

    @property
    def untitled(self) -> bool:
        """Whether it was left out as its title has none of yours, as hundreds are."""
        return [b.setting for b in self.broken] == ["job_titles"]


@dataclass
class Saved:
    """What the files of one day say of one advert."""

    day: str
    job: Job
    verdict: dict[str, Any] | None = None  # the AI's
    drop: dict[str, Any] | None = None  # its line in the discards file


class Asked:
    """What you asked about: an advert's link, or words of a company's name and a job's title."""

    def __init__(self, text: str) -> None:
        self.text = " ".join(text.split())
        bare = re.fullmatch(r"[\w-]+(\.[\w-]+)+/\S*", self.text)
        self.link = f"https://{self.text}" if bare else self.text if sites.is_web(self.text) else ""

    def fits(self, company: str, title: str = "", links: tuple[str, ...] = ()) -> int:
        """How well an advert fits: BY_LINK, BY_COMPANY or BY_WORDS of its company and title, or 0 for not at all.

        Its link can fit in part (same_page), which counts as BY_COMPANY.
        """
        if self.link:
            return max((same_page(self.link, link) for link in links if link), default=0)
        return in_words(self.text, company, title)

    def fits_job(self, j: Job) -> int:
        """How well a saved advert fits, by the name of its company as collected and as the AI's review gives it."""
        companies = {j.get("co") or "", *([publish.company_of(j)] if j.get("verdict") else [])}
        return max(self.fits(co, j.get("title") or "", links_of(j)) for co in companies)


# Each day's files name most of the adverts of the day before again, up to 85,000 of them, so what is worked out of a
# name or a link is kept.
@cache
def in_words(asked: str, company: str, title: str) -> int:
    """BY_COMPANY when a company's name starts with what you asked about, BY_WORDS when it and the title have it, or 0."""
    if squashed(company).startswith(squashed(asked)) or starts_a_word(asked, company):
        return BY_COMPANY
    apart = re.sub(r"(?<=[^\W\d])(?=\d)", " ", company)  # "trading212" has the words of "Trading 212"
    fits = all(starts_a_word(w, f"{company} {apart} {title}") for w in asked.replace(",", " ").split())
    return BY_WORDS if fits else 0


@cache
def address(link: str) -> tuple[str, str]:
    """A link's page and its query, without what only says where you came from. The query can be what names the job."""
    try:
        query = [(k, v) for k, v in parse.parse_qsl(parse.urlsplit(link.strip()).query) if not k.startswith("utm_")]
        page = one_advert.normalised(link).partition("?")[0]
    except ValueError:  # no address at all, such as http://[
        return link, ""
    return page.partition("://")[2], parse.urlencode(sorted(query))


@cache
def same_page(one: str, other: str) -> int:
    """BY_LINK for the same address, BY_COMPANY for one that seems to name the same job, or 0.

    It seems to when it has the same job number, or when only one of the two has a query.
    """
    (page, query), (other_page, other_query) = address(one), address(other)
    if (page, query) == (other_page, other_query):
        return BY_LINK
    try:
        ids, other_ids = one_advert.posting_ids(one), one_advert.posting_ids(other)
    except ValueError:
        return 0
    if ids and other_ids:
        return BY_COMPANY * (ids <= other_ids or other_ids <= ids)
    return BY_COMPANY * (page == other_page and not (query and other_query))


# Letters that do not come apart into a plain one and its mark, as é does into e and an accent
PLAIN = str.maketrans({"ø": "o", "ł": "l", "đ": "d", "æ": "ae", "œ": "oe"})


@lru_cache(4096)
def plain(text: str) -> str:
    """Text without capitals and accents, as a job board writes a name in its address."""
    if text.isascii():
        return text.lower()
    apart = unicodedata.normalize("NFKD", text.casefold().translate(PLAIN))
    return "".join(c for c in apart if not unicodedata.combining(c))


def squashed(text: str) -> str:
    """A name without its spaces, marks, accents and capitals, as "Trading 212" can be "trading212" on its job board."""
    return re.sub(r"[\W_]+", "", plain(text))


def starts_a_word(word: str, text: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(plain(word))}", plain(text)))


def cut(text: str, most: int) -> str:
    """Text cut at `most` characters, with a sign that it was."""
    return text if len(text) <= most else f"{text[: most - 1].rstrip()}…"


def typed(link: str) -> str:
    """An advert's link as an argument of a command. A stranger wrote it, so nothing in it can run in a shell."""
    safe = re.sub(r"[^\w./:?&=%+,;@~#()*\[\]-]", lambda found: parse.quote(found[0]), link)
    return safe if re.fullmatch(r"[\w./:%+@=-]+", safe) else f'"{safe}"'  # a comma parts arguments in PowerShell


def day_words(day: str) -> str:
    """'today', 'yesterday' or 'on 22 December', and the year when it is another."""
    with suppress(ValueError):
        at = date.fromisoformat(day)
        if near := {0: "today", 1: "yesterday"}.get((date.today() - at).days):
            return near
        return f"on {at.day} {at:%B}" + (f" {at.year}" if at.year != date.today().year else "")
    return "on an earlier day"


# ---------- where each step leaves its word ----------


@dataclass
class Tracked:
    """A role in the tracker or its archive, or a card you added, with what an advert of it has."""

    fate: Fate
    links: tuple[str, ...]
    names: set[tuple[str, str]]  # its company and title, each as job_name has them
    n: int = 0  # how well it fits what you asked about

    def has(self, j: Job) -> bool:
        """Whether an advert is this role's, by a link or by its company and title, as a run knows it."""
        its = {address(link) for link in self.links if link}
        return bool({address(link) for link in links_of(j)} & its) or bool(self.names & names_of(j))


def job_name(company: str, title: str) -> tuple[str, str]:
    """A company and a title as two sources can both write them."""
    return squashed(company), key({"co": "", "title": title}).rpartition("|")[2]


def names_of(j: Job) -> set[tuple[str, str]]:
    """An advert's company, as its job board and as the AI's review has it, with its title."""
    companies = {j.get("co") or "", publish.company_of(j) if j.get("verdict") else ""}
    return {job_name(co, j.get("title") or "") for co in companies if co}


def links_of(j: Job) -> tuple[str, ...]:
    """An advert's link, the job feed's it was found by, and the employer's own page."""
    return tuple(filter(None, (j["url"], j.get("via_url"), j.get("employer_page"))))


def in_tracker(cfg: Config, asked: Asked) -> Iterator[Tracked]:
    """The roles in the tracker and its archive, then the cards you added that are no role yet.

    A note that cannot be read has the name of its folder. One only in the cloud is not read, as that may download it.
    """
    archive = roles.archive_dir(cfg)
    for index in roles.index_notes(cfg, archived=True):
        text = None if files.in_cloud(index) else readable(index)
        if text is None:
            yield unread(index, roles.name_of(index), asked, "in your archive" if archive in index.parents else "")
            continue
        role = index_note.Role(index, archive in index.parents, text)
        links = (role.get(names.ADVERT.key), liveness.employer_page(text), liveness.found_on(text))
        company, title = role.get("company") or role.name, role.get("role")
        fits = asked.fits(company, title, links)
        yield Tracked(role_fate(role), links, {job_name(company, title)}, fits)
    cloud: list[Path] = []
    slips: list[Path] = []
    cards = roles.stubs(cfg, cloud, slips)
    for card in [*cards, *slips]:
        text = readable(card) or ""
        advert = yaml_text.frontmatter(text, names.ADVERT.key)
        yield Tracked(card_fate(card, text), (advert,), set(), asked.fits(card.stem, links=(advert,)))
    for card in cloud:
        yield unread(card, card.stem, asked)


def readable(note: Path) -> str | None:
    """A note's text, or None when it cannot be read."""
    with suppress(OSError, ValueError):
        return note.read_text(encoding="utf-8")
    return None


def unread(note: Path, name: str, asked: Asked, where: str = "") -> Tracked:
    """A role or a card whose note is not read, by its name."""
    company, _, title = name.partition(", ")
    said = f"Its note is only in the cloud or cannot be read, so no more is known: {ui.short(note)}."
    known = {job_name(company, title), job_name(company, title.rpartition(" - ")[0])}
    fate = Fate(saved_files.today(), name, where or "in your tracker", [said])
    return Tracked(fate, (), known, asked.fits(company, title))


def role_fate(role: index_note.Role) -> Fate:
    """What to say of a role in the tracker."""
    me, day, note = files.program(), role.get("found"), f"Its note: {ui.short(role.index)}."
    if role.archived:
        said = ["You passed on it" + (f": {role.dealbreaker.rstrip('.')}." if role.dealbreaker else ".")]
        back = f"To bring it back: {me} restore {files.argument(role.name)}"
        return Fate(day, role.name, "in your archive", [*said, note], after=[back])
    at = names.current(role.get("status"))
    where = f"on your board, at {at}" if at in names.STATUSES else "in your tracker, on no column"
    said = [] if at in names.STATUSES else [off_the_board(at)]
    rated = [
        f"{what} {role.get(prop)}" for what, prop in (("skills", "skills"), ("values", "values")) if role.get(prop)
    ]
    said.append(f"Added {day_words(day)}" + (f", rated {reasons.both(rated)}" if rated else "") + f". {note}")
    return Fate(day, role.name, where, said)


def card_fate(card: Path, text: str) -> Fate:
    """What to say of a card you added that is no role yet."""
    at, failed = yaml_text.frontmatter(text, "status"), yaml_text.frontmatter(text, names.WHY_FAILED.key)
    where = f"a card of yours, at {at}" if at in roles.STUB_STATUSES else "a card of yours, on no column"
    said = [] if at in roles.STUB_STATUSES else [off_the_board(at)]
    if at == names.ADD_FAILED and failed:
        said.append(f"It could not be added: {failed.rstrip('.')}.")
    return Fate(saved_files.today(), card.stem, where, [*said, f"Its card: {ui.short(card)}."])


def off_the_board(at: str) -> str:
    """Why a card with this status is on no column."""
    why = status.no_column_why(at)
    return f"The board does not show it: {why}{'' if why.endswith('?') else '.'}"


def in_bin(cfg: Config, asked: Asked) -> Iterator[tuple[int, Fate]]:
    """What rolecrawl took away and has not deleted yet. It is known by the role's name alone, so a link never fits."""
    with suppress(OSError):
        for home in sorted(binned.folder(cfg).iterdir()):
            company, _, title = home.name.partition(", ")
            if home.is_dir() and (n := asked.fits(company, title)):
                items = sorted((i for i in home.iterdir() if i.is_dir()), reverse=True)
                said = [f"{i.name[18:] or 'Files'}, put there {day_words(i.name[:10])}." for i in items]
                until = f"{binned.ABOUT} in each folder says why, and when it goes: {ui.short(home)}."
                if items:
                    yield n, Fate(items[0].name[:10], home.name, "in the bin", [*said, until])


def of_day(folder: Path, ending: str) -> dict[str, Path]:
    """The files of a kind by their day, the newest first."""
    found = {f.name[:10]: f for f in folder.glob(f"*{ending}") if f.name[:4].isdigit()}
    return dict(sorted(found.items(), reverse=True))


def read_list(path: Path | None) -> list[dict[str, Any]]:
    """The adverts in a file, or none when it is damaged or gone: a run that starts now can delete it."""
    with suppress(OSError, ValueError):
        found = json.loads(path.read_text(encoding="utf-8")) if path else []
        return [j for j in found if isinstance(j, dict) and j.get("url")] if isinstance(found, list) else []
    return []


def read_drops(path: Path | None) -> list[dict[str, Any]]:
    """What your rules dropped on one day."""
    found = []
    with suppress(OSError, ValueError):
        for line in path.read_text(encoding="utf-8").splitlines() if path else []:
            found.append(json.loads(line))
    return [d for d in found if isinstance(d, dict) and d.get("url") and d.get("rule")]


def which(j: Job) -> tuple[str, str, str]:
    """What tells one listing from another: one job for two places can have one address."""
    return j["url"], j.get("title") or "", (j.get("loc") or "")[: gate.LOC_SHOWN]


class Days:
    """The adverts of the last days, what your rules dropped of them, and the AI's verdicts."""

    def __init__(self) -> None:
        self.listings, self.discards = of_day(LISTINGS, "_listings.json"), of_day(LISTINGS, "_discards.jsonl")
        self.reviews = of_day(REVIEWS, "_reviewed.json")
        self._read: tuple[str, list[Job]] = ("", [])

    def adverts(self, day: str) -> list[Job]:
        """The adverts collected on a day. One day is held at a time, as each can be 350 MB."""
        if self._read[0] != day:
            self._read = ("", [])  # before the next is read, so that two are never held
            self._read = (day, read_list(self.listings.get(day)))
        return self._read[1]

    def advert(self, day: str, j: Job) -> Job | None:
        """An advert as it was collected on a day, with its text, or None when it is not saved."""
        return next((a for a in self.adverts(day) if which(a) == which(j)), None)

    def newest(self) -> str:
        """The last day whose adverts can be read, or ""."""
        return next((day for day in self.listings if self.adverts(day)), "")

    def kept(self, day: str, j: Job) -> Job | None:
        """The advert that a run took in place of this one, which it left out as listed twice."""
        dropped = Counter(which(d) for d in read_drops(self.discards.get(day)))
        for a in self.adverts(day):
            if key(a) != key(j):
                continue
            if not dropped[which(a)]:
                return a
            dropped[which(a)] -= 1  # several searches can return the same advert, and a run drops all of them but one
        return None

    def that_fit(self, asked: Asked) -> list[tuple[int, Saved]]:
        """Each advert that the AI judged, that your rules dropped or that was collected, by the last word on it."""
        found: dict[tuple[str, str, str], tuple[int, Saved]] = {}

        def take(day: str, j: Job, **what: Any) -> None:
            earlier = found.get(which(j))
            if (n := asked.fits_job(j)) and (not earlier or day > earlier[1].day):
                found[which(j)] = (n, Saved(day, j, **what))

        for day, path in self.reviews.items():
            for j in read_list(path):
                take(day, j, verdict=j.get("verdict") or {})
        judged = {link for _, s in found.values() for link in links_of(s.job)}
        for day, path in self.discards.items():
            for line in filter(asked.fits_job, read_drops(path)):
                if which(line) in found and found[which(line)][1].day > day:
                    continue  # a later day has a word on it, and to look up the listing kept reads a whole day's file
                if not (kept := self.itself(day, line)):
                    take(day, line, drop=line)
                elif kept["url"] not in judged:
                    take(day, kept)
        for day in self.listings:
            for j in self.adverts(day):
                if j["url"] not in judged:
                    take(day, j)
            if found:  # an older day is worth its half a second only when no later one has a word on it
                break
        return list(found.values())

    def itself(self, day: str, line: dict[str, Any]) -> Job | None:
        """The advert that was kept, when one left out as listed twice is the same one, for another place or search."""
        kept = self.kept(day, line) if line["rule"] == gate.LISTED_TWICE else None
        return kept if kept and address(kept["url"]) == address(line["url"]) else None


# ---------- what to say of an advert ----------


class Teller:
    """Says what became of an advert that is no role of yours."""

    def __init__(self, cfg: Config, days: Days) -> None:
        self.cfg, self.days, self.rules = cfg, days, gate.Rules(cfg)
        self.config = ui.short(settings_file.config_path())
        self.seen = set(saved_files.load_state("seen.json", []))
        self.prints = changes.load()

    def fate(self, s: Saved) -> Fate:
        """What to say of one advert."""
        j = s.job
        name = f"{publish.company_of(j) if s.verdict else j.get('co')}, {j.get('title')}"
        f = Fate(s.day, name + place_of(j), "not on your board", job=name)
        if s.verdict is not None:
            self.judged(f, s, s.verdict)
        elif s.drop is None:
            self.not_judged(f, s)
        elif s.drop["rule"] == gate.LISTED_TWICE:
            kept = self.days.kept(s.day, j)
            other = f": {kept['url']}" if kept else " of its company and title"
            f.said = [f"The same job was listed twice {day_words(s.day)}, and the run took the other{other}."]
            f.short = "listed twice, and the run took the other"
            return f
        else:
            self.dropped(f, s, s.drop)
        if sites.is_web(j["url"]) and not sites.never_read(j["url"]):
            f.after.append(f"To add this one alone: {files.program()} add {typed(j['url'])}")
        return f

    def passed_over(self, s: Saved) -> str:
        """Why a run passes over an advert that your rules let through, or "". It takes one whose text has changed."""
        if self.edited(s):
            return ""
        if set(links_of(s.job)) & self.seen:
            return "The AI has read it before, so a run passes over it until its text changes."
        if key(s.job) in self.seen:
            return "The AI has read an advert of this company and title before, so a run passes over it."
        return ""

    def next_step(self, s: Saved) -> str:
        """What a run does with an advert that your rules let through and that the AI is still to read."""
        can = "The next run can take it, if the job is still listed."
        if s.day >= (newest := self.days.newest()):
            return can
        its, when, latest = {address(link) for link in links_of(s.job)}, day_words(newest), self.days.adverts(newest)
        there = [a for a in latest if its & {address(link) for link in links_of(a)}]
        there = there or [a for a in latest if key(a) == key(s.job) and a.get("loc") == s.job.get("loc")]
        if not there:
            return f"It was last seen {day_words(s.day)}. The adverts of {when.removeprefix('on ')} do not have it."
        if all(gate.broken(dict(a), self.rules) for a in there):
            return f"It was listed {when} too, changed since, and your settings leave it out as it is there."
        return f"It was listed {when} too. {can}"

    def tried_again(self, f: Fate, s: Saved, step: str) -> None:
        """What comes of an advert that the AI is still to read, or to read again: your settings can leave it out now."""
        if over := self.passed_over(s):
            f.after = [over]
        elif now := gate.broken(dict(s.job), self.rules):
            f.lead, f.others, f.after = "By your settings now, this leaves it out:", now, self.change(now)
        else:
            f.after = [step]

    def dropped(self, f: Fate, s: Saved, drop: dict[str, Any]) -> None:
        """An advert that your rules left out: what the run wrote down, then what your settings now would do."""
        day, whole = day_words(s.day), self.days.advert(s.day, s.job)
        # A file from an older version has the rule alone, whose name is all there is to say
        f.broken = reasons.saved(drop) or [gate.Broken(drop["rule"], UNKNOWN)]
        f.said = [f"Your rules left it out {day}, before the AI read it:"]
        now = gate.broken(dict(whole), self.rules) if whole else None
        if now is None:
            others = "That is the first rule it broke. Its text is not saved, so whether it breaks others is not known."
            f.after = [others, *self.change(f.broken)]
        elif now:
            f.others = [b for b in now if b not in f.broken]
            same = any(b in now for b in f.broken)
            f.lead = (
                "By your settings now, it breaks these too:" if same else "By your settings now, this leaves it out:"
            )
            f.after = self.change(now)
        else:
            f.after = ["With your settings as they are now, it gets through.", self.passed_over(s) or self.next_step(s)]
            f.short = f"left out {day}, and gets through with your settings as they are now"

    def change(self, broken: list[gate.Broken]) -> list[str]:
        """How to let adverts like it through, when a change of the settings can."""
        if all(b.setting == "" for b in broken):
            return ["No setting changes that."]
        if any(b.setting in ("", UNKNOWN) for b in broken):  # the rest can be changed, and it would still be left out
            return []
        settings = list(dict.fromkeys(b.setting for b in broken))
        how = publish.how_to_change(settings[0]) if len(settings) == 1 else ""
        by_init = f": {how}" if how.startswith("run ") else f" in {self.config}"
        return [f"To let adverts like it through, change {reasons.both(settings)}{by_init}."]

    def judged(self, f: Fate, s: Saved, v: dict[str, Any]) -> None:
        """An advert that the AI read."""
        day, tracked, gone = day_words(s.day), f"{ON_BOARD}, and no file says why.", bool(self.passed_over(s))
        reason = f"Its reason: {reasons.quoted(str(v.get('reason') or 'none given'))}"
        decision, fit, least = v.get("decision"), v.get("skills_fit") or "not rated", self.cfg["tracker_min_fit"]
        if s.job.get("by_hand"):
            f.said, f.short = [f"You added it {day}. {tracked}"], f"added {day}, and in your tracker no longer"
        elif decision == "error":
            f.said = [f"Its review failed {day}: {publish.review_failure(s.job).why}."]
            if changes.set_aside(s.job):
                f.after = ["That was the second time, so no run asks about it again until its text changes."]
            else:
                self.tried_again(f, s, "A run tries it again while the job is listed.")
            f.short = f"its review failed {day}"
        elif decision == "exclude":
            f.said, f.short = [f"The AI read it {day}, and left it out.", reason], f"the AI left it out {day}"
        elif FIT_RANK.get(fit, 0) < FIT_RANK[least]:
            now = f"As tracker_min_fit is now, a run adds none under {least}."
            f.said = [f"The AI read it {day}. Your fit: {fit}. {now}", reason]
            if fit in SETTINGS["tracker_min_fit"].choices:
                f.after = [f"To have such roles added, change tracker_min_fit in {self.config}."]
            f.short = f"your fit is {fit}, under your tracker_min_fit"
        elif gone:
            f.said, f.short = (
                [f"The AI chose it {day}. {tracked}"],
                f"the AI chose it {day}, and it is not in your tracker",
            )
            if FIT_RANK.get(fit, 0) < max(FIT_RANK.values()):  # with a higher tracker_min_fit, that run left it out
                f.said = [f"The AI chose it {day}. Your fit: {fit}. {ON_BOARD}.", self.left_then(s.day)]
        else:
            f.said = [f"The AI chose it {day}, and that run did not finish with it, as after a dry run or a stop."]
            self.tried_again(f, s, self.next_step(s))
            f.short = f"the AI chose it {day}, and that run did not finish"

    def left_then(self, day: str) -> str:
        """That tracker_min_fit may have been higher on the day of a verdict, with the notes of that day's runs."""
        notes = sorted(self.cfg["runs_dir"].glob(f"{day}*.md"))
        said = "It was left out then if tracker_min_fit was higher that day"
        if not notes:
            return f"{said}. No note of that day's runs is there to say."
        return f"{said}, which the note of its run says: {ui.joined([ui.short(n) for n in notes])}."

    def edited(self, s: Saved) -> bool:
        """Whether an advert had another text by its day than the one the AI has read, for which a run reads it again."""
        url = s.job["url"]
        if url not in self.seen or self.prints.get(url, {}).get("date", "") >= s.day:  # read that day or since
            return False
        copies = [a for a in self.days.adverts(s.day) if a["url"] == url] or [s.job]
        return bool(changes.flag_edited([dict(a) for a in copies], self.seen, dict(self.prints)))

    def judged_before(self, j: Job) -> Saved | None:
        """The last verdict on this job, by its link or by its company and title."""
        for day, path in self.days.reviews.items():
            for old in read_list(path):
                if {address(link) for link in links_of(old)} & {address(link) for link in links_of(j)} or key(
                    old
                ) == key(j):
                    return Saved(day, old, verdict=old.get("verdict") or {})
        return None

    def not_judged(self, f: Fate, s: Saved) -> None:
        """An advert that was collected, and that no rule and no verdict speaks of."""
        day, broken = day_words(s.day), gate.broken(dict(s.job), self.rules)
        if over := self.passed_over(s):
            f.said, f.short = [f"It was listed {day}. {over}"], "the AI had read it before"
            if broken:  # a run looks at no rule for an advert it passes over, and another listing of the job was read
                f.lead, f.others = "By your settings now, this leaves it out too:", broken
            if earlier := self.judged_before(s.job):
                self.judged(f, earlier, earlier.verdict or {})
                f.said.append(over)
                if address(earlier.job["url"]) != address(s.job["url"]):
                    f.said.append(f"What it read was at another link: {earlier.job['url']}")
            return
        if broken:  # the run stopped before it wrote down what your rules drop
            f.said, f.broken = [f"It was listed {day}. By your settings now, this leaves it out:"], broken
            f.after = self.change(broken)
            return
        f.where = f.short = "not read by the AI yet"
        most = self.cfg["max_reviews_per_run"]
        f.said = [
            f"It was listed {day}, and your rules let it through. The AI has not read it.",
            (
                f"Either more waited than that run has it read ({most} by your max_reviews_per_run, or fewer with "
                "--limit), or the run stopped early or had --no-review."
            ),
        ]
        f.after = [self.next_step(s)]


# ---------- the command ----------


def main() -> None:
    me = files.program()
    ap = ui.parser(
        "Say what became of an advert: on your board, left out and why, not read yet, or never seen",
        [f"{me} why Acme", f'{me} why "Acme Frontend Engineer"', f'{me} why "https://jobs.example.com/acme/1234"'],
    )
    ap.add_argument("advert", nargs="+", metavar="<company or link>", help="a company, words of a title too, or a link")
    args = ap.parse_args()
    asked, cfg = Asked(" ".join(args.advert)), settings_file.config()
    if not squashed(asked.text):
        ap.error("give a company's name or an advert's link")
    roles.stop_without_vault(cfg, preview=True, so="your board could not be looked at")
    ui.hint("Looking through your board and the adverts of the last days.")
    days = Days()
    fates = found_for(cfg, asked, days)
    if not fates:
        sys.exit(listings.printable(never_seen(cfg, asked, days)))
    with ui.result():
        show(asked, fates)


def found_for(cfg: Config, asked: Asked, days: Days) -> list[Fate]:
    """What became of every advert that fits, the newest first. A company that fits leaves out what only a word does.

    An advert of a role in the tracker has the fate of that role, also when only the advert fits what you asked about.
    """
    tracked, in_the_bin, adverts = list(in_tracker(cfg, asked)), list(in_bin(cfg, asked)), []
    for n, s in days.that_fit(asked):
        j = s.job | ({"verdict": s.verdict} if s.verdict else {})
        if role := next((t for t in tracked if t.has(j)), None):
            if (
                asked.link
                and not any(address(link) == address(asked.link) for link in role.links if link)
                and not role.n
            ):
                role.fate.said.append(f"The link is of a listing of the same job{place_of(j)}.")
            role.n = max(role.n, n)
        else:
            adverts.append((n, s))
    best = max((n for n in (*(t.n for t in tracked), *(n for n, _ in in_the_bin), *(n for n, _ in adverts))), default=0)
    if asked.link and best < BY_LINK and several(best, tracked, adverts):
        return []  # what the links share is no job's own
    fates = [t.fate for t in tracked if best and t.n == best]
    for n, f in in_the_bin:
        if role_told := next((t for t in fates if t.name == f.name), None):
            role_told.said.append(f"In the bin: {' '.join(f.said)}")
        elif n == best:
            fates.append(f)
    teller = Teller(cfg, days)
    fates += [teller.fate(s) for n, s in sorted(adverts, key=lambda x: x[1].drop is not None) if n == best]
    return sorted(fates, key=lambda f: f.day, reverse=True)


def place_of(j: Job) -> str:
    """An advert's place in brackets, or ""."""
    return f" ({cut(j['loc'], 40)})" if j.get("loc") else ""


def several(best: int, tracked: list[Tracked], adverts: list[tuple[int, Saved]]) -> bool:
    """Whether what fits is more than one job."""
    jobs = [t.names for t in tracked if t.n == best] + [names_of(s.job) for n, s in adverts if n == best]
    jobs = [job for job in jobs if job]  # a card you added says nothing of its job but the link
    return any(not (jobs[0] & other) for other in jobs[1:])


def clean(text: str) -> str:
    """A line without what a stranger's words could do to it: control characters, line breaks and marks of direction."""
    return files.UNSEEN.sub("", listings.printable(" ".join(text.splitlines())))


def say(text: str, indent: str = "") -> None:
    ui.say(clean(text), indent)


def point(text: str) -> None:
    ui.item(clean(text))


def show(asked: Asked, fates: list[Fate]) -> None:
    """Each advert with what became of it. Those with none of your titles are counted, when there are others or many."""
    untitled = [f for f in fates if f.untitled and not f.short]
    counted = untitled if not asked.link and len(untitled) > (1 if len(untitled) < len(fates) else SHOWN) else []
    told = [f for f in fates if f not in counted]
    if whole := len(told) <= WHOLE:
        for n, f in enumerate(told):
            if n:
                ui.say()
            in_full(f)
    else:
        lines = merged(told)
        most = LISTED if ui.watched(sys.stdout) else len(lines)
        for f in lines[:most]:
            in_short(f)
        if len(lines) > most:
            say(f"{len(lines) - most:,} more are not listed.", "  ")
    if counted:
        if told:
            ui.say()
        such = reasons.both([reasons.quoted(f.name.partition(", ")[2]) for f in counted[:SHOWN]])
        say(
            f"{len(counted):,} {'more ' if told else ''}adverts were left out for a title with none of your job_titles, "
            f"such as {such}."
        )
    if not whole or counted:
        words = files.argument(f"{asked.text} <words>")
        say(f"For one alone, add words of its title: {files.program()} why {words}")


def in_full(f: Fate) -> None:
    """A paragraph of its own: what became of it, the rules it broke, and what you can do."""
    ui.say(ui.paint(clean(f"{f.name}: {f.where}"), ui.BOLD))
    for line in f.said:
        say(line, "  ")
    for rule in reasons.said(f.broken):
        point(rule)
    if f.others:
        say(f.lead, "  ")
        for rule in reasons.said(f.others):
            point(rule)
    for line in f.after:
        say(line, "  ")


def in_short(f: Fate) -> None:
    """One line of a list."""
    point(f"{f.name}: {f.short or '; '.join(reasons.said(f.broken)) or f.where}")


def merged(fates: list[Fate]) -> list[Fate]:
    """The same, with one for a job listed in several places that the same rules left out, and what matched in each."""
    out: dict[object, Fate] = {}
    count: dict[object, int] = {}
    for n, f in enumerate(fates):
        same = (f.job, *((b.rule, b.setting) for b in f.broken)) if f.broken and not f.short else n
        count[same] = count.get(same, 0) + 1
        if same not in out:
            out[same] = f
            continue
        pairs = zip(out[same].broken, f.broken, strict=True)
        words = [gate.Broken(a.rule, a.setting, tuple(dict.fromkeys(a.words + b.words))) for a, b in pairs]
        out[same] = replace(f, name=f"{f.job} ({count[same]} listings)", broken=words)
    return list(out.values())


# ---------- an advert that no file knows ----------


def never_seen(cfg: Config, asked: Asked, days: Days) -> str:
    """The stop for an advert that no file knows, with what is known of where it could come from, and what to do."""
    first, me = min(days.listings, default=""), files.program()
    since = (
        "the adverts of today"
        if first == saved_files.today()
        else f"the adverts since {day_words(first).removeprefix('on ')}"
    )
    places = ["your tracker", *([] if asked.link else ["the bin"]), "the AI's verdicts"]
    said = f"Nothing is known of {reasons.quoted(asked.text)}: it is not in {', '.join(places)} or {since if first else 'any saved advert'}.\n"
    said += f"A run saves the adverts it collects for {cfg['keep_run_files_days']} days (keep_run_files_days)"
    said += ". " if first else ", and none are saved now. "
    if asked.link and sites.never_read(asked.link):
        return (
            f"{said}rolecrawl never reads that site. To add this one, give its link on the employer's own site: "
            f"{me} add <link>"
        )
    if asked.link:
        return f"{said}To add this one: {me} add {typed(asked.link)}"
    add_one = f"To add one advert: {me} add <link>"
    if boards := boards_read(cfg, asked):
        return f"{said}{said_of_boards(boards, bool(first))} {add_one}"
    return (
        f"{said}No job board of that name is on the lists that a run reads. To have one read, add the company to "
        f"watchlist in config.toml. {add_one}"
    )


def boards_read(cfg: Config, asked: Asked) -> list[dict[str, str]]:
    """The job boards that runs read whose name is what you asked about, or its first words, or else starts with it."""
    words, whole = asked.text.replace(",", " ").split(), squashed(asked.text)
    firsts = {squashed(" ".join(words[:n])) for n in range(1, len(words) + 1)}
    named, alike = [], []
    for name, board in every_board(cfg):
        own = {squashed(name), squashed(board["slug"].split("/")[0])} - {""}
        if own & firsts:
            named.append(board)
        elif any(n.startswith(whole) for n in own):
            alike.append(board)
    return named or alike


def every_board(cfg: Config) -> Iterator[tuple[str, dict[str, str]]]:
    """Each job board or careers page that a run reads by your lists, with the company's name where it has one."""
    for w in cfg.get("watchlist", []):
        for board in watchlist_boards({"watchlist": [w]}):
            yield w.get("name", ""), board
    for board in job_boards.load_companies():
        yield board.get("name", ""), board


def said_of_boards(boards: list[dict[str, str]], saved: bool) -> str:
    """Which boards runs read, and for a single one what the last run found there."""
    can = [b for b in boards if job_boards.readable(b)]
    board = (can or boards)[0]
    shown = board["slug"] if board["ats"] == "careers" else f"{board['ats']}/{board['slug']}"
    if not can:
        mine = ui.short(saved_files.saved("companies.json"))
        return f"No run can read {shown} in {mine}. Correct the platform or the name there."
    if len(can) > 1:
        return f"Runs read {len(can)} job boards with a name like it, such as {shown}."
    said = f"Every run reads the job board {shown}."
    last = saved_files.load_state("source_health.json", {}).get(f"{board['ats']}:{board['slug']}")
    if last and not last["ok"]:
        return f"{said} In the last run, it {publish.BOARDS_DID.get(last.get('why', ''), 'did not answer')}."
    if last and (saved or not last["count"]):
        said += f" The last run took {last['count']:,} adverts from it" + (", and none fits." if last["count"] else ".")
    if f"{board['ats']}:" in job_boards.PARTIAL:
        said += " From there it takes only those with a title like yours (job_titles)."
    return said


if __name__ == "__main__":
    main()
