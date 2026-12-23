<!-- Diátaxis: reference -->
# Reference

The commands, the board, the notes each role gets, every file rolecrawl reads or writes, and the environment variables it reads. For what to do day to day, see the [README](../README.md). For why it works the way it does, see [How it works](how-it-works.md).

## Commands

In a clone, run these from the clone's folder as `./rolecrawl <command>`. Installed with `pipx install rolecrawl`, type `rolecrawl <command>` from any folder instead. Both take the same commands, and your settings and data stay in your own folders either way. On Windows, a clone's commands are `python rolecrawl <command>`, since Windows runs no shebang line, and every message names them that way.

`./rolecrawl` on its own lists the commands, and `./rolecrawl --version` shows which version you have. `./rolecrawl help <command>` or `./rolecrawl <command> --help` shows a command's examples and options. A mistyped command or option gets a suggestion.

In a terminal, output is in colour, with ✓ for what's fine, ✗ for what needs fixing and ! for what's worth a look. Piped or redirected output is plain text, judged for stdout and stderr separately.

A Windows console that refuses colour gets plain text. Output in an encoding other than UTF-8, such as a Windows code page, shows `?` for a character it cannot hold. Set `PYTHONIOENCODING=utf-8` to keep every character.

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
| `--help`, `help <command>`, `--version` | The help, or `rolecrawl` and the version |
| `add` | One line for each link: the outcome, a tab, then the role's note or the link ([Adding an advert by hand](#adding-an-advert-by-hand)) |
| `check`, `check --claims`, `draft` | The report for each role |
| `collect` | How many listings, and how many sources were down |
| `run --no-review` | The table of adverts Claude would review |
| `schedule --show` | When it runs, and whether the board is watched |
| `schedule`, `init`, on Linux with no systemd | The cron lines to add |
| `discover --dry-run` | Each job board it would add: its platform, name and matching roles, separated by tabs |
| `migrate`, `tracker --dry-run` | What would change |
| `research` | The path of the note written |
| `calibrate` | The report |
| `export` | The CSV, or with `--output` the path of the file written |
| `run`, `watch`, `restore`, `tracker`, `init` | Nothing: what they did is on stderr |

| Exit code | Means |
|---|---|
| 0 | Done. For `check`, every document passed |
| 1 | Stopped with a message saying why. For `check`, a document needs fixing. For `add`, a link could not be added |
| 2 | The command line was wrong, such as an unknown command or option |
| 130 | Stopped with Ctrl+C |

### Commands

