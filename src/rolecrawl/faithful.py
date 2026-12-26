"""Whether a text that the AI wrote from another one says what that one says.

It compares two texts by code, for reformat.py, where the AI writes older notes again. invented() finds a link, a number
or a date that the first text does not have. turned_round() finds a doubt that went missing, and a "not".

It reads words and not their meaning. So it misses a wrong fact in words of its own, two facts joined wrongly, and a
"not" that was put in. Where it refuses too much, the AI is asked once more and told why.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from . import layout

# ---------- the facts of a text ----------

_URL = re.compile(r"https?://[^\s<>\"'\]]*[^\s<>\"'\].,;:!?]")
_NOTE_LINK = re.compile(r"\[\[[^\]|]*\\?\|")
_NUMERAL = re.compile(r"(?m)^\s*(?:> )*\d{1,2}[.)] ")  # of a numbered list, which counts and says nothing
_ISO = re.compile(r"\b(\d{4})-(0[1-9]|1[0-2])(?:-(\d\d))?\b(?!-)")
_MONTHS = [f"{date(2026, n, 1):%B}" for n in range(1, 13)]
_A_MONTH = "|".join(rf"{m[:3]}(?:{m[3:]}|t)?" if m == "September" else f"{m[:3]}(?:{m[3:]})?" for m in _MONTHS)
_MONTH = re.compile(rf"\b({_A_MONTH})\b(?=\.? \d)|(?<=\d )({_A_MONTH})\b")  # "May" alone may be another word
_MONTH_ALONE = re.compile(rf"\b({_A_MONTH})\b")
_ONES = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
_TEENS = ["ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_SPELT = {word: n for n, word in enumerate(_ONES + _TEENS, 1)} | {word: n * 10 for n, word in enumerate(_TENS, 2)}
_SCALES = {"hundred": 100, "dozen": 12, "k": 10**3, "thousand": 10**3, "m": 10**6, "mn": 10**6, "million": 10**6}
_SCALES |= {"b": 10**9, "bn": 10**9, "billion": 10**9, "trillion": 10**12}
# "one" alone is often no number, as in "one of the teams"
_IN_WORDS = re.compile(
    rf"\b(?:({'|'.join(_TENS)})(?:[- ]({'|'.join(_ONES)}))?|({'|'.join(_ONES[1:] + _TEENS)}))\b"
    r"|\b(?:an?|one)(?=[- ](?:hundred|dozen|thousand|million|billion|trillion)\b)",
    re.I,
)
_UNIT = r"(?:[- ]?(?:%|per ?cent\b)|(?:k|m)\b|[- ]?(?:mn|bn|b|hundred|dozen|thousand|million|billion|trillion)\b)"
_NUMBER = re.compile(rf"(?<![\w.])(?:[^\W\d_]{{0,3}})(\d+(?:[.,]\d+)*)({_UNIT})?", re.I)
_BETWEEN = re.compile(r"\bbetween (?=[£$€]?\d)(\S+(?: \S+)?) and (?=[£$€]?\d)", re.I)
# The first number of "5 to 10%" has the unit of the second. A year has none
_RANGE = re.compile(
    rf"(?<![\w.,])(?!(?:19|20)\d\d\b)(\d+(?:[.,]\d+)*)( ?(?:-|–|to) ?[£$€]?)(?=\d+(?:[.,]\d+)*({_UNIT}))", re.I
)

_CURRENCIES = {
    "£": "£",
    "gbp": "£",
    "pound": "£",
    "$": "$",
    "usd": "$",
    "dollar": "$",
    "€": "€",
    "eur": "€",
    "euro": "€",
}
_MONEY = re.compile(
    rf"(?:(?P<sign>[£$€])|\b(?P<code>GBP|USD|EUR) ?)?\b(?P<n>\d+(?:[.,]\d+)*)(?P<unit>{_UNIT})?"
    r"(?: ?(?P<word>(?:GBP|USD|EUR|pounds?|dollars?|euros?)\b|[£$€](?!\d)))?",
    re.I,
)


def facts(text: str, ranges: bool = True) -> set[str]:
    """Every link, number and date in a text, each in one form: "£65,000" and "65k" are one, as are "2026-12-01" and "1 December 2026".

    "twelve" is 12, "$20 million" is not "$20 billion", and "5%" is not "5". Without `ranges`, the first number of a
    range stands as it is written.
    """
    rest = _in_figures(text, ranges)
    found = {_amount(number, unit) for number, unit in _NUMBER.findall(rest)}
    return found | set(_links(text)) | {(m[1] or m[2])[:3].lower() for m in _MONTH.finditer(rest)}


def _in_figures(text: str, ranges: bool = True) -> str:
    """A text without its links, with each number in figures and each date with its month in words."""
    rest = _NUMERAL.sub("", _NOTE_LINK.sub(" ", _URL.sub(" ", text)))
    rest = _ISO.sub(lambda m: f" {int(m[3]) if m[3] else ''} {_MONTHS[int(m[2]) - 1]} {m[1]} ", rest)
    rest = _IN_WORDS.sub(lambda m: str(sum(_SPELT[w.lower()] for w in m.groups() if w) or 1), rest)
    return _RANGE.sub(r"\1\3\2", _BETWEEN.sub(r"\1 to ", rest)) if ranges else rest


def _money(text: str) -> set[tuple[str, str]]:
    """Each amount in a text that has pounds, dollars or euros beside it, and which of them: ("20000000", "$")."""
    found = _MONEY.finditer(_in_figures(text))
    said = {(_amount(m["n"], m["unit"] or ""), m["sign"] or m["code"] or m["word"]) for m in found}
    return {(amount, _CURRENCIES[currency.lower().rstrip("s")]) for amount, currency in said if currency}


def _amount(number: str, unit: str) -> str:
    """A number with its unit in one form: "1.5" and "million" are 1500000."""
    plain, unit = re.sub(r"[.,](?=\d{3}(?!\d))", "", number).replace(",", "."), unit.strip(" -").lower()
    if plain.count(".") > 1:  # a version
        return plain
    amount = Decimal(plain) * _SCALES.get(unit, 1)
    return f"{amount.normalize():f}" + ("%" if unit[:1] in ("%", "p") else "")


def _links(text: str) -> list[str]:
    return [url.split("#:~:", 1)[0].rstrip("/)") for url in _URL.findall(text)]


def _known(text: str) -> set[str]:
    """The facts of a text in each way that another can give them. "2026 (Feb)" is enough for "February 2026"."""
    months = {m[:3].lower() for m in _MONTH_ALONE.findall(text)}
    return facts(text) | facts(text, ranges=False) | months | ({"1"} if re.search(r"\bone\b", text, re.I) else set())


def invented(text: str, given: str) -> list[str]:
    """The links, numbers and dates in a text that the one it was written from does not have, in the order of the alphabet.

    An amount that the other text has in another currency alone is one of them.
    """
    theirs = _money(given)
    in_one = {amount for amount, _ in theirs}
    swapped = {f"{currency}{amount}" for amount, currency in _money(text) - theirs if amount in in_one}
    return sorted((facts(text) - _known(given)) | swapped)


# ---------- what a sentence says ----------

# These doubt what comes after them. The others in _DOUBT doubt what came before
_MAYBE = re.compile(
    r"\b(?:reported|apparent|alleged|supposed|possib|probab|like|unlike)ly\b|\b(?:perhaps|rumou?r|rumou?red|rumou?rs)\b"
    r"|\b(?:appears?|seems?|suggests?|might|could be|(?:is|are|was|were) (?:said|thought|believed|about) to|(?:is|was) expected to)\b"
    r"|(?-i:\bmay\b)",
    re.I,
)
_DOUBT = re.compile(
    r"not confirmed|unconfirmed|not verified|unverified|unchecked|estimate|search summar|unclear|not clear|not certain|not sure"
    rf"|could(?:n't| not)|cannot be|no source|partial|disagree|conflict|differ\b|{_MAYBE.pattern}",
    re.I,
)
# "Not only" denies nothing, nor do the names "not-for-profit" and "no-code". "No-one" does
_DENIES = re.compile(
    r"\b(?:not(?! only\b|[- ]for[- ]profit\b)|no(?!-(?!one\b))|never|without|nobody|none|nothing|cannot)\b|n't\b", re.I
)
# In an answer these deny as well. "You have only a course in it" is "No certificate" in other words
_DENIES_TOO = re.compile(
    rf"{_DENIES.pattern}|\b(?:beyond|few|lacks?|lacking|little|missing|neither|nor|only|outside|unable)\b", re.I
)
_NOT_THERE = re.compile(  # a sentence that says only that something was not found, was not looked for or could not be read
    r"(?:[^.:]{1,90}: )?(?:otherwise )?(?:(?:not|none|nothing|nobody)\b.*\b(?:found|stated|given|turned up)|no\b.*\b(?:found|turned up)"
    r"|(?:i|we|my searches)\b.*\b(?:found (?:no|nothing)|returned nothing"
    r"|(?:could|did)(?: not|n't) (?:check|find|load|open|search|see|use))"
    r"|(?:the|its)\b.*\b(?:url|page|site)\b.*\b(?:did(?: not|n't) load|returned (?:an? (?:4\d\d|5\d\d|error)|no\b.*))"
    r"|the advert says nothing)\b",
    re.I,
)
_ASKS = re.compile(r"^(?:Ask|Check|Find out)\b|\?$")
_CLAUSE_ENDS = re.compile(r"[,;:()\u2013]|\.(?=\s|$)|\b(?:although|because|but|so|though|which|while)\b", re.I)
_AND_YET = re.compile(r"\b(?:although|but|however|so|though)\b", re.I)
_GOES_ON = re.compile(r"(?:After that|Both|He|It|Its|She|That|The same|Their|These|They|This|Those|Treat)\b")
_LINKED = re.compile(r"\[([^\]\[]*)\]\(<?(https?://[^)>\s]+)>?\)")
_MARKER = re.compile(r"\s*(?:(?:[-*+]|\d+[.)]) )?")  # of a list
# Words of four letters and more that say nothing by themselves
_COMMON = re.compile(
    "about|after|also|although|because|been|before|being|between|both|could|does|doing|each|even|ever|every|found|from"
    "|have|having|here|into|itself|just|more|most|much|only|other|over|said|same|says|should|shows|since|some|such|than"
    "|that|their|them|then|there|these|they|this|those|though|through|under|until|very|were|what|when|where|which|while"
    "|whether|whose|will|with|within|without|would|your"
)
ENOUGH = 0.6  # of what the shorter of two sentences says: with this much in both, they are about the same thing


def _of_line(line: str) -> list[str]:
    """The sentences of a line. A doubt about what the one before it says stays with that one: "Treat both as estimates." """
    found: list[str] = []
    for part in layout.SENTENCE_ENDS.split(line):
        if found and _GOES_ON.match(part) and _DOUBT.search(part) and not facts(part) - set(_links(part)):
            found[-1] += f" {part}"
        else:
            found.append(part)
    return found


def says_nothing(sentence: str) -> bool:
    """Whether a sentence says only what was not found."""
    return bool(_NOT_THERE.match(sentence.strip("*_ "))) and not _AND_YET.search(sentence)


def sentences(text: str) -> list[str]:
    """The sentences of a text of several lines, without the marks of its lists."""
    lines = [line[m.end() :] for line in text.splitlines() if line.strip() and (m := _MARKER.match(line))]
    return [sentence for line in lines for sentence in _of_line(line)]


def _about(sentence: str) -> set[str]:
    """What a sentence is about: its numbers, and its words by their first five letters, but not its doubt."""
    said = _DOUBT.sub(" ", _LINKED.sub(" ", sentence))
    words = {word[:5] for word in re.findall(r"[^\W\d_]{4,}", said.lower()) if not _COMMON.fullmatch(word)}
    return words | facts(said)


def _leaves_out(said: str, older: str, words: re.Pattern[str]) -> bool:
    """Whether a sentence says plainly what the older one, which it is near, denies or doubts with one of these words.

    A word covers its part of the sentence, up to a comma or a bracket. In "They sell to firms, not to people" that is
    "people" alone, so "They sell to firms" leaves nothing out. A doubt with too little beside it to say what it is
    about, as in "by one estimate", covers all of it.
    """
    about = _about(said)
    for m in words.finditer(older):
        ahead = words is _DENIES or _MAYBE.match(m[0])
        before, beside = _CLAUSE_ENDS.split(older[: m.start()]), _CLAUSE_ENDS.split(older[m.end() :])[0]
        if not ahead:
            beside = before[-1]
        elif not re.search(r"\w", beside):  # "Visa sponsorship: none"
            beside = next((part for part in reversed(before) if re.search(r"\w", part)), "")
        covered = _about(beside)
        if (not ahead and len(covered) < 2) or (covered and len(covered & about) >= ENOUGH * len(covered)):
            return True
    return False


def _still_there(older: str, new: Iterable[str], words: re.Pattern[str]) -> bool:
    """Whether one of these new sentences has most of an older one and a doubt, or a "not", as a red flag on it has.

    One sentence, and not a whole text: the "No" of "They sponsor visas. No pay is given" says nothing of visas.
    """
    about = _about(older)
    return any(words.search(said) and len(about & _about(said)) >= ENOUGH * len(about) for said in new)


_NO_SUCH = re.compile(r"\W*(?:no|not)\b(?: (?:direct )?evidence (?:of|for|that))?(?P<thing>.*)", re.I | re.S)
_NOT_SHOWN = re.compile(  # "GraphQL, not yet evidenced", "Databases (no code of their own)" and "Rust: none"
    r"(?P<thing>.+?)(?:\W+(?:(?:is|are) )?not (?:yet )?(?:evidenced|mentioned|shown)|\s*[(:]\s*(?:no|none))\b(?P<rest>.*)",
    re.I | re.S,
)
_HAS_SOME = re.compile(
    r"\b(?:although|beyond|but|clos(?:e|er|est)|however|nearest|only|partly|related|some|thin|thinly|though|while|yet)\b"
    r"|\b(?:he|she|they|you)(?:'ve| (?:built|did|have|know|led|took|used|worked|wrote))\b(?! (?:no|not)\b)",
    re.I,
)


def says_you_have(said: str, older: str) -> bool:
    """Whether a few words are the very thing that an older line denies: "a certificate" for "No certificate, which they want".

    So are they for "A certificate, not yet evidenced". A line that goes on to say what you have of it is another matter.
    """
    if _DENIES_TOO.search(said) or not (about := _about(said)):
        return False
    if m := _NOT_SHOWN.match(older):
        thing, after = m["thing"], m["rest"]
    elif m := _NO_SUCH.match(older):
        thing = _CLAUSE_ENDS.split(m["thing"])[0]
        after = m["thing"][len(thing) :]
    else:
        return False
    return about == _about(thing) and not _HAS_SOME.search(after)


def about_the_same(one: str, other: str) -> bool:
    """Whether two texts share a number or a word that says something."""
    return bool(_about(one) & _about(other))


def _nearest(sentence: str, older: Iterable[tuple[str, set[str]]]) -> list[str]:
    """The older sentences that say the most of what this one says, or none when none says enough of it."""
    about = _about(sentence)
    shared = [(len(about & its), said) for said, its in older if len(about & its) >= ENOUGH * min(len(about), len(its))]
    most = max((n for n, _ in shared), default=0)
    return [said for n, said in shared if n == most and n >= min(2, len(about)) and n]


def turned_round(texts: Iterable[str], given: str) -> tuple[str, str]:
    """A sentence of `given` whose doubt is missing from these texts, and one whose "not" is. "" for none.

    Each sentence of the texts is held against those that share the most words with it. When one of these has no doubt
    or no "not" either, it is taken to be the source. So this finds a word that was left out, as in "They sponsor visas".
    A question, or what to ask for, says nothing that could be wrong. A doubt that another sentence has is not missing.
    """
    new = [sentence for text in texts for sentence in sentences(text)]
    older = [(sentence, _about(sentence)) for sentence in sentences(given)]
    missing = {_DOUBT: "", _DENIES: ""}
    for said in (sentence for sentence in new if not _ASKS.search(sentence)):
        near = _nearest(said, older)
        for words, in_new in ((_DOUBT, _DOUBT), (_DENIES, _DENIES_TOO)):
            if missing[words] or not near or in_new.search(said):
                continue
            if all(_leaves_out(said, its, words) and not _still_there(its, new, in_new) for its in near):
                missing[words] = near[0]
                break
    return missing[_DOUBT], missing[_DENIES]
