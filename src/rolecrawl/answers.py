"""How init reads what a person types: each reader returns the value, or raises ValueError saying what is wrong.

The message is what the person sees before the question comes again, so it gives an example. Only what is
certain is read: "$110,000" and "3.5 LPA" are, and an amount in another currency is not (see init.ask_until_read).
"""

from __future__ import annotations

import re
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

from . import places, settings, ui

HTML = (".html", ".htm", ".xhtml")
# Files that are certainly no folder and no Markdown, for a path given where Evidence.md or its folder is wanted.
DOCUMENTS = (*HTML, ".doc", ".docx", ".odt", ".pdf", ".rtf", ".txt")
# Words after a figure, by how many it stands for. Lakh and crore are read for pay in rupees only.
THOUSAND = {"k": 1000}
INDIAN = {
    **dict.fromkeys(("l", "lpa", "lakh", "lakhs", "lac", "lacs"), 100_000),
    **dict.fromkeys(("cr", "crore", "crores"), 10_000_000),
}
A_YEAR = re.compile(r"\s*(?:(?:/|per|a)?\s*(?:year|annum|yr)|yearly|annually|(?<![a-z])p\.?\s?a\.?)$")
LEAST_A_YEAR = 1000  # in any currency: a smaller figure is a slip, such as 60 for 60k


def country(answer: str) -> str:
    """A listed country's name, from its name, short name or code, or from a name only it has, such as Deutschland."""
    if found := places.find_country(answer):
        return found
    plain = re.sub(r"^(?:the\s+)?(?:(?:federal\s+)?republic\s+of\s+)?", "", answer.strip().lower())
    if found := places.find_country(plain):
        return found
    shared = {name.lower() for name in places.SHARED} | {"georgia"}  # a country too, with no entry of its own
    homes = [
        name
        for name, entry in places.COUNTRIES.items()
        if plain in {p.lower() for p in [*entry["places"], *places.STATES.get(name, [])]}
    ]
    if len(homes) == 1 and plain not in shared:
        return homes[0]
    near = ui.suggest(answer.strip().title(), list(places.COUNTRIES))
    raise ValueError(
        f"There's no entry for {answer!r}.{near} Type a country from the list. If yours is not there, stop with "
        f"Ctrl+C and add it first: {ui.page('customising.md#reference-lists')}"
    )


def currency(answer: str) -> str:
    """A listed currency's code, from the code or from a sign that only one of them has."""
    code = answer.strip().upper()
    signs = [c for c, entry in places.CURRENCIES.items() if entry["symbol"].strip().upper() == code]
    if code in places.CURRENCIES or signs:
        return code if code in places.CURRENCIES else signs[0]
    raise ValueError(f"{answer!r} is not one of the currencies. Type a code from the list, such as EUR.")


def salary(answer: str, code: str) -> int:
    """A yearly figure in the currency `code`, from the ordinary ways to write one; 0 for no limit.

    "110000", "$110,000", "150k", "60.000 €", "3,50,000" and "3.5 LPA" are read. A range, an amount by the month
    or in another currency, and a figure with two readings are not.
    """
    text = " ".join(answer.replace("\u00a0", " ").replace("\u202f", " ").lower().split())
    if text in ("no", "none", "0"):
        return 0
    rupees = code == "INR"
    example = "350000 or 3.5 lakh" if rupees else "60000 or 60k"
    wrong = ValueError(f"{answer!r} could not be read. Type one figure for a year in {code}, such as {example}.")
    m = re.fullmatch(r"(\d(?:[\d.,' ]*\d)?)\s*([a-z]*)", _bare(text, code))
    units = THOUSAND | (INDIAN if rupees else {})
    if not m or (m[2] and m[2] not in units):
        raise wrong
    amount = _figure(m[1], shortened=bool(m[2]))
    if amount is None:
        raise wrong
    value = amount * units.get(m[2], 1)
    if value != int(value):
        raise wrong
    if 0 < value < LEAST_A_YEAR:
        raise ValueError(f"{int(value)} {code} is too little for a year. Type the whole figure, such as {example}.")
    return int(value)


def _bare(text: str, code: str) -> str:
    """`text` without the currency's own sign or code at either end, and without the words for a year."""
    symbol = places.CURRENCIES[code]["symbol"].strip().lower()
    signs = {code.lower(), symbol} | ({"$"} if symbol.endswith("$") else set())
    signs |= {"EUR": {"euro", "euros"}, "GBP": {"pounds"}, "INR": {"rs.", "rs", "rupees"}}.get(code, set())
    any_sign = "|".join(re.escape(s) for s in sorted(signs, key=len, reverse=True))
    before = None
    while text != before:
        before = text
        text = A_YEAR.sub("", text)
        text = re.sub(rf"^(?:{any_sign})\s*(?=\d)|(?<=[\dk])\s*(?:{any_sign})$|(?<=[a-z])\s+(?:{any_sign})$", "", text)
    return text


