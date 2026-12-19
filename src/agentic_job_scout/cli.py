"""The command line: ./scout <command> [options], one entry point for every command.

Each command is a module's main(), run with the rest of the arguments, so
`./scout run --limit 10` is the run module with `--limit 10`.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

# command: (module, function, what it does)
COMMANDS: dict[str, tuple[str, str, str]] = {
    "init": ("init", "main", "set up, or check an existing setup and move an older config.json to config.toml"),
    "run": ("run", "main", "a full run now: discovery first if it's due, then collect, review and publish"),
    "schedule": ("schedule", "main", "run on a schedule from run_days and run_times (--show, --off)"),
    "discover": ("discover", "cli", "look for new companies to read (--dry-run to preview)"),
    "collect": ("collect", "main", "download today's listings and count them, nothing else"),
    "research": ("research", "main", 'deep company research before drafting: ./scout research "Acme"'),
    "check": ("check_docs", "main", 'check an application\'s CV and cover letter: ./scout check "Acme"'),
    "claims": ("verify_claims", "main", 'only the claim check: ./scout claims "Acme"'),
    "calibrate": ("calibrate", "main", "how Claude's ratings compare with your decisions"),
    "tracker": ("tracker", "main", "rewrite the Obsidian tracker views, CSS snippet and property types"),
    "migrate": ("migrate", "main", "move one-file role notes into folders (--apply to do it)"),
}


def program() -> str:
    """How the user started this: job-scout when installed with pip, ./scout from a clone."""
    return "job-scout" if Path(sys.argv[0]).name == "job-scout" else "./scout"


def usage() -> str:
    width = max(map(len, COMMANDS))
    rows = "\n".join(f"  {name:<{width}}  {about}" for name, (_, _, about) in COMMANDS.items())
    me = program()
    return f"usage: {me} <command> [options]\n\ncommands:\n{rows}\n\n{me} <command> --help shows a command's options."


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] in ("-h", "--help", "help"):
        print(usage())
        return
    name, rest = args[0], args[1:]
    if name not in COMMANDS:
        sys.exit(f"./scout: no command {name!r}.\n\n{usage()}")
    module, function, _ = COMMANDS[name]
    from . import relocate  # here, not at the top, so ./scout --help never reads the settings

    if name != "init" and relocate.pending():
        # A run now would start from empty folders: every advert reviewed again, your boards forgotten.
        sys.exit(
            f"Your data is still in the project's {relocate.OLD_STATE.name}/ and {relocate.OLD_RUNS.name}/ folders, "
            "from an older version.\nRun ./scout init to move it (it shows where first). Nothing was changed."
        )
    sys.argv = [f"{program()} {name}", *rest]  # so each command's --help and usage show how it was started
    getattr(importlib.import_module(f"{__package__}.{module}"), function)()
