<!-- Diátaxis: reference -->
# Reference

The commands, the properties each role's notes carry and where every file lives. For what to do day to day, see the [README](../README.md); for why it works the way it does, [How it works](how-it-works.md).

## Commands

Run these from `~/Projects/rolecrawl`. `./rolecrawl` on its own lists them, and `./rolecrawl --version` shows which version you have. If you'd rather have a command on your `PATH`, `pipx install .` (or `pip install .`) adds `rolecrawl`, which takes the same commands. Your settings and data stay in your own folders either way.

In a terminal, output is in colour, with ✓ for what's fine, ✗ for what needs fixing and ! for what's worth a look. Piped or redirected output is plain text. To turn colour off, add `--no-color` to any command, or set `NO_COLOR=1` for every tool that follows the [NO_COLOR](https://no-color.org/) convention; `FORCE_COLOR=1` keeps it on when output isn't a terminal.

| Command | What it does |
|---|---|
| `./rolecrawl init` | Set up, or check an existing setup and move what older versions saved (settings, data and the schedule) |
| `./rolecrawl init --defaults` | Set up without asking: every setting takes its default, and no schedule is installed. For a machine with no terminal |
| `./rolecrawl run` | A full run now (discovery first, if it's due) |
| `./rolecrawl run --no-discover` | A run without looking for new companies first |
| `./rolecrawl run --discover` | A run that looks for new companies first, even if discovery isn't due |
| `./rolecrawl schedule` | Schedule the runs from `run_days` and `run_times`; `--show` to see when, `--off` to stop. Without systemd it prints lines for `crontab -e` instead, and `--off` says to remove them |
| `./rolecrawl run --no-review` | Collect and filter only, and list what Claude would review |
| `./rolecrawl run --dry-run --limit 5` | Review five, but write nothing |
| `./rolecrawl run --from ~/.cache/rolecrawl/listings/<date>_listings.json` | Rerun on saved adverts without collecting |
| `./rolecrawl discover --dry-run` | See what discovery would add |
| `./rolecrawl collect` | Download today's adverts from every job board and feed and count them. Nothing is reviewed or saved |
| `./rolecrawl watch` | Act when you move a card: draft for Generate, archive for Not applying. `--runs` also starts the daily run at `run_times`, for a machine with no systemd timer. `--once` looks once, waits for the work it starts, then stops |
| `./rolecrawl draft "Acme"` | Draft and check one role's CV and cover letter now |
| `./rolecrawl restore "Acme"` | Bring a role you moved to Not applying back to the board, as Shortlisted |
| `./rolecrawl research "Acme"` | Deep company research, written to the role's `Company` and `Application` notes. A draft does this itself when it's needed |
| `./rolecrawl check "Acme"` | Check an application's PDFs (any unique part of the role's name) |
| `./rolecrawl claims "Acme"` | The claim check on its own |
| `./rolecrawl calibrate` | The calibration report now |
| `./rolecrawl tracker` | Rewrite the tracker views, CSS snippet and property types |
| `./rolecrawl migrate` | Move role notes from the older one-file layout into folders (`--apply` to do it) |

## Statuses

A role's `status` is its column on the board, in this order. The list lives in `STATUSES` in `tracker.py`.

| Status | Set by | Means |
|---|---|---|
| Shortlisted | The run | A new role that fits |
| Generate | You | Draft the CV and cover letter for this one |
| Drafting | The watcher | A draft is being written |
| Draft failed | The watcher | The draft stopped; the reason is at the end of the role's `Application` note |
| Ready to apply | The watcher | The drafts are written and checked |
| Applied | You | You've applied |
| Interviewing | You | You're in the interview process |
| Offer | You | You've had an offer |
| Rejected | You | The employer said no |
| Not applying | You | The role leaves the board and is kept in `Archive/` |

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
  tests/              unittest suite, the golden adverts (golden.json), the test settings (config.toml) and the test user's evidence (evidence.md)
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
