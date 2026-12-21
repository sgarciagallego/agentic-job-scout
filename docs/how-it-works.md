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

- **The company job boards on your list** (1,313 to start, more as discovery finds them): Greenhouse (with pay ranges), Ashby, Lever (including EU boards), Workable, Recruitee, Personio, SmartRecruiters, Pinpoint, Teamtailor, Breezy, and Workday (searched for your `search_terms`, because Workday boards can't be listed in full).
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

Claude also rates how well the employer matches your `personal_values` (a tiebreaker only), gives where the work is done and any closing date, names the gaps, says how confident it is, and says what would change its mind.

## 4. Pay (`pay.py`)

In order: the advertised pay; the same company's other adverts that state pay; and, where published salary data covers your country and currency, the market rate for that kind of role. So far that is the UK in pounds, from ITJobsWatch (permanent adverts, last six months, by the title and its seniority). `data/market-pay.toml` lists which of its pages fits which titles, for some twenty kinds of role, and you can add your own ([customising](customising.md)). A page built from fewer than 20 salaries is left out, and anywhere else a role with no pay data stays "Unknown". Other currencies are converted to yours at rough built-in rates. The note stores the range as numbers (`pay_min`, `pay_max`), says where it came from (`pay_basis`), and explains it under "Before you apply" in the note. The tracker shows it as "£60k to £85k", in your currency's symbol, with "(market)" after market figures.

## 5. Publish (`publish.py`, `research.py`)

Each new eligible role at or above `tracker_min_fit` is researched first. The research looks for where the employer hires, on its own careers page and on the same role elsewhere, because that is often where "US only" is written. A role it finds closed to your country is left out and listed in the run note with the finding.

Every other role gets its own folder in `Roles/` (see [Role folders](#role-folders)), with status Shortlisted. Folders that already exist are never overwritten. Then:

- Each role's **Application** note is brought up to date with the documents saved for it.
- The **run note** is written, **calibration** is updated, and a **desktop notification** is sent.

## Role folders

Each role is a folder named "Company, Role - Location", where the location is your country, your region or Worldwide. It's left off when the advert doesn't say which countries it's open to, or when the title already names it, as in "Frontend Engineer (UK)". The folder holds four notes, each with one job:

| Note | What's in it |
|---|---|
| `Index` | The role's properties, which the tracker reads, then Summary, Fit, Gaps, Before you apply and My notes. |
| `Ad` | The advert word for word, and nothing else. Adverts get edited or taken down, so this is the copy you applied to. Its link, source and copy date are properties. |
| `Company` | One profile of the employer: Mission, Values, Culture, Benefits, What employees say, Certifications, Recent news, Red flags, Where they hire and Sources. |
| `Application` | What you need to apply: What they want most, Must-haves against the evidence, Gaps for the letter, Their words, Who to address and tone, Reasons to want this job, How the letter could open, Questions to ask them, Documents and Log. |

Every role has the same sections in the same order, with "Not found" or "Not prepared yet" where there is nothing, so you always know where to look. Each fact has one home:

| Kind of fact | Where it lives |
|---|---|
| A value the tracker sorts or filters by (location, pay, ratings, dates, status) | A property of `Index` |
| Why a value is what it is | The body of `Index` |
| Anything about the employer | `Company` |
| Anything about applying | `Application` |

The pipeline never writes below `Index`'s "My notes" heading: that part is yours. The daily run fills `Company` from the light research, and the research before an application replaces it with a deeper one.

The tailored CV and cover letter are saved in the role's own folder, beside its notes, so they sync with the vault and open on any device. Set `documents_dir` to keep them in a folder of the same name outside the vault instead.

### Older layouts

| From | To | How |
|---|---|---|
| One note per role | A folder per role | `./rolecrawl migrate` shows what it would do; `--apply` does it |
| `Research` and `Application Documents` notes, and the `skills_fit`, `remote` and `mission` properties | `Company` and `Application` notes, and `skills`, `location` and `values` | `./rolecrawl init` offers it |

Both copy the Roles folder to `backups/` in your data folder first. `./rolecrawl init` keeps anything you wrote in an `Index` under "My notes", and every other command stops until the conversion is done. It can't rate `values` for roles reviewed before the rating existed, so those stay empty.

## Role properties

Every `Index` note has the same properties in the same order, so the tracker can sort and filter them. The list lives in `PROPERTIES` in `publish.py`.

| Group | Property | Values |
|---|---|---|
| The role | `company`, `role`, `advert`, `source` | The company's own name (from Claude's review), the advert's title and link, and the job board |
| Where | `location` | Where the work is done, in a few words: "Remote, UK", "Remote, country not stated", "Hybrid, London, 2 days a week" |
| | `employment` | Permanent full-time or Not stated |
| Pay | `pay_min`, `pay_max` | A year, in your currency, as numbers. A single "up to" figure has no `pay_min` |
| | `pay_basis` | Advertised, Company's other adverts, Reported salaries, Market rate or Unknown |
| | `pay_advertised` | The advert's own wording, or empty |
| Fit | `skills`, `values`, `confidence` | High, Medium or Low |
| | `years_asked`, `needs_check`, `research` | A number, and two checkboxes. `research` is ticked once the role has been researched in depth |
| Progress | `status`, `listing` | The board's column, and Open or Closed |
| | `found`, `posted`, `closes`, `applied`, `advert_changed` | Dates. `closes` is the closing date, when the advert or its job board gives one |
| Follow-up | `follow_up`, `contact`, `referral`, `why_not` | A date, text, a checkbox and text |
| | `tags` | `job-role` |

`values` rates how well the employer matches your `personal_values`. The review rates it from the advert, and the light research, which has read the company's own pages, replaces that rating when it finds enough to say.

## The board (`tracker.py`)

The Pipeline view is a board with a column per status. A card shows only what decides your next move:

| On the card | From | Shows |
|---|---|---|
| Company and role | `company`, `role` | A link to the role's `Index` |
| Skills | `skills` | High, Medium or Low, coloured by rating |
| Values | `values` | High, Medium or Low, coloured by rating, or a dash for a role not rated yet |
| Location | `location` | "Remote, UK" |
| Listing | `listing` | Open or Closed |
| Due | `closes` | "Closes 14 Jan", orange inside a week and red once passed. "None stated" when the advert and its job board give no closing date, which is most of them |
| Pay | `pay_min`, `pay_max` | "£60k to £85k", "(market)" after a market estimate, or "Pay unknown" |

Obsidian prints each field's name above its value on a card, and a dash where there is none. "Needs a look" and "Advert changed" are in the table views, under "To check".

## Edited adverts (`changes.py`)

Boards can't say what changed, and their posting dates reset when a job is reposted, so the pipeline stores a fingerprint of each advert it reviews: title, location, pay and text, in `fingerprints.json`, in your state folder.

- **A reviewed advert that changes** goes back to Claude. If it now fits, its note says "Advert edited".
- **A tracked role whose advert changes** gets an `advert_changed` date and a purple "Advert changed" pill, and the run note lists it. Reread the advert before applying.

The same advert can appear more than once in a run with slightly different text, so it only counts as changed when none of the copies matches. An advert whose text failed to download is never counted as changed.

## Company research (`research.py`)

- **Light (automatic):** each role a run adds gets its `Company` note: mission, values, culture, benefits, what employees say on Hacker News, Reddit and blogs, certifications such as B Corp (checked against the B Lab directory), news from the last year, red flags and where the employer hires. Every point has a source. It also rates the employer against your `personal_values`. Up to `max_research_per_run` roles a day, within `research_minutes`. The research runs before the notes are saved, so each one is written once: a second write seconds later can leave Obsidian LiveSync with a conflict. A role whose research fails or runs out of time is saved without it.
- **Deep (before drafting):** `./rolecrawl research "<Company>"` rewrites the role's `Company` note in more depth and fills its `Application` note:

  | Section | What it gives you |
  |---|---|
  | What they want most | The four to six things the employer most wants, ranked, each with your best evidence. It reads the duties and the team's problem as well as the requirements list, because what the job is for often isn't in the list |
  | Must-haves against the evidence | Every other stated requirement, rated Strong, Partial or Gap |
  | Gaps for the letter | A sentence for each gap worth naming, and the nice-to-haves to leave out |
  | Their words | The company's own phrases, quoted with sources, for you to read |
  | Who to address and tone | A name only when the advert gives one, and how formal to be |
  | Reasons to want this job | Concrete facts about the product or the team's problem, tied to your own work or interests, for you to check |
  | How the letter could open | Two drafts of the first paragraph |
  | Questions to ask them | For the interview |

  It ticks `research` on the role's `Index` and adds a line to the `Application` note's Log.

Claude gets web search and page fetching only, with no files, commands or MCP servers, and treats web pages as data. Glassdoor, LinkedIn and Indeed are blocked, because their terms ban bots: on the API both tools refuse them, and in Claude Code page fetching refuses them and their subdomains (its search can't be filtered, so one may appear in results but can't be read). Research can be wrong: check anything you'll rely on.

## The watcher (`watch.py`)

`./rolecrawl watch` is what makes the board do things. Dragging a card to another column in Obsidian rewrites the `status` property of that role's `Index` note, and the watcher reads every `Index` note's status every two seconds:

| Status it finds | What it does |
|---|---|
| Generate | Sets Drafting, then drafts the role ([Drafting](#drafting-draftpy)). Up to `draft_workers` roles at once |
| Not applying | After a minute, so a slip can be dragged back, moves the role's folder to `Archive/`, beside `Roles/`. `./rolecrawl restore "<Company>"` brings it back, as Shortlisted |
| Drafting, when it starts | Sets Generate again: a watcher stopped mid-draft left it there |
| Any other status, with a draft's HTML newer than its PDF | Prints the PDF again, runs the checks and logs the result: you edited the draft |

Four rules keep it safe beside a sync tool and beside you:

- A note changed in the last three seconds is left for the next look, so a sync has finished writing it.
- A status is only changed if it is still the one the work started from. If you move a card while it's drafting, your move stays.
- A draft writes new files and its own `Application` note. It never rewrites an `Index` body.
- Each card is handled on its own. A note that can't be read is reported once and skipped, and the container's health check fails while any card is being skipped.

It polls rather than listening for file events. With a few dozen small notes that costs nothing, it behaves the same on every file system and inside a container, and it can't miss a note written into a folder made a moment before, which event watchers are known to do.

Archived roles are off the board because the tracker only reads `Roles/`. They are still read for two things: the gate treats them as known, so a role you passed on isn't added again when its advert is edited, and the calibration report counts them.

On a desktop, `./rolecrawl schedule` installs it as `rolecrawl-watch.service`, a systemd user service that starts when you log in and starts again if it stops with an error. With `--runs`, the watcher also starts the daily run at each of `run_times` on `run_days`, for a machine with no systemd timer, such as a container. A run missed while the watcher was off is caught up once, the same day. Don't use `--runs` and `./rolecrawl schedule` on the same machine.

## Drafting (`draft.py`)

See [docs/applications.md](applications.md) for the steps and what goes in a letter. How it's built:

- **One role at a time, from the whole advert.** Each draft is its own request, given the full `Ad` note, the `Application` note's prepared sections, the company's profile, `Evidence.md`, the master CV, your own words, your `writing_guides`, and anything you wrote under "My notes" in the role's `Index`. What is the same for every role (evidence, master CV, guides) is sent first so the API can cache it.
- **The letter is content, the page is code.** Claude returns the greeting, paragraphs and sign-off. `draft.py` puts them in a page built from your master CV's header and styles, so every letter looks like your CV and no draft can break the layout.
- **The CV is chosen from the master.** Claude returns the sections after the header. A page element it was told to leave out (`<script>`, `<style>`) stops the draft.
- **Checked by a separate reading.** After the usual checks, a second request, which didn't write the letter, says whether each of the top three wants is answered. Failures go back to the writer, and only the document that failed is written again.
- **PDFs** are printed by headless Chromium (`render.py`). Values in `secrets_file` are filled in on the way, in a private temporary copy.

## Spend (`llm.py`)

On the `api` backend every answer's token counts are priced from `data/models.toml` and added to `usage.json`, in your state folder, by month. Two things stop a run cleanly instead of failing one advert at a time:

| What happens | Result |
|---|---|
| The month's total reaches `monthly_budget` | Every further call is refused until next month |
| Anthropic answers that the account is out of credit or over its own spend limit | The same |

A run stopped this way before any role is added remembers nothing as seen, so the next run with credit reviews the same adverts. `Status.md` shows the month's total after each run. The total is this program's own count: set a spend limit in the Claude Console as well, which also covers anything else using the key.

The prices in `data/models.toml` are a copy, dated in the file. Change your own copy when a price moves ([docs/customising.md](customising.md)).

## Alerts (`notify.py`)

You hear about something once, when it needs you, and never once for each advert or card:

| What happened | Alert | What the pipeline does |
|---|---|---|
| A run stopped (no network, settings to fix, Claude can't be reached) | "The run stopped", with the reason | Nothing is remembered as seen, so the next run covers the same adverts |
| A draft failed its checks after three attempts, or couldn't be finished | "A draft needs you", with the first failure | The card moves to Draft failed; the role's `Application` note has the rest |
| Claude can't be reached while drafting: not signed in, a usage limit, the month's budget | "Drafting is waiting", once | Each card goes back to Generate, and drafting pauses for 30 minutes before trying one again |
| A role's `Index` can't be read | "A card is being skipped", once for that card | Every other card carries on |

They go to `notify_url` and to a desktop notification where `notify-send` exists. Neither can stop the pipeline.

Two things tell you when no alert can. `Status.md`, beside the tracker, shows the last run that finished, the last attempt if it stopped and why, that the watcher is running, and which roles are being drafted or why drafting is waiting. It is rewritten only when one of those changes. And `heartbeat_url` is fetched after every run that finishes, with `/fail` added after one that stops, so a monitoring service such as [Healthchecks.io](https://healthchecks.io/docs/http_api/) can tell you when the runs themselves have stopped, which nothing running here can report.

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
  Dockerfile          the image for running on a server (docs/deployment.md)
  deploy/             the compose file, .env example and documents server config for that
  AGENTS.md           conventions and boundaries for coding agents
  src/rolecrawl/      the code, one package (the src layout), and the files it ships with:
    config.example.toml   the settings template; yours is ~/.config/rolecrawl/config.toml
    config.schema.json    the settings' schema, for editors (both made from settings.py)
    prompts/          what Claude is asked, one Markdown file each (see docs/customising.md)
    data/             companies.json (the starting list of company job boards, the same for
                      everyone), and places.toml, tools.toml, gap-labels.toml and models.toml
                      (see docs/customising.md)
    templates/        files copied out for you: Evidence.md, a master CV and the tracker's CSS
    systemd/          the run's service, the board watcher's service and the failure alert;
                      ./rolecrawl schedule writes the timer
    cli.py            the commands, each mapped to a module's main()
    settings.py       every setting's meaning and default, and the check that runs on load
    init.py, schedule.py   setup, and the timer from run_days and run_times
    run.py            stages 0 to 5 and the follow-up checks
    discover.py       stage 0: company discovery, started by run.py when due
    collect.py, gate.py, review.py, pay.py, publish.py   one module per stage
    direct.py         employers' own postings, and coverage
    changes.py        edited advert detection
    research.py       company research, light and deep
    roles.py          the role folder layout: Index, Ad, Company and Application
    restructure.py    brings role folders from an older layout to that one
    places.py         countries, regions and currencies, from data/places.toml
    files.py          the editable files: your copies, prompts, and writing config.toml
    liveness.py       the closed-role check
    calibrate.py      Calibration.md
    tracker.py        the Obsidian tracker (.base), its CSS snippet and property types
    watch.py          acts when you move a card on the board
    draft.py          stage 7: the CV and cover letter; render.py prints them to PDF
    check_docs.py     stage 8; verify_claims.py is its claim check
    notify.py         failure alerts
    migrate.py        one-file role notes into folders
    llm.py            Claude, through Claude Code or the API, and what the API calls cost
    common.py         paths, logging, HTTP, text cleaning and state helpers
  scripts/            developer tooling: the commit-message check, and build_reference.py
  tests/              unittest suite, the golden adverts (golden.json) and the test settings (config.toml)
~/.config/rolecrawl/          your settings (config.toml) and copies of shipped files
~/.local/share/rolecrawl/     worth backing up: companies.json (the boards your runs found),
                                      reviews/<date>_reviewed.json (Claude's verdicts), market_pay.json,
                                      standardise_overrides.json, backups/
~/.local/state/rolecrawl/     history between runs: seen.json, fingerprints.json,
                                      source_health.json, board_only.json, registry_status.json and the
                                      rest, usage.json (API spend by month), and logs/ (pipeline.log,
                                      discover.log)
~/.cache/rolecrawl/           safe to delete: listings/ (each day's listings and discards,
                                      deleted after keep_run_files_days) and registry.json
<vault>/<tracker_folder>/
  Job search tracker.base   the tracker (Pipeline, Open roles, Applied, Follow up, All roles)
  Calibration.md            how Claude's ratings compare with your decisions
  Status.md                 when the last run finished, and the month's API spend
  Roles/<Company>, <Role> - <Location>/
    Index.md, Ad.md, Company.md, Application.md, and the tailored CV and cover letter
  Archive/                  the roles you moved to Not applying, in the same layout
  Runs/                     one note per run
<documents_dir>/<Company>, <Role> - <Location>/   the tailored documents instead, if you set documents_dir
```
