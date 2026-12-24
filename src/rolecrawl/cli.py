"""The command line: ./rolecrawl <command> [options], one entry point for every command.

Each command is a module's main(), run with the rest of the arguments, so
`./rolecrawl run --limit 10` is the run module with `--limit 10`.
"""

from __future__ import annotations

import codecs
import errno
import importlib
import io
import os
import sys
from pathlib import Path
from typing import NoReturn

from . import names, ui

# command: (module, function, what it does); {program} is what to type to run rolecrawl
COMMANDS: dict[str, tuple[str, str, str]] = {
    "init": ("init", "main", "set up, or check an existing setup and move what older versions saved"),
    "run": ("run", "main", "a full run now: discovery first if it's due, then collect, review and publish"),
    "add": ("add", "main", "add an advert you found yourself: {program} add <link>"),
    "schedule": ("schedule", "main", "run on a schedule from run_days and run_times (--show, --off)"),
    "discover": ("discover", "cli", "look for new companies to read (--dry-run to preview)"),
    "collect": ("collect", "main", "download today's adverts and count them, nothing else"),
    "research": ("research", "main", 'deep company research before drafting: {program} research "Acme"'),
    "draft": ("draft", "main", 'draft and check a role\'s CV and cover letter: {program} draft "Acme"'),
    "watch": (
        "watch",
        "main",
        "act on the board: add for To add, draft for To draft, undo for back to Shortlisted, date for Applied, archive for Not applying",
    ),
    "restore": ("watch", "restore", 'bring an archived role back to the board: {program} restore "Acme"'),
    "check": ("check_docs", "main", 'check an application\'s CV and cover letter: {program} check "Acme"'),
    "calibrate": ("calibrate", "main", "how Claude's ratings compare with your decisions"),
    "export": (
        "export",
        "main",
        "write every role as a CSV file, for a spreadsheet: {program} export --output ~/Documents/roles.csv",
    ),
    "tracker": ("tracker", "main", "rewrite the Obsidian tracker views, CSS snippet and property types"),
    "migrate": ("migrate", "main", "move one-file role notes into folders (--apply to do it)"),
}

# A deprecated command: what to type instead, and the release that removes it. It still runs, but stays off the
# command list, and each use warns on stderr (clig.dev, Future-proofing; Terminal output, Deprecating a name).
# None at present: the last, claims, was removed in 5.0.0 and is in REMOVED.
DEPRECATED: dict[str, tuple[str, str]] = {}

# A command a major release removed, and what to type instead: typing it gets the unknown-command error,
# with that as its suggestion.
REMOVED: dict[str, str] = {
    "claims": f"check {names.CLAIMS_OPTION}",  # removed in 5.0.0 (decision 0009)
}


def deprecation(name: str) -> str:
    """The one line a deprecated command prints on stderr, and its --help starts with."""
    instead, removed = DEPRECATED[name]
    return f"Deprecated: use {program()} {instead} instead. {program()} {name} is removed in {removed}."


def program() -> str:
    """How the user started this: rolecrawl when installed with pip, ./rolecrawl from a clone (files.program)."""
    from . import files

    return files.program()


def version() -> str:
    """This version: from pyproject.toml in a clone (release-please bumps it there), else the installed one."""
    from . import files

    pyproject = files.ROOT / "pyproject.toml"
    if pyproject.is_file():
        return str(files.read_toml(pyproject)["project"]["version"])
    from importlib.metadata import version as installed

    return installed("rolecrawl")


# Options for every command, taken from anywhere on the line (clig.dev: "make arguments, flags and
# subcommands order-independent"), each passed on as an environment variable so any process it
# starts, and argparse's own help, honours it too.
GLOBAL_OPTIONS: dict[str, tuple[str, str]] = {
    "--no-color": ("NO_COLOR", "no colour, as NO_COLOR=1 does"),
    "--no-input": ("ROLECRAWL_NO_INPUT", "never ask: take defaults, or stop and say which option to use"),
    "--quiet": ("ROLECRAWL_QUIET", "only warnings, errors and results"),
}


def usage() -> str:
    """The top-level help: commands, the options every command takes, and where the docs are."""
    width, me = max(map(len, COMMANDS)), program()
    rows = "\n".join(
        f"  {ui.paint(f'{name:<{width}}', ui.BOLD, ui.CYAN)}  {about.format(program=me)}"
        for name, (_, _, about) in COMMANDS.items()
        if name not in DEPRECATED
    )
    flags = {names.with_letter(f): about for f, (_, about) in GLOBAL_OPTIONS.items()}
    pad = max(map(len, flags))
    options = "\n".join(f"  {f:<{pad}}  {about}" for f, about in flags.items())
    return (
        f"{ui.paint('usage:', ui.BOLD)} {me} [--no-color] [--no-input] [-q] <command> [options]\n"
        f"       {me} help <command>\n"
        f"       {me} --version (or {names.SHORT['--version']})\n\n"
        f"{ui.paint('commands:', ui.BOLD)}\n{rows}\n\n"
        f"{ui.paint('options for every command:', ui.BOLD)}\n{options}\n\n"
        f"{me} <command> --help (or {names.SHORT['--help']}) shows a command's options and examples.\n"
        f"docs: {ui.DOCS}\n"
        f"report a problem: {ISSUES}"
    )


