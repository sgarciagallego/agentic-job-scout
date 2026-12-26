"""What the commands print in a terminal: headings, status lines, prompts and colour.

It follows the Command Line Interface Guidelines (https://clig.dev/#output) and the NO_COLOR
and FORCE_COLOR conventions (https://no-color.org/, https://force-color.org/):

- Messages go to stderr: status lines, headings, hints, questions and errors. A command's result
  (a report, a list, a path) goes to stdout, written inside `with result():` or with out(), so
  it can be piped on its own.
- Styling only in a terminal, judged for each stream: piped or redirected output, and TERM=dumb,
  get plain text.
- NO_COLOR or ROLECRAWL_NO_COLOR (any non-empty value), or --no-color, turns colour off but keeps
  bold and dim, as NO_COLOR asks; FORCE_COLOR turns styling on where there's no terminal. NO_COLOR
  wins over FORCE_COLOR, as in Python itself.
- -q or --quiet (ROLECRAWL_QUIET) hides messages that only say how things are going; warnings,
  errors and results still show.
- Every status has its own symbol (✓, ✗, !), so nothing depends on seeing the colour, and a
  terminal that can't show the symbols gets words instead.
- Prose wraps at word boundaries to the terminal's width, up to 88 columns. A link, a path from short(), an
  option's name and a command in a shape _COMMAND knows stay in one piece, on a longer line where they have to.

This module imports only names.py from the package, so any module can use it.
"""

from __future__ import annotations

import argparse
import contextlib
import difflib
import errno
import getpass
import io
import itertools
import os
import re
import stat
import sys
import textwrap
import warnings
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any, NoReturn, TextIO

try:  # arrow keys and history in prompts; absent on Windows, where input() still works
    import readline
except ImportError:
    readline = None  # type: ignore[assignment]

from . import names

WIDTH = 88  # the longest line prose is wrapped to, however wide the terminal
BOLD, DIM, RED, GREEN, YELLOW, CYAN = "1", "2", "31", "32", "33", "36"
COLOURS = {RED, GREEN, YELLOW, CYAN}
DOCS = "https://github.com/sgarciagallego/rolecrawl/blob/main/docs/commands.md"
ISSUES = "https://github.com/sgarciagallego/rolecrawl/issues"
PAGES = "https://github.com/sgarciagallego/rolecrawl/blob/main/docs/"
MORE = f"docs: {DOCS}\nfix a problem: {PAGES}troubleshooting.md\nreport a problem: {ISSUES}"  # every --help ends so


GLOBAL_FLAGS = ["--no-color", "--no-input", "--quiet"]  # cli.py takes these from any command line
_results = False  # True inside `with result():`, where lines are the command's result, for stdout
# Windows: whether the console behind stdout (1) or stderr (2) took escape codes, asked once each
_CONSOLES: dict[int, bool] = {}
# The paths short() has given that hold a space: fill() cannot tell where one ends from the text around it.
_SPACED: set[str] = set()
_OPTION = r"--?[A-Za-z][\w-]*(?:[= ]\d+)?"
_ARGUMENTS = rf"""(?: (?:{_OPTION}|"[^"]*"|'[^']*'|<[^>]*>|https?://\S+))*"""
# What to type, as messages write it: a command of rolecrawl's, Docker's or pip's, or any word with the options after it.
_COMMAND = re.compile(
    rf"(?:python |docker compose run --rm )?\S*\brolecrawl (?:[a-z]+|--help){_ARGUMENTS}|docker compose [a-z]+{_ARGUMENTS}"
    rf"|(?:& )?\"[^\"]*\" -m pip install{_ARGUMENTS} [a-z]+|\S+(?: {_OPTION})+"
)
_HELD = "\0"  # stands for a space no line may end at, while text is wrapped
_CODES = re.compile(r"\033\[[0-9;]*m")
_SPACES = re.compile(r"[ \t]+")


class ReaderGoneError(BrokenPipeError):
    """The program that reads the output closed it early, as `head` does, or a pager that you quit. It is no bug."""


