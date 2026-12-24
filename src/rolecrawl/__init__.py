"""rolecrawl: finds roles that fit your skills and tracks them in Obsidian.

Run it with ./rolecrawl (see cli.py), python3 -m rolecrawl, or rolecrawl after pip install -e .

This file runs before any other of the package, so it is where a Python that is too old is named. Such a Python has
to be able to read it: it keeps to what 3.6 knows, and so do the launcher and __main__.py.
"""

# ruff: noqa: I002 - Python 3.6 stops at "from __future__ import annotations"

import sys


def old_python(version: str, program: str, typed: "list[str]") -> str:
    """What to say on a Python that is too old: which one it is, and the shortest way to a later one."""
    import shlex
    import shutil

    said = f"rolecrawl needs Python 3.12 or later, and this is Python {version} at {program}.\n"
    for later in (f"python3.{minor}" for minor in range(29, 11, -1)):
        if shutil.which(later):
            command = ["-m", "rolecrawl", *typed[1:]] if typed[:1] == ["-m"] else typed
            words = " ".join(shlex.quote(word) for word in [later, *command])
            return said + f"This computer has a later one too. Run it with that:\n  {words}"
    return said + (
        "The simplest way to a later one is uv, which brings its own Python and leaves yours as it is.\n"
        "Install uv (https://docs.astral.sh/uv/getting-started/installation/), then run:\n"
        "  uv tool install rolecrawl\n"
        "After that, type rolecrawl from any folder."
    )


if sys.version_info < (3, 12):  # noqa: UP036 - an older Python does run this line, from a clone
    sys.exit(old_python(sys.version.split()[0], sys.executable, sys.argv))
