"""Whether a program reads a printed page back as it was written.

Many employers have a program read your CV into a form. Text that looks right can still read wrong: letters set far
apart come back as single letters, and a heading beside its text can come back after it. So the text of the PDF is
compared with the page's own. poppler's `pdftotext` reads it in two ways, as it lies on the page and in the order it
was drawn. Between them they show most faults that other programs have. Without `pdftotext` nothing is said.

Words are compared where poppler gives them back whole: in Latin, Greek, Cyrillic and other letters that stand apart,
with spaces between words. It moves the full stops of Hebrew, puts spaces inside Arabic and Hindi words, and Chinese
and Japanese have none. A page in those has only its letters counted, whatever their order.

A sentence here may quote your CV. Fault.plain is the same without your words, for the log.
"""

from __future__ import annotations

import re
import subprocess
import unicodedata
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import pairwise
from pathlib import Path

from . import files, fonts, safe_html, ui

WAYS = ((), ("-raw",))
INLINE = safe_html._names(
    "a abbr b bdi bdo cite code data del dfn em i ins kbd mark q s samp small span strong sub sup time u var wbr"
)
UNPRINTED = fonts.NO_TEXT | {"svg"}
SECTIONS = frozenset(("h1", "h2"))
FAR = 15  # words: about a line. A date read before the job title beside it is no fault
# Marks a program may add, leave out or read as another: bullets, and hyphens that show only at the end of a line.
UNREAD = re.compile("[\u00ad\u200c\u200d•◦▪‣●○■·*]")
# "al-ex@mail.example", "github.com/al-ex" and "al-ex.example", but not "Node.js-based" or "CI/CD-driven".
ADDRESS = re.compile(r"@|\..*/|-.*\.\w")
# Letters whose words poppler does not give back whole: from Hebrew to Burmese, Khmer to Vedic, then those of Chinese
# and Japanese, and the forms that Hebrew and Arabic letters take beside others.
NOT_BY_WORD = re.compile(
    "[\u0590-\u109f\u1700-\u1cff\u2e80-\u9fff\ua800-\uabff\uf900-\ufaff\ufb1d-\ufdff\ufe70-\ufefc\U00020000-\U0003ffff]"
)
MOST_LOST = 0.1  # the share of a page that may go unread before it is said
STEPS = 200_000  # looks for a word that was read elsewhere: well under a second, and enough for any CV that reads well
MOST_WORDS = 6000  # about ten pages


class Fault(str):
    """What a program may read differently, as a sentence. `plain` says it without a word of your CV."""

    __slots__ = ("plain",)
    plain: str

    def __new__(cls, text: str, plain: str = "") -> Fault:
        made = super().__new__(cls, text)
        made.plain = plain or text
        return made


@dataclass(frozen=True)
class Word:
    """One word of a text: as it is written, as it is compared, and what stands around it."""

    text: str
    key: str
    ends: frozenset[int] = frozenset()  # where in `key` an element of the page ends, so that a gap there is no fault
    heading: bool = False
    first: bool = False  # the first word on a line of a PDF's text


def key(text: str) -> str:
    """A word as it is compared: no difference for capitals, joined letters such as "ﬁ", or marks."""
    return UNREAD.sub("", files.UNSEEN.sub("", unicodedata.normalize("NFKC", text))).casefold()


class Text(fonts.Page):
    """The words that a page prints, in the order they stand in it."""

    def __init__(self, page: str) -> None:
        self._read: list[tuple[str, fonts.Element | None, str]] = []  # each tag, or the text of an element
        super().__init__(page)
        self.words: list[Word] = []
        self._pieces: list[str] = []
        self._heading = False
        styles = fonts.styles(self.sheets)
        shown: dict[int, bool] = {}
        for tag, element, data in self._read:
            if element is None:
                self._tag(tag)
                continue
            if id(element) not in shown:
                shown[id(element)] = self._is_printed(element, styles)
            if shown[id(element)]:
                self._heading = any(e.tag in SECTIONS for e in element.above())
                self._add(data)
        self._end()

    @staticmethod
    def _is_printed(element: fonts.Element, styles: fonts.Styles) -> bool:
        return not any(e.tag in UNPRINTED for e in element.above()) and styles.printed(element)

    def _end(self) -> None:
        """Put the word that is being read in the list."""
        text = "".join(self._pieces)
        if whole := key(text):
            ends = [len(key("".join(self._pieces[: i + 1]))) for i in range(len(self._pieces) - 1)]
            self.words.append(Word(text, whole, frozenset(ends), self._heading))
        self._pieces = []

    def _tag(self, tag: str) -> None:
        if tag not in INLINE:
            self._end()

    def _add(self, data: str) -> None:
        for i, piece in enumerate(re.split(r"\s+", data)):
            if i:
                self._end()
            self._pieces.append(piece)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._read.append((tag, None, ""))
        super().handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        self._read.append((tag, None, ""))
        super().handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        super().handle_data(data)
        if self._at:
            self._read.append(("", self._at, data))


