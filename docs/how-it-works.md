# How the pipeline works

Each stage in detail. For setup and daily use, see the [README](../README.md).

## 0. Discover (`discover.py`)

At the start of a run, when it's due (`discover_every_days`, daily by default), `run.py` starts `discover.py` and waits for it. Discovery sweeps the career-ops employer registry: about 35,000 company job boards, including Workday, under CC BY 4.0. It checks each board's titles and locations only. Any company with a role your title and location rules would keep is added to your own list, `companies.json` in `~/.local/share/rolecrawl/`, and collection starts as soon as the sweep ends, so the same run reads the new boards in full. Its log is `runs/discover.log`. A failed sweep never stops the run.

- It uses modest concurrency, because these are shared public APIs, and stops after 40 minutes.
- Boards never checked go first, then those checked longest ago, so a sweep cut short carries on the next day.
- Boards that don't answer are skipped for a week (`registry_status.json`, in your state folder).
- The registry itself is downloaded again weekly (`registry.json`, in your cache folder).

## 1. Collect (`collect.py`)

Pulls every listing from:

- **About 1,900 company job boards:** Greenhouse (with pay ranges), Ashby, Lever (including EU boards), Workable, Recruitee, Personio, SmartRecruiters, Pinpoint, Teamtailor, Breezy, and Workday (searched for your `search_terms`, because Workday boards can't be listed in full).
- **The board of every role in your tracker,** so closed roles can be spotted.
- **Feeds:** Himalayas, Jobicy, Remotive, We Work Remotely, RemoteOK, Arbeitnow, Hacker News "Who is hiring" and Workable search. The searchable ones are asked for your `search_terms`, filtered to your country where they allow it.
- **Your watchlist** (`watchlist` in `config.toml`): companies you name, checked every run. A careers page on a supported ATS is read as that board. Any other careers page is read for schema.org `JobPosting` markup, the structured data many careers pages publish for Google, on the page itself and on up to 30 job pages it links to.

### Direct postings first (`direct.py`)

Applying on the employer's own careers page tends to get more replies than applying through a job board. So after the gate, each listing found on a board or feed is checked:

1. If the board already links to the employer's ATS, that link is kept.
2. Otherwise the company's board is looked for on Ashby, Greenhouse, Lever, Workable, Recruitee, Teamtailor, Personio, Pinpoint and HiBob, using slugs guessed from its name. If the same role is there, the listing switches to that posting and its advert.
3. A board where the role was found is added to your `companies.json`, so the company's later roles come direct.
4. A role with no direct posting keeps the board link. Its note says so, and the run note lists it under "Only on job boards". Companies with no direct posting aren't looked up again for a week (`direct_misses.json`).

### Coverage: what the pipeline can't see

No crawler sees every job, so the run note's **Coverage** section measures the gap instead of hiding it:

- **Coverage share:** of the roles that passed the rules, how many were on an employer's board the pipeline reads, either found there or found on a job board and then matched. The rest were only on job boards. A falling share means employers are posting where the pipeline can't look.
- **Only seen on job boards (last 30 days):** each board-only company, with how many days it's been seen and its latest role (`board_only.json`). These are the employers to look up by hand: add a careers page to `watchlist`, or note the platform they use.
- **Platforms the pipeline can't read yet:** each new board-only company is checked against Join and Jobvite, which can be read for whether a company has an account. A platform that keeps coming up is the next reader to write. Rippling blocks scripts, and BambooHR, Homerun and Factorial answer the same for any company name, so they can't be detected this way.
- **Check by hand:** the careers pages in `manual_check` in `config.toml`, for sites no reader can handle (micro1's is one).

Boards can't say what's new since yesterday, so everything is fetched and the next stages skip what's been seen. Text hidden in an advert (invisible styles, zero-width characters) is removed so it can't steer the review.

## 2. Gate (`gate.py`)

Rules only, no AI, so it's cheap and repeatable. A listing is dropped for the first rule it breaks:

1. **Title:** it must contain one of your `job_titles` and none of `title_exclude`. A title that matches `core_titles` only gets the narrower `core_title_exclude`, so "Frontend Platform Engineer" isn't dropped for "platform".
2. **Within reach:** if you'd take hybrid or on-site work (`work_setup`) and the location names one of your `commutable` places, the role skips the remote rules that follow. A location marked "Hybrid" or "On-site" must be a kind you picked. A hybrid advert that asks for more office days a week than `office_days_max` is dropped as **too many office days**. If you didn't pick remote, every other role is dropped as **not in reach**.
3. **Location:** it must name an acceptable place and not only a blocked one.
4. **Remote elsewhere:** remote, but only within another country ("France (remote)", "Remote (Ontario)"). A location that also names your country, its region or anywhere passes. "EU" counts only for countries in the EU, so it doesn't for the UK.
5. **Not remote:** "Hybrid" or "On-site" in the location drops it, unless the advert plainly says the role is remote ("This role is remote", "fully remote", "remote within" your country). Outside the remote-only feeds, "remote" must appear somewhere.
6. **Contract or part-time.**
7. **Restricted elsewhere:** the advert limits the role to somewhere that leaves you out, whatever its location says: residence, right to work, citizenship, a "Remote (US)" label or US working hours. The places come from your `country` (or `locations_blocked`), and the EU counts from outside it. A sentence that also names a place you can work from ("based in the US or the UK") passes, and so does a company that is only based abroad.
8. **Missing a must-mention word:** none of `advert_must_mention` anywhere in an advert longer than 300 characters. Skipped when the list is empty.
9. **Pay under the floor:** stated pay in your currency, or other currencies in the pay field converted at rough built-in rates (`fx_to_usd` overrides them).
10. **Off-stack must-haves:** more than `max_off_stack_terms` languages from `off_stack_must_haves`, counted only in requirement lines (before any nice-to-have heading, and not softened by words like "ideally").

Missing information is never a reason to drop: no salary or a short advert passes on to the review. A location of plain "Remote" passes too, but the gate notes any sign that the employer hires elsewhere (the office address the job board gives, or a US pension in the benefits) and hands that doubt to the review.

It also skips anything already reviewed (unless the advert has changed since) or already in the tracker, and records every drop in `<date>_discards.jsonl`, in your cache folder. What's left is ranked by how many of your `boost_keywords` it mentions, then newest first. Adverts open for over 180 days go last.

## 3. Review (`review.py`)

Claude Sonnet reads each remaining advert against your `Evidence.md`, up to `max_reviews_per_run` a day. It runs with no tools and treats the advert as data. By default it goes through your Claude Code login (`claude -p`); with `claude_backend` set to `api` it uses the Anthropic API instead, with your evidence and the rules cached between adverts (see `llm.py`). It answers two separate questions.

### Skills fit, on skills alone

- **High:** the core of the job is your proven strengths (`strengths` in `config.toml`), and any gaps are nice-to-haves or one small soft gap.
- **Medium (soft gaps):**
  - up to 1 year short of the years asked
  - adjacent duties such as growth, A/B testing, analytics or data visualisation
  - domain experience, operating system or tooling familiarity, or an academic record
  - thin evidence
  - tools and frameworks close to your stack (`adjacent_stack`), because you know what sits underneath
  - soft skills such as "security-minded" that aren't in Evidence yet
- **Low (hard gaps):**
  - a different language, a framework outside your stack, or a discipline outside your `field` (`outside_field`, `off_stack_must_haves`)
  - years of a specific technology you've never used ("3+ years of GraphQL")
  - four or more gaps of any kind
  - work that isn't mainly your `field`, or more than 1 year short overall

When Claude is unsure, it rates the gap soft and sets `needs_check`, so the role reaches you with a yellow "Needs a look" pill instead of being dropped. A soft gap lets a role through, but it doesn't let a CV claim the tool: the claim rules still apply when drafting.

### Eligibility

Remote and open to someone in your `country`, or hybrid or on-site near your `commutable` places, as your `work_setup` allows (hybrid within `office_days_max`); employment that fits `employment` (or doesn't say otherwise); and not on the `never` list. A role is included when it's eligible and High or Medium.

Claude also answers whether the role is open to someone living in your country, and quotes the advert's words for it:

| Answer | What happens |
|---|---|
| Yes | Nothing more |
| No | The role is left out, with the quoted words as the reason |
| Not stated | The role is kept and marked "Needs a look", with "whether applicants in your country are accepted" as the thing to check |

An advert that says nothing about countries is "Unclear", never "Worldwide".

Claude also rates mission (a tiebreaker only), names the gaps, says how confident it is, and says what would change its mind.

## 4. Pay (`pay.py`)

In order: the advertised pay; the same company's other adverts that state pay; and, for frontend roles in the UK paid in pounds only, the UK market rate for the title from ITJobsWatch (permanent adverts, last six months, matched on seniority and React versus general frontend). Other currencies are converted to yours at rough built-in rates. The note stores the range as numbers (`pay_min`, `pay_max`), says where it came from (`pay_basis`), and explains it in the note's "Eligibility and pay" section. The tracker shows it as "£60k to £85k", in your currency's symbol, with "(market)" after market figures.

## 5. Publish (`publish.py`, `research.py`)

Each new eligible role at or above `tracker_min_fit` is researched first. The research looks for where the employer hires, on its own careers page and on the same role elsewhere, because that is often where "US only" is written. A role it finds closed to your country is left out and listed in the run note with the finding.

Every other role gets its own folder in `Roles/` (see [Role folders](#role-folders)), with status Shortlisted. Folders that already exist are never overwritten. Then:

- Each role's **Application Documents** note is brought up to date with the files in its documents folder.
- The **run note** is written, **calibration** is updated, and a **desktop notification** is sent.

## Role folders

Each role is a folder named "Company, Role - Location", where the location is the review's `remote` value ("Remote" when the countries are unclear). It's left off when the title already names it, as in "Frontend Engineer (UK)". The folder holds four notes:

| Note | What's in it |
|---|---|
| `Index` | The role's properties, which the tracker reads, then eligibility, pay, what they do, why it fits, gaps and what to check. Your own notes go here. |
| `Ad` | The advert word for word, as the board gave it, ending with a link to the source. Adverts get edited or taken down, so this is the copy you applied to. |
| `Research` | Mission, values, culture, benefits, what employees say, certifications, news and red flags, with sources. The deep research is added below before you apply. |
| `Application Documents` | Links to the tailored CV, cover letter and anything else in the role's folder in `documents_dir`, as `file://` links on your computer. The pipeline rewrites it, so don't edit it. |

The tailored documents themselves stay outside the vault, in a folder of the same name in `documents_dir`, so the vault doesn't sync large PDFs.

`./rolecrawl migrate` moves role notes from the older one-file layout into folders. Run it without options to see what it would do, then with `--apply`. It backs up the Roles folder first, renames the matching documents folders, and updates links to the old notes across the vault.

## Role properties

Every `Index` note has the same properties in the same order, so the tracker can sort and filter them. The list lives in `PROPERTIES` in `publish.py`.

| Group | Property | Values |
|---|---|---|
| The role | `company`, `role`, `advert`, `source` | The company's own name (from Claude's review), the advert's title and link, and the job board |
| Where | `remote` | Your country, your region, Worldwide or Unclear |
| | `employment` | Permanent full-time or Not stated |
| Pay | `pay_min`, `pay_max` | A year, in your currency, as numbers. A single "up to" figure has no `pay_min` |
| | `pay_basis` | Advertised, Company's other adverts, Reported salaries, Market rate or Unknown |
| | `pay_advertised` | The advert's own wording, or empty |
| Fit | `skills_fit`, `mission`, `confidence` | High, Medium or Low |
| | `years_asked`, `needs_check`, `research` | A number, and two checkboxes |
| Progress | `status`, `listing`, `found`, `posted`, `applied`, `advert_changed` | Status and Open or Closed, then dates |
| Follow-up | `follow_up`, `contact`, `referral`, `why_not` | A date, text, a checkbox and text |
| | `tags` | `job-role` |

Explanations go in the body, not the properties: the note opens with an "Eligibility and pay" section giving the advert's own location, anything to know about travel or terms, and where the pay figures came from.

## Edited adverts (`changes.py`)

Boards can't say what changed, and their posting dates reset when a job is reposted, so the pipeline stores a fingerprint of each advert it reviews: title, location, pay and text, in `fingerprints.json`, in your state folder.

- **A reviewed advert that changes** goes back to Claude. If it now fits, its note says "Advert edited".
- **A tracked role whose advert changes** gets an `advert_changed` date and a purple "Advert changed" pill, and the run note lists it. Reread the advert before applying.

The same advert can appear more than once in a run with slightly different text, so it only counts as changed when none of the copies matches. An advert whose text failed to download is never counted as changed.

## Company research (`research.py`)

- **Light (automatic):** each role a run adds gets its `Research` note: mission, values, culture, benefits, what employees say on Hacker News, Reddit and blogs, certifications such as B Corp (checked against the B Lab directory), news from the last year, and red flags. Every point has a source. The `Index` gets `research: true` and a cyan "Researched" pill. Up to `max_research_per_run` roles a day, within `research_minutes`. The research runs before the notes are saved, so each one is written once: a second write seconds later can leave Obsidian LiveSync with a conflict. A role whose research fails or runs out of time is saved without it.
- **Deep (before drafting):** `./rolecrawl research "<Company>"` adds an "In depth" section to the role's `Research` note: the company in depth, their own words, each must-have against your evidence (Strong, Partial or Gap), possible reasons to want the job for you to confirm, and questions to ask them.

Claude gets web search and page fetching only, with no files, commands or MCP servers, and treats web pages as data. Glassdoor, LinkedIn and Indeed are left out because their terms ban bots. Research can be wrong: check anything you'll rely on.

## Calibration (`calibrate.py`)

Each run rewrites `Calibration.md` in the tracker folder. It compares Claude's ratings with what you did:

- **Agreement:** how many pipeline-added roles you went ahead with, by Claude's confidence, and your reasons for passing (`why_not`).
- **Cut-off:** if you pass on most Medium-fit roles, set `tracker_min_fit` back to High.
- **Outcomes:** interviews by skills fit, once you have five decided applications in a band. Roles still waiting aren't counted as failures.
- **Blockers:** the gaps that rule out the most adverts, such as backend work, seniority or testing. These are worth learning, or worth checking the rules against.

Rates are only shown from five roles up. It never changes a rule by itself.

## Closed roles (`liveness.py`)

Each run looks for every Shortlisted or Ready to apply role on its company's board. If the board answered and the job wasn't there on two runs in a row, the note's `listing` property becomes **Closed** (a red pill). A board that doesn't answer never counts, so a network blip can't close a role. Applied roles aren't checked, and neither are Workday roles: Workday boards are searched rather than listed in full, so a missing role doesn't prove it closed.

## Files

```
~/Projects/rolecrawl/
  rolecrawl           the launcher: ./rolecrawl <command> (./rolecrawl alone lists them)
  README.md, docs/    this documentation
  pyproject.toml      project metadata, the rolecrawl command, and the Ruff and mypy settings
  AGENTS.md           conventions and boundaries for coding agents
  src/rolecrawl/      the code, one package (the src layout), and the files it ships with:
    config.example.toml   the settings template; yours is ~/.config/rolecrawl/config.toml
    config.schema.json    the settings' schema, for editors (both made from settings.py)
    prompts/          what Claude is asked, one Markdown file each (see docs/customising.md)
    data/             companies.json (the starting list of company job boards, the same for
                      everyone), and places.toml, tools.toml and gap-labels.toml (see docs/customising.md)
    templates/        files copied out for you: Evidence.md and the tracker's CSS
    systemd/          the run's service and the failure alert; ./rolecrawl schedule writes the timer
    cli.py            the commands, each mapped to a module's main()
    settings.py       every setting's meaning and default, and the check that runs on load
    init.py, schedule.py   setup, and the timer from run_days and run_times
    run.py            stages 0 to 5 and the follow-up checks
    discover.py       stage 0: company discovery, started by run.py when due
    collect.py, gate.py, review.py, pay.py, publish.py   one module per stage
    direct.py         employers' own postings, and coverage
    changes.py        edited advert detection
    research.py       company research, light and deep
    roles.py          the role folder layout: Index, Ad, Research and Application Documents
    places.py         countries, regions and currencies, from data/places.toml
    files.py          the editable files: your copies, prompts, and writing config.toml
    liveness.py       the closed-role check
    calibrate.py      Calibration.md
    tracker.py        the Obsidian tracker (.base), its CSS snippet and property types
    check_docs.py     stage 8; verify_claims.py is its claim check
    migrate.py        one-file role notes into folders
    llm.py            Claude, through Claude Code or the API
    common.py         paths, logging, HTTP, text cleaning and state helpers
  scripts/            developer tooling: the commit-message check, and build_reference.py
  tests/              unittest suite, the golden adverts (golden.json) and the test settings (config.toml)
~/.config/rolecrawl/          your settings (config.toml) and copies of shipped files
~/.local/share/rolecrawl/     worth backing up: companies.json (the boards your runs found),
                                      reviews/<date>_reviewed.json (Claude's verdicts), market_pay.json,
                                      standardise_overrides.json, backups/
~/.local/state/rolecrawl/     history between runs: seen.json, fingerprints.json,
                                      source_health.json, board_only.json, registry_status.json and the
                                      rest, and logs/ (pipeline.log, discover.log)
~/.cache/rolecrawl/           safe to delete: listings/ (each day's listings and discards,
                                      deleted after keep_run_files_days) and registry.json
<vault>/<tracker_folder>/
  Job search tracker.base   the tracker (Pipeline, Open roles, Applied, Follow up, All roles)
  Calibration.md            how Claude's ratings compare with your decisions
  Roles/<Company>, <Role> - <Location>/
    Index.md, Ad.md, Research.md, Application Documents.md
  Runs/                     one note per run
<documents_dir>/<Company>, <Role> - <Location>/   the tailored CV, cover letter and form answers for each role
```
