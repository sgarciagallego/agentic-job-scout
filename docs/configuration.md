# Configuration

Every setting lives in `config.json`, which is kept out of git. `./scout init` writes it for you from `config.example.json` and your answers; to write it by hand, copy `config.example.json` and replace everything in [square brackets]. For setup and daily use, see the [README](../README.md).

## Mistakes are caught, not ignored

Every run checks `config.json` before it does anything (`settings.py`). A misspelt key, a number in quotes, a broken pattern or a placeholder left in stops the run with a list of what to fix, for example:

```
config.json needs fixing before the pipeline can run:
  - salary_flor: not a setting; did you mean 'salary_floor'?
  - tracker_min_fit: 'medium' isn't an option; did you mean 'Medium'?
```

`./scout init` runs the same check without starting a run. Leave a setting out and it takes the default shown in its table. Keys starting with `_` are notes for people and are ignored.

After changing a search rule, run `python3 -m unittest` if you've changed the code too, and read the next run note's "Check the rules" list.

## Word lists

The search rules are lists of plain words and phrases, not regular expressions:

| You write | It matches | It doesn't match |
|---|---|---|
| `"java"` | Java, java | JavaScript (whole words only) |
| `"front end"` | front end, front-end, frontend | |
| `"next.js"` | Next.js, NextJS | |
| `"engineer*"` | engineer, engineers, engineering | |
| `"accessibility or wcag"` | either, counted as one entry | |
| `"re:\\bgo\\b"` | a regular expression, for anything the rest can't say | |

Case never matters. Inside JSON, a backslash is written twice, which is why the `re:` example shows `\\b`.

## About you

| Key | Default | What it does |
|---|---|---|
| `applicant_name` | required | Your full name, as on your CV. CV and cover letter file names start with it. |
| `first_name` | first word of `applicant_name` | How the prompts address you. |
| `candidate` | required | You in one line, for Claude: "a frontend engineer in Leeds". |
| `field` | `software engineering` | The kind of work you do. A job whose core isn't this is rated Low. |
| `outside_field` | none | Disciplines outside your field, such as "native mobile" or "data engineering". A must-have in one of them is a hard gap. |

## Where you live and what you'll take

| Key | Default | What it does |
|---|---|---|
| `country` | `United Kingdom` | Where you live. It sets which places count as reachable and the job feeds' country filters. The countries known are in `places.py`. |
| `currency` | your country's own | The currency for pay, such as `GBP` or `EUR`. |
| `salary_floor` | `0` (no floor) | Drops adverts whose stated pay tops out below this, a year, in your currency. Adverts with no pay pass. Foreign pay is converted at rough built-in rates. |
| `fx_to_usd` | built in | Overrides for those rates, in US dollars per unit: `{"GBP": 1.27}`. |
| `employment` | `permanent full-time only` | What employment you accept, in words, for Claude. |
| `locations_ok`, `locations_blocked` | worked out from `country` | Places that count as reachable, and places that rule a listing out when they're the only ones named. Leave them empty unless the defaults get something wrong. |

## What to search for

| Key | Default | What it does |
|---|---|---|
| `job_titles` | required | A title must contain one of these to be considered. |
| `title_exclude` | none | A title containing any of these is dropped: seniority, internships, contract work and so on. |
| `core_titles` | none | Titles that plainly name your speciality. These only get `core_title_exclude`, so "Frontend Platform Engineer" isn't dropped for "platform". |
| `core_title_exclude` | none | The narrower exclusions for `core_titles`. |
| `search_terms` | required | What job feeds and search sites are asked for. Your job titles are a good start. |
| `advert_must_mention` | none | Every advert over 300 characters must mention one of these, such as your main language. Empty means no check. |
| `boost_keywords` | none | Adverts mentioning more of these are reviewed first. Each entry counts once. |
| `off_stack_must_haves` | none | Skills you don't have. These are matched exactly, capitals included, so "Go" isn't found in "go deep". |
| `max_off_stack_terms` | `1` | How many of those an advert's requirements may name before it's dropped. Only requirement lines count, not nice-to-haves. |
| `max_age_days` | `180` | Adverts open longer than this go to the back of the review queue. |
| `never` | none | Kinds of role Claude must always leave out, in words. |

## How Claude reviews

| Key | Default | What it does |
|---|---|---|
| `strengths` | required | Your proven strengths. High fit means the core of the job is these. |
| `adjacent_stack` | none | Tools close to your stack. Requiring one is a soft gap (Medium), not a hard one. |
| `mission_rule` | mission only breaks ties | How much the company's mission counts. |
| `claude_backend` | `claude-code` | `claude-code` runs `claude -p` on your Claude plan, with no key. `api` uses the Anthropic API with `ANTHROPIC_API_KEY`, billed per token (see the README). |
| `review_model` | `sonnet` | `sonnet`, `opus`, `haiku` or a full model ID. |
| `review_effort` | model default | API only: `low`, `medium`, `high`, `xhigh` or `max`. |
| `max_reviews_per_run` | `100` | Reviews in one run, about 5 minutes. Listings over the cap are reviewed first next time. |
| `tracker_min_fit` | `Medium` | The lowest skills fit added to the tracker: `High` or `Medium`. |

