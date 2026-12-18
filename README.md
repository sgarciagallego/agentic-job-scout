# agentic-job-scout

Finds remote roles that fit your skills, adds them to an Obsidian tracker, and checks each application before you send it.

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
- [Licence](#licence)

More detail lives in `docs/`:

- [`docs/how-it-works.md`](docs/how-it-works.md): each stage, skills fit, discovery, edited adverts, company research, calibration and closed roles.
- [`docs/applications.md`](docs/applications.md): drafting an application, the rules every application follows, and what the checks test.
- [`docs/configuration.md`](docs/configuration.md): every setting in `config.json`, in plain words.

<a id="how-it-works"></a>

## 🏗️ How it works

| # | Stage | Who | What happens |
|---|---|---|---|
| 0 | Discover | `discover.py`, when due | Sweeps about 35,000 company job boards and adds the ones with a matching role to `data/companies.json`. |
| 1 | Collect | `collect.py`, straight after | Downloads every listing from about 1,900 company boards and nine job feeds. |
| 2 | Gate | `gate.py` | Drops listings that break a hard rule (title, location, contract, pay floor, stack) or were already reviewed. |
| 3 | Review | Claude (`review.py`) | Rates skills fit (High, Medium or Low) and eligibility against your `Evidence.md`. |
| 4 | Pay | `pay.py` | Advertised pay, or an estimate that says what it's based on. |
| 5 | Publish | `publish.py`, `research.py` | Gives each eligible High and Medium role a folder in the tracker (its notes, the advert, company research and links to your documents), and writes a run note. |
| 6 | Choose | You | Drag each card to Ready to apply or Not applying. |
| 7 | Draft | Claude, when asked | Deep company research, then the CV and cover letter. |
| 8 | Check | `check_docs.py` | Page counts, the application rules, and every claim against your evidence. |
| 9 | Submit | You | Apply on the company's site and move the card to Applied. |

Stages 0 to 5 run on their own, on the days and at the times you choose. See [`docs/how-it-works.md`](docs/how-it-works.md) for each stage in full.

<a id="prerequisites"></a>

## 📦️ Prerequisites

You need three things:

- **Python 3.12 or later.** The pipeline uses the standard library only, so there's nothing to install with pip.
- **Git,** to get the code and for discovery, which downloads a registry of company job boards.
- **Claude**, one of two ways:
  - **Claude Code, logged in** (the default). Reviews and research run on your Claude plan (Pro, Max or Team), with no API key and no extra bill.
  - **An Anthropic API key**, billed per token through the Claude Console, separately from any claude.ai plan. Pro includes no API credits.

Optional:

- Linux with systemd, for scheduled runs. Without it, `./scout schedule` prints a cron line instead, or run `./scout run` by hand.
- Obsidian with Bases, to see the role notes as a tracker board. Without it, the notes are plain Markdown in any folder.
- `poppler-utils` (`pdfinfo`, `pdftotext`), for checking the page counts and text of your CV and cover letter PDFs.
- `libnotify` (`notify-send`), for a desktop alert after each run.
- Node.js and the technical-storyteller plugin for Claude Code, for an extra prose check on cover letters. Without them that one check is skipped.

<a id="quick-start"></a>

## 🚀 Quick start

Setup takes about five minutes. Filling in your evidence takes longer, and matters most.

1. **Get the code.**

   ```sh
   git clone https://github.com/sgarciagallego/agentic-job-scout.git ~/Projects/agentic-job-scout
   cd ~/Projects/agentic-job-scout
   ```

   Any folder works; the examples below assume this one.

2. **Run the setup.** It asks plain questions (press Enter for the defaults): who you are, where you live, the job titles you want, what you're best at, where your notes, master CV and tailored documents go, and when to run. Then it checks your tools, writes `config.json`, creates your folders and an `Evidence.md` to fill in, and offers to schedule the runs.

   ```sh
   ./scout init
   ```

3. **Fill in `Evidence.md`** (by default `~/Career/Evidence.md`): your roles, projects, skills and results, with a "Known gaps" section at the end. Claude rates every advert against it, so this is the step that matters most. The template shows the shape and says what to write in each part.

4. **Read `config.json` once.** The search rules are lists of plain words, such as `"title_exclude": ["intern", "contract*"]`. Add words that rule out roles you don't want, and the skills you don't have to `off_stack_must_haves`. If you make a mistake, the next run stops and says which setting and why. Every setting is in [`docs/configuration.md`](docs/configuration.md).

5. **Try it.**

   ```sh
   ./scout run --no-discover --limit 10
   ```

   This reads every job board, applies your rules and has Claude review the top 10. Reading the boards takes several minutes and downloads about 350 MB. It logs each step, then prints `added N roles in Ns`. Matches appear as folders in `Roles/` in your tracker folder, with a run note in `Runs/`.

   Without `--limit`, it reviews up to `max_reviews_per_run` (100). Without `--no-discover`, it first spends up to 40 minutes looking for more companies to read.

6. **Schedule it,** if setup didn't already: `./scout schedule`.

For the API instead of Claude Code: `python3 -m venv .venv && .venv/bin/pip install -e '.[api]'`, put `ANTHROPIC_API_KEY=...` in `~/.config/agentic-job-scout/env` (`chmod 600`), answer `api` in the setup, and run commands with `.venv/bin/python scout <command>`.

In Obsidian, open `Job search tracker.base` in your tracker folder, and turn on the `job-tracker` CSS snippet (Settings, Appearance) to colour the status pills. `./scout tracker` rewrites the tracker views if you change them.

<a id="daily-use"></a>

## 🚸 Daily use

1. **After each run** a notification says how many roles were added. Open the tracker's **Pipeline** view.
2. **Read each new role.** Its `Index` note has the fit, pay and gaps; `Ad` has the advert word for word; `Research` has the company's mission, values, culture, benefits and what employees say. Pills show skills fit, "Needs a look" (a soft gap Claude wasn't sure about), "Advert changed" and "Researched".
3. **Drag each card** to Ready to apply or Not applying. When you pass, fill in `why_not`: calibration learns from it.
4. **To apply,** run `./scout research "<Company>"`, then ask Claude Code to draft the CV and cover letter. They're saved in the role's folder in `documents_dir`, and its `Application Documents` note links to them. See [`docs/applications.md`](docs/applications.md).
5. **After you submit,** move the card to Applied and set `applied` and `follow_up` (about three weeks later).
6. **Once a week,** skim a run note's "Check the rules" list for real fits a rule dropped.

