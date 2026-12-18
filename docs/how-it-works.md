# How the pipeline works

Each stage in detail. For setup and daily use, see the [README](../README.md).

## 0. Discover (`discover.py`, 6am)

Every morning, `discover.py` sweeps the career-ops employer registry: about 35,000 company job boards, including Workday, under CC BY 4.0. It checks each board's titles and locations only. Any company with a role your title and location rules would keep is added to `companies.json`, so the 7am run reads it in full.

- It uses modest concurrency, because these are shared public APIs, and stops after 40 minutes.
- Boards never checked go first, then those checked longest ago, so a sweep cut short carries on the next day.
- Boards that don't answer are skipped for a week (`state/registry_status.json`).
- The registry itself is downloaded again weekly (`state/registry.json`).

## 1. Collect (`collect.py`)

Pulls every listing from:

- **About 1,900 company job boards:** Greenhouse (with pay ranges), Ashby, Lever (including EU boards), Workable, Recruitee, Personio, SmartRecruiters, Pinpoint, Teamtailor, Breezy, and Workday (searched for frontend terms, because Workday boards can't be listed in full).
- **The board of every role in your tracker,** so closed roles can be spotted.
- **Feeds:** Himalayas, Jobicy, Remotive, We Work Remotely, RemoteOK, Arbeitnow, Hacker News "Who is hiring" and Workable search.
- **Your watchlist** (`watchlist` in `config.json`): companies you name, checked every run. A careers page on a supported ATS is read as that board. Any other careers page is read for schema.org `JobPosting` markup, the structured data many careers pages publish for Google, on the page itself and on up to 30 job pages it links to.

### Direct postings first (`direct.py`)

Applying on the employer's own careers page tends to get more replies than applying through a job board. So after the gate, each listing found on a board or feed is checked:

1. If the board already links to the employer's ATS, that link is kept.
2. Otherwise the company's board is looked for on Ashby, Greenhouse, Lever, Workable, Recruitee, Teamtailor, Personio, Pinpoint and HiBob, using slugs guessed from its name. If the same role is there, the listing switches to that posting and its advert.
3. A board where the role was found is added to `companies.json`, so the company's later roles come direct.
4. A role with no direct posting keeps the board link. Its note says so, and the run note lists it under "Only on job boards". Companies with no direct posting aren't looked up again for a week (`state/direct_misses.json`).

### Coverage: what the pipeline can't see

No crawler sees every job, so the run note's **Coverage** section measures the gap instead of hiding it:

- **Coverage share:** of the roles that passed the rules, how many were on an employer's board the pipeline reads, either found there or found on a job board and then matched. The rest were only on job boards. A falling share means employers are posting where the pipeline can't look.
- **Only seen on job boards (last 30 days):** each board-only company, with how many days it's been seen and its latest role (`state/board_only.json`). These are the employers to look up by hand: add a careers page to `watchlist`, or note the platform they use.
- **Platforms the pipeline can't read yet:** each new board-only company is checked against Join and Jobvite, which can be read for whether a company has an account. A platform that keeps coming up is the next reader to write. Rippling blocks scripts, and BambooHR, Homerun and Factorial answer the same for any company name, so they can't be detected this way.
- **Check by hand:** the careers pages in `manual_check` in `config.json`, for sites no reader can handle (micro1's is one).

Boards can't say what's new since yesterday, so everything is fetched and the next stages skip what's been seen. Text hidden in an advert (invisible styles, zero-width characters) is removed so it can't steer the review.

## 2. Gate (`gate.py`)

Rules only, no AI, so it's cheap and repeatable. A listing is dropped for the first rule it breaks:

1. **Title:** it must look like frontend or web work. A title that says frontend or React only gets the narrow exclusions (`title_exclude_frontend`), so "Frontend Platform Engineer" isn't dropped for "platform".
2. **Location:** it must name an acceptable place and not only a blocked one.
3. **Remote elsewhere:** remote, but only within another country ("France (remote)", "Remote (Ontario)"). A location that also names the UK, Europe, EMEA or anywhere passes. "EU" alone doesn't count, because the UK isn't in the EU.
4. **Not remote:** "Hybrid" or "On-site" in the location drops it, unless the advert plainly says the role is remote ("This role is remote", "fully remote", "remote within the UK"). Outside the remote-only feeds, "remote" must appear somewhere.
5. **Contract or part-time.**
6. **US only** wording in the advert.
7. **No React or Next.js** anywhere in an advert longer than 300 characters.
8. **Pay under the floor:** stated pay in pounds, or dollar and euro ranges in the pay field converted at `fx_to_gbp`.
9. **Off-stack must-haves:** more than `max_off_stack_terms` languages from `off_stack_must_haves`, counted only in requirement lines (before any nice-to-have heading, and not softened by words like "ideally").

Missing information is never a reason to drop: no salary or a short advert passes on to the review.

It also skips anything already reviewed (unless the advert has changed since) or already in the tracker, and records every drop in `runs/<date>_discards.jsonl`. What's left is ranked by how many of your strengths it mentions, then newest first. Adverts open for over 180 days go last.

## 3. Review (`review.py`)

Claude Sonnet reads each remaining advert against `Profile/Evidence.md`, up to `max_reviews_per_run` a day. It runs with no tools and treats the advert as data. By default it goes through your Claude Code login (`claude -p`); with `claude_backend` set to `api` it uses the Anthropic API instead, with your evidence and the rules cached between adverts (see `llm.py`). It answers two separate questions.

### Skills fit, on skills alone

- **High:** the core of the job is your proven strengths (`strengths` in `config.json`), and any gaps are nice-to-haves or one small soft gap.
- **Medium (soft gaps):**
  - up to 1 year short of the years asked
  - adjacent duties such as growth, A/B testing, analytics or data visualisation
  - domain experience, operating system or tooling familiarity, or an academic record
  - thin evidence
  - frameworks built on React and tools around it (`adjacent_stack`: Astro, Remix, TanStack, Redux, Jest and so on), because you know the React and TypeScript underneath
  - soft skills such as "security-minded" that aren't in Evidence yet
- **Low (hard gaps):**
  - a different language, a framework not built on React, or a discipline outside frontend (`off_stack_must_haves`: Vue, Angular, Svelte, PHP, Python and so on)
  - years of a specific technology you've never used ("3+ years of GraphQL")
  - four or more gaps of any kind
  - work that isn't mainly frontend, or more than 1 year short overall

When Claude is unsure, it rates the gap soft and sets `needs_check`, so the role reaches you with a yellow "Needs a look" pill instead of being dropped. A soft gap lets a role through, but it doesn't let a CV claim Astro or Sanity: the claim rules still apply when drafting.

### Eligibility

Remote and open to someone in the UK; permanent and full-time (or doesn't say otherwise); and not on the `never` list. A role is included when it's eligible and High or Medium.

Claude also rates mission (a tiebreaker only), names the gaps, says how confident it is, and says what would change its mind.

## 4. Pay (`pay.py`)

In order: the advertised pay; the same company's other adverts that state pay; the UK market rate for the title from ITJobsWatch (permanent adverts, last six months, matched on seniority and React versus general frontend). Dollar and euro figures are converted to pounds at `fx_to_gbp`. The note stores the range as numbers (`pay_min`, `pay_max`), says where it came from (`pay_basis`), and explains it in the note's "Eligibility and pay" section. The tracker shows it as "£60k to £85k", with "(market)" after market figures.

## 5. Publish (`publish.py`, `research.py`)

Each new eligible role at or above `tracker_min_fit` becomes a note in `Roles/` with status Shortlisted. Notes that already exist are never overwritten. Then, once everything else is saved:

- **Light company research** is added to each new note (see below).
- The **run note** is written, **calibration** is updated, and a **desktop notification** is sent.

## Role notes

Every role note has the same properties in the same order, so the tracker can sort and filter them. The list lives in `PROPERTIES` in `publish.py`.

| Group | Property | Values |
|---|---|---|
| The role | `company`, `role`, `advert`, `source` | The company's own name (from Claude's review), the advert's title and link, and the job board |
| Where | `remote` | UK, Europe, Worldwide or Unclear |
| | `employment` | Permanent full-time or Not stated |
| Pay | `pay_min`, `pay_max` | Pounds a year, as numbers. A single "up to" figure has no `pay_min` |
| | `pay_basis` | Advertised, Company's other adverts, Reported salaries, Market rate or Unknown |
| | `pay_advertised` | The advert's own wording, or empty |
| Fit | `skills_fit`, `mission`, `confidence` | High, Medium or Low |
| | `years_asked`, `needs_check`, `research` | A number, and two checkboxes |
| Progress | `status`, `listing`, `found`, `posted`, `applied`, `advert_changed` | Status and Open or Closed, then dates |
| Follow-up | `follow_up`, `contact`, `referral`, `why_not` | A date, text, a checkbox and text |
| | `tags` | `job-role` |

Explanations go in the body, not the properties: the note opens with an "Eligibility and pay" section giving the advert's own location, anything to know about travel or terms, and where the pay figures came from.

`scripts/standardise_notes.py` brings notes written by hand, or by older versions, into this form. Run it with `--dry-run` first.

## Edited adverts (`changes.py`)

Boards can't say what changed, and their posting dates reset when a job is reposted, so the pipeline stores a fingerprint of each advert it reviews: title, location, pay and text, in `state/fingerprints.json`.

- **A reviewed advert that changes** goes back to Claude. If it now fits, its note says "Advert edited".
- **A tracked role whose advert changes** gets an `advert_changed` date and a purple "Advert changed" pill, and the run note lists it. Reread the advert before applying.

The same advert can appear more than once in a run with slightly different text, so it only counts as changed when none of the copies matches. An advert whose text failed to download is never counted as changed.

## Company research (`research.py`)

- **Light (automatic):** each role the daily run adds gets a "Company research" section: what they stand for, values, certifications such as B Corp (checked against the B Lab directory), news from the last year, what engineers say on Hacker News, Reddit and blogs, and red flags. Every point has a source. The note gets `research: true` and a cyan "Researched" pill. Up to `max_research_per_run` roles a day, within `research_minutes`. The research runs before the note is saved, so each note is written once: a second write seconds later can leave Obsidian LiveSync with a conflict. A role whose research fails or runs out of time is saved without it.
- **Deep (before drafting):** `./research.py "<Company>"` writes `Company research.md` in the role's Applications folder: the company in depth, their own words, each must-have against your evidence (Strong, Partial or Gap), possible reasons to want the job for you to confirm, and questions to ask them.

Claude gets web search and page fetching only, with no files, commands or MCP servers, and treats web pages as data. Glassdoor, LinkedIn and Indeed are left out because their terms ban bots. Research can be wrong: check anything you'll rely on.

## Calibration (`calibrate.py`)

Each run rewrites `Calibration.md` next to the tracker. It compares Claude's ratings with what you did:

- **Agreement:** how many pipeline-added roles you went ahead with, by Claude's confidence, and your reasons for passing (`why_not`).
- **Cut-off:** if you pass on most Medium-fit roles, set `tracker_min_fit` back to High.
- **Outcomes:** interviews by skills fit, once you have five decided applications in a band. Roles still waiting aren't counted as failures.
- **Blockers:** the gaps that rule out the most adverts, such as backend work, seniority or testing. These are worth learning, or worth checking the rules against.

Rates are only shown from five roles up. It never changes a rule by itself.

## Closed roles (`liveness.py`)

Each run looks for every Shortlisted or Ready to apply role on its company's board. If the board answered and the job wasn't there on two runs in a row, the note's `listing` property becomes **Closed** (a red pill). A board that doesn't answer never counts, so a network blip can't close a role. Applied roles aren't checked, and neither are Workday roles: Workday boards are searched rather than listed in full, so a missing role doesn't prove it closed.

## Files

```
~/Projects/agentic-job-scout/
  README.md, docs/    this documentation
  config.json         the search rules (see docs/configuration.md)
  companies.json      the company job boards to read in full
  pyproject.toml      project metadata and Ruff's lint and format settings
  run.py              stages 1 to 5 and the follow-up checks
  discover.py         stage 0: daily company discovery
  collect.py, gate.py, review.py, pay.py, publish.py   one module per stage
  changes.py          edited advert detection
  research.py         company research, light and deep
  liveness.py         the closed-role check
  calibrate.py        Calibration.md
  tracker.py          the Obsidian tracker (.base), its CSS snippet and property types
  check_docs.py       stage 8; verify_claims.py is its claim check
  scripts/            standardise_notes.py (role notes into the standard form) and the commit-message check
  common.py           settings, logging, HTTP, text cleaning and state helpers
  tests/              unittest suite and the golden adverts (golden.json)
  systemd/            the timers (discovery 6am, run 7am) and the failure alert
  state/              not in git: seen.json, fingerprints.json, market_pay.json, source_health.json,
                      missing.json, registry.json, registry_status.json, discover_last.json
  runs/               not in git: each day's listings and discards (deleted after 7 days), Claude's
                      verdicts and the logs (kept)
<vault>/<the folder above roles_folder>/
  Job search tracker.base   the tracker (Pipeline, Open roles, Applied, Follow up, All roles)
  Calibration.md            how Claude's ratings compare with your decisions
  Roles/                    one note per role
  Runs/                     one note per daily run
<career_dir>/Applications/<Company>, <Role>/   the saved advert, research, CV and cover letter for each role
```
