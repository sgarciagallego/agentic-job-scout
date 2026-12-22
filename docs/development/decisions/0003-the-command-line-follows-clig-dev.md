<!-- Diátaxis: explanation -->
# 0003. The command line follows clig.dev

## Status

Accepted, 2026-12-22

## Context

The owner decided that rolecrawl's command line follows the [Command Line Interface Guidelines](https://clig.dev/) completely (audit finding 48). Until now `ui.py` printed every status line, heading and hint to stdout, while clig.dev says "Send messaging to `stderr`. Log messages, errors, and so on should all be sent to `stderr`", and keeps stdout for "the primary output for your command" and anything machine-readable. The guidelines were read in full from their [raw Markdown](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md) on 2026-12-21.

Three things limit the choice:

- **Output that is captured today must stay captured.** The systemd unit appends both streams to `pipeline.log` (`StandardOutput=append:` and `StandardError=append:` in `src/rolecrawl/systemd/rolecrawl.service`), the cron line ends `>> pipeline.log 2>&1`, `watch.py` starts the daily run with `stdout` set to `pipeline.log` and `stderr=subprocess.STDOUT`, `run.py` sends discovery's two streams to `discover.log`, and the container's `docker logs` shows both streams. `init.py` reads `./rolecrawl tracker`'s stderr when it fails.
- **AGENTS.md's standing rules:** standard library only, everything a person reads goes through `ui.py`, a command stops with `sys.exit("message")`, and a change to `llm.py` needs a golden run.
- **Scripts.** Nothing in the docs promised what stdout carries, but a script may read it, so moving a line from one stream to the other is listed below as a change a script would notice.

How established tools split the streams: `git` writes progress and "Switched to branch" to stderr and data (`git status --porcelain`, `git log`) to stdout; `docker pull` and `curl` write progress to stderr; `jq` and `grep` write only results to stdout. Python's own `argparse` writes `--help` to stdout and usage errors to stderr with exit code 2, as the [GNU coding standards](https://www.gnu.org/prep/standards/html_node/Command_002dLine-Interfaces.html) ask.

## Audit

Every guideline in clig.dev's Guidelines section, against what rolecrawl did before this change. "Fixed" means this change makes it comply; "Exception" is for the owner to accept or overrule, with the reason.

### The basics

| Guideline | Before | Complies | Fix |
|---|---|---|---|
| Use an argument parsing library | `argparse`, through `ui.parser()` | Yes | |
| Zero exit code on success, non-zero on failure; map codes to the main failure modes | 0, 1 (stopped with a message), 2 (usage), 130 (Ctrl+C); `check` and `claims` exit 1 when a document fails | Yes | Codes documented in Reference as well as in the development page |
| Primary output to stdout | Mixed with messaging | No | Each command's result goes to stdout (table below) |
| Messaging to stderr | Status lines, headings and hints went to stdout | No | `ui.py` writes to stderr unless inside `ui.result()` |

### Help

| Guideline | Before | Complies | Fix |
|---|---|---|---|
| `-h` and `--help` show help, on every command | Yes | Yes | |
| Concise help when a command that needs arguments gets none | argparse's one-line usage and an error | No | `draft`, `research`, `restore`, `check` and `claims` with no arguments show the description, usage, examples and where `--help` is, then the error, exit 2 |
| `myapp help` and `myapp help subcommand` | `help` worked, `help <command>` didn't | No | `help <command>` shows that command's help |
| A support path in the top-level help | None | No | The issues address, under the list of commands |
| Link to the web documentation in help | None | No | The docs address in the top-level help and under every command's options |
| Lead with examples | Examples came after the options | No | Examples come before the options |
| Most common commands first | `init` and `run` first | Yes | |
| Formatting in help, terminal-independent | Bold headings at the top level; argparse colours each command's help itself on recent Pythons (3.15 does by default), honouring `NO_COLOR` | Yes | |
| Suggest what the user meant | No suggestion | No | A mistyped command or option gets "Did you mean …?" |
| Expecting piped input on a terminal: show help | No command reads stdin, apart from `run --from -` added here, which says it's waiting | Yes | |

### Documentation

| Guideline | Before | Complies | Fix |
|---|---|---|---|
| Web-based documentation | `docs/` on GitHub | Yes | |
| Terminal-based documentation | `--help` on every command | Yes | |
| Consider man pages | None | Exception | A man page needs a generator such as ronn or a hand-kept copy that drifts. `--help` and the web docs carry the same information |