@contextlib.contextmanager
def writing() -> Iterator[None]:
    """For a write to stdout or stderr, and for nothing else: ReaderGoneError when nobody reads it any more."""
    try:
        yield
    except OSError as e:
        # Windows can say EINVAL for it, as for many real faults: a network drive that goes away under a file, too
        if isinstance(e, BrokenPipeError) or (sys.platform == "win32" and e.errno == errno.EINVAL and _to_a_pipe()):
            raise ReaderGoneError(*e.args) from e
        raise


def _to_a_pipe() -> bool:
    """Whether stdout or stderr goes to another program."""
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(OSError, ValueError):  # a stream with no file, as in a test
            if stat.S_ISFIFO(os.fstat(stream.fileno()).st_mode):
                return True
    return False


def let_go() -> None:
    """Have what is left to write go nowhere where nobody reads it any more, so that Python ends with no traceback.

    The note on SIGPIPE in Python's `signal` module says to do this. Any other fault, such as a full disk, Python says.
    """
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(OSError):
            try:
                with writing():
                    stream.flush()
            except ReaderGoneError:
                with Path(os.devnull).open("wb") as nowhere:
                    os.dup2(nowhere.fileno(), stream.fileno())


def target() -> TextIO:
    """Where the next line goes: stdout inside `with result():`, stderr for every message."""
    return sys.stdout if _results else sys.stderr


@contextlib.contextmanager
def result() -> Iterator[None]:
    """Write what's printed in this block to stdout, as the command's result, instead of to stderr."""
    global _results  # noqa: PLW0603 - one switch for the whole module, as print's file= would be for one call
    with writing():
        sys.stderr.flush()  # so messages already written stay above the result on a shared screen or log
    before, _results = _results, True
    try:
        yield
    finally:
        _results = before
        with writing():
            sys.stdout.flush()


def quiet() -> bool:
    """Whether -q or --quiet asked for no messages beyond warnings, errors and results."""
    return bool(os.environ.get("ROLECRAWL_QUIET"))


def _emit(text: str = "", essential: bool = False) -> None:
    """One line, or several, to stdout or stderr as target() says; a message that isn't essential is
    dropped under --quiet."""
    if not _results and not essential and quiet():
        return
    with writing():
        print(text, file=target())


def out(text: str = "") -> None:
    """One plain line of the command's result, on stdout: a path, a row, a line to copy.

    Flushed at once, so a program reading a pipe gets each line as it is written.
    """
    with writing():
        print(text, file=sys.stdout, flush=True)


def no_colour() -> bool:
    return bool(os.environ.get("NO_COLOR") or os.environ.get("ROLECRAWL_NO_COLOR"))


def styled(stream: TextIO | None = None) -> bool:
    """Whether to style text written to `stream` (the one the next line goes to, by default) at all."""
    s = stream or target()
    console = hasattr(s, "isatty") and s.isatty() and (sys.platform != "win32" or _console_takes_codes(s))
    if os.environ.get("FORCE_COLOR") and not no_colour():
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
    return styled(stream) and not no_colour()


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
        fancy.encode((stream or target()).encoding or "ascii")
    except (UnicodeEncodeError, LookupError):
        return plain
    return fancy


def width() -> int:
    """How wide to wrap: the terminal the next line goes to, up to WIDTH, or WIDTH when it isn't one."""
    try:
        columns = os.get_terminal_size(target().fileno()).columns
    except (OSError, ValueError, AttributeError, io.UnsupportedOperation):
        columns = 0
    if columns <= 0:
        # Not a terminal, or one that does not know its size, such as some serial lines and containers: COLUMNS if
        # set, else WIDTH. Never stdout's terminal, which shutil would measure.
        try:
            columns = int(os.environ.get("COLUMNS", WIDTH))
        except ValueError:
            columns = WIDTH
    return min(columns, WIDTH) if columns > 0 else WIDTH


def fill(text: str, first: str = "", rest: str = "") -> str:
    """`text` wrapped to width(), its first line after `first` and the others after `rest`.

    A link, a path from short(), an option's name and a command in a shape _COMMAND knows are never split, so each
    can be clicked or copied. A line goes over the width where one is longer. Any other command can break at a space.
    """
    return "\n".join(_wrap(_hold(text), width(), first, rest)).replace(_HELD, " ")