| Command | What it does |
|---|---|
| `./rolecrawl init` | Set up, or check an existing setup and move what older versions saved (settings, data and the schedule) |
| `./rolecrawl init --defaults` | Set up without asking: every setting takes its default, and no schedule is installed. `strengths` has none, so your job titles stand in until you change it. So does a missing `search_terms`, or setup stops and names it. For a machine with no terminal |
| `./rolecrawl init --defaults --force` | The same, and move or convert notes from an older version without asking, which `--defaults` alone leaves for you to confirm |
| `./rolecrawl run` | A full run now (discovery first, if it's due) |
| `./rolecrawl run --no-discover` | A run that skips looking for new companies first |
| `./rolecrawl run --discover` | A run that looks for new companies first, even when discovery is not due |
| `./rolecrawl add <link>` | Add an advert you found yourself, as a role under Shortlisted. It is fetched, held to the rules, reviewed, priced and researched, and always added. Give several links to add several ([Adding an advert by hand](#adding-an-advert-by-hand)) |
| `./rolecrawl add --draft <link>` | The same, and the role is drafted once added. It is added at the status To draft, the column whose cards the watcher drafts. There is no Draft column |
| `./rolecrawl add --text <file> --company <name> <link>` | Use the advert's text from `<file>`, or from stdin with `--text -`, when the page cannot be read. `--company` names the company where the page or text does not. Both take one link only |
| `./rolecrawl add --dry-run <link>` | Fetch the advert and apply the rules only. Nothing is sent to Claude, and nothing is written but the robots.txt cache |
| `./rolecrawl add -` | Read the links from stdin, one a line. Blank lines and lines starting with `#` are skipped |
| `./rolecrawl schedule` | Schedule the runs from `run_days` and `run_times`, and keep the watcher running; `--show` to see when, `--off` to stop. On Linux it writes a systemd timer and services. Without systemd it prints lines for `crontab -e` instead, and `--off` says to remove them. On macOS it writes a LaunchAgent that keeps the watcher going while you are logged in, and the watcher starts the runs. `--off` unloads it and deletes its file ([Schedule it on macOS](operations.md#schedule-it-on-macos)). On Windows it registers a Task Scheduler task that does the same at logon. `--off` ends it and deletes the task ([Schedule it on Windows](operations.md#schedule-it-on-windows)) |
| `./rolecrawl run --no-review` | Collect and filter only, and list what Claude would review. It never looks for new companies, even with `--discover` |
| `./rolecrawl run --dry-run --limit 5` | Review five, but write nothing. Like `--no-review`, it never looks for new companies |
| `./rolecrawl run --from ~/.cache/rolecrawl/listings/<date>_listings.json` | Run again on saved adverts, without collecting. `--from -` reads them from stdin |
| `./rolecrawl discover --dry-run` | See what discovery would add |
| `./rolecrawl collect` | Download today's adverts from every job board and feed and count them. Nothing is reviewed or saved |
| `./rolecrawl watch` | Act on the board: add for To add, draft for To draft, archive for Not applying. `--runs` also starts the daily run at `run_times`, for a machine with no systemd timer. `--once` looks once, waits for the work it starts, then stops. It never adds a card you add on the board, as it never waits the 30 seconds a card must be unchanged |
| `./rolecrawl draft "Acme"` | Draft and check one role's CV and cover letter now |
| `./rolecrawl restore "Acme"` | Bring a role you moved to Not applying back to the board, as Shortlisted |
| `./rolecrawl research "Acme"` | Deep company research, written to the role's `Company` and `Application` notes. A draft does this itself when it's needed |
| `./rolecrawl check "Acme"` | Check an application's PDFs (any unique part of the role's name) |
| `./rolecrawl check --claims "Acme"` | The claim check on its own: every number and tool against your evidence file, and your `claim_rules`. It skips the page counts, `doc_bans` and the prose check |
| `./rolecrawl calibrate` | Print how Claude's ratings compare with your decisions, and where to change what it rates by. It writes nothing ([Calibration](how-it-works.md#calibration)) |
| `./rolecrawl export` | Write every role, archived ones included, as CSV on stdout, for a spreadsheet or another program. The vault is only read ([CSV export](#csv-export)) |
| `./rolecrawl export --output FILE` | Write the CSV to `FILE` instead, a name that ends in `.csv`, such as `~/Documents/roles.csv`. `-o FILE` is the same, and `-o -` is stdout. A file with the same bytes is left alone. It prints the file's path on stdout, and what it did on stderr |
| `./rolecrawl tracker` | Rewrite the tracker views, CSS snippet and property types. `--dry-run` lists the files without writing them |
| `./rolecrawl migrate` | Show how role notes in the older one-file layout would move into folders (`--dry-run` says the same); `--apply` moves them |

A command that stops with a message exits with code 1. An unknown command exits with code 2, and Ctrl+C with 130. The messages and what to do about each are in [Running and fixing it](operations.md#fixing-it).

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
| `skipped` | Claude was out of reach, so this link was never tried | The link |

Progress, warnings and errors go to stderr. It exits with code 0 when every link ends `added`, `already tracked` or `would add`. Otherwise it tries every link, then exits with code 1. When Claude is out of reach, it stops at once and marks the rest `skipped`. A mistake on the command line exits with code 2.

A role added by hand is always written, even where a run would have left it out. Its `Index` note's "Before you apply" starts with "Added by hand". That point names each reason a run would have left it out, with the setting behind each rule and threshold. It never asks anything, so it works the same from a script.

## Statuses

A role's `status` is its column on the board, in this order. The list lives in `STATUSES` in `names.py`.

| Status | Set by | Means |
|---|---|---|
| To add | You, with the plus on that column | To add this advert: a card you add with its advert link in `advert` ([Cards you add](#cards-you-add)) |
| Adding | The watcher | The advert is being added |
| Add failed | The watcher | The reason is in the card's `why_failed` |
| Shortlisted | The run, or `./rolecrawl add` | A new role that fits, or one you added yourself |
| To draft | You, or `./rolecrawl add --draft` | Draft the CV and cover letter for this one |
| Drafting | The watcher | A draft is being written |
| Draft failed | The watcher | The draft stopped; the reason is the last line of the Log in the role's `Application` note |
| Ready to apply | The watcher | The drafts are written and checked |
| Applied | You | You've applied |
| Interviewing | You | You're in the interview process |
| Offer | You | You've had an offer |
| Rejected | You | The employer said no |
| Not applying | You | The role leaves the board and is kept in `Archive/` |

Before 5.0.0, To draft was called Generate. `./rolecrawl init` renames it in your notes ([Upgrade](operations.md#upgrade)). Until then, every other command stops, and the watcher waits. After that, a card at Generate comes from a device that has not synced the new views, and the watcher repairs it.

A card you add has one more status, Added, which is no column. The watcher sets it once the role exists, and the card leaves the board.

## What the watcher does

`./rolecrawl watch` reads every `Index` note's status every two seconds and acts on what it finds:

| Status it finds | What it does |
|---|---|
| To add, on a card you add unchanged for 30 seconds, with an advert link | Sets Adding and adds the advert, one card at a time, as `./rolecrawl add` does. Then sets Added, with `added` linking to the role, or Add failed, with the reason in `why_failed` |
| To add, on a card you add unchanged for 30 seconds, with no advert link | Sets Add failed, with "Paste the advert's link into Advert link. Paste its text below if the page cannot be read." |
| To add, while a check before work stops (role notes in an older layout, an unfilled `Evidence.md`) | Leaves the card in To add, and holds adding for 30 minutes, with one alert giving the reason |
| Adding, when Claude is out of reach | Sets To add again, and holds adding and drafting for 30 minutes, or until midnight for the day's limit of calls |
| Adding, when the shared files stay busy for a minute | Sets To add again, and tries it at the next look. The third time in a row, it sets Add failed instead, with one alert. Anything but another busy lock starts the count again. So does a restart of the watcher, or renaming the card |
| Adding, when a check stops it three times in a row | Sets Add failed, with "Something unexpected stopped it. The watcher's log has the details." The log gives the check's message |
| Adding, when anything else stops it | Sets Add failed, with "Something unexpected stopped it. The watcher's log has the details." |
| Adding, when the card's note cannot be written once the work ends | Keeps the result, and writes it at a later look, even after a restart or under the card's new name. It is reviewed again only in [these cases](how-it-works.md#when-a-card-can-be-paid-for-twice) |
| Adding, when it starts, or once nothing is being added | A stopped watcher, or a rename, left it there. Sets the result it kept for the card. If it kept none, sets To add again |
| Adding, when the watcher stopped after Claude's review | Sets Add failed when it starts again, with "The watcher stopped after Claude's review and before the role was added." You choose whether to pay for another review, but for [these cases](how-it-works.md#when-a-card-can-be-paid-for-twice) |
| To draft | Sets Drafting, then drafts the role ([Drafting](how-it-works.md#drafting)). Up to `draft_workers` roles at once |
| Not applying | After a minute, moves the role's folder to `Archive/`, beside `Roles/`. The minute lets you drag back a slip. `./rolecrawl restore "<Company>"` brings it back, as Shortlisted |
| Drafting, when it starts | Sets To draft again: a watcher stopped mid-draft left it there |
| Generate, once `init` has moved the vault to 5.0.0 | Sets To draft, in the status line alone, and logs one line naming the role. It is then drafted once, as a card at To draft. If the old name comes back after that draft ended, it sets the status the card was last at instead. So an echo from that device does not draft it again. It remembers which in `watch.json`, as it does for the cards `init` renamed |
| Any status, while `./rolecrawl init` has role notes to convert or a status to rename | Acts on no card and starts no run. It logs why once, writes it to `Status.md`, and looks again every minute. Once `init` has run, it carries on by itself. It does not stop, so its service never restarts it in a loop. `--once` stops instead, with the same message |
| Any other status, with a draft's HTML newer than its PDF | Prints the PDF again, runs the checks and logs the result: you edited the draft |
| Any status, on a note only in the cloud (macOS and Windows) | Leaves the note unread, so it downloads nothing, and logs one line naming it. `Status.md` says how many notes it skips. Once the note is downloaded, it is acted on at the next look but one, as any other note |

<a id="the-board-and-the-command-line"></a>

## Names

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
| The tracker has the role already | The card goes to Added, with a link to that role. It goes to Add failed instead when you pasted text without giving the employer's name, as it may be another employer's role | `already tracked` |
| It could not be added | The card goes to Add failed, with the reason in `why_failed` | `failed` |
| Draft the CV and cover letter | Drag the card to To draft | `./rolecrawl draft "<Company>"` |
| Bring back an archived role | Not on the board | `./rolecrawl restore "<Company>"` |
| Check only an application's claims | Not on the board | `./rolecrawl check --claims "<Company>"` |

## Role properties

Every `Index` note has the same properties in the same order, so the tracker can sort and filter them. The list lives in `PROPERTIES` in `publish.py`.

| Group | Property | Values |
|---|---|---|
| The role | `company`, `role`, `advert`, `source` | The company's name, the advert's title and link, and the job board. The name is the one Claude's review gives, when the advert, its link or its job board has it. Otherwise it is the name the advert was collected under, the one you typed, or the link's host. `source` is `by hand` for a role you added with `./rolecrawl add` |
| Where | `location` | Where the work is done, in a few words: "Remote, UK", "Remote, country not stated", "Hybrid, London, 2 days a week" |
| | `employment` | Permanent full-time, Fixed-term, Contract, Part-time, Internship or Not stated |
| Pay | `pay_min`, `pay_max` | A year, in your currency, as numbers. A single "up to" figure has no `pay_min` |
| | `pay_basis` | Advertised, Company's other adverts, Reported salaries, Market rate or Unknown |
| | `pay_advertised` | The advert's own wording, or empty |
| Fit | `skills`, `values`, `confidence` | High, Medium or Low |
| | `years_asked`, `needs_check`, `research` | A number, and two checkboxes. `research` is ticked once the role has been researched in depth |
| Progress | `status`, `listing` | The board's column, and Open or Closed |
| | `found`, `posted`, `closes`, `applied`, `advert_changed` | Dates. `closes` is the closing date, when the advert or its job board gives one |
| Follow-up | `follow_up`, `contact`, `referral`, `why_not` | A date, text, a checkbox and text |
| | `tags` | `job-role` |

`values` rates how well the employer matches your `personal_values`. The review rates it from the advert. The light research reads the company's own pages, and replaces that rating when it finds enough to say.

## CSV export

`./rolecrawl export` writes a copy of every role's properties as one CSV file. It is a copy at one moment, and rolecrawl never reads it back. Change a role on the board, then export again. With `tracker_csv_file` set, each run also rewrites that file in the same way.

| Part | What it holds |
|---|---|
| Header | One line: the [role properties](#role-properties) in their order, then `archived` and `folder` |
| Rows | One a role: `Roles/` by folder name, then `Archive/` by folder name. Cards you add, and folders with no `Index` note, are left out |
| `archived` | `true` for a role in `Archive/`, `false` otherwise |
| `folder` | The role's folder name |
| Values | As Obsidian shows them. Dates stay `YYYY-MM-DD`, numbers stay digits, checkboxes are `true` or `false`, and an empty property is an empty field |
| Pay | `pay_min` and `pay_max` are a year, in the currency your settings give. There is no currency column |
| Lists | The items in one field, joined with `; `. An item of your own that holds `; ` cannot be told apart from two items |
| Text over several lines | Kept, with its line breaks, inside quotes |

The file follows [RFC 4180](https://www.rfc-editor.org/info/rfc4180/), in Python's `excel` dialect. Fields are separated by commas. A field holding a comma, a quote or a line break is put in double quotes, and a quote inside is doubled. Every record ends in CRLF, the last included, on every system. The text is UTF-8.

A file written with `--output` or by `tracker_csv_file` starts with the UTF-8 byte order mark, so Excel reads its accents and symbols right. Stdout never has one, as another program may not expect it.

Advert text and Claude's answers are in the file, and a spreadsheet runs a cell that starts like a formula. So a value that starts with `=`, `+`, `-`, `@`, a tab or a line break gets a `'` in front. So do the full-width `＝`, `＋`, `－` and `＠`. A plain number such as `-5` or `2.5` is left as it is. A title such as `@Home Engineer` is written `'@Home Engineer`: a spreadsheet shows it as text, and a script reading the file sees the `'`.

The file is written through a temporary file beside it, so nothing ever reads half a file. On Linux and macOS it is readable only by you, even when it replaces one that others could read. On Windows it takes its folder's permissions. It is never written inside rolecrawl's own folder.

## Cards you add

The plus on the To add column makes a card: a note in `Roles/`, beside the role folders, named after the title you type. rolecrawl reads it, and writes only its status and the two properties below. It never treats a card you add as a role note, so no command stops for one. A note directly in `Roles/` is a card you add while its `status` is To add, Adding, Add failed or Added.

| Property | Written by | Values |
|---|---|---|
| `advert` | You | The advert's link, shown as "Advert link". Required |
| `draft_when_added` | You | A checkbox, shown as "Draft when added": tick it to have the role drafted once added. A new role is added at To draft instead of Shortlisted. A role the tracker has already keeps its status |
| `why_failed` | The watcher | Why it failed, in fixed words. It and `added` are emptied when the card is added again |
| `added` | The watcher | A link to the role's `Index`, in `Roles/` or `Archive/` |

The title is taken as the company's name, unless it is still "Untitled" or "Untitled 2". The body, below the properties, is taken as the advert's text when it holds any. Obsidian also gives the card an empty `location`, which is ignored. A card set to Added can be deleted at any time. A card you add that you drag to any other column is left alone, and leaves the board.

## Role notes

Each role is a folder in `Roles/` named "Company, Role - Location". The location is your country, your region or Worldwide. It's left off when the advert names no countries, or when the title already names it, as in "Frontend Engineer (UK)". The folder holds four notes:

| Note | What's in it |
|---|---|
| `Index` | The role's properties, which the tracker reads, then Summary, Fit, Gaps, Before you apply and My notes. The pipeline never writes below "My notes" |
| `Ad` | The advert word for word, and nothing else. Its link, source and copy date are properties |
| `Company` | One profile of the employer: Mission, Values, Culture, Benefits, What employees say, Certifications, Recent news, Red flags, Where they hire and Sources |
| `Application` | What you need to apply: the sections below, then Documents and Log |

None of them has a title. Obsidian shows the file name above the note, and the folder names the role. `Index` has the company and role as properties. Notes written before 5.1.0 keep theirs until you accept [the offer in `init`](operations.md#take-the-titles-out-of-older-notes).

Every role has the same sections in the same order, with "Not found" or "Not prepared yet" where there is nothing.

What you type into `Company` or `Application` is kept. A section of your own stays, below the ones above. So does text above the first section, in Log or under Documents. When research or a new draft replaces a section, the old text moves to **Earlier research**, the note's last section. It is dated, and named after the section it came from. rolecrawl cannot tell your edits from older research there, so it keeps both. Delete what you do not need: drafting never reads it.

The deep research (`./rolecrawl research`, or the first step of a draft) fills these sections of the `Application` note:

| Section | What it gives you |
|---|---|
| What they want most | The four to six things the employer most wants, ranked, each with your best evidence |
| Must-haves against the evidence | Every other stated requirement, rated Strong, Partial or Gap |
| Gaps for the letter | A sentence for each gap worth naming, and the nice-to-haves to leave out |
| Their words | The company's own phrases, quoted with sources, for you to read |
| Who to address and tone | A name only when the advert gives one, and how formal to be |
| Reasons to want this job | Concrete facts about the product or the team's problem, tied to your own work or interests, for you to check |
| How the letter could open | Two drafts of the first paragraph |
| Questions to ask them | For the interview |

Documents lists every file in the role's documents folder that is neither one of its notes nor hidden. That includes the tailored CV and cover letter, and any file you add yourself, such as `Form answers.md`. If you rename the role's folder outside Obsidian, links to its old name stay there as if you had typed them. Delete those by hand. Log is a dated line for each research, draft and check.

## The board

The Pipeline view is the board, with a column per status. A card shows only what decides your next move:

| On the card | From | Shows |
|---|---|---|
| Company and role | `company`, `role` | A link to the role's `Index` |
| Skills | `skills` | High, Medium or Low, coloured by rating |
| Values | `values` | High, Medium or Low, coloured by rating, or a dash for a role not rated yet |
| Location | `location` | "Remote, UK" |
| Listing | `listing` | Open or Closed |
| Due | `closes` | "Closes 14 Jan", orange inside a week and red once passed. "None stated" when the advert and its job board give no closing date, which is most of them |
| Pay | `pay_min`, `pay_max` | "£60k to £85k", "(market)" after a market estimate, or "Pay unknown" |
| Advert link | `advert` | The advert's link, which you paste into a card you add |
| Draft when added | `draft_when_added` | A checkbox on a card you add: the role is added at the status To draft, to be drafted |

Obsidian prints each field's name above its value on a card, and a dash where there is none. So every role's card shows the last two rows, for now, as the advert's link and a dash. A card you add shows its own title where a role shows its company and role. The board shows each role's `Index`, and cards you add in To add, Adding and Add failed. "Needs a look" and "Advert changed" are in the table views, under "To check". The other views are Open roles, Applied, Follow up and All roles.

## Alerts

| What happened | Alert | What the pipeline does |
|---|---|---|
| A run stopped (no network, settings to fix, Claude out of reach) | "The run stopped", with the reason | Nothing is remembered as seen, so the next run covers the same adverts |
| A draft still failed its checks after being written three times, or stopped before it finished | "A draft needs you", naming the role. When the first failure quotes nothing of yours, such as a page count or a missing PDF, it names that too | The card moves to Draft failed; the role's `Application` note says why. A draft that stopped before writing there has the details in the watcher's log |
| Claude is out of reach while drafting or adding: not signed in, a usage limit, the month's budget, the day's limit of calls | "Drafting and adding are waiting", once | Each card goes back to To draft or To add. Drafting and adding pause for 30 minutes before trying one again, or until midnight for the day's limit of calls |
| A card you add went to Add failed | "An advert could not be added", naming the card and the reason in fixed words | The card waits in Add failed until you drag it back to To add |
| A check before work stops adding: role notes in an older layout, an unfilled `Evidence.md` | "Adding is waiting", once, with the check's message | Cards stay in To add, and adding pauses for 30 minutes |
| A role's `Index` is unreadable | "A card is being skipped", once for that card | Every other card carries on |
| On Windows, a role's folder in Not applying has been refused a move to `Archive/` for 2 hours | "A card cannot be archived", once for that folder, naming it | The watcher tries again at every look. Once the folder moves, or its card leaves Not applying, a later refusal waits 2 hours afresh. So does a restarted watcher |

Alerts go to `notify_url`, and to a desktop notification: through `notify-send` on Linux, where it is installed, and through `osascript` on macOS. Windows shows no desktop alerts from rolecrawl, so set `notify_url` there. A run you start yourself at a terminal shows its stop on screen instead. A run counts as started at a terminal when its stderr is one, even with its input from a file. [Alerts](alerts.md) says how to receive them on your phone.

## Where your files live

The project folder holds only the code and the files that ship with it. Everything that's yours lives in four folders. On Linux and macOS they are the ones the [XDG Base Directory specification](https://specifications.freedesktop.org/basedir/latest/) sets out. On Windows they are in Microsoft's [known folders](https://learn.microsoft.com/en-us/windows/win32/shell/knownfolderid): your settings in the roaming `%APPDATA%`, and the rest in `%LOCALAPPDATA%`, which stays on the machine. So updating, cloning again or deleting the project never touches them.

| Folder on Linux and macOS | On Windows | What's in it | Back it up? |
|---|---|---|---|
| `~/.config/rolecrawl/` | `%APPDATA%\rolecrawl\` | `config.toml`, the API key file, and your copies of shipped files | Yes |
| `~/.local/share/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\data\` | The job boards your runs found (`companies.json`), Claude's verdicts (`reviews/`), pay data and backups | Yes |
| `~/.local/state/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\state\` | History between runs: the adverts already seen, their fingerprints, source health, and the logs (`logs/`) | Worth it: without it, every advert is reviewed again |
| `~/.cache/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\cache\` | Each run's raw adverts and the downloaded company registry | No: a run fetches them again |

The sections below name each folder by its Linux and macOS path. On Windows, read each one as the folder beside it in this table. [Linux, macOS and Windows](#linux-macos-and-windows) lists everything else that differs.

If you set `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_STATE_HOME` or `XDG_CACHE_HOME`, the matching folder goes there instead, on every system, Windows included. As the specification says, a relative path in one of these is ignored. On Windows, an `APPDATA` or `LOCALAPPDATA` that is unset or relative is read as `AppData\Roaming` or `AppData\Local` in your profile folder. On Linux and macOS, the folders are created readable only by you. On Windows, they take the permissions of the folder they are made in. The cache folder holds a `CACHEDIR.TAG` file, which tells backup tools such as Borg, restic and GNU tar to skip it.

On the `claude-code` backend, each call to Claude also gets a folder of its own for as long as it runs. It is `rolecrawl-claude-<random>` in the system's temporary folder (`TMPDIR`, or `/tmp`), readable by you alone. rolecrawl puts nothing in it, and removes it when the call ends. On Windows the temporary folder is `%TEMP%`, which is inside your profile. Python 3.12.4 and later make the folder readable by you alone there too.

rolecrawl reads and writes every text file as UTF-8, with LF line endings, on every system. That covers your settings, your own copies, the notes in your vault and its own files. So save a file you edit, such as `config.toml`, as UTF-8. A file saved with CRLF line endings is read the same. Role notes and `Status.md` are rewritten only when their text changes, so CRLF there is left as it is.

## Linux, macOS and Windows

<!-- Written from src/rolecrawl/systems.py by scripts/build_reference.py: change it there, then run that. -->

rolecrawl runs on Linux, macOS and Windows. Linux is where it is used every day. macOS and Windows are tested by the project's automatic checks on every change. Nobody working on rolecrawl uses them day to day yet: [Tested on](operations.md#tested-on) lists what is still to be tried on a real machine. Developing rolecrawl itself needs Linux or macOS. This table lists everything that differs between the three systems. Each change that makes a system behave differently changes its row.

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
| How it is tested | In CI on every change, and in daily use | In CI on every change | In CI on every change |
| How Claude Code (`claude`) is found | On `PATH`, and in the newest Node that nvm installed | On `PATH`, and in the newest Node that nvm installed | `claude.exe` on `PATH`. An npm install's `claude.cmd` stops with how to install `claude.exe` |
| Colour and bold text | At a terminal | At a terminal | At a console that takes escape codes |
| A role's folder still refused a move to Archive after 2 hours | Never: a refused move is reported as an error at once | Never: a refused move is reported as an error at once | One alert naming the folder, and it is still tried at every look |
| A note only in the cloud, such as an iCloud Drive or OneDrive placeholder | Read as any note | Left unread by the watcher until it is downloaded | Left unread by the watcher until it is downloaded |
| Desktop alerts | Through `notify-send`, where it is installed | Through `osascript` | None: alerts go to `notify_url` |

## Files

Each file rolecrawl reads or writes outside the code, by folder. `<date>` is the day, such as `2026-12-21`, and `<time>` the time, such as `073015`.

### Your settings: `~/.config/rolecrawl/`

| File | What it is |
|---|---|
| `config.toml` | Your settings ([Configuration](configuration.md)) |
| `config.toml.<date>-<time>.bak` | A copy of `config.toml` that `./rolecrawl init` kept before changing it |
| `env` | Optional: your API key or Claude token, such as `ANTHROPIC_API_KEY=...`, readable by you alone (`chmod 600`). Every command reads it, and so do the systemd services; see [The key file](#the-key-file) |
| `prompts/`, `data/`, `templates/` | Your own copies of shipped files, which win over the shipped ones ([Customising](customising.md)) |
| The file `secrets_file` names | Optional, anywhere you choose: private values for PDFs, such as `password = "..."`. Keep it readable by you alone |
| The file `tracker_csv_file` names | Optional, anywhere outside rolecrawl's own folder: a [CSV export](#csv-export) of every role, rewritten after each run. On Linux and macOS it is readable only by you |

### Worth backing up: `~/.local/share/rolecrawl/`

| File | What it is |
|---|---|
| `companies.json` | The job boards your runs found, added to the shipped list |
| `reviews/<date>_reviewed.json` | Claude's verdict on every advert it reviewed that day. Kept, because calibration reads them all |
| `market_pay.json` | Published salary figures, fetched at most once every 30 days |
| `standardise_overrides.json` | Only if you used `scripts/standardise_notes.py`, from before version 1.0.0: the properties you set by hand for it. `./rolecrawl init` moved it here from the old `state/` folder. Nothing reads it now, so you can delete it |
| `backups/migrate-roles-<date>-<time>/` | A copy of the Roles folder taken by `./rolecrawl migrate --apply` |
| `backups/restructure-roles-<date>-<time>/` | A copy of the Roles folder taken by `./rolecrawl init` before it converted role notes to the Company and Application layout |
| `backups/rename-statuses-<date>-<time>/` | A copy of the Roles folder, the tracker's base file, CSS snippet and `types.json`, taken by `./rolecrawl init` before it renamed Generate to To draft |
| `backups/tracker-<date>-<time>/` | A copy of the tracker's base file, CSS snippet and `types.json`, taken by `./rolecrawl init` before it rewrote views that were out of date |

### History between runs: `~/.local/state/rolecrawl/`

| File | What it is |
|---|---|
| `seen.json` | Every advert already reviewed. Remove a link from it to have that advert reviewed again |
| `fingerprints.json` | Each reviewed advert's title, location, pay and text, to spot edits |
| `source_health.json` | Whether each job board and feed answered, and how many adverts it gave |
| `board_only.json` | Companies seen only on job boards, with the days each was seen |
| `direct_misses.json` | Companies with no job board of their own found, left for a week before looking again |
| `registry_status.json` | Job boards discovery could not reach, skipped for a week |
| `discover_last.json` | When discovery last ran, and how many job boards it checked and kept |
| `missing.json` | Tracked roles missing from their job board, counted until a second miss marks them Closed |
| `robots.json` | Each site's robots.txt, kept for a day |
| `feeds.json` | When the job feeds were last read, so they're read at most every six hours |
| `usage.json` | API spend and tokens by month, on the `api` backend. On both backends, the count of calls to Claude for each day of this month, for `max_calls_per_day` |
| `watch.json` | The last daily run `./rolecrawl watch --runs` started. Also, for each card renamed from an old status name, the status it was last at after its draft. For each card in Adding whose review is paid for, or whose note could not be written, the status it is to be given |
| `state.lock` | An empty file that a run, the watcher and other commands lock in turn while they save shared files. Never delete it, even while nothing runs |
| `logs/pipeline.log` | What each run did, with timestamps, however it was started |
| `logs/watch.log` | What the watcher did with your cards, with timestamps. On Linux the journal has the same log lines, and warnings about the key file too. On macOS the LaunchAgent adds anything else the watcher prints |
| `logs/discover.log` | What each discovery sweep did |
| `logs/watch.alive` | The time the watcher last read the board, every 30 seconds or so. The container's health check reads it, and so does `./rolecrawl schedule --show` on macOS and Windows |
| `logs/crash-<date>-<time>.log` | The details of a crash, for a bug report: the command, the version and the traceback |

Keep this folder on a local disk. On a network file system such as NFS, the lock on `state.lock` may fail to keep two processes apart ([Shared files and the lock](how-it-works.md#shared-files-and-the-lock)).

### Safe to delete: `~/.cache/rolecrawl/`

| File | What it is |
|---|---|
| `CACHEDIR.TAG` | Tells backup tools to skip this folder |
| `listings/<date>_listings.json` | Every advert a run collected. Deleted after `keep_run_files_days` |
| `listings/<date>_discards.jsonl` | Every advert the gate dropped, with the rule that dropped it. Deleted after `keep_run_files_days` |
| `registry.json` | The company registry discovery sweeps, downloaded again weekly |

### In your vault

| File | What it is |
|---|---|
| `<tracker_folder>/Tracker.base` | The tracker: Pipeline, Open roles, Applied, Follow up and All roles. A tracker made before 5.1.0 has `Job search tracker.base`, which is used until you [rename it](operations.md#rename-the-board). With both, `Tracker.base` is the board |
| `<tracker_folder>/Status.md` | When the last run finished, the watcher, any drafting, the month's API spend, and any notes only in the cloud |
| `<tracker_folder>/Roles/<Company>, <Role> - <Location>/` | A role's notes ([Role notes](#role-notes)), and its tailored CV and cover letter as HTML and PDF |
| `<tracker_folder>/Roles/<title>.md` | A card you made with the plus on To add ([Cards you add](#cards-you-add)). Delete it once it is Added |
| `.../.earlier-drafts/<date>-<time>/` | Inside a role's folder: an earlier draft, set aside when the role was drafted again. Never read |
| `<tracker_folder>/Archive/` | The roles you moved to Not applying, in the same layout |
| `<tracker_folder>/Runs/<date>.md` | One note per run |
| `.obsidian/snippets/job-tracker.css` | The colours of the tracker's pills. `./rolecrawl tracker` writes it |
| `.obsidian/types.json` | Obsidian's property types. `./rolecrawl tracker` adds the role properties and keeps the rest. It makes `draft_when_added` a checkbox, in every note of the vault |

With `documents_dir` set, the tailored documents go in `<documents_dir>/<Company>, <Role> - <Location>/` instead of the role's folder.

The CV is saved as `<Your name> - <Company>.html` and the letter as `<Your name> - Cover letter (<Company>).html`, each with its PDF beside it.

These folder and file names are made from the company, the role, the location and your name. Any character a file name cannot hold on Linux, macOS or Windows is left out. So are Obsidian's `#`, `^`, `[` and `]`, and control characters, apart from a tab or line break, which becomes a space. Runs of spaces are closed up. A name Windows keeps for a device, such as `CON` or `NUL`, gets a `_` after it. So a company called `Acme / Labs` gives `<Your name> - Acme Labs.html`. A role's folder name is cut at 120 characters, and only the first 100 characters of a company go into a document's name. Otherwise a name that held none of these characters, and starts with no device name, keeps the name it had. Documents saved under your name as you typed it are still found.

### Outside these folders

| File | What it is |
|---|---|
| `~/.config/systemd/user/rolecrawl.timer`, `rolecrawl.service`, `rolecrawl-watch.service`, `rolecrawl-failed.service` | The schedule, written by `./rolecrawl schedule` |
| `~/.config/systemd/user/<unit>.<date>-<time>.bak` | A unit file you had edited, kept by `./rolecrawl schedule` before it wrote a new one |
| `~/Library/LaunchAgents/rolecrawl.watch.plist` | On macOS, the LaunchAgent that starts the watcher at login, written by `./rolecrawl schedule`. `./rolecrawl schedule --off` deletes it |
| The task `rolecrawl\watch` in Task Scheduler | On Windows, the task that starts the watcher when you log on, registered by `./rolecrawl schedule`. `./rolecrawl schedule --off` deletes it |

### The code

```
rolecrawl/                 a clone of the repository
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
                      everyone), and places.toml, tools.toml, gap-labels.toml, market-pay.toml,
                      models.toml and hosts.toml (see docs/customising.md)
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
    calibrate.py      the calibration report
    headings.py       init's offer to take the titles out of older notes
    export.py         the CSV export of every role
    tracker.py        the Obsidian tracker (.base), its CSS snippet and property types
    names.py          each name you meet in more than one place: statuses, card fields, result words, alerts
    systems.py        what differs between Linux, macOS and Windows, for the table above
    watch.py          acts when you move a card on the board
    draft.py          stage 7: the CV and cover letter; render.py prints them to PDF
    safe_html.py      what a draft's HTML may hold
    scratch.py        temporary folders, and removing those a stopped print left
    check_docs.py     stage 8; verify_claims.py is its claim check
    notify.py         failure alerts
    migrate.py        one-file role notes into folders
    llm.py            Claude, through Claude Code or the API, and what the API calls cost
    common.py         paths, logging, HTTP, text cleaning and state helpers
  scripts/            developer tooling: the commit-message check, build_reference.py and more
  tests/              unittest suite, the golden adverts (golden.json), the test settings (config.toml) and the test user's evidence (evidence.md)
```

## Environment variables

| Variable | What it does |
|---|---|
| `ANTHROPIC_API_KEY` | The key for the `api` backend. Needed when `claude_backend = "api"`. Export it, or put it in [the key file](#the-key-file). On the `claude-code` backend, rolecrawl never passes it to Claude Code |
| `ANTHROPIC_AUTH_TOKEN` | Accepted on the `api` backend in place of `ANTHROPIC_API_KEY`. The `anthropic` package sends it as a bearer token. On the `claude-code` backend, rolecrawl never passes it to Claude Code either |
| `ANTHROPIC_BASE_URL`, `ANTHROPIC_CUSTOM_HEADERS` | Read by Claude Code and the `anthropic` package, for a gateway. Never read from the key file. On the `claude-code` backend, rolecrawl leaves them out of Claude Code's environment while `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` is set ([The key file](#the-key-file)) |
| `CLAUDE_CODE_OAUTH_TOKEN` | Read by Claude Code itself, on the `claude-code` backend where nobody is signed in, such as a container. Made with `claude setup-token` ([Running on a server](deployment.md#claude-on-a-server)). Keep it in the environment or [the key file](#the-key-file): rolecrawl's calls skip your Claude Code user settings (`~/.claude/settings.json`) |
| `CLAUDE_CODE_PLUGIN_DIRS` | Left out of the environment rolecrawl gives Claude Code, so no plugin it names loads in rolecrawl's calls ([What Claude Code is given](how-it-works.md#what-claude-code-is-given)) |
| `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_STATE_HOME`, `XDG_CACHE_HOME` | Move the matching folder, on every system ([Where your files live](#where-your-files-live)). A relative path is ignored |
| `ROLECRAWL_HOME` | A folder to use in place of your settings folder (`~/.config/rolecrawl/`, or `%APPDATA%\rolecrawl\` on Windows): `config.toml`, the key file and your copies of shipped files |
| `ROLECRAWL_CONFIG` | A settings file to use in place of `config.toml`. The tests use it to read `tests/config.toml` |
| `ROLECRAWL_DEBUG` | Set to anything: a crash shows its full traceback on screen instead of writing a crash report |
| `ROLECRAWL_NO_ALERTS` | Set to anything: no desktop notification, nothing sent to `notify_url` and no `heartbeat_url` fetch. The tests set it |
| `http_proxy`, `https_proxy` | Ignored, in either case, when rolecrawl reads job boards, feeds, careers pages and pay: those reads connect directly. `notify_url`, `heartbeat_url`, the registry download and Claude still use them |
| `NO_COLOR`, `FORCE_COLOR` | Turn colour off, or keep it on when output goes somewhere other than a terminal ([Commands](#commands)) |
| `ROLECRAWL_NO_COLOR` | Set to anything: no colour from rolecrawl, whatever other tools do ([Options for every command](#options-for-every-command)) |
| `ROLECRAWL_NO_INPUT`, `ROLECRAWL_QUIET` | Set to anything: the same as `--no-input` and `--quiet`. Those options set them, so a command rolecrawl starts follows them too |
| `TERM` | `dumb` turns colour off |
| `PYTHONIOENCODING` | Python's own. `utf-8` writes output as UTF-8, so no character shows as `?` ([Commands](#commands)) |
| `CHROME_PATH` | The browser that prints PDFs, by its full path. It is tried before any other, on every system ([Finding the browser](applications.md#finding-the-browser)). A path that is not a file stops the print |
| `PLAYWRIGHT_BROWSERS_PATH` | Where Playwright keeps the browsers it downloads, read to find its Chromium, as Playwright reads it |
| `NVM_DIR` | Where nvm keeps its Node versions, `~/.nvm` when unset. rolecrawl adds the newest one to the `PATH` it gives Claude Code and the prose check, and looks for `claude` there too. Not read on Windows |

`ROLECRAWL_HEADLESS`, `ROLECRAWL_PROG` and `ROLECRAWL_PROGRAM` are set by rolecrawl for the programs it starts. Leave them unset.

### The key file

Every command reads the `env` file in your settings folder before it starts. That is `~/.config/rolecrawl/`, moved by `XDG_CONFIG_HOME` or `ROLECRAWL_HOME` ([Where your files live](#where-your-files-live)). The systemd services load the same file. So a command you type at a terminal sees the key too, with nothing to load first.

```sh
# The api backend
ANTHROPIC_API_KEY=<your key>
```

| Rule | What it means |
|---|---|
| One `NAME=value` a line | Blank lines and lines starting with `#` are skipped. One pair of matching quotes around a value is removed. Save it as UTF-8 |
| Three names only | `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` and `CLAUDE_CODE_OAUTH_TOKEN`. rolecrawl skips any other name, with a warning that gives the line's number. So the file cannot change `PATH` or a proxy for a command. The systemd services read the file themselves, and still load every name in it |
| Your environment wins | A variable you exported, or one systemd loaded, is never replaced by the file |
| Read as data | No shell reads it, so `$(...)`, `$VAR` and `export` mean nothing there |
| Kept private | On Linux and macOS, a file other users can read gives a warning: run `chmod 600` on it. Windows has no such mode: keep the file in your own settings folder, never in a shared or synced one |

Only `claude_backend` chooses how rolecrawl reaches Claude. A key never changes it.

On the `claude-code` backend, rolecrawl never passes `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` to Claude Code, whatever set them. Claude Code would use either ahead of your plan, and bill that account: "In non-interactive mode (`-p`), the key is always used when present" ([Claude Code](https://code.claude.com/docs/en/authentication.md#authentication-precedence)). While either is set, rolecrawl also leaves out `ANTHROPIC_BASE_URL` and `ANTHROPIC_CUSTOM_HEADERS`. Without the token, Claude Code would send your own sign-in to that gateway ([Claude Code](https://code.claude.com/docs/en/llm-gateway.md)). Every other program rolecrawl starts, and the `api` backend, get all of them as before.

| What is set | What Claude Code gets |
|---|---|
| `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN`, from the key file, a systemd service, your shell, a container's `.env` or another rolecrawl command | Neither |
| `ANTHROPIC_BASE_URL` or `ANTHROPIC_CUSTOM_HEADERS`, while one of those two is set | Neither |
| `ANTHROPIC_BASE_URL` or `ANTHROPIC_CUSTOM_HEADERS`, with neither of those two set | Each, as set |
| `CLAUDE_CODE_OAUTH_TOKEN` | It, always |

This does not cover every way Claude Code can be billed:

- A cloud provider set up in your environment, such as `CLAUDE_CODE_USE_BEDROCK` with its credentials, is passed on. Claude Code then bills that provider.
- Settings your organisation manages still apply, an `apiKeyHelper` there included.
- Your own Claude Code user settings are never read, with any `apiKeyHelper` or `env` block in them ([decision 0011](development/decisions/0011-claude-code-carries-only-what-rolecrawl-sends.md)).

If you ran Claude Code on an API key through rolecrawl, with no Claude login, your calls now stop with "Claude is signed out". To keep using the key, [switch to the `api` backend](operations.md#switch-claude-backend), or run `claude` once and sign in to use your plan. The `api` backend is supported against Anthropic's own API. With a gateway token it is untested: the key file ignores `ANTHROPIC_BASE_URL`, and rolecrawl's requests use beta features a gateway may refuse. A gateway user can sign in to Claude Code instead, or try the `api` backend with `ANTHROPIC_BASE_URL` exported in their shell. A shell export reaches only the commands typed in that shell. The systemd services, the macOS LaunchAgent and the Windows task never see it.

On the `claude-code` backend, `./rolecrawl init` says when either is set: "You have an API key or token set, which Claude Code is not given. To use it with the Anthropic API, set claude_backend = "api" in config.toml." The "Claude is signed out" stop adds the same line.