def words_of_pdf(text: str) -> list[Word]:
    """The words a program got out of a PDF."""
    return [
        Word(word, key(word), first=i == 0)
        for line in text.splitlines()
        for i, word in enumerate(line.split())
        if key(word)
    ]


def extracted(pdf: Path) -> list[str]:
    """A PDF's text, read in each of WAYS. Fewer where `pdftotext` is missing or fails."""
    tool = files.program_path("pdftotext")
    out = []
    for way in WAYS if tool else ():
        try:
            # check=False: a failure is read from the exit code, and nothing is said then.
            done = subprocess.run(
                [str(tool), *way, "-enc", "UTF-8", str(pdf), "-"],
                capture_output=True, text=True, check=False, timeout=60, encoding="utf-8", errors="replace",
            )  # fmt: skip
        except (OSError, subprocess.TimeoutExpired):
            continue
        if done.returncode == 0:
            out.append(done.stdout)
    return out


def together(words: list[Word], start: int, whole: str, taken: set[int]) -> int:
    """How many of the words from `start` on spell `whole` when they are written as one, or 0. None may be `taken`."""
    read = ""
    for n in range(start, len(words)):
        read += words[n].key
        if n in taken or not whole.startswith(read):
            return 0
        if read == whole:
            return n - start + 1
    return 0


def gaps(word: Word, pieces: list[Word]) -> bool:
    """Whether a word was read in pieces that neither the page nor the end of a line accounts for."""
    at = 0
    for piece, after in pairwise(pieces):
        at += len(piece.key)
        if not after.first and at not in word.ends:
            return True
    return False


class Compared:
    """A page's words beside those that one reading of its PDF gave."""

    def __init__(self, want: list[Word], got: list[Word]) -> None:
        self.want, self.got = want, got
        self.apart: list[tuple[str, str]] = []  # a word, and the pieces it was read in
        self.as_one: list[tuple[str, str]] = []  # words, and the one that they were read as
        self.no_hyphen: list[tuple[str, str]] = []  # an address, and how it was read
        same = SequenceMatcher(None, [w.key for w in want], [g.key for g in got], autojunk=False)
        self.place = {a + i: b + i for a, b, size in same.get_matching_blocks() for i in range(size)}
        self.moved: dict[int, int] = {}  # by place in the page: the place in the PDF of a word read out of its order
        self._steps = STEPS
        self._read, self._used = set(self.place), set(self.place.values())
        for i in range(len(want)):
            if i not in self._read and self._steps > 0:
                self._find(i)

    def _find(self, i: int) -> None:
        """Look for one word of the page among those of the PDF that belong to no other."""
        word = self.want[i]
        for j, other in enumerate(self.got):
            self._steps -= 1
            if j in self._used:
                continue
            here = there = 1
            if there := together(self.got, j, word.key, self._used):
                if there == 1:
                    self.moved[i] = j
                elif gaps(word, pieces := self.got[j : j + there]):
                    self.apart.append((word.text, " ".join(p.text for p in pieces)))
            elif here := together(self.want, i, other.key, self._read):
                self.as_one.append((" ".join(w.text for w in self.want[i : i + here]), other.text))
            elif "-" in word.key and other.key.replace("-", "") == word.key.replace("-", ""):
                here = 1  # a line ended at one of its hyphens, or at more
                if ADDRESS.search(word.key):
                    self.no_hyphen.append((word.text, other.text))
            else:
                continue
            self._read.update(range(i, i + max(here, 1)))
            self._used.update(range(j, j + max(there, 1)))
            return

    def missing(self) -> float:
        """The share of the page's words that were not read at all. Of its letters, when the search for the words was
        cut short after a fault was found, as the rest may have been read in pieces or in another place too.
        """
        if self._steps <= 0 and (self.apart or self.as_one or self.moved):
            return letters_lost(self.want, self.got)
        return 1 - len(self._read) / len(self.want) if self.want else 0.0

    def out_of_order(self) -> tuple[str, str, str] | None:
        """Some words that were read far from their place: those, "before" or "after", and what they passed.

        A heading counts wherever it went, as what it stands above is then under another one.
        """
        far = []
        for i, j in self.moved.items():
            above = next((n for n in range(i - 1, -1, -1) if n in self.place), None)
            due = self.place[above] + i - above if above is not None else i
            if self.want[i].heading or abs(j - due) > FAR:
                far.append((i, j, j > due))
        if not far or (len(far) < 3 and not any(self.want[i].heading for i, _, _ in far)):
            return None
        i, j, later = next((f for f in far if self.want[f[0]].heading), far[0])
        run = [i]
        while run[-1] + 1 in self.moved and len(run) < 4 and self.want[run[-1] + 1].heading == self.want[i].heading:
            run.append(run[-1] + 1)
        passed = range(run[-1] + 1, len(self.want)) if later else range(i - 1, -1, -1)
        near = [n for n in passed if n in self.place and (self.place[n] < j) == later][:4]
        words = [" ".join(self.want[n].text for n in some).strip(" •,:") for some in (run, sorted(near))]
        return words[0], "after" if later else "before", words[1]


