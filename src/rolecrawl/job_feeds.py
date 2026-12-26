"""Reads the job feeds and search sites, and says when they may be read again."""

from __future__ import annotations

import time
import urllib.parse as up
from typing import Any
from xml.etree import ElementTree

from . import listings, sources, wanted_jobs, web
from .listings import Job, clean
from .pace import feed_hours
from .saved_files import load_state, save_state

# The feeds whose terms ask that their own link is the one to apply with, each with its site. Himalayas: "Use the
# applicationLink for every Apply button, unchanged" (https://himalayas.app/api, decision 0022).
KEEPS_LINK = {"himalayas": "himalayas.app"}


def keeps_link(url: str) -> bool:
    """Whether an address is on a job feed whose terms ask that its own link stays the one to apply with."""
    host = up.urlsplit(url.strip()).hostname or ""
    return any(host == site or host.endswith(f".{site}") for site in KEEPS_LINK.values())


def himalayas(q: str, page: int) -> list[Job]:
    wanted_jobs.load()
    d = sources.must_list(
        f"https://himalayas.app/jobs/api/search?q={up.quote(q)}&country={wanted_jobs.home['code']}&page={page}", "jobs"
    )

    def one(j: dict[str, Any]) -> Job:
        return listings.job(
            "himalayas",
            j.get("companyName"),
            j.get("title"),
            ", ".join(j.get("locationRestrictions") or []) or "Worldwide",
            listings.epoch(j.get("pubDate")),
            j.get("applicationLink") or j.get("guid"),
            listings.pay_text(j["minSalary"], j.get("maxSalary"), j.get("currency")) if j.get("minSalary") else "",
            j.get("employmentType"),
            j.get("description"),
        )

    return sources.read_each(d.get("jobs", []), one)


def jobicy(tag: str) -> list[Job]:
    wanted_jobs.load()
    geo = f"&geo={wanted_jobs.home['jobicy']}" if wanted_jobs.home["jobicy"] else ""
    d = sources.must_list(
        "https://jobicy.com/api/v2/remote-jobs?count=100" + geo + (f"&tag={up.quote(tag)}" if tag else ""), "jobs"
    )

    def one(j: dict[str, Any]) -> Job:
        return listings.job(
            "jobicy",
            j["companyName"],
            j["jobTitle"],
            j.get("jobGeo"),
            j.get("pubDate"),
            j["url"],
            listings.pay_text(j["salaryMin"], j.get("salaryMax"), j.get("salaryCurrency"))
            if j.get("salaryMin")
            else "",
            j.get("jobType"),
            j.get("jobDescription"),
        )

    return sources.read_each(d.get("jobs", []), one)


def remotive(_: object) -> list[Job]:
    """Every active job on Remotive, whatever its category: the gate keeps the titles you want."""
    d = sources.must_list("https://remotive.com/api/remote-jobs", "jobs")

    def one(j: dict[str, Any]) -> Job:
        return listings.job(
            "remotive",
            j["company_name"],
            j["title"],
            j.get("candidate_required_location"),
            j.get("publication_date"),
            j["url"],
            j.get("salary"),
            j.get("job_type"),
            j.get("description"),
        )

    return sources.read_each(d.get("jobs", []), one)


# We Work Remotely's feeds for software jobs, by the name each has in its address. Its "All Programming" feed is
# left out: it holds only the newest adverts, where these hold every open one.
WWR_FEEDS = ("front-end-programming", "back-end-programming", "full-stack-programming", "devops-sysadmin")


def wwr(feed: str) -> list[Job]:
    """One of We Work Remotely's feeds (WWR_FEEDS). An advert can be in more than one: see each_once.

    Raises SourceDownError when it gives no answer or something that is no feed, so the run note names it.
    """
    url = f"https://weworkremotely.com/categories/remote-{feed}-jobs.rss"
    out = []
    try:
        root = ElementTree.fromstring(web.get(url) or "")  # noqa: S314 - see the import in sources.py
        if root.find("channel") is None:
            raise sources.SourceDownError(url)
        for it in root.iter("item"):
            t = it.findtext("title") or ""
            co, _, title = t.partition(": ")
            out.append(
                listings.job(
                    "wwr",
                    co,
                    title or t,
                    it.findtext("region") or "Anywhere",
                    it.findtext("pubDate"),
                    it.findtext("link"),
                    employment=it.findtext("type"),
                    text=it.findtext("description"),
                )
            )
    except ElementTree.ParseError as e:
        raise sources.SourceDownError(url) from e
    return out


def each_once(jobs: list[Job]) -> list[Job]:
    """These listings with an advert that several We Work Remotely feeds carry kept once.

    Copies whose words differ all stay: changes.flag_edited needs every one, to tell an edit from a feed that is
    behind the others. The gate then keeps one of them, by company and title.
    """
    seen: set[tuple[str, ...]] = set()
    out = []
    for j in jobs:
        if j["src"] == "wwr":
            copy = tuple(j[k] for k in ("url", "title", "loc", "pay", "text"))
            if copy in seen:
                continue
            seen.add(copy)
        out.append(j)
    return out


