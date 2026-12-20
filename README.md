# rolecrawl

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
- [`docs/configuration.md`](docs/configuration.md): every setting in `config.toml`, in plain words.
- [`docs/customising.md`](docs/customising.md): changing the prompts, reference lists and templates for yourself.
- [`docs/deployment.md`](docs/deployment.md): running it in a container on a server that's always on.

<a id="how-it-works"></a>

## 🏗️ How it works

| # | Stage | Who | What happens |
|---|---|---|---|
| 0 | Discover | `discover.py`, when due | Sweeps about 35,000 company job boards and adds the ones with a matching role to your list in `~/.local/share/rolecrawl/companies.json`. |
| 1 | Collect | `collect.py`, straight after | Downloads every listing from about 1,900 company boards and nine job feeds. |
| 2 | Gate | `gate.py` | Drops listings that break a hard rule (title, location, contract, pay floor, stack) or were already reviewed. |
| 3 | Review | Claude (`review.py`) | Rates skills fit (High, Medium or Low) and eligibility against your `Evidence.md`. |
| 4 | Pay | `pay.py` | Advertised pay, or an estimate that says what it's based on. |
| 5 | Publish | `publish.py`, `research.py` | Gives each eligible High and Medium role a folder in the tracker (its `Index`, the advert, a company profile and an application note), and writes a run note. |
| 6 | Choose | You | Drag each card to Generate or Not applying. |
| 7 | Draft | Claude (`watch.py`, `draft.py`) | Deep company research, then the CV and cover letter, as soon as the card moves. |
| 8 | Check | `check_docs.py`, `draft.py` | Page counts, the application rules, every claim against your evidence, and whether the letter answers what the employer wants most. |
| 9 | Submit | You | Apply on the company's site and move the card to Applied. |

Stages 0 to 5 run on their own, on the days and at the times you choose. See [`docs/how-it-works.md`](docs/how-it-works.md) for each stage in full.

<a id="prerequisites"></a>

## 📦️ Prerequisites

What you need depends on how far you take it:

