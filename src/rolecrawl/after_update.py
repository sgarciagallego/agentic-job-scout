"""What only init can do after an update: what is in the way, and what to run."""

from __future__ import annotations

import contextlib

from . import files, relocate, rename, restructure
from .settings_file import Config


# Each step gives what is in the way, and what to run. A command stops for it.
def to_move() -> tuple[str, str] | None:
    """Settings or data in the folders of an older version. A run now would start from empty ones: every advert
    reviewed again, your boards forgotten."""
    if not relocate.pending():
        return None
    where = (
        f"folders named {files.OLD_APP}"
        if relocate.renamed()
        else f"project's {relocate.OLD_STATE.name}/ and {relocate.OLD_RUNS.name}/ folders"
    )
    return (
        f"Your settings or data are still in the {where}, from an older version.",
        f"Run {files.program()} init to move them (it shows where first).",
    )


def to_convert(cfg: Config | None = None) -> tuple[str, str] | None:
    """Role notes in an older layout. A run now would write new roles beside ones that the tracker no longer reads."""
    if not (restructure.pending(cfg, skip_cloud=True) if cfg else restructure.pending_now()):
        return None
    return (
        "Your role notes use an older layout, from before each role had Company and Application notes.",
        f"Run {files.program()} init to convert them (it backs them up and asks first).",
    )


def to_rename(cfg: Config | None = None) -> tuple[str, str] | None:
    """A vault not moved to 5.0.0 yet: its board and its cards still use a name this version has no column for."""
    pending = rename.pending_step(cfg, skip_cloud=True) if cfg else rename.pending_now()
    return ("Your vault still uses a status this version renamed.", rename.message()) if pending else None


def init_step(cfg: Config) -> tuple[str, str] | None:
    """The step that init has left in your vault, for a command that names it and goes on.

    Looked for as the watcher does: a note only in the cloud is left there, and what cannot be read is passed over.
    """
    for step in (to_convert, to_rename):
        with contextlib.suppress(OSError, ValueError, files.InCloud):
            if said := step(cfg):
                return said
    return None