def main(argv: list[str] | None = None) -> None:
    replace_missing()
    replace_unshowable()
    args = take_global_options(sys.argv[1:] if argv is None else argv)
    load_env()  # before any command is imported: llm.ENV copies the environment once, when llm loads
    if not args or args[0] in ("-h", "--help", "help"):
        with ui.result():  # help that was asked for is the result: stdout, as GNU and argparse do
            ui.out(usage())
        return
    if args[0] in ("-V", "--version"):  # name and version on stdout, as the GNU coding standards ask
        ui.out(f"rolecrawl {version()}")
        return
    name, rest = args[0], args[1:]
    if name not in COMMANDS:
        no_command(name)
    module, function, _ = COMMANDS[name]
    if name in DEPRECATED and not asks_for_help(rest):  # stderr only, so a script reading stdout sees no change
        ui.warn(deprecation(name))
    try:
        run(name, module, function, rest)
    except SystemExit as e:
        if isinstance(e.code, str):  # a message for the user: shown as an error, last on screen (clig.dev)
            # Off a terminal it goes to a log or the journal, so settings errors name the setting, not your value.
            ui.error(e.code if sys.stderr.isatty() else getattr(e, "summary", e.code))
            raise SystemExit(1) from None
        raise
    except (KeyboardInterrupt, EOFError):  # Ctrl+C, or Ctrl+D at a prompt: stop quietly, as a person asked
        print(file=sys.stderr)
        ui.error("Stopped.")
        raise SystemExit(130) from None
    except Exception as e:  # a bug: a short message for the person, the whole traceback for whoever fixes it
        from .common import (  # here: loaded by then, as the command that raised it read the state
            DISK_FULL,
            StateBusyError,
            disk_full,
        )

        if isinstance(e, StateBusyError):  # another process held the state lock: not a bug, and it says what to do
            ui.error(str(e))
            raise SystemExit(1) from None
        if disk_full(e):  # not a bug either
            ui.error(DISK_FULL)
            raise SystemExit(1) from None
        if os.environ.get("ROLECRAWL_DEBUG"):
            raise
        if folder := refused_folder(e):
            ui.error(
                f"{folder} cannot be written to, so rolecrawl cannot save there. Give it back to the user rolecrawl "
                f"runs as, or make it writable, then try again. In a container, see {ui.page('deployment.md#folders')}"
            )
            raise SystemExit(1) from None
        report = crash_report(name)
        ui.error(
            f"Something went wrong in {program()} {name}, and it stopped. That's a bug, not something you did. "
            f"The details are in {ui.short(report)}: please report it, with that file, at {bug_report(name)}"
        )
        raise SystemExit(1) from None


def refused_folder(e: Exception) -> Path | None:
    """The one of rolecrawl's own folders that this system would not let it write in, if that is what `e` says."""
    from . import common, files

    if not isinstance(e, OSError) or e.errno not in (errno.EACCES, errno.EPERM, errno.EROFS) or not e.filename:
        return None
    own = (files.user_dir(), common.DATA, common.STATE, common.CACHE)
    path = Path(os.fsdecode(e.filename))
    # A folder that could not be made can be one above them, as /data/state is above /data/state/rolecrawl.
    if not any(path == o or o in path.parents or path in o.parents for o in own):
        return None
    return next((p for p in (path, *path.parents) if p.is_dir()), path)


def take_global_options(args: list[str]) -> list[str]:
    """The command line without the options for every command, each set as its variable instead.

    A letter counts among joined ones too, so -nq is -n and --quiet. What follows a "--" is never an option
    (POSIX.1-2024, XBD 12.2, guideline 10), so it is left for the command.
    """
    end = args.index("--") if "--" in args else len(args)
    args, rest = args[:end], args[end:]
    letters = {names.SHORT[flag][1]: flag for flag in GLOBAL_OPTIONS if flag in names.SHORT}
    left = []
    for arg in args:
        joined, value = names.split_letters(arg)
        given = [arg] if arg in GLOBAL_OPTIONS else [letters[c] for c in joined if c in letters]
        for flag in given:
            os.environ[GLOBAL_OPTIONS[flag][0]] = "1"
        others = "".join(c for c in joined if c not in letters)
        if not given:
            left.append(arg)
        elif others:  # never a lone -, which means stdin
            left.append(f"-{others}{value}")
    args = left + rest
    if args[:1] == ["help"] and args[1:2]:  # help <command>, as git help <command> does
        args = [args[1], "--help"]
    return args


