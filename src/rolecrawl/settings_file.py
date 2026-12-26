"""Your settings as this process reads them: config.toml, checked and with its defaults, and what is said about it."""

from __future__ import annotations

import contextlib
import functools
import logging
import os
import sys
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Any

from . import files, saved_files, settings, systems, ui

_log = logging.getLogger(__name__)

LEGACY_CONFIG = saved_files.ROOT / "config.json"  # where settings lived before config.toml
Config = dict[str, Any]


def config_path() -> Path:
    """~/.config/rolecrawl/config.toml, or the file ROLECRAWL_CONFIG names (the tests use tests/config.toml)."""
    return Path(os.environ.get("ROLECRAWL_CONFIG") or files.user_dir() / "config.toml")


_kept: Config | None = None  # the settings that this process works with, whatever config.toml says now
_keeps = False  # whether the first ones that config() reads are kept
LIMITS = ("monthly_budget", "max_calls_per_day")  # someone who lowers one means now, for the work in progress too


def keep_settings(cfg: Config | None) -> None:
    """Have config() answer with these settings, whatever becomes of config.toml meanwhile. None ends it.

    The watcher takes new ones between two pieces of work, and any other command keeps its first (keeps_settings).
    """
    global _kept  # noqa: PLW0603 - one process works with one set of settings
    _kept = cfg


def keeps_settings(command: Callable[[], None]) -> Callable[[], None]:
    """Have a command that takes minutes end with the settings it began with.

    A change half way is for the next one, and a slip in it, or a file that is half saved, loses no work that was paid.
    """

    @functools.wraps(command)
    def on_one_set() -> None:
        global _keeps  # noqa: PLW0603 - as in keep_settings
        _keeps = True
        try:
            command()
        finally:
            _keeps = False
            keep_settings(None)

    return on_one_set


def config() -> Config:
    """Your settings, as read_config gives them, or those that were kept, with the LIMITS that the file has now."""
    if (kept := _kept) is None:
        cfg = read_config()
        if _keeps:
            keep_settings(cfg)
        return cfg
    cfg = dict(kept)
    with suppress(OSError, ValueError, SystemExit):  # half saved, or with a mistake: the limits from before
        now = read_config()
        cfg |= {name: now[name] for name in LIMITS}
    return cfg


def read_config(ref: dict[str, Any] | None = None) -> Config:
    """Load config.toml, check every setting, and add defaults and the absolute paths the stages use.

    `ref` is places.toml as it is to be used, where that is not as it was loaded.

    A mistake stops the run with a list of what to fix (see settings.py), rather than
    letting a typo switch a rule off without anyone noticing.
    """
    path = config_path()
    if not path.exists():
        if LEGACY_CONFIG.exists():
            raise SystemExit(
                f"Your settings are still in {ui.short(LEGACY_CONFIG)}: run {files.program()} init to move them to "
                f"{ui.short(path)}"
            )
        raise SystemExit(
            f"There are no settings at {ui.short(path)}. Run {files.program()} init to make them. If you had settings "
            "before, put your backup of them there instead: your roles and history are kept."
        )
    loaded = settings.load(files.read_toml(path), ui.short(path), ref)
    say_overlaps(loaded)
    say_corrections(loaded)
    say_one_day(loaded)
    return loaded


_said_overlaps: set[settings.Overlap] = set()


def say_overlaps(cfg: Config) -> None:
    """Say, once in each process, which entries still leave out employment you accept.

    At a terminal it quotes the entry. A log gets the setting's name alone, as a mistake in the settings does.
    """
    new = [o for o in settings.overlaps(cfg) if o not in _said_overlaps]
    _said_overlaps.update(new)
    if new and not ui.watched(sys.stderr):
        _log.warning(
            "%s and employment_types disagree about the employment you accept. Run %s init to see how.",
            " and ".join(sorted({o.setting for o in new})),
            files.program(),
        )
        return
    for o in new:
        ui.warn(overlap_text(o), overlap_hint(o))


_said_corrections: set[str] = set()


def say_corrections(cfg: Config) -> None:
    """Say, once in each process, what to correct in the settings that stops nothing."""
    shown = ui.watched(sys.stderr)
    for text in settings.corrections(cfg, quote=shown):
        if text not in _said_corrections:
            _said_corrections.add(text)
            if shown:
                ui.warn(text)
            else:
                _log.warning("%s", text)


def say_one_day(cfg: Config, chosen: bool = False) -> None:
    """Say, once ever and only at a terminal, that runs start on a single day a week. The setting is never changed.

    Setup used to save "Monday to Friday" as ["Mon"], which reads the same as a choice of Mondays. `chosen`: setup has
    just asked, so there is nothing to say then or later.
    """
    days = cfg.get("run_days")
    if not (isinstance(days, list) and len(days) == 1 and days[0] in settings.DAYS):
        return
    if not (chosen or ui.watched(sys.stderr)):
        return

    # Where it cannot be noted that this was said, it is not said
    with contextlib.suppress(OSError, ValueError, saved_files.StateBusyError):
        if saved_files.load_state("notices.json", {}).get("one_run_day"):
            return
        saved_files.update_state("notices.json", lambda said: said | {"one_run_day": True}, {})
        if not chosen:
            restart = "docker compose restart rolecrawl" if systems.in_image() else f"{files.program()} schedule"
            ui.warn(
                f"Runs start on {days[0]} only",
                'if you chose that, there is nothing to do, and this is said once. Setup used to read "Monday to Friday" '
                'as its first day alone: if that was your answer, set run_days = "weekdays" in config.toml, then run '
                + restart,
            )


def overlap_text(o: settings.Overlap) -> str:
    says = f'{o.setting} has "{o.entry}"'
    if o.how == "unset":
        return f"{says}, but employment_types is not set, so {o.kind} work is still left out"
    if o.how == "unlisted":
        return f"{says}, but employment_types leaves {o.kind} work out"
    return f"{says}, so {o.kind} work is still left out, though employment_types accepts it"


def overlap_hint(o: settings.Overlap) -> str:
    """What to do about it: init is named only when it will ask."""
    return {
        "remove": f"take it out of config.toml, or run {files.program()} init, which offers to",
        "edit": f"change it in config.toml: it is in {o.setting}, and may say more than that",
        "unlisted": f"add {o.kind} to employment_types in config.toml, or change those words",
        "unset": f"run {files.program()} init, which asks for it",
    }[o.how]
