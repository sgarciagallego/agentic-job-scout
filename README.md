# rolecrawl

Finds remote roles that fit your skills, adds them to an Obsidian tracker, and checks each application before you send it.

You still choose which roles to apply for, and you still press Submit. The pipeline never applies for you.

- [How it works](#how-it-works)
- [Prerequisites](#prerequisites)
- [Quick start](#quick-start)
- [Daily use](#daily-use)
- [Learn more](#learn-more)
- [Development](#development)
- [Data sources and terms](#data-sources-and-terms)
- [Disclaimer](#disclaimer)
- [Licence](#licence)

<a id="how-it-works"></a>

## 🏗️ How it works

| # | Stage | Who | What happens |
|---|---|---|---|
| 0 | Discover | `discover.py`, when due | Sweeps about 35,000 company job boards and adds the ones with a matching role to your list in `~/.local/share/rolecrawl/companies.json`. |
| 1 | Collect | `collect.py`, straight after | Downloads every advert from the company job boards on your list (1,313 to start, more as discovery finds them) and eight job feeds. |
| 2 | Gate | `gate.py` | Drops adverts that break a hard rule (title, location, contract, pay floor, stack) or were already reviewed. |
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

   Any folder works; the examples assume this one. You can also install it from PyPI with `pipx install rolecrawl`, and type `rolecrawl` wherever these steps say `./rolecrawl`.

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

   This reads every job board, applies your rules and has Claude review the top 10. Reading the job boards takes several minutes and downloads about 350 MB. It shows progress while it reads, and ends with a line such as `added 3 roles in 310s`. Matches appear as folders in `Roles/` in your tracker folder, with a run note in `Runs/`.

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
   | Generate | It moves to Drafting while the role is researched in depth and its CV and cover letter are drafted and checked, then to Ready to apply. Each document is drafted up to three times, with the failed checks listed each time; if one still fails, it moves to Draft failed, with the reason in the role's `Application` note |
   | Not applying | After a minute, the role's folder moves to `Archive/`, off the board. Fill in `why_not` first if you want the calibration report to count your reason. `./rolecrawl restore "<Company>"` brings it back |

4. **Read the drafts** of a role in Ready to apply. Its `Application` note links them and lists the reasons the letter relies on, for you to check. See [`docs/applications.md`](docs/applications.md).
5. **After you submit,** move the card to Applied and set `applied` and `follow_up`.
6. **Check a run note's "Check the rules" list** for real fits a rule dropped.

Statuses run Shortlisted → Generate → Drafting → Ready to apply → Applied → Interviewing → Offer, with Draft failed, Rejected and Not applying beside them. Each status is a column in the Pipeline view, so dragging a card changes it. `Status.md`, beside the tracker, says when the last run finished: a date there that is days old means the runs have stopped.

Without the watcher, `./rolecrawl draft "<Company>"` drafts one role, and nothing is archived.

### The run note

Each run writes `Runs/<date>.md` in the tracker folder:

- **New roles** added to the tracker, and **Borderline** ones (eligible but below `tracker_min_fit`) left out.
- **Tracked adverts that changed,** and adverts **reviewed again after an edit**.
- **Tracked roles:** which roles you haven't applied for yet have closed.
- **Sources:** how many job boards and feeds answered and how many adverts each gave. A source that had adverts last run and none today is named.
- **Check the rules:** roles with titles like yours that a rule dropped. If a real fit is there, change that rule in `config.toml`.

### Following up

Role notes have `follow_up` (a date), `contact` and `referral` properties. The **Follow up** view lists Applied and Interviewing roles by `follow_up` date, with an orange pill once it's due.

<a id="learn-more"></a>

## 📚 Learn more

| To | Read |
|---|---|
| See every command and what each note holds | [Reference](docs/reference.md) |
| Change a setting | [Configuration](docs/configuration.md): every setting in `config.toml`, in plain words. A mistake stops the next run with the setting's name and how to fix it |
| Keep it running, or fix something that went wrong | [Running and fixing it](docs/operations.md) |
| Draft and check an application | [Applications](docs/applications.md) |
| Run it on a server that's always on | [Running on a server](docs/deployment.md), with [Syncing a LiveSync vault](docs/vault-sync.md) and [Alerts](docs/alerts.md) |
| Understand why it works the way it does | [How it works](docs/how-it-works.md) |
| Change the prompts and reference lists for yourself | [Customising](docs/customising.md) |

<a id="development"></a>

## 🧑‍💻 Development

To change the code, start with [CONTRIBUTING.md](CONTRIBUTING.md): it has the set-up, the checks and how to make a change. [AGENTS.md](AGENTS.md) holds the conventions, for people and coding agents alike, and [CHANGELOG.md](CHANGELOG.md) lists what changed in each version. Report a security problem as [SECURITY.md](SECURITY.md) describes.

<a id="data-sources-and-terms"></a>

## 🗃️ Data sources and terms

- **Job boards and feeds:** public APIs and feeds only. LinkedIn, Indeed, Glassdoor and Levels.fyi are never used, because their terms ban bots, and company research is blocked from fetching them on both backends.
- **How it reads them:**
  - every request says it's rolecrawl, with a link to this page
  - each site's robots.txt is followed (RFC 9309), and a site that can't be asked is left alone for that run
  - requests to one site are spaced out, more where a site asks (Lever, one a second)
  - a site that answers "too many requests" is given the time it asks for, once, then left until the next run
  - the job feeds are read at most every six hours, inside what each publishes (Remotive: four calls a day)

  The limits are in `data/hosts.toml`. Remotive's robots.txt covers its API, which it publishes for others to use under [its own terms](https://github.com/remotive-com/remote-jobs-api), so that path is read under those terms. SmartRecruiters' and Pinpoint's robots.txt turn every automated reader away, so their job boards are skipped.
- **Credit:** an advert found on a job feed keeps the feed's link in its notes (`found_on`) beside the employer's own advert, as Himalayas, Remotive, RemoteOK and Jobicy ask.
- **Unofficial endpoints:** Workday job boards and Workable's search are read through the addresses their own careers pages use, which neither publishes as an API. They can change or stop working without notice.
- **What Claude sees:** adverts, and pages found while researching a company, are sent to Claude as data. On a Claude plan, whether that can be used to improve Anthropic's models follows your own privacy settings at claude.ai. RemoteOK marks its content as not for AI training, so turn model improvement off if that matters to you.
- **Pay:** ITJobsWatch, CC BY-NC-SA, fetched at most once every 30 days and credited in each estimate.
- **Company lists:** the shipped `data/companies.json`, and the job boards discovery adds to your own `companies.json`, are compiled from the career-ops employer registry (CC BY 4.0, which itself credits ATS Company Directory by LastRound AI and ATS Career Page URLs by Latmay, both CC BY 4.0, and kalil0321/ats-scrapers, MIT) and two public lists, datakit457/ats-company-slugs (CC0) and 7bshiup/ats-career-boards (CC BY 4.0). Each job board's `from` field names its source. Only job board addresses are used.

<a id="disclaimer"></a>

## ⚖️ Disclaimer

rolecrawl is a tool you run for your own job search, not a service.

- **It never applies for you.** You choose every role it drafts for, and you read every CV and cover letter before you send it.
- **Claude can be wrong.** A review, a company's research or a draft can misread an advert or a page. The checks catch claims that aren't in your evidence, but they don't replace reading.
- **What it claims is yours.** Drafts are built only from your own `Evidence.md` and master CV, and the claim check fails any number or tool that isn't in them.
- **The sources' terms are yours to keep.** It's built to read job boards politely and within the terms they publish (see [Data sources and terms](#data-sources-and-terms)). If a source changes its terms, they win.
- **Your notes hold other people's names.** A role's notes can name a recruiter or hiring manager the advert gave. Keep them for your own job search, and don't share your vault.
- **No warranty,** as the [MIT licence](LICENCE) says.

If your application PDFs carry anything private, such as a password to your portfolio or your home address, don't upload or share them anywhere except the application itself.

<a id="licence"></a>

## 📄 Licence

The code is under the [MIT licence](LICENCE). The company lists in `data/` keep their own licences, given in [Data sources and terms](#data-sources-and-terms).