def no_command(name: str) -> NoReturn:
    """Stop with code 2 for an unknown command: a suggestion when one is close, else the list, the error last."""
    hint = f" Did you mean {REMOVED[name]}?" if name in REMOVED else ui.suggest(name, [*COMMANDS, *GLOBAL_OPTIONS])
    if hint:  # one line to fix a typo, or to say what replaced a removed command, not the whole list
        ui.error(f"There's no command {name!r}.{hint} {program()} --help lists them all.")
    else:
        print(f"{usage()}\n", file=sys.stderr)
        ui.error(f"There's no command {name!r}. The commands are listed above.")  # last on screen (clig.dev)
    sys.exit(2)


def replace_missing() -> None:
    """Give a missing stdout or stderr a place to go, so print, ui and logging never meet None.

    Under pythonw.exe, as a Windows task runs the watcher, there is no console and both are None
    (operations.md, Schedule it on Windows). What would have gone there is lost; the log file keeps the log lines.
    """
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            # Left open for the life of the process, as the stream it stands in for would be.
            setattr(sys, name, Path(os.devnull).open("w", encoding="utf-8"))  # noqa: SIM115


def load_env() -> None:
    """Read the API key file before any command, saying on stderr what was wrong with it, never a value."""
    from . import files

    for warning in files.load_env():
        ui.warn(warning)


def replace_unshowable() -> None:
    """Show a ? for a character stdout or stderr cannot encode, such as "é" in a Windows code page, instead of stopping."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper) and not utf_8(stream.encoding):
            stream.reconfigure(errors="replace")


def utf_8(encoding: str) -> bool:
    try:
        return codecs.lookup(encoding).name == "utf-8"
    except LookupError:
        return False


def asks_for_help(rest: list[str]) -> bool:
    """Whether a command's arguments ask for its help, which then says it is deprecated instead."""
    before = rest[: rest.index("--")] if "--" in rest else rest
    # argparse also takes --he for --help, and -h among joined letters, as in -nh
    return any((len(a) > 2 and "--help".startswith(a)) or "h" in names.split_letters(a)[0] for a in before)


ISSUES = ui.ISSUES


def bug_report(command: str) -> str:
    """The bug form, with the version and the command filled in, so a report takes the least typing (clig.dev).

    GitHub fills an issue form's fields from query parameters named by their ids, here those in
    .github/ISSUE_TEMPLATE/bug-report.yml.
    """
    from urllib.parse import urlencode

    query = urlencode(
        {"template": "bug-report.yml", "version": f"rolecrawl {version()}", "command": f"{program()} {command}"}
    )
    return f"{ISSUES}/new?{query}"


def crash_report(command: str) -> Path:
    """Write the traceback of the exception being handled to the logs folder, and return the file."""
    import traceback
    from datetime import datetime

    from . import files
    from .common import LOGS

    files.make_dir(LOGS)
    report = LOGS / f"crash-{datetime.now():%Y-%m-%d-%H%M%S}.log"
    files.write_text(report, f"{program()} {command}, version {version()}\n\n{traceback.format_exc()}")
    return report


def run(name: str, module: str, function: str, rest: list[str]) -> None:
    """Start one command, unless older data still needs moving first."""
    from . import (  # here, not at the top, so --help never reads the settings
        common,
        files,
        relocate,
        rename,
        restructure,
        scratch,
    )

    scratch.sweep()  # what a print or a check that was killed left behind, a page with your private values above all
    if name != "init" and relocate.pending():
        # A run now would start from empty folders: every advert reviewed again, your boards forgotten.
        where = (
            f"folders named {files.OLD_APP}"
            if relocate.renamed()
            else f"project's {relocate.OLD_STATE.name}/ and {relocate.OLD_RUNS.name}/ folders"
        )
        sys.exit(
            f"Your settings or data are still in the {where}, from an older version.\n"
            f"Run {program()} init to move them (it shows where first). Nothing was changed."
        )
    if not asks_for_help(rest):
        common.finish_writes()  # before any note is read, so none is ever read while it is cut short
    # The watcher waits for init instead, saying so in its log and Status.md: a service would restart it in a loop.
    if name not in ("init", "migrate", "watch") and restructure.pending_now():
        # A run now would write new roles beside older ones the tracker no longer reads.
        sys.exit(
            "Your role notes use an older layout, from before each role had Company and Application notes.\n"
            f"Run {program()} init to convert them (it backs them up and asks first). Nothing was changed."
        )
    # migrate and tracker go ahead only when init starts them, as its steps; the watcher waits, as above.
    started_by_init = name in ("migrate", "tracker") and os.environ.get(rename.FROM_INIT)
    if name not in ("init", "watch") and not started_by_init and rename.pending_now():
        # A vault not moved to 5.0.0 yet: its board and its cards still use a name this version has no column for.
        sys.exit(f"Your vault still uses a status this version renamed.\n{rename.message()} Nothing was changed.")
    # Worked out once, before sys.argv changes: program() reads how this was started from sys.argv[0].
    os.environ["ROLECRAWL_PROGRAM"] = program()
    shown = f"{program()} {name}"
    sys.argv = [shown, *rest]
    os.environ["ROLECRAWL_PROG"] = shown  # so each command's --help and usage show how it was started
    getattr(importlib.import_module(f"{__package__}.{module}"), function)()
