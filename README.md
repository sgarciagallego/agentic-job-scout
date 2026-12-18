# agentic-job-scout

Finds remote UK frontend roles that fit, adds them to the Obsidian tracker, and checks each application before you send it.

You still choose which roles to apply for, and you still press Submit. The pipeline never applies for you.

- [How it works](#how-it-works)
- [Prerequisites](#prerequisites)
- [Quick start](#quick-start)
- [Daily use](#daily-use)
- [Commands](#commands)
- [Configuration](#configuration)
- [Operations](#operations)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [Data sources and terms](#data-sources-and-terms)

More detail lives in `docs/`:

- [`docs/how-it-works.md`](docs/how-it-works.md): each stage, skills fit, discovery, edited adverts, company research, calibration and closed roles.
- [`docs/applications.md`](docs/applications.md): drafting an application, the rules every application follows, and what the checks test.
- [`docs/configuration.md`](docs/configuration.md): every setting in `config.json`.

## How it works

| # | Stage | Who | What happens |
|---|---|---|---|
| 0 | Discover | `discover.py`, 6am | Sweeps about 35,000 company job boards and adds the ones with a matching role to `companies.json`. |
| 1 | Collect | `collect.py`, 7am | Downloads every listing from about 1,900 company boards and nine job feeds. |
| 2 | Gate | `gate.py` | Drops listings that break a hard rule (title, location, contract, pay floor, stack) or were already reviewed. |
| 3 | Review | Claude (`review.py`) | Rates skills fit (High, Medium or Low) and eligibility against `Profile/Evidence.md`. |
| 4 | Pay | `pay.py` | Advertised pay, or an estimate that says what it's based on. |
| 5 | Publish | `publish.py`, `research.py` | Adds eligible High and Medium roles to the tracker as Shortlisted, with sourced company research, and writes a run note. |
| 6 | Choose | You | Drag each card to Ready to apply or Not applying. |
| 7 | Draft | Claude, when asked | Deep company research, then the CV and cover letter. |
| 8 | Check | `check_docs.py` | Page counts, the application rules, and every claim against your evidence. |
| 9 | Submit | You | Apply on the company's site and move the card to Applied. |

Stages 0 to 5 run on their own every morning. See [`docs/how-it-works.md`](docs/how-it-works.md) for each stage in full.

## Prerequisites

You need two things:

- **Python 3.12 or later.** The pipeline uses the standard library only.
- **Claude**, one of two ways:
  - **Claude Code, logged in** (the default). Reviews and research run on your Claude plan (Pro, Max or Team), with no API key and no extra bill.
  - **An Anthropic API key**, billed per token through the Claude Console, separately from any claude.ai plan. Pro includes no API credits.

Optional:

- Linux with systemd, for the daily timers. Without it, run `./run.py` by hand or from cron.
- Obsidian with Bases, to see the role notes as a tracker board. Without it, the notes are plain Markdown in any folder.
- `poppler-utils` (`pdfinfo`, `pdftotext`) and Node.js, for checking CV and cover letter PDFs. `libnotify` for desktop alerts.

## Quick start

Five steps, about five minutes:

1. **Get the code.**

   ```sh
   git clone <this repo> ~/Projects/agentic-job-scout
   cd ~/Projects/agentic-job-scout
   ```

2. **Run the setup.** It asks six questions (press Enter for the defaults), checks your tools, writes `config.json`, creates your folders and an `Evidence.md` to fill in, and offers to install the daily timers.

   ```sh
   ./init.py
   ```

3. **Fill in `Evidence.md`** (in `Profile/` under the folder you chose): your roles, projects, tools and results, with a "Known gaps" section at the end. Claude rates every advert against it, so this is the step that matters most. The template shows the shape.

4. **Set your search** in `config.json`: at least `strengths` (what you're best at), and check `title_include`, `locations_ok` and `salary_floor_gbp`. Every setting is in [`docs/configuration.md`](docs/configuration.md).

5. **Try it.**

   ```sh
   ./run.py --limit 10
   ```

   This reads every job board, applies your rules and has Claude review the top 10. Matches appear as notes in your notes folder, with a run note in `Runs/`. Without `--limit`, it reviews up to `max_reviews_per_run` (100).

For the API instead of Claude Code: `python3 -m venv .venv && .venv/bin/pip install -e '.[api]'`, put `ANTHROPIC_API_KEY=...` in `~/.config/agentic-job-scout/env` (`chmod 600`), answer `api` in the setup, and run the pipeline with `.venv/bin/python`.

In Obsidian, turn on the `job-tracker` CSS snippet (Settings, Appearance) to colour the tracker's status pills. `./tracker.py` rewrites the tracker views if you change them.

It logs each step, then prints `added N roles in Ns`. New roles appear in the tracker's Pipeline view, and a run note appears in `Runs/`.

## Daily use

1. **Each morning** a notification says how many roles were added. Open the tracker's **Pipeline** view.
2. **Read each new note.** Pills show skills fit, "Needs a look" (a soft gap Claude wasn't sure about), "Advert changed" and "Researched".
3. **Drag each card** to Ready to apply or Not applying. When you pass, fill in `why_not`: calibration learns from it.
4. **To apply,** ask Claude Code: "Research and draft the CV and cover letter for <Company, Role>". See [`docs/applications.md`](docs/applications.md).
5. **After you submit,** move the card to Applied and set `applied` and `follow_up` (about three weeks later).
6. **Once a week,** skim a run note's "Check the rules" list for real fits a rule dropped.

Statuses run Shortlisted → Ready to apply → Applied → Interviewing → Offer, with Rejected and Not applying possible at any point. Each status is a column in the Pipeline view, so dragging a card changes it.

### The daily run note

Each run writes `Runs/<date>.md` in the vault:

- **New roles** added to the tracker, and **Borderline** ones (eligible but below `tracker_min_fit`) left out. With the cut-off at Medium, that list is usually empty.
- **Tracked adverts that changed,** and listings **reviewed again after an edit**.
- **Tracked roles:** which Shortlisted or Ready to apply roles have closed.
- **Sources:** how many boards and feeds answered and how many listings each gave. A source that had listings last run and none today is named, because that usually means it moved.
- **Check the rules:** frontend-looking roles a rule dropped. If a real fit is there, the rule in `config.json` is wrong.

### Following up

Role notes have `follow_up` (a date), `contact` and `referral` properties. About three weeks is a sensible default for `follow_up`: shortlisted candidates wait 19 days on average for a first interview. The **Follow up** view lists Applied and Interviewing roles by that date, with an orange pill once it's due. Referrals matter: at Ashby's customers, 40% of referred candidates reach interview against 3% of cold applicants, so note anyone you know at the company in `contact`.

## Commands

Run these from `~/Projects/agentic-job-scout`.

| Command | What it does |
|---|---|
| `./init.py` | Set up, or check an existing setup |
| `./run.py` | A full run now |
| `./run.py --no-review` | Collect and filter only, and list what Claude would review |
| `./run.py --dry-run --limit 5` | Review five, but write nothing |
| `./run.py --from runs/<date>_listings.json` | Rerun on saved listings without collecting |
| `./discover.py --dry-run` | See what discovery would add |
| `./research.py "Acme"` | Deep company research before drafting |
| `./check_docs.py "Acme"` | Check an application's PDFs (any unique part of the folder name) |
| `./verify_claims.py "Acme"` | The claim check on its own |
| `./calibrate.py` | The calibration report now |
| `./tracker.py` | Rewrite the tracker views, CSS snippet and property types |

## Configuration

Your settings live in `config.json`, not in the code. It's kept out of git: a new copy starts from `config.example.json`. The ones you're most likely to change:

| Setting | Now | What it does |
|---|---|---|
| `salary_floor_gbp` | 60000 | Drops adverts whose stated pay tops out below this |
| `tracker_min_fit` | Medium | The lowest skills fit added to the tracker |
| `max_reviews_per_run` | 100 | Claude reviews a day (they use your Claude plan) |
| `max_research_per_run` | 10 | Light company research a day |
| `keep_run_files_days` | 7 | How long daily listings and discards files are kept |
| `fx_to_gbp` | USD 0.79, EUR 0.85 | Rough rates for checking foreign pay against the floor |

Everything else, including titles, locations, off-stack languages, strengths and claim rules, is in [`docs/configuration.md`](docs/configuration.md). What counts as a fit comes from `Profile/Evidence.md`: keep it up to date and the review stays honest.

## Operations

- **Schedule:** discovery at 6am and the run at 7am (`systemd/*.timer`, both `Persistent=true`).
- **Off or asleep at those times:** each runs as soon as the PC wakes or you log in. The run first waits up to 10 minutes for a job board to answer, because Wi-Fi takes a few seconds to come back after sleep.
- **Network problems:** if the run collects nothing, or more than 80% of sources are down, it stops without changing anything.
- **Failures:** a crash or non-zero exit triggers `agentic-job-scout-failed.service`, a critical desktop alert.
- **Logs:** `runs/pipeline.log` and `runs/discover.log`, with timestamps.
- **Disk:** daily listings (about 350 MB) and discards files are deleted after `keep_run_files_days`. Claude's verdicts (`runs/<date>_reviewed.json`) are kept, because calibration reads them all.

```sh
systemctl --user list-timers 'agentic-job-scout*'        # when each runs next
systemctl --user start agentic-job-scout.service         # run now in the background
systemctl --user disable --now agentic-job-scout.timer   # stop the daily runs
tail -50 runs/pipeline.log                          # what the last timed run did
```

## Troubleshooting

| Problem | What to check |
|---|---|
| No notification this morning | `systemctl --user list-timers 'agentic-job-scout*'`, then `tail runs/pipeline.log`. The PC may have been off; the run happens when it wakes. |
| "Job search failed" alert | `tail -50 runs/pipeline.log`. "no network" or "sources down" means it changed nothing and will try again tomorrow. |
| "Some sources or reviews failed" | `grep "review failed" runs/pipeline.log`. Usually an expired Claude login: run `claude` once in a terminal. On the `api` backend, check the key in `~/.config/agentic-job-scout/env` and your Console credit balance. Failed listings aren't remembered, so they're reviewed again the next day. |
| A role you expected never appeared | Search for it in `runs/<date>_discards.jsonl` to see which rule dropped it, or in `runs/<date>_reviewed.json` to see Claude's reason. |
| A role was rejected but should be reviewed again | Remove its URL from `state/seen.json`. |
| Pills don't show in the tracker | Turn the `job-tracker` CSS snippet off and on in Obsidian's Appearance settings. |
| A source keeps returning nothing | The run note names it under "Sources". The company may have moved job board: update its entry in `companies.json`. |

## Development

`runs/`, `state/`, `.venv/` and your `config.json` aren't tracked.

```sh
python3 -m unittest                          # rules and helpers, instant
JOB_PIPELINE_REVIEW=1 python3 -m unittest    # also Claude's verdicts on the golden cases (a minute, uses your login)
ruff check . && ruff format --check .        # lint and format
mypy                                         # type check (settings in pyproject.toml)
```

Git hooks run Ruff, mypy, a JSON check and the tests before each commit, and check the commit message follows [Conventional Commits](https://www.conventionalcommits.org/) (`fix(gate): …`, `feat: …`, `docs: …`). Set them up once:

```sh
sudo dnf install ruff python3-mypy pre-commit   # or: pip install ruff mypy pre-commit
pre-commit install
```

- **Style:** PEP 8 and PEP 257, type hints on public functions, `logging` for diagnostics and `print` only for a command's own output. Ruff's and mypy's settings are in `pyproject.toml`.
- **After changing a rule or the review prompt,** run both test commands.
- **When the pipeline gets a role wrong,** add the listing from `runs/<date>_listings.json` to `tests/golden.json` with `expect_gate` and `expect_review`.
- **To add a company,** add its board to `companies.json` (see [`docs/configuration.md`](docs/configuration.md#companiesjson)).

## Data sources and terms

- **Job boards and feeds:** public APIs and feeds only. LinkedIn, Indeed, Glassdoor and Levels.fyi are never used, because their terms ban bots.
- **Pay:** ITJobsWatch, CC BY-NC-SA, fetched at most once every 30 days and credited in each estimate.
- **Company lists:** the career-ops employer registry (CC BY 4.0) and two public lists, datakit457/ats-company-slugs (CC0) and 7bshiup/ats-career-boards (CC BY 4.0). Full credits are in `discover.py`.

This is a personal tool, not licensed for reuse. If your application PDFs carry anything private, such as a portfolio password, don't upload or share them anywhere except the application itself.
