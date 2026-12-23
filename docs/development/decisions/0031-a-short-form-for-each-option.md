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

**2. Every option also has a letter, unless there is a reason against it.** clig.dev decides how each letter is chosen, but not how many there are.

- **One letter means one thing in the whole program.** The letters are in one table, `SHORT` in `names.py`. The help, joined letters, the reference and the tests all follow from it.
- **The standard letter comes first,** then one a well-known tool uses for the same thing, then the first letter of the name.
- **An option with no letter gives its reason,** in `NO_SHORT` beside it.
- **Letters can be joined after a command,** as in `run -nq`. [POSIX](https://pubs.opengroup.org/onlinepubs/9799919799/basedefs/V1_chap12.html) asks for this in its guideline 5.

[Short options](../../reference.md#short-options) lists every letter, and each option without one. The ones that are not plain from the name:

| Letter | Why this one |
|---|---|
| `-y`, `--defaults` | What `npm init` uses to skip its questions. `-d` is `--draft` |
| `-i`, `--from` | The file read in, as `-o` is the file written. `-f` is `--force` |
| `-d`, `--draft` | As in `gh pr create`. clig.dev has it for debug, which here is a variable, `ROLECRAWL_DEBUG` |
| `-D`, `--discover` and `-C`, `--claims` | The small letter is taken. No command takes both the small letter and the capital |
| `-x`, `--off` | `-o` is `--output`, and `-O` would be one slip away from it |
| `-1`, `--once` | As in fswatch. `-o` is taken |

Rejected:

| Option | Why not |
|---|---|
| Letters for the common options only | It is clig.dev's advice, and it keeps letters free. This program has few options, and `-a`, `-p`, `-u` and `-v` stay free |
| The same letter for different options in different commands | You would have to remember which command you are in |
| A letter for the `--no-…` options | By custom they have none. `-n` for `--no-review` would also be a costly mix-up with `--dry-run`, which reviews |
| A letter for `migrate --apply` | It rewrites role notes without asking. Typing the name in full is how you confirm, and `-a` means `--all` elsewhere |

This was checked against the [terminal output](../checklists/terminal-output.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Daily commands are shorter to type. Every long name works as before, and so does one cut short, such as `--no-rev`. It is not a breaking change.
- `--help` shows both forms on one line.
- A new option needs a full name, and a letter or a reason. A test fails without them. Fewer letters are free for it, so a later option may get a less obvious letter or none.
- A released letter is an interface: changing what it means would be a breaking change.
- Some error messages name both forms, such as "argument -l/--limit".
