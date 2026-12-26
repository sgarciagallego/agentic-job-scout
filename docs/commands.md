<!-- Diátaxis: reference -->
[Guides](README.md) › [Look it up](README.md#look-it-up) · Go to the part you need

# Commands

Type `./rolecrawl <command>` in a clone's folder, or `rolecrawl <command>` in any folder when you installed it with pipx or uv. In a clone on Windows, it is `python rolecrawl <command>`.

`./rolecrawl` alone lists the commands, and `./rolecrawl <command> --help` shows examples of one. Type one wrong, or by another tool's name, such as `update` or `logs`, and rolecrawl names the one you want. `./rolecrawl --version` says which version you have.

| For | Go to |
|---|---|
| A command | [To start with](#commands-to-start-with) · [For every day](#commands-for-every-day) · [For when you need them](#commands-for-when-you-need-them) · [That start by themselves](#commands-that-start-by-themselves) |
| What to type | [Options for every command](#options-for-every-command) · [Short options](#short-options) · [Names](#names) |
| What comes back | [Output and exit codes](#output-and-exit-codes) · [In a script](#in-a-script) · [The status as JSON](#the-status-as-json) |
| What else counts | [Environment variables](#environment-variables) · [Deprecated commands](#deprecated-commands) |

<a id="commands-to-start-with"></a>

## 🚀 Commands to start with

| Command | What it does |
|---|---|
| `./rolecrawl demo` | Shows what rolecrawl does, with a made-up person and eight made-up adverts |
| `./rolecrawl demo --folder <folder>` | The same, in a new folder that you name |
| `./rolecrawl init` | Sets rolecrawl up. Later, checks your setup and moves what an older version saved |
| `./rolecrawl init --only jobs` | Asks what drops an advert: the lowest pay, words in a title, kinds of role. Also which companies to check |
| `./rolecrawl init --only skills` | Asks for your strengths, the skills you lack, the tools you could pick up, and what is outside your field |
| `./rolecrawl init --only ai` | Asks which AI does the work, and tries its key at once |
| `./rolecrawl init --from <your CV>` | Starts `Evidence.md` from your CV, word for word |
| `./rolecrawl init --defaults` | Sets up without a question, for a machine with no terminal |
| `./rolecrawl init --defaults --force` | The same, and changes notes from an older version without asking |
| `./rolecrawl run` | Finds new adverts now, reviews them and adds the good ones to your board |
| `./rolecrawl run --discover` | Looks for new companies afterwards, even when that is not due |
| `./rolecrawl run --no-discover` | Does not look for new companies. A run takes one of these two |
| `./rolecrawl run --no-review` | Lists the adverts that your AI assistant would review, and stops there |
| `./rolecrawl run --dry-run --limit 5` | Reviews five adverts and writes nothing. `--limit` takes a whole number from 1 |
| `./rolecrawl run --from <file>` | Uses the adverts that an earlier run saved. `--from -` reads them from stdin |
| `./rolecrawl schedule` | Runs rolecrawl at your `run_days` and `run_times`, and keeps the watcher going |
| `./rolecrawl schedule --show` | Says when it runs, and whether anything watches the board |
| `./rolecrawl schedule --off` | Stops both |

### More on demo

It needs no setup and no AI, downloads nothing, and reads none of your files. [Try rolecrawl on made-up adverts](tutorial.md) goes through it with you.

What it makes goes into a new folder, `~/rolecrawl-demo`, or `/documents/rolecrawl-demo` in a container. It stops if that is there already.

### More on init

The first setup asks six questions, and a seventh when Claude Code is not the only AI that is ready. `back` goes to the question before.

Then you see every answer on one page, where typing a line's number changes it, and nothing is written until you accept that page. If setup ends early, the next `./rolecrawl init` goes on where it was. Once you are set up, it shows the same page with your answers.

With `--only jobs` and `--only skills`, Enter keeps an answer as it is. The first names the words it sees most in titles, and the second the gaps that ruled out most adverts.

A key that you type for `--only ai` is hidden, and saved in [the key file](files.md#the-key-file) alone. Without one, an AI that works goes on doing the work.

### More on init --from

It reads a Word (`.docx`), OpenDocument (`.odt`), PDF, HTML or text file, without the AI. Word reads best. A PDF needs `pdftotext`, and one in two columns can come out in an odd order.

It leaves out what looks like your email address, phone number and street, so read the file before a run. An `Evidence.md` that you have filled in stays as it is, and the text goes to `Evidence from your CV.md` beside it. Once you are set up, `--from` does only this.

In a container, put the file in `profile/` first, and give its name alone.

### More on init --defaults

Every setting takes its default, and nothing is scheduled. The name is a made-up one, `Alex Example`, which it reminds you to change. Notes from an older version wait until you confirm, or add `--force`.

It never gives [older roles the same headings](older-roles.md), also with `--force`, as that takes calls to the AI.

Without `search_terms` in `config.toml`, it searches for your job titles. If you take hybrid or on-site work and have no `commutable`, it uses the town in `home`. When it has neither, it stops and says what to add.

### More on run

Only a full run looks for new companies, once your board is up to date. One with `--no-review`, `--dry-run` or `--from` never does.

The adverts of a run are in `~/.cache/rolecrawl/listings/<date>_listings.json`. With `--from`, it does not check the network first.

### More on schedule

[Running rolecrawl](operations.md#schedule-it) has the steps for each system. On Linux without systemd, it prints lines for `crontab -e` instead, and `--off` says to remove them. From a copy that will not last, such as one that `uvx` started, it schedules nothing and says how to keep rolecrawl.

<a id="commands-for-every-day"></a>

## 🚸 Commands for every day

| Command | What it does |
|---|---|
| `./rolecrawl status` | Says what needs you and how to put it right. Then the runs, the watcher, the board and the AI |
| `./rolecrawl status --json` | [The same as JSON](#the-status-as-json), for a script or a monitor |
| `./rolecrawl doctor` | Tries each part of your setup now, and says what puts right the ones that do not work |
| `./rolecrawl doctor --report` | The same for a bug report, without your names, files, addresses or settings |
| `./rolecrawl why "Acme"` | Says what became of an advert, and which rule or reason left it out |
| `./rolecrawl why "<link>"` | The same, for the advert with that link |
| `./rolecrawl add <link>` | Adds an advert that you found, as a role in Shortlisted. It takes several links |
| `./rolecrawl add --draft <link>` | The same, but in To draft, so that the watcher drafts it |
| `./rolecrawl add --text <file> --company <name> <link>` | Takes the advert's text from a file, or from stdin with `--text -`. One link only |
| `./rolecrawl add --dry-run <link>` | Says what your rules make of it. The AI is not asked, and nothing is added |
| `./rolecrawl add -` | Reads the links from stdin, one a line. Empty lines and lines that start with `#` do not count |
| `./rolecrawl draft "Acme"` | Writes and checks the role's CV and cover letter now, whatever its column |

`"Acme"` stands for a company's name, or any part of the role's folder name that no other role has.

### More on status

It changes nothing and asks the AI nothing. A problem that it names is the last one there was, which may be over by now. What it cannot find out is "not known", and it does not wait for a vault that takes over five seconds to answer.

It names [your own lists](customising.md#lists) and rolecrawl's files that cannot be read, and any job board of yours that no run can read. While `places.toml` is one of them, `status` cannot tell whether your `country`, `currency` and `fx_to_usd` are right, so it says nothing about them.

Any other command stops when it needs such a list. A run or a watcher that the schedule started then says so in `Status.md` and in [one alert](alerts.md#every-alert).

On Linux it reads the timer's files, so it does not see a timer that is enabled but stopped. `./rolecrawl doctor` does.

### More on doctor

`status` reads what has happened, and `doctor` finds out what works now. It takes ten seconds at most, as it asks each program and connection side by side. `./rolecrawl init` ends with the same checks.

It changes none of your files and asks the AI nothing. So it can say that you are signed in, but not that your plan has calls left.

The exit code is 1 when something you have set up cannot work, and 0 otherwise. A program that rolecrawl can do without, and a schedule you never set up, get a `-` and count as fine.

### More on why

Words of the job's title after the company pick out one advert: `./rolecrawl why "Acme frontend"`. It looks in your tracker and its archive, the bin, the AI's verdicts, and the adverts of the last `keep_run_files_days`.

A dropped advert is held to your settings as they are now, so ask again after a change. It says whether the advert gets through, or what else would drop it.

It changes nothing and asks the AI nothing. In a terminal a list ends after 25 adverts, and a pipe gets them all. When it knows nothing of an advert, it says where it looked, and the exit code is 1.

### More on draft

It stops when the role has no advert, the AI is out of reach or your master CV is still the template. The card then stays where it is. If you move the card as the draft starts, it asks you to run it again.

<a id="adding-an-advert-by-hand"></a>

### What add prints

[Adding an advert](add-an-advert.md) is the guide. For each link you get one line on stdout: the outcome, a tab, then a path or the link.

| Outcome | Means | After the tab |
|---|---|---|
| `added` | The role is in your tracker | The path of its `Index` note |
| `already tracked` | It was there before, in `Roles/` or `Archive/`. Nothing was written | The path of its `Index` note |
| `would add` | With `--dry-run`: the advert was found and held to the rules | The link |
| `failed` | It could not be added, and the message on stderr says why | The link |
| `skipped` | The AI was out of reach before this link's turn | The link |

It never asks a question. The exit code is 0 when no line says `failed` or `skipped`, and 1 otherwise. It stops before the first link if `Evidence.md` still has the template's placeholders, unless you add `--dry-run`.

### What add writes for an advert's text

| Part | Where it comes from |
|---|---|
| Title | The first line with a letter or a digit, up to 120 characters, without `#` or the marks for bold |
| Company | `--company`, or else the job board's name for it, or else the link's host without `www.` |

The role's `Index` note says what a run would have done:

| When | What the note says |
|---|---|
| A run would have left it out | "Your rules" names the kinds of rule. The fold below has each setting, and your entry that matched |
| A run would have added it | "Your rules" says "Passes" |
| Neither the advert nor its review names a place | "Its place was not checked, as the advert gives none", also there |
| No run reads that company | To add its careers page to `watchlist`, under "Check before you apply" |

<a id="commands-for-when-you-need-them"></a>

## 🧰 Commands for when you need them

| Command | What it does |
|---|---|
| `./rolecrawl preview` | Prints your master CV and a sample letter in the look that is set, and opens both PDFs |
| `./rolecrawl preview --theme banner` | The same in one theme, without styles of your own |
| `./rolecrawl preview --all` | Prints your CV in every theme, without the letter |
| `./rolecrawl preview --watch` | Prints again each time you save your settings, CV, fonts, logo or photo. Ctrl+C ends it |
| `./rolecrawl preview --no-open` | Says where the PDFs are, and does not open them |
| `./rolecrawl check "Acme"` | Checks an application's CV and letter: the page count, the wording, and each claim against your evidence |
| `./rolecrawl check --claims "Acme"` | Checks the claims alone |
| `./rolecrawl restore "Acme"` | Brings a role back from `Archive/`, into Shortlisted |
| `./rolecrawl research "Acme"` | Researches the company in depth, for its `Company` and `Preparation` notes. A draft does this when needed |
| `./rolecrawl export` | Writes every role as CSV on stdout, those in `Archive/` too |
| `./rolecrawl export --output FILE` | Writes the CSV to a file, whose name must end in `.csv`. `--output -` is stdout |
| `./rolecrawl calibrate` | Compares the AI's ratings with [what you decided](look-back.md#compare-the-ratings-with-your-decisions). It writes nothing |

### More on preview

It uses neither the AI nor the network, and changes nothing of yours. Until you fill in your master CV, it prints an invented person's. A value from `secrets_file` shows as its name, such as `[password]`.

With no screen, as over SSH, or with nobody at a terminal, it only says where the PDFs are. The exit code is 1 when no draft could be made from this master CV ([See how it looks](your-cv.md#see-how-it-looks)).

### More on check --claims

It holds every number and tool to your evidence file and your `claim_rules`. It also reads the years given to one skill, and how a letter's opening gives your years. The pages, `doc_bans` and the prose check are left out.

<a id="commands-that-start-by-themselves"></a>

## 🔄 Commands that start by themselves

The schedule starts `watch`, a run starts `discover` when it is due, and `init` offers what `tracker` and `migrate` do.

| Command | What it does |
|---|---|
| `./rolecrawl watch` | Acts on your board until you stop it ([What the watcher does](board-reference.md#what-the-watcher-does)) |
| `./rolecrawl watch --runs` | Also starts the runs at `run_times`, for a machine with no systemd timer. Never use it beside `./rolecrawl schedule` |
| `./rolecrawl watch --once` | Looks at the board once, waits for the work that it starts, and stops |
| `./rolecrawl discover` | Looks for new companies, and adds their job boards to your list. Never during a run |
| `./rolecrawl discover --dry-run` | Lists the job boards that it would add |
| `./rolecrawl collect` | Counts today's adverts on every job board, and saves none |
| `./rolecrawl tracker` | Writes the tracker's views, colours, property types and `Status values.md` again, over any change of yours |
| `./rolecrawl tracker --dry-run` | Lists those files, and writes none |
| `./rolecrawl migrate` | Lists the notes in the oldest layout, one file a role, that would move into folders. So does `--dry-run` |
| `./rolecrawl migrate --apply` | Moves them |

### More on watch --once

It leaves whatever must wait a while first. That is a card you add, a card you moved back or into Applied or Not applying, and anything for the bin. It says which cards it left.

### More on collect

It does not read the job feeds, which allow only a few readings a day. It stops with exit code 1 when over 80% of the job boards give no answer, or when their silence leaves it with no advert.

<a id="options-for-every-command"></a>

## 🎯 Options for every command

Put these before or after the command.

| Option | What it does |
|---|---|
| `-q`, `--quiet` | Prints only warnings, errors and results |
| `--no-input` | Never asks. `init` takes every default, and any other command says which option gives the answer it needs |
| `--no-color` | Prints without colour, as [`NO_COLOR=1`](https://no-color.org/) does for many tools |

<a id="short-options"></a>

## 🔡 Short options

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
| `--report` | `-R` | `doctor` |

**Joining letters.** After the command, letters can share one hyphen: `run -nq` is `run --dry-run --quiet`. One that takes a value goes last, with its value after it: `run -nl 5` or `run -nl5`.

Keep the equals sign for the full name: `--limit=5`. A full name with one hyphen, such as `-limit`, is refused, even when cut short.

These have no letter:

| Option | Taken by | Why |
|---|---|---|
| `--no-color` | Every command | By custom, an option that turns something off is typed in full |
| `--no-input` | Every command | The same |
| `--no-review` | `run` | The same. The obvious letter, `-n`, is `--dry-run`, which does review |
| `--no-discover` | `run` | The same |
| `--no-open` | `preview` | The same |

<a id="output-and-exit-codes"></a>

## 🚦 Output and exit codes

A command's result goes to standard output (stdout). Everything else goes to standard error (stderr): progress, questions, warnings and errors. A scheduled run sends both to `pipeline.log`.

| Exit code | Means |
|---|---|
| 0 | Done. For `check`, every document passed. For `status`, it could answer, even if something needs you |
| 1 | Stopped, and a message says why. For `check`, a document needs fixing. For `add`, a link was not added |
| 2 | The command line was wrong, such as an option that does not exist |
| 130 | Stopped with Ctrl+C |

A command also gives 1, with no message, when the program that reads its output closes it early, as `head` does. A run and the watcher go on with their work, which their log keeps. [Fixing problems](troubleshooting.md) has the messages that need more than they say.

### What each command gives on stdout

| Command | Its result |
|---|---|
| `--help`, `help <command>`, `--version`, `version` | The help, or `rolecrawl` and the version |
| `add` | [One line for each link](#adding-an-advert-by-hand) |
| `calibrate`, `check`, `draft` | The report |
| `collect` | How many adverts, and how many sources were down |
| `doctor` | Each part of your setup, and what puts it right |
| `demo` | What became of each advert and why, the CV and the letter, and what to do next |
| `discover --dry-run` | A line for each job board: its platform, name and matching roles, with tabs between them |
| `export` | The CSV, or with `--output` the file's path |
| `migrate`, `tracker --dry-run` | What would change |
| `research` | The path of the note |
| `run --no-review` | The adverts, with a company's name cut at 24 characters and a title at 52 |
| `schedule`, `init` | On Linux without systemd, the lines for cron |
| `schedule --show` | When it runs or that it is paused, whether the board is watched, and any cron line that starts runs |
| `status` | How things stand, as text or JSON |
| `why` | What became of each advert that fits, the newest first |
| `run`, `watch`, `restore`, `tracker` | Nothing: what they did is on stderr |

### Colour, width and symbols

In a terminal, ✓ is fine, ✗ needs fixing, ! is worth a look and - is only for you to know. Lines are as wide as the terminal, up to 88 characters.

A pipe or a file gets no colour. There, a line that starts with one of those marks stays whole, so that you can search for it. If a symbol shows as `?`, as on some Windows consoles, set `PYTHONIOENCODING=utf-8`.

<a id="in-a-script"></a>

## 📜 In a script

Use an option's full name there, as it explains itself.

| To | Do this |
|---|---|
| Keep the result alone | `./rolecrawl calibrate > report.md`, or a pipe: `./rolecrawl discover --dry-run \| cut -f2` |
| Keep every message too | Add `2>&1`, as in `./rolecrawl run >> run.log 2>&1` |
| See warnings and errors only | Add `--quiet` |
| Never wait for an answer | Add `--no-input` |
| Set up, and change older notes too | `./rolecrawl init --defaults --force` |
| Tell success from failure | Read the exit code. For `status`, read `ok` in its JSON |

<a id="the-status-as-json"></a>
<a id="fields-of-the-status-as-json"></a>

## 🧾 The status as JSON

`./rolecrawl status --json` prints one object, whose fields stay from one minor version to the next. New ones may come, so let a script pass over what it does not know.

| Field | What it holds |
|---|---|
| `ok` | `true` when nothing needs you |
| `problems` | A list, each with `what` happened and the `fix`. It can name a role or a file |
| `last_run` | When the last run finished, to the minute. `null` when there was none, or `Status.md` cannot be read |
| `next_run` | When the next run starts. `null` when none is planned, or it cannot be told |
| `watcher` | `"running"`, `"stopped"`, `"not set up"` or `null`. One on another computer that shares the vault counts too |
| `board` | How many cards each status has, such as `{"Shortlisted": 4}`, without the empty ones. `null` when the vault cannot be read |
| `ai` | The AI and its calls, below |

A time has its offset from UTC, such as `2026-12-24T18:00:00+01:00`. Without settings, or with a mistake in them, `problems` says so and every field after it is `null`.

| In `ai` | What it holds |
|---|---|
| `review`, `research`, `drafts` | The `provider` and `model` of each. `research` is `null` when its AI does none on the web |
| `calls_today`, `calls_limit` | Today's calls, and the most that a day may have |
| `cost_this_month`, `monthly_budget` | In US dollars. `null` for an AI that is not paid by use |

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
| The tracker has the role already | The card goes to Added, with a link to that role | `already tracked` |
| It could not be added | The card goes to Add failed, with the reason in `why_failed` | `failed` |
| Draft the CV and cover letter | Move the card into To draft | `./rolecrawl draft "<Company>"` |
| Bring back an archived role | Not on the board | `./rolecrawl restore "<Company>"` |
| Check only an application's claims | Not on the board | `./rolecrawl check --claims "<Company>"` |

<a id="environment-variables"></a>

## 🌱 Environment variables

An option of a command wins over the setting it matches, as `--limit` does over `max_reviews_per_run`. Where you see "any value", what you set it to does not matter.

### The key of your AI

rolecrawl needs one only for the AI that you chose. Export it, or put it in [the key file](files.md#the-key-file).

| Variable | For |
|---|---|
| `ANTHROPIC_API_KEY` | `ai_provider = "anthropic"`, which also takes `ANTHROPIC_AUTH_TOKEN` in its place |
| `CLAUDE_CODE_OAUTH_TOKEN` | Claude Code where nobody can sign in, [such as a container](deployment.md#with-a-claude-plan). `claude setup-token` makes one |
| `OPENAI_API_KEY` | OpenAI |
| `GEMINI_API_KEY` | Gemini. Without it, `GOOGLE_API_KEY` is used |
| `MISTRAL_API_KEY`, `DEEPSEEK_API_KEY`, `XAI_API_KEY`, `OPENROUTER_API_KEY` | Mistral, DeepSeek, Grok and OpenRouter |
| `LLAMA_API_KEY`, `LM_API_TOKEN`, `ROLECRAWL_AI_KEY` | `llama-cpp`, `lm-studio` and `openai-compatible`, only when your server asks for a key |

### What a command prints and asks

| Variable | What it does |
|---|---|
| `NO_COLOR`, `FORCE_COLOR` | Turns colour off, or keeps it on in a pipe or a file. `TERM=dumb` turns it off too |
| `ROLECRAWL_NO_COLOR` | Any value: no colour from rolecrawl, whatever other tools do |
| `ROLECRAWL_NO_INPUT`, `ROLECRAWL_QUIET` | Any value: the same as `--no-input` and `--quiet` |
| `ROLECRAWL_DEBUG` | Any value: a crash shows its details on screen, and no crash report is written |
| `COLUMNS` | The width for messages in a pipe or a file, up to 88 |
| `PYTHONIOENCODING` | `utf-8` keeps every symbol |

### What rolecrawl may do

| Variable | What it does |
|---|---|
| `ROLECRAWL_NO_AI` | Any value: no AI is asked, and a command that needs one says so and stops |
| `ROLECRAWL_NO_ALERTS` | Any value: no notification, and nothing sent to `notify_url` or `heartbeat_url` |

### Where files and programs are

| Variable | What it does |
|---|---|
| `ROLECRAWL_HOME` | The folder for your settings, in place of `~/.config/rolecrawl/`. It wins over `XDG_CONFIG_HOME` |
| `ROLECRAWL_CONFIG` | A settings file in place of `config.toml` |
| `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_STATE_HOME`, `XDG_CACHE_HOME` | Move [the four folders](files.md#where-your-files-live), on every system. A relative path does not count |
| `CHROME_PATH` | The full path of the browser that prints PDFs, tried before any other. A wrong path stops the print |
| `PLAYWRIGHT_BROWSERS_PATH` | Where Playwright keeps its browsers |
| `NVM_DIR` | Where nvm keeps Node, `~/.nvm` unless you set it. Not read on Windows |
| `CODEX_HOME` | Where your own Codex keeps its sign-in, `~/.codex` unless you set it |

### Your network

| Variable | What it does |
|---|---|
| `SSL_CERT_FILE` | A file of certificates to trust, for a network that reads what passes through it. Codex has its own, `CODEX_CA_CERTIFICATE` |
| `http_proxy`, `https_proxy` | Used for the AI, `notify_url`, `heartbeat_url` and the list of companies. Adverts and pay are always read directly |
| `ANTHROPIC_BASE_URL`, `ANTHROPIC_CUSTOM_HEADERS` | For a gateway to Claude. The key file cannot set them ([Which account Claude Code uses](development/ai-calls.md#which-account-claude-code-uses)) |

rolecrawl sets `ROLECRAWL_HEADLESS`, `ROLECRAWL_PROG`, `ROLECRAWL_PROGRAM` and `ROLECRAWL_TOLD` for the programs it starts, so leave those alone. It gives Codex no `CODEX_API_KEY`, and Claude Code no `CLAUDE_CODE_PLUGIN_DIRS`.

<a id="deprecated-commands"></a>

## 🍂 Deprecated commands

A deprecated command works until the release that removes it, and says each time what to type instead. No command is deprecated at present.

`./rolecrawl claims` was removed in 5.0.0. Use `./rolecrawl check --claims "Acme"`, which prints the same and has the same exit codes.

---

[All guides](README.md)