def _hold(text: str) -> str:
    """`text` with _HELD for each space in a path from short() and in a command _COMMAND knows, in colour or not."""
    held = _CODES.sub("", text)
    for spaced in sorted(_SPACED, key=len, reverse=True):
        held = held.replace(spaced, spaced.replace(" ", _HELD))
    held = _COMMAND.sub(lambda found: found[0].replace(" ", _HELD), held)
    characters = iter(held)  # as many as before, so each code goes back where it was
    return re.sub(rf"({_CODES.pattern})|.", lambda found: found[1] or next(characters), text, flags=re.S)


def _wrap(held: str, columns: int, first: str = "", rest: str = "") -> list[str]:
    return textwrap.wrap(
        held, columns, initial_indent=first, subsequent_indent=rest, break_on_hyphens=False, break_long_words=False
    )


def _fold(text: str, columns: int, lead: str = "") -> list[str]:
    """The lines of `text`, the first after `lead`, each one over `columns` wrapped under its own start.

    A line that fits stays as it is. `text` and `lead` can hold colour codes, which take no room: a line is wrapped
    without them, then each word is put back as it was. A word that is only codes shows nothing, so it is left out.
    """
    folded = []
    for line in text.split("\n"):
        plain, start = _CODES.sub("", line), " " * len(_CODES.sub("", lead))
        if len(start + plain) <= columns:
            folded.append(lead + line)
        else:
            indent = " " * (len(plain) - len(plain.lstrip()))
            rest = start + indent + ("  " if plain.lstrip().startswith("- ") else "")
            # Held before the line is cut into words, so a path keeps its spaces, two in a row too. Cut at plain
            # spaces alone: a file's name can hold others, such as the narrow one macOS puts in a picture's.
            shown = [(word, bare) for word in _SPACES.split(_hold(line)) if (bare := _CODES.sub("", word))]
            words = iter([word.replace(_HELD, " ") for word, _ in shown])
            first = lead + indent
            for wrapped in _wrap(" ".join(bare for _, bare in shown), columns, start + indent, rest):
                folded.append(first + " ".join(itertools.islice(words, len(_SPACES.split(wrapped.strip(" "))))))
                first = rest
        lead = ""
    return folded


def watched(stream: TextIO) -> bool:
    """Whether a person reads `stream` at a terminal. A log or a program gets each line whole, to search or to read.

    Windows says that NUL is a terminal. The watcher's messages go there when it runs without a window
    (cli.replace_missing), so its name tells it apart.
    """
    return hasattr(stream, "isatty") and stream.isatty() and getattr(stream, "name", "") != os.devnull


def short(path: Path | str) -> str:
    """A path with your home folder as ~, as you'd type it."""
    home = str(Path.home())
    p = str(path)
    shown = "~" + p[len(home) :] if p == home or p.startswith(home + os.sep) else p
    if " " in shown:
        _SPACED.add(shown)
    return shown


def path(p: Path | str) -> str:
    """A path to show: shortened, and in colour."""
    return paint(short(p), CYAN)


def joined(words: Sequence[str], last: str = "and") -> str:
    """Words as a sentence lists them: "a, b and c"."""
    return f" {last} ".join(filter(None, (", ".join(words[:-1]), *words[-1:])))


def command(text: str) -> str:
    """A command to type, in bold."""
    return paint(text, BOLD)


def say(text: str = "", indent: str = "") -> None:
    """A paragraph, wrapped to the terminal. Leave `text` empty for a blank line."""
    if not text:
        _emit()
        return
    _emit(fill(text, indent, indent))


def heading(text: str) -> None:
    """A section heading, after a blank line."""
    _emit()
    _emit(paint(text, BOLD))


def _status(mark: str, colour: str, text: str, detail: str = "", essential: bool = False) -> None:
    lead = f"  {paint(mark, colour, BOLD)} "
    line = lead + text + (paint(f"  {detail}", DIM) if detail else "")
    if watched(target()) and len(_CODES.sub("", line)) > width():
        under = " " * (len(mark) + 3)  # the detail starts a line of its own, so where it begins is plain without colour
        about = [under + paint(part.strip(), DIM) for part in _fold(detail, width(), under)] if detail else []
        line = "\n".join(_fold(text, width(), lead) + about)
    _emit(line, essential)


