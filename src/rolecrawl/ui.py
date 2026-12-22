"""What the commands print in a terminal: headings, status lines, prompts and colour.

It follows the Command Line Interface Guidelines (https://clig.dev/#output) and the NO_COLOR
and FORCE_COLOR conventions (https://no-color.org/, https://force-color.org/):

- Styling only in a terminal: piped or redirected output, and TERM=dumb, get plain text.
- NO_COLOR (any non-empty value) or --no-color turns colour off but keeps bold and dim, as
  NO_COLOR asks; FORCE_COLOR turns styling on where there's no terminal. NO_COLOR wins over
  FORCE_COLOR, as in Python itself.
- Every status has its own symbol (✓, ✗, !), so nothing depends on seeing the colour, and a
  terminal that can't show the symbols gets words instead.
- Prose wraps at word boundaries to the terminal's width, up to 88 columns.

This module imports nothing else from the package, so any module can use it.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import textwrap
from pathlib import Path
from typing import TextIO

try:  # arrow keys and history in prompts; absent on Windows, where input() still works
    import readline
except ImportError:
    readline = None  # type: ignore[assignment]

WIDTH = 88  # the longest line prose is wrapped to, however wide the terminal
BOLD, DIM, RED, GREEN, YELLOW, CYAN = "1", "2", "31", "32", "33", "36"
COLOURS = {RED, GREEN, YELLOW, CYAN}
# Windows: whether the console behind stdout (1) or stderr (2) took escape codes, asked once each
_CONSOLES: dict[int, bool] = {}


def styled(stream: TextIO | None = None) -> bool:
    """Whether to style text written to `stream` (stdout by default) at all."""
    s = stream or sys.stdout
    console = hasattr(s, "isatty") and s.isatty() and (sys.platform != "win32" or _console_takes_codes(s))
    if os.environ.get("FORCE_COLOR") and not os.environ.get("NO_COLOR"):
        return True
    if os.environ.get("TERM") == "dumb":
        return False
    return console


def _console_takes_codes(stream: TextIO) -> bool:
    """On Windows, whether the console behind `stream` shows escape codes, turning them on first.

    As CPython's own REPL does: ENABLE_VIRTUAL_TERMINAL_PROCESSING through SetConsoleMode, after
    GetConsoleMode. A stream with no file behind it is not a console, so it is styled as before.
    """
    try:
        fd = stream.fileno()
    except (AttributeError, OSError, ValueError):
        return True
    if fd not in _CONSOLES:
        _CONSOLES[fd] = fd in (1, 2) and _virtual_terminal(-11 if fd == 1 else -12)
    return _CONSOLES[fd]


def _virtual_terminal(std_handle: int) -> bool:
    """Turn on escape codes for the standard handle (-11 stdout, -12 stderr); False if Windows refuses."""
    try:
        import ctypes

        # getattr: windll exists only on Windows, so mypy on Linux would flag ctypes.windll
        kernel32 = getattr(ctypes, "windll").kernel32  # noqa: B009
        handle = kernel32.GetStdHandle(std_handle)
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        on = 0x0004  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
        return bool(mode.value & on or kernel32.SetConsoleMode(handle, mode.value | on))
    except Exception:  # noqa: BLE001, any failure means plain text: colour must never stop a command
        return False


def coloured(stream: TextIO | None = None) -> bool:
    """Whether colour is wanted as well: styled, and no NO_COLOR."""
    return styled(stream) and not os.environ.get("NO_COLOR")


def paint(text: str, *codes: str, stream: TextIO | None = None, prompt: bool = False) -> str:
    """`text` in the given styles, or plain when styling is off for `stream`.

    In a prompt, the escape codes are marked as zero-width for readline, so line editing
    still knows where the cursor is. Without readline, as on Windows, they are left unmarked.
    """
    if not styled(stream):
        return text
    keep = [c for c in codes if c not in COLOURS or coloured(stream)]
    if not keep:
        return text
    start, end = f"\033[{';'.join(keep)}m", "\033[0m"
    if prompt and readline is not None:  # only readline reads the markers; elsewhere they print
        start, end = f"\001{start}\002", f"\001{end}\002"
    return f"{start}{text}{end}"


def symbol(fancy: str, plain: str, stream: TextIO | None = None) -> str:
    """`fancy` if the stream's encoding can show it, otherwise `plain`."""
    try:
        fancy.encode((stream or sys.stdout).encoding or "ascii")
    except (UnicodeEncodeError, LookupError):
        return plain
    return fancy


def width() -> int:
    return min(shutil.get_terminal_size((WIDTH, 24)).columns, WIDTH)


def short(path: Path | str) -> str:
    """A path with your home folder as ~, as you'd type it."""
    home = str(Path.home())
    p = str(path)
    return "~" + p[len(home) :] if p == home or p.startswith(home + os.sep) else p


def path(p: Path | str) -> str:
    """A path to show: shortened, and in colour."""
    return paint(short(p), CYAN)


