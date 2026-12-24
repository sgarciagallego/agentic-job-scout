"""Write every tracked role as a CSV file, for a spreadsheet: a copy of the vault, never read back.

  ./rolecrawl export                             the CSV on stdout
  ./rolecrawl export --output ~/Documents/roles.csv    the CSV in a file, with a byte order mark for Excel

With tracker_csv_file set, run.py rewrites that file the same way after each run. The vault is the record and
is only read here (decision 0014). The columns are COLUMNS,
then EXTRA. Every value is hostile text from an advert or
from Claude, so safe_cell keeps a spreadsheet from running it as a formula (OWASP, CSV injection).
"""

from __future__ import annotations

import codecs
import csv
import errno
import io
import os
import re
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from . import files, names, roles, ui
from .common import Config, config
from .publish import Role, tracked_roles

# The columns read from each role's properties: every one in publish.PROPERTIES, and those only older notes have, which
# may hold what you typed (decision 0039). A new one goes last, so a script that reads by position keeps its columns.
# why_not is the earlier name of dealbreaker, and its column holds the same text, for a script that reads it.
COLUMNS = (
    "company", "role", "advert", "source", "location", "employment",
    "pay_min", "pay_max", "pay_basis", "pay_advertised",
    "skills", "values", "confidence", "years_asked", "needs_check", "research",
    "status", "listing", "found", "posted", "closes", "applied", "advert_changed",
    "follow_up", "contact", "referral", "why_not", "tags",
    "motivation", "dealbreaker",
)  # fmt: skip
WHY_AGAINST = (names.DEALBREAKER.key, names.WHY_NOT)
# The columns after the role properties: whether the role is in Archive/, and its folder's name.
EXTRA = ("archived", "folder")
# What a cell must not start with, by OWASP's list: a spreadsheet reads these as a formula, or after a tab or line break.
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r", "\n", "\uff1d", "\uff0b", "\uff0d", "\uff20")
PLAIN_NUMBER = re.compile(r"-?\d+(\.\d+)?", re.ASCII)
EXAMPLE = "~/Documents/roles.csv"


def safe_cell(text: str) -> str:
    """`text` with a ' in front when a spreadsheet would read it as a formula; a plain number as it is."""
    if text.startswith(FORMULA_STARTS) and not PLAIN_NUMBER.fullmatch(text):
        return "'" + text
    return text


class Format(Protocol):
    """A file format every role can be written in: its file name's suffix, and the bytes of a whole file."""

    suffix: str

    def render(self, roles: Sequence[Role], to_file: bool) -> bytes:
        """The whole file for `roles`; `to_file` is false when it goes to stdout instead."""
        ...


class Csv:
    """RFC 4180, by Python's excel dialect: commas, minimal quoting, CRLF after every record, UTF-8."""

    suffix = ".csv"

    def render(self, roles: Sequence[Role], to_file: bool) -> bytes:
        """A header, then a row per role. A file starts with the UTF-8 byte order mark, so Excel reads it as UTF-8.

        Built whole in memory and written as bytes, so it is the same on every system: text mode on Windows would
        turn each CRLF into CR CR LF. Only what needs quotes gets them, or LibreOffice may take a number for text.
        """
        out = io.StringIO(newline="")
        writer = csv.writer(out)
        writer.writerow([*COLUMNS, *EXTRA])
        for r in roles:
            cells = [r.dealbreaker if k in WHY_AGAINST else r.value(k) for k in COLUMNS]
            cells += ["true" if r.archived else "false", r.name]
            writer.writerow([safe_cell(c) for c in cells])
        # A lone surrogate (a "\ud800" escape typed in a note, a folder name that is not UTF-8) becomes "?".
        data = out.getvalue().encode("utf-8", errors="replace")
        return codecs.BOM_UTF8 + data if to_file else data


# The annotation is what makes mypy check each entry against Format.
FORMATS: dict[str, Format] = {"csv": Csv()}


class ExportError(Exception):
    """An export that was refused or failed, with a message saying what to do."""


@dataclass(frozen=True)
class Written:
    """What an export did: the file (None for stdout), how many roles, whether it changed, the folders left out."""

    path: Path | None
    roles: int
    changed: bool
    skipped: list[str] = field(default_factory=list)


def own_folder(path: Path) -> bool:
    """Whether `path` is inside rolecrawl's own folder: the package's, or in a clone the clone's."""
    p = path.expanduser().resolve()

    def inside(root: Path) -> bool:
        root = root.resolve()
        return p == root or root in p.parents

    return inside(files.SHIPPED) or ((files.ROOT / "rolecrawl").is_file() and inside(files.ROOT))