Statuses run Shortlisted → Ready to apply → Applied → Interviewing → Offer, with Rejected and Not applying possible at any point. Each status is a column in the Pipeline view, so dragging a card changes it.

### The run note

Each run writes `Runs/<date>.md` in the tracker folder:

- **New roles** added to the tracker, and **Borderline** ones (eligible but below `tracker_min_fit`) left out. With the cut-off at Medium, that list is usually empty.
- **Tracked adverts that changed,** and listings **reviewed again after an edit**.
- **Tracked roles:** which Shortlisted or Ready to apply roles have closed.
- **Sources:** how many boards and feeds answered and how many listings each gave. A source that had listings last run and none today is named, because that usually means it moved.
- **Check the rules:** roles with titles like yours that a rule dropped. If a real fit is there, the rule in `config.json` is wrong.

### Following up

Role notes have `follow_up` (a date), `contact` and `referral` properties. About three weeks is a sensible default for `follow_up`: shortlisted candidates wait 19 days on average for a first interview. The **Follow up** view lists Applied and Interviewing roles by that date, with an orange pill once it's due. Referrals matter: at Ashby's customers, 40% of referred candidates reach interview against 3% of cold applicants, so note anyone you know at the company in `contact`.

<a id="commands"></a>

## 🔨 Commands

Run these from `~/Projects/agentic-job-scout`. `./scout` on its own lists them. If you'd rather have a command on your `PATH`, `pip install -e .` adds `job-scout`, which takes the same commands (install it editable: settings, state and runs stay in this folder).

