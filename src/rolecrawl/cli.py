"""The command line: ./rolecrawl <command> [options], one entry point for every command.

Each command is a module's main(), run with the rest of the arguments, so
`./rolecrawl run --limit 10` is the run module with `--limit 10`.
"""

from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

from . import ui

# command: (module, function, what it does)
COMMANDS: dict[str, tuple[str, str, str]] = {
    "init": ("init", "main", "set up, or check an existing setup and move what older versions saved"),
    "run": ("run", "main", "a full run now: discovery first if it's due, then collect, review and publish"),
    "schedule": ("schedule", "main", "run on a schedule from run_days and run_times (--show, --off)"),
    "discover": ("discover", "cli", "look for new companies to read (--dry-run to preview)"),
    "collect": ("collect", "main", "download today's listings and count them, nothing else"),
    "research": ("research", "main", 'deep company research before drafting: ./rolecrawl research "Acme"'),
    "draft": ("draft", "main", 'draft and check a role\'s CV and cover letter: ./rolecrawl draft "Acme"'),
    "watch": ("watch", "main", "act when you move a card: draft for Generate, archive for Not applying"),
    "restore": ("watch", "restore", 'bring an archived role back to the board: ./rolecrawl restore "Acme"'),
    "check": ("check_docs", "main", 'check an application\'s CV and cover letter: ./rolecrawl check "Acme"'),
    "claims": ("verify_claims", "main", 'only the claim check: ./rolecrawl claims "Acme"'),
    "calibrate": ("calibrate", "main", "how Claude's ratings compare with your decisions"),
    "tracker": ("tracker", "main", "rewrite the Obsidian tracker views, CSS snippet and property types"),
    "migrate": ("migrate", "main", "move one-file role notes into folders (--apply to do it)"),
}


def program() -> str:
    """How the user started this: rolecrawl when installed with pip, ./rolecrawl from a clone.

    Both are called rolecrawl, so the clone's launcher is told apart by where it is.
    """
    from . import files

    if known := os.environ.get("ROLECRAWL_PROGRAM"):  # worked out when the command started (see run)
        return known
    started = Path(sys.argv[0])
    installed = started.name == "rolecrawl" and started.resolve() != (files.ROOT / "rolecrawl").resolve()
    return "rolecrawl" if installed else "./rolecrawl"


def version() -> str:
    """This version: from pyproject.toml in a clone (release-please bumps it there), else the installed one."""
    from . import files

    pyproject = files.ROOT / "pyproject.toml"
    if pyproject.is_file():
        return str(files.read_toml(pyproject)["project"]["version"])
    from importlib.metadata import version as installed

    return installed("rolecrawl")


def usage() -> str:
    width = max(map(len, COMMANDS))
    rows = "\n".join(
        f"  {ui.paint(f'{name:<{width}}', ui.BOLD, ui.CYAN)}  {about}" for name, (_, _, about) in COMMANDS.items()
    )
    me = program()
    return (
        f"{ui.paint('usage:', ui.BOLD)} {me} [--no-color] <command> [options]\n"
        f"       {me} --version\n\n"
        f"{ui.paint('commands:', ui.BOLD)}\n{rows}\n\n"
        + ui.paint(f"{me} <command> --help shows a command's options.", ui.DIM)
    )


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if "--no-color" in args:  # anywhere on the line; as NO_COLOR, so argparse's own help honours it too
        args = [a for a in args if a != "--no-color"]
        os.environ["NO_COLOR"] = "1"
    if not args or args[0] in ("-h", "--help", "help"):
        print(usage())
        return
    if args[0] in ("-V", "--version"):  # name and version on stdout, as the GNU coding standards ask
        print(f"rolecrawl {version()}")
        return
    name, rest = args[0], args[1:]
    if name not in COMMANDS:
        ui.error(f"There's no command {name!r}.")
        print(f"\n{usage()}", file=sys.stderr)
        sys.exit(2)
    module, function, _ = COMMANDS[name]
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
    except Exception:  # a bug: a short message for the person, the whole traceback for whoever fixes it
        if os.environ.get("ROLECRAWL_DEBUG"):
            raise
        report = crash_report(name)
        ui.error(
            f"Something went wrong in {program()} {name}, and it stopped. That's a bug, not something you did. "
            f"The details are in {ui.short(report)}: please report it, with that file, at {ISSUES}"
        )
        raise SystemExit(1) from None


ISSUES = "https://github.com/sgarciagallego/rolecrawl/issues"


def crash_report(command: str) -> Path:
    """Write the traceback of the exception being handled to the logs folder, and return the file."""
    import traceback
    from datetime import datetime

    from . import files
    from .common import LOGS

    files.make_dir(LOGS)
    report = LOGS / f"crash-{datetime.now():%Y-%m-%d-%H%M%S}.log"
    report.write_text(f"{program()} {command}, version {version()}\n\n{traceback.format_exc()}")
    return report


def run(name: str, module: str, function: str, rest: list[str]) -> None:
    """Start one command, unless older data still needs moving first."""
    from . import files, relocate, restructure  # here, not at the top, so ./rolecrawl --help never reads the settings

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
    if name not in ("init", "migrate") and restructure.pending_now():
        # A run now would write new roles beside older ones the tracker no longer reads.
        sys.exit(
            "Your role notes use an older layout, from before each role had Company and Application notes.\n"
            f"Run {program()} init to convert them (it backs them up and asks first). Nothing was changed."
        )
    # Worked out once, before sys.argv changes: program() reads how this was started from sys.argv[0].
    os.environ["ROLECRAWL_PROGRAM"] = program()
    shown = f"{program()} {name}"
    sys.argv = [shown, *rest]
    os.environ["ROLECRAWL_PROG"] = shown  # so each command's --help and usage show how it was started
    getattr(importlib.import_module(f"{__package__}.{module}"), function)()
