<!-- Diátaxis: reference -->
# Terminal output and prompts

Read this before changing what a command prints or asks. Everything a person reads goes through `src/rolecrawl/ui.py`; a command never prints ANSI codes of its own. The command line follows the [Command Line Interface Guidelines](https://clig.dev/), apart from [a few exceptions](#where-rolecrawl-departs-from-cligdev). [Decision 0003](decisions/0003-the-command-line-follows-clig-dev.md) says why it follows them.

<a id="which-stream"></a>

## 🔀 Which stream

clig.dev's basics: "The primary output for your command should go to `stdout`" and "Log messages, errors, and so on should all be sent to `stderr`" ([clig.dev](https://clig.dev/#the-basics)).

- **Every `ui` helper writes to stderr,** apart from a question at a terminal ([Questions](#questions)). Progress, headings, confirmations, hints, warnings and errors are messages.
- **A command's result goes to stdout:** the report it was asked for, a list, a path, lines to copy. Write it inside `with ui.result():`, where the same helpers write to stdout, or one plain line at a time with `ui.out(text)`. [Commands](../commands.md#output-and-exit-codes) lists each command's result. A list puts one record on each line, so another program can read it.
- **A command whose job is to change something has no result:** what it did is a message. `git` does the same: "Switched to branch" is on stderr.
- **Logs** (`logging`) go to stderr. In a terminal a line is just the message, with `!` for a warning and `✗` for an error. It has no time or level ("Don't treat `stderr` like a log file"). Off a terminal each line has the date, level and module, as it does in `pipeline.log` and `watch.log`.
- **No log line is written twice.** `run` and `watch` also write their own log file, unless stderr already goes to it (`log_lines.same_file`). So a Windows task, which redirects nothing, still leaves a log.
- **A stream may be missing.** Under `pythonw.exe`, which runs the watcher on Windows, Python has no stdout or stderr. `cli.replace_missing` puts a stream that goes nowhere in its place, before anything is printed.
- **Threads print no result.** Work done in parallel hands its results back to the main thread, which prints them. A thread may log a warning, as one whole line.
- **`-q` or `--quiet`** (`ROLECRAWL_QUIET`) drops `say`, `heading`, `ok`, `item`, `step`, `pairs` and `hint` on stderr, and `INFO` log lines. Warnings, errors and results always show.

The scheduled run, the watcher's daily run and the container all capture both streams, so moving a line between them never loses it. A script would notice, though, so a move is a [breaking change](checklists/settings.md#a-breaking-change). Tests pin each command's streams: its result on stdout and nothing else.

<a id="output"></a>

## 💻 Output

| Use | Helper | Looks like |
|---|---|---|
| A section | `ui.heading("Tools")` | A blank line, then bold text |
| Something fine | `ui.ok("Python 3.15", "detail")` | Green ✓, with the detail dimmed |
| Something to fix | `ui.fail(...)` | Red ✗ |
| Something worth a look | `ui.warn(...)` | Yellow ! |
| Something to know that needs nothing | `ui.aside(...)` | A dim - |
| A list | `ui.item(...)` | A bullet, wrapped. In a result going to a file or a pipe, each item stays on one line, for a program to read |
| Numbered steps | `ui.step(1, ...)` | Wrapped lines line up under the text |
| Names and values | `ui.pairs([(name, value), ...])` | Two aligned columns, each value cut to one line |
| A side note | `ui.hint(...)` | Dimmed and indented |
| A paragraph | `ui.say(...)` | Wrapped to the terminal, up to 88 columns |
| A path | `ui.short(path)` | Your home folder shown as `~` |

These follow the [Command Line Interface Guidelines](https://clig.dev/#output):

- **Styling, symbols and wrapping follow the stream** a line goes to.
- **What a person clicks or copies stays in one piece.** Wrapping never splits a link, an option's name or a path from `ui.short`, in a message or in `--help`. It keeps a command whole in these shapes: `rolecrawl` or `docker compose` with one word, or any single word, and the options after it. `docker compose run --rm` before `rolecrawl` stays with it. An option can have a number as its value. After `rolecrawl` or `docker compose`, text in quotes, a web address or a `<placeholder>` stays too. A line goes over the width where one is longer. Any other command can break at a space, such as one with a second plain word or a file name after an option. To write one in a message, add its shape to `_COMMAND` in `ui.py` and to the `InOnePiece` tests.
- **Nothing in a command to type can run by itself.** A stranger may have written a role's name, so put it in with `files.argument`, which quotes it for the shell of this system.
- **Colour only for a person.** Styling is on when the stream a line goes to is a terminal, judged for stdout and stderr separately. It is off when that stream is piped or redirected, or with `TERM=dumb`. On Windows the console must also accept escape codes, which `ui` turns on first. No other module may. A console that refuses gets plain text unless `FORCE_COLOR` is set. Setting [`NO_COLOR`](https://no-color.org/) or `ROLECRAWL_NO_COLOR` to any value, or `--no-color`, turns colour off but keeps bold and dim. Setting [`FORCE_COLOR`](https://force-color.org/) turns styling on when output is not a terminal. When both are set, `NO_COLOR` wins, as in [Python's own rules](https://docs.python.org/3/using/cmdline.html#using-on-controlling-color).
- **Never colour alone.** Every status has its own symbol, and a terminal that cannot show a symbol gets a word (`ok`, `x`). Any other character that a stream cannot show becomes `?`, and never stops the command (`cli.replace_unshowable`).
- **Say what changed.** When a command writes a file, it says which one, by its short path.
- **Brief on success.** One line per thing done; detail only when something needs fixing.
- **Say what to do next.** Setup and errors name the command to run. `schedule --show` and `Status.md` show how things stand.
- **Say something at once.** Before anything slow (the network, the AI, a long wait), say what's happening. A wait of minutes shows progress, a line at a time and never an animation. clig.dev: "Responsive is more important than fast" ([clig.dev](https://clig.dev/#robustness-guidelines)).

<a id="errors-and-exit-codes"></a>

## 🚨 Errors and exit codes

Stop a command with `sys.exit("message")`. `cli.py` shows the message as a red ✗ line on stderr, last on screen where it's read, and exits with code 1. Write the message for a person: what's wrong, then how to fix it, such as "The salary must be a whole number, such as 60000."

A mistake on the command line is answered by `ui.Parser` (every `ui.parser()`) and `cli.py`: the usage, then the error last. When a command or option is close to one that exists, the error ends "Did you mean …?". A word that other tools use, such as `update` or `logs`, gets an answer instead: what to do here, with this computer's paths. `GUESSES` in `cli.py` holds the answers. Such a word is never a second name for a command, as two names for one thing confuse ([clig.dev](https://clig.dev/#subcommands)). It leaves the table once it becomes a command. When there is no answer and nothing is close, an unknown command gets the full list. A command that needs an argument and gets none shows its description and examples too, and where `--help` is.

A crash is a fault in rolecrawl. Its traceback goes to a file, which the message names. The message also links to the bug form, with the version and the command filled in. `ROLECRAWL_DEBUG` shows the traceback on screen too.

| Code | Means |
|---|---|
| 0 | Done |
| 1 | Stopped with a message. With no message when the program that reads the output closes it early, as `head` does (`ui.writing`) |
| 2 | The command line was wrong, such as an unknown command (as argparse does) |
| 130 | Stopped with Ctrl+C or Ctrl+D, with no traceback (128 plus SIGINT's number, as shells report it) |

A new code goes here and in [Commands](../commands.md#output-and-exit-codes), which is for whoever writes a script.

Write every message as the [documentation standard](documentation.md#style) asks, with no negative contractions: "cannot", "never" or "no file there", not "can't" or "isn't". A test reads every string in the code, so a message that uses one fails it (`Messages` in `tests/test_documentation.py`).

A message names a file by the path it really has, from `files.py`, never by a typed `~/.config` path. It differs on Windows, and with `ROLECRAWL_HOME`. A message that says how to install a program takes the words from `systems.hint(program)`. It gives one command where the system is known (`systems.PACKAGES`), and otherwise the ways in `systems.HINTS`.

Name the program with `files.program()`, never by typing `./rolecrawl` into a message. It gives `rolecrawl` for a copy installed with pipx or pip, and `./rolecrawl` in a clone, or `python rolecrawl` in a clone on Windows. In the container it gives `docker compose run --rm rolecrawl`, which is typed on the server. The same test checks. Text written into a file that outlives the command follows these rules:

| Where | Names the program |
|---|---|
| A note in the vault, such as `Status.md` | With `files.program()`, for the copy that wrote it, which is the one to run. A run started by the timer or a cron line finds it too |
| A comment `init` adds to `config.toml` | With `files.program()`, as you typed it |
| A setting's help, which `config.example.toml` and `config.schema.json` are built from | In words, such as "the schedule command", as a generated file cannot know how you installed it |
| The systemd units and the cron line | Never: they start `python3 -m rolecrawl`, which works for both |

Docstrings, comments and the pages for contributors keep `./rolecrawl`, as they are read in a clone. The pages for users say `rolecrawl` ([Steps that stand on their own](documentation.md#steps-that-stand-on-their-own)).

`-h`, `--help`, `help <command>`, `-V`, `--version` and `version` print to stdout and exit 0, as the [GNU coding standards](https://www.gnu.org/prep/standards/html_node/Command_002dLine-Interfaces.html) ask. A command's help leads with its examples, then its options, then the web addresses of the docs, of [Fixing problems](../troubleshooting.md) and of the issues. `./rolecrawl` alone lists the commands in groups, by when someone needs them, with `demo`, `init` and `run` first and the same three addresses last. A new command joins a group in `GROUPS`, below `COMMANDS` in `cli.py`. A command in no group is not listed, and a test fails.

<a id="options-every-command-takes"></a>

## 🔧 Options every command takes

`cli.py` takes these from anywhere on the line and passes each on as an environment variable, so a command it starts honours them too:

| Option | Variable |
|---|---|
| `--no-color` | `NO_COLOR` |
| `--no-input` | `ROLECRAWL_NO_INPUT` |
| `-q`, `--quiet` | `ROLECRAWL_QUIET` |

A new option every command needs goes in `GLOBAL_OPTIONS`, not in each parser, and in `EVERY_COMMAND` in `names.py`. Its name and letter follow the steps below.

### Adding an option

1. **Give it a full name,** such as `--quiet`, and never a letter only. clig.dev: "Have full-length versions of all flags", as the full version "is useful in scripts where you want to be verbose and descriptive" ([clig.dev](https://clig.dev/#arguments-and-flags)). Use the standard name where there is one. The command's `add_argument` gives this name alone.
2. **Choose its letter.** Every option has one, except those that start with `--no-`, as their obvious letter, `-n`, is `--dry-run` ([decision 0031](decisions/0031-a-short-form-for-each-option.md)). Take the first of these that is free:

   - the letter a documented standard gives, such as `-n` or `-f` in clig.dev
   - the one a well-known tool uses in the same way
   - the first letter of the name, or its capital where the small one is taken, as with `-D` and `-C`

   A letter means one thing in the whole program, and no command has both a letter and its capital. So a slip between them stops with an error. Leave `-p` (port), `-u` (user) and `-v` (verbose or version) free, as they mean that in other tools. `-x` for `--off` is the one letter chosen another way: `-o` was taken, and `-O` is too like it.
3. **Enter it in `names.py`:**

   | Table | What goes there |
   |---|---|
   | `SHORT` | Its letter. `ui.Parser` adds it to the command, so `--help` shows both |
   | `WITH_VALUE` | The option, when it has a letter and takes a value. Joined letters, such as `-nl5`, are read with it |
   | `NO_SHORT` | A `--no-…` option, with the reason it has no letter |
   | `NAMES` or `COMMAND_LINE_ONLY` | A row in `NAMES` when the board does the same thing, or else the option under its command |

4. **Document it** in [Commands](../commands.md), by its full name. Examples, scripts and cron lines use full names too. Then run `python3 scripts/build_reference.py`, which writes the letter into [Short options](../commands.md#short-options).
5. **Run the tests.** `LongAndShortOptions` in `tests/test_documentation.py` fails when a name, a letter or a table entry is missing, or when a letter has two meanings. `CommandsInReference` fails when Reference leaves the option out.

`ui.Parser` refuses a full name typed with one hyphen, and suggests the right one. Without that, `-company=Acme` would be `-c` with a value of "ompany=Acme". Code that looks for an option in text someone typed elsewhere, as `schedule` does with your crontab, reads letters with `names.split_letters`. A command asks its parser, never `sys.argv`.

### What an option may do

- **`--output FILE` writes a result to a file,** as clig.dev names it: "Output file." ([clig.dev](https://clig.dev/#arguments-and-flags)). With `-`, it goes to stdout.
- **A command that reads stdin should say so** when stdin is a terminal, as `run --from -` does. Otherwise it looks stuck.
- **A role's name is the one thing given without an option,** on the commands that act on a role. `add` takes links the same way.
- **An option takes a value or it does not.** None has a value you may leave out.
- **No option takes a password, a key or a token,** as a command line is kept in the shell's history and shown to other users. Only the question on which AI to use asks for a key, through `ui.ask_hidden`. What is typed never shows, and goes into the key file alone. A terminal that cannot hide it is not asked.
- **The default suits most people.**
- **Commands have one level.** A second would need its words to match across every command.
- **An option never changes its meaning.** A new meaning is a new option.

An option that shows what would change is called `--dry-run`. It shows that on stdout, and changes nothing. `add`, `discover` and `tracker` have one. `migrate` previews unless given `--apply`, and takes `--dry-run` too. It rewrites notes, so a preview first is the safe default, and `--apply` keeps its name. `schedule --show` says what is set up. The `preview` command is something else: it shows how your documents look, and has no change to hold back.

Something that is hard to undo is confirmed first, with a flag that confirms it for a script: `init --force`.

<a id="deprecating-a-command-or-option"></a>

## 🌅 Deprecating a command or option

A command or option a user may have typed into a script is an interface. Renaming one follows clig.dev's [Future-proofing](https://clig.dev/#future-proofing): "Keep changes additive where you can" and "Warn before you make a non-additive change". Here that means:

1. **Add the new name in a minor release,** doing exactly what the old one did. The old name keeps working as an alias.
2. **Warn on each use of the old name,** as clig.dev asks: "when they pass the flag you're looking to deprecate, tell them it's going to change soon", and "tell them how to do it". The `feat` commit that adds the new name says so, and release-please puts it in the changelog. The warning is one line on stderr, through `ui.warn`, which writes every message there. It says what to type instead and the release that removes it, always in the form "Deprecated: use … instead. … is removed in …" (`cli.deprecation`). Nothing on stdout changes, so a script reading the result sees no difference. Logs and journals get the line too, as stderr is where a script's warnings are read.
3. **Stop warning once they use the new name.** The new name prints no warning, as clig.dev asks.
4. **Hide the old name, but document it.** It is left off the list `./rolecrawl` shows. Its `--help` gives the same line under its usage line, and prints no warning on stderr as well. [Commands](../commands.md#deprecated-commands) lists it once, under Deprecated commands, with what replaces it and when it goes.
5. **Remove it in the next major release,** as [Releases and CI](releases-and-ci.md#versions) asks for a change of name. Typing the old name then gets the error for an unknown command, which suggests the new name. A command's name must match exactly: a shortened one is never accepted.

For a command, add it to `DEPRECATED` in `cli.py`, with what to type instead and the release that removes it. `cli.py` prints the warning, and `cli.deprecation(name)` gives the line for its `--help`. A test holds each entry to its row in Commands. To remove one, move it from `DEPRECATED` to `REMOVED`, with what to type instead, and say so in Reference. For example, `claims` became `check --claims` in 5.0.0.

<a id="questions"></a>

## 💬 Questions

Ask with `asking.ask`, which asks again for an answer it cannot read, and with `ui.confirm` for yes or no. A question looks like this:

```text

  Such as: Full right to work in the country, no sponsorship needed. Leave your nationality out.
? What's your right to work, as your CV should state it? (optional)
```

- **The question is short and plain**, ending in a question mark: "Which town or area do you live in?", not "Where you live, as a town or area".
- **Examples and rules go in the hint**, the dim line above it, after a blank line so it reads as part of this question: `hint="Such as gambling or defence."`. A list's hint ends "Separate several with commas."
- **The default is in brackets**, and Enter takes it. With no default, a question that can be skipped says `(optional)`. One that cannot says nothing, and Enter is answered with "This one needs an answer."
- **A default has a reason, and the hint says what it is:** "The guess comes from your CV." With no reason, there is no default.
- **`back` returns to the question before**, with its answer as the default. At the first question it says so.
- **A page to check comes before anything is written.** Each answer has a numbered line, and typing the number asks it again. Enter accepts the page.
- **Yes or no shows `[Y/n]` or `[y/N]`**, the capital being what Enter answers, and the question names its subject: "Move your data now?", not "Move it now?".
- **Never require a prompt.** Without a terminal, or with `--no-input`, `ui.ask` and `ui.confirm` stop rather than wait. `./rolecrawl init` with `--no-input` takes every default, as `--defaults` does; without a terminal and without either, it stops and says to use `--defaults`.
- **The question goes to the terminal.** At a terminal it is written to stdout, where Python's line editing works. When stdout is a file or a pipe it is written to stderr, so it never lands in the result. The hint is always on stderr.
- **Only `init` asks.** Every other command takes what it needs from its options and the settings.
- **Colour in a question is marked for line editing** only when Python has `readline`, which Windows does not. The marks would show as stray characters there (`ui.paint`).
- **Ctrl+C always works**, at any question.

<a id="running-setup-again"></a>

## 🔁 Running setup again

A second `./rolecrawl init` keeps what is set, as `npm init` (it is "strictly additive", [npm](https://docs.npmjs.com/cli/v11/commands/npm-init/)) and [`aws configure`](https://docs.aws.amazon.com/cli/latest/reference/configure/) (Enter keeps the current value) do:

1. **Missing:** it asks only for what the file lacks and nothing can stand in for, such as the kinds of job.
2. **The page to check:** the answers of the first setup, a numbered line each. Enter accepts them, and a number changes its line.
3. **Saved:** only when something changed. The file is backed up, then updated in place. An answer fills in its setting's line, commented out or not, however many lines the value takes. A setting the file has no line for goes into its own group, with the comment a new file gives it (`settings.place`). Nothing is ever added twice or tacked on at the end.

With `--defaults` it lists every setting in place of the page, and fills in what is missing with its default.

A setting that follows from an answer, such as `search_terms` from the job titles, follows a changed answer too. Once you have written it yourself, it never does (`questions.followed`).

<a id="which-question-asks-for-a-setting"></a>

### Which question asks for a setting

A setting that only the user can answer goes in one of these places, and a test looks for it:

| Place | For |
|---|---|
| The six, `questions.SIX` | What no advert can be found or rated without. Adding a seventh needs a design note |
| `--only jobs`, in `parts.PARTS` | What drops an advert, which is easier to say after seeing a list |
| `--only skills`, in `parts.PARTS` | How to weigh the evidence, which is easier to say after seeing ratings |
| `questions.BY_HAND` | What has a good default, or waits until a letter is drafted. [Configuration](../configuration.md) describes it |

<a id="checking-a-change"></a>

## ✅ Checking a change

Tests use `TerminalOutput.Tty`, a `StringIO` that says it's a terminal, to check styling. A command's test captures both streams and checks its result is on stdout and nothing else is. The helpers are tested in `Streams` in `tests/test_ui.py`, and each command in its own tests. To see a change for real without touching your own settings, run it with `scripts/sandboxed.sh`.

<a id="where-rolecrawl-departs-from-cligdev"></a>

## 🧭 Where rolecrawl departs from clig.dev

The exceptions, with the reason for each:

| clig.dev asks for | rolecrawl | Why |
|---|---|---|
| Man pages | None | A tool that makes them is a dependency, and a copy kept by hand drifts. `--help` and the docs say the same |
| `--plain`, when output for people is hard for a program to read | None. The table of `run --no-review` cuts long names to fit | It would be a new option, so it needs a `feat` of its own |
| `--json` on every command | `status` alone has it, as a monitor or an assistant reads how things stand. `export` writes CSV | No script is known to need it elsewhere |
| A pager for a lot of text | None | No command prints more than a screen or two for a person to read. A longer result, such as `export`, is meant for a file or a pipe |
| A dry run before a bulk change | None on `restore`, `draft`, `research` and `schedule` | Each is a small thing you asked for by name. clig.dev calls such a change mild: "You might want to prompt for confirmation, you might not" ([clig.dev](https://clig.dev/#arguments-and-flags)) |
| A dry run that changes nothing and prints the result | `run --dry-run` reviews for real, so it uses your plan or your budget. It writes no notes and remembers no adverts, and reports on stderr | `run --no-review` is the preview on stdout |
| A question before something is replaced | `tracker` replaces its base file and its styles without asking | You asked for exactly that, and it has `--dry-run` |
| Consent before another program's settings change | `tracker` adds the types of its properties to Obsidian's `types.json` without asking | The same. Every other entry stays |
| One-letter options only for the common ones | Every option has one, except the `--no-…` ones | There is one rule to remember. One table holds the letters, so none is used twice |
| Standard names for options | `migrate --apply` and `init --defaults` keep their own | A new name would break the scripts that use them |
| No shortened names | An option may be cut short while it is clear, such as `--no-rev`. A command may not | clig.dev's rule is about commands. Python accepts the short options, and refusing them would break whoever types them |
| `DEBUG` | `ROLECRAWL_DEBUG` | Other tools read `DEBUG` in their own ways. clig.dev also says "Avoid commandeering widely used names" ([clig.dev](https://clig.dev/#environment-variables)) |
| No secrets in environment variables | The key or token of your AI, such as `OPENAI_API_KEY`, is read from there, or from [the key file](../files.md#the-key-file) | Anthropic's own library and Claude Code read them there, and a container is set up that way |
| A single binary | A Python package and a container image | It needs Python anyway |

Two of its other points have no test. No command depends on a server this project runs, so an old version keeps working. Output for people may change in any release, as long as it stays on its stream.