def _figure(text: str, shortened: bool) -> Decimal | None:
    """The number `text` writes, or None when it has two readings. `shortened`: a word such as k follows it."""
    if text.isdecimal():
        return Decimal(text)
    if shortened:  # 3.5 or 60,5: three digits after the sign could be thousands
        return Decimal(text.replace(",", ".")) if re.fullmatch(r"\d+[.,]\d{1,2}", text) else None
    thousands = re.fullmatch(r"(\d{1,3}(?:([.,' ])\d{3})(?:\2\d{3})*)(?:(?!\2)[.,](\d{2}))?", text)
    lakhs = re.fullmatch(r"(\d{1,2}(?:(,)\d{2})+,\d{3})(?:\.(\d{2}))?", text)
    if m := thousands or lakhs:
        return Decimal(re.sub(r"\D", "", m[1]) + "." + (m[3] or "0"))
    return Decimal(text.replace(",", ".")) if re.fullmatch(r"\d{4,}[.,]\d{2}", text) else None


def calls(answer: str) -> int:
    """A whole number of calls to Claude a day."""
    digits = answer.replace(",", "").strip()
    if not digits.isdecimal():
        raise ValueError(f"{answer!r} is not a whole number. Type one such as 400, or 0 for no limit.")
    return int(digits)


def setting(name: str, value: Any) -> Any:
    """`value` as it is, once config.toml's own check for the setting `name` passes it."""
    if problems := settings.check(name, value):
        raise ValueError(". ".join(f"{p[:1].upper()}{p[1:]}" for p in problems) + ".")
    return value


def titles(answer: str) -> str:
    """The job titles as typed, once at least one is there and each can be matched."""
    setting("job_titles", [t.strip() for t in answer.split(",") if t.strip()])
    return answer


def backend(answer: str) -> str:
    """claude-code or api, however it is spaced or capitalised."""
    named: str = setting("claude_backend", "-".join(answer.lower().split()))
    return named


def locale(answer: str) -> str:
    """A language code such as en-GB. Any language's will do: one without a name in places.toml reaches Claude as it is."""
    if not re.fullmatch(r"[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8})*", answer.strip()):
        raise ValueError(f"{answer!r} is not a language code. Type one such as en-GB, en-US or de-DE.")
    return answer.strip()


def path(answer: str) -> str:
    """A path that means the same wherever rolecrawl is started: from / or ~, or a drive on Windows.

    Quotes around it are left out, as a file dragged into a terminal can bring them.
    """
    text = answer.strip()
    if len(text) > 1 and text[0] == text[-1] and text[0] in "'\"":
        text = text[1:-1]
    if sys.platform != "win32":
        text = text.replace("\\ ", " ")
    if not settings.absolute_text(text):
        start = "~ or a drive, such as C:\\" if sys.platform == "win32" else "~ or /"
        raise ValueError(f"{answer!r} is not a full path. Start it with {start}.")
    return text


def folder(answer: str) -> str:
    """A path to a folder, there or not yet."""
    text = path(answer)
    if Path(text).expanduser().is_file():
        raise ValueError(f"{text} is a file. Give a folder.")
    return text


def evidence(answer: str) -> str:
    """The path of Evidence.md, from the folder it goes in or from the path of a Markdown file itself."""
    text = path(answer)
    real = Path(text).expanduser()
    if not real.is_dir():
        if real.suffix.lower() in (".md", ".markdown"):
            return text
        if real.is_file() or real.suffix.lower() in DOCUMENTS:
            raise ValueError(f"{text} is not a Markdown file. Give the folder Evidence.md goes in, such as ~/Career.")
    # Only "/": without its "\", C:\ would become C:, which Windows reads as a relative path.
    return f"{text.rstrip('/')}/Evidence.md"


def master_cv(answer: str) -> str:
    """The path of the master CV, which has to be an HTML file: drafting reads it as one."""
    text = path(answer)
    real = Path(text).expanduser()
    if real.is_dir():
        raise ValueError(f"{text} is a folder. Give the file, such as {text.rstrip('/')}/Master CV.html.")
    if real.suffix.lower() not in HTML:
        raise ValueError(
            f"{real.name} is not an HTML file, and drafting reads the CV as HTML. Give a name that ends in .html. "
            "If no file is there, you get a template to copy your CV into."
        )
    return text


def existing_files(answer: str) -> list[str]:
    """Paths of files that are there, separated by commas."""
    found = [path(p) for p in answer.split(",") if p.strip()]
    if missing := [p for p in found if not Path(p).expanduser().is_file()]:
        raise ValueError(f"There's no file at {', '.join(missing)}. Correct the path, or leave it out for now.")
    return found
