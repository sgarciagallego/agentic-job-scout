<!-- Diátaxis: explanation -->
# 0066. A daily check of every job board platform

## 🚦 Status

Accepted, 2026-12-25

## 🧩 Context

rolecrawl reads 12 platforms and eight job feeds that other people run. Any of them can change its answer, close its robots.txt or start to refuse, with no commit here. The tests read saved answers without the network, so they go on passing. A user then finds out by missing adverts.

It had already happened. The guides said that Pinpoint lets no reader in, while about half its companies do. Nothing said that Breezy and Workday refuse some networks and answer others.

What established sources say:

- Martin Fowler describes tests that compare an outside service with its stand-ins. "Often running just once a day is plenty", and a failure should "trigger a task" without breaking the build ([Contract test](https://martinfowler.com/bliki/ContractTest.html)).
- Spidermon, which watches Scrapy's crawlers, checks two things after a crawl. One is the number of items ([monitors](https://raw.githubusercontent.com/scrapinghub/spidermon/master/docs/monitors.rst)). The other is the share of them with each field filled in ([field coverage](https://raw.githubusercontent.com/scrapinghub/spidermon/master/docs/howto/required-fields-coverage-validation.rst)).

## 🎯 Decision

**We will read real job boards on every platform once a day,** and every job feed, with rolecrawl's own readers. It is a new audit, `platforms`, under [the rules for the others](0015-scheduled-audits.md). It keeps one rolling issue, a finding never turns a run red, and no agent takes part. `python3 scripts/audit.py platforms` runs it by hand.

**We will keep it gentle.** It asks six job boards on each platform, and other ones each day. Only two are known on HiBob, so both are asked daily. It keeps robots.txt, the pauses and the one second try of a run.

**We will report a platform, not a job board.** One company can close its job board on any day. A finding is a platform or a feed that gives no advert. So is a title, link, place, date or text that most of its job boards no longer give.

**We will write down which platforms are closed.** `CLOSED` in `scripts/audit.py` holds SmartRecruiters, and the guides say the same. The audit reports one that opens again.

We rejected:

- **The same check in CI on every pull request.** A site's bad day would block a change that has nothing to do with it.
- **Every job board on the list.** That is over 1,200 requests a day for a question that six answer.
- **Saved answers refreshed by a bot.** They would put other people's adverts in this repository.

This is an Ask change: it adds a workflow job and an audit. It was checked against the checklists for [code](../checklists/code.md), [fetching](../checklists/fetching.md), [dependencies and releases](../checklists/dependencies-and-releases.md), [contributing](../checklists/contributing.md) and [documentation](../checklists/documentation.md).

## 📈 Consequences

- A platform that stops working is known within a day, by an issue that says what to check.
- GitHub's network is not a user's. The first run from there read Breezy, which refuses some home networks. Workday refused it, and answers some home networks. `REFUSES_GITHUB` lists such platforms, and they need a reading from a person's own machine.
- It cannot see that a site refuses one user's address. Each run says that itself, in its note, `Status.md` and the alert ([decision 0065](0065-no-job-board-is-lost-to-a-busy-site.md)).
- It finds what no user would report. Its first readings found Personio adverts with no text. On 24 job boards, 249 of 354 had none, as rolecrawl asked for English and they were written in German.
- A fault that passes within the day can open an issue that the next run closes.
- A user has nothing to do.