def letters_lost(want: list[Word], got: list[Word]) -> float:
    """The share of a page's letters that a reading of its PDF does not have, wherever they stand."""
    asked, read = (Counter("".join(w.key for w in words)) for words in (want, got))
    return (asked - read).total() / (asked.total() or 1)


def unread(share: float) -> Fault:
    """That a program finds only a part of a page's text."""
    return Fault(
        f"a program that reads PDFs finds only {100 - round(100 * share)}% of its text. The rest may be hidden by a "
        "style, or in a font that does not say which letters it draws: try another font."
    )


def guide() -> str:
    """Where to read what the styles may be, for a message that asks for a change to them."""
    return f"See {ui.page('application-rules.md#what-a-program-reads')}."


def faults(page: str, pdf: Path) -> list[Fault]:
    """What a program may read differently from what the page says, each as a sentence that says what to change.

    Only words of the page itself are quoted, so a private value that was filled in for the print never is.
    """
    want = Text(page).words
    read = [words_of_pdf(text) for text in extracted(pdf)]
    if not want or not read:
        return []
    others = sum(bool(NOT_BY_WORD.search(w.key)) for w in want)
    if others > len(want) * MOST_LOST or len(want) > MOST_WORDS:
        lost = min(letters_lost(want, got) for got in read)
        return [unread(lost)] if lost > MOST_LOST else []
    want, *read = ([w for w in words if not NOT_BY_WORD.search(w.key)] for words in (want, *read))
    compared = [Compared(want, got) for got in read]
    out = []
    may = "a program that reads PDFs may read"
    if apart := [pair for one in compared for pair in one.apart]:
        cure = f"Lower letter-spacing to 0.05em or less. {guide()}"
        out.append(Fault(f'{may} "{apart[0][1]}" for "{apart[0][0]}". {cure}', f"{may} one word as several. {cure}"))
    # Only as it lies on the page: in the other way, pdftotext joins some words that every other program reads right.
    if as_one := compared[0].as_one:
        cure = f"Put more space between the two. {guide()}"
        out.append(Fault(f'{may} "{as_one[0][1]}" for "{as_one[0][0]}". {cure}', f"{may} two words as one. {cure}"))
    if no_hyphen := [pair for one in compared for pair in one.no_hyphen]:
        cure = f"as its line ends at the hyphen. Keep it on one line, with white-space: nowrap. {guide()}"
        quoted = f'{may} "{no_hyphen[0][1]}" for "{no_hyphen[0][0]}", {cure}'
        out.append(Fault(quoted, f"{may} an address without its hyphen, {cure}"))
    if moved := next(filter(None, (one.out_of_order() for one in compared)), None):
        cure = f"Use one column, and no float or position in the styles. {guide()}"
        order = "a program that reads PDFs may put the text in another order"
        out.append(Fault(f'{order}: "{moved[0]}" comes {moved[1]} "{moved[2]}". {cure}', f"{order}. {cure}"))
    if (lost := min(one.missing() for one in compared)) > MOST_LOST:
        out.append(unread(lost))
    return out