| To | You need | Fedora | Debian or Ubuntu |
|---|---|---|---|
| Find and review roles | Python 3.12 or later, Git, and Claude (below) | `sudo dnf install python3 git` | `sudo apt install python3 git` |
| See them as a board | [Obsidian](https://obsidian.md) 1.14 or later, for its Kanban view. Without it the notes are plain Markdown in a folder | from obsidian.md | from obsidian.md |
| Have CVs and cover letters drafted | Chromium or Chrome, which prints them to PDF, and poppler, which counts their pages. Your master CV as an HTML file: setup gives you a template | `sudo dnf install chromium poppler-utils` | `sudo apt install chromium poppler-utils` |
| Run every day and act on the board | Linux with systemd. Without it, `./rolecrawl schedule` prints a cron line, and you run `./rolecrawl watch` yourself | included | included |

Claude, one of two ways:

- **Claude Code, logged in** (the default). Reviews, research and drafts run on your Claude plan (Pro, Max or Team), with no API key and no extra bill.
- **An Anthropic API key**, billed per token through the Claude Console, separately from any claude.ai plan.

Optional: `libnotify` (`notify-send`) for desktop alerts, and Node.js with a prose-check script (`prose_check` in [`docs/configuration.md`](docs/configuration.md)) for one extra check on cover letters.

To run it on a server that's always on, in a container, see [`docs/deployment.md`](docs/deployment.md) instead.

<a id="quick-start"></a>

## 🚀 Quick start

From nothing to a drafted application. The first four steps take about half an hour, most of it writing your evidence.

1. **Get the code.**

   ```sh
   git clone https://github.com/sgarciagallego/rolecrawl.git ~/Projects/rolecrawl
   cd ~/Projects/rolecrawl
   ```

   Any folder works; the examples assume this one.

2. **Run the setup.**

   ```sh
   ./rolecrawl init
   ```

   It asks plain questions, with Enter for each default:

   - who you are, where you live and how you'd work (remote, hybrid, on-site)
   - the job titles you want, what you're best at and the skills you don't have
   - roles to leave out, and what your CV must never claim
   - where your notes, evidence and master CV go, and when to run

   Then it checks your tools, writes your settings to `~/.config/rolecrawl/config.toml`, creates your folders with an `Evidence.md` and a `Master CV.html` to fill in, and offers to run every day and watch the board.

3. **Fill in `Evidence.md`** (by default `~/Career/Evidence.md`): your roles, projects, skills and results, with a "Known gaps" section at the end. Claude rates every advert against it, and every draft is written from it. The template says what to write in each part. A run stops while the template's placeholders are still in it.

4. **Fill in `Master CV.html`**: everything you'd ever put on a CV. Each tailored CV is chosen from it. The template's comment explains its shape.

5. **Try a run.**

   ```sh
   ./rolecrawl run --no-discover --limit 10
   ```

   This reads every job board, applies your rules and has Claude review the top 10. Reading the boards takes several minutes and downloads about 350 MB. It ends with a line such as `added 3 roles in 310s`. Matches appear as folders in `Roles/` in your tracker folder, with a run note in `Runs/`.

   Without `--limit`, it reviews up to `max_reviews_per_run` (100). Without `--no-discover`, it first spends up to 40 minutes looking for more companies to read.

6. **Open the board.** In Obsidian, open `Job search tracker.base` in your tracker folder, and turn on the `job-tracker` CSS snippet (Settings, Appearance) to colour the pills.

7. **Start the daily run and the watcher,** if setup didn't:

   ```sh
   ./rolecrawl schedule
   ```

8. **Draft one.** Drag a card to **Generate**. Within a few seconds it moves to Drafting, and a few minutes later to Ready to apply, with the CV and cover letter linked from the role's `Application` note.

Read `config.toml` once along the way: every setting has a comment, and a mistake stops the next run with the setting's name and how to fix it. All of them are in [`docs/configuration.md`](docs/configuration.md).

For the API instead of Claude Code: `python3 -m venv .venv && .venv/bin/pip install -e '.[api]'`, put `ANTHROPIC_API_KEY=...` in `~/.config/rolecrawl/env` (`chmod 600`), answer `api` in the setup, and run commands with `.venv/bin/python rolecrawl <command>`.

<a id="daily-use"></a>

## 🚸 Daily use

1. **After each run** a notification says how many roles were added. Open the tracker's **Pipeline** view.
2. **Read each new role.** Its card shows skills, values, location, whether the listing is open, the closing date and pay. Its `Index` note has the summary, fit, gaps and what to check before applying; `Ad` has the advert word for word; `Company` has the employer's mission, values, culture, benefits and what employees say.
3. **Drag each card** to Generate or Not applying. With `./rolecrawl watch` running, the move is acted on within a few seconds:

   | You move a card to | What happens |
   |---|---|
   | Generate | It moves to Drafting while the role is researched in depth and its CV and cover letter are drafted and checked, then to Ready to apply. If a check still fails after two more attempts, it moves to Draft failed, with the reason in the role's `Application` note |
   | Not applying | The role's folder moves to `Archive/`, off the board. Fill in `why_not` first if you want the calibration report to count your reason. `./rolecrawl restore "<Company>"` brings it back |

4. **Read the drafts** of a role in Ready to apply. Its `Application` note links them and lists the reasons the letter relies on, for you to check. See [`docs/applications.md`](docs/applications.md).
5. **After you submit,** move the card to Applied and set `applied` and `follow_up`.
6. **Check a run note's "Check the rules" list** for real fits a rule dropped.

Statuses run Shortlisted → Generate → Drafting → Ready to apply → Applied → Interviewing → Offer, with Draft failed, Rejected and Not applying beside them. Each status is a column in the Pipeline view, so dragging a card changes it. `Status.md`, beside the tracker, says when the last run finished: a date there that is days old means the runs have stopped.

Without the watcher, `./rolecrawl draft "<Company>"` drafts one role, and nothing is archived.

### The run note

Each run writes `Runs/<date>.md` in the tracker folder:

- **New roles** added to the tracker, and **Borderline** ones (eligible but below `tracker_min_fit`) left out.
- **Tracked adverts that changed,** and listings **reviewed again after an edit**.
- **Tracked roles:** which roles you haven't applied for yet have closed.
- **Sources:** how many boards and feeds answered and how many listings each gave. A source that had listings last run and none today is named.
- **Check the rules:** roles with titles like yours that a rule dropped. If a real fit is there, change that rule in `config.toml`.

### Following up

Role notes have `follow_up` (a date), `contact` and `referral` properties. The **Follow up** view lists Applied and Interviewing roles by `follow_up` date, with an orange pill once it's due.

<a id="commands"></a>

## 🔨 Commands

Run these from `~/Projects/rolecrawl`. `./rolecrawl` on its own lists them, and `./rolecrawl --version` shows which version you have. If you'd rather have a command on your `PATH`, `pipx install .` (or `pip install .`) adds `rolecrawl`, which takes the same commands. Your settings and data stay in your own folders either way.

In a terminal, output is in colour, with ✓ for what's fine, ✗ for what needs fixing and ! for what's worth a look. Piped or redirected output is plain text. To turn colour off, add `--no-color` to any command, or set `NO_COLOR=1` for every tool that follows the [NO_COLOR](https://no-color.org/) convention; `FORCE_COLOR=1` keeps it on when output isn't a terminal.

| Command | What it does |
|---|---|
| `./rolecrawl init` | Set up, or check an existing setup and move what older versions saved (settings, data and the schedule) |
| `./rolecrawl run` | A full run now (discovery first, if it's due) |
| `./rolecrawl run --no-discover` | A run without looking for new companies first |
| `./rolecrawl schedule` | Schedule the runs from `run_days` and `run_times`; `--show` to see when, `--off` to stop |
| `./rolecrawl run --no-review` | Collect and filter only, and list what Claude would review |
| `./rolecrawl run --dry-run --limit 5` | Review five, but write nothing |
| `./rolecrawl run --from ~/.cache/rolecrawl/listings/<date>_listings.json` | Rerun on saved listings without collecting |
| `./rolecrawl discover --dry-run` | See what discovery would add |
| `./rolecrawl watch` | Act when you move a card: draft for Generate, archive for Not applying. `--runs` also starts the daily run at `run_times`, for a machine with no systemd timer |
| `./rolecrawl draft "Acme"` | Draft and check one role's CV and cover letter now |
| `./rolecrawl restore "Acme"` | Bring a role you moved to Not applying back to the board, as Shortlisted |
| `./rolecrawl research "Acme"` | Deep company research, written to the role's `Company` and `Application` notes. A draft does this itself when it's needed |
| `./rolecrawl check "Acme"` | Check an application's PDFs (any unique part of the role's name) |
| `./rolecrawl claims "Acme"` | The claim check on its own |
| `./rolecrawl calibrate` | The calibration report now |
| `./rolecrawl tracker` | Rewrite the tracker views, CSS snippet and property types |
| `./rolecrawl migrate` | Move role notes from the older one-file layout into folders (`--apply` to do it) |

<a id="configuration"></a>

## 🔧 Configuration

Your settings live in `~/.config/rolecrawl/config.toml`, outside the code, with a comment above each one. `./rolecrawl init` writes it; in VS Code, the recommended TOML extension completes and explains each setting as you type. Every run checks it first: anything misspelt, mistyped or left as a placeholder stops the run with a list of what to fix. The settings you're most likely to change:

| Setting | Default | What it does |
|---|---|---|
| `job_titles`, `title_exclude` | from setup | Word lists: titles to look for, and titles to drop |
| `strengths` | from setup | What you're proven at. High fit means the job's core is these |
| `salary_floor` | 0 (none) | Drops adverts whose stated pay tops out below this, in your currency |
| `master_cv`, `documents_dir` | from setup | Your master CV, and where tailored CVs and letters go |
| `run_days`, `run_times` | daily, 07:00 | When it runs. Run `./rolecrawl schedule` after changing them |
| `discover_every_days` | 1 | How often a run looks for new companies first; 0 for never |
| `tracker_min_fit` | Medium | The lowest skills fit added to the tracker |
| `max_reviews_per_run` | 100 | Claude reviews per run (they use your Claude plan) |

Everything else is in [`docs/configuration.md`](docs/configuration.md).

<a id="operations"></a>

## 🩺 Operations

- **On a server:** to run it on a machine that is always on, in a container, see [`docs/deployment.md`](docs/deployment.md).
- **Schedule:** `./rolecrawl schedule` writes one timer from `run_days` and `run_times` (`Persistent=true`), and one service that watches the board. Each run looks for new companies first when `discover_every_days` says it's due, then collects straight after.
- **The watcher:** `rolecrawl-watch.service` runs while you're logged in and starts again if it stops with an error. To keep it running when you're logged out, run `loginctl enable-linger` once.
- **Off or asleep at those times:** the run starts as soon as the PC wakes or you log in. It first waits up to 10 minutes for the network.
- **Network problems:** if the run collects nothing, or more than 80% of sources are down, it stops without changing anything.
- **Failures:** a run that stops says why in `Status.md` beside the tracker, in a desktop alert, and at `notify_url` and `heartbeat_url` if you set them ([Alerts](docs/how-it-works.md#alerts-notifypy)). A crash also triggers `rolecrawl-failed.service`.
- **Logs:** `pipeline.log` and `discover.log` in `~/.local/state/rolecrawl/logs/`, with timestamps. The watcher logs to the journal.
- **Disk:** each run's listings (about 350 MB) and discards files are deleted after `keep_run_files_days`. Claude's verdicts (`~/.local/share/rolecrawl/reviews/<date>_reviewed.json`) are kept, because calibration reads them all.
- **Upgrading:** `git pull`, read the [release notes](CHANGELOG.md), then run `./rolecrawl init`. It is safe to run any number of times. After a breaking change (a new major version) it shows what it will move or convert, backs it up and asks first; until then, other commands stop and say so. Version 3 renamed the project from agentic-job-scout, and version 4 converted role notes to the Company and Application layout. Then `./rolecrawl schedule` to pick up any change to the services.
- **Where your files live:** your settings in `~/.config/rolecrawl/`, what's worth backing up in `~/.local/share/rolecrawl/`, history between runs in `~/.local/state/rolecrawl/`, and listings a run can fetch again in `~/.cache/rolecrawl/`. None of it is in the project, so updating or deleting the code can't lose it. [Customising](docs/customising.md#where-your-files-live) has the details.

```sh
./rolecrawl schedule --show                          # when it runs
systemctl --user list-timers 'rolecrawl*'            # when it runs next
systemctl --user start rolecrawl.service             # run now in the background
./rolecrawl schedule --off                           # stop the scheduled runs and the watcher
journalctl --user -u rolecrawl-watch.service -n 50   # what the watcher did with your cards
tail -50 ~/.local/state/rolecrawl/logs/pipeline.log  # what the last timed run did
```

<a id="troubleshooting"></a>

## 🐛 Troubleshooting

| Problem | What to check |
|---|---|
| A run stops with "config.toml needs fixing" | Fix each setting it lists; [`docs/configuration.md`](docs/configuration.md) says what each one takes. `./rolecrawl init` checks it again without running. |
| No notification after a scheduled run | Open `Status.md` beside the tracker: it shows the last run and, if the last attempt stopped, why. Then `./rolecrawl schedule --show`. The PC may have been off; the run happens when it wakes. |
| "Job search failed" alert | `tail -50 ~/.local/state/rolecrawl/logs/pipeline.log`. "no network" or "sources down" means it changed nothing and will try again tomorrow. |
| "The run stopped: Claude isn't signed in" | Run `claude` once in a terminal and sign in. On the `api` backend, check the key in `~/.config/rolecrawl/env` and your Console credit balance. Nothing was remembered as seen, so the next run covers the same adverts. |
| You moved a card to Generate and nothing happened | The watcher isn't running: `systemctl --user status rolecrawl-watch.service`, and `./rolecrawl schedule` to start it. If it is running, `journalctl --user -u rolecrawl-watch.service -n 50` says what it saw. A card is left alone for a few seconds after it changes, so a sync can finish. |
| A card went back to Generate by itself | Drafting is waiting because Claude can't be reached (not signed in, a usage limit, the month's budget). The role's `Application` note says which, and it's drafted once that's fixed. |
| A card is in Draft failed | The end of the role's `Application` note's Log says which check failed. Edit the HTML and save it to have it checked again, or move the card to Generate for a new draft. |
| A draft stopped with "no Chromium or Chrome found" | Install `chromium` (see [Prerequisites](#prerequisites)), then move the card back to Generate. |
| You moved a card to Not applying by mistake | `./rolecrawl restore "<Company>"` brings it back from `Archive/`. |
| A role you expected never appeared | Search for it in `~/.cache/rolecrawl/listings/<date>_discards.jsonl` to see which rule dropped it, or in `~/.local/share/rolecrawl/reviews/<date>_reviewed.json` to see Claude's reason. The run note's "Check the rules" list shows roles with titles like yours that a rule dropped. |
| A role's `Application` note doesn't list its documents | The list is refreshed on every run and by `./rolecrawl check`. If you set `documents_dir`, check it points at the right folder, and that the role's documents folder has the same name as its folder in the vault. |
| A role was rejected but should be reviewed again | Remove its URL from `~/.local/state/rolecrawl/seen.json`. |
| Pills don't show in the tracker | Turn the `job-tracker` CSS snippet off and on in Obsidian's Appearance settings. |
| A source keeps returning nothing | The run note names it under "Sources". The company may have moved job board: add its new board to `~/.local/share/rolecrawl/companies.json`. |

<a id="development"></a>

## 🧑‍💻 Development

`.venv/` isn't tracked. Nothing you or the pipeline write lives in the project: your settings and data are in the XDG folders described under [Where your files live](docs/customising.md#where-your-files-live). Tests save to a temporary folder instead.

```sh
python3 -m unittest                          # rules and helpers, instant
ROLECRAWL_REVIEW=1 python3 -m unittest    # also Claude's verdicts on the golden cases (a minute, uses your login)
ruff check . && ruff format --check .        # lint and format
mypy                                         # type check, strict (settings in pyproject.toml)
```

Git hooks run Ruff, mypy, the JSON and TOML checks and the tests before each commit, and check the commit message follows [Conventional Commits](https://www.conventionalcommits.org/) with commitlint's standard rules (`fix(gate): …`, `feat: …`, `docs: …`). GitHub Actions runs the same checks on every push and pull request, on Python 3.12 to 3.15, and installs the wheel to check it works outside a clone. Set the hooks up once:

```sh
sudo dnf install ruff python3-mypy pre-commit   # or: pip install ruff mypy pre-commit
pre-commit install
```

- **VS Code:** open the folder and accept the recommended extensions (Ruff and Mypy Type Checker). `.vscode/settings.json` turns off Pylance's own type checks, so the editor reports exactly what Ruff and mypy report, and formats with Ruff on save.
- **Checks:** mypy runs in strict mode, so every function needs type hints. Ruff adds rules for security, unused arguments, blind `except Exception` and `subprocess` calls without `check`. Where a rule is broken on purpose, the line says why in its `noqa` comment.
- **Style:** PEP 8 and PEP 257, type hints on every function, `logging` for diagnostics, and `ui.py` for what a person reads (see [Terminal output and prompts](docs/development/terminal-output.md)). Ruff's and mypy's settings are in `pyproject.toml`.
- **Standards:** [docs/development/standards.md](docs/development/standards.md) lists the standard each part follows and what enforces it.
- **Tests use their own settings** (`tests/config.toml`, a frontend engineer in the UK) and the shipped prompts and lists, never your own, so they give the same results on any machine.
- **After adding or changing a setting** in `settings.py`, run `python3 scripts/build_reference.py` to rebuild `config.example.toml` and `config.schema.json`. See [`docs/customising.md`](docs/customising.md#for-contributors).
- **After changing a rule or the review prompt,** run both test commands.
- **When the pipeline gets a role wrong,** add the listing from `~/.cache/rolecrawl/listings/<date>_listings.json` to `tests/golden.json` with `expect_gate` and `expect_review`.
- **Contributing:** see [CONTRIBUTING.md](CONTRIBUTING.md), and [SECURITY.md](SECURITY.md) for security problems. [CHANGELOG.md](CHANGELOG.md) lists what changed in each version.
- **Layout:** the code is one package in `src/rolecrawl/` (the src layout), with `cli.py` mapping each `./rolecrawl` command to a module. `./rolecrawl` only puts `src/` on the import path, so nothing needs installing to run or test it.
- **To add a company,** add its board to `~/.local/share/rolecrawl/companies.json`, or to `data/companies.json` if it belongs in the list everyone starts from (see [`docs/configuration.md`](docs/configuration.md#company-lists)).

<a id="data-sources-and-terms"></a>

## 🗃️ Data sources and terms

- **Job boards and feeds:** public APIs and feeds only. LinkedIn, Indeed, Glassdoor and Levels.fyi are never used, because their terms ban bots.
- **Pay:** ITJobsWatch, CC BY-NC-SA, fetched at most once every 30 days and credited in each estimate.
- **Company lists:** the shipped `data/companies.json`, and the boards discovery adds to your own `companies.json`, are compiled from the career-ops employer registry (CC BY 4.0, which itself credits ATS Company Directory by LastRound AI and ATS Career Page URLs by Latmay, both CC BY 4.0, and kalil0321/ats-scrapers, MIT) and two public lists, datakit457/ats-company-slugs (CC0) and 7bshiup/ats-career-boards (CC BY 4.0). Each board's `from` field names its source. Only board addresses are used.

If your application PDFs carry anything private, such as a password to your portfolio or your home address, don't upload or share them anywhere except the application itself.

<a id="licence"></a>

## 📄 Licence

The code is under the [MIT licence](LICENCE). The company lists in `data/` keep their own licences, given in [Data sources and terms](#data-sources-and-terms).