def ok(text: str, detail: str = "") -> None:
    """Something that's fine, or a change made: ✓ text."""
    _status(symbol("✓", "ok"), GREEN, text, detail)


def fail(text: str, fix: str = "") -> None:
    """Something that needs fixing, and how: ✗ text  fix. Shown under --quiet too."""
    _status(symbol("✗", "x"), RED, text, fix, essential=True)


def warn(text: str, detail: str = "") -> None:
    """Something worth a look that doesn't stop anything: ! text. Shown under --quiet too."""
    _status("!", YELLOW, text, detail, essential=True)


def aside(text: str, detail: str = "") -> None:
    """Something that is neither good nor bad, such as a part you have not set up: - text."""
    _status("-", DIM, text, detail)


def item(text: str) -> None:
    """A bullet in a list, indented and wrapped. A result read by a program, on a stdout that is no terminal,
    stays one line per item, so a long path is never split across lines (or at a space in it)."""
    mark = symbol("•", "-")
    if _results and not watched(sys.stdout):
        _emit(f"  {mark} {text}")
        return
    _emit(fill(text, f"  {mark} ", "    "))


def pairs(rows: list[tuple[str, str]]) -> None:
    """Names and values in two aligned columns, the names dimmed and each value cut to one line."""
    if not rows:
        return
    pad = max(len(name) for name, _ in rows)
    room = max(width() - pad - 4, 20)
    for name, value in rows:
        one_line = " ".join(value.split())
        cut = one_line if len(one_line) <= room else one_line[: room - 1].rstrip() + symbol("…", "...")
        _emit(f"  {paint(name.ljust(pad), DIM)}  {cut}")


def beside(lead: str, text: str) -> str:
    """`text` after `lead`, wrapped to width() under its own start, with room for a few words however narrow.

    Whole where a program reads it, so grep finds a line with all it says.
    """
    if not watched(target()):
        return lead + text
    return "\n".join(_fold(text, max(width(), len(_CODES.sub("", lead)) + 20), lead))


def listing(rows: Sequence[tuple[str, str]], *codes: str) -> str:
    """Names in the given styles, each with what it is beside it."""
    pad = max(len(name) for name, _ in rows)
    return "\n".join(beside(f"  {paint(name.ljust(pad), *codes)}  ", about) for name, about in rows)


def say_listing(rows: Sequence[tuple[str, str]]) -> None:
    """Names, dimmed, and what is beside each, wrapped under its own start."""
    _emit(listing(rows, DIM))


def step(number: int, text: str) -> None:
    """A numbered step, wrapped so later lines line up under the text."""
    lead = f"  {number}. "
    _emit(fill(text, lead, " " * len(lead)))


def hint(text: str) -> None:
    """A dim aside, such as what to type."""
    _emit(paint(fill(text, "  ", "  "), DIM))


def error(text: str) -> None:
    """A message that stops a command, on stderr: ✗ text, the last thing on screen."""
    mark = paint(symbol("✗", "x", sys.stderr), RED, BOLD, stream=sys.stderr)
    lines = _fold(text, width(), f"{mark} ") if watched(sys.stderr) else [f"{mark} {text}"]
    with contextlib.suppress(OSError):  # a result that cannot be written, as on a full disk, never costs the message
        sys.stdout.flush()  # anything already printed as a result comes first, so this stays last
    with writing():
        print("\n".join(lines), file=sys.stderr)


