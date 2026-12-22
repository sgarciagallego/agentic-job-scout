<!-- Diátaxis: reference -->
# Terminal output and prompts

Read this before changing what a command prints or asks. Everything a person reads goes through `src/rolecrawl/ui.py`; a command never prints ANSI codes of its own.

## Output

| Use | Helper | Looks like |
|---|---|---|
| A section | `ui.heading("Tools")` | A blank line, then bold text |
| Something fine | `ui.ok("Python 3.15", "detail")` | Green ✓, with the detail dimmed |
| Something to fix | `ui.fail(...)` | Red ✗ |
| Something worth a look | `ui.warn(...)` | Yellow ! |
| A list | `ui.item(...)` | A bullet, wrapped |
| Numbered steps | `ui.step(1, ...)` | Wrapped lines line up under the text |
| Names and values | `ui.pairs([(name, value), ...])` | Two aligned columns, each value cut to one line |
| A side note | `ui.hint(...)` | Dimmed and indented |
| A paragraph | `ui.say(...)` | Wrapped to the terminal, up to 88 columns |
| A path | `ui.short(path)` | Your home folder shown as `~` |

These follow the [Command Line Interface Guidelines](https://clig.dev/#output):

- **Colour only for a person.** Styling is on when the stream is a terminal, and off when it's piped or redirected, or `TERM=dumb`. On Windows the console must also accept escape codes, which `ui` turns on first; one that refuses gets plain text unless `FORCE_COLOR` is set. Setting [`NO_COLOR`](https://no-color.org/) to any value, or `--no-color`, turns colour off but keeps bold and dim. Setting [`FORCE_COLOR`](https://force-color.org/) turns styling on when output is not a terminal. When both are set, `NO_COLOR` wins, as in [Python's own rules](https://docs.python.org/3/using/cmdline.html#using-on-controlling-color).
- **Never colour alone.** Every status has its own symbol, and a terminal that cannot show a symbol gets a word (`ok`, `x`).
- **Say what changed.** When a command writes a file, it says which one, by its short path.
- **Brief on success.** One line per thing done; detail only when something needs fixing.
- **Logs are separate.** `logging` goes to stderr, with a short time in a terminal, and to `pipeline.log` in full. `print` and `ui` are for what a person reads.

## Errors and exit codes

Stop a command with `sys.exit("message")`. `cli.py` shows the message as a red ✗ line on stderr, last on screen where it's read, and exits with code 1. Write the message for a person: what's wrong, then how to fix it, such as "The salary must be a whole number, such as 60000."

| Code | Means |
|---|---|
| 0 | Done |
| 1 | Stopped with a message |
| 2 | The command line was wrong, such as an unknown command (as argparse does) |
| 130 | Stopped with Ctrl+C or Ctrl+D, with no traceback (128 plus SIGINT's number, as shells report it) |

Write every message as the [documentation standard](documentation.md#style) asks, with no negative contractions: "cannot", "never" or "no file there", not "can't" or "isn't". A test reads every string in the code, so a message that uses one fails it (`Messages` in `tests/test_documentation.py`).

Name the program with `files.program()`, never by typing `./rolecrawl` into a message. It gives `rolecrawl` for a copy installed with pipx or pip, and `./rolecrawl` in a clone. The same test checks. Text written into a file that outlives the command follows these rules:

| Where | Names the program |
|---|---|
| A note in the vault, such as `Status.md` | With `files.program()`, for the copy that wrote it, which is the one to run. A run started by the timer or a cron line finds it too |
| A comment `init` adds to `config.toml` | With `files.program()`, as you typed it |
| A setting's help, which `config.example.toml` and `config.schema.json` are built from | In words, such as "the schedule command", as a generated file cannot know how you installed it |
| The systemd units and the cron line | Never: they start `python3 -m rolecrawl`, which works for both |

Docstrings, comments and the docs keep `./rolecrawl`, as [Reference](../reference.md#commands) says.

`--help` and `--version` print to stdout and exit 0, as the [GNU coding standards](https://www.gnu.org/prep/standards/html_node/Command_002dLine-Interfaces.html) ask.

## Deprecating a command or option

A command or option a user may have typed into a script is an interface. Renaming one follows clig.dev's [Future-proofing](https://clig.dev/#future-proofing): "Keep changes additive where you can" and "Warn before you make a non-additive change". Here that means:

1. **Add the new name in a minor release,** doing exactly what the old one did. The old name keeps working as an alias.
2. **Warn on each use of the old name,** as clig.dev asks: "when they pass the flag you're looking to deprecate, tell them it's going to change soon", and "tell them how to do it". The warning is one line on stderr, through `ui.warn(..., stream=sys.stderr)`. It says what to type instead and the release that removes it. Nothing on stdout changes, so a script reading the result sees no difference. Logs and journals get the line too, as stderr is where a script's warnings are read.
3. **Stop warning once they use the new name.** The new name prints no warning, as clig.dev asks.
4. **Hide the old name, but document it.** It is left off the list `./rolecrawl` shows. Its `--help` gives the same line under its usage line, and prints no warning on stderr as well. [Reference](../reference.md#deprecated-commands) lists it once, under Deprecated commands, with what replaces it and when it goes.
5. **Remove it in the next major release,** as [Releases and CI](releases-and-ci.md#versions) asks for a change of name.

For a command, add it to `DEPRECATED` in `cli.py`, with what to type instead and the release that removes it. `cli.py` prints the warning, and `cli.deprecation(name)` gives the line for its `--help`. A test holds each entry to its row in Reference. The first was `claims`, now `check --claims` ([decision 0009](decisions/0009-one-vocabulary.md)).

## Questions

Ask with `ui.ask` and `ui.confirm` (in `init.py`, through its `ask` and `yes`). A question looks like this:

```text

  Such as: Full right to work in the UK, no sponsorship needed. Leave your nationality out.
? What's your right to work, as your CV should state it? (optional)
```

- **The question is short and plain**, ending in a question mark: "Which town or area do you live in?", not "Where you live, as a town or area".
- **Examples and rules go in the hint**, the dim line above it, after a blank line so it reads as part of this question: `hint="Such as gambling or defence."`. A list's hint ends "Separate several with commas."
- **The default is in brackets**, and Enter takes it. With no default, the question says `(optional)`.
- **Yes or no shows `[Y/n]` or `[y/N]`**, the capital being what Enter answers, and the question names its subject: "Move your data now?", not "Move it now?".
- **Never require a prompt.** Without a terminal, `./rolecrawl init` stops and says to use `--defaults`, which takes every default without asking.
- **Ctrl+C always works**, at any question.

## Running setup again

A second `./rolecrawl init` keeps what's set and fills in what's missing, as `npm init` (it is "strictly additive", [npm](https://docs.npmjs.com/cli/v11/commands/npm-init/)) and [`aws configure`](https://docs.aws.amazon.com/cli/latest/reference/configure/) (Enter keeps the current value) do:

1. **Already set:** every setting in `config.toml`, grouped as the file groups them, as names and values.
2. **Still to answer:** a count of the settings not set yet, then the questions for those only the user can answer. The rest use their defaults without asking.
3. **Saved:** the file is backed up, then updated in place. An answer fills in its setting's line, commented out or not, however many lines the value takes. A setting the file has no line for goes into its own group, with the comment a new file gives it (`settings.place`). Nothing is ever added twice or tacked on at the end.

A new setting that only the user can answer needs a question in `where_you_work`, `OWN_WORDS` or `YOUR_RULES`, so a rerun asks it.

## Checking a change

Tests use `TerminalOutput.Tty`, a `StringIO` that says it's a terminal, to check styling. To see a change for real without touching your own settings, point `ROLECRAWL_CONFIG` and the XDG variables at a scratch folder. Then run the command in a terminal.
