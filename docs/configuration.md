# Configuration

Every setting lives in `config.json`, which is kept out of git; start from `config.example.json`. Set `JOB_SCOUT_CONFIG` to use another file (the tests fall back to the example when there's no `config.json`). Keys starting with `_` are notes for people and are ignored by the code. For setup and daily use, see the [README](../README.md).

After changing a rule or the review prompt, run `python3 -m unittest` and `JOB_PIPELINE_REVIEW=1 python3 -m unittest`.

## Search rules

| Key | What it does |
|---|---|
| `salary_floor_gbp` | Drops adverts whose stated pay tops out below this (60000). Adverts with no pay pass. |
| `fx_to_gbp` | Rough USD and EUR rates, used only to check foreign pay ranges against the floor. Update them now and then. |
| `employment` | What counts as acceptable employment, given to Claude: permanent full-time only. |
| `title_include` | Regular expression a title must match to count as frontend or web work. |
| `title_exclude` | Regular expression that drops a title (seniority, mobile, backend, design engineer and so on). |
| `frontend_title` | Regular expression for titles that plainly say frontend or React. These only get `title_exclude_frontend`. |
| `title_exclude_frontend` | The narrower exclusions for those titles, so "Frontend Platform Engineer" isn't dropped for "platform". |
| `locations_ok` | Places that count as reachable from the UK, such as UK, Europe, EMEA and Worldwide (the EU alone doesn't count: the UK isn't in it). "Remote" alone passes, but a remote role that names only another place ("France (remote)") is dropped as "remote elsewhere". |
| `locations_blocked` | Places that drop a listing when they're the only ones named, such as US, Canada and APAC. |
| `advert_must_mention` | Regular expression every advert over 300 characters must match (React or Next.js). |
| `off_stack_must_haves` | Languages and frameworks that are a hard gap when required: Vue, Angular, Svelte, PHP, Python and so on. |
| `max_off_stack_terms` | How many of those a listing's requirement lines may name before the gate drops it (1). |
| `max_age_days` | Adverts open longer than this go to the end of the review queue (180). |

## Review

| Key | What it does |
|---|---|
| `strengths` | Your proven strengths. High fit means the core of the job is these. |
| `adjacent_stack` | Frameworks built on React and tools around it, treated as a soft gap (Medium). |
| `never` | Roles Claude must exclude whatever the fit: Design Engineer roles, presenting-heavy developer relations, contract work. |
| `mission_rule` | Mission only decides between roles that already fit. |
| `claude_backend` | How the pipeline reaches Claude: `claude-code` (default; `claude -p` on your Claude plan, no key) or `api` (the Anthropic API with `ANTHROPIC_API_KEY`, billed per token; see the README). |
| `review_model` | The Claude model for reviews (`sonnet`). On the API, `sonnet`, `opus` and `haiku` mean the current models (`claude-sonnet-5-5` and so on); a full model ID also works. |
| `review_effort` | Optional, API only: `low`, `medium`, `high`, `xhigh` or `max`. Leave it out for the model's default. |
| `max_reviews_per_run` | Reviews a day (100, about 5 minutes). They use your Claude plan; listings over the cap are reviewed first the next day. |
| `tracker_min_fit` | The lowest skills fit added to the tracker (`Medium`). Set `High` to add only High. |
| `evidence_file` | What Claude checks skills against (`Profile/Evidence.md`). |

## Research and housekeeping

| Key | What it does |
|---|---|
| `max_research_per_run` | New roles that get light company research each day (10). |
| `research_minutes` | Time allowed for that research in one run (12). |
| `research_model`, `research_effort` | Optional: the model and effort for company research. They default to `review_model` and the model's default effort. |
| `keep_run_files_days` | Days to keep daily listings and discards files (7). Verdicts are kept for calibration. |

## Check by hand

`manual_check` lists careers pages the pipeline can't read, such as sites built in JavaScript with no job feed. The run note links them every day so they're checked on purpose:

```json
"manual_check": [
  {"name": "Example Ltd", "url": "https://example.com/jobs", "note": "search for frontend"}
]
```

## Watchlist

`watchlist` is a list of companies to check every run, whatever careers site they use:

```json
"watchlist": [
  {"name": "Example Ltd", "careers_url": "https://example.com/careers"}
]
```

A `careers_url` on a supported ATS (Ashby, Greenhouse, Lever, Workable, Recruitee, Pinpoint, Personio, Workday) is read as that board. Any other page is read for schema.org `JobPosting` markup. If a company's page has neither, the pipeline can't see its jobs: check the page by hand.

## Paths and names

| Key | What it does |
|---|---|
| `vault` | The Obsidian vault (for example `~/Notes`). |
| `roles_folder`, `runs_folder` | Role notes and run notes, relative to the vault. The tracker base is written next to `Roles/`. |
| `career_dir` | The folder holding `Profile/` and `Applications/` (for example `~/Career`). |
| `applications_folder` | Application folders, relative to `career_dir` (`Applications`). |
| `master_cv` | The master CV, relative to `career_dir`, used by the claim check. |
| `applicant_name` | The name at the start of CV and letter file names. |
| `first_name`, `candidate` | How the review and research prompts name and describe you ("Alex", "a UK frontend engineer"). |

## Document bans

`doc_bans` are checks `check_docs.py` runs on the PDF text: each has a `pattern` (a regular expression, case ignored), a `message`, and optionally `"in": "CV"` or `"in": "Cover letter"` to check one document only.

## Claim rules

`claim_rules` is a list of checks `verify_claims.py` runs on every CV and cover letter. Each has a `pattern` (a regular expression), a `message`, and optionally `"level": "warn"` (a warning to reread instead of a failure) or `skip_if_gap: true` (fine in a sentence that admits a gap). Use them for the claims you must never make, such as a tool you've only tried, or wording you always get wrong.

## companies.json

The company job boards the 7am run reads in full, as `{"ats": "ashby", "slug": "wayflyer"}`. Discovery adds to it each morning; you can add a board by hand.

The slug is the part of the careers URL after `jobs.ashbyhq.com/`, `boards.greenhouse.io/`, `jobs.lever.co/` or `apply.workable.com/`, or before `.pinpointhq.com`, `.jobs.personio.de`, `.teamtailor.com`, `.breezy.hr` or `.recruitee.com`. A Workday slug is `tenant/wdN/site`, from `tenant.wdN.myworkdayjobs.com/site`.
