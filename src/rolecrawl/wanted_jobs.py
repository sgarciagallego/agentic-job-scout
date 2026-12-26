"""What your settings ask the job boards for: search words, the titles you want and your country."""

from __future__ import annotations

import re
import threading
from typing import Any

from . import places
from .settings import matcher, title_matcher
from .settings_file import Config, config

# Read from the settings when first needed, not on import, so --help works whatever config.toml holds.
_cfg: Config
home: dict[str, Any]  # your country, as data/places.toml describes it
_inc: re.Pattern[str]
_exc: re.Pattern[str]
_core: re.Pattern[str]
_core_exc: re.Pattern[str]
# What job feeds and search sites are asked for (config "search_terms").
QUERIES: list[str]
SETTINGS_NAMES = ("_cfg", "home", "_inc", "_exc", "_core", "_core_exc", "QUERIES")
_LOADING, _LOADED = threading.Lock(), threading.Event()


def load() -> None:
    """Read the settings this module needs, the first time any of them is needed."""
    global _cfg, home, _inc, _exc, _core, _core_exc, QUERIES  # noqa: PLW0603 - set once, here, not on import
    with _LOADING:  # board readers run in threads: one reads the settings, the others wait
        if _LOADED.is_set():
            return
        _cfg = config()
        home = places.country(_cfg)
        _inc, _exc = title_matcher(_cfg["job_titles"]), matcher(_cfg["title_exclude"])
        _core, _core_exc = matcher(_cfg["core_titles"]), matcher(_cfg["core_title_exclude"])
        QUERIES = list(_cfg["search_terms"])
        _LOADED.set()


def forget_settings() -> None:
    """Read these settings again at their next use. The watcher asks for it once your settings have changed."""
    with _LOADING:
        _LOADED.clear()
        for name in SETTINGS_NAMES:
            globals().pop(name, None)


def __getattr__(name: str) -> Any:
    """A setting read by name from outside, such as wanted_jobs.QUERIES, read from config.toml on first use."""
    if name in SETTINGS_NAMES:
        load()
        if name in globals():  # unittest.mock deletes a patched name, then asks for it, on its way out
            return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def title_ok(title: str) -> bool:
    """Whether a title could pass the gate; used to skip per-job detail calls for the rest."""
    load()
    return bool(_inc.search(title)) and not (_core_exc if _core.search(title) else _exc).search(title)
