"""The command line: ./rolecrawl <command> [options], one entry point for every command.

Each command is a module's main(), run with the rest of the arguments, so
`./rolecrawl run --limit 10` is the run module with `--limit 10`.
"""

from __future__ import annotations

import codecs
import contextlib
import errno
import importlib
import io
import os
import string
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn

from . import names, ui

if TYPE_CHECKING:
    from .common import Config  # never at the start, so --help never reads the settings

# command: (module, function, what it does); {program} is what to type to run rolecrawl
COMMANDS: dict[str, tuple[str, str, str]] = {
    "demo": ("demo", "main", "see what it does, with a made-up person and adverts: no setup, no network, no AI"),
    "init": ("init", "main", "set up, or check an existing setup and move what older versions saved"),
    "run": ("run", "main", "a full run now: find new adverts, review them and add the good ones to your board"),
    "add": ("add", "main", "add an advert you found yourself: {program} add <link>"),
    "schedule": ("schedule", "main", "run on a schedule from run_days and run_times (--show, --off)"),
    "status": ("status", "main", "how things stand: what needs you, the last and next run, the board (--json)"),
    "doctor": ("doctor", "main", "try each part of your setup, and say what puts it right (--report)"),
    "why": ("why", "main", 'what became of an advert, and why: {program} why "Acme"'),
    "discover": ("discover", "cli", "look for new companies to read (--dry-run to preview)"),
    "collect": ("collect", "main", "download today's adverts and count them, nothing else"),
    "research": ("research", "main", 'deep company research before drafting: {program} research "Acme"'),
    "draft": ("draft", "main", 'draft and check a role\'s CV and cover letter: {program} draft "Acme"'),
    "preview": (
        "preview",
        "main",
        "see your CV and a sample letter in the look you set, without the AI (--all, --watch)",
    ),
    "watch": (
        "watch",
        "main",
        "act on the board: add for To add, draft for To draft, undo for back to Shortlisted, date for Applied, archive for Not applying",
    ),
    "restore": ("watch", "restore", 'bring an archived role back to the board: {program} restore "Acme"'),
    "check": ("check_docs", "main", 'check an application\'s CV and cover letter: {program} check "Acme"'),
    "calibrate": ("calibrate", "main", "how the AI's ratings compare with your decisions"),
    "export": (
        "export",
        "main",
        "write every role as a CSV file, for a spreadsheet: {program} export --output ~/Documents/roles.csv",
    ),
    "tracker": ("tracker", "main", "rewrite the Obsidian tracker views, CSS snippet and property types"),
    "migrate": ("migrate", "main", "move one-file role notes into folders (--apply to do it)"),
}

# The command list, by when you need them. git and gh group theirs so, and clig.dev asks for the most common first.
GROUPS: dict[str, tuple[str, ...]] = {
    "commands to start with": ("demo", "init", "run", "schedule"),
    "commands for every day": ("status", "doctor", "why", "add", "draft"),
    "commands for when you need them": ("preview", "check", "restore", "research", "export", "calibrate"),
    "commands that usually start by themselves": ("watch", "discover", "collect", "tracker", "migrate"),
}

# The commands that read none of your settings, data or notes. No key is loaded for them, and nothing of yours is
# checked, moved or finished before they start: they work before a setup, and beside one that waits for init.
ALONE = ("demo",)
# The commands that change none of your notes, and so start whatever state the vault is in. `status` and `doctor` say
# what is left.
CHANGE_NONE = ("preview", "status", "doctor")
# These change nothing either, and leave a note that was cut short to the next command that writes. They stop for init,
# as an older layout hides roles from them.
READ_ONLY = ("why",)

# A deprecated command: what to type instead, and the release that removes it. It still runs, but stays off the
# command list, and each use warns on stderr (clig.dev, Future-proofing; Terminal output, Deprecating a name).
# None at present: the last, claims, was removed in 5.0.0 and is in REMOVED.
DEPRECATED: dict[str, tuple[str, str]] = {}

# A command a major release removed, and what to type instead: typing it gets the unknown-command error,
# with that as its suggestion.
REMOVED: dict[str, str] = {
    "claims": f"check {names.CLAIMS_OPTION}",  # removed in 5.0.0 (decision 0009)
}