def remoteok(_: object) -> list[Job]:
    d = sources.must_json("https://remoteok.com/api")
    if not isinstance(d, list):
        raise sources.SourceDownError("https://remoteok.com/api")

    def one(j: dict[str, Any]) -> Job | None:
        if "position" not in j:  # the first is their terms, not an advert
            return None
        return listings.job(
            "remoteok",
            j.get("company"),
            j.get("position"),
            j.get("location") or "Worldwide",
            j.get("date"),
            j.get("url"),
            listings.pay_text(j["salary_min"], j.get("salary_max"), "USD") if j.get("salary_min") else "",
            "",
            (j.get("description") or "") + " " + " ".join(j.get("tags") or []),
        )

    return sources.read_each(d, one)


def arbeitnow(_: object) -> list[Job]:
    def one(j: dict[str, Any]) -> Job | None:
        if not j.get("remote"):
            return None
        return listings.job(
            "arbeitnow",
            j.get("company_name"),
            j.get("title"),
            listings.where([j.get("location")], "Remote"),
            listings.epoch(j.get("created_at")),
            j.get("url"),
            employment=", ".join(j.get("job_types") or []),
            text=j.get("description"),
        )

    out: list[Job] = []
    for page in (1, 2, 3):
        try:
            d = sources.must_list(f"https://www.arbeitnow.com/api/job-board-api?page={page}", "data")
        except sources.SourceDownError as e:
            raise sources.SourceDownError(str(e), out, e.why) from e
        out += sources.read_each(d.get("data", []), one)
    return out


def hn_hiring(_: object) -> list[Job]:
    """The latest Hacker News "Who is hiring?" thread, via the Algolia HN API."""
    s = sources.must_list(
        "https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&query=who%20is%20hiring", "hits"
    )
    story = next((h for h in s.get("hits", []) if "who is hiring" in (h.get("title") or "").lower()), None)
    if not story:
        return []

    def one(c: dict[str, Any]) -> Job | None:
        if c.get("parent_id") != int(story["objectID"]):
            return None  # replies to comments, not postings
        text = clean(c.get("comment_text"))
        head = text.split("\n")[0]
        parts = [p.strip() for p in head.split("|")]
        if len(parts) < 3:
            return None
        return listings.job(
            "hn",
            parts[0][:60],
            " | ".join(parts[1:3])[:120],
            head,
            c.get("created_at"),
            f"https://news.ycombinator.com/item?id={c['objectID']}",
            text=text,
        )

    out: list[Job] = []
    for page in range(5):
        try:
            d = sources.must_list(
                f"https://hn.algolia.com/api/v1/search?tags=comment,story_{story['objectID']}&hitsPerPage=1000&page={page}",
                "hits",
            )
        except sources.SourceDownError as e:
            raise sources.SourceDownError(str(e), out, e.why) from e
        out += sources.read_each(d.get("hits", []), one)
        if page + 1 >= d.get("nbPages", 0):
            break
    return out


def workable_search(q: str) -> list[Job]:
    wanted_jobs.load()

    def one(j: dict[str, Any]) -> Job:
        return listings.job(
            "workable-search",
            (j.get("company") or {}).get("title"),
            j.get("title"),
            listings.where(
                j["locations"] if isinstance(j.get("locations"), list) else [j.get("locations")],
                j.get("workplace"),
                "; ",
            ),
            j.get("created"),
            j.get("url"),
            employment=j.get("employmentType"),
            text=(j.get("description") or "") + (j.get("requirementsSection") or "") + (j.get("benefitsSection") or ""),
        )

    out: list[Job] = []
    tok = None
    for _ in range(4):
        u = (
            f"https://jobs.workable.com/api/v1/jobs?query={up.quote(q)}&location={up.quote(wanted_jobs.home['name'])}"
            + (f"&pageToken={up.quote(tok)}" if tok else "")
        )
        try:
            d = sources.must_list(u, "jobs")
        except sources.SourceDownError as e:
            raise sources.SourceDownError(str(e), out, e.why) from e
        out += sources.read_each(d.get("jobs", []), one)
        tok = d.get("nextPageToken")
        if not tok:
            break
    return out


# The job feeds and search sites, by the name collect() gives each in its health report.
JOB_FEEDS = ("himalayas", "jobicy", "remotive", "wwr", "remoteok", "arbeitnow", "hn_hiring", "workable_search")


def feeds_due() -> bool:
    """Whether the job feeds may be read again: not within data/hosts.toml's min_hours of the last time.

    Saying yes records the time, so a run that reads them counts as reading them.
    """
    last = float(load_state("feeds.json", {}).get("read", 0))
    # A time still to come was saved while the clock was ahead, and would hold the feeds until then.
    if 0 <= time.time() - last < feed_hours() * 3600:
        return False
    save_state("feeds.json", {"read": time.time()})
    return True
