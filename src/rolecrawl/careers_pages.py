"""Reads an employer's own careers page, whose jobs are marked up as schema.org JobPosting."""

from __future__ import annotations

import json
import logging
import re
import urllib.parse as up
from collections.abc import Iterator
from functools import partial
from typing import Any

from . import listings, sources, web
from .listings import Job
from .sites import never_read, without_own_port
from .web import Refusal

log = logging.getLogger(__name__)

SCRIPT = re.compile(r"(?i)<script([^>]*)>")
LD_JSON = re.compile(r'(?is).type=["\']application/ld\+json["\']')
HREF = re.compile(r'(?i)href=["\']([^"\'#]*)["\']')
JOB_PATH = re.compile(r"(?is)/(?:jobs?|careers?|positions?|roles?|vacanc(?:y|ies)|openings?)/.")


def ld_json(html: str) -> Iterator[str]:
    """What each JSON-LD script in a page holds, going over the page once, however many scripts it opens."""
    for part in re.split(r"(?i)</script>", html)[:-1]:  # what follows the last closing tag closes no script
        tags = part.rfind(">") + 1  # an opening tag past here never ends
        if opened := next((m for m in SCRIPT.finditer(part, 0, tags) if LD_JSON.search(m[1])), None):
            yield part[opened.end() :]


def job_links(html: str) -> list[str]:
    """The address of each link in a page whose path looks like a job's."""
    return [href for href in HREF.findall(html) if JOB_PATH.search(href)]


def job_postings(html: str) -> list[dict[str, Any]]:
    """Every schema.org JobPosting in a page's JSON-LD, including inside lists and @graph."""
    found: list[dict[str, Any]] = []

    def walk(node: object) -> None:
        if isinstance(node, list):
            for n in node:
                walk(n)
        elif isinstance(node, dict):
            kind = node.get("@type")
            if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
                found.append(node)
            for v in node.values():
                if isinstance(v, (list, dict)):
                    walk(v)

    for block in ld_json(html or ""):
        try:
            walk(json.loads(block.strip()))
        except ValueError:
            continue
    return found


# What Google's page on job postings allows as `unitText`, the time that a salary is for, and a word that means the last
PERIODS = {time.upper(): per for time, per in listings.PER.items()} | {"ANNUAL": "per year"}


def salary(posting: dict[str, Any]) -> tuple[str, str]:
    """The pay in a posting's markup, and the same as 5.17.5 gave it, for `listings.once_read`.

    schema.org allows a number, an amount or a price. 5.17.5 knew an amount with its figures in a table inside it.
    """
    base = posting.get("baseSalary")
    amount = base if isinstance(base, dict) else {"value": base}
    table = isinstance(amount.get("value"), dict)
    ends = amount["value"] if table else amount
    parts = (("minValue", "minPrice"), ("maxValue", "maxPrice"), ("value", "price"))
    low, high, exact = (ends.get(value) or ends.get(price) for value, price in parts)
    first = low or exact
    if not first or not (table or (isinstance(first, (str, int, float)) and re.search(r"\d", str(first)))):
        return "", ""  # none, or no figure, such as "Competitive"
    before = listings.pay_before(first, high or "", amount.get("currency")) if table else ""
    unit = str(ends.get("unitText") or "").strip()
    unit = unit.upper() if unit.upper() in PERIODS else unit
    currency = amount.get("currency") or amount.get("priceCurrency") or posting.get("salaryCurrency")
    last = high or ("" if low else exact)
    return listings.pay_named(listings.figure(first), listings.figure(last), currency, unit, PERIODS), before


def posting_job(p: dict[str, Any], page_url: str, company: str) -> Job:
    """One JobPosting as a listing."""
    org = p.get("hiringOrganization")
    co = (org.get("name") if isinstance(org, dict) else org) or company
    places = []
    for loc in p.get("jobLocation") or []:
        addr = (loc or {}).get("address") if isinstance(loc, dict) else None
        if isinstance(addr, dict):
            places.append(", ".join(str(addr.get(k)) for k in ("addressLocality", "addressCountry") if addr.get(k)))
        elif isinstance(addr, str):
            places.append(addr)
    for req in p.get("applicantLocationRequirements") or []:
        if isinstance(req, dict) and req.get("name"):
            places.append(f"Remote ({req['name']})")
    if p.get("jobLocationType") == "TELECOMMUTE" and not any("Remote" in x for x in places):
        places.append("Remote")
    pay, before = salary(p)
    kind = p.get("employmentType")
    listing = listings.job(
        "careers",
        co,
        p.get("title"),
        "; ".join(places),
        p.get("datePosted"),
        p.get("url") or page_url,
        pay,
        ", ".join(kind) if isinstance(kind, list) else kind,
        p.get("description"),
    )
    listing = listings.once_read(listing, pay=before)
    return listings.with_links(listing, *(str(org.get(k)) for k in ("sameAs", "url") if isinstance(org, dict)))


def careers_page(url: str, company: str = "", max_pages: int = 30) -> list[Job]:
    """Listings from a careers page that marks its jobs up with schema.org JobPosting.

    Reads the page itself, then up to `max_pages` job links on the same site, since many
    careers pages only put the markup on each job's own page. When robots.txt closes the site a job link
    redirects to, or that site cannot be reached, SourceDownError carries the jobs that were read: the source answered
    only in part, so no role of it is taken for closed.
    """
    url = without_own_port(url)
    if never_read(url):  # run.watchlist_boards leaves one out; a row in companies.json reaches here
        log.warning("Skipped the careers page of %s: it is on a site rolecrawl never reads", company or "a company")
        raise sources.SourceDownError(url, why=Refusal.ROBOTS)
    html = sources.must(url)
    jobs = sources.read_each(job_postings(html), lambda p: posting_job(p, url, company))
    if jobs:
        return jobs
    host = up.urlsplit(url).netloc
    links = []
    for href in job_links(html):
        link = without_own_port(up.urljoin(url, href))
        if up.urlsplit(link).netloc == host and link.rstrip("/") != url.rstrip("/") and link not in links:
            links.append(link)
    closed: Refusal | None = None
    for link in links[:max_pages]:
        if not web.allowed(link):  # the page's own robots.txt leaves this one out, such as a form to apply
            continue
        found = web.fetch(link)
        # One that passes is worth a second try, whatever the others say
        if found.refused in {Refusal.ROBOTS, *web.FOR_NOW} and closed not in web.FOR_NOW:
            closed = found.refused
        jobs += sources.read_each(job_postings(found.body or ""), partial(posting_job, page_url=link, company=company))
    if closed:
        raise sources.SourceDownError(url, jobs, closed)
    return jobs