## Company research

| Key | Default | What it does |
|---|---|---|
| `max_research_per_run` | `10` | New roles that get light company research in one run. |
| `research_minutes` | `12` | Time allowed for that research. |
| `research_model`, `research_effort` | review's | The model and effort for research. |

## Files and folders

| Key | Default | What it does |
|---|---|---|
| `vault` | required | Your Obsidian vault, or any folder for the notes. |
| `tracker_folder` | `Job Scout` | The tracker's folder inside the vault. It holds the tracker, `Calibration.md`, `Roles/` and `Runs/`. |
| `evidence_file` | required | `Evidence.md`: what Claude checks your skills against, and what the claim check trusts. |
| `master_cv` | none | Your full master CV, which tailored CVs start from. The claim check trusts what's in it. |
| `documents_dir` | none | Where tailored CVs, cover letters and form answers go, one folder per role, named like the role's folder in the vault. Empty if you don't keep them. |

Paths can start with `~` for your home folder.

## When it runs

| Key | Default | What it does |
|---|---|---|
| `run_days` | `daily` | `daily`, `weekdays`, or a list such as `["Mon", "Thu"]`. |
| `run_times` | `["07:00"]` | Times of day, 24-hour. Several mean several runs a day. |
| `discover_every_days` | `1` | Look for new companies at the start of a run every this many days. `0` turns discovery off. |

After changing `run_days` or `run_times`, run `./scout schedule` so the timer matches.

## Checks on your CV and cover letter

| Key | Default | What it does |
|---|---|---|
| `cv_pages`, `letter_pages` | `2`, `1` | Pages each document must have. |
| `locale` | `en-GB` | Spelling for the cover letter prose check. |
| `signature_phrases` | none | Phrases you use on purpose, so the prose check doesn't flag them. |
| `doc_bans` | a `[TODO` check | Things a CV or letter must never contain. |
| `claim_rules` | none | Claims a CV or letter must never make. |

Each `doc_bans` or `claim_rules` entry has a `message` and either `words` (a word list) or `pattern` (a regular expression):

```json
"claim_rules": [
  {"words": ["Kubernetes"], "message": "names Kubernetes, which you've only tried", "skip_if_gap": true},
  {"pattern": "—", "message": "contains an em dash"}
]
```

Optional fields: `"level": "warn"` makes it a warning to reread instead of a failure; `"skip_if_gap": true` allows it in a sentence that admits a gap ("I haven't used Kubernetes"); `"in": "CV"` or `"in": "Cover letter"` checks one document only (`doc_bans`).

## Extra sources

`watchlist` lists companies to check every run, whatever careers site they use:

```json
"watchlist": [
  {"name": "Example Ltd", "careers_url": "https://example.com/careers"}
]
```

A `careers_url` on a supported ATS (Ashby, Greenhouse, Lever, Workable, Recruitee, Pinpoint, Personio, Workday) is read as that board. Any other page is read for schema.org `JobPosting` markup. If a company's page has neither, the pipeline can't see its jobs.

`manual_check` lists careers pages the pipeline can't read. The run note links them every day so they're checked on purpose:

```json
"manual_check": [
  {"name": "Example Ltd", "url": "https://example.com/jobs", "note": "search for your title"}
]
```

## Housekeeping

| Key | Default | What it does |
|---|---|---|
| `keep_run_files_days` | `7` | Days to keep each run's raw listings and discards. Claude's verdicts are kept for calibration. |

## Updating an older config.json

Older versions used other names: `salary_floor_gbp`, `title_include`, `frontend_title`, `title_exclude_frontend`, `fx_to_gbp`, `roles_folder`, `runs_folder`, `career_dir` and `applications_folder`. A run stops if it finds them. `./scout init` lists each change, keeps a dated copy of the old file, and rewrites it. Old regular expressions are kept as `re:` entries, so the search works exactly as before; swap them for plain words whenever you like.

## data/companies.json

The company job boards each run reads in full, as `{"ats": "ashby", "slug": "example"}`. Discovery adds to it; you can add a board by hand.

The slug is the part of the careers URL after `jobs.ashbyhq.com/`, `boards.greenhouse.io/`, `jobs.lever.co/` or `apply.workable.com/`, or before `.pinpointhq.com`, `.jobs.personio.de`, `.teamtailor.com`, `.breezy.hr` or `.recruitee.com`. A Workday slug is `tenant/wdN/site`, from `tenant.wdN.myworkdayjobs.com/site`.