def command(text: str) -> str:
    """A command to type, in bold."""
    return paint(text, BOLD)


def say(text: str = "", indent: str = "") -> None:
    """A paragraph, wrapped to the terminal. Leave `text` empty for a blank line."""
    if not text:
        print()
        return
    print(textwrap.fill(text, width(), initial_indent=indent, subsequent_indent=indent, break_on_hyphens=False))


def heading(text: str) -> None:
    """A section heading, after a blank line."""
    print()
    print(paint(text, BOLD))


def _status(mark: str, colour: str, text: str, detail: str = "", stream: TextIO | None = None) -> None:
    line = f"  {paint(mark, colour, BOLD, stream=stream)} {text}"
    if detail:
        line += paint(f"  {detail}", DIM, stream=stream)
    print(line, file=stream)


def ok(text: str, detail: str = "") -> None:
    """Something that's fine, or a change made: ✓ text."""
    _status(symbol("✓", "ok"), GREEN, text, detail)


def fail(text: str, fix: str = "") -> None:
    """Something that needs fixing, and how: ✗ text  fix."""
    _status(symbol("✗", "x"), RED, text, fix)


def warn(text: str, detail: str = "", stream: TextIO | None = None) -> None:
    """Something worth a look that doesn't stop anything: ! text. On stdout unless `stream` says otherwise."""
    _status("!", YELLOW, text, detail, stream)


def item(text: str) -> None:
    """A bullet in a list, indented and wrapped."""
    mark = symbol("•", "-")
    print(textwrap.fill(text, width(), initial_indent=f"  {mark} ", subsequent_indent="    "))


def pairs(rows: list[tuple[str, str]]) -> None:
    """Names and values in two aligned columns, the names dimmed and each value cut to one line."""
    if not rows:
        return
    pad = max(len(name) for name, _ in rows)
    room = max(width() - pad - 4, 20)
    for name, value in rows:
        one_line = " ".join(value.split())
        cut = one_line if len(one_line) <= room else one_line[: room - 1].rstrip() + symbol("…", "...")
        print(f"  {paint(name.ljust(pad), DIM)}  {cut}")


def step(number: int, text: str) -> None:
    """A numbered step, wrapped so later lines line up under the text."""
    lead = f"  {number}. "
    print(textwrap.fill(text, width(), initial_indent=lead, subsequent_indent=" " * len(lead)))


def hint(text: str) -> None:
    """A dim aside, such as what to type."""
    print(paint(textwrap.fill(text, width(), initial_indent="  ", subsequent_indent="  "), DIM))


def error(text: str) -> None:
    """A message that stops a command, on stderr: ✗ text, the last thing on screen."""
    mark = paint(symbol("✗", "x", sys.stderr), RED, BOLD, stream=sys.stderr)
    print(f"{mark} {text}", file=sys.stderr)


def _prompt(question: str, extra: str) -> str:
    shown = paint("?", CYAN, BOLD, prompt=True) + " " + paint(question, BOLD, prompt=True)
    if extra:
        shown += " " + paint(extra, DIM, prompt=True)
    return input(shown + " ").strip()


def ask(question: str, default: str = "", note: str = "", hint: str = "") -> str:
    """Ask in the terminal: `hint` (examples, rules) dimmed on the line above, then the question,
    with the default dimmed in brackets, or else `note`, such as "optional"."""
    if hint:  # after a blank line, so the hint reads as part of this question, not the last one
        print()
        print(paint(textwrap.fill(hint, width(), initial_indent="  ", subsequent_indent="  "), DIM))
    return _prompt(question, f"[{default}]" if default else (f"({note})" if note else "")) or default


def confirm(question: str, default: bool = False) -> bool:
    """A yes or no question, shown [Y/n] or [y/N]: the capital is what Enter gives."""
    answer = _prompt(question, "[Y/n]" if default else "[y/N]").lower()
    return default if not answer else answer.startswith("y")


def interactive() -> bool:
    """Whether there's someone at a terminal to answer questions."""
    return sys.stdin.isatty()


def parser(description: str, examples: list[str] | None = None) -> argparse.ArgumentParser:
    """A command's argument parser: named as you typed it (./rolecrawl run), with examples under its options."""
    prog = os.environ.get("ROLECRAWL_PROG") or None
    epilog = "examples:\n" + "\n".join(f"  {e}" for e in examples) if examples else None
    return argparse.ArgumentParser(
        prog=prog, description=description, epilog=epilog, formatter_class=argparse.RawDescriptionHelpFormatter
    )


def no_match(name: str, hits: list[Path], where: Path, kind: str = "role") -> SystemExit:
    """The stop for a name that matches no folder, or more than one: what was looked for, where, and what to do."""
    if not hits:
        return SystemExit(
            f'No {kind} matches "{name}" in {short(where)}. Check the spelling, or use part of a folder name there.'
        )
    names = "\n".join(f"  {d.name}" for d in hits[:10])
    return SystemExit(f'"{name}" matches {len(hits)} {kind}s. Use more of the name, to pick one of:\n{names}')
