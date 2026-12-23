<!-- Diátaxis: explanation -->
# 0031. A long and a short form for each option

## 🚦 Status

Accepted, 2026-12-23. It changes part of [0003](0003-the-command-line-follows-clig-dev.md).

## 🧩 Context

Every option has a long name, such as `--dry-run`, but no rule or test keeps it so. Only `-h`, `-V`, `-q` and `-o` were short. Someone who types the same commands each day wants less to type.

[clig.dev](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md), which the command line follows, says two things about this:

- "Have full-length versions of all flags." The reason: "Having the full version is useful in scripts where you want to be verbose and descriptive".
- "Only use one-letter flags for commonly used flags". Otherwise you "pollute" the short names, "forcing you to use convoluted letters and cases for flags you add in the future".

It lists standard letters, among them `-n` for `--dry-run`, `-f` for `--force`, `-o` for `--output` and `-q` for `--quiet`. It also lists `-a` for all, `-d` for debug, `-p` for port and `-u` for user. The [GNU table of long options](https://www.gnu.org/prep/standards/html_node/Option-Table.html) gives the letters that GNU programs use, such as `-n` in `make` for `dry-run`.

Tools with commands of their own choose like this:

| Tool | What it does |
|---|---|
| [GitHub CLI, `gh pr create`](https://raw.githubusercontent.com/cli/cli/trunk/pkg/cmd/pr/create/create.go) | Most options have a letter, such as `-d` for `--draft`. `--no-maintainer-edit` has none |
| [git, `git commit`](https://raw.githubusercontent.com/git/git/master/Documentation/git-commit.adoc) | Common options have one, and `-c` and `-C` are two different options. `--no-edit` has none |
| [npm, `npm init`](https://raw.githubusercontent.com/npm/cli/latest/docs/lib/content/commands/npm-init.md) | `-y` is there "to skip the questionnaire altogether" |

Two single-purpose tools settle a letter each. [wget](https://www.gnu.org/software/wget/manual/wget.txt) has `-i` for `--input-file`, where `-` is stdin. [fswatch](https://raw.githubusercontent.com/emcrisostomo/fswatch/master/fswatch/src/fswatch.cpp), a watcher, has `-1` for "Exit fswatch after the first set of events is received."

## 🎯 Decision

**1. Every option has a full name.** None may have a letter only, the options that every command takes included. A script is read long after it is written, and full names explain themselves there. So the documentation's scripts, cron lines and examples use them too.

**2. Every option also has a letter, except those that start with `--no-`.** clig.dev advises letters only for the common options. We go further, so that there is one rule to remember. Without it, someone has to learn which options have a letter and which do not. A `--no-…` option has none because its obvious letter, `-n`, is `--dry-run`.

- **One letter means one thing in the whole program.** The letters are in one table, `SHORT` in `names.py`. The help, joined letters, the reference and the tests all follow from it.
- **A letter comes from a documented standard where one gives it.** Else it is the one a well-known tool uses in the same way.
- **With neither behind it, a letter is the first one of the name,** or its capital where the small one is taken. The one exception is `-x`, for `--off`.
- **A capital and its small letter are never both options of one command.** So a slip between them stops with an error, and never does something else.
- **Letters can be joined after a command,** as in `run -nq`. [POSIX](https://pubs.opengroup.org/onlinepubs/9799919799/basedefs/V1_chap12.html) asks for this in its guideline 5.
- **A full name typed with one hyphen is refused,** before anything is fetched or paid for. Otherwise `-company=Acme` would be `-c` with the company "ompany=Acme". This covers a name cut short too, so a value that looks like one needs a space: `-t ext`, not `-text`.

[Short options](../../reference.md#short-options) lists every letter, and the options without one. The ones that are not plain from the name:

| Letter | Why this one |
|---|---|
| `-f`, `--force` | clig.dev has it for commands "which are doing something destructive that usually require user confirmation". `init` asks before it moves or converts notes, and this answers yes for a script |
| `-y`, `--defaults` | What `npm init` uses to skip its questions. `-d` is `--draft` |
| `-i`, `--from` | The file read in, as `-o` is the file written. `-f` is `--force` |
| `-d`, `--draft` | As in `gh pr create`. clig.dev has it for debug, which here is a variable, `ROLECRAWL_DEBUG` |
| `-D`, `--discover` and `-C`, `--claims` | The small letter is taken, and neither command has it |
| `-x`, `--off` | `-o` is `--output`, and `-O` would be one slip away from it |
| `-1`, `--once` | As in fswatch. `-o` is taken |
| `-a`, `--apply` | The first letter. In other tools `-a` is often `--all`, but no option here has that name. `migrate --apply` copies the Roles folder to the backups folder first. Links it corrects in notes elsewhere in the vault are not in that copy |

Rejected:

| Option | Why not |
|---|---|
| Letters for the common options only | It is clig.dev's advice, and it keeps letters free. But each option would then need its own answer to whether it has one. `-p`, `-u` and `-v` stay free |
| The same letter for different options in different commands | You would have to remember which command you are in |
| A letter for the `--no-…` options | By custom they have none. `-n` for `--no-review` would also be a costly mix-up with `--dry-run`, which reviews |

This was checked against the [terminal output](../checklists/terminal-output.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Daily commands are shorter to type. Every long name works as before, and so does one cut short, such as `--no-rev`. It is not a breaking change.
- `--help` shows both forms on one line.
- A new option needs a full name and a letter. A test fails without them, unless it starts with `--no-`. Fewer letters are free for it, so a later option may get a less obvious letter.
- A released letter is an interface: changing what it means would be a breaking change.
- Some error messages name both forms, such as "argument -l/--limit".