# What people type for a command by guess, and the answer each gets in place of the list of commands. A second name
# for a command would only confuse (clig.dev, Subcommands), so none of these is one. A word that becomes a command
# leaves this table. In an answer, {me} is what to type to run rolecrawl, and places() gives it and the other names.
GUESSES: dict[tuple[str, ...], str] = {
    ("update", "upgrade"): "To update, {update} and then run {me} init. {docs}upgrading.md#upgrade has the rest.",
    ("config", "settings", "edit"): "Your settings are in {settings}. After a change, {me} init checks them.",
    ("log", "logs"): "The logs are in {logs}: pipeline.log for the runs, watch.log for the board.",
    ("start", "restart"): "{me} schedule sets up the scheduled runs, and the watcher that acts on the board.",
    (
        "stop",
        "pause",
    ): "{me} schedule --off turns off the scheduled runs and the watcher. {me} schedule sets them up again.",
    ("setup", "install"): "{me} init sets rolecrawl up, and keeps the settings you have.",
    ("test", "diagnose", "health"): "{me} doctor tries each part of your setup, and says what puts it right.",
    ("open", "board", "list", "ls", "show", "roles", "queue"): "Your roles are in {tracker}, which opens in Obsidian. "
    "{me} export --output {csv} writes them as a spreadsheet.",
    (
        "search",
        "find",
        "fetch",
        "sync",
        "review",
    ): "{me} run looks for new adverts, reviews them and adds the good ones.",
    ("retry", "resume"): "{me} run reviews every advert that no earlier run has. "
    'To draft a role again, run {me} draft "<Company>".',
    ("apply", "cv", "letter"): '{me} draft "<Company>" writes the CV and cover letter. You send them yourself.',
    ("theme", "themes", "look", "style", "print"): "{me} preview shows your CV and a sample letter as they will look, "
    "and {me} preview --all shows every theme.",
    ("undo", "archive", "bin", "remove", "delete", "rm"): "Move the role's card on the board: back to "
    f"{names.SHORTLISTED} to undo a draft, or to {names.NOT_APPLYING} to archive the role. "
    '{me} restore "<Company>" brings an archived one back. {docs}applications.md#moving-a-card-back has the rest.',
    ("cost", "usage", "spend"): "Only an AI that you reach with a key charges by use. {me} status shows this "
    "month's cost, and today's calls to any AI. {docs}how-it-works.md#spend has the rest.",
    ("model",): "The AI model for each job is set by review_model, research_model and draft_model in {settings}. "
    "The last two, left empty, follow the first. {docs}configuration.md#how-the-ai-reviews lists the values.",
    ("ai", "login"): "Which AI rolecrawl uses, and how it signs in, is set by ai_provider in {settings}. "
    "{docs}choosing-an-ai.md#switch-to-another-ai has the steps.",
    (
        "uninstall",
    ): "{me} schedule --off turns off the runs and the watcher. {docs}operations.md#uninstall has the other "
    "steps, and says what stays on your computer.",
}

# In the container, Docker does these instead.
GUESSES_IN_IMAGE: dict[tuple[str, ...], str] = {
    (
        "update",
        "upgrade",
    ): "The server gets the new image, not the container: {docs}deployment.md#updating has the steps.",
    ("start", "restart"): "On the server, docker compose up -d starts the runs, and watches the board.",
    ("stop", "pause"): "On the server, docker compose stop stops everything. To stop only the runs: "
    "{docs}deployment.md#pause-the-daily-runs",
    ("uninstall",): "On the server, docker compose down removes the container. Your settings, data and vault stay in "
    "the server's folders: {docs}deployment.md#folders",
}