### Output

| Guideline | Before | Complies | Fix |
|---|---|---|---|
| Human-readable output first; detect a TTY per stream | Styling followed stdout's TTY for every line | Partly | Styling follows the stream each line is written to |
| Machine-readable output where it doesn't hurt usability | Results mixed with messages | Fixed | stdout carries only results, one record per line |
| `--plain` when human output breaks machine output | The `run --no-review` table cuts long names to fit | Exception | Proposed as a follow-up: `--plain` (tab-separated, uncut) on `run --no-review`. It is new interface, so it belongs in its own `feat` |
| `--json` | None | Exception | Proposed as the same follow-up, for `check`, `claims`, `run --no-review` and `schedule --show`. No script reads rolecrawl's output today that needs it |
| Output on success, brief | Yes | Yes | |
| `-q` to hide non-essential output | None | No | `-q` and `--quiet` before or after the command |
| If you change state, say so | `tracker` didn't name its files | No | `tracker` names each file it writes |
| Make the current state easy to see | `schedule --show` | Yes | |
| Suggest commands to run next | Yes, in `init` and errors | Yes | |
| Make boundary-crossing actions explicit | Network reads were announced late or not at all | No | See Robustness |
| Colour with intention | Yes | Yes | |
| Disable colour off a TTY, `NO_COLOR`, `TERM=dumb`, `--no-color`; an app-specific variable | All but the last, checked against stdout only | Partly | Checked per stream; `ROLECRAWL_NO_COLOR` added |
| No animations off a TTY | No animations | Yes | |
| Symbols where they help | ✓ ✗ !, with words where they can't be shown | Yes | |
| Nothing only the developers understand, by default | Tracebacks go to a crash file | Yes | |
| Don't treat stderr like a log file: no level labels | Terminal log lines started with the time, and warnings with `warning:` | No | In a terminal a warning is `!` and an error `✗`, as `ui.py` shows them, with no time or label. Off a terminal, where the line goes into `pipeline.log`, the full format stays |
| Use a pager for a lot of text | No command prints more than a screen or two | Exception | Nothing needs one |

### Errors

| Guideline | Before | Complies | Fix |
|---|---|---|---|
| Rewrite errors for humans | Yes, through `sys.exit("message")` | Yes | Other agents are improving individual messages in their own branches |
| Signal-to-noise | A mistyped command printed the whole usage | No | A suggestion and one hint when there's a close match; the list only when there isn't |
| Most important information last | The unknown-command error came before the usage | No | The error is the last line |
| Unexpected errors: debug information and how to report | A crash file and the issues address | Yes | |
| Effortless bug reports | A bare issues address | No | The address opens the bug form with the version and the command filled in |

### Arguments and flags