def _prompt(question: str, extra: str) -> str:
    if not interactive():  # never wait on input nobody can type (clig.dev, Interactivity)
        raise SystemExit(
            f'"{question}" needs an answer, and there\'s no terminal to ask it on (or --no-input was given). '
            "Run it in a terminal, or see its --help for the option that answers it."
        )
    # input() writes its question to stdout, where readline needs it to edit the line. When stdout
    # is a file or a pipe, the question goes to stderr instead, so it isn't mixed into the result.
    on_screen = sys.stdout.isatty()
    to = sys.stdout if on_screen else sys.stderr
    shown = (
        paint("?", CYAN, BOLD, prompt=on_screen, stream=to) + " " + paint(question, BOLD, prompt=on_screen, stream=to)
    )
    if extra:
        shown += " " + paint(extra, DIM, prompt=on_screen, stream=to)
    sys.stderr.flush()
    if on_screen:
        return input(shown + " ").strip()
    print(shown, end=" ", file=to, flush=True)
    return input().strip()


def ask(question: str, default: str = "", note: str = "", hint: str = "") -> str:
    """Ask in the terminal: `hint` (examples, rules) dimmed on the line above, then the question,
    with the default dimmed in brackets, or else `note`, such as "optional"."""
    if hint:  # after a blank line, so the hint reads as part of this question, not the last one
        print(file=sys.stderr)
        print(paint(fill(hint, "  ", "  "), DIM, stream=sys.stderr), file=sys.stderr)
    return _prompt(question, f"[{default}]" if default else (f"({note})" if note else "")) or default


def ask_hidden(question: str, note: str = "", hint: str = "") -> str | None:
    """As `ask`, for a key: what is typed never shows, and is in no history. None when this terminal cannot hide it."""
    if not interactive():
        return None
    if hint:
        print(file=sys.stderr)
        print(paint(fill(hint, "  ", "  "), DIM, stream=sys.stderr), file=sys.stderr)
    shown = f"{paint('?', CYAN, BOLD, stream=sys.stderr)} {paint(question, BOLD, stream=sys.stderr)}"
    if note:
        shown += f" {paint(f'({note})', DIM, stream=sys.stderr)}"
    sys.stderr.flush()
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)  # it would go on, and show the key
        try:
            return getpass.getpass(f"{shown} ").strip()
        except getpass.GetPassWarning:
            return None


YES = ("y", "yes", "yep", "yeah", "sure", "ok", "okay")
NO = ("n", "no", "nope")


def confirm(question: str, default: bool = False) -> bool:
    """A yes or no question, shown [Y/n] or [y/N]: the capital is what Enter gives. Any other answer is asked again."""
    while typed := _prompt(question, "[Y/n]" if default else "[y/N]"):
        answer = typed.lower().rstrip(".!")
        if answer in YES + NO:
            return answer in YES
        warn("Type y for yes or n for no.")
    return default


def interactive() -> bool:
    """Whether there's someone at a terminal to answer questions, and --no-input wasn't given."""
    return sys.stdin.isatty() and not os.environ.get("ROLECRAWL_NO_INPUT")


def say_paste(what: str) -> None:
    """Before reading stdin: at a terminal, say what to paste and how to end it, even under --quiet, as a question is."""
    if sys.stdin.isatty():
        end = "Ctrl+Z, then Enter," if sys.platform == "win32" else "Ctrl+D"
        _emit(fill(f"Paste {what}. To end, press {end} on a new line."), essential=True)


def suggest(word: str, choices: Sequence[str]) -> str:
    """Did you mean …?' for the closest of `choices` to a mistyped `word`, or nothing."""
    close = difflib.get_close_matches(word, list(choices), n=1, cutoff=0.6)
    return f" Did you mean {close[0]}?" if close else ""


class HelpFormatter(argparse.RawDescriptionHelpFormatter):
    """argparse's layout, with each option's text wrapped as every message is: argparse splits words at a hyphen."""

    def _split_lines(self, text: str, width: int) -> list[str]:
        return _fold(" ".join(text.splitlines()), width)  # from Python 3.14 the text can hold colour codes