# How to get the newest version, by files.installed_with.
UPDATES = {
    "git": "run git pull in {root}",
    "download": f"download and unpack the newest release from {ui.ISSUES.removesuffix('/issues')}/releases",
    "pipx": "run pipx upgrade rolecrawl",
    "uv": "run uv tool upgrade rolecrawl",
    "pip": "run {python} -m pip install --upgrade rolecrawl",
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
    from . import files

    me = program()
    pad = max(map(len, COMMANDS))  # one width for every group, so the names and the texts each line up
    commands = "".join(
        f"{ui.beside('', ui.paint(f'{heading}:', ui.BOLD))}\n"
        f"{ui.listing([(f'{name:<{pad}}', COMMANDS[name][2].format(program=me).replace(files.ROLES_CSV, files.roles_csv())) for name in group], ui.BOLD, ui.CYAN)}\n\n"
        for heading, group in GROUPS.items()
    )
    options = [(names.with_letter(f), about) for f, (_, about) in GLOBAL_OPTIONS.items()]
    typed = f"{me} [--no-color] [--no-input] [-q] <command> [options]"
    more = f"{me} <command> --help (or {names.SHORT['--help']}) shows a command's options and examples."
    return (
        f"{ui.beside(ui.paint('usage:', ui.BOLD) + ' ', typed)}\n"
        f"       {me} help <command>\n"
        f"       {me} --version (or {names.SHORT['--version']})\n\n"
        f"{commands}"
        f"{ui.paint('options for every command:', ui.BOLD)}\n{ui.listing(options)}\n\n"
        f"{ui.beside('', more)}\n"
        f"{ui.MORE}"
    )


def main(argv: list[str] | None = None) -> None:
    replace_missing()
    replace_unshowable()
    args = take_global_options(sys.argv[1:] if argv is None else argv)
    if not args or args[0] not in ALONE:
        load_env()  # before any command is imported, so everything it starts finds the keys
    if not args or args[0] in ("-h", "--help", "help"):
        with ui.result():  # help that was asked for is the result: stdout, as GNU and argparse do
            ui.out(usage())
        return
    if args[0] in ("-V", "--version", "version"):  # name and version on stdout, as the GNU coding standards ask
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
            ui.error(e.code if ui.watched(sys.stderr) else getattr(e, "summary", e.code))
            raise SystemExit(1) from None
        raise
    except (KeyboardInterrupt, EOFError):  # Ctrl+C, or Ctrl+D at a prompt: stop quietly, as a person asked
        print(file=sys.stderr)
        ui.error("Stopped.")
        raise SystemExit(130) from None
    except Exception as e:  # a bug: a short message for the person, the whole traceback for whoever fixes it
        from .common import (  # here: loaded by then, as the command that raised it read the state
            DISK_FULL,
            DamagedError,
            StateBusyError,
            disk_full,
        )

        if isinstance(e, (StateBusyError, DamagedError)):  # not a bug, and it says what to do
            ui.error(str(e))
            raise SystemExit(1) from None
        if disk_full(e):  # not a bug either
            ui.error(DISK_FULL)
            raise SystemExit(1) from None
        if os.environ.get("ROLECRAWL_DEBUG"):
            raise
        if said := outside_fault(e):
            ui.error(said)
            raise SystemExit(1) from None
        report = crash_report(name)
        ui.error(
            f"Something went wrong in {program()} {name}, and it stopped. That's a bug, not something you did. "
            f"The details are in {ui.short(report)}: please report it, with that file, at {bug_report(name)}"
        )
        raise SystemExit(1) from None


def outside_fault(e: Exception) -> str:
    """What to say of an error that the disk gave, or that a note gave by moving or refusing a write. "" for any other."""
    from . import common, files

    if not isinstance(e, OSError) or not e.filename:
        return ""
    if folder := refused_folder(e):
        return (
            f"{folder} cannot be written to, so rolecrawl cannot save there. Give it back to the user rolecrawl "
            f"runs as, or make it writable, then try again. In a container, see {ui.page('deployment.md#folders')}"
        )
    path = Path(os.fsdecode(e.filename))
    if e.errno == errno.EIO:
        return (
            f"The disk gave an error at {ui.short(path)}, so this stopped. Check that disk or drive, then run it again."
        )
    try:
        vault = Path(str(files.read_toml(common.config_path()).get("vault") or "")).expanduser()
    except (OSError, SystemExit, RuntimeError):
        return ""
    if not vault.is_absolute() or vault not in path.parents:
        return ""
    if isinstance(e, FileNotFoundError):
        return f"{ui.short(path)} was moved, renamed or deleted while rolecrawl was using it, so this stopped. Run it again."
    if e.errno == errno.EBUSY:  # common.NoteChangedError, or a write that was cut off and is not finished yet
        return (
            f"{ui.short(path)} was being changed by another program, so it was left as it is and this stopped. "
            "Wait a moment, then run it again."
        )
    if e.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
        return (
            f"{ui.short(path)} cannot be written to, so this stopped. Another program may have it open, or it belongs to "
            "another user. Close it there or make it writable, then run this again."
        )
    return ""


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


def places() -> dict[str, Callable[[], str]]:
    """What the names in an answer stand for on this computer, each worked out only when an answer holds it."""
    from . import common, files, settings, tracker

    def update() -> str:
        # The whole path in quotes, as ~ is no home folder there. PowerShell runs a path in quotes only after an &.
        python = f'{"& " if sys.platform == "win32" else ""}"{sys.executable}"'
        return UPDATES[files.installed_with()].format(root=ui.short(files.ROOT), python=python)

    def cfg() -> common.Config:
        path = common.config_path()  # not config(), which also warns about settings that disagree
        return settings.load(files.read_toml(path), str(path))

    return {
        "me": program,
        "docs": lambda: ui.page(""),
        "update": update,
        "settings": lambda: ui.short(common.config_path()),
        "tracker": lambda: ui.short(tracker.base_path(cfg())),
        "logs": lambda: ui.short(common.LOGS),
        # In the container, a folder of the server: a file written anywhere else goes with the container.
        "csv": files.roles_csv,
    }


def answer(word: str) -> str:
    """What to say to a command typed by guess, with the paths and the steps of this computer, or nothing."""
    if word.startswith(("http://", "https://")):
        return f'To add an advert, run {program()} add "<link>", with its link between the quotes.'
    from . import common, schedule

    tables = (GUESSES_IN_IMAGE, GUESSES) if schedule.in_image() else (GUESSES,)
    said = next((said for table in tables for words, said in table.items() if word in words), "")
    held = [field for _, field, _, _ in string.Formatter().parse(said) if field]
    path = common.config_path()
    if not path.is_file() and {"settings", "tracker"}.intersection(held):
        return f"rolecrawl is not set up here yet. {program()} init does that."
    this = places()
    try:
        return said.format(**{field: this[field]() for field in held})
    except (OSError, SystemExit):  # a mistake in the settings, so nothing in them can be read
        return f"{ui.short(path)} needs fixing first. {program()} init says what is wrong."


def no_command(name: str) -> NoReturn:
    """Stop with code 2 for an unknown command: an answer or a suggestion when there is one, else the list."""
    if said := answer(name):
        ui.error(f"There's no command {name!r}. {said}")
        sys.exit(2)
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
    (docs/development/board-and-watcher.md). What would have gone there is lost; the log file keeps the log lines.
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
    if name not in (*ALONE, *CHANGE_NONE):
        make_ready(name, rest)
    # Worked out once, before sys.argv changes: program() reads how this was started from sys.argv[0].
    os.environ["ROLECRAWL_PROGRAM"] = program()
    shown = f"{program()} {name}"
    sys.argv = [shown, *rest]
    os.environ["ROLECRAWL_PROG"] = shown  # so each command's --help and usage show how it was started
    getattr(importlib.import_module(f"{__package__}.{module}"), function)()


# Each step that only init can do after an update: what is in the way, and what to run. A command stops for it.
def to_move() -> tuple[str, str] | None:
    """Settings or data in the folders of an older version. A run now would start from empty ones: every advert
    reviewed again, your boards forgotten."""
    from . import files, relocate  # here and below, not at the top, so --help never reads the settings

    if not relocate.pending():
        return None
    where = (
        f"folders named {files.OLD_APP}"
        if relocate.renamed()
        else f"project's {relocate.OLD_STATE.name}/ and {relocate.OLD_RUNS.name}/ folders"
    )
    return (
        f"Your settings or data are still in the {where}, from an older version.",
        f"Run {program()} init to move them (it shows where first).",
    )


def to_convert(cfg: Config | None = None) -> tuple[str, str] | None:
    """Role notes in an older layout. A run now would write new roles beside ones that the tracker no longer reads."""
    from . import restructure

    if not (restructure.pending(cfg, skip_cloud=True) if cfg else restructure.pending_now()):
        return None
    return (
        "Your role notes use an older layout, from before each role had Company and Application notes.",
        f"Run {program()} init to convert them (it backs them up and asks first).",
    )


def to_rename(cfg: Config | None = None) -> tuple[str, str] | None:
    """A vault not moved to 5.0.0 yet: its board and its cards still use a name this version has no column for."""
    from . import rename

    pending = rename.pending_step(cfg, skip_cloud=True) if cfg else rename.pending_now()
    return ("Your vault still uses a status this version renamed.", rename.message()) if pending else None


def init_step(cfg: Config) -> tuple[str, str] | None:
    """The step that init has left in your vault, for a command that names it and goes on.

    Looked for as the watcher does: a note only in the cloud is left there, and what cannot be read is passed over.
    """
    from . import files

    for step in (to_convert, to_rename):
        with contextlib.suppress(OSError, ValueError, files.InCloud):
            if said := step(cfg):
                return said
    return None


def stop_for(step: tuple[str, str] | None) -> None:
    if step:
        sys.exit(f"{step[0]}\n{step[1]} Nothing was changed.")


def make_ready(name: str, rest: list[str]) -> None:
    """Finish what a stopped command left, and stop when older data still needs moving."""
    from . import common, rename, scratch  # here, not at the top, so --help never reads the settings

    scratch.sweep()  # what a print or a check that was killed left behind, a page with your private values above all
    if name != "init":
        stop_for(to_move())
    if name not in READ_ONLY and not asks_for_help(rest):
        common.finish_writes()  # before any note is read, so none is ever read while it is cut short
    # The watcher waits for init instead, saying so in its log and Status.md: a service would restart it in a loop.
    if name not in ("init", "migrate", "watch"):
        stop_for(to_convert())
    # migrate and tracker go ahead only when init starts them, as its steps; the watcher waits, as above.
    started_by_init = name in ("migrate", "tracker") and os.environ.get(rename.FROM_INIT)
    if name not in ("init", "watch") and not started_by_init:
        stop_for(to_rename())
