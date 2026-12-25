<!-- Diátaxis: reference -->
[Guides](README.md) › [Look it up](README.md#look-it-up) · Go to the part you need

# Reference

This page lists the commands, the board, the notes each role gets, every file rolecrawl reads or writes, and the environment variables it reads. For what to do day to day, see [Daily use](daily-use.md). For why it works the way it does, see [How it works](how-it-works.md).

| For | Go to |
|---|---|
| The command line | [Commands](#commands) · [Environment variables](#environment-variables) · [Linux, macOS and Windows](#linux-macos-and-windows) |
| The board and its notes | [The board](#the-board) · [Statuses](#statuses) · [Role properties](#role-properties) · [Cards you add](#cards-you-add) · [Role notes](#role-notes) · [Names](#names) |
| What happens by itself | [What the watcher does](#what-the-watcher-does) · [Alerts](#alerts) |
| Files | [Where your files live](#where-your-files-live) · [Files](#files) · [CSV export](#csv-export) |

<a id="commands"></a>

## 💻 Commands

In a clone, run these from the clone's folder as `./rolecrawl <command>`. Installed with `pipx install rolecrawl` or `uv tool install rolecrawl`, type `rolecrawl <command>` from any folder instead. Both take the same commands, and your settings and data stay in your own folders either way. On Windows, a clone's commands are `python rolecrawl <command>`, since Windows runs no shebang line, and every message names them that way.

`./rolecrawl` on its own lists the commands, grouped by when you need them, and `./rolecrawl version` or `./rolecrawl --version` shows which version you have. `./rolecrawl help <command>` or `./rolecrawl <command> --help` shows a command's examples and options. A mistyped command or option gets a suggestion. A word that other tools use, such as `update`, `logs` or `stop`, gets the way to do it here.

In a terminal, output is in colour, with ✓ for what's fine, ✗ for what needs fixing and ! for what's worth a look. Piped or redirected output is plain text, judged for stdout and stderr separately.

A Windows console that refuses colour gets plain text. Output in an encoding other than UTF-8, such as a Windows code page, shows `?` for a character it cannot hold. Set `PYTHONIOENCODING=utf-8` to keep every character.

Messages are wrapped at the width of the terminal, up to 88 characters. In a log or a pipe, a line that starts with ✓, ✗ or ! stays whole, and so does each command in the list, so you can search for it.

### Options for every command

Put these before or after the command.

| Option | What it does |
|---|---|
| `--no-color` | No colour, as `NO_COLOR=1` does for every tool that follows the [NO_COLOR](https://no-color.org/) convention. `ROLECRAWL_NO_COLOR=1` turns it off for rolecrawl only. `FORCE_COLOR=1` keeps colour on when output goes somewhere other than a terminal |
| `--no-input` | Never ask a question. `init` takes every default, as with `--defaults`. A command that needs an answer stops and says which option gives it |
| `-q`, `--quiet` | Only warnings, errors and results: no progress or confirmations |

### Output and exit codes

A command's result goes to standard output (stdout), on its own, so you can pipe it or save it to a file. Everything else goes to standard error (stderr): progress, questions, confirmations, warnings, errors and log lines. A scheduled run sends both to `pipeline.log`, so the log has every line.

| Command | Its result, on stdout |
|---|---|
| `--help`, `help <command>`, `--version`, `version` | The help, or `rolecrawl` and the version |
| `add` | One line for each link: the outcome, a tab, then the role's note or the link ([Adding an advert by hand](#adding-an-advert-by-hand)) |
| `check`, `check --claims`, `draft` | The report for each role |
| `demo` | What each advert came to and why, the CV and the letter it made, and what to do next |
| `collect` | How many adverts, and how many sources were down |
| `run --no-review` | The table of adverts the AI would review. It cuts a company's name at 24 characters and a title at 52, and no option shows them in full |
| `schedule --show` | When it runs, or that the runs are paused, and whether the board is watched. On Linux, also a timer that is installed but not started, and any line in your crontab that starts the runs |
| `schedule`, `init`, on Linux with no systemd | The cron lines to add |
| `status`, `status --json` | How things stand, as text or as JSON |
| `discover --dry-run` | Each job board it would add: its platform, name and matching roles, separated by tabs |
| `migrate`, `tracker --dry-run` | What would change |
| `research` | The path of the note written |
| `calibrate` | The report |
| `export` | The CSV, or with `--output` the path of the file written |
| `run`, `watch`, `restore`, `tracker`, `init` | Nothing: what they did is on stderr |

| Exit code | Means |
|---|---|
| 0 | Done. For `check`, every document passed. For `status`, it could answer, even when something needs you: a script reads `ok` in its JSON |
| 1 | Stopped with a message saying why. For `check`, a document needs fixing. For `add`, a link could not be added. For `export`, the program reading its result closed it early, as `head` does, and no message is shown |
| 2 | The command line was wrong, such as an unknown command or option |
| 130 | Stopped with Ctrl+C |

<a id="commands-1"></a>

### Commands

Options are written in full here. The letter for each, such as `-n` for `--dry-run`, is in [Short options](#short-options), below the table.

| Command | What it does |
|---|---|
| `./rolecrawl demo` | See what rolecrawl does, with a made-up person and eight made-up adverts. It goes from the rules to the board, then to a CV and a letter for one job. It needs no setup, downloads nothing, asks no AI and reads none of your files. It writes to a new folder, `~/rolecrawl-demo`, and stops if that is there already ([Try rolecrawl on made-up adverts](tutorial.md)) |
| `./rolecrawl demo --folder <folder>` | The same, in another new folder |
| `./rolecrawl init` | Set up, or check an existing setup and move what older versions saved (settings, data and the schedule). A first setup asks six questions, and a seventh when Claude Code is not the only AI that is ready. `back` returns to the question before. A page then shows every answer, and typing a line's number changes it. Nothing is written until you accept that page. It says what it understood when that is not simply what you typed, and asks again for an answer it cannot read. Each answer is kept as you give it. When setup ends early, by Ctrl+C or a closed terminal, the next one goes on where it was. On an existing setup it shows the same page with your answers |
| `./rolecrawl init --only jobs` | Ask what drops an advert: the lowest pay, words in a title, kinds of role, and the companies to check on every run. It names the words it has seen most in titles. Enter keeps an answer as it is |
| `./rolecrawl init --only skills` | Ask how to weigh your evidence: your strengths, the skills you lack and the tools you could pick up. It also asks what is outside your field, and what you have only tried. It names the gaps that ruled out most adverts |
| `./rolecrawl init --only ai` | Ask which AI does the work. A key is typed hidden, saved in [the key file](#the-key-file) alone, and tried at once with one short question. Without a key, an AI that works goes on doing the work |
| `./rolecrawl init --from <your CV>` | Start `Evidence.md` from your CV, word for word: a Word (`.docx`), OpenDocument (`.odt`), PDF, HTML or text file. It is read on your computer, with no AI. A PDF needs `pdftotext`, and the Word file reads best: a PDF in two columns can come out in an odd order. What looks like your email address, phone number and street is left out, so read the file before a run. An `Evidence.md` that you have filled in stays as it is, and the text goes to `Evidence from your CV.md` beside it. Once you are set up, it does only this |
| `./rolecrawl init --defaults` | Set up without asking: every setting takes its default, and no schedule is installed. The name is a made-up person's, `Alex Example`, and it reminds you to change it. Your job titles stand in for a missing `search_terms`, or setup stops and names it. A file that takes hybrid or on-site roles and has no `commutable` gets the town in `home`. Without one, setup stops and says what to add. For a machine with no terminal |
| `./rolecrawl init --defaults --force` | The same, and move or convert notes from an older version without asking, which `--defaults` alone leaves for you to confirm |
| `./rolecrawl run` | A full run now (discovery first, if it's due) |
| `./rolecrawl run --no-discover` | A run that skips looking for new companies first |
| `./rolecrawl run --discover` | A run that looks for new companies first, even when discovery is not due |
| `./rolecrawl add <link>` | Add an advert you found yourself, as a role under Shortlisted. It is fetched, held to the rules, reviewed, priced and researched, and always added. Give several links to add several ([Adding an advert by hand](#adding-an-advert-by-hand)) |
| `./rolecrawl add --draft <link>` | The same, and the role is drafted once added. It is added at the status To draft, the column whose cards the watcher drafts. There is no Draft column |
| `./rolecrawl add --text <file> --company <name> <link>` | Use the advert's text from `<file>`, or from stdin with `--text -`, when the page cannot be read. `--company` names the company where the page or text does not. Both take one link only |
| `./rolecrawl add --dry-run <link>` | Fetch the advert and apply the rules only. Nothing is sent to the AI, and nothing is written but the robots.txt cache and its lock file, `state.lock` |
| `./rolecrawl add -` | Read the links from stdin, one a line. Blank lines and lines starting with `#` are skipped |
| `./rolecrawl schedule` | Schedule the runs from `run_days` and `run_times`, and keep the watcher running; `--show` to see when, `--off` to stop. From a copy that will not last, such as one `uvx` started, it schedules nothing and says how to keep rolecrawl first. On Linux it writes a systemd timer and services. Without systemd it prints lines for `crontab -e` instead, and `--off` says to remove them. On macOS it writes a LaunchAgent that keeps the watcher going while you are logged in, and the watcher starts the runs. `--off` unloads it and deletes its file ([Schedule it on macOS](operations.md#schedule-it-on-macos)). On Windows it registers a Task Scheduler task that does the same at logon. `--off` ends it and deletes the task ([Schedule it on Windows](operations.md#schedule-it-on-windows)) |
| `./rolecrawl status` | How things stand, in one screen. First what needs you, each with how to put it right, or that nothing does. Then the last and next run, the watcher, the cards on the board, the AI with its cost and calls, and where your files are. It changes nothing and makes no call to an AI. It asks the AI's own program whether you are signed in, or looks for its key. It says what went wrong last, which may work again by now. What it cannot read is "not known". A vault or a system program that takes over five seconds is left out, and the rest is still said. On Linux it goes by the timer's files, so it does not see a timer that is enabled but stopped |
| `./rolecrawl status --json` | The same as JSON, for a script or a monitor ([Fields of the status as JSON](#fields-of-the-status-as-json)) |
| `./rolecrawl run --no-review` | Collect and filter only, and list what the AI would review. It never looks for new companies, even with `--discover` |
| `./rolecrawl run --dry-run --limit 5` | Review five, but write nothing. Like `--no-review`, it never looks for new companies. `--limit` takes a whole number of 1 or more |
| `./rolecrawl run --from ~/.cache/rolecrawl/listings/<date>_listings.json` | Run again on saved adverts, without collecting. `--from -` reads them from stdin, and at a terminal says what to paste and how to end it. It skips the network check a run starts with, and never looks for new companies |
| `./rolecrawl discover --dry-run` | See what discovery would add |
| `./rolecrawl collect` | Download today's adverts from every job board and count them. Nothing is reviewed or saved. It does not read the job feeds: a feed allows only a few readings a day, and they are kept for the runs. With no advert because job boards gave no answer, or more than 80% of them silent, it stops with exit code 1 |
| `./rolecrawl watch` | Act on the board: add for To add, draft for To draft, archive for Not applying, and undo for a card you [move back](applications.md#moving-a-card-back). A card you move to Applied gets [its date](applications.md#after-you-apply). `--runs` also starts the daily run at `run_times`, for a machine with no systemd timer. `--once` looks once, waits for the work it starts, says which cards it left, then stops. It never adds a card you add on the board, as it never waits the 30 seconds a card must be unchanged. It undoes nothing for a card you moved back, fills in no date and puts no card in the bin. Those wait a minute, as does a card just moved to Not applying. It also passes over a card changed in the last three seconds |
| `./rolecrawl draft "Acme"` | Draft and check one role's CV and cover letter now, whatever its status. It stops and leaves the card where it is when nothing could be drafted. That is so with no advert, no way to reach the AI, or a master CV that is still the template. If you move the card just as the draft starts, the command stops and asks you to run it again |
| `./rolecrawl preview` | Print your whole master CV and a sample letter in the look that is set, and open both PDFs. No AI, no network, and nothing of yours is changed. Until your master CV is filled in, an invented person's CV is printed. A value from `secrets_file` is never filled in: the PDF shows its name, such as `[password]`. It exits with code 1 when no draft could be made from this master CV ([See how it looks](your-cv.md#see-how-it-looks)) |
| `./rolecrawl preview --theme banner` | The same in one theme, whatever `config.toml` says. Styles of your own are left out, as they would win over it |
| `./rolecrawl preview --all` | Your CV in every theme, without the letter |
| `./rolecrawl preview --watch` | Print again each time you save a change to `config.toml`, your master CV, `fonts/`, the logo or the photo. Ctrl+C ends it |
| `./rolecrawl preview --no-open` | Only print the paths. That is what happens without this option too when nobody is at a terminal, or there is no screen, as over SSH |
| `./rolecrawl restore "Acme"` | Bring a role you moved to Not applying back to the board, as Shortlisted |
| `./rolecrawl research "Acme"` | Deep company research, written to the role's `Company` and `Application` notes. A draft does this itself when it's needed |
| `./rolecrawl check "Acme"` | Check an application's PDFs (any unique part of the role's name) |
| `./rolecrawl check --claims "Acme"` | The claim check on its own: every number and tool against your evidence file, and your `claim_rules`. It also reads the years given to one skill, and how a letter's opening gives your years. It skips the page counts, `doc_bans` and the prose check |
| `./rolecrawl calibrate` | Print how the AI's ratings compare with your decisions, and where to change what it rates by. It writes nothing ([Calibration](operations.md#calibration)) |
| `./rolecrawl export` | Write every role, archived ones included, as CSV on stdout, for a spreadsheet or another program. The vault is only read ([CSV export](#csv-export)) |
| `./rolecrawl export --output FILE` | Write the CSV to `FILE` instead, a name that ends in `.csv`, such as `~/Documents/roles.csv`. `--output -` is stdout. A file with the same bytes is left alone. It prints the file's path on stdout, and what it did on stderr |
| `./rolecrawl tracker` | Rewrite the tracker views, CSS snippet, property types and `Status values.md`. `--dry-run` lists the files without writing them |
| `./rolecrawl migrate` | Show how role notes in the older one-file layout would move into folders (`--dry-run` says the same); `--apply` moves them |

A command that stops with a message exits with code 1. An unknown command exits with code 2, and Ctrl+C with 130. Most messages say what to do. [Fixing problems](troubleshooting.md) has the ones that need more.

<a id="short-options"></a>

### Short options

<!-- Written from src/rolecrawl/names.py by scripts/build_reference.py: change it there, then run that. -->

Every option can also be typed as one letter, except those that start with `--no-`. A letter means one thing in every command, and does what the full name does. In a script, use the full name: it explains itself.

| Full name | Letter | Taken by |
|---|---|---|
| `--help` | `-h` | Every command |
| `--version` | `-V` | `./rolecrawl` alone |
| `--quiet` | `-q` | Every command |
| `--dry-run` | `-n` | `add`, `run`, `discover`, `migrate`, `tracker` |
| `--force` | `-f` | `init` |
| `--output` | `-o` | `export` |
| `--folder` | `-F` | `demo` |
| `--defaults` | `-y` | `init` |
| `--from` | `-i` | `init`, `run` |
| `--only` | `-O` | `init` |
| `--limit` | `-l` | `run` |
| `--discover` | `-D` | `run` |
| `--draft` | `-d` | `add` |
| `--text` | `-t` | `add` |
| `--company` | `-c` | `add` |
| `--claims` | `-C` | `check` |
| `--show` | `-s` | `schedule` |
| `--off` | `-x` | `schedule` |
| `--runs` | `-r` | `watch` |
| `--once` | `-1` | `watch` |
| `--apply` | `-a` | `migrate` |
| `--theme` | `-T` | `preview` |
| `--all` | `-A` | `preview` |
| `--watch` | `-w` | `preview` |
| `--json` | `-j` | `status` |

**Joining letters.** After the command, letters can share one hyphen: `run -nq` is `run --dry-run --quiet`. One that takes a value goes last, with its value after it: `run -nl 5` or `run -nl5`. Keep the equals sign for the full name: `--limit=5`. A full name with one hyphen, such as `-limit`, is refused, even when cut short.

These have no letter:

| Option | Taken by | Why |
|---|---|---|
| `--no-color` | Every command | By custom, an option that turns something off is typed in full |
| `--no-input` | Every command | The same |
| `--no-review` | `run` | The same. The obvious letter, `-n`, is `--dry-run`, which does review |
| `--no-discover` | `run` | The same |
| `--no-open` | `preview` | The same |

### Fields of the status as JSON

`./rolecrawl status --json` prints one object. Its fields stay from one minor version to the next. New ones may be added, so let a script skip what it does not know. A time has its offset from UTC, such as `2026-12-24T18:00:00+01:00`.

| Field | What it holds |
|---|---|
| `ok` | `true` when nothing needs you |
| `problems` | What needs you, as a list: `what` happened and the `fix` for it, each a string. A problem can name a role or a file |
| `last_run` | When the last run finished, to the minute, or `null` when none has or `Status.md` cannot be read |
| `next_run` | When the next run starts, or `null` when none is planned or it cannot be told |
| `watcher` | `"running"`, `"stopped"`, `"not set up"`, or `null` when it cannot be told. A watcher on another computer that shares the vault counts too |
| `board` | How many cards each status has, such as `{"Shortlisted": 4}`. A status with no card is left out. It is `null` when the vault cannot be read |
| `ai` | `review`, `research` and `drafts`, each with the `provider` and the `model` that does it. `research` is `null` when its AI does none on the web. `calls_today` and `calls_limit` are today's calls and the most a day may have. `cost_this_month` and `monthly_budget` are in US dollars, and `null` for an AI that is not paid by use |

Without settings, or with a mistake in them, `problems` says so, and every field after it is `null`.

### Deprecated commands

A deprecated command still works until the release that removes it. It is left off the list `./rolecrawl` shows. Each use prints one line on stderr saying what to type instead, and its `--help` gives that line under its usage line. Nothing it prints on stdout changes.

No command is deprecated at present.

`./rolecrawl claims` was removed in 5.0.0. Use `./rolecrawl check --claims "Acme"`, which prints the same and exits with the same code. Typing `./rolecrawl claims` stops with code 2, as an unknown command does, and suggests `check --claims`.

### Adding an advert by hand

`./rolecrawl add` prints one line on stdout for each link, and nothing else. Each line is the outcome, a tab, then the role's `Index` note or the link:

| Outcome | Means | Then |
|---|---|---|
| `added` | The role was written | The path of its `Index` note |
| `already tracked` | The tracker has this role already, in `Roles/` or `Archive/`. Nothing was written | The path of its `Index` note |
| `would add` | A dry run found the advert and applied the rules | The link |
| `failed` | It could not be added. The message on stderr says why | The link |
| `skipped` | The AI was out of reach, so this link was never tried | The link |

Progress, warnings and errors go to stderr. It exits with code 0 when every link ends `added`, `already tracked` or `would add`. Otherwise it tries every link, then exits with code 1. When the AI is out of reach, it stops at once and marks the rest `skipped`. A mistake on the command line exits with code 2.

The same link given twice is added the first time, and `already tracked` the second. Before it adds anything, the command stops if `Evidence.md` still has the template's placeholders. A dry run does not. It never asks anything, so it works the same from a script.

With `--text`, these come from what you give:

| Part of the advert | Where it comes from |
|---|---|
| Title | The first line of the text that has a letter or a digit, up to 120 characters. Text copied from a web page can hold Markdown, so the title loses a heading's `#` marks, and bold or italics round the whole line |
| Company | `--company`. Without it, the job board's name for the company when the link is on a job board rolecrawl reads. Otherwise the link's host, without `www.` |

A role added by hand is always written, even where a run would have left it out. Its `Index` note gets these points:

| Point | Where | When | What it says |
|---|---|---|---|
| Added by hand | First in "Before you apply" | A run would have left it out | Each reason. For a rule or a threshold, the setting behind it, where there is one to change, and the entry of yours that matched |
| Added by hand | Details | A run would have added it | "A run would have added it too." |
| Location rules | "Before you apply" | The advert gives no location | "The location rules were not checked: the advert gives no location." |
| Later runs | Details | The company's adverts are not on a job board rolecrawl reads | To add its careers page to `watchlist`, so every run checks it |

<a id="statuses"></a>

## 🚦 Statuses

A role's `status` is its column on the board, in this order. The list lives in `STATUSES` in `names.py`. The watcher acts on To add, To draft and Not applying, and on a card you move back to Shortlisted. For one you move to Applied, it fills in the date ([What the watcher does](#what-the-watcher-does)). No other column asks for work ([For contributors](customising.md#for-contributors)). Obsidian offers every status when you type in `status` in a note's properties, as [`Status values.md`](#in-your-vault) holds them all. The pill's colour comes from the `job-tracker` CSS snippet.

| Status | Set by | Means | Pill |
|---|---|---|---|
| To add | You, with the plus on that column, or by moving a role's card back | To add this advert: a card you add with its advert link in `advert` ([Cards you add](#cards-you-add)). For a role: to [research its company again](applications.md#moving-a-card-back) | Yellow |
| Adding | The watcher | The advert is being added, or the role's company is being researched again | Yellow |
| Add failed | The watcher | The reason is in the card's `why_failed` | Red |
| Shortlisted | The run, `./rolecrawl add`, the watcher or `./rolecrawl restore`. You, by moving a card back | A new role that fits, one you added yourself, or one you brought back from `Archive/`. After Ready to apply or Draft failed: to [take its documents away](applications.md#moving-a-card-back) | Cyan |
| To draft | You, or an add with "Draft when added" or `--draft` | Draft the CV and cover letter for this one | Yellow |
| Drafting | The watcher, or `./rolecrawl draft` | A draft is being written | Yellow |
| Draft failed | The watcher, or `./rolecrawl draft` | The draft stopped; the reason is the last line of the Log in the role's `Application` note | Red |
| Ready to apply | The watcher, or `./rolecrawl draft` | The drafts are written and checked | Blue |
| Applied | You | You've applied. An empty `applied` gets [the day you moved the card](applications.md#after-you-apply) | Purple |
| Interviewing | You | You're in the interview process | Yellow |
| Offer | You | You've had an offer | Green |
| Rejected | You | The employer said no | Red |
| Not applying | You | The role leaves the board and is kept in `Archive/` | Orange |

Before 5.0.0, To draft was called Generate. `./rolecrawl init` renames it in your notes ([Upgrade](operations.md#upgrade)). Until then, every other command stops, and the watcher waits. After that, a card at Generate comes from a device that has not synced the new views, and the watcher repairs it.

A card you add has one more status, Added, which is no column. The watcher sets it once the role exists, and the card leaves the board. A minute later its note goes to [the bin](undo.md#the-bin).

<a id="what-the-watcher-does"></a>

## 👀 What the watcher does

`./rolecrawl watch` reads every `Index` note's status every two seconds and acts on what it finds:

| Status it finds | What it does |
|---|---|
| To add, on a card you add unchanged for 30 seconds, with an advert link | Sets Adding and adds the advert, one card at a time, as `./rolecrawl add` does. Then sets Added, with `added` linking to the role, or Add failed, with the reason in `why_failed` |
| To add, on a card you add unchanged for 30 seconds, with no advert link | Sets Add failed, with "Paste the advert's link into Advert link. Paste its text below if the page cannot be read." |
| To add, on a card you add with a link that was added before | Sets Added, with `added` linking to the role it became, and asks the AI nothing. When that role is gone, or the card's text differs from its advert, sets Add failed, and says what to do |
| Added, on a card you add whose role the watcher added or found | After a minute, puts the card's note in [the bin](undo.md#the-bin), under the role's name, and says so in the role's Log. When it cannot, tries again every minute. A card that is [not certain to be done with](development/board-and-watcher.md#a-card-once-its-role-is-there) stays |
| To add, while a check before work stops (role notes in an older layout, an unfilled `Evidence.md`) | Leaves the card in To add, and holds adding for 30 minutes, with one alert giving the reason |
| Adding, when the AI is out of reach | Sets To add again, and holds adding for 30 minutes. For the day's limit of calls, it holds drafting too, and until midnight. After that, no card you add moves until the AI has [answered a short question](development/ai-calls.md#when-the-ai-is-out-of-reach) |
| Adding, when the shared files stay busy for a minute | Sets To add again, and tries it at the next look. The third try in a row that ends this way or at a check sets Add failed instead, with one alert. A success, any other failure or the AI being out of reach starts the count again. So does a restart of the watcher, or renaming the card |
| Adding, when a check stops it | Sets To add again, and holds adding for 30 minutes, with the alert "Adding is waiting". This counts towards the same three tries as busy files. The third in a row sets Add failed, with "A check stopped it three times in a row", and what to do. The log gives the check's message. That third stop sends "An advert could not be added", and does not hold adding |
| Adding, when the vault goes away before the role is written | Once the vault is back, sets To add again and adds it. [The AI's review can be paid for again](development/board-and-watcher.md#when-a-card-can-be-paid-for-twice). This counts towards the same three tries as busy files. The third in a row sets Add failed, and says to check the vault's drive or sync tool |
| Adding, on Windows, when the role's folder would have a path too long | Sets Add failed, and says to move the vault to a shorter path or turn on long paths |
| Adding, when anything else stops it | Sets Add failed, with "Something in rolecrawl went wrong", and what to do |
| Adding, when the card's note cannot be written once the work ends | Keeps the result, and writes it at a later look, even after a restart or under the card's new name. It is reviewed again only in [these cases](development/board-and-watcher.md#when-a-card-can-be-paid-for-twice) |
| Adding, when it starts, or once nothing is being added | A stopped watcher, or a rename, left it there. Sets the result it kept for the card. If it kept none, sets To add again |
| Adding, when the watcher stopped after the AI's review | Sets Add failed when it starts again, with "The watcher stopped after the AI's review and before the role was added." You choose whether to pay for another review, but for [these cases](development/board-and-watcher.md#when-a-card-can-be-paid-for-twice) |
| Shortlisted, on a role that was at Ready to apply or Draft failed | After a minute, puts its CV and cover letter in [the bin](undo.md#the-bin), and says so in its Log. They stay when an employer may have them, or when you changed them after the move. So they do when it is [not certain that you moved the card](development/board-and-watcher.md#how-the-watcher-tells-that-you-moved-a-card-back). The Log says which, except when rolecrawl [did not know where the card was](undo.md#when-a-card-moves-back-and-nothing-goes) |
| To add, on a role | After a minute, does the same with its documents, if it was at Ready to apply or Draft failed. Then sets Adding, reads its advert and researches its company again, in turn with the cards you add. The old research goes to the bin once the new is ready. Then sets Shortlisted. A card you moved meanwhile stays where you put it, and gets the new research |
| To add or Adding, on a role, when it is not certain that you moved the card | Sets Shortlisted, or the column it was in before both when that was Draft failed, Ready to apply or one after it. A role you move to Adding yourself always goes back so. It takes nothing away. The Log and the alert "A company was not researched again" say so |
| Adding, on a role, when its advert has closed or cannot be read, or the AI's research fails | Sets Shortlisted, and keeps the old research. The Log and the same alert give the reason |
| Adding, on a role, when the AI is out of reach | Sets To add again, and holds new research of a company, as adding is held for a card you add |
| Adding, on a role, when it starts | A stopped watcher left it there. With the AI's answer kept, writes that into the notes. When it stopped while the AI was at work, sets Shortlisted, keeps the old research and sends the same alert |
| Any status, on a role whose notes could not take its new research | Keeps the AI's answer, and tries every minute to write it. After 10 minutes, sends the alert "New research is waiting", once. The Log says so too, unless it is in the note that is held. A card at To draft waits for it |
| To draft | Sets Drafting, then drafts the role ([Drafting](how-it-works.md#drafting)). Up to `draft_workers` roles at once: the other cards wait at To draft |
| Not applying | After a minute, moves the role's folder to `Archive/`, beside `Roles/`. The minute lets you put right a slip. `./rolecrawl restore "<Company>"` brings it back, as Shortlisted. It writes `.applied` first, as you may have applied for the role |
| Applied, on a role you moved there with no date in `applied` | After a minute, writes the day you moved the card in `applied`, and changes nothing else in the note. A note that cannot be written is tried again every minute. [After you apply](applications.md#after-you-apply) says which day it is, and when the date stays empty |
| Drafting, when it starts | Sets To draft again: a watcher stopped mid-draft left it there. A card that `./rolecrawl draft` is still drafting on this computer stays |
| Drafting, when `./rolecrawl draft` was killed on this computer, or the vault went away before a draft could be recorded | Sets To draft again, so the role is drafted once more |
| Drafting, when its draft was cut off twice in a row | Sets Draft failed, writes why in the Log, and sends an alert |
| Generate, once `init` has moved the vault to 5.0.0 | Sets To draft, in the status line alone, and logs one line naming the role. It is then drafted once, as a card at To draft. If the old name comes back after that draft ended, it sets the status the card was last at instead. So an echo from that device does not draft it again. It remembers which in `watch.json`, as it does for the cards `init` renamed |
| Any status, while `./rolecrawl init` has role notes to convert or a status to rename | Acts on no card and starts no run. It logs why once, writes it to `Status.md`, and looks again every minute. Once `init` has run, it carries on by itself. It does not stop, so its service never restarts it in a loop. `--once` stops instead, with the same message |
| Any status, while the vault is not there, or cannot be read or written to | Acts on no card and starts no run. It logs why once, looks again every two seconds, and logs once more when the vault is back. A run that was due starts then, if it is still the same day. `--once` stops instead, with the same message |
| A status that is none of the board's, on a role or on a card you add, unchanged for a minute | Changes nothing. Says in its log, in `Status.md` and in one alert that the card is on no column, and which status you may have meant. For a status of your own, one alert covers every card that has it |
| Any other status, with a draft's HTML newer than its PDF | Prints the PDF again, runs the checks and logs the result: you edited the draft |
| Any status, on a note only in the cloud (macOS and Windows) | Leaves the note unread, so it downloads nothing, and logs one line naming it. `Status.md` says how many notes it skips. Once the note is downloaded, it is acted on at the next look but one, as any other note |

Once a day, it also deletes what has been in [the bin](undo.md#the-bin) for longer than `keep_binned_days`, unless a run did so that day. Each thing it deletes gets one line in its log.

When it sees a card in Applied, Interviewing, Offer or Rejected, it writes `.applied` beside the role's documents. When it cannot write there, the file goes beside the role's notes. So the documents [never go to the bin](undo.md#what-is-deleted-and-what-never-is), wherever the card goes next.

<a id="the-board-and-the-command-line"></a>
### Which day it writes

It writes the day the note was saved with the card in Applied. While the watcher runs, that is the day you moved the card. The same is true when it was off, as long as nothing else in the note has changed.

A move on another device counts from when it was made there, if your sync tool keeps a note's time, as Syncthing and LiveSync do. With a tool that sets a new time, it is the day the note arrived.

The day is that of the computer the watcher runs on, in its time zone. A container is on UTC until you set `TZ` ([Quick start](deployment.md#quick-start), step 2). In another zone than yours, a move late in the evening or early in the morning can get the wrong day.

### When the date stays empty

The watcher leaves `applied` empty when it cannot know the day. You can type the date yourself then.

<details>
<summary>When it cannot know the day</summary>

- the card was already in Applied when the watcher first read it
- the card went straight to Interviewing, Offer or Rejected, or came to Applied from one of those
- the card was in one of these four columns before, for a minute or more, and left with no date
- the watcher knows nothing of the card from before, and [`.applied`](undo.md#what-is-deleted-and-what-never-is) says that you may have applied, as it does for a role you restored
- you moved the card on to another column before the minute was over
- other changes in the note came with the move, and the watcher was off or a sync tool brought them minutes later
- the watcher was off, or a sync tool brought the move late, and a property of your own holds a date or a time
- a sync tool brought a copy of the note older than the one the watcher last read
- rolecrawl could not save where the card was, as on a full disk, or when the computer's clock was hours ahead
- you wrote a comment beside it, as in `applied: # ask Sam`

</details>

<a id="names"></a>

## 🔤 Names

<!-- Written from src/rolecrawl/names.py by scripts/build_reference.py: change it there, then run that. -->

Each action has one name on the board and on the command line, so the words you learn on one route find you the other.

| Action | On the board | On the command line |
|---|---|---|
| Add an advert you found | The plus on the To add column | `./rolecrawl add <link>` |
| The advert's link | The card's "Advert link" field (`advert`) | `LINK` |
| Draft the role once it is added | The card's "Draft when added" checkbox (`draft_when_added`). The role is added at To draft | `--draft`, which also adds it at To draft |
| The company's name | The card's title | `--company` |
| The advert's text, when the page cannot be read | The card's body, below the properties | `--text` |
| Apply the rules only, writing nothing | Not on the board | `--dry-run` |
| The role was written | The card goes to Added, with a link in `added` | `added` |
| The tracker has the role already | The card goes to Added, with a link to that role. It goes to Add failed instead when you pasted text without giving the employer's name, as it may be another employer's role. So it does when the text differs from the advert of the role with that link | `already tracked` |
| It could not be added | The card goes to Add failed, with the reason in `why_failed` | `failed` |
| Draft the CV and cover letter | Move the card to To draft | `./rolecrawl draft "<Company>"` |
| Bring back an archived role | Not on the board | `./rolecrawl restore "<Company>"` |
| Check only an application's claims | Not on the board | `./rolecrawl check --claims "<Company>"` |

<a id="role-properties"></a>

## 🔖 Role properties

Every new `Index` note has the same properties in the same order, so the tracker can sort and filter them. The ones you edit come first. The list lives in `PROPERTIES` in `publish.py`.

| Group | Property | Values |
|---|---|---|
| Yours to edit | `status` | The board's column |
| | `motivation` | One rough sentence on why you want the job. Empty until you write it. It may wrap over several lines ([Say why you want the job](applications.md#say-why-you-want-the-job)) |
| | `dealbreaker` | Why you decided against the job. `./rolecrawl calibrate` counts it. In an older note it can be called [`why_not`](operations.md#give-older-notes-the-clearer-properties), which is read too |
| | `applied` | The date you applied, as `YYYY-MM-DD`. The watcher [fills it in](applications.md#after-you-apply) when you move the card to Applied, and never changes one that is there |
| The role | `company`, `role` | The company's name and the advert's title. The name is the one the AI's review gives, when the advert, its link or its job board has it. Otherwise it is the name the advert was collected under, the one you typed, or the link's host |
| | `location` | Where the work is done, in a few words: "Remote, UK", "Remote, country not stated", "Hybrid, Pune, 2 days a week" |
| | `advert` | The advert's link |
| Pay | `pay_min`, `pay_max` | A year, in your currency, as numbers. A single "up to" figure has no `pay_min`. Pay by the day or the hour leaves both empty |
| | `pay_advertised` | The advert's own wording, or empty. The board shows it when there is no figure for a year |
| | `pay_basis` | Advertised, Company's other adverts, Market rate or Unknown |
| Fit and terms | `skills`, `values`, `confidence` | High, Medium or Low |
| | `employment` | Permanent full-time, Fixed-term, Contract, Part-time, Internship or Not stated |
| The advert | `closes` | The closing date, when the advert or its job board gives one |
| | `listing` | Open or Closed |
| | `advert_changed` | The date a tracked advert last changed. A note gets it when that first happens. Clear it once you have read the change, and the board stops showing it |
| | `found` | The date the role was added |
| | `source` | The job board, or `by hand` for a role you added yourself, on the board or with `./rolecrawl add`. The board does not show it |

Older notes can also have `years_asked`, `posted`, `needs_check`, `research`, `follow_up`, `contact` and `referral`. New notes and the board leave them out ([decision 0039](development/decisions/0039-role-notes-that-follow-your-decision.md)). Nothing removes them from a note that has them, and the [CSV export](#csv-export) keeps their columns.

rolecrawl gives no note a tag. `tags` in a note is yours to use. Older notes have a tag of rolecrawl's, such as `job-role`, until you accept [the offer in `init`](operations.md#give-older-notes-the-clearer-properties).

`values` rates how well the employer matches your `personal_values`. The review rates it from the advert. The light research reads the company's own pages, and replaces that rating when it finds enough to say.

<a id="csv-export"></a>

## 📤 CSV export

`./rolecrawl export` writes a copy of every role's properties as one CSV file. It is a copy at one moment, and rolecrawl never reads it back. Change a role on the board, then export again. With `tracker_csv_file` set, each run also rewrites that file in the same way.

| Part | What it holds |
|---|---|
| Header | One line: the columns below, in that order |
| Order of the columns | It is not the order in a note. A new property goes after the others and before `archived`, so a script that reads columns by position finds the earlier ones where they were |
| Rows | One a role: `Roles/` by folder name, then `Archive/` by folder name. Cards you add, and folders with no `Index` note, are left out |
| `why_not` | The same text as `dealbreaker`. It is that property's earlier name, and stays for scripts that read it |
| `archived` | `true` for a role in `Archive/`, `false` otherwise |
| `folder` | The role's folder name |
| Values | As Obsidian shows them. Dates stay `YYYY-MM-DD`, numbers stay digits, checkboxes are `true` or `false`, and an empty property is an empty field |
| Pay | `pay_min` and `pay_max` are a year, in the currency your settings give. There is no currency column |
| Lists | The items in one field, joined with `; `. An item of your own that holds `; ` cannot be told apart from two items |
| Text over several lines | Kept, with its line breaks, inside quotes. A value that wraps over several lines of the note's properties is joined into one line |

The columns, in order:

```text
company, role, advert, source, location, employment,
pay_min, pay_max, pay_basis, pay_advertised,
skills, values, confidence, years_asked, needs_check, research,
status, listing, found, posted, closes, applied, advert_changed,
follow_up, contact, referral, why_not, tags, motivation,
dealbreaker, archived, folder
```

The file follows [RFC 4180](https://www.rfc-editor.org/info/rfc4180/), in Python's `excel` dialect. Fields are separated by commas. A field holding a comma, a quote or a line break is put in double quotes, and a quote inside is doubled. Every record ends in CRLF, the last included, on every system. The text is UTF-8.

A file written with `--output` or by `tracker_csv_file` starts with the UTF-8 byte order mark, so Excel reads its accents and symbols right. Stdout never has one, as another program may not expect it.

Advert text and the AI's answers are in the file, and a spreadsheet runs a cell that starts like a formula. So a value that starts with `=`, `+`, `-`, `@`, a tab or a line break gets a `'` in front. So do the full-width `＝`, `＋`, `－` and `＠`. A plain number such as `-5` or `2.5` is left as it is. A title such as `@Home Engineer` is written `'@Home Engineer`: a spreadsheet shows it as text, and a script reading the file sees the `'`.

How the file is written:

| Case | What happens |
|---|---|
| The name | It must end in `.csv`, in capitals or not, so a slip cannot replace `config.toml` or a note. It is never inside rolecrawl's own folder |
| A relative path after `--output` | It starts from the folder you are in |
| The file is there already | It is replaced without a question. A file with the same bytes is left alone |
| The path is a symbolic link | The file it points to is replaced, and the link stays. Both names must end in `.csv` |
| While it is written | It goes through a temporary file beside it, so nothing ever reads half a file. A failure removes the temporary file |
| Who can read it | On Linux and macOS, only you, even when others could read the file before, and even when its bytes are unchanged. On Windows it takes its folder's permissions |
| A role's `Index` note cannot be read | That role is left out, with a warning naming its folder. The exit code is still 0 |
| The `Roles/` folder is there, with no roles | The header is written alone, and the exit code is 0 |
| There is no `Roles/` folder, or it cannot be read | It exits with code 1, and nothing is written. Before the first run, it says "No roles folder at" and the path. Later, it says that your vault or the folder of your roles is not there or cannot be read, and what to check |

<a id="cards-you-add"></a>

## ➕ Cards you add

The plus on the To add column makes a card: a note in `Roles/`, beside the role folders, named after the title you type. rolecrawl reads it, and writes only its status and the two properties below. It never treats a card you add as a role note, even when a view of your own gives it `company` and `role`. So no command stops for one. A note directly in `Roles/` is a card you add while its `status` is To add, Adding, Add failed or Added. The code calls it a `stub`.

| Property | Written by | Values |
|---|---|---|
| `advert` | You | The advert's link, shown as "Advert link". Required |
| `draft_when_added` | You | A checkbox, shown as "Draft when added": tick it to have the role drafted once added. A new role is added at To draft instead of Shortlisted. A role the tracker has already keeps its status |
| `why_failed` | The watcher | Why it failed, in fixed words. It and `added` are emptied when the card is added again |
| `added` | The watcher | A link to the role's `Index`, in `Roles/` or `Archive/` |

The title is taken as the company's name, unless it is still "Untitled" or "Untitled 2". The body, below the properties, is taken as the advert's text when it holds any. Obsidian also gives the card an empty `location`, which is ignored. A card at Added [goes to the bin](development/board-and-watcher.md#a-card-once-its-role-is-there) after a minute, and one that stays there can be deleted at any time. A card you add that you drag to any other column is left alone, and leaves the board.

<a id="role-notes"></a>

## 📓 Role notes

Each role is a folder in `Roles/` named "Company, Role - Location". The location is your country, your region or Worldwide. It's left off when the advert names no countries, or when the title already names it, as in "Software Engineer (UK)". The folder holds four notes:

| Note | What's in it |
|---|---|
| `Index` | The role's properties, which the tracker reads, then Summary, Fit, Before you apply, Details and My notes. Summary has up to three facts about the company, from the light research. Fit ends with the gaps, and what the ratings mean. "Before you apply" holds only what to check or do, such as a currency that was assumed. Details has how the pay was worked out, the years asked, and when and where the advert was found. The pipeline never writes below "My notes" |
| `Ad` | The advert word for word, and nothing else. When you pasted its text, the title on its first line is plain text, as [the role's title](#adding-an-advert-by-hand) is. Its link, source and copy date are properties. `source` says where the text was read: the job board or feed, `careers` for a company's own page, or `pasted`. So it differs from `Index`, where a role you added has `by hand`. An advert first found on a job feed also has the feed's link, in `found_on`. For Himalayas that is the advert's link too, and `Index` shows the employer's own page |
| `Company` | One profile of the employer. Its first sentence says "Quick research" when it comes from a run, `./rolecrawl add` or a card at To add, also one you moved back there. It says "Full research" once the company was researched for a draft. Then come Mission, Values, Culture, Benefits, What employees say, Certifications, Recent news, Red flags, Where they hire and Sources |
| `Application` | What you need to apply: the sections below, then Documents and Log |

None of them has a title. Obsidian shows the file name above the note, and the folder names the role. `Index` has the company and role as properties. With Obsidian's inline title turned off, or in another Markdown viewer, a note starts at its first `##` heading. Notes written before 5.1.0 keep theirs until you accept [the offer in `init`](operations.md#take-the-titles-out-of-older-notes).

The sections come in the same order in every role. One with nothing in it is left out, so a missing "Red flags" means that none were found. A new `Application` note has no section until its role is prepared. Notes from earlier versions keep the sections they have: "Gaps" on its own, and "Not found" or "Not prepared yet" where there is nothing.

What you type into `Company` or `Application` is kept. A section of your own stays, below the ones above. So does text above the first section, in Log or under Documents. When research or a new draft replaces a section, the old text moves to **Earlier research**, the note's last section. It is dated, and named after the section it came from. A draft and `./rolecrawl research` move every section they replace there, changed by you or not. When you [move a card back](applications.md#moving-a-card-back) for new research, only a section that you changed goes there, or one from an earlier version. The rest goes to the bin. Delete what you do not need: drafting never reads it. Say why you want the job in the `motivation` property. For other remarks of your own, use "My notes" in `Index`. rolecrawl never writes to either, and drafting reads both.

The deep research (`./rolecrawl research`, or the first step of a draft) fills these sections of the `Application` note:

| Section | What it gives you |
|---|---|
| What they want most | The four to six things the employer most wants, ranked, each with your best evidence |
| Must-haves against the evidence | Every other stated requirement, rated Strong, Partial or Gap |
| Gaps for the letter | For you, as [the letter never says what you lack](application-rules.md#what-the-letter-says-about-gaps). For each gap in the two tables above: what is missing, what the letter can use, and an honest answer to have ready |
| Their words | The company's own phrases, quoted with sources, for you to read |
| Who to address and tone | A name only when the advert gives one, and how formal to be |
| Reasons to want this job | Concrete facts about the product or the team's problem, tied to your own work or interests, for you to check |
| How the letter could open | Two drafts of the first paragraph |
| Questions to ask them | For the interview |

Documents lists every file in the role's documents folder that is neither one of its notes nor hidden. That includes the tailored CV and cover letter, and any file you add yourself, such as `Form answers.md`. If you rename the role's folder outside Obsidian, links to its old name stay there as if you had typed them. Delete those by hand. Log is a dated line for each research, draft and check.

<a id="the-board"></a>

## 📋 The board

The Pipeline view is the board, with a column per status. A card shows only what decides your next move:

| On the card | From | Shows |
|---|---|---|
| Company and role | `company`, `role` | A link to the role's `Index` |
| Fit | `skills`, `values` | "Skills High" and "Values Medium", coloured by rating. A rating the role does not have is left out |
| Location | `location` | "Remote, UK" |
| Pay | `pay_min`, `pay_max`, `pay_advertised` | "€60k to €85k", "(market)" after a market estimate, the advert's words such as "€600 per day", or "Pay unknown" |
| After the pay, when it applies | `listing`, `closes`, `advert_changed` | "Advert closed". Otherwise "Closes 14 Jan", orange inside a week and red once passed. "Advert changed" once the advert was edited |
| Advert link | `advert` | The advert's link, which you paste into a card you add |
| Motivation | `motivation` | Your sentence. A Shortlisted card without one shows "Add motivation", and a role's card in another column leaves the row out |
| Draft when added | `draft_when_added` | A checkbox on a card you add: the role is added at the status To draft, to be drafted |

Obsidian prints each field's name above its value on a card, and a dash where there is none. The CSS snippet leaves "Motivation" and "Draft when added" off a role's card while they are empty and nothing is shown below them. Every card keeps the space for them. A value takes one line, cut at the card's edge. A card shows its values but is not where you edit them: open it, or use a table view. A status can be changed there too, [without dragging](daily-use.md#move-a-card-without-dragging). A card you add shows its own title where a role shows its company and role. The board shows each role's `Index`, and cards you add in To add, Adding and Add failed.

The board always shows every column, the empty ones too. Obsidian has no setting to hide an empty column and keep the order.

The other views are tables, of seven columns at most:

| View | Roles | For |
|---|---|---|
| Open roles | Not yet applied for | Comparing them side by side, changing a status and typing a motivation |
| Applied | From Applied on | When you applied, and where each one is now, which you can change |
| All roles | Every role | How the pay was worked out, how confident the review was, and why you passed on a role. The status is a coloured badge there, and cannot be changed |

<a id="alerts"></a>

## 🔔 Alerts

An alert says what happened in its title. Its message gives the reason in a few words, and one thing to do when there is one. The whole reason is where you would look next: `Status.md`, the card or note that the alert names, or a [log](#where-your-files-live).

| What happened | Alert | What the pipeline does |
|---|---|---|
| A run stopped (no network or vault, settings to fix, the AI out of reach, or [every review failed](how-it-works.md#when-a-review-fails)) | "The run stopped", with the reason, and whether the next run makes up for it | An advert that was not reviewed is not remembered as seen, so the next run covers it. Roles found before the AI went out of reach are added first |
| On Linux, systemd could not start a scheduled run: rolecrawl, or the Python it ran on, is no longer where the schedule looks | "The run could not start", with how to schedule it again and how to turn it off. On the desktop only | No run starts until you do one of the two |
| `./rolecrawl watch --runs` stopped a run that was still going after 150 minutes | "The run stopped", with that reason | The next run reads the adverts it did not finish |
| A run is due, and `./rolecrawl watch --runs` has found no vault for 10 minutes | "The run stopped", with what to check. Once for each run that is due | The run starts once the vault is back, if that is the same day. If not, the next run is the next one due |
| A run that the watcher did not start is still going after 150 minutes, and a later run or the watcher finds it | "The run stopped", with when that run started. Once for each such run | No other run starts until it ends. Restart the computer, or end the process that `Status.md` gives the number of |
| A draft still failed its checks after being written three times, or stopped before it finished | "A draft failed", naming the role. When the first failure quotes nothing of yours, such as a page count or a missing PDF, it names that too | The card moves to Draft failed; the role's `Application` note says why. A draft that stopped before writing there has the details in the watcher's log |
| The AI is out of reach while drafting or adding: not signed in, a usage limit, the month's budget, the day's limit of calls | "Drafting is waiting", "Adding is waiting" or, for the day's limit of calls, "Drafting and adding are waiting", once for each reason | The card goes back to To draft or To add. That kind of work pauses for 30 minutes, or until midnight for the day's limit. Then the watcher [asks the AI a short question](how-it-works.md#when-the-ai-is-out-of-reach), and pauses again until it is answered. `Status.md` says which work is waiting too, with the reason |
| A card you add went to Add failed | "An advert could not be added", naming the card, with the reason and what to do in fixed words. When more than one fails before the last is tried, one alert says how many: "5 adverts could not be added". It gives the reason when they share one. It comes at most 10 minutes after the first failed | The card waits in Add failed until you move it back to To add. Its `why_failed` has the whole reason |
| A role you moved back to To add keeps the research it had. Its advert has closed or cannot be read, a check stopped it, the research failed, or it was not certain that you moved the card | "A company was not researched again", naming the role and the reason in fixed words | The card goes back to Shortlisted, or to where it was when the move was not certain. The Log in the role's `Application` note has the whole reason |
| For 10 minutes, a role's notes could not take what came of researching its company again. Another program has one open, or the disk is full | "New research is waiting", once, naming the role. The Log or the watcher's log says which note | The watcher keeps the AI's answer and tries again every minute, with no second call. The card waits in Adding or To draft meanwhile. A restarted watcher waits 10 minutes afresh |
| A check before work stops adding: role notes in an older layout, an unfilled `Evidence.md` | "Adding is waiting" too, once, with what to put right. For a rarer check, it sends you to the watcher's log | Cards stay in To add, and adding pauses for 30 minutes |
| A role's `Index` is unreadable, or another of its notes is not UTF-8 text | "A card is being skipped", once for that card | Every other card carries on |
| On Windows, a role's folder in Not applying has been refused a move to `Archive/` for 2 hours | "A card cannot be archived", once for that folder, naming it | The watcher tries again at every look. Once the folder moves, or its card leaves Not applying, a later refusal waits 2 hours afresh. So does a restarted watcher |
| A card's status has been none of the board's for a minute, so the Pipeline does not show it | "A card is on no column", naming the card, its status and the one you may have meant. Once for each card, or once for each status of your own | The card stays as it is. `Status.md` lists it until its status is one of the board's |
| `config.toml` was changed while the watcher runs, and has a mistake | "Your settings need fixing", once, naming the settings to fix, or two of them and how many more | The watcher keeps the settings from before, and starts no run. Once the file is right, it uses it by itself, and makes the run that was due. A run that a timer or you start stops, as above |
| A note was being written when rolecrawl stopped, and has been changed since, or is not there | "A note could not be finished", naming the note and the folder with its full text | The note stays as it is. Copy what is missing from its file in `backups/unfinished-notes/` |
| A run added roles | "4 new roles, 2 rated High". It names no company. The desktop has it at the end of every run, with what closed and what went wrong, and "No new roles today" when there are none | The cards are in Shortlisted |
| One draft is ready, and no other can be written now | "Draft ready", naming the role | The card is in Ready to apply |
| More than one is ready, and no other can be written now | "3 drafts ready", naming none. A draft that failed has its own alert | The cards are in Ready to apply. One you have moved on is not counted |

`notify_about` in [Configuration](configuration.md#housekeeping) says which alerts you want. The last three rows are `"new roles"` and `"drafts"`. Every other row is `"problems"`. Nothing tells you of new roles or a ready draft when you see the work end in your terminal. That is so for `./rolecrawl run`, `./rolecrawl draft` and `./rolecrawl watch --once`.

Alerts go to `notify_url`, and to a desktop notification: through `notify-send` on Linux, where it is installed, and through `osascript` on macOS. Windows shows no desktop alerts from rolecrawl, so set `notify_url` there. A scheduled run that was killed cannot send an alert. On Linux, systemd then sends "The run stopped" for it, without the reason. A run you start yourself at a terminal shows its stop on screen instead, and leaves `Status.md` as it was. A run counts as started at a terminal when its stderr is one, even with its input from a file. [Alerts](alerts.md) says how to receive them on your phone.

<a id="where-your-files-live"></a>

## 📁 Where your files live

The project folder holds only the code and the files that ship with it. Everything that's yours lives in four folders. On Linux and macOS they are the ones the [XDG Base Directory specification](https://specifications.freedesktop.org/basedir/latest/) sets out. On Windows they are in Microsoft's [known folders](https://learn.microsoft.com/en-us/windows/win32/shell/knownfolderid): your settings in the roaming `%APPDATA%`, and the rest in `%LOCALAPPDATA%`, which stays on the machine. So updating, cloning again or deleting the project never touches them.

| Folder on Linux and macOS | On Windows | What's in it | Back it up? |
|---|---|---|---|
| `~/.config/rolecrawl/` | `%APPDATA%\rolecrawl\` | `config.toml`, the API key file, and your copies of shipped files | Yes |
| `~/.local/share/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\data\` | The job boards your runs found (`companies.json`), the AI's verdicts (`reviews/`), pay data and backups | Yes |
| `~/.local/state/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\state\` | History between runs: the adverts already seen, their fingerprints, source health, and the logs (`logs/`) | Worth it: without it, every advert is reviewed again |
| `~/.cache/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\cache\` | Each run's raw adverts, the downloaded company registry and the PDFs of a preview | No: they are made again |

The sections below name each folder by its Linux and macOS path. On Windows, read each one as the folder beside it in this table. [Linux, macOS and Windows](#linux-macos-and-windows) lists everything else that differs. If your Windows profile roams, `config.toml` follows you to another machine. Check there that the folder `vault` names exists.

If you set `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_STATE_HOME` or `XDG_CACHE_HOME`, the matching folder goes there instead, on every system, Windows included. As the specification says, a relative path in one of these is ignored. On Windows, an `APPDATA` or `LOCALAPPDATA` that is unset or relative is read as `AppData\Roaming` or `AppData\Local` in your profile folder. On Linux and macOS, the folders, and a new `config.toml`, are created readable only by you. A settings folder or `config.toml` that is already there keeps the permissions it has. To close them to others, run `chmod 700` on the folder and `chmod 600` on the file. On Windows, they take the permissions of the folder they are made in. The cache folder holds a `CACHEDIR.TAG` file, which tells backup tools such as Borg, restic and GNU tar to skip it.

With Claude Code or Codex, each call also gets a folder of its own for as long as it runs. It is `rolecrawl-ai-<random>` in the system's temporary folder (`TMPDIR`, or `/tmp`), readable by you alone. rolecrawl puts nothing in it, but for an empty file named `in-use` on Windows. It removes the folder when the call ends, even when it ran out of time. One that a killed rolecrawl left is removed by the next command. On Windows the temporary folder is `%TEMP%`, which is inside your profile. Python 3.12.4 and later make the folder readable by you alone there too.

For Codex, it also holds the call's instructions and what Codex saves while it works, until the call ends.

rolecrawl reads and writes every text file as UTF-8, with LF line endings, on every system. That covers your settings, your own copies, the notes in your vault and its own files. So save a file you edit, such as `config.toml`, as UTF-8. A file saved with CRLF line endings is read the same. Role notes and `Status.md` are rewritten only when their text changes, so CRLF there is left as it is.

<a id="linux-macos-and-windows"></a>

## 🌍 Linux, macOS and Windows

<!-- Written from src/rolecrawl/systems.py by scripts/build_reference.py: change it there, then run that. -->

rolecrawl runs on Linux, macOS and Windows. Linux is tested in CI and by hand. macOS and Windows are tested in CI only: [Tested on](operations.md#tested-on) lists what is still to be tried on a real machine. Developing rolecrawl itself needs Linux or macOS. This table lists everything that differs between the three systems. Each change that makes a system behave differently changes its row.

| | Linux | macOS | Windows |
|---|---|---|---|
| Supported | Yes | Yes | Yes, to run it. Developing rolecrawl needs Linux or macOS |
| How to get it | A clone of the repository, or `pipx install rolecrawl` | A clone of the repository, or `pipx install rolecrawl` | `pipx install rolecrawl`, which gives `rolecrawl.exe` and is recommended; or a clone of the repository |
| How a command is typed from a clone, and how messages name it | `./rolecrawl <command>` | `./rolecrawl <command>` | `python rolecrawl <command>`, since Windows runs no shebang line |
| Your settings, the key file and your own copies | `~/.config/rolecrawl/` | `~/.config/rolecrawl/` | `%APPDATA%\rolecrawl\` |
| Data worth backing up | `~/.local/share/rolecrawl/` | `~/.local/share/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\data\` |
| History between runs, and the logs | `~/.local/state/rolecrawl/` | `~/.local/state/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\state\` |
| The cache | `~/.cache/rolecrawl/` | `~/.cache/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\cache\` |
| A `\` in `tracker_folder` | Part of a folder's name | Part of a folder's name | Between folders, as `/` is |
| `~name` in `tracker_csv_file`, for another user's folder | That user's folder | That user's folder | Refused, since Windows only guesses where it is |
| A warning when the key file can be read by other users | Yes | Yes | No: Windows keeps no such permission |
| Moving a file another program has open | Done at once | Done at once | Tried again for up to 2 seconds |
| A path of 260 characters or more | Written | Written | Stops the command, unless long paths are on |
| What `rolecrawl schedule` sets up | A systemd timer for the runs and a service for the watcher, or lines for `crontab -e` without systemd | A LaunchAgent that starts the watcher at login, and the watcher starts the runs | A Task Scheduler task that starts the watcher at logon, and the watcher starts the runs |
| Runs and the watcher while you are logged out | With `loginctl enable-linger`, run once; with cron, yes | No: a LaunchAgent runs only while you are logged in | No: the task runs only in your own session, while you are logged on |
| A run missed while the computer was off or asleep | Run at the next start or login; skipped with cron | Run on waking or at the next login, the same day only | Run on waking or at the next logon, the same day only |
| The watcher, when it stops | Started again after 30 seconds, if it stopped with an error; with cron, left stopped | Started again after 30 seconds, however it stopped | Started again every minute, up to 255 times, if Task Scheduler counts it as failed |
| Where the browser that prints PDFs is looked for | `CHROME_PATH`, then `PATH`, then Playwright's copy | `CHROME_PATH`, then `PATH`, then Chrome, Chromium or Edge in `/Applications`, then Playwright's copy | `CHROME_PATH`, then Chrome, Chromium or Edge where their installers put them, then Playwright's copy |
| The text `check` reads from a PDF | `pdftotext` (`poppler-utils`), else the HTML | `pdftotext` (`brew install poppler`), else the HTML | `pdftotext` (poppler from conda-forge or Scoop), else the HTML |
| How it is tested | In CI on every change, and by hand | In CI on every change | In CI on every change |
| How Claude Code (`claude`) is found | On `PATH`, and in the newest Node that nvm installed | On `PATH`, and in the newest Node that nvm installed | `claude.exe` on `PATH`. An npm install's `claude.cmd` stops with how to install `claude.exe` |
| Colour and bold text | At a terminal | At a terminal | At a console that takes escape codes |
| A role's folder still refused a move to Archive after 2 hours | Never: a refused move is reported as an error at once | Never: a refused move is reported as an error at once | One alert naming the folder, and it is still tried at every look |
| A note only in the cloud, such as an iCloud Drive or OneDrive placeholder | Read as any note | Left unread by the watcher until it is downloaded | Left unread by the watcher until it is downloaded |
| Desktop alerts | Through `notify-send`, where it is installed, with rolecrawl's mark | Through `osascript`, without the mark | None: alerts go to `notify_url` |

<a id="files"></a>

## 📄 Files

Each file rolecrawl reads or writes outside the code, by folder. `<date>` is the day, such as `2026-01-31`, and `<time>` the time, such as `073015`.

### Your settings: `~/.config/rolecrawl/`

| File | What it is |
|---|---|
| `config.toml` | Your settings ([Configuration](configuration.md)) |
| `config.toml.<date>-<time>.bak` | A copy of `config.toml` that `./rolecrawl init` kept before changing it |
| `env` | Optional: the key or token of your AI, such as `OPENAI_API_KEY=...`, readable by you alone (`chmod 600`). Every command reads it, and so do the systemd services; see [The key file](#the-key-file) |
| `prompts/`, `data/`, `templates/` | Your own copies of shipped files, which win over the shipped ones ([Customising](customising.md)) |
| The file `secrets_file` names | Optional, anywhere you choose: private values for PDFs, such as `password = "..."`. Keep it readable by you alone: on Linux and macOS, a file others can read gives a warning |
| The file `tracker_csv_file` names | Optional, anywhere outside rolecrawl's own folder: a [CSV export](#csv-export) of every role, rewritten after each run. On Linux and macOS it is readable only by you |

### Worth backing up: `~/.local/share/rolecrawl/`

| File | What it is |
|---|---|
| `companies.json` | The job boards your runs found, added to the shipped list |
| `reviews/<date>_reviewed.json` | The AI's verdict on every advert it reviewed that day, or the error of a review that failed. Kept, because calibration reads them all. The verdict on a role you added yourself also has `by_hand`, and `would_drop` with the reasons a run would have left it out. A run's own verdict on the same advert is kept beside it. `by` says which AI and model gave the verdict. An entry from before that was kept has none |
| `reviews/<date>_reviewed.json.damaged` | A reviews file that could not be read, set aside as it was. The calibration report leaves its verdicts out. Delete it if you do not need them |
| `market_pay.json` | Published salary figures, fetched at most once every 30 days |
| `backups/migrate-roles-<date>-<time>/` | A copy of the Roles folder taken by `./rolecrawl migrate --apply` |
| `backups/restructure-roles-<date>-<time>/` | A copy of the Roles folder taken by `./rolecrawl init` before it converted role notes to the Company and Application layout |
| `backups/rename-statuses-<date>-<time>/` | A copy of the Roles folder, the tracker's base file, CSS snippet and `types.json`, taken by `./rolecrawl init` before it renamed Generate to To draft |
| `backups/tracker-<date>-<time>/` | A copy of the tracker's base file, CSS snippet and `types.json`, taken by `./rolecrawl init` before it rewrote views that were out of date. It has the base file alone when only its folder, a label or a column's name changed |
| `backups/change-notes-<date>-<time>/` | A copy of each note `./rolecrawl init` gave the clearer properties or took the title out of, made before it changed the note. An older copy is in `remove-headings-<date>-<time>` |
| `backups/unfinished-notes/` | The full text of each note that was cut off while it was written, and that you had changed or moved since. Each file is named after the role, the note and the time. Delete one once you have what you need from it |

### History between runs: `~/.local/state/rolecrawl/`

| File | What it is |
|---|---|
| `seen.json` | Every advert already reviewed. To have one reviewed again, [add it](operations.md#review-a-role-again). An address after `declined: ` is an advert that the AI has declined ([When a review fails](development/pipeline.md#when-a-review-fails)) |
| `fingerprints.json` | Each reviewed advert's title, location, pay and text, to spot edits |
| `source_health.json` | Whether each job board and feed answered, and how many adverts it gave |
| `board_only.json` | Companies seen only on job boards, with the days each was seen |
| `direct_misses.json` | Companies with no job board of their own found, left for a week before looking again |
| `registry_status.json` | Job boards discovery could not reach, skipped for a week |
| `discover_last.json` | When discovery last ran, and how many job boards it checked and kept |
| `missing.json` | Tracked roles missing from their job board, counted until a second miss marks them Closed |
| `robots.json` | Each site's robots.txt, kept for a day |
| `bin.json` | The day [the bin](undo.md#the-bin) was last looked at |
| `cards.json` | For each role on the board, its last known status, when its note was saved with it, and its advert's link. A role with no link has its company and job title here instead. Also, fingerprints of the note's text and of the research rolecrawl wrote. They tell the watcher [that you moved a card back](development/board-and-watcher.md#how-the-watcher-tells-that-you-moved-a-card-back). For a card you moved to Applied, the day is here too, until the note has it. So is whether the card ever left that column, or a later one, with no date. While a company is researched again, the AI's answer and the advert's text are here too, until the notes have them. All this goes within a day once the role's folder is gone from `Roles/` and `Archive/`. What still waits for its notes stays for up to 30 days, as you may only have renamed the folder. It never goes to a role with another advert. Without this file, rolecrawl cannot tell which research it wrote, so none of that goes to the bin |
| `feeds.json` | When a run last read the job feeds, so that runs read them at most every six hours. A run that could reach none of them does not count |
| `usage.json` | Spend and tokens by month, for an AI paid by use. For every AI, the count of calls for each day of this month, for `max_calls_per_day` |
| `watch.json` | The last daily run `./rolecrawl watch --runs` started, whether it is still going, and the day one was last started again. The run days and times it goes by are here too, and since when. Also, the roles whose draft was cut off once, and those whose `.applied` could not be written yet. Also, for each card renamed from an old status name, the status it was last at after its draft. For each card in Adding whose review is paid for, or whose note could not be written, the status it is to be given. For each card whose note still goes to the bin, its role, a fingerprint of its text and since when. For each link added from the board, the role it became, so that [a card that comes back](development/board-and-watcher.md#a-card-once-its-role-is-there) is not paid for again |
| `status.json` | When the watcher of this computer last wrote in `Status.md`, to tell it from one on another computer that shares the vault |
| `writing/` | The text of a note while it is being written, for a moment. A file stays there only when a write was cut off, and the next command puts that note right ([A write that is cut off](development/shared-files.md#a-write-that-is-cut-off)) |
| `init_answers.json` | Your answers so far in a setup that has not finished, your name and your CV's path included. It never holds a key. Only you can read it. The next `./rolecrawl init` goes on from them, and removes the file once your settings are written |
| `cv.json` | Where the CV you gave last is, so `./rolecrawl init` can name it. It holds the path alone. Only you can read it |
| `notices.json` | Which messages meant to be read once have been shown, so that they do not come back |
| `ai/codex/` | The folder that Codex uses in place of `~/.codex` when rolecrawl starts it. It holds links to your own Codex's sign-in (`auth.json`, `auth.lock`), its list of models and an identifier it makes for itself. Anything else that Codex leaves there is deleted after each call. You can delete the folder while nothing runs, unless you signed in there for rolecrawl alone |
| `state.lock` | An empty file that a run, the watcher and other commands lock in turn while they save shared files. Never delete it, even while nothing runs |
| `working/` | A small file for each role drafted on this computer, one for the watcher and one for the run. Each is locked while that work goes on, so a draft that was cut off is known from one still going. The names are codes, and the files hold no text of yours. Never delete one while rolecrawl runs |
| `logs/pipeline.log` | What each run did, with timestamps, however it was started |
| `logs/watch.log` | What the watcher did with your cards, with timestamps. On Linux the journal has the same log lines, and warnings about the key file too. On macOS the LaunchAgent adds anything else the watcher prints |
| `logs/discover.log` | What each discovery sweep did. When a run starts the sweep, everything it prints goes here, results and messages alike, whether or not the run has `-q` |
| `logs/watch.alive` | The time the watcher last read the board, every 30 seconds or so, and whether it starts the runs (`runs=yes` or `runs=no`). When it could read every card, `looked=` says when that was, for the next watcher. [When the heartbeat is old](#when-the-heartbeat-is-old) says what reads it |
| `logs/crash-<date>-<time>.log` | The details of a crash, for a bug report: the command, the version and the traceback |
| `logs/ai-error.log` | What the AI said the last time a call failed, with the time and the AI's name. No message, note or alert repeats it, as it can quote what the AI was sent |

Keep this folder on a local disk. On a network file system such as NFS, the lock on `state.lock` may fail to keep two processes apart ([Shared files and the lock](development/shared-files.md#shared-files-and-the-lock)).

#### When the heartbeat is old

`logs/watch.alive` is the watcher's heartbeat. It is old when the watcher has not read every card for two minutes, or could not write the file. That can mean that the watcher stopped. It can also be running, with a note it cannot read, or a full disk. A vault that is not there, or that it cannot read or write to, makes it old too, as no card is acted on then. So does a `Roles/` folder that has gone. One that is empty, or not made yet, does not.

| What reads it | With an old heartbeat |
|---|---|
| `./rolecrawl schedule --show` | Says that the watcher is not answering, while one is running. With none running, it says so. On macOS and Windows, with a schedule installed, it says "not answering" then too. For a systemd service it asks systemd instead, and says that the board is being watched while the service is active |
| The container's health check | The container is `unhealthy`, and keeps running ([Running on a server](deployment.md)) |
| The next watcher that starts | It counts a card you moved since then as moved while nobody watched. So the card's documents stay ([Moving a card back](applications.md#moving-a-card-back)) |
| `./rolecrawl init`, before it changes older notes | The same, for a card you moved that the watcher has not read since |

A second watcher never starts because of it. Whether one is running goes by the lock in `working/`, not by the heartbeat. The daily run has a lock of its own, so it never starts twice either.

### Safe to delete: `~/.cache/rolecrawl/`

| File | What it is |
|---|---|
| `CACHEDIR.TAG` | Tells backup tools to skip this folder |
| `listings/<date>_listings.json` | Every advert a run collected. Deleted after `keep_run_files_days` |
| `listings/<date>_discards.jsonl` | Every advert your rules dropped. `rule` is the first one it broke, and `matched` has the settings behind that one, with what matched. A run reads no further. Deleted after `keep_run_files_days` |
| `preview/` | The PDFs that `./rolecrawl preview` made. They have your contact details, and no value from `secrets_file`. A preview writes over the last one of the same name, and a theme you tried keeps its own, such as `cv-banner.pdf` |
| `registry.json` | The company registry discovery sweeps, downloaded again weekly |

### In your vault

| File | What it is |
|---|---|
| `<tracker_folder>/Tracker.base` | The tracker: Pipeline, Open roles, Applied and All roles. A tracker made before 5.1.0 has `Job search tracker.base`, which is used until you [rename it](operations.md#rename-the-board). With both, `Tracker.base` is used. Only `./rolecrawl tracker` and `./rolecrawl init` write this file: a run and the watcher never do |
| `<tracker_folder>/Status values.md` | A note whose `status` lists every one, so that Obsidian offers them all when you type a status. It is not a role, and no view or count has it. Obsidian warns there that the property has another type, which is expected. `./rolecrawl init` offers to write it when it is missing or lacks a status. `./rolecrawl tracker` writes it too, with everything else of the board, over any view you changed. A note of your own with that name stays |
| `<tracker_folder>/Status.md` | What needs you, as `./rolecrawl status` says it, or that nothing does. Then the last and next run, the watcher, any drafting, and the AI with its cost and calls. A run that stops at a terminal does not write it, and nothing does while the vault is away |
| `<tracker_folder>/Roles/<Company>, <Role> - <Location>/` | A role's notes ([Role notes](#role-notes)), and its tailored CV and cover letter as HTML and PDF |
| `<tracker_folder>/Roles/<title>.md` | A card you made with the plus on To add ([Cards you add](#cards-you-add)). It goes to `.bin/` a minute after it is Added |
| `<tracker_folder>/.bin/<role's folder>/<date>-<time> <what>/` | [The bin](undo.md#the-bin): earlier drafts, cards you added, and what you moved a card back from, for `keep_binned_days`. `About this.txt` in each folder says what is there and when it goes |
| `.../Earlier documents/<date>-<time>/` | Inside a role's folder: the CV and cover letter from before a new draft, for a role you applied for. A file of your own that had the new draft's name goes there too. Nothing deletes them |
| `.../.applied` | Inside a role's folder: a hidden text file that says you may have applied, so its documents [never go to the bin](undo.md#what-is-deleted-and-what-never-is). It is not listed as a document |
| `<tracker_folder>/Archive/` | The roles you moved to Not applying, in the same layout |
| `<tracker_folder>/Runs/<date>-<time>.md` | One note per run, named by when it started, such as `2026-12-23-1830.md`. If that name is taken, the seconds are added. A note that is there is never replaced. Notes named by the date alone come from earlier versions, and stay as they are |
| `.obsidian/snippets/job-tracker.css` | The colours of the tracker's pills. `./rolecrawl tracker` writes it, and `./rolecrawl init` offers to when it is an earlier version's. One you changed here stays, unless you have [your own copy of the template](customising.md#change-a-file-for-yourself), which replaces it. The rename of Generate replaces it too. Whatever replaces one you changed first copies it to `~/.local/share/rolecrawl/backups/` |
| `.obsidian/types.json` | Obsidian's property types. `./rolecrawl tracker` adds the role properties and keeps the rest. It makes `draft_when_added` a checkbox and `status` text, in every note of the vault. If you gave `status` a type of your own, that stays. A device that does not sync this folder needs [the type of `status` set by hand](vault-sync.md#a-device-that-gets-no-obsidian-folder) |

With `documents_dir` set, the tailored documents go in `<documents_dir>/<Company>, <Role> - <Location>/` instead of the role's folder. `Earlier documents` and `.applied` go there with them, and the bin is `<documents_dir>/.bin/`. While the role's folder there is missing or cannot be written to, `.applied` goes in the one in the vault.

The CV is saved as `<Your name> - <Company>.html` and the letter as `<Your name> - Cover letter (<Company>).html`, each with its PDF beside it.

These folder and file names are made from the company, the role, the location and your name. The rules are the same on every system, so a vault that syncs to Windows never holds a name Windows cannot open:

| Rule | What it means |
|---|---|
| Characters left out | Any that a file name cannot hold on Linux, macOS or Windows, Obsidian's `#`, `^`, `[`, `]` and `%%`, and control characters. So are characters no one can see: zero-width spaces and the marks that set a text's direction. Those that join an emoji, or the letters of a word in Persian or Hindi, stay. A tab or line break becomes a space |
| Spaces | Runs of spaces are closed up |
| Length | A role's folder name is cut at 120 characters. Only the first 100 characters of a company go into a document's name. A name of over 255 bytes is cut to 240, as most systems take no more: 85 Chinese characters are 255 bytes |
| The end of a folder's name | Dots and spaces there are dropped, after the cut |
| Names Windows keeps for devices | `CON`, `NUL` and the rest get a `_` after them, before a dot too: `NUL.txt` becomes `NUL_.txt` |
| Nothing left | The name is `Untitled` |

So a company called `Acme / Labs` gives `<Your name> - Acme Labs.html`. A name that breaks none of these rules is used as it is. Documents saved under your name as you typed it are still found.

Names are cut only at those lengths, and never to fit a path. On Windows, a path of 260 characters or more stops the command with a message, unless long paths are on.

### Outside these folders

| File | What it is |
|---|---|
| `~/rolecrawl-demo/`, or the folder `--folder` names | What `./rolecrawl demo` made: a vault of its own, with nothing of yours in it. Delete it when you have seen it |
| `~/.config/systemd/user/rolecrawl.timer`, `rolecrawl.service`, `rolecrawl-watch.service`, `rolecrawl-failed.service` | The schedule, written by `./rolecrawl schedule`. It goes in this folder whatever `XDG_CONFIG_HOME` says, as systemd reads that variable from its own environment |
| `~/.config/systemd/user/<unit>.<date>-<time>.bak` | A unit file you had edited, kept by `./rolecrawl schedule` before it wrote a new one |
| `$XDG_RUNTIME_DIR/rolecrawl-told` | An empty file that a scheduled run on Linux leaves once the desktop has shown why it stopped. With it there, systemd sends no second alert. The next run removes it |
| `~/Library/LaunchAgents/rolecrawl.watch.plist` | On macOS, the LaunchAgent that starts the watcher at login, written by `./rolecrawl schedule`. `./rolecrawl schedule --off` deletes it |
| The task `rolecrawl\watch` in Task Scheduler | On Windows, the task that starts the watcher when you log on, registered by `./rolecrawl schedule`. `./rolecrawl schedule --off` deletes it |

### The code

```
rolecrawl/                 a clone of the repository
  rolecrawl           the launcher: ./rolecrawl <command> (./rolecrawl alone lists them)
  README.md, docs/    this documentation
  pyproject.toml      project metadata, the rolecrawl command, and the Ruff and mypy settings
  Dockerfile          the image for running on a server (docs/deployment.md)
  deploy/             the compose file, .env example, documents server config and Claude Code
                      installer for that
  requirements/       the pinned packages for the image, the build and the checks
  AGENTS.md           conventions and boundaries for coding agents
  src/rolecrawl/      the code, one package (the src layout), and the files it ships with:
    config.example.toml   the settings template; yours is ~/.config/rolecrawl/config.toml
    config.schema.json    the settings' schema, for editors (both made from settings.py)
    prompts/          what the AI is asked, one Markdown file each (see docs/customising.md)
    data/             companies.json (the starting list of company job boards, the same for
                      everyone), and places.toml, tools.toml, gap-labels.toml, market-pay.toml,
                      models.toml and hosts.toml (see docs/customising.md); demo/ is the made-up
                      person, the adverts and the saved answers of ./rolecrawl demo
    templates/        files copied out for you: Evidence.md, a master CV and the tracker's CSS
    systemd/          the run's service, the board watcher's service and the failure alert;
                      ./rolecrawl schedule writes the timer
    cli.py            the commands, each mapped to a module's main()
    demo.py           ./rolecrawl demo: a run of its own, with saved answers in the AI's place
    settings.py       every setting's meaning and default, and the check that runs on load
    init.py, schedule.py   setup, and the schedule from run_days and run_times
    questions.py      the six questions of init, and the page to check
    parts.py          the questions of init --only jobs and --only skills
    choose_ai.py      the question on which AI does the work, and its key
    asking.py         how one question is asked, refused and gone back from
    answers.py        reads and checks each answer to init
    cv.py             reads the CV you have, for init --from
    relocate.py, rename.py   init's moves of files and statuses from older versions
    run.py            stages 0 to 5 and the follow-up checks
    add.py            adds one advert you found, for the command and the board
    discover.py       stage 0: company discovery, started by run.py when due
    collect.py, gate.py, review.py, pay.py, publish.py   one module per stage
    figures.py        how adverts write pay, read for gate.py and pay.py
    reasons.py        why your rules left an advert out, in words
    direct.py         employers' own adverts, and coverage
    changes.py        edited advert detection
    research.py       company research, light and deep
    roles.py          the role folder layout: Index, Ad, Company and Application
    yaml_text.py      reads a property you typed, in each form YAML allows
    restructure.py    brings role folders from an older layout to that one
    places.py         countries, regions and currencies, from data/places.toml
    files.py          the editable files: your copies, prompts, and writing config.toml
    liveness.py       the closed-role check
    calibrate.py      the calibration report
    headings.py       init's offer to take the titles out of older notes, and how it changes a note
    properties.py     init's offer to give older notes the clearer properties
    export.py         the CSV export of every role
    tracker.py        the Obsidian tracker (.base), its CSS snippet and property types
    names.py          each name you meet in more than one place: statuses, card fields, result words, alerts
    systems.py        what differs between Linux, macOS and Windows, for the table above
    watch.py          acts when you move a card on the board
    undo.py           what moving a card back takes away; cards.py knows where each card was
    spent.py          takes a card you added to the bin, once its role is there
    draft.py          stage 7: the CV and cover letter; render.py prints them to PDF
    binned.py         the bin: where what is taken away waits, and what empties it
    safe_html.py      what a draft's HTML may hold
    scratch.py        temporary folders, and removing those a stopped print left
    check_docs.py     stage 8; verify_claims.py is its claim check
    theme.py          the look that your settings give a CV and letter; typefaces.py finds the fonts they name
    pdf_properties.py whose a PDF is, its title and where its links go
    pictures.py       leaves out what a camera wrote into a photo, such as its place
    look.py           a page in rolecrawl's own styles, set tighter when it runs over
    preview.py        your CV and a sample letter as they will look, before any draft
    check_look.py     what did not load in a printed page; fonts.py reads which fonts it asks for and got
    read_back.py      whether a program could read a printed page back
    notify.py         alerts
    migrate.py        one-file role notes into folders
    llm.py            each call to the AI: the day's count, the budget, what it cost and what an error says
    ai.py             the table of the AIs, and the module that reaches each one
    ai_codex.py       ChatGPT, through OpenAI's program Codex
    ai_program.py     finds an AI's program and starts it, for each AI reached that way
    ai_http.py        sends one request to an AI reached over a network; ai_responses.py speaks OpenAI's protocol, for every AI that takes it, and ai_gemini.py Google's
    ui.py             what the commands print: headings, prompts and colour
    common.py         paths, logging, HTTP, text cleaning and state helpers
  scripts/            developer tooling: the commit-message check, build_reference.py and more
  tests/              unittest suite, the golden adverts (golden.json), the test settings (config.toml), the test user's evidence (evidence.md) and answers of each AI (ai/)
```

<a id="environment-variables"></a>

## 🌱 Environment variables

A command's option wins over the setting it matches, such as `--limit` over `max_reviews_per_run`.

| Variable | What it does |
|---|---|
| `ANTHROPIC_API_KEY` | The key for `ai_provider = "anthropic"`, which needs one. Export it, or put it in [the key file](#the-key-file). rolecrawl never passes it to Claude Code |
| `ANTHROPIC_AUTH_TOKEN` | Accepted for `anthropic` in place of `ANTHROPIC_API_KEY`, by `./rolecrawl init` too. The `anthropic` package sends it as a bearer token. rolecrawl never passes it to Claude Code either |
| `ANTHROPIC_BASE_URL`, `ANTHROPIC_CUSTOM_HEADERS` | Read by Claude Code and the `anthropic` package, for a gateway. rolecrawl never takes them from the key file, though the systemd services load them from it. rolecrawl leaves them out of Claude Code's environment while `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` is set ([The key file](#the-key-file)) |
| `DEEPSEEK_API_KEY` | The key for DeepSeek. Needed when `ai_provider`, or the AI of one step, is `deepseek` ([Choosing an AI](choosing-an-ai.md#deepseek)) |
| `GEMINI_API_KEY` | The key for Gemini. Needed when `ai_provider`, or the AI of one step, is `gemini` ([Choosing an AI](choosing-an-ai.md#gemini)). Without it, `GOOGLE_API_KEY` is used |
| `LLAMA_API_KEY` | The key for `llama-cpp`, only when its server was started with one ([Choosing an AI](choosing-an-ai.md#llamacpp)) |
| `LM_API_TOKEN` | A token for `lm-studio`, only when its server asks for one ([Choosing an AI](choosing-an-ai.md#lm-studio)) |
| `MISTRAL_API_KEY` | The key for Mistral. Needed when `ai_provider`, or the AI of one step, is `mistral` ([Choosing an AI](choosing-an-ai.md#mistral)) |
| `OPENAI_API_KEY` | The key for OpenAI. Needed when `ai_provider`, or the AI of one step, is `openai` ([Choosing an AI](choosing-an-ai.md#openai)) |
| `OPENROUTER_API_KEY` | The key for OpenRouter. Needed when `ai_provider`, or the AI of one step, is `openrouter` ([Choosing an AI](choosing-an-ai.md#openrouter)) |
| `ROLECRAWL_AI_KEY` | The key for `openai-compatible`, only when your server asks for one ([Choosing an AI](choosing-an-ai.md#any-other-server)) |
| `XAI_API_KEY` | The key for Grok. Needed when `ai_provider`, or the AI of one step, is `xai` ([Choosing an AI](choosing-an-ai.md#grok)) |
| `SSL_CERT_FILE` | Python's own: a file of certificates to trust, for a network that reads what passes through it |
| `CLAUDE_CODE_OAUTH_TOKEN` | Read by Claude Code itself, where nobody is signed in to it, such as a container. Made with `claude setup-token` ([With a Claude plan](deployment.md#with-a-claude-plan)). Keep it in the environment or [the key file](#the-key-file): rolecrawl's calls skip your Claude Code user settings (`~/.claude/settings.json`) |
| `CLAUDE_CODE_PLUGIN_DIRS` | Left out of the environment rolecrawl gives Claude Code, so no plugin it names loads in rolecrawl's calls ([What Claude Code is given](development/ai-calls.md#what-claude-code-is-given)) |
| `CODEX_HOME` | Where your own Codex keeps its sign-in, `~/.codex` when unset. rolecrawl links to the sign-in there, and gives Codex [a folder of its own](#where-your-files-live) |
| `CODEX_CA_CERTIFICATE` | Codex's own setting for an organisation's certificates, passed on to it |
| `CODEX_API_KEY` | Never passed to Codex, as it would bill each call to that key. Codex uses the way you signed in to it |
| `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_STATE_HOME`, `XDG_CACHE_HOME` | Move the matching folder, on every system ([Where your files live](#where-your-files-live)). A relative path is ignored |
| `ROLECRAWL_HOME` | A folder to use in place of your settings folder (`~/.config/rolecrawl/`, or `%APPDATA%\rolecrawl\` on Windows): `config.toml`, the key file and your copies of shipped files. It wins over `XDG_CONFIG_HOME` |
| `ROLECRAWL_CONFIG` | A settings file to use in place of `config.toml`. The tests use it to read `tests/config.toml` |
| `ROLECRAWL_DEBUG` | Set to anything: a crash shows its full traceback on screen instead of writing a crash report |
| `ROLECRAWL_NO_AI` | Set to anything: no AI is started or asked. A command that needs one stops and says so. The tests set it |
| `ROLECRAWL_NO_ALERTS` | Set to anything: no desktop notification, nothing sent to `notify_url` and no `heartbeat_url` fetch. The tests set it |
| `http_proxy`, `https_proxy` | Ignored, in either case, when rolecrawl reads job boards, feeds, careers pages and pay: those reads connect directly. `notify_url`, `heartbeat_url`, the registry download and the AI still use them |
| `NO_COLOR`, `FORCE_COLOR` | Turn colour off, or keep it on when output goes somewhere other than a terminal ([Commands](#commands)) |
| `ROLECRAWL_NO_COLOR` | Set to anything: no colour from rolecrawl, whatever other tools do ([Options for every command](#options-for-every-command)) |
| `ROLECRAWL_NO_INPUT`, `ROLECRAWL_QUIET` | Set to anything: the same as `--no-input` and `--quiet`. Those options set them, so a command rolecrawl starts follows them too |
| `TERM` | `dumb` turns colour off |
| `COLUMNS` | The width to wrap messages at when stderr is not a terminal, up to 88 |
| `PYTHONIOENCODING` | Python's own. `utf-8` writes output as UTF-8, so no character shows as `?` ([Commands](#commands)) |
| `CHROME_PATH` | The browser that prints PDFs, by its full path. It is tried before any other, on every system ([Finding the browser](troubleshooting.md#finding-the-browser)). A path that is not a file stops the print |
| `PLAYWRIGHT_BROWSERS_PATH` | Where Playwright keeps the browsers it downloads, read to find its Chromium, as Playwright reads it |
| `NVM_DIR` | Where nvm keeps its Node versions, `~/.nvm` when unset. rolecrawl adds the newest one to the `PATH` it gives Claude Code and the prose check, and looks for `claude` there too. Not read on Windows |

`ROLECRAWL_HEADLESS`, `ROLECRAWL_PROG` and `ROLECRAWL_PROGRAM` are set by rolecrawl for the programs it starts. `ROLECRAWL_TOLD` is set by the systemd unit of a scheduled run. Leave them unset.

### The key file

Every command reads the `env` file in your settings folder before it starts. That is `~/.config/rolecrawl/`, moved by `XDG_CONFIG_HOME` or `ROLECRAWL_HOME` ([Where your files live](#where-your-files-live)). The systemd services load the same file. So a command you type at a terminal sees the key too, with nothing to load first.

```sh
# For ai_provider = "openai"
OPENAI_API_KEY=<your key>
```

| Rule | What it means |
|---|---|
| One `NAME=value` a line | Blank lines and lines starting with `#` are skipped. One pair of matching quotes around a value is removed. When a name is there twice, the later line wins. Save it as UTF-8 |
| Keep values plain | The format is part of systemd's `EnvironmentFile`, and the systemd services read the file by systemd's own rules. systemd also joins quotes inside a value, reads a backslash as an escape and continues a line that ends in one. rolecrawl does none of these, so a value with a quote or a backslash inside can differ between the two |
| These names only | The keys of the AIs in [Choosing an AI](choosing-an-ai.md#the-ais-one-by-one), `ANTHROPIC_AUTH_TOKEN` and `CLAUDE_CODE_OAUTH_TOKEN`. rolecrawl skips any other name, with a warning that gives the line's number. So the file cannot change `PATH` or a proxy for a command. The systemd services read the file themselves, and still load every name in it |
| Your environment wins | A variable you exported is never replaced by the file. One that systemd loaded from the file is, in the watcher, once you change the file |
| Read at the start | A command that is running keeps the key it started with. The watcher reads the file again a few seconds after you save it, once the drafts in progress end |
| The services name one file | `./rolecrawl schedule` writes the key file's path into the systemd services. After moving your settings folder, run it again |
| Read as data | No shell reads it, so `$(...)`, `$VAR` and `export` mean nothing there |
| Kept private | On Linux and macOS, a file other users can read gives a warning: run `chmod 600` on it. Windows has no such mode: keep the file in your own settings folder, never in a shared or synced one |

Only `ai_provider`, `research_provider` and `draft_provider` choose the AI, with `claude_backend` as the older name of the first. A key never does.

rolecrawl never passes the key of any AI in the table of [`ai.py`](../src/rolecrawl/ai.py) to a program that is an AI. So Claude Code and Codex use the way you signed in to them, and bill no key.

### Which account Claude Code uses

rolecrawl never passes `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` to Claude Code, whatever set them. Claude Code would use either ahead of your plan, and bill that account: "In non-interactive mode (`-p`), the key is always used when present" ([Claude Code](https://code.claude.com/docs/en/authentication.md#authentication-precedence)). While either is set, rolecrawl also leaves out `ANTHROPIC_BASE_URL` and `ANTHROPIC_CUSTOM_HEADERS`. Without the token, Claude Code would send your own sign-in to that gateway ([Claude Code](https://code.claude.com/docs/en/llm-gateway.md)). The Anthropic API gets all of them. So do the browser, `git` and the other programs rolecrawl starts that are no AI, except the prose check, which is given no key.

| What is set | What Claude Code gets |
|---|---|
| `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN`, from the key file, a systemd service, your shell, a container's `.env` or another rolecrawl command | Neither |
| `ANTHROPIC_BASE_URL` or `ANTHROPIC_CUSTOM_HEADERS`, while one of those two is set | Neither |
| `ANTHROPIC_BASE_URL` or `ANTHROPIC_CUSTOM_HEADERS`, with neither of those two set | Each, as set |
| `CLAUDE_CODE_OAUTH_TOKEN` | It, always |

This does not cover every way Claude Code can be billed:

- A cloud provider set up in your environment, such as `CLAUDE_CODE_USE_BEDROCK` with its credentials, is passed on. Claude Code then bills that provider. One that signs in through `ANTHROPIC_AUTH_TOKEN` would stop working, as rolecrawl withholds the token. That case is untested.
- Settings your organisation manages still apply, an `apiKeyHelper` there included.
- Your own Claude Code user settings are never read, with any `apiKeyHelper` or `env` block in them. So a provider such as Amazon Bedrock set in that `env` block has no effect: set it in your environment instead.

With a key but no Claude login, calls through Claude Code stop with "Claude is signed out". To use the key, [switch to `anthropic`](operations.md#switch-to-another-ai), or run `claude` once and sign in to use your plan. `anthropic` is supported against Anthropic's own API. With a gateway token it is untested: the key file ignores `ANTHROPIC_BASE_URL`, and rolecrawl's requests use beta features a gateway may refuse. A gateway user can sign in to Claude Code instead, or try `anthropic` with `ANTHROPIC_BASE_URL` exported in their shell. A shell export reaches only the commands typed in that shell. The systemd services, the macOS LaunchAgent and the Windows task never see it.

When the AI is `claude-code`, `./rolecrawl init` says when either is set: "You have an API key or token set, which Claude Code is not given. To use it with the Anthropic API, set ai_provider = "anthropic" in config.toml." The "Claude is signed out" stop adds the same line.

---

[All guides](README.md)