class Parser(argparse.ArgumentParser):
    """argparse, with its mistakes shown as clig.dev asks: what to type instead, and the error last."""

    examples: list[str]

    def add_argument(self, *args: Any, **kwargs: Any) -> argparse.Action:
        """The option with its letter from names.SHORT put first, so that no command types one itself."""
        letters = [names.SHORT[a] for a in args if a in names.SHORT and names.SHORT[a] not in args]
        return super().add_argument(*letters, *args, **kwargs)

    def print_help(self, file: Any = None) -> None:
        """The help, written before the command ends, so that a reader that has gone is known in time."""
        with writing():
            super().print_help(file)
            (file or sys.stdout).flush()

    def parse_known_args(self, args: Any = None, namespace: Any = None) -> Any:
        """argparse's reading of the command line, once no full name in it was typed with one hyphen."""
        given = list(sys.argv[1:] if args is None else args)
        for typed in given[: given.index("--")] if "--" in given else given:
            if self.one_hyphen(typed):
                self.error(f"unrecognized arguments: {typed}")
        return super().parse_known_args(given, namespace)

    def one_hyphen(self, typed: str) -> str:
        """The full name that `typed` is with a hyphen missing, whole or cut short, or "".

        argparse would read -company=Acme as -c with the value "ompany=Acme", and carry on. Letters that this
        command has, and that take no value, are never one: -sh is -s and -h.
        """
        word = typed.split("=", 1)[0]
        if len(word) < 3 or word.startswith("--") or not word.startswith("-"):
            return ""
        flags = {o[1] for a in self._actions if a.nargs == 0 for o in a.option_strings if not o.startswith("--")}
        if set(typed[1:]) <= flags:
            return ""
        return next((o for o in self.full_names() if o.startswith(f"-{word}")), "")

    def full_names(self) -> list[str]:
        """Every full name this command takes, with those every command takes."""
        return [o for a in self._actions for o in a.option_strings if o.startswith("--")] + GLOBAL_FLAGS

    def error(self, message: str) -> NoReturn:
        given = sys.argv[1:]
        sys.stdout.flush()
        if not given and self.description:  # nothing typed at all: a short help, as clig.dev asks
            print(self.description.split("\n\n", 1)[0], file=sys.stderr)
            print(file=sys.stderr)
        self.print_usage(sys.stderr)
        if not given and self.examples:
            print("\nexamples:\n" + "\n".join(f"  {e}" for e in self.examples), file=sys.stderr)
        hint = ""
        if message.startswith("unrecognized arguments:"):
            words = message.split(":", 1)[1].split()
            options = [w for w in given if w.startswith("-") and w != "-"]  # a "-" alone is a word, as in "Acme - UK"
            one_name = [a.nargs for a in self._actions if not a.option_strings] == [None]
            if unknown := [w for w in words if w in options]:
                message = f"there is no option {unknown[0]}"
            elif one_name and not options:
                message = f'a name of more than one word goes in quotes: {self.prog} "{" ".join(given)}"'
            else:
                message = f'nothing here takes "{" ".join(words)}"'
            for word in words:
                meant = self.one_hyphen(word)
                if hint := f" Did you mean {meant}?" if meant else suggest(word, self.full_names()):
                    break
        error(f"{message[0].upper()}{message[1:]}.{hint} {self.prog} --help shows the options and examples.")
        raise SystemExit(2)


def parser(description: str, examples: list[str] | None = None) -> argparse.ArgumentParser:
    """A command's argument parser: named as you typed it (./rolecrawl run), its examples first, then its
    options, then where the full docs are, as clig.dev asks ("Lead with examples")."""
    prog = os.environ.get("ROLECRAWL_PROG") or None
    shown = description
    if examples:
        shown += "\n\nexamples:\n" + "\n".join(f"  {e}" for e in examples)
    built = Parser(
        prog=prog,
        description=shown,
        epilog=MORE,
        formatter_class=HelpFormatter,
    )
    if no_colour() and hasattr(built, "color"):  # Python 3.14+ colours help itself and reads only NO_COLOR
        built.color = False
    built.examples = examples or []
    return built


def no_match(name: str, hits: list[Path], where: Path, kind: str = "role") -> SystemExit:
    """The stop for a name that matches no folder, or more than one: what was looked for, where, and what to do."""
    if not hits:
        return SystemExit(
            f'No {kind} matches "{name}" in {short(where)}. Check the spelling, or use part of a folder name there.'
        )
    names = "\n".join(f"  {d.name}" for d in hits[:10])
    return SystemExit(f'"{name}" matches {len(hits)} {kind}s. Use more of the name, to pick one of:\n{names}')