def target_of(output: Path) -> Path:
    """The file an export may replace, resolved, or an ExportError saying why it may not."""
    try:  # a symbolic link loop (RuntimeError before Python 3.13), ~nobody, a null byte (ValueError)
        path = output.expanduser().resolve()
    except (OSError, RuntimeError, ValueError) as e:
        raise ExportError(f"{ui.short(output)} could not be written: {e}.") from e
    shown = ui.short(path)
    if output.suffix.lower() != ".csv" or path.suffix.lower() != ".csv":
        raise ExportError(f"{shown} is not a .csv file name. Give a name that ends in .csv, such as {EXAMPLE}.")
    if own_folder(path):
        raise ExportError(
            f"{shown} is inside rolecrawl's own folder, which holds only its code. "
            f"Give a path outside it, such as {EXAMPLE}."
        )
    if path.is_dir():
        raise ExportError(f"{shown} is a folder. Give a file name that ends in .csv.")
    if not path.parent.is_dir():
        raise ExportError(
            f"The folder {ui.short(path.parent)} does not exist. Create it, or give a path in a folder that does."
        )
    return path


def write(path: Path, data: bytes) -> bool:
    """Replace `path` with `data` through a temporary file beside it, readable only by you. False when unchanged.

    An unchanged file is left alone, so a sync tool has no new revision to send.
    """
    shown = ui.short(path)
    try:
        if path.is_file() and path.read_bytes() == data:
            if os.name == "posix":
                path.chmod(0o600)  # a copy made readable by others is closed again
            return False
        fd, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
        tmp = Path(name)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
            try:
                files.replace(tmp, path)
            except PermissionError as e:
                if files.held_here():
                    raise ExportError(
                        f"{shown} is open in another program, such as a spreadsheet. "
                        f"Close it and run {files.program()} export again."
                    ) from e
                raise
        finally:
            tmp.unlink(missing_ok=True)
    except OSError as e:
        raise ExportError(f"{shown} could not be written: {e.strerror or e}.") from e
    return True


def export(cfg: Config, output: Path | None) -> Written:
    """Write every tracked role, archived ones included, to `output`, or to stdout when it is None. Prints nothing.

    A note that cannot be read is left out and named in `skipped`. Raises ExportError when it is refused.
    """
    target = target_of(output) if output is not None else None
    if not cfg["roles_dir"].is_dir():
        raise ExportError(
            f"No roles folder at {ui.short(cfg['roles_dir'])}. Check vault and tracker_folder in config.toml."
        )
    skipped: list[str] = []
    found = list(tracked_roles(cfg, on_error=lambda p, _e: skipped.append(p.parent.name)))
    data = FORMATS["csv"].render(found, to_file=target is not None)
    if target is None:
        sys.stdout.flush()
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
        return Written(None, len(found), True, skipped)
    return Written(target, len(found), write(target, data), skipped)


def main() -> None:
    parser = ui.parser(
        "Write every role in the tracker as a CSV file, for a spreadsheet. The vault is never changed.",
        [f"{files.program()} export --output {EXAMPLE}", f"{files.program()} export | head"],
    )
    parser.add_argument(
        "--output",
        metavar="FILE",
        help="write the CSV to FILE, a name that ends in .csv, instead of stdout; - is stdout",
    )
    args = parser.parse_args()
    output = None if args.output in (None, "-") else Path(args.output)
    try:
        cfg = config()
        roles.stop_without_vault(cfg, preview=True)  # or a board that cannot be read is written out as an empty file
        done = export(cfg, output)
    except ExportError as e:
        sys.exit(str(e))
    except OSError as e:
        # stdout closed early, as by head: stop quietly (Python's note on SIGPIPE). Windows says EINVAL for it.
        if not (isinstance(e, BrokenPipeError) or (sys.platform == "win32" and e.errno == errno.EINVAL)):
            raise
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        sys.exit(1)
    for folder in done.skipped:
        ui.warn(f"Left out {folder}: its Index note could not be read")
    if done.path is None:
        return
    ui.out(str(done.path))  # with --output, the file's path is the result (decision 0003, decision 0014)
    if done.changed:
        ui.ok(f"Wrote {done.roles} role{'s' if done.roles != 1 else ''} to {ui.short(done.path)}")
    else:
        ui.ok(f"{ui.short(done.path)} is already up to date")


if __name__ == "__main__":
    main()
