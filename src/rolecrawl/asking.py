"""One question of ./rolecrawl init at a time: how it is asked, refused, and gone back from.

What is asked is in questions.py, parts.py and choose_ai.py, and how each answer is read in answers.py.
"""

from __future__ import annotations

from collections.abc import Callable

from . import answers, ui

BACK = "back"


class BackError(Exception):
    """The word "back" was typed, so the question before is wanted."""


def ask[T](
    question: str,
    default: str,
    read: Callable[[str], T],
    note: str = "",
    hint: str = "",
    told: Callable[[str, T], str] = answers.told,
) -> T:
    """What `read` makes of your answer. One it refuses is asked again, after the reason it gives.

    `default` is what Enter gives. `note` shows in its place when there is none, and `hint` (examples, rules) above the
    question. `told` gives the line that says what was understood, when that is not simply what you typed.
    """
    while True:
        typed = ui.ask(question, default, note, hint).strip()
        if typed.strip("'\"").casefold() == BACK:
            raise BackError
        if default and typed.casefold() in ui.YES and typed != default:  # yes, the one in brackets
            ui.say(f"Read as {default}.", indent="  ")
            typed = default
        try:
            value = read(typed)
        except ValueError as e:
            ui.warn(str(e))
            hint = ""  # it is still on the screen, and the refusal has an example of its own
            continue
        if typed != default and (understood := told(typed, value)):
            ui.say(understood, indent="  ")
        return value


def alone[T](question: str, default: str, read: Callable[[str], T], note: str = "", hint: str = "") -> T:
    """The same for a question that stands by itself, so there is none to go back to."""
    while True:
        try:
            return ask(question, default, read, note, hint)
        except BackError:
            ui.warn("There is no question before this one.")


def as_it_is(current: list[str], read: Callable[[str], list[str]]) -> tuple[str, Callable[[str], list[str]]]:
    """A list as the default of its question, and a reader that gives the same list back when it is left as it is.

    Read afresh, an entry you wrote by hand with a comma or an "and" in it would come back as two.
    """
    shown = ", ".join(map(answers.quoted, current))
    return shown, lambda typed: list(current) if current and typed == shown else read(typed)


def explain(*lines: str, rows: tuple[str, ...] = ()) -> None:
    """The lines before a question that explain it, and what there is to pick from."""
    for line in lines:
        ui.say(line, indent="  ")
    for n, row in enumerate(rows, 1):
        ui.step(n, row)


def in_turn(asks: list[Callable[[], None]]) -> None:
    """Ask one after another. "back" returns to the one before, and at the first of them it is the caller's to answer."""
    n = 0
    while n < len(asks):
        try:
            asks[n]()
        except BackError:
            if n == 0:
                raise
            n -= 1
        else:
            n += 1
