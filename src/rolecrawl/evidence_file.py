"""Your evidence file: read whole, or a stop that says what it lacks."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from . import files, names, ui
from .settings_file import Config


def unfilled_evidence(cfg: Config) -> list[str]:
    """The template's [placeholders] still in the evidence file: with these left in, every review judges nothing."""
    evidence = Path(cfg["evidence_file"])
    if not evidence.is_file():
        why = names.Reason(
            f"evidence_file in config.toml names {ui.short(evidence)}, and there's no file there. {files.program()} init creates one to fill in.",
            f"Your evidence file is not where config.toml says. {files.program()} init makes a new one.",
        )
        sys.exit(why)
    template = set(re.findall(r"\[[^\]\n]{4,}\]", files.find("templates/Evidence.md").read_text(encoding="utf-8")))
    yours = files.own_text(evidence)
    return sorted(p for p in template if p in yours)


def stop_for_unfilled_evidence(cfg: Config, then: str = "") -> None:
    """Stop while the evidence file still has three or more of the template's placeholders. `then` ends the alert."""
    if (left := unfilled_evidence(cfg)) and len(left) >= 3:
        why = names.Reason(
            f"{ui.short(Path(cfg['evidence_file']))} still has {len(left)} of the template's placeholders in "
            f"square brackets, such as {min((p for p in left if len(p) >= 10), key=len, default=left[0])}. Every advert is rated against this file, so "
            "replace them with your own facts first. While the file is still the template, "
            f"{files.program()} init --from <your CV> starts it from your CV. Nothing was changed.",
            f"Your evidence file still has {len(left)} placeholders. Replace them with your own facts. {then}".strip(),
        )
        sys.exit(why)


def read_evidence(path: Path) -> str:
    """The text of your evidence file, or a stop that says how to make one."""
    if not path.is_file():
        raise SystemExit(
            f"evidence_file in config.toml names {ui.short(path)}, and there's no file there. {files.program()} init creates one to fill in."
        )
    return files.own_text(path)