| Guideline | Before | Complies | Fix |
|---|---|---|---|
| Prefer flags to args | One positional, the role's name, on the commands that act on a role | Yes | The primary thing a command acts on |
| Full-length versions of all flags | Yes | Yes | |
| One-letter flags only for common ones | `-h`, `-V` | Yes | `-q` added, a standard one |
| Standard flag names | `--dry-run`, `--help`, `--version`; `migrate` previews unless given `--apply`; `init` takes `--defaults` | Partly | `--no-input` and `--quiet` added; `migrate --dry-run` accepted; `init --force` added. `--apply` and `--defaults` stay, so nothing breaks |
| Make the default right for most users | Yes | Yes | |
| Prompt for missing input; never require a prompt | Only `init` asks; it stops without a terminal and says to use `--defaults` | Yes | `ui.ask` and `ui.confirm` refuse to wait on a missing terminal, as a guard for any later caller |
| `--dry-run` on commands that change things | `run` and `discover` have it; `migrate` previews by default | Partly | Added to `tracker` and `migrate`. `restore`, `draft`, `research`, `calibrate` and `schedule` are explicit, small requests (clig.dev's "mild" level, where "you might not" confirm): no `--dry-run`, an exception. `schedule --show` reports what is set up |
| Confirm before anything dangerous; a flag for scripts | `init` asks before moving or converting anything, but `--defaults` leaves notes unconverted with no way to convert them from a script; `migrate` needs `--apply`; `tracker` replaces its three files without asking | Partly | `init --force` answers yes to moving and converting, for scripts. `tracker` is an explicit request to replace its own files (clig.dev's "mild" level), so it gets `--dry-run` rather than a question |
| `-` for stdin or stdout where input or output is a file | `run --from FILE` only | No | `run --from -` reads the listings from stdin |
| Optional value: a word such as "none" | No flag takes an optional value | Yes | |
| Order-independent arguments | `--no-color` anywhere; others per command | Yes | The new global flags work anywhere too |
| Secrets not from flags | No flag takes a secret | Yes | |

### Interactivity

| Guideline | Before | Complies | Fix |
|---|---|---|---|
| Prompts only when stdin is a TTY | Yes, in `init` | Yes | |
| `--no-input` | None | No | `--no-input` anywhere on the line: `init` takes every default, as with `--defaults` |
| Don't echo passwords | No password is asked for | Yes | |
| Let the user escape | Ctrl+C and Ctrl+D stop with code 130 | Yes | |
| Prompts' messaging on stderr | `input()` wrote its question to stdout even when stdout was a file | No | When stdout isn't a terminal, the question goes to stderr |
| Knowing a person is there | A run's stop was reported as unattended (Status.md, alerts) unless both stdin and stderr were terminals | No | Judged by stderr alone, so `run --from - < file` at a terminal isn't treated as unattended |

### Subcommands

| Guideline | Before | Complies | Fix |
|---|---|---|---|
| Consistent across subcommands | Every command's parser comes from `ui.parser()` | Yes | |
| Consistent names for several levels | One level | Yes | |
| No ambiguous or similar names | `check` and `claims` differ in name and help | Yes | |

### Robustness

| Guideline | Before | Complies | Fix |
|---|---|---|---|
| Validate input | Settings are checked on load | Yes | |
| Responsive: something within 100 ms | `run` said nothing until collecting had finished or the first progress line; `research` said nothing for the minutes Claude takes; `discover` said nothing while it downloaded the registry | No | Each says what it's doing before the slow part. `run` says when it's waiting for the network |
| Progress when something takes long | Progress lines every `PROGRESS_EVERY` seconds while collecting; discovery every 2,000 boards | Yes | |
| Parallel work, output not interleaved | Threads don't print; the main thread logs | Yes | |
| Timeouts | Every request has one | Yes | |
| Recoverable; crash-only | Runs remember what they've seen; discovery exits at once at its limit | Yes | |

### Future-proofing

| Guideline | Before | Complies | Fix |
|---|---|---|---|
| Additive changes; warn before non-additive ones | | Yes | Every flag added here is new; no flag changes meaning. The stream move is listed below |
| Changing human output is usually fine | | Yes | |
| No catch-all subcommand; no arbitrary abbreviations of commands | Commands match exactly | Yes | argparse still accepts unambiguous prefixes of long options (`--no-rev`), which clig.dev doesn't cover; turning that off would break anyone who types them, so it stays |
| No time bombs | | Yes | |

### Signals, configuration, environment, naming, distribution, analytics

| Guideline | Before | Complies | Fix |
|---|---|---|---|
| Ctrl+C exits at once, saying so | "Stopped.", code 130 | Yes | |
| XDG folders | Yes | Yes | |
| Ask before changing another program's configuration | `schedule` writes its own systemd units and prints cron lines for you to add | Yes | |
| Precedence: flags, environment, project, user, system | Flags, then `ROLECRAWL_CONFIG`, then `config.toml` | Yes | |
| Environment variable names | Upper case, digits and underscores | Yes | |
| General-purpose variables: `NO_COLOR`, `FORCE_COLOR`, `TERM`, `HOME`, `COLUMNS` (through `shutil.get_terminal_size`), proxies (through `urllib`) | Yes | Yes | |
| `DEBUG` for more output | `ROLECRAWL_DEBUG` shows a crash's traceback | Exception | clig.dev also says "Avoid commandeering widely used names", and `DEBUG` means different things to different tools (Node's `debug` reads it as a list of names). `ROLECRAWL_DEBUG` stays |
| Read `.env` where appropriate | `~/.config/rolecrawl/env`, read by the systemd unit | Yes | |
| Don't read secrets from environment variables | `ANTHROPIC_API_KEY` is read from the environment by the `api` backend | Exception | The Anthropic SDK and Claude Code read it there, and the container is configured that way. A key file (systemd's `LoadCredential=`, or a `*_file` setting) is proposed as a follow-up: it changes `llm.py`, which needs a golden run of its own |
| A simple, memorable, lowercase name | `rolecrawl` | Yes | |
| Distribution: a single binary or the platform's installer; easy to uninstall | A Python package (`pipx`) and a container | Exception | clig.dev says the single-binary rule doesn't apply to a tool for one language's users; rolecrawl needs Python anyway. An uninstall how-to belongs to the documentation group (finding 10) |
| No analytics without consent | None collected | Yes | |