| Command | What it does |
|---|---|
| `./scout init` | Set up, or check an existing setup and update an older `config.json` |
| `./scout run` | A full run now (discovery first, if it's due) |
| `./scout run --no-discover` | A run without looking for new companies first |
| `./scout schedule` | Schedule the runs from `run_days` and `run_times`; `--show` to see when, `--off` to stop |
| `./scout run --no-review` | Collect and filter only, and list what Claude would review |
| `./scout run --dry-run --limit 5` | Review five, but write nothing |
| `./scout run --from runs/<date>_listings.json` | Rerun on saved listings without collecting |
| `./scout discover --dry-run` | See what discovery would add |
| `./scout research "Acme"` | Deep company research before drafting, added to the role's `Research` note |
| `./scout check "Acme"` | Check an application's PDFs (any unique part of the role's name) |
| `./scout claims "Acme"` | The claim check on its own |
| `./scout calibrate` | The calibration report now |
| `./scout tracker` | Rewrite the tracker views, CSS snippet and property types |
| `./scout migrate` | Move role notes from the older one-file layout into folders (`--apply` to do it) |

<a id="configuration"></a>

## 🔧 Configuration

Your settings live in `config.json`, not in the code. It's kept out of git: `./scout init` writes it from `config.example.json`, which has no one's personal details in it. Every run checks it first. Anything misspelt, mistyped or left as a placeholder stops the run with a list of what to fix, so a typo can't switch a rule off without you knowing. The settings you're most likely to change:

| Setting | Default | What it does |
|---|---|---|
| `job_titles`, `title_exclude` | from setup | Word lists: titles to look for, and titles to drop |
| `strengths` | from setup | What you're proven at. High fit means the job's core is these |
| `salary_floor` | 0 (none) | Drops adverts whose stated pay tops out below this, in your currency |
| `master_cv`, `documents_dir` | from setup | Your master CV, and where tailored CVs and letters go |
| `run_days`, `run_times` | daily, 07:00 | When it runs. Run `./scout schedule` after changing them |
| `discover_every_days` | 1 | How often a run looks for new companies first; 0 for never |
| `tracker_min_fit` | Medium | The lowest skills fit added to the tracker |
| `max_reviews_per_run` | 100 | Claude reviews per run (they use your Claude plan) |

Everything else is in [`docs/configuration.md`](docs/configuration.md). What counts as a fit comes from your `Evidence.md`: keep it up to date and the review stays honest.

<a id="operations"></a>

## 🩺 Operations

- **Schedule:** one timer, written by `./scout schedule` from `run_days` and `run_times` (`Persistent=true`). Each run looks for new companies first when `discover_every_days` says it's due, then collects straight after.
- **Off or asleep at those times:** the run starts as soon as the PC wakes or you log in. It first waits up to 10 minutes for a job board to answer, because Wi-Fi takes a few seconds to come back after sleep.
- **Network problems:** if the run collects nothing, or more than 80% of sources are down, it stops without changing anything.
- **Failures:** a crash or non-zero exit triggers `agentic-job-scout-failed.service`, a critical desktop alert.
- **Logs:** `runs/pipeline.log` and `runs/discover.log`, with timestamps.
- **Disk:** each run's listings (about 350 MB) and discards files are deleted after `keep_run_files_days`. Claude's verdicts (`runs/<date>_reviewed.json`) are kept, because calibration reads them all.

```sh
./scout schedule --show                              # when it runs
systemctl --user list-timers 'agentic-job-scout*'    # when it runs next
systemctl --user start agentic-job-scout.service     # run now in the background
./scout schedule --off                               # stop the scheduled runs
tail -50 runs/pipeline.log                           # what the last timed run did
```

<a id="troubleshooting"></a>

## 🐛 Troubleshooting

| Problem | What to check |
|---|---|
| A run stops with "config.json needs fixing" | Fix each setting it lists; [`docs/configuration.md`](docs/configuration.md) says what each one takes. `./scout init` checks it again without running. |
| No notification after a scheduled run | `./scout schedule --show`, then `tail runs/pipeline.log`. The PC may have been off; the run happens when it wakes. |
| "Job search failed" alert | `tail -50 runs/pipeline.log`. "no network" or "sources down" means it changed nothing and will try again tomorrow. |
| "Some sources or reviews failed" | `grep "review failed" runs/pipeline.log`. Usually an expired Claude login: run `claude` once in a terminal. On the `api` backend, check the key in `~/.config/agentic-job-scout/env` and your Console credit balance. Failed listings aren't remembered, so they're reviewed again the next day. |
| A role you expected never appeared | Search for it in `runs/<date>_discards.jsonl` to see which rule dropped it, or in `runs/<date>_reviewed.json` to see Claude's reason. The run note's "Check the rules" list shows roles with titles like yours that a rule dropped. |
| A role's `Application Documents` note is out of date | It's refreshed on every run and by `./scout check`. Check `documents_dir` points at the right folder, and that the role's documents folder has the same name as its folder in the vault. |
| A role was rejected but should be reviewed again | Remove its URL from `state/seen.json`. |
| Pills don't show in the tracker | Turn the `job-tracker` CSS snippet off and on in Obsidian's Appearance settings. |
| A source keeps returning nothing | The run note names it under "Sources". The company may have moved job board: update its entry in `data/companies.json`. |

