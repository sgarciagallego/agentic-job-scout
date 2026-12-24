![The rolecrawl mark: a pointer dog with one paw raised](docs/images/logo.svg)

# rolecrawl

**Reads a thousand careers pages, then asks you.**

It is for people looking for a software job, remote, hybrid or on-site. It knows these countries: Australia, Canada, France, Germany, India, Ireland, the Netherlands, New Zealand, Poland, Portugal, Singapore, Spain, Sweden, Switzerland, the UK and the US. For another country, [add it](docs/customising.md#reference-lists) before the setup. Its rules look for English words, so they can misjudge an advert in another language.

You still choose which roles to apply for, and you still press Submit. The pipeline never applies for you.

To see what it does first, run `uvx rolecrawl demo` with [uv](https://docs.astral.sh/uv/getting-started/installation/). In a few seconds it takes a made-up person and eight made-up adverts through every step, up to a CV and a cover letter. It needs no setup, asks no AI and costs nothing. [Try rolecrawl on made-up adverts](docs/tutorial.md) shows you round what it leaves.

This is the board it leaves, in Obsidian. One card has been moved to **To draft**, which asks for a CV and a letter:

![The board, with a column for each step. Two jobs are in Shortlisted, one is in To draft and one is in Ready to apply. Each card shows how well the job fits the person's skills and values, where it is, what it pays, and its advert.](docs/images/board.png)

- [How it works](#how-it-works)
- [Prerequisites](#prerequisites)
- [Quick start](#quick-start)
- [Daily use](#daily-use)
- [Learn more](#learn-more)
- [Using it securely](#using-it-securely)
- [Getting help](#getting-help)
- [Development](#development)
- [Data sources and terms](#data-sources-and-terms)
- [Disclaimer](#disclaimer)
- [Licence](#licence)

<a id="how-it-works"></a>

## 🏗️ How it works

| # | Stage | Who | What happens |
|---|---|---|---|
| 0 | Discover | `discover.py`, when due | Sweeps a public registry of more than 35,000 company job boards. Adds the ones with a matching role to your list, `companies.json` in your data folder. |
| 1 | Collect | `collect.py`, straight after | Downloads every advert from the company job boards on your list (over 1,300 to start, more as discovery finds them) and eight job feeds. |
| 2 | Filter | `gate.py` | Drops adverts that break one of your rules (title, location, employment type, pay floor, required skills you lack) or were already reviewed. |
| 3 | Review | Claude (`review.py`) | Rates skills fit (High, Medium or Low) and eligibility against your `Evidence.md`. |
| 4 | Pay | `pay.py` | Advertised pay, or an estimate from the company's other adverts. In the UK, the market rate comes next. Otherwise Unknown. |
| 5 | Add | `publish.py`, `research.py` | Gives each eligible High and Medium role a folder in the tracker, and writes a run note. The folder holds its `Index`, the advert, a company profile and an application note. |
| 6 | Choose | You | Move each card to To draft or Not applying. |
| 7 | Draft | Claude (`watch.py`, `draft.py`) | Deep company research, then the CV and cover letter, as soon as the card moves. |
| 8 | Check | `check_docs.py`, `draft.py` | Page counts, the application rules, every claim against your evidence, and whether the letter answers what the employer wants most. |
| 9 | Submit | You | Apply on the company's site and move the card to Applied. |

Stages 0 to 5 run on their own, on the days and at the times you choose. See [How the pipeline works](docs/how-it-works.md) for each stage in full.

<a id="prerequisites"></a>

## 📦️ Prerequisites

rolecrawl runs on Linux, macOS and Windows. Linux is tested in CI and by hand. macOS and Windows are tested in CI only, so please [report](https://github.com/sgarciagallego/rolecrawl/issues) anything that fails. [Tested on](docs/operations.md#tested-on) lists what is still to be tried on a real Mac or Windows machine. On Windows, install it with `pipx install rolecrawl`. Developing rolecrawl itself needs Linux or macOS (see [CONTRIBUTING.md](CONTRIBUTING.md)).

What you need depends on how far you take it:

| To | You need | Fedora | Debian or Ubuntu | macOS, with [Homebrew](https://brew.sh) | Windows |
|---|---|---|---|---|---|
| Find and review roles | Python 3.12 or later, Git, and Claude (below). On Windows, pipx too | `sudo dnf install python3 git` | `sudo apt install python3 git` | `brew install python git` | `winget install Python.Python.3.15 Git.Git`, then pipx ([Install on Windows](docs/operations.md#install-on-windows)) |
| See them on the board | [Obsidian](https://obsidian.md) 1.14 or later, for its Kanban view. Without it the notes are plain Markdown in a folder | from obsidian.md | from obsidian.md | from obsidian.md | from obsidian.md |
| Have CVs and cover letters drafted | A browser that prints them to PDF: Chromium or Chrome, and on macOS and Windows Edge too. Optionally poppler, which gives the checks the PDFs' text. Your master CV as an HTML file: setup gives you a template | `sudo dnf install chromium poppler-utils` | `sudo apt install chromium poppler-utils` | `brew install --cask google-chrome` and `brew install poppler` | `winget install Google.Chrome`. Poppler is optional: `scoop install poppler` |
| Run every day and act on the board | systemd on Linux, a login item on macOS, Task Scheduler on Windows; `./rolecrawl schedule` sets it up. On Linux without systemd, it prints a cron line, and you run `./rolecrawl watch` yourself | included | included | included | included |

**On Ubuntu, install [Google Chrome](https://www.google.com/chrome/) instead of `chromium`.** There, the `chromium` package [installs a snap](https://ubuntu.com/blog/chromium-in-ubuntu-deb-to-snap-transition), and a snap [has a `/tmp` of its own](https://snapcraft.io/docs/explanation/security/security-policies/). rolecrawl puts the page to print in `/tmp`, so a snap browser should not find it. This comes from those pages, not from a test on Ubuntu. If you have both, set `CHROME_PATH` to `/usr/bin/google-chrome` ([Finding the browser](docs/applications.md#finding-the-browser)).

Python must be 3.12 or later: check with `python3 --version`, or `py --version` on Windows. Debian 12 and Ubuntu 22.04 install an older one, and the one that comes with macOS may be older too. The simplest way round that is [uv](https://docs.astral.sh/uv/getting-started/installation/). Install it, then run `uv tool install rolecrawl`: it brings a Python of its own and leaves yours as it is. Then type `rolecrawl` wherever these pages say `./rolecrawl`.

Claude, one of two ways:

- **Claude Code, logged in** (the default). Reviews, research and drafts run on your Claude plan (Pro, Max or Team), with no API key and no extra bill. Install it as [its setup page](https://code.claude.com/docs/en/setup) says. Then run `claude` once and sign in on the page it opens in your browser. The free claude.ai plan does not include it. On Windows, install it with its Windows installer, which gives `claude.exe`. rolecrawl cannot start an npm install's `claude.cmd` there.
- **An Anthropic API key**, billed per token through the Claude Console, separately from any claude.ai plan.

Optional: desktop alerts, through `libnotify` (`notify-send`) on Linux, and built into macOS. Windows has none: set `notify_url` instead ([Alerts](docs/alerts.md)). Also optional: Node.js and the [technical-storyteller](https://github.com/sgarciagallego/agent-skills/tree/main/plugins/technical-storyteller) plugin, by rolecrawl's author, for one extra check on cover letters. Without them, that check is skipped (`prose_check` in [Configuration](docs/configuration.md#checks-on-your-cv-and-cover-letter)).

The [Linux, macOS and Windows](docs/reference.md#linux-macos-and-windows) table lists everything else that differs between the three.

To run it on a server that's always on, in a container, see [Running on a server](docs/deployment.md) instead.

<a id="quick-start"></a>

## 🚀 Quick start

How to set rolecrawl up with your own details and draft your first application. The first four steps take about half an hour, most of it writing your evidence.

1. **Get the code.** On Linux or macOS, clone it:

   ```sh
   git clone https://github.com/sgarciagallego/rolecrawl.git ~/Projects/rolecrawl
   cd ~/Projects/rolecrawl
   ```

   Any folder works: this one is only an example. You can also install it from PyPI. Get pipx with `sudo dnf install pipx` or `sudo apt install pipx`, run `pipx ensurepath`, and open a new terminal. Then run `pipx install rolecrawl`, and type `rolecrawl` wherever these steps say `./rolecrawl`. If you have uv, `uv tool install rolecrawl` does the same. On a Mac, [Install on macOS](docs/operations.md#install-on-macos) has each step.

   On Windows, install it with pipx, as [Install on Windows](docs/operations.md#install-on-windows) says. Then type `rolecrawl` wherever these steps say `./rolecrawl`. From a clone, type `python rolecrawl` instead, or `py rolecrawl` if `python` is not found.

2. **Run the setup.**

   ```sh
   ./rolecrawl init
   ```

   It asks plain questions, and Enter takes the answer in brackets. When it understood something other than what you typed, it says what. An answer it cannot read is asked again. If you stop halfway, it offers your answers the next time:

   - who you are, where you live and how you'd work (remote, hybrid, on-site)
   - the job titles you want, what you're best at and the skills you lack
   - roles to leave out, and what your CV must never claim
   - where your notes, evidence and master CV go, when to run, and how many calls to Claude a day at most

   Then it checks your tools and writes your settings to `config.toml` in your settings folder: `~/.config/rolecrawl/` on Linux and macOS, `%APPDATA%\rolecrawl\` on Windows. It creates your folders, with an `Evidence.md` and a `Master CV.html` to fill in. Last, it offers to run every day and watch the board.

3. **Start `Evidence.md` from your CV** (by default `~/Career/Evidence.md`). Every advert is rated against it, and every draft is written from it:

   ```sh
   ./rolecrawl init --from ~/Documents/"My CV.docx"
   ```

   It copies your CV word for word, and leaves out what looks like your email address, phone number and street. It reads Word, OpenDocument, PDF, HTML and text files on your computer, with no AI. Read the result, add what your CV leaves out, and list what you have never used at work under "Known gaps". Without a CV to hand, fill in the template in that file instead. A run stops while the template's placeholders are still in it.

4. **Fill in `Master CV.html`**: everything you'd ever put on a CV. Each tailored CV is chosen from it. The template's comment explains its shape. `./rolecrawl preview` shows how it will look, and [your theme, colour and fonts](docs/your-cv.md) are yours to choose.

5. **Try a run.**

   ```sh
   ./rolecrawl run --no-discover --limit 10
   ```

   This reads the job boards rolecrawl knows, applies your rules and has Claude review the top 10. Reading the job boards takes several minutes and downloads about 350 MB. It shows progress while it reads, and ends with a line such as `added 3 roles in 310s`. Matches appear as folders in `Roles/` in your tracker folder, with a run note in `Runs/`.

   Without `--limit`, it reviews up to `max_reviews_per_run` (100). Without `--no-discover`, it first spends up to 40 minutes looking for more companies to read. Most options have a short form for when you type them often, such as `-l 10` for `--limit 10` ([Short options](docs/reference.md#short-options)).

6. **Open the tracker.** Obsidian calls a folder of notes a vault. [Open your notes folder as one](https://obsidian.md/help/manage-vaults), if it is not one yet: `~/Notes`, unless you chose another in setup. Then open `Tracker.base`, which is in the tracker folder inside it, `Job search` by default. For colour, turn on `job-tracker` under Settings, Appearance, CSS snippets.

7. **Start the daily run and the watcher,** if setup did not:

   ```sh
   ./rolecrawl schedule
   ```

8. **Draft one.** Drag a card to **To draft**, or [move it without dragging](docs/applications.md#move-a-card-without-dragging). Within a few seconds it moves to Drafting. Usually 5 to 15 minutes later, it moves to Ready to apply, with the CV and cover letter linked from the role's `Application` note.

Read `config.toml` once along the way: every setting has a comment. A mistake stops the next run with the setting's name and how to fix it. All of them are in [Configuration](docs/configuration.md).

To use the API instead of Claude Code, answer `api` when the setup asks how to reach Claude. Before that, follow steps 1 and 2 of [Switch to another AI](docs/operations.md#switch-to-another-ai) to add the `anthropic` package and save your key.

<a id="daily-use"></a>

## 🚸 Daily use

1. **After each run** Linux and macOS show a notification that says how many roles were added. With [`notify_url`](docs/alerts.md) set, a run that adds any tells your phone too. That is the way on Windows. Open the tracker's **Pipeline** view.
2. **Read each new role.** Its card shows how well it fits, the location, the pay and your motivation. A closed advert or a closing date shows after the pay. Its notes hold the rest:
   - `Index`: the summary, a few facts about the company, the fit with its gaps, and what to check before applying
   - `Ad`: the advert word for word
   - `Company`: the employer's mission, values, culture, benefits and what employees say
3. **Say why you want it.** A Shortlisted card with no reason shows "Add motivation". Open it and type one rough sentence in `motivation`. The letter uses it before any reason Claude infers ([Say why you want the job](docs/applications.md#say-why-you-want-the-job)).
4. **Move each card** to To draft or Not applying. With `./rolecrawl watch` running, the move is acted on:

   | You move a card to | What happens |
   |---|---|
   | To draft | Within a few seconds, it moves to Drafting. The role is researched in depth, and its CV and cover letter are drafted and checked. Then it moves to Ready to apply. Each document is drafted up to three times, with the failed checks listed each time. If one still fails, it moves to Draft failed, with the reason in the role's `Application` note. A draft that has begun is finished and kept, even when you move the card back |
   | Not applying | After a minute, so that you can put right a slip, the role's folder moves to `Archive/`, off the board. Fill in `dealbreaker` first if you want `./rolecrawl calibrate` to count your reason. `./rolecrawl restore "<Company>"` brings it back |
   | Back to Shortlisted | After a minute, the CV and cover letter go to a bin, for 30 days. What you applied with stays ([Moving a card back](docs/applications.md#moving-a-card-back)) |
   | Back to To add | The same, and the company is researched again. Then the card returns to Shortlisted |

5. **Read the drafts** of a role in Ready to apply. Its `Application` note links them and lists the reasons the letter relies on, for you to check. See [Drafting and checking an application](docs/applications.md).
6. **After you submit,** move the card to Applied. A minute later the watcher fills in `applied` with that day, unless it has a date ([After you apply](docs/applications.md#after-you-apply)). The **Applied** view lists these roles, the latest first.
7. **Check a run note's "Check the rules" list** for real fits a rule dropped.
8. **Add an advert the runs missed.** On the board, click the plus on the To add column, type the company as the title and paste the advert's link into "Advert link". Or run `./rolecrawl add <link>`. Either way it is reviewed, priced and researched, then added under Shortlisted. See [Add an advert from the board](docs/operations.md#add-an-advert-from-the-board) and [from the command line](docs/operations.md#add-an-advert-from-the-command-line).

Statuses run To add → Adding → Shortlisted → To draft → Drafting → Ready to apply → Applied → Interviewing → Offer. Add failed, Draft failed, Rejected and Not applying sit beside them. Each status is a column in the Pipeline view, so you change it by dragging the card, or [without dragging](docs/applications.md#move-a-card-without-dragging). `Status.md`, beside the tracker, says when the last run finished. A date there that is days old means the runs have stopped.

Without the watcher, `./rolecrawl draft "<Company>"` drafts one role, and nothing is archived or undone. You fill in `applied` yourself.

To see every role in a spreadsheet, run `./rolecrawl export --output ~/Documents/roles.csv` ([Export your roles to a spreadsheet](docs/operations.md#export-your-roles-to-a-spreadsheet)).

### The run note

Each run writes a note of its own in the tracker folder, named by when it started, such as `Runs/2026-12-23-1830.md`:

- **Adverts that were not reviewed:** up to 25 whose review failed, each with why, and how many more there are. It also says how many a run that stopped partway left. The next run tries them all again. When this section is missing, every advert the run took was judged.
- **Roles that could not be written:** the AI chose them, and their notes could not be saved. The next run tries them again.
- **New roles** added to the tracker.
- **Tracked adverts that changed,** and **tracked roles that closed** before you applied.
- **Borderline** roles: eligible, but below `tracker_min_fit`, so not added.
- **Check the rules:** roles with titles like yours that your rules dropped. Each says why, with the settings behind it and your entries that matched. If a real fit is there, change those in `config.toml`. Those that are also closed to people where you live are only counted, as no setting changes that. Roles dropped for a place rolecrawl knows are left out, and up to ten places it does not know are shown.
- **Reviewed but left out,** each with the reason.
- **The numbers,** from adverts collected to roles added, and what each rule dropped.
- **Sources:** how many job boards and feeds answered and how many adverts each gave. A source that had adverts last run and none today is named, and so is any job feed that gave no answer.

A section with nothing to say is left out.

<a id="learn-more"></a>

## 📚 Learn more

| To | Read |
|---|---|
| See what it does before you set it up | [Try rolecrawl on made-up adverts](docs/tutorial.md) |
| Look up a command, a note, a file or an environment variable | [Reference](docs/reference.md) |
| Choose which AI does the work, and see what each costs | [Choosing an AI](docs/choosing-an-ai.md) |
| Change a setting | [Configuration](docs/configuration.md): every setting in `config.toml`, in plain words |
| Keep it running, upgrade, back up, uninstall, or fix something that went wrong | [Running and fixing it](docs/operations.md) |
| Use a command's output in a script: the result on stdout, messages on stderr | [Use rolecrawl in a script](docs/operations.md#use-rolecrawl-in-a-script) |
| Give your CV and letters your own colour, font, logo or paper | [Your CV in your own look](docs/your-cv.md) |
| Draft and check an application | [Drafting and checking an application](docs/applications.md), and [The rules for CVs and cover letters](docs/application-rules.md) |
| Run it on a server that's always on | [Running on a server](docs/deployment.md), with [Syncing your vault](docs/vault-sync.md) and [Alerts](docs/alerts.md) |
| Understand why it works the way it does | [How the pipeline works](docs/how-it-works.md) |
| Change the prompts and reference lists for yourself | [Customising](docs/customising.md) |

<a id="using-it-securely"></a>

## 🔒 Using it securely

rolecrawl runs as you, on your own machine, and reads text from adverts and web pages it does not control. It collects nothing about how you use it. Claude Code does send [metrics of its own](#data-sources-and-terms) to Anthropic. If you set `notify_url` or `heartbeat_url`, it sends messages there, to an address you chose.

- **Keep your secrets readable by you alone:** `config.toml`, which holds `notify_url`, the API key file `env` beside it, and your `secrets_file`. On Linux and macOS, run `chmod 600` on each. A new settings folder and `config.toml` are readable only by you already, and so are the data, state and cache folders. If an older version made them, run `chmod 700 ~/.config/rolecrawl` too. On Windows, keep them in your own `%APPDATA%\rolecrawl\` folder, never in a shared or synced one.
- **Treat what Claude writes as a draft.** Advert text is passed to Claude marked as data, and drafts are printed with scripts removed. Still read every review, research note and document before you rely on it.
- **Keep the documents server private.** On a server, it listens on the machine itself until you open it. Keep it behind your VPN, never on the public internet ([Documents](docs/deployment.md#documents)).
- **Keep your vault to yourself.** Role notes can name a recruiter or hiring manager.
- **Update when a release fixes a security problem.** Only the latest release gets fixes ([Upgrade](docs/operations.md#upgrade)).

[SECURITY.md](SECURITY.md) says what's in scope and how to report a problem privately.

<a id="getting-help"></a>

## 🛟 Getting help

- **Something went wrong:** check [Fixing it](docs/operations.md#fixing-it) first, which lists each error message and what to do.
- **A bug, or a job judged wrongly:** open an issue with the bug report form on the [issues page](https://github.com/sgarciagallego/rolecrawl/issues). Leave out your settings and anything personal.
- **A security problem:** report it privately, as [SECURITY.md](SECURITY.md) describes, never in a public issue.

rolecrawl is maintained by its author, [Sergio Garcia Gallego](https://github.com/sgarciagallego), in spare time. Replies to issues can take a few days.

<a id="development"></a>

## 🧑‍💻 Development

To change the code, start with [CONTRIBUTING.md](CONTRIBUTING.md): it has the set-up, the checks and how to make a change. [AGENTS.md](AGENTS.md) holds the conventions, for people and coding agents alike. [CHANGELOG.md](CHANGELOG.md) lists what changed in each version.

<a id="data-sources-and-terms"></a>

## 🗃️ Data sources and terms

- **Job boards and feeds:** public APIs and feeds only. LinkedIn, Indeed, Glassdoor and Levels.fyi are never used, because their terms ban bots. Company research is blocked from fetching them, whichever AI does it.
- **How it reads them:**
  - every request says it's rolecrawl, with a link to this page
  - each site's robots.txt is followed (RFC 9309), also where a redirect leads, and a site that cannot be asked is left alone for that run
  - requests to one site are spaced out, more where a site asks (Lever, one a second)
  - a site that answers "too many requests" is given the time it asks for, once, by every request to it
  - the same goes for its robots.txt, and nothing on the site is read until that has answered
  - it is left alone for the rest of the run if it answers so again, asks for over a minute, or names no time
  - runs read the job feeds at most every six hours, inside what each publishes (Remotive: four calls a day)
  - `./rolecrawl collect` does not read them, so that each reading is kept for a run
  - only public addresses are read, over `http` or `https`: a link or a redirect cannot reach a private or local address, such as your router's
  - a proxy set in `http_proxy` or `https_proxy` is not used for these reads
  - an answer over 50 MB, or one that takes over two minutes, is cut off and treated as no answer

  The limits are in `data/hosts.toml`. The robots.txt of Remotive and of Himalayas covers an API that each publishes for others to use. So those two paths are read under [Remotive's API terms](https://github.com/remotive-com/remote-jobs-api) and [Himalayas' API terms](https://himalayas.app/api). SmartRecruiters' and Pinpoint's robots.txt turn every automated reader away, so their job boards are skipped.
- **An advert you add by hand:** `./rolecrawl add` reads the one advert link you give, with the same rules. On a job board rolecrawl reads, it reads that job board as a run does. Anywhere else, it reads the page itself. LinkedIn, Indeed, Glassdoor and Levels.fyi are never read: give the advert's text with `--text` instead. With `--text`, nothing is fetched.
- **Credit:** an advert found on a job feed keeps the feed's link in its notes (`found_on`), beside the employer's own advert. An advert from Himalayas keeps its Himalayas link as the one to apply with, as the terms ask. The employer's own page is a second link. Himalayas, Remotive, RemoteOK, Jobicy and [We Work Remotely](https://weworkremotely.com/remote-job-rss-feed) ask for that.
- **Unofficial endpoints:** Workday and HiBob job boards and Workable's search are read through the addresses their own careers pages use. None of the three publishes them as an API. They can change or stop working without notice.
- **What Claude sees:** adverts, and pages found while researching a company, are sent to Claude as data. Your evidence and your name go only to requests that cannot search or read the web. So does what you write in a role's `Index`, such as your `motivation`. Of you, those that can are sent only your country, your `personal_values` and your language. An advert you paste is sent to deep research as you pasted it, and its first line, the job title, to light research. So leave out anything about yourself. With Claude Code, each call starts in an empty folder of its own. Your own Claude Code setup is left out: your CLAUDE.md files, Claude's memory of you, your hooks, skills, plugins and MCP servers ([How it works](docs/how-it-works.md#what-claude-code-is-given)). On a claude.ai sign-in, Claude Code still adds your account's email address to every call, research that reads the web included. The Anthropic API is sent no such block. On a Claude plan, whether that can be used to improve Anthropic's models follows your own privacy settings at claude.ai. RemoteOK, Workable and Teamtailor mark their content as not for AI training, in robots.txt. So turn model improvement off if that matters to you.
- **What another AI sees:** the same requests, less your account's email address, which only Claude Code adds. [Choosing an AI](docs/choosing-an-ai.md#the-ais-one-by-one) says for each one whether its maker trains on them. With a model on your own computer, they stay there.
- **What Claude Code sends about itself:** when Claude Code does the work, usage metrics go to Anthropic and to logging services it uses. On a Pro, Max or Ultra plan, error reports go to such a service too. Its documentation says that metrics never hold your code, prompts or file paths ([Data usage](https://code.claude.com/docs/en/data-usage.md)). Before it reads a web page, it also sends the site's name to Anthropic for a safety check. To turn the first two off, set `DISABLE_TELEMETRY=1` and `DISABLE_ERROR_REPORTING=1` in the environment rolecrawl starts in. For scheduled runs on Linux that is a file in `~/.config/environment.d/`, and on a server `.env`. Your own Claude Code settings file is not read for these calls.
- **Pay:** ITJobsWatch, CC BY-NC-SA, fetched at most once every 30 days and credited in each estimate. It is used only when you live in the UK and your pay is in pounds.
- **Tool names:** the list the claim check uses, `data/tools.toml`, includes names from the [O*NET 31.1 Database](https://www.onetcenter.org/database.html), CC BY 4.0, some of them shortened. The file gives the full credit. Others come from the [Stack Overflow Developer Survey](https://survey.stackoverflow.co/2025/technology).
- **Company lists:** the shipped `data/companies.json`, and the job boards discovery adds to your own `companies.json`, come from the sources below. Each job board's `from` field names its source. Some shipped ones say "source not recorded", because the project does not know where they came from. Only job board addresses are used.
  - The [career-ops](https://github.com/career-ops-hq/career-ops/tree/main/employers) employer registry, CC BY 4.0. It credits ATS Company Directory by LastRound AI and ATS Career Page URLs by Latmay, both CC BY 4.0, and kalil0321/ats-scrapers, MIT.
  - [datakit457/ats-company-slugs](https://github.com/datakit457/ats-company-slugs), CC0.
  - [`Company career boards by ATS (ats-career-boards)`](https://github.com/7bshiup/ats-career-boards), from the makers of the [career-site-jobs Apify actor](https://apify.com/improved_gravity_qb7/greenhouse-lever-ashby-personio-jobs-scraper), licensed CC BY 4.0.

<a id="disclaimer"></a>

## ⚖️ Disclaimer

rolecrawl is a tool you run for your own job search, not a service.

- **It never applies for you.** You choose every role it drafts for, and you read every CV and cover letter before you send it.
- **Claude can be wrong.** A review, a company's research or a draft can misread an advert or a page. The checks catch claims missing from your evidence, but they never replace reading.
- **What it claims is yours.** Drafts are built only from your own `Evidence.md` and master CV. The claim check fails a draft for a number missing from them, or a tool on its list. A second reading by Claude fails one that goes against a limit your evidence gives, such as work that is not in use yet. Two things in a letter are a warning to reread instead: the employer's own figure, and a tool's name that may be an ordinary word. So is a short decimal such as "1,5", in a language that writes a comma there.
- **The sources' terms are yours to keep.** It's built to read job boards politely and within the terms they publish (see [Data sources and terms](#data-sources-and-terms)). If a source changes its terms, they win.
- **Your notes hold other people's names.** A role's notes can name a recruiter or hiring manager the advert gave. Keep them for your own job search, and keep your vault private.
- **No warranty,** as the [MIT licence](LICENCE) says.

Your application PDFs may hold something private, such as your home address or a password. Share those only with the application itself. An earlier draft holds the same, and so does one you moved a card back from. It waits in a hidden folder for 30 days, and is then deleted for good. That of a role you applied for is kept ([The bin](docs/applications.md#the-bin)).

<a id="licence"></a>

## 📄 Licence

rolecrawl's code is under the [MIT licence](LICENCE). The lists in `data/` that come from others keep their own licences, given in [Data sources and terms](#data-sources-and-terms). The two fonts it comes with, Public Sans and Newsreader, are under the [SIL Open Font License](https://openfontlicense.org/open-font-license-official-text/). The container images also hold other software under its own licences. The one whose tag ends in `-claude-code` holds Claude Code, which is Anthropic's, under [its own terms](https://code.claude.com/docs/en/legal-and-compliance) ([Licences in the image](docs/deployment.md#licences-in-the-image)).