## Decision

We will make stdout carry a command's result and nothing else, and stderr everything about getting there.

`ui.py`'s helpers (`say`, `heading`, `ok`, `fail`, `warn`, `item`, `step`, `pairs`, `hint`, `error`) write to stderr. Inside `with ui.result():` they write to stdout, and `ui.out(text)` writes one plain line of a result. Styling, symbols and wrapping follow the stream the line goes to. `-q` or `--quiet` hides `say`, `heading`, `ok`, `item`, `step`, `pairs` and `hint` on stderr, and `INFO` log lines; warnings, errors and results still show.

| Command | stdout | stderr |
|---|---|---|
| `rolecrawl`, `--help`, `help <command>`, `--version` | The help or version | |
| `init` | The cron lines to add, where there's no systemd | Everything else, the questions included |
| `run` | `--no-review`: the table of adverts Claude would review | Logs, messages, the line above the table |
| `schedule` | `--show`: when it runs and whether the board is watched. Without systemd: the cron lines | What it wrote and turned on |
| `discover` | `--dry-run`: each board it would add | Logs |
| `collect` | The count of listings and sources down | "Reading every job board…" |
| `research` | The path of the Application note | "Researching…" |
| `draft` | The report: each problem, each file, Ready to apply | "Drafting…", the stop message |
| `check`, `claims` | The report for each role | Stop messages |
| `calibrate` | The path of `Calibration.md` | |
| `tracker` | `--dry-run`: each file it would write | The files it wrote |
| `migrate` | The plan: each move, and the count | Backups, what was moved, "Nothing changed" |
| `export` | The CSV, or with `--output` the file's path | What it wrote, and each note it left out |
| `watch`, `restore` | Nothing | Logs and messages |

New command-line options, each in [Reference](../../reference.md#commands): `--no-input`, `-q`/`--quiet` and `help <command>` at the top level; `init --force`; `migrate --dry-run`; `tracker --dry-run`; `run --from -`. A new environment variable, `ROLECRAWL_NO_COLOR`.

Checked against the [terminal output checklist](../checklists/terminal-output.md), the [documentation checklist](../checklists/documentation.md) and the [settings checklist](../checklists/settings.md#a-breaking-change).

## Consequences

- **A script reading rolecrawl's stdout sees less.** This is a change a script would notice, so the commit is marked breaking, and the release is a major version. Every change:
  1. Status lines, headings, hints and paragraphs from every command move from stdout to stderr, except the results listed above.
  2. `init`'s whole conversation, `restore`'s and `tracker`'s confirmation, `schedule`'s "Runs …" line when it installs, `migrate --apply`'s progress and `draft`'s "Drafting …" line are on stderr.
  3. `run --no-review` prints its "Claude would review these" line on stderr and only the table on stdout.
  4. In a terminal, log lines lose their time and their `warning:` and `error:` labels, and gain `!` and `✗`. Off a terminal (`pipeline.log`) they are unchanged.
  5. An unknown command prints the error last, after a suggestion or the list of commands.
  6. A prompt's question goes to stderr when stdout isn't a terminal.
  7. A run that stops while its stderr is a terminal is treated as attended even when stdin is redirected, so it no longer writes Status.md or sends alerts then.
  Nothing the user must run follows from this; a script that wants the old mix uses `2>&1`.
- **What's captured today stays captured.** The systemd unit, the cron line and the watcher send both streams to `pipeline.log`, and `docker logs` shows both, so the log keeps every line. Lines are now in order there: stdout to a file was block-buffered and stderr wasn't, so a run's messages used to land out of order with its log lines.
- **No settings or data move,** so `init` has nothing to convert. The settings checklist's breaking-change rule about `init` doesn't apply.
- **Tests pin the streams:** a result is on stdout and nothing else is; messages are on stderr; quiet hides what it should.
- **Harder:** a new command has to decide what its result is and wrap it in `ui.result()`. The checklist asks this.
- **The docs gain** the streams and exit codes in Reference, the new options, and the rule in [Terminal output and prompts](../terminal-output.md).
- **Left for the owner:** the exceptions above, and the proposed follow-ups (`--plain` and `--json`, a key file for the `api` backend).
