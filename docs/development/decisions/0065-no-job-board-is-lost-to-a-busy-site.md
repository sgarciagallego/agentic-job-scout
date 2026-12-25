<!-- Diátaxis: explanation -->
# 0065. No job board is lost to a busy site

## 🚦 Status

Accepted, 2026-12-25

## 🧩 Context

A run reads over 1,200 company job boards on 12 platforms. In one run every Workable job board on the list went unread, and the run note gave that one figure in a table. Their adverts were missing for a day. The records of that run and of the ones before it showed four causes:

- **The search for new companies went first.** It asked Workable for 500 job boards in two minutes, until Workable refused. The run came to the ones on the list half an hour later. The first one was refused, so the rest were not asked.
- **A site with an address for each company was paced by address.** Workday, Recruitee, Personio and others have thousands. So they were asked for many at once, however gentle the pace at each. After one such search, three of Workday's data centres refused nearly every request for days.
- **One refusal was final for the run,** and so was a slow answer.
- **A refusal looked like a dead job board.** The search wrote down each one it had not even asked as giving no answer, and skipped it for a week.

What established sources say:

- RFC 9309 lets a crawler use an older robots.txt while the file is out of reach ([section 2.4](https://www.rfc-editor.org/rfc/rfc9309.txt)). Google does so [for up to 30 days](https://developers.google.com/crawling/docs/robots-txt/robots-txt-spec), after a server error or a 429.
- RFC 6585 has a 429 say how long to wait, but only as a "MAY" ([section 4](https://www.rfc-editor.org/rfc/rfc6585.txt)). Workable and Workday name no time.
- Crawlee keeps a queue, a delay and a back-off for each domain ([request throttling](https://crawlee.dev/python/docs/guides/request-throttling)).
- A circuit breaker stops calls that are likely to fail, then lets a few through to see whether the service is back ([Microsoft](https://learn.microsoft.com/en-us/azure/architecture/patterns/circuit-breaker)).

## 🎯 Decision

**We will read the job boards a person follows before anything else.** The search for new companies moves to the end of a run, and goes at a quarter of the pace. It never reads at the same time as a run.

**We will pace a job site as one site,** even when each company there has its own address. `one_site` in `data/hosts.toml` lists these sites. A test fails when a platform is added without it.

**We will leave a place alone after three companies in a row refuse.** Workday refuses by data centre, so there a place is one data centre. The others are still read.

**We will ask each unread company job board once more in the same run,** on every platform. That is after five minutes, or the time the site named, at a quarter of the pace and for up to 20 minutes. What the last run missed goes first.

**We will use the last robots.txt for up to 30 days** when a site answers with a server error or a 429. It never stands in for a private address, or for a site that no connection reaches.

**We will say what is missing.** The run note gives a reason for each unread job board. When most of a platform went unread, the note opens with that, and `Status.md` and the alert name it.

We rejected:

- **Getting past a refusal** with a browser's name, a proxy or a solved challenge. A site that refuses has said no.
- **More tries in one run.** Each one adds to the load that led to the refusal.
- **A schedule of its own for the search.** A run and a search could then overlap, which is the first cause again.
- **SmartRecruiters' API as a documented one.** It is published for a customer's own careers page, and its robots.txt lets no reader like this one in.

This is an Ask change: it changes `data/hosts.toml` and the order of a run. It was checked against the checklists for [code](../checklists/code.md), [fetching](../checklists/fetching.md), [the board, notes and alerts](../checklists/board.md), [terminal output](../checklists/terminal-output.md) and [documentation](../checklists/documentation.md).

## 📈 Consequences

- New roles reach the board sooner, by up to 40 minutes on a day with a search.
- A company that a search finds is read by the next run, not by the same one.
- A run in which a site refuses takes at least five minutes longer, and at most 35. Workday is asked once a second, and each job board takes several requests, so its part takes some minutes.
- The search covers fewer job boards in a day. It carries on where it stopped.
- A site that refuses one address for days is still missing. rolecrawl can only say so, and ask less.
- Tests with stand-ins cannot show that a real site has changed. That takes a check against the real sites, on a schedule ([decision 0066](0066-a-daily-check-of-every-job-board-platform.md)).
- A user has nothing to do. A copy of `hosts.toml` made earlier gets the new entries as well.