<a id="development"></a>

## 🧑‍💻 Development

`runs/`, `state/`, `.venv/` and your `config.json` aren't tracked.

```sh
python3 -m unittest                          # rules and helpers, instant
JOB_PIPELINE_REVIEW=1 python3 -m unittest    # also Claude's verdicts on the golden cases (a minute, uses your login)
ruff check . && ruff format --check .        # lint and format
mypy                                         # type check, strict (settings in pyproject.toml)
```

Git hooks run Ruff, mypy, a JSON check and the tests before each commit, and check the commit message follows [Conventional Commits](https://www.conventionalcommits.org/) (`fix(gate): …`, `feat: …`, `docs: …`). Set them up once:

```sh
sudo dnf install ruff python3-mypy pre-commit   # or: pip install ruff mypy pre-commit
pre-commit install
```

- **VS Code:** open the folder and accept the recommended extensions (Ruff and Mypy Type Checker). `.vscode/settings.json` turns off Pylance's own type checks, so the editor reports exactly what Ruff and mypy report, and formats with Ruff on save.
- **Checks:** mypy runs in strict mode, so every function needs type hints. Ruff adds rules for security, unused arguments, blind `except Exception` and `subprocess` calls without `check`. Where a rule is broken on purpose, the line says why in its `noqa` comment.
- **Style:** PEP 8 and PEP 257, type hints on every function, `logging` for diagnostics and `print` only for a command's own output. Ruff's and mypy's settings are in `pyproject.toml`.
- **Tests use their own settings** (`tests/config.json`, a frontend engineer in the UK), never your `config.json`, so they give the same results on any machine.
- **After changing a rule or the review prompt,** run both test commands.
- **When the pipeline gets a role wrong,** add the listing from `runs/<date>_listings.json` to `tests/golden.json` with `expect_gate` and `expect_review`.
- **Layout:** the code is one package in `src/agentic_job_scout/` (the src layout), with `cli.py` mapping each `./scout` command to a module. `./scout` only puts `src/` on the import path, so nothing needs installing to run or test it.
- **README headings** each start with the [gitmoji](https://gitmoji.dev) whose meaning fits the section: 🔧 for configuration, 🐛 for troubleshooting, 📄 for the licence. A new section takes one the same way, with an `<a id>` anchor above it so the contents links don't depend on the emoji.
- **To add a company,** add its board to `data/companies.json` (see [`docs/configuration.md`](docs/configuration.md#datacompaniesjson)).

<a id="data-sources-and-terms"></a>

## 🗃️ Data sources and terms

- **Job boards and feeds:** public APIs and feeds only. LinkedIn, Indeed, Glassdoor and Levels.fyi are never used, because their terms ban bots.
- **Pay:** ITJobsWatch, CC BY-NC-SA, fetched at most once every 30 days and credited in each estimate.
- **Company lists:** `data/companies.json` is compiled from the career-ops employer registry (CC BY 4.0, which itself credits ATS Company Directory by LastRound AI and ATS Career Page URLs by Latmay, both CC BY 4.0, and kalil0321/ats-scrapers, MIT) and two public lists, datakit457/ats-company-slugs (CC0) and 7bshiup/ats-career-boards (CC BY 4.0). Each board's `from` field names its source. Only board addresses are used.

If your application PDFs carry anything private, such as a password to your portfolio or your home address, don't upload or share them anywhere except the application itself.

<a id="licence"></a>

## 📄 Licence

The code is under the [MIT licence](LICENCE). The company lists in `data/` keep their own licences, given in [Data sources and terms](#data-sources-and-terms).
