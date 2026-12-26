"""Tests for the documentation: links, writing, and that the docs and the code's own tables agree.

The rules are in docs/development/documentation.md. Each test here replaces "Review" as the
enforcer of one of them, so a page can't fall behind the code without a test failing.
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import importlib
import io
import pkgutil
import re
import unicodedata
import unittest
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

import rolecrawl
from rolecrawl import files, places

from .support import section

ROOT = files.ROOT
DOCS = ROOT / "docs"
KINDS = ("tutorial", "how-to", "reference", "explanation")


def outside_code(markdown: str) -> str:
    return re.sub(r"(?ms)^\s*(```|~~~).*?^\s*\1", "", markdown)


def github_slug(heading: str) -> str:
    """A heading's address as GitHub makes it: lower case, no punctuation or emoji, hyphens for spaces.

    The space after an emoji stays, so "🚀 Quick start" is "-quick-start". So do the two invisible characters some
    emojis carry, a variation selector and a joiner. The rule is html-pipeline's toc_filter.rb.
    """
    text = re.sub(r"\]\([^)]*\)", "]", heading).strip().lower()  # a link's words, without its address
    kept = (c for c in text if re.match(r"[\w\- ]", c) or unicodedata.category(c).startswith("M") or c == "\u200d")
    return "".join(kept).replace(" ", "-")


def anchors(markdown: str) -> dict[str, str]:
    """Each fragment a page can be linked by, and the heading it lands on, as GitHub makes them.

    An explicit anchor lands on the next heading, and one shown in code is no anchor. A heading that repeats gets -1, -2 and so on.
    When two places have one fragment, a browser goes to the first.
    """
    out: dict[str, str] = {}
    waiting: list[str] = []
    seen: dict[str, int] = {}
    for line in outside_code(markdown).splitlines():
        waiting += re.findall(r'<a id="([^"]+)"', re.sub(r"`[^`]*`", "", line))
        if m := re.match(r"#{1,6} (.+)", line):
            slug = github_slug(m.group(1))
            count = seen.get(slug, 0)
            seen[slug] = count + 1
            for fragment in (*waiting, f"{slug}-{count}" if count else slug):
                out.setdefault(fragment, line)
            waiting = []
    return out | dict.fromkeys(waiting, "")


# The README's emojis that are more than one character, which leave something in the address. No other page has them.
README_EMOJIS = ("🏗️", "📦️", "🧑‍💻", "🗃️", "⚖️")


def pictures(text: str) -> list[str]:
    """The characters of a heading that are not words: emojis, their skin tones, and the invisible ones that join them."""
    return [
        c
        for c in text
        if unicodedata.category(c) == "So" or c in "\ufe0f\u200d\u20e3" or "\U0001f3fb" <= c <= "\U0001f3ff"
    ]


def is_emoji(text: str) -> bool:
    """One character that is drawn as an emoji by default, so GitHub leaves nothing of it in the address."""
    return len(text) == 1 and unicodedata.category(text) == "So" and unicodedata.east_asian_width(text) == "W"


def heading_problems(markdown: str, anchor: bool = True, readme: bool = False) -> list[str]:
    """What is wrong with a page's headings: a level skipped, an emoji missing or misplaced, a plain address lost.

    A plain address is the one a heading has without its emoji. AGENTS.md and the design notes have no anchors, so
    for those `anchor` is False (decision 0019).
    """
    lines = [line for line in outside_code(markdown).splitlines() if line.strip()]
    ids = [i for line in lines for i in re.findall(r'<a id="([^"]+)"', re.sub(r"`[^`]*`", "", line))]
    problems = [f'<a id="{i}"></a> is there {ids.count(i)} times' for i in dict.fromkeys(ids) if ids.count(i) > 1]
    lands = anchors(markdown)
    seen: dict[str, int] = {}
    above = ""
    for n, line in enumerate(lines):
        m = re.match(r"(#{1,6}) (.+)", line)
        if not m:
            continue
        level, heading = m.groups()
        if above and len(level) > len(above) + 1:
            problems.append(f"{line}: it follows a {above} heading, so it skips a level")
        above = level
        slug = github_slug("".join(c for c in heading if c not in pictures(heading)))
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        plain = f"{slug}-{count}" if count else slug
        first, _, words = heading.partition(" ")
        marked = is_emoji(first) or (readme and first in README_EMOJIS)
        if level != "##" and pictures(heading):
            problems.append(f"{line}: only a ## heading has an emoji")
        elif level == "##" and (not marked or pictures(words) or not re.match(r"[\w`]", words)):
            problems.append(f"{line}: put one emoji and a space before the words, a single character such as 🚀")
        elif anchor and (plain not in anchors_above(lines[:n]) if level == "##" else lands.get(plain) != line):
            problems.append(f'{line}: put <a id="{plain}"></a> and a blank line above it, to keep its address')
    return problems


def anchors_above(lines: list[str]) -> list[str]:
    """The explicit anchors that end these lines, with nothing after them."""
    found = []
    while lines and (a := re.fullmatch(r'<a id="([^"]+)"></a>', lines[-1])):
        found.append(a.group(1))
        lines = lines[:-1]
    return found


def written_pages() -> list[Path]:
    """Every Markdown page people or agents read: the root files, docs/, the agents' and GitHub's own.

    CHANGELOG.md is left out (release-please writes it from commits) and so is CODE_OF_CONDUCT.md
    (the Contributor Covenant, kept as published).
    """
    pages = [p for p in ROOT.glob("*.md") if p.name not in ("CHANGELOG.md", "CODE_OF_CONDUCT.md")]
    pages += [*DOCS.rglob("*.md"), *(ROOT / ".agents").rglob("*.md"), *(ROOT / ".claude" / "agents").glob("*.md")]
    pages += [*(ROOT / ".github").rglob("*.md"), *(ROOT / ".github" / "ISSUE_TEMPLATE").glob("*.yml")]
    return sorted(pages)


def without_html(text: str) -> str:
    """The words a person reads or hears in a page's HTML: an image's alt text, and whatever is between the tags."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r'<img [^<>]*?\balt="([^"]*)"[^<>]*>', r"\1.\n", text, flags=re.I)
    text = re.sub(r"<br ?/?>", "\n", text, flags=re.I)
    return re.sub(r"</?[a-z][^<>]*>", "", text, flags=re.I).replace("&nbsp;", " ")


def prose(text: str) -> str:
    """The words a person reads, without code, URLs, link targets, HTML comments or quotations.

    A quotation keeps its source's spelling, as GOV.UK's style guide keeps American proper nouns.
    """
    text = re.sub(r"(?ms)^\s*(```|~~~).*?^\s*\1", "", text)
    text = without_html(re.sub(r"`[^`\n]*`", "", text))
    text = re.sub(r"\]\([^)]*\)", "]", text)
    text = re.sub(r'"[^"\n]*"|\u201c[^\u201d\n]*\u201d', "", text)
    return re.sub(r"<?https?://\S+", "", text)


# Common American spellings and their British forms (GOV.UK: "Use UK English spelling and grammar").
# A list, not a dictionary: it catches the usual slips, not every word.
AMERICAN = re.compile(
    r"\b(colors?|colored|coloring|behaviors?|favorites?|favors?|honors?|neighbors?|labors?"
    r"|centers?|centered|catalogs?|gray|defense|offense|canceled|canceling|labeled|labeling|modeled|modeling"
    r"|traveled|traveling|fulfill|enroll"
    r"|(?:organi|recogni|reali|customi|initiali|normali|prioriti|summari|standardi|optimi|authori|minimi|maximi"
    r"|categori|synchroni|seriali|apologi|emphasi|finali|memori|personali|speciali|utili|visuali|saniti|analy)"
    r"z(?:e|es|ed|ing|ation|ations|er|ers))\b",
    re.I,
)


# Negative contractions, and the complex ones GOV.UK also rules out ("Use contractions like 'you'll', but
# avoid negative contractions like 'can't' or 'don't'"; "Avoid 'should've', 'could've', 'would've' and 'they've'").
CONTRACTIONS = re.compile(r"\b\w+n['\u2019]t\b|\b(?:should|could|would|they)['\u2019]ve\b", re.I)

# GOV.UK, use clear language: "Try to split up sentences that are over 25 words long."
SENTENCE_WORDS = 25


def sentences(text: str) -> list[str]:
    """The sentences a person reads: each table cell, list item and line on its own, split at . ! or ?.

    Code, a quotation, a URL or a link's target counts as one word, as a reader takes it in at a glance.
    """
    text = re.sub(r"(?ms)^\s*(```|~~~).*?^\s*\1", "", text)
    text = without_html(re.sub(r"`[^`\n]*`", "code", text))
    text = re.sub(r"\]\([^)]*\)", "]", text)
    text = re.sub(r'"[^"\n]*"|\u201c[^\u201d\n]*\u201d', "quote", text)
    text = re.sub(r"<?https?://\S+", "link", text).replace("**", "")
    out = []
    for line in text.splitlines():
        for cell in line.split("|"):
            item = re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", cell)
            out += [s for s in re.split(r"(?<=[.!?])\s+", item) if s.strip()]
    return out


def words(sentence: str) -> int:
    return len(re.findall(r"[^\W_][\w'\u2019.-]*", sentence))


# A link or an image inside the project, in Markdown or in HTML.
INSIDE = re.compile(r"""\]\((?!https?:|mailto:)([^)\s]+)\)|\b(?:href|src|srcset)="(?!https?:|mailto:)([^"\s]+)\"""")


class Links(unittest.TestCase):
    def test_every_link_in_the_docs_reaches_a_file_and_a_heading_that_exist(self) -> None:
        for page in written_pages():
            if page.suffix != ".md":
                continue
            text = re.sub(r"`[^`\n]*`", "", outside_code(page.read_text(encoding="utf-8")))
            for m in INSIDE.finditer(text):
                target = (m[1] or m[2]).strip("<>")
                path, _, fragment = target.partition("#")
                dest = (page.parent / path).resolve() if path else page.resolve()
                with self.subTest(page=str(page.relative_to(ROOT)), link=target):
                    self.assertTrue(dest.exists(), "no such file")
                    if fragment and dest.suffix == ".md":
                        self.assertIn(fragment, anchors(dest.read_text(encoding="utf-8")), "no such heading")


class Headings(unittest.TestCase):
    """Each ## has an emoji (decision 0019), and whatever reads a heading takes it with and without one."""

    OLD = "# Page\n\n## Commands\n\nOne\n\n### Commands\n\nTwo\n\n## Names\n\nThree\n"
    NEW = (
        '# Page\n\n<a id="commands"></a>\n\n## 💻 Commands\n\nOne\n\n### Commands\n\nTwo\n\n'
        '<a id="names"></a>\n\n## 🔤 Names\n\nThree\n'
    )

    def test_an_address_is_the_one_github_makes(self) -> None:
        for heading, slug in (
            ("Quick start", "quick-start"),
            ("🚀 Quick start", "-quick-start"),
            ("🏗️ How it works", "\ufe0f-how-it-works"),
            ("🧑‍💻 Development", "\u200d-development"),
            ("The `note_lock` file, and why", "the-note_lock-file-and-why"),
            ("See [the page](page.md#part)", "see-the-page"),
        ):
            with self.subTest(heading):
                self.assertEqual(github_slug(heading), slug)
        self.assertEqual(list(anchors("## A\n\n```\n## Not one\n```\n\n### A\n")), ["a", "a-1"])

    def test_an_old_link_reaches_the_same_section_in_both_forms(self) -> None:
        self.assertEqual(anchors(self.OLD)["commands"], "## Commands")
        self.assertEqual(anchors(self.NEW)["commands"], "## 💻 Commands")
        bare = self.NEW.replace('<a id="commands"></a>\n\n', "")
        self.assertEqual(anchors(bare)["commands"], "### Commands")  # why the anchor may never go

    def test_the_addresses_that_released_versions_print_still_reach_their_sections(self) -> None:
        # Written out here, not read from ui.py or audit.py: a copy already installed keeps printing the old one.
        for page, fragment, words in (
            ("docs/reference.md", "commands", "Commands"),
            ("docs/development/releases-and-ci.md", "scheduled-audits", "Scheduled audits"),
        ):
            with self.subTest(page):
                landed = anchors((ROOT / page).read_text(encoding="utf-8")).get(fragment, "")
                self.assertRegex(landed, rf"^## (?:[^\w\s]+ )?{words}$")

    def test_a_section_is_read_in_both_forms_without_the_next_anchor(self) -> None:
        for page in (self.OLD, self.NEW):
            self.assertEqual(section(page, "Commands").split(), ["One", "###", "Commands", "Two"])
            self.assertEqual(section(page, "Names").strip(), "Three")
        with self.assertRaises(AssertionError):
            section(self.NEW, "Statuses")

    def test_a_section_is_rebuilt_in_both_forms_and_the_next_anchor_stays(self) -> None:
        build = build_reference()
        for page in (self.OLD, self.NEW):
            self.assertEqual(
                build.with_section(page, "Commands", "\nNew\n\n"),
                page.replace("One\n\n### Commands\n\nTwo", "New"),
            )
            self.assertEqual(build.with_section(page, "Names", "\nNew\n"), page.replace("Three", "New"))
        with self.assertRaisesRegex(SystemExit, "no section called Statuses"):
            build.with_section(self.NEW, "Statuses", "")

    def test_an_anchor_shown_in_code_is_not_one(self) -> None:
        self.assertEqual(list(anchors('Write `<a id="quick-start"></a>` above it.\n\n## Start\n')), ["start"])

    def test_the_heading_check_accepts_the_new_form_only(self) -> None:
        kept = self.NEW.replace("### Commands", '<a id="commands-1"></a>\n\n### Commands')
        self.assertEqual(heading_problems(kept), [])
        self.assertEqual(heading_problems("## 🚦 Status\n", anchor=False), [])
        self.assertEqual(heading_problems("```\n## In code\n```\n"), [])
        self.assertEqual(heading_problems('<a id="how-it-works"></a>\n\n## 🏗️ How it works\n', readme=True), [])
        named = '<a id="old-name"></a>\n<a id="new-name"></a>\n\n## 🔤 New name\n'
        self.assertEqual(heading_problems(named), [])
        twice = '<a id="names"></a>\n\n## 🔤 Names\n\n<a id="names-1"></a>\n\n## 🔤 Names\n'
        self.assertEqual(heading_problems(twice), [])
        code = '<a id="the-names-table"></a>\n\n## 🔤 The `NAMES` table\n\n### What `names.py` holds\n'
        self.assertEqual(heading_problems(code), [])
        anchor = '<a id="names"></a>\n\n'
        for bad, said in (
            (anchor + "## Names", "put one emoji"),
            (anchor + "## 🔤🔤 Names", "put one emoji"),
            (anchor + "## 🔤 Names 🚀", "put one emoji"),
            (anchor + "## 🔤 🚀 Names", "put one emoji"),
            (anchor + "## 🔤Names", "put one emoji"),
            (anchor + "## 漢 Names", "put one emoji"),
            ("## ⚙️ Settings", "put one emoji"),  # it leaves an invisible character in the address
            (anchor + "## 👍🏽 Names", "put one emoji"),  # a skin tone is a second character
            ("## 📦️ Prerequisites", "put one emoji"),  # the README's own, on another page
            ("## 🔤 Names", 'put <a id="names"></a>'),
            ('<a id="other"></a>\n\n## 🔤 Names', 'put <a id="names"></a>'),
            (anchor + "Words.\n\n## 🔤 Names", 'put <a id="names"></a>'),
            (anchor * 2 + "## 🔤 Names", "is there 2 times"),
            ("# 🔤 Page", "only a ## heading"),
            ("### 🔤 Part", "only a ## heading"),
            ("### Part 🔤", "only a ## heading"),
            ("# 📦️ Page", "only a ## heading"),
            ("# Page\n\n### Part", "skips a level"),
            (anchor + "## 🔤 Names\n\n#### Part", "skips a level"),
            (self.NEW, 'put <a id="commands-1"></a>'),  # with the emoji, it becomes #commands
        ):
            with self.subTest(bad):
                problems = heading_problems(bad)
                self.assertEqual(len(problems), 1, problems)
                self.assertIn(said, problems[0])


class Writing(unittest.TestCase):
    """British English and no em dashes, in every page's prose (docs/development/documentation.md)."""

    def test_no_em_dashes_outside_code(self) -> None:
        for page in written_pages():
            for n, line in enumerate(prose(page.read_text(encoding="utf-8")).splitlines(), 1):
                with self.subTest(page=str(page.relative_to(ROOT)), line=n):
                    self.assertNotIn("\u2014", line, "use a colon, a comma, brackets or a new sentence")

    def test_british_spelling_outside_code(self) -> None:
        for page in written_pages():
            found = sorted({m.group(0) for m in AMERICAN.finditer(prose(page.read_text(encoding="utf-8")))})
            with self.subTest(page=str(page.relative_to(ROOT))):
                self.assertEqual(found, [], "use the British spelling: colour, behaviour, organise")

    def test_the_spelling_check_catches_american_words_and_spares_code(self) -> None:
        sample = "We organize the color of `organize` and [NO_COLOR](https://no-color.org/) by behavior.\n"
        self.assertEqual(
            sorted(m.group(0) for m in AMERICAN.finditer(prose(sample))), ["behavior", "color", "organize"]
        )
        self.assertEqual(AMERICAN.findall(prose("Organise the colour and licence.")), [])

    def test_every_pages_main_headings_have_an_emoji_and_keep_their_address(self) -> None:
        for page in written_pages():
            name = page.relative_to(ROOT).as_posix()
            if name.startswith((".github/", ".claude/", ".agents/")):
                continue  # GitHub's templates and the agents' own files keep their headings (documentation.md)
            anchor = name != "AGENTS.md" and "/decisions/" not in name
            with self.subTest(page=name):
                found = heading_problems(page.read_text(encoding="utf-8"), anchor=anchor, readme=name == "README.md")
                self.assertEqual(found, [])

    def test_no_negative_contractions_outside_code_and_quotations(self) -> None:
        for page in written_pages():
            found = sorted({m.group(0) for m in CONTRACTIONS.finditer(prose(page.read_text(encoding="utf-8")))})
            with self.subTest(page=str(page.relative_to(ROOT))):
                self.assertEqual(found, [], "reword it, or use 'cannot', 'is not' or 'never' (GOV.UK)")

    def test_the_contraction_check_catches_negatives_and_spares_the_rest(self) -> None:
        sample = "It doesn't run and can\u2019t stop; you'd've won't. `don't` \"isn't\" stays. It's fine, you'll see.\n"
        self.assertEqual(
            sorted(m.group(0) for m in CONTRACTIONS.finditer(prose(sample))), ["can\u2019t", "doesn't", "won't"]
        )
        self.assertEqual(CONTRACTIONS.findall("They've gone; it should've."), ["They've", "should've"])

    def test_sentences_are_25_words_or_fewer(self) -> None:
        for page in written_pages():
            long = [s for s in sentences(page.read_text(encoding="utf-8")) if words(s) > SENTENCE_WORDS]
            with self.subTest(page=str(page.relative_to(ROOT))):
                self.assertEqual(long, [], f"split sentences over {SENTENCE_WORDS} words (GOV.UK, use clear language)")

    def test_the_sentence_check_counts_words_per_sentence_cell_and_item(self) -> None:
        long = " ".join(["word"] * 26) + "."
        sample = f"| {' '.join(['cell'] * 20)} | Short. |\n- An item. {long}\nRun `a very long command with many words in it` now.\n"
        self.assertEqual([words(s) for s in sentences(sample)], [20, 1, 2, 26, 3])

    def test_the_checks_read_html_as_a_reader_does(self) -> None:
        sample = (
            '<p align="center"><a href="docs/a-b.md">One link</a> &nbsp;·&nbsp; two.<br>Three</p>\n'
            '<picture><source media="(prefers-color-scheme: dark)" srcset="a.svg"><img src="b.svg" alt="A grey bird">'
            "</picture>\n"
        )
        self.assertEqual([words(s) for s in sentences(sample)], [3, 1, 3])
        self.assertEqual(AMERICAN.findall(prose(sample + "Set `color` here.")), [])
        self.assertEqual(AMERICAN.findall(prose(sample.replace("grey", "gray"))), ["gray"])  # alt text is read out

    def test_the_readme_says_what_it_will_not_do_and_what_leaves_before_the_install(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        order = [
            "look-around-first",
            "what-it-will-not-do",
            "what-leaves-your-computer",
            "what-you-need",
            "quick-start",
        ]
        places = [readme.index(f'<a id="{anchor}"></a>') for anchor in order]
        self.assertEqual(places, sorted(places))

    def test_the_readme_is_under_1000_words_that_a_reader_sees(self) -> None:
        # Without its code blocks and what only a screen reader reads out. A code span is one word, as in a sentence.
        readme = re.sub(r"<img [^<>]*>", "", (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertLess(sum(words(s) for s in sentences(readme)), 1000)


class Messages(unittest.TestCase):
    """What the code shows a person keeps the docs' rules: no negative contractions, and the program named right.

    Messages, --help, log lines, alerts, the notes written into your vault and the templates you fill
    in all follow GOV.UK as the docs do (docs/development/documentation.md). A message names the
    program through files.program(), as `./rolecrawl` is wrong for a copy installed with pipx.
    """

    def test_no_message_uses_a_negative_contraction(self) -> None:
        for where, line, text in shipped_messages():
            with self.subTest(where=where, line=line):
                self.assertEqual(CONTRACTIONS.findall(text), [], "reword it: 'never', 'only', 'cannot' (GOV.UK)")

    def test_no_message_hard_codes_the_clone_launcher(self) -> None:
        for where, line, text in shipped_messages():
            with self.subTest(where=where, line=line):
                self.assertNotRegex(text, LAUNCHER, "name the program with files.program()")

    def test_the_message_check_finds_strings_and_spares_docstrings_and_comments(self) -> None:
        sample = (
            '"""A module that doesn\'t matter: ./rolecrawl run."""\n'
            "def main():\n"
            '    """Docstrings aren\'t messages."""\n'
            "    # nor are comments that don't print\n"
            '    print(f"Can\'t find {path}: run ./rolecrawl init")\n'
            "    ui.ok(\"It's fine, you'll see\")\n"
        )
        found = [t for _, t in message_strings(sample)]
        self.assertEqual(found, ["Can't find ", ": run ./rolecrawl init", "It's fine, you'll see"])
        self.assertEqual([CONTRACTIONS.findall(t) for t in found], [["Can't"], [], []])
        self.assertEqual([bool(LAUNCHER.search(t)) for t in found], [False, True, False])
        shown = [t for _, t in message_strings(sample, command=True)]
        self.assertEqual(shown[0], "A module that doesn't matter: ./rolecrawl run.")

    def test_every_exemption_still_matches_a_string_in_the_code(self) -> None:
        for module, start, _why in MESSAGES_EXEMPT:
            source = (files.SHIPPED / module).read_text(encoding="utf-8")
            with self.subTest(module=module, start=start):
                self.assertTrue(any(exempt(module, t) for _, t in message_strings(source)), "remove the exemption")


# The clone's launcher, typed out: right in a clone, wrong for a copy installed with pip or pipx.
LAUNCHER = re.compile(r"\./rolecrawl\b")

# Strings in the code a person never reads as a message: (module, how the string starts, why).
MESSAGES_EXEMPT = (
    ("files.py", "./rolecrawl", "program() itself: the name it gives a clone"),
    ("systems.py", "`./rolecrawl <command>`", "the reference's row on how a clone is typed, which is about a clone"),
    ("verify_claims.py", "haven't|", "NEGATED, a pattern matched against what a CV says, not a message"),
    ("review.py", "anything that isn't their field", "filled into the review prompt, which is for Claude"),
    (
        "schedule.py",
        "ExecStart=/usr/bin/python3 -m rolecrawl watch\n# Started again",
        "a unit file as an earlier version shipped it, kept to recognise it",
    ),
)


def exempt(module: str, text: str) -> bool:
    return any(module == m and text.startswith(start) for m, start, _ in MESSAGES_EXEMPT)


def message_strings(source: str, command: bool = False) -> list[tuple[int, str]]:
    """The string literals in a module's code, with their lines: messages, help, log lines and note text.

    Every literal counts, f-strings' fixed parts included, as a test cannot tell a message from other
    text; the few that are not messages are exempted by name. Docstrings and comments are left out,
    as the docs standard lets them say ./rolecrawl. A command's module docstring is its --help
    description, so with `command` its first paragraph counts too.
    """
    tree = ast.parse(source)
    docs = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    found = [
        (n.lineno, n.col_offset, n.value)
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs
    ]
    out = [(line, text) for line, _, text in sorted(found)]
    if command and (doc := ast.get_docstring(tree, clean=False)):
        out.insert(0, (1, doc.split("\n\n")[0]))
    return out


def shipped_messages() -> list[tuple[str, int, str]]:
    """Every message in the package, and every template you fill in, as (where, line, text)."""
    from rolecrawl import cli

    commands = {f"{module}.py" for module, _, _ in cli.COMMANDS.values()}
    out = []
    for path in sorted(files.SHIPPED.glob("*.py")):
        found = message_strings(path.read_text(encoding="utf-8"), command=path.name in commands)
        out += [(path.name, line, text) for line, text in found if not exempt(path.name, text)]
    for path in sorted((files.SHIPPED / "templates").glob("*")):
        if path.suffix in (".md", ".html"):
            lines = path.read_text(encoding="utf-8").splitlines()
            out += [(f"templates/{path.name}", n, text) for n, text in enumerate(lines, 1)]
    return out


class Kinds(unittest.TestCase):
    """Each page in docs/ says which Diátaxis kind it is, on its first line."""

    def test_every_page_in_docs_declares_one_diataxis_kind(self) -> None:
        for page in DOCS.rglob("*.md"):
            first = page.read_text(encoding="utf-8").splitlines()[0]
            m = re.fullmatch(r"<!-- Diátaxis: ([a-z-]+) -->", first)
            with self.subTest(page=str(page.relative_to(ROOT))):
                self.assertIsNotNone(m, "start the page with <!-- Diátaxis: <kind> -->")
                assert m
                self.assertIn(m.group(1), KINDS)


# The frame that the pages for users share (documentation.md, "The frame of a guide").
MANY_SECTIONS = 10  # from here on, a guide opens with a table of its sections
LONG = 2500  # words from which nobody reads a guide from top to bottom, over ten minutes
WORDS_A_MINUTE = 200
PLACE = re.compile(r"\[Guides\]\(README\.md\) › \[([^\]]+)\]\(README\.md#([a-z-]+)\) · (.+)")


# The reader's own files, and what a how-to says of the place of each where it first names it. A guide for a server is
# about the folders beside compose.yaml, which it names itself.
PLACES = {
    "config.toml": ("~/.config/rolecrawl/", "%APPDATA%\\rolecrawl\\"),
    "Evidence.md": ("`Career`",),
    "Master CV.html": ("`Career`",),
}


def guides() -> list[Path]:
    """The pages for users: those in docs/ itself, without their contents page."""
    return [p for p in sorted(DOCS.glob("*.md")) if p.name != "README.md"]


def unplaced_files(markdown: str) -> list[str]:
    """The reader's own files that a how-to names before it says where they are (documentation.md, "Steps that stand")."""
    if "how-to" not in markdown.partition("\n")[0] or "#on-a-server)" in markdown[:300]:
        return []
    problems, before = [], ""
    named: set[str] = set()
    for part in re.split(r"(?m)^(?=## )", markdown):
        before += part
        for name in PLACES.keys() - named:
            if re.search(rf"(?<!templates/){re.escape(name)}", part):  # that one is the form it starts as
                named.add(name)
                problems += [f"{name} is named without {place}" for place in PLACES[name] if place not in before]
    return sorted(problems)


def typed_as_in_a_clone(markdown: str) -> list[str]:
    """The lines that type `./rolecrawl` where neither they nor their heading speak of a clone."""
    heading, found = "", []
    for line in markdown.splitlines():
        heading = line if re.match(r"#{1,6} ", line) else heading
        if "./rolecrawl" in line and not re.search(r"\bclone\b", f"{heading}\n{line}"):
            found.append(line)
    return found


def frame_problems(markdown: str) -> list[str]:
    """What a guide lacks of the frame: its place and time, a table of many sections, the way on."""
    kind, _, body = markdown.partition("\n")
    count = len(re.findall(r"\S+", outside_code(body)))
    problems = []
    place = PLACE.fullmatch(body.lstrip("\n").split("\n", 1)[0])
    if not place:
        problems.append("its second line says where it is and how long it takes")
    elif count >= LONG and place[3] != "Go to the part you need":
        problems.append("nobody reads a page this long whole: say 'Go to the part you need'")
    elif count < LONG and "tutorial" not in kind:  # a tutorial says how long it takes to do
        m = re.fullmatch(r"(\d+) minutes to read", place[3])
        if not m or abs(int(m[1]) - count / WORDS_A_MINUTE) > 2:
            problems.append(f"at {WORDS_A_MINUTE} words a minute it takes {round(count / WORDS_A_MINUTE)} to read")
    top = body.partition("\n## ")[0]
    sections = [github_slug(words) for words in re.findall(r"(?m)^## \S+ (.+)", outside_code(markdown))]
    if len(sections) >= MANY_SECTIONS and "explanation" not in kind:
        problems += [f"the table at the top leaves out #{s}" for s in sections if f"(#{s})" not in top]
    end = markdown.rstrip("\n").rsplit("\n---\n\n", 1)[-1]
    if end != "[All guides](README.md)":
        problems.append("it ends with a line, then [All guides](README.md) and nothing else")
    return problems


class Guides(unittest.TestCase):
    """The pages for users look alike: one frame, few callouts, and nothing hidden that a link or a reader needs."""

    PAGE = (
        "<!-- Diátaxis: how-to -->\n[Guides](README.md) › [Every day](README.md#every-day) · 1 minutes to read\n\n"
        '# Page\n\nWhat it is for.\n\n<a id="part"></a>\n\n## 🔤 Part\n\nWords.\n\n'
        "---\n\n[All guides](README.md)\n"
    )

    def test_every_guide_has_the_frame(self) -> None:
        for page in guides():
            with self.subTest(page.name):
                self.assertEqual(frame_problems(page.read_text(encoding="utf-8")), [])

    def test_the_frame_check_finds_what_is_missing(self) -> None:
        self.assertEqual(frame_problems(self.PAGE), [])
        parts = "".join(f'<a id="p{n}"></a>\n\n## 🔤 P{n}\n\nWords.\n\n' for n in range(MANY_SECTIONS - 1))
        for bad, said in (
            (self.PAGE.replace("[Guides]", "[Pages]"), "where it is"),
            (self.PAGE.replace("1 minutes", "9 minutes"), "takes 0 to read"),
            (self.PAGE.replace("Words.", "word " * LONG), "Go to the part you need"),
            (self.PAGE.replace('<a id="part">', parts + '<a id="part">').replace("it is", "[p](#p0)"), "#p1"),
            (self.PAGE.replace("---\n\n[All", "[All"), "ends with"),
            (self.PAGE.replace("[All guides]", "**Next:** [Other](other.md) · [All guides]"), "ends with"),
        ):
            with self.subTest(said):
                self.assertIn(said, "\n".join(frame_problems(bad)))

    def test_a_how_to_says_where_your_file_is_when_it_first_names_it(self) -> None:
        for page in guides():
            with self.subTest(page.name):
                self.assertEqual(unplaced_files(page.read_text(encoding="utf-8")), [])

    def test_the_check_of_places_reads_what_comes_before_the_name_and_leaves_a_server_alone(self) -> None:
        both = "`~/.config/rolecrawl/`, or `%APPDATA%\\rolecrawl\\` on Windows"
        for words, said in (
            ("Open `config.toml`.", ["%APPDATA%", "~/.config"]),
            ("Open `config.toml`, in `~/.config/rolecrawl/`.", ["%APPDATA%"]),
            (f"Open `config.toml`, in {both}.", []),
            (f"Settings are in {both}.\n\n## 🔤 Next\n\nOpen `config.toml`.", []),
            ("Open `Evidence.md`.", ["`Career`"]),
        ):
            with self.subTest(words):
                problems = unplaced_files(self.PAGE.replace("Words.", words))
                self.assertEqual(len(problems), len(said), problems)
                for part, problem in zip(said, problems, strict=True):
                    self.assertIn(part, problem)
        server = self.PAGE.replace("[Every day](README.md#every-day)", "[On a server](README.md#on-a-server)")
        self.assertEqual(unplaced_files(server.replace("Words.", "Open `config.toml`.")), [])
        self.assertEqual(
            unplaced_files(self.PAGE.replace("how-to", "reference").replace("Words.", "`Evidence.md`")), []
        )

    def test_a_command_is_typed_as_uv_and_pipx_install_it_unless_the_part_is_about_a_clone(self) -> None:
        for page in [ROOT / "README.md", DOCS / "README.md", *guides()]:
            with self.subTest(page.name):
                self.assertEqual(typed_as_in_a_clone(page.read_text(encoding="utf-8")), [])
        self.assertEqual(typed_as_in_a_clone("## From a clone\n\n```sh\n./rolecrawl init\n```"), [])
        self.assertEqual(
            typed_as_in_a_clone("In a clone, type `./rolecrawl`.\n\nRun `./rolecrawl run`."), ["Run `./rolecrawl run`."]
        )

    def test_the_contents_page_lists_every_guide_in_the_group_that_the_guide_names(self) -> None:
        contents = (DOCS / "README.md").read_text(encoding="utf-8")
        for page in guides():
            with self.subTest(page.name):
                self.assertIn(f"]({page.name})", contents)
                place = PLACE.search(page.read_text(encoding="utf-8"))
                if place:
                    self.assertIn(f"]({page.name})", section(contents, place[1]))
                    self.assertEqual(github_slug(place[1]), place[2])

    def test_nothing_folded_holds_a_heading_or_an_anchor(self) -> None:
        # A link to a place inside a closed part can land on nothing.
        for page in [ROOT / "README.md", DOCS / "README.md", *guides()]:
            text = outside_code(page.read_text(encoding="utf-8"))
            folded = re.findall(r"<details>(.*?)</details>", text, re.S)
            with self.subTest(page.name):
                self.assertEqual(text.count("<details"), len(folded))
                for part in folded:
                    self.assertRegex(part, r"\A\n<summary>[^<\n]+</summary>\n\n")
                    self.assertNotRegex(part, r'(?m)^#{1,6} |<a id="|^> \[!')
                    self.assertNotRegex(part, r"(?m)^\s*(?:\d+\. |```)", "a step to follow is never folded away")

    def test_a_page_has_two_callouts_at_most(self) -> None:
        for page in [DOCS / "README.md", *guides()]:
            found = re.findall(r"(?m)^\s*> \[!(\w+)\]", page.read_text(encoding="utf-8"))
            with self.subTest(page.name):
                self.assertLessEqual(len(found), 2)
                self.assertLessEqual(set(found), {"NOTE", "IMPORTANT", "WARNING"})
        self.assertNotIn("[!", (ROOT / "README.md").read_text(encoding="utf-8"))


# What a person can scan (documentation.md, "Pages that people can scan"). A page to look things up in may be longer.
PAGE_WORDS = {"tutorial": 1200, "how-to": 1200, "explanation": 1500}
PART_WORDS = 150  # between two headings, without the tables of a page to look things up in
LIST_ITEMS = 7
PIECES = {"paragraph": (50, 3), "list item": (25, None), "table cell": (20, None)}  # the most words and sentences
LIST_ITEM = re.compile(r"( *)(?:[-*]|\d+\.) +")


def pieces(markdown: str) -> Iterator[tuple[str, str, int]]:
    """What a page is made of, in its order: headings, paragraphs, list items and table cells, each with its indent.

    Code blocks, comments and pictures are left out, and so is the line that says where the page is.
    """
    text = re.sub(r"(?ms)^\s*(```|~~~).*?^\s*\1", "\n", markdown)
    text = re.sub(r"(?m)^\[Guides\]\(.*$|!\[[^\]]*\]\([^)]*\)|(?s:<!--.*?--!?>)|\[!\w+\]|^> ?", "", text)
    # A line goes on with the one before it, unless it starts something of its own.
    text = re.sub(r"\n(?! *(?:[-*]|\d+\.) | *\||#| *\n|<)", " ", text)
    for line in filter(str.strip, text.splitlines()):
        said = line.strip()
        indent = len(line) - len(line.lstrip())
        if said.startswith("|"):
            yield from (("table cell", cell.strip(), indent) for cell in said.strip("|").split("|"))
        elif item := LIST_ITEM.match(line):
            yield "list item", line[item.end() :], indent
        else:
            yield "heading" if said.startswith("#") else "paragraph", said.lstrip("# "), indent


def scan_problems(markdown: str) -> list[str]:
    """What nobody can take in at a glance: too long a page, part, paragraph, list or table cell."""
    problems = []
    found = re.match(r"<!-- Diátaxis: ([a-z-]+) -->", markdown)
    kind = found[1] if found else ""
    total, part, heading = 0, 0, "the top"
    items: Counter[int] = Counter()  # how many items each open list has, by its indent
    for what, said, indent in [*pieces(markdown), ("heading", "", 0)]:
        count = sum(words(s) for s in sentences(said))
        total += count
        if what == "heading":
            if part > PART_WORDS:
                problems.append(f"the part under {heading} has {part} words, over {PART_WORDS}")
            part, heading = 0, said
            items.clear()
            continue
        if (kind, what) != ("reference", "table cell"):  # you find your row there, and read no other
            part += count
        # An item ends the lists inside the one before it, and anything else ends the lists that are not around it.
        items = Counter({deep: n for deep, n in items.items() if deep < indent + (what == "list item")})
        if what == "list item":
            items[indent] += 1
            if items[indent] == LIST_ITEMS + 1:
                problems.append(f"a list under {heading} has over {LIST_ITEMS} items")
        most, most_sentences = PIECES[what]
        if count > most:
            problems.append(f'the {what} "{said[:40]}" has {count} words, over {most}')
        if most_sentences and len(sentences(said)) > most_sentences:
            problems.append(f'the {what} "{said[:40]}" has {len(sentences(said))} sentences, over {most_sentences}')
    most = PAGE_WORDS.get(kind, total)
    return problems + ([f"the page has {total} words, over {most}"] if total > most else [])


class Scannable(unittest.TestCase):
    """Someone with one question can find its answer in a guide without reading the rest."""

    def test_every_guide_keeps_to_the_limits_or_is_still_on_the_list(self) -> None:
        for page in [DOCS / "README.md", *guides()]:
            with self.subTest(page.name):
                problems = scan_problems(page.read_text(encoding="utf-8"))
                self.assertEqual(problems, [])

    def test_a_card_moves_into_to_draft_and_never_to_to_draft(self) -> None:
        twice = re.compile(r"\bto \W*To (?:add|draft)\b")
        for bad in ("Move it to **To draft**.", "from Shortlisted to To add"):
            self.assertRegex(bad, twice)
        self.assertNotRegex("Move it into **To draft**. It is in To draft. You want to draft.", twice)
        for page in guides():
            with self.subTest(page.name):
                self.assertNotRegex(page.read_text(encoding="utf-8"), twice)

    def test_the_check_finds_what_is_too_long(self) -> None:
        top = "<!-- Diátaxis: how-to -->\n[Guides](README.md) › [A](README.md#a) · 1 minutes to read\n\n# Page\n\n"
        fine = top + "One. Two. Three.\n\n```sh\n" + "word " * 200 + "\n```\n\n| A | B |\n|---|---|\n| c | d |\n"
        self.assertEqual(scan_problems(fine), [])
        parts = "".join(f"## Part {n}\n\n" + "- word word word word\n" * 7 + "\n" for n in range(45))
        loose = "1. Do it.\n\n   ```sh\n   run\n   ```\n\n" * 8
        nested = "- One:\n" + "  - deep\n" * 7 + "- Two:\n" + "  - deep\n" * 7
        self.assertEqual(scan_problems(top + nested), [])
        self.assertEqual(scan_problems(f"{top}Seen.\n\n<!-- {'word ' * 60}\n{'word ' * 60}--!>\n"), [])
        for bad, said in (
            (parts, "the page has"),
            ("\n\n".join(["Word word word word word."] * 31), "the part under Page has 155 words"),
            ("One. Two. Three. Four.", "has 4 sentences"),
            ("Word,\n" * 51, 'the paragraph "Word'),
            ("> [!NOTE]\n> One. Two. Three. Four.", "has 4 sentences"),
            ("- " + "word " * 26, 'the list item "word'),
            ("- one\n" * 8, "a list under Page has over 7 items"),
            (loose, "has over 7 items"),
            ("| A |\n|---|\n| " + "word " * 21 + "|", 'the table cell "word'),
        ):
            with self.subTest(said):
                self.assertIn(said, "\n".join(scan_problems(top + bad)))
        self.assertNotIn("the page", "".join(scan_problems(top.replace("how-to", "reference") + parts)))

    def test_a_long_table_is_fine_only_where_you_look_things_up(self) -> None:
        for kind, said in (("how-to", ["the part under Page has 181 words, over 150"]), ("reference", [])):
            page = f"<!-- Diátaxis: {kind} -->\n# Page\n\n| A |\n|---|\n" + "| word word word word word word |\n" * 30
            with self.subTest(kind):
                self.assertEqual(scan_problems(page), said)


class _Parsed(BaseException):
    """Raised in place of parsing, so a command's main() stops before it does anything."""

    def __init__(self, parser: argparse.ArgumentParser) -> None:
        self.parser = parser


def command_parsers() -> dict[str, argparse.ArgumentParser]:
    """Every command in COMMANDS, with its own parser. Parse with parse_known_args: parse_args only stops here."""
    from rolecrawl import cli, ui

    real = ui.parser

    def capturing(*args: object, **kwargs: object) -> argparse.ArgumentParser:
        parser = real(*args, **kwargs)  # type: ignore[arg-type]

        def stop(*_: object, **__: object) -> None:
            raise _Parsed(parser)

        parser.parse_args = stop  # type: ignore[method-assign,assignment]
        return parser

    out = {}
    for name, (module, function, _) in cli.COMMANDS.items():
        mod = importlib.import_module(f"rolecrawl.{module}")
        with (
            mock.patch.object(ui, "parser", capturing),
            mock.patch.object(mod, "setup_logging", lambda *_: None, create=True),
            mock.patch("sys.argv", [name, "--help"]),
        ):
            try:
                getattr(mod, function)()
            except _Parsed as stopped:
                parsed = stopped.parser
            else:
                raise AssertionError(f"{name} finished without building its parser through ui.parser")
        out[name] = parsed
    return out


def command_options() -> dict[str, set[str]]:
    """Every command in COMMANDS, with the options its --help shows (besides --help itself)."""
    return {
        name: {o for a in parser._actions for o in a.option_strings if o.startswith("--")} - {"--help"}
        for name, parser in command_parsers().items()
    }


COMMANDS_PAGE = DOCS / "commands.md"


def documented_commands(deprecated: bool = False) -> dict[str, set[str]]:
    """Each command that a row of docs/commands.md starts with, with the options its rows give.

    With `deprecated`, the commands in its section "Deprecated commands" instead, which the others leave out.
    """
    table = section(COMMANDS_PAGE.read_text(encoding="utf-8"), "Deprecated commands")
    if not deprecated:
        table = COMMANDS_PAGE.read_text(encoding="utf-8").replace(table, "")
    out: dict[str, set[str]] = {}
    for row in table.splitlines():
        if m := re.match(r"\|\s*`rolecrawl (\w+)", row):
            typed = row.split("|")[1] if deprecated else row  # the other cells name what replaces it
            out.setdefault(m.group(1), set()).update(re.findall(r"(--[a-z][a-z-]*)", typed))
    return out


class CommandsInReference(unittest.TestCase):
    """Every command and option in --help appears in docs/commands.md, and every one there exists."""

    def test_every_command_has_a_row_and_every_row_names_a_command(self) -> None:
        from rolecrawl.cli import DEPRECATED

        self.assertEqual(sorted(documented_commands()), sorted(command_options().keys() - DEPRECATED.keys()))

    def test_every_option_is_documented_and_every_documented_option_exists(self) -> None:
        documented, actual = documented_commands() | documented_commands(deprecated=True), command_options()
        for name, options in actual.items():
            with self.subTest(command=name):
                self.assertEqual(sorted(documented.get(name, set()) - {"--no-color"}), sorted(options))

    def test_every_deprecated_command_has_one_row_with_its_replacement_and_when_it_goes(self) -> None:
        # clig.dev, Future-proofing: say what to type instead. Releases and CI: the next major release removes it.
        from rolecrawl.cli import COMMANDS, DEPRECATED, version

        self.assertEqual(sorted(documented_commands(deprecated=True)), sorted(DEPRECATED))
        table = section(COMMANDS_PAGE.read_text(encoding="utf-8"), "Deprecated commands")
        options = command_options()
        for name, (instead, removed) in DEPRECATED.items():
            with self.subTest(command=name):
                self.assertIn(name, COMMANDS)  # it still runs
                rows = [r for r in table.splitlines() if r.startswith(f"| `rolecrawl {name}")]
                self.assertEqual(len(rows), 1, rows)
                self.assertIn(f"`rolecrawl {instead}", rows[0])
                self.assertIn(f"| {removed} |", rows[0])
                command, *flags = instead.split()
                self.assertLessEqual(set(flags), options[command])  # the replacement exists
                self.assertEqual(int(removed.split(".")[0]), int(version().split(".")[0]) + 1)  # next major

    def test_every_removed_command_is_gone_and_reference_says_what_replaced_it(self) -> None:
        from rolecrawl.cli import COMMANDS, REMOVED

        table = section(COMMANDS_PAGE.read_text(encoding="utf-8"), "Deprecated commands")
        options = command_options()
        for name, instead in REMOVED.items():
            with self.subTest(command=name):
                self.assertNotIn(name, COMMANDS)
                self.assertIn(f"`rolecrawl {name}` was removed", table)
                self.assertIn(f"`rolecrawl {instead}", table)
                command, *flags = instead.split()
                self.assertLessEqual(set(flags), options[command])  # the replacement exists


def add_links_metavar() -> str:
    """How rolecrawl add's --help names the links it takes."""
    from rolecrawl import add, ui

    real = ui.parser
    captured: list[argparse.ArgumentParser] = []

    def capturing(*args: object, **kwargs: object) -> argparse.ArgumentParser:
        parser = real(*args, **kwargs)  # type: ignore[arg-type]
        captured.append(parser)

        def stop(*_: object, **__: object) -> None:
            raise _Parsed(parser)

        parser.parse_args = stop  # type: ignore[method-assign,assignment]
        return parser

    with mock.patch.object(ui, "parser", capturing), contextlib.suppress(_Parsed):
        add.options()
    return next(str(a.metavar) for a in captured[0]._actions if not a.option_strings)


def build_reference() -> Any:
    """scripts/build_reference.py, loaded as a module."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("build", ROOT / "scripts" / "build_reference.py")
    assert spec and spec.loader
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    return build


class LongAndShortOptions(unittest.TestCase):
    """Every option has a full name and a letter, except that a --no-… option has no letter (decision 0031)."""

    def parse(self, parser: argparse.ArgumentParser, *argv: str) -> dict[str, object]:
        """What a command reads from `argv`, or the error it stops with."""
        err = io.StringIO()
        with mock.patch("sys.argv", ["command", *argv]), contextlib.redirect_stderr(err):
            try:
                args, left = parser.parse_known_args(argv)
            except SystemExit as e:
                return {"exit": e.code}
        return {**vars(args), "unknown": left}

    def test_no_option_has_a_letter_only(self) -> None:
        # clig.dev: "Have full-length versions of all flags." A script explains itself with them.
        from rolecrawl import cli, names

        for option in (*cli.GLOBAL_OPTIONS, *names.SHORT, *names.NO_SHORT, *names.EVERY_COMMAND):
            self.assertRegex(option, r"^--[a-z][a-z-]+$")
        for command, parser in command_parsers().items():
            for action in parser._actions:
                if action.option_strings:
                    with self.subTest(command=command, options=action.option_strings):
                        self.assertTrue(any(o.startswith("--") for o in action.option_strings))

    def test_every_option_has_a_letter_unless_it_starts_with_no(self) -> None:
        from rolecrawl import cli, names

        self.assertEqual({"--help", *cli.GLOBAL_OPTIONS}, set(names.EVERY_COMMAND))
        everywhere = {"--version", *names.EVERY_COMMAND}
        options = everywhere.union(*command_options().values())
        self.assertEqual(sorted(names.NO_SHORT), sorted(o for o in options if o.startswith("--no-")))
        self.assertEqual(sorted(names.SHORT), sorted(o for o in options if not o.startswith("--no-")))
        self.assertTrue(all(names.NO_SHORT.values()))
        for command, parser in command_parsers().items():
            for action in parser._actions:
                if action.option_strings:
                    long = action.option_strings[-1]
                    with self.subTest(command=command, option=long):
                        letter = [names.SHORT[long]] if long in names.SHORT else []
                        self.assertEqual(action.option_strings, [*letter, long])

    def test_a_letter_means_one_thing_in_the_whole_program(self) -> None:
        from rolecrawl import names

        letters = list(names.SHORT.values())
        self.assertEqual(sorted(letters), sorted(set(letters)))
        for letter in letters:
            self.assertRegex(letter, r"^-[A-Za-z0-9]$")
        self.assertEqual({"-p", "-u", "-v"} & set(letters), set(), "these mean something else in most tools")

    def test_a_letter_written_beside_a_full_name_in_the_docs_is_its_own(self) -> None:
        from rolecrawl import names

        beside = re.compile(r"`(-\w)(?: [^`]*)?`(?:,| \||,? or| for) `(--[a-z][a-z-]+)")
        found = 0
        for page in example_pages():
            for letter, option in beside.findall(page.read_text(encoding="utf-8")):
                found += 1
                with self.subTest(page=page.name, option=option):
                    self.assertEqual(letter, names.SHORT.get(option))
        self.assertGreater(found, 0, "the pages show no letter beside its name, so this checks nothing")

    def test_no_command_has_both_a_letter_and_its_capital(self) -> None:
        # A slip between -d and -D then stops with an error, and never does something else.
        from rolecrawl import names

        everywhere = {names.SHORT[o] for o in names.EVERY_COMMAND if o in names.SHORT}
        for command, options in command_options().items():
            letters = everywhere | {names.SHORT[o] for o in options if o in names.SHORT}
            with self.subTest(command=command):
                self.assertEqual({c for c in letters if c.isupper() and c.lower() in letters}, set())

    def test_the_options_whose_letter_takes_a_value_are_listed(self) -> None:
        from rolecrawl import names

        actions = [a for p in command_parsers().values() for a in p._actions if a.option_strings]
        taking = {a.option_strings[-1] for a in actions if a.nargs is None}
        self.assertEqual(taking & set(names.SHORT), set(names.WITH_VALUE))

    def test_each_letter_does_what_its_long_form_does(self) -> None:
        from rolecrawl import names

        for command, parser in command_parsers().items():
            needed = [["x"] if a.nargs in (None, "+") else [] for a in parser._actions if not a.option_strings]
            rest = [word for words in needed for word in words]
            for option in command_options()[command] & set(names.SHORT):
                choices = next((a.choices for a in parser._actions if option in a.option_strings), None)
                value = [next(iter(choices or ["5"]))] if option in names.WITH_VALUE else []
                with self.subTest(command=command, option=option):
                    long = self.parse(parser, option, *value, *rest)
                    self.assertNotIn("exit", long)
                    self.assertNotEqual(long, self.parse(parser, *rest))
                    self.assertEqual(self.parse(parser, names.SHORT[option], *value, *rest), long)
                    self.assertEqual(self.parse(parser, names.SHORT[option] + "".join(value), *rest), long)

    def test_long_names_cut_short_still_mean_what_they_did(self) -> None:
        run = command_parsers()["run"]
        for cut, whole in (("--no-rev", "--no-review"), ("--no-d", "--no-discover"), ("--dr", "--dry-run")):
            with self.subTest(cut=cut):
                self.assertEqual(self.parse(run, cut), self.parse(run, whole))
        self.assertEqual(self.parse(run, "--lim=5"), self.parse(run, "--limit", "5"))
        self.assertEqual(self.parse(run, "--no-"), {"exit": 2})  # it could be either

    def test_a_long_name_typed_with_one_hyphen_is_refused_with_the_right_one(self) -> None:
        # -company=Acme must never be read as -c with the company "ompany=Acme", which is fetched and paid for.
        from rolecrawl import names

        for command, parser in command_parsers().items():
            needed = [["x"] if a.nargs in (None, "+") else [] for a in parser._actions if not a.option_strings]
            rest = [word for words in needed for word in words]
            for option in command_options()[command].union(names.EVERY_COMMAND):
                for typed in (option[1:], f"{option[1:]}=5", f"{option[1:-1]}=5", option[1:-1]):
                    err = io.StringIO()
                    with self.subTest(command=command, typed=typed):
                        with (
                            mock.patch("sys.argv", ["command", typed, *rest]),
                            contextlib.redirect_stderr(err),
                            self.assertRaises(SystemExit) as stop,
                        ):
                            parser.parse_known_args([typed, *rest])
                        self.assertEqual(stop.exception.code, 2)
                        self.assertIn(f"Did you mean {option}?", err.getvalue())

    def test_a_value_joined_to_its_letter_and_joined_letters_are_not_refused(self) -> None:
        parsers = command_parsers()
        for command, argv, name, value in (
            ("run", ["-l5"], "limit", 5),
            ("run", ["-nl5"], "limit", 5),
            ("run", ["-ilistings.json"], "source", "listings.json"),
            ("export", ["-oroles.csv"], "output", "roles.csv"),
            ("export", ["-ooutput.csv"], "output", "output.csv"),
            ("add", ["-ttext.txt", "x"], "text", "text.txt"),
            ("add", ["-cCompany", "x"], "company", "Company"),
            ("add", ["x", "--", "-company"], "urls", ["x", "-company"]),
        ):
            with self.subTest(argv=argv):
                self.assertEqual(self.parse(parsers[command], *argv).get(name), value)
        with contextlib.redirect_stdout(io.StringIO()) as out:  # -s and -h, though --show starts the same
            self.assertEqual(self.parse(parsers["schedule"], "-sh"), {"exit": 0})
        self.assertIn("usage:", out.getvalue())


class OneNameForEachAction(unittest.TestCase):
    """Each name a user meets comes from names.py, and every place that shows it agrees (decision 0009)."""

    def test_every_option_of_every_command_has_a_row_or_is_marked_command_line_only(self) -> None:
        from rolecrawl import names

        for command, options in command_options().items():
            rows = {n.option for n in names.NAMES if n.command == command and n.option.startswith("--")}
            marked = set(names.COMMAND_LINE_ONLY.get(command, ()))
            with self.subTest(command=command):
                self.assertEqual(rows & marked, set(), "an option has a row or is command-line only, not both")
                self.assertEqual(sorted(rows | marked), sorted(options))
        self.assertEqual(add_links_metavar(), names.LINK)

    def test_each_option_with_a_card_field_uses_the_word_of_its_label(self) -> None:
        from rolecrawl import names, tracker

        for row in [n for n in names.NAMES if n.field]:
            assert row.field
            with self.subTest(option=row.option, label=row.field.label):
                self.assertIn(row.option.strip("-").lower(), row.field.label.lower().split())
                self.assertIn(row.field.column, tracker.CARD)  # on the card, so Obsidian gives a new card the key
                self.assertEqual(tracker.COLUMN_NAMES[row.field.column], row.field.label)

    def test_an_option_that_starts_work_uses_the_verb_of_that_work_s_command_and_statuses(self) -> None:
        # --draft adds a role at To draft, the column whose cards are drafted (decision 0009). The option is held to
        # the verb that the command, `draft`, and the statuses To draft, Drafting and Draft failed use.
        from rolecrawl import cli, names

        for row in [n for n in names.NAMES if n.field and n.option.startswith("--")]:
            verb = row.option.strip("-")
            with self.subTest(option=row.option):
                self.assertIn(verb, cli.COMMANDS)
                self.assertTrue(any(s.lower().startswith(verb) for s in names.STATUSES), names.STATUSES)

    def test_the_names_and_systems_sections_are_written_from_their_tables(self) -> None:
        build = build_reference()
        for page, text in ((COMMANDS_PAGE, build.commands_text()), (DOCS / "files.md", build.files_text())):
            self.assertEqual(page.read_text(encoding="utf-8"), text, "run python3 scripts/build_reference.py")
        for option in (*build.names.SHORT, *build.names.NO_SHORT):
            self.assertTrue(build.commands_with(option), option)
        for row in build.names.NAMES:
            self.assertIn(row.command, command_options())

    def test_every_label_result_word_and_alert_is_in_reference_in_that_form(self) -> None:
        from rolecrawl import names

        commands = COMMANDS_PAGE.read_text(encoding="utf-8")
        for field in (names.ADVERT, names.DRAFT_WHEN_ADDED):
            self.assertIn(f'"{field.label}"', board_section("Cards you add"))
        for key in (f.key for f in (names.ADVERT, names.DRAFT_WHEN_ADDED, names.WHY_FAILED, names.ADDED_LINK)):
            self.assertIn(f"`{key}`", board_section("Cards you add"))
        for word in names.RESULTS:
            self.assertIn(f"`{word}`", section(commands, "Commands for every day"))
        alerts = section((DOCS / "alerts.md").read_text(encoding="utf-8"), "Every alert")
        for alert in names.ALERTS:
            self.assertIn(f'"{alert[0].upper()}{alert[1:]}"', alerts)

    def test_the_css_classes_are_the_statuses_in_lower_case_with_hyphens(self) -> None:
        from rolecrawl import names, tracker

        css = files.find("templates/job-tracker.css").read_text(encoding="utf-8")
        classes = re.findall(rf"^\.({re.escape(names.STATUS_CLASS)}[\w-]+)\s*\{{", css, re.M)
        self.assertEqual(classes, [names.status_class(s) for s in names.STATUSES])
        # The base's formula makes each class from the status the same way, in Obsidian.
        made = f'{names.STATUS_CLASS}" + note.status.lower().replace(" ", "-")'
        self.assertIn(made, tracker.FORMULAS["status_pill"])
        self.assertEqual(names.status_class("Ready to apply"), "jt-s-ready-to-apply")

    def test_the_watcher_s_help_names_each_column_it_acts_on(self) -> None:
        from rolecrawl import cli, names, watch

        usage = next(line for line in (watch.__doc__ or "").splitlines() if line.strip().endswith("until stopped"))
        for status in names.WATCHED:
            with self.subTest(status=status):
                self.assertIn(status, cli.COMMANDS["watch"][2])
                self.assertIn(status, usage)

    def test_board_alone_is_the_kanban_and_a_job_site_is_always_a_job_board(self) -> None:
        hits = [
            (str(p.relative_to(ROOT)), m.group(0))
            for p in written_pages()
            if "decisions" not in p.parts
            for m in board_words(prose(p.read_text(encoding="utf-8")))
        ]
        hits += [
            (f"{where}:{line}", m.group(0))
            for where, line, text in shipped_messages()
            if not any(where == m and text.startswith(s) for m, s in BOARD_EXEMPT)
            for m in board_words(text)
        ]
        self.assertEqual(hits, [], "write 'job board' for a job site; 'the board' is the tracker's Pipeline view")

    def test_the_board_check_finds_a_job_site_and_spares_the_kanban(self) -> None:
        for bad in (
            "your companies.json now has 3 of the 9 boards",
            "On a job board rolecrawl reads, it reads that board as a run does.",
            "A SmartRecruiters board is skipped.",
            "its board is read through the board's own reader",
            "the board gives the employer's place as London",
        ):
            self.assertTrue(list(board_words(bad)), bad)
        for good in (
            "Drag the card on the board.",
            "Your board has no To add column yet.",
            "Off the board, in Archive/.",
            "A job board rolecrawl reads, and its job boards.",
            "https://boards-api.greenhouse.io/v1/boards/acme",
        ):
            self.assertEqual(list(board_words(good)), [], good)


# "Board" alone is the tracker's Pipeline view, always "the board" or "your board". A job site is "job board" in
# full (decision 0009). So "boards" without "job" is a job site (there is one board), as is "a board" or "that
# board". The job-site sentences that do say "the board" are the word list at the end.
JOB_SITE_BOARD = re.compile(
    r"(?<!\bjob )\bboards\b|(?<!\bjob )(?<!\bthe )(?<!\byour )\bboard\b|\bthe board's (?:own )?reader\b|\bthe board gives\b",
    re.I,
)


# Messages left to a follow-up, each with why.
BOARD_EXEMPT = (
    # A unit file as an earlier version shipped it, kept so an installed copy is still recognised as rolecrawl's.
    ("schedule.py", "[Unit]\nDescription=rolecrawl: act when you move a card on the job search board"),
)


def board_words(text: str) -> list[re.Match[str]]:
    """Each use of "board" for a job site in a message, leaving out addresses, patterns and names in the code."""
    words = " ".join(w for w in text.split() if not re.search(r"[/\\_]|\.\w", w))
    return list(JOB_SITE_BOARD.finditer(words)) if " " in text.strip() else []


# Names retired before they were released (decision 0009), each as a pattern. Decision
# notes keep them in their own history; nothing a user reads, and no string in the code, may bring one back.
RETIRED = {
    "Assess, Assessing, Assess failed": r"\bAssess(ing| failed)?\b",
    "assess_problem": r"\bassess_problem\b",
    "--generate": r"--generate\b(?!-hashes)",
    "the generate property": r"\bnote\.generate\b|\(`generate`\)|\bgenerate:",
    "Generate when added": r"Generate when added",
    "Draft when assessed": r"Draft when assessed",
    "Advert address": r"Advert address",
    "stub card": r"(?i)\bstub cards?\b",
    # The code calls a card you add a stub, in its names; no page or message does, but in a name in backticks.
    "stub": r"(?<![`_.])\bstubs?\b(?![`_(])",
    "the result word tracked": r"`tracked`|\btracked\\t",
}


def code_strings(path: Path, docstrings: bool = True) -> list[str]:
    """Every string literal in a module, but none of its comments, and its docstrings unless told otherwise."""
    import ast

    tree = ast.parse(path.read_text(encoding="utf-8"))
    skip = set()
    if not docstrings:
        for node in ast.walk(tree):
            body = getattr(node, "body", None)
            if isinstance(body, list) and body and isinstance(body[0], ast.Expr):
                skip.add(id(body[0].value))
    return [
        n.value
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in skip
    ]


class RetiredNames(unittest.TestCase):
    """A name retired before release never comes back in the docs or in what the code says."""

    def test_no_retired_name_is_in_a_page_or_a_message(self) -> None:
        places = {
            str(p.relative_to(ROOT)): p.read_text(encoding="utf-8")
            for p in written_pages()
            if "decisions" not in p.parts
        }
        for module in sorted((ROOT / "src" / "rolecrawl").rglob("*.py")):
            places[str(module.relative_to(ROOT))] = "\n".join(code_strings(module))
            # A docstring is for contributors, and the code's own names say stub: only messages are held to it.
            places[f"{module.relative_to(ROOT)} (messages)"] = "\n".join(code_strings(module, docstrings=False))
        css = files.find("templates/job-tracker.css")
        places["templates/job-tracker.css"] = css.read_text(encoding="utf-8")
        for name, pattern in RETIRED.items():
            hits = [
                where
                for where, text in places.items()
                if re.search(pattern, text) and (name != "stub" or not where.endswith(".py"))
            ]
            with self.subTest(name=name):
                self.assertEqual(hits, [])

    def test_the_check_finds_a_retired_name_and_spares_the_new_ones(self) -> None:
        for name, sample in (
            ("Assess, Assessing, Assess failed", "Move the card back to Assess."),
            ("--generate", "rolecrawl add --generate <link>"),
            ("stub card", "A Stub card in Roles/"),
            ("stub", "the stub could not be set to Added"),
            ("the result word tracked", "`tracked` means the tracker has it"),
        ):
            self.assertRegex(sample, RETIRED[name])
        for text in (
            "To add, Adding, Add failed",
            "--draft",
            "draft_when_added: true",
            "`already tracked`",
            "a card you add",
        ):
            self.assertFalse(any(re.search(p, text) for p in RETIRED.values()), text)


def configuration_keys() -> set[str]:
    """The settings docs/configuration.md gives an entry: a row of a Key table, or a paragraph that starts with one."""
    keys: set[str] = set()
    in_table = False
    for line in (DOCS / "configuration.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("| Key "):
            in_table = True
        elif not line.startswith("|"):
            in_table = False
        if in_table and line.startswith("| `"):
            keys.update(re.findall(r"`([a-z][a-z0-9_]*)`", line.split("|")[1]))
        elif m := re.match(r"`([a-z][a-z0-9_]*)` (lists|is|sets)\b", line):
            keys.add(m.group(1))
    return keys


class SettingsInConfiguration(unittest.TestCase):
    def test_every_setting_has_an_entry_and_every_entry_is_a_setting(self) -> None:
        from rolecrawl.settings import SETTINGS

        keys = configuration_keys()
        self.assertEqual(sorted(set(SETTINGS) - keys), [], "settings with no entry in docs/configuration.md")
        self.assertEqual(sorted(keys - set(SETTINGS)), [], "entries in docs/configuration.md for no setting")


class YourFiles(unittest.TestCase):
    """docs/your-files.md is the one place that has every file of the reader's own."""

    def test_every_setting_that_names_a_file_of_yours_is_on_the_page(self) -> None:
        from rolecrawl.settings import SETTINGS

        page = (DOCS / "your-files.md").read_text(encoding="utf-8")
        named = [name for name, s in SETTINGS.items() if s.kind == "path"] + ["writing_guides"]
        self.assertGreater(len(named), 5)
        self.assertEqual([name for name in named if f"`{name}`" not in page], [])


def board_section(heading: str) -> str:
    return section((DOCS / "board-reference.md").read_text(encoding="utf-8"), heading)


class CountriesInReadme(unittest.TestCase):
    def test_the_readme_names_every_country_and_no_other(self) -> None:
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        found = re.search(r"It knows these countries: ([^.]+)\.", text)
        self.assertIsNotNone(found, "the README lists the countries after 'It knows these countries:'")
        named = re.split(r", | and ", found.group(1)) if found else []
        known = [c["short"] for c in places.COUNTRIES.values()]
        self.assertEqual(sorted(n.removeprefix("the ") for n in named), sorted(known))


class BoardInReference(unittest.TestCase):
    """The board's statuses and every role property have their entries in docs/board-reference.md."""

    def test_every_status_is_listed_in_order(self) -> None:
        from rolecrawl.tracker import STATUSES

        listed = re.findall(r"^\|\s*([A-Z][A-Za-z ]+?)\s*\|", board_section("Statuses"), re.M)
        self.assertEqual([s for s in listed if s != "Status"], STATUSES)

    def test_every_role_property_is_listed_in_order_and_nothing_else(self) -> None:
        from rolecrawl.index_note import PROPERTIES

        listed = []
        for row in board_section("Role properties").splitlines():
            cells = row.split("|")
            if row.startswith("|") and len(cells) > 3 and not set(cells[2].strip()) <= set("-"):
                listed += re.findall(r"`([a-z_]+)`", cells[2])  # the Property column, not the Values
        self.assertEqual(listed, PROPERTIES)


def package_names() -> set[str]:
    """Every name defined at the top of a module in the package."""
    names: set[str] = set()
    for info in pkgutil.iter_modules(rolecrawl.__path__):
        if info.name == "__main__":  # importing it runs the command line
            continue
        names |= set(vars(importlib.import_module(f"rolecrawl.{info.name}")))
    return names


# Codex stops reading project instructions at 32 KiB, its default project_doc_max_bytes (OpenAI's AGENTS.md guide).
CODEX_LIMIT = 32 * 1024


def under_codex_limit(text: str) -> bool:
    return len(text.encode("utf-8")) < CODEX_LIMIT


class AgentInstructions(unittest.TestCase):
    """AGENTS.md stays short, and everything it names exists (it is read on every task, so a wrong name misleads)."""

    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    spans: ClassVar[set[str]] = set(re.findall(r"`([^`\n]+)`", agents))

    def test_it_is_under_200_lines(self) -> None:
        self.assertLess(len(self.agents.splitlines()), 200)

    def test_it_is_under_32_kib(self) -> None:
        self.assertTrue(under_codex_limit(self.agents), f"{len(self.agents.encode('utf-8'))} bytes")

    def test_the_size_check_fails_a_file_of_32_kib(self) -> None:
        self.assertFalse(under_codex_limit("x" * CODEX_LIMIT))
        self.assertFalse(under_codex_limit("é" * (CODEX_LIMIT // 2)))  # bytes, not characters
        self.assertTrue(under_codex_limit("x" * (CODEX_LIMIT - 1)))

    def test_every_file_and_folder_it_names_exists(self) -> None:
        historical = {"state/", "runs/"}  # the folders older versions used, named so init's move is explained
        where = (ROOT, ROOT / "scripts", ROOT / "src" / "rolecrawl", ROOT / "src" / "rolecrawl" / "data")
        for span in self.spans - historical:
            if re.fullmatch(r"\.?[\w.-]+(/[\w.-]+)*/?", span) and (
                "/" in span or re.search(r"\.(py|md|toml|json|sh|ya?ml)$", span)
            ):
                with self.subTest(path=span):
                    self.assertTrue(any((base / span).exists() for base in where), "no such file or folder")

    def test_every_command_it_names_exists(self) -> None:
        from rolecrawl import cli

        for span in self.spans:
            for name in re.findall(r"\./rolecrawl (\w+)", span):
                with self.subTest(command=span):
                    self.assertIn(name, cli.COMMANDS)
            for script in re.findall(r"python3 (scripts/\S+\.py)", span):
                with self.subTest(script=script):
                    self.assertTrue((ROOT / script).is_file())
            for test in re.findall(r"\b(tests\.test_\w+)\.(\w+)", span):
                with self.subTest(test=span):
                    self.assertTrue(hasattr(importlib.import_module(test[0]), test[1]))

    def test_every_function_setting_test_and_table_it_names_exists(self) -> None:
        from rolecrawl.settings import SETTINGS
        from tests.support import CFG

        defined = package_names()
        words = {"snake_case"}  # named as a convention, not as a thing in the code
        for span in self.spans:
            # A test first, as Class.test_name: it has the shape of module.attr too, and no module of that name.
            if m := re.fullmatch(r"([A-Z]\w+)\.(test_\w+)", span):
                with self.subTest(test=span):
                    found = [
                        p
                        for p in (ROOT / "tests").glob("test_*.py")
                        if f"class {m.group(1)}(" in p.read_text(encoding="utf-8")
                    ]
                    self.assertTrue(
                        found and f"def {m.group(2)}(" in found[0].read_text(encoding="utf-8"), "no such test"
                    )
            elif (m := re.fullmatch(r"(\w+)\.(\w+)(\(.*\))?", span)) and m.group(2) not in ("py", "md", "toml", "json"):
                module, attr = m.group(1), m.group(2)
                with self.subTest(name=span):
                    if module == "rolecrawl":
                        self.assertTrue((ROOT / "src" / "rolecrawl" / f"{attr}.py").is_file(), "no such module")
                    elif module == "sys":
                        self.assertTrue(hasattr(__import__("sys"), attr))
                    else:
                        self.assertTrue((ROOT / "src" / "rolecrawl" / f"{module}.py").is_file(), "no such module")
                        self.assertTrue(hasattr(importlib.import_module(f"rolecrawl.{module}"), attr))
            elif re.fullmatch(r"[A-Z][A-Z_]{3,}", span) and not span.startswith("ROLECRAWL_"):
                with self.subTest(name=span):
                    self.assertIn(span, defined)
            elif re.fullmatch(r"[a-z][a-z0-9]*(_[a-z0-9]+)+", span) and span not in words:
                # A function, a setting, or one of the paths config() adds to the settings.
                with self.subTest(name=span):
                    self.assertIn(span, defined | set(SETTINGS) | set(CFG), "no function, setting or path of that name")


class TestNames(unittest.TestCase):
    """Each test is named after the behaviour it checks, as a sentence (AGENTS.md's Conventions)."""

    def test_every_test_name_is_a_sentence_of_at_least_four_words(self) -> None:
        import ast

        # Four words is the least a behaviour takes ("no_pay_is_none"); a topic ("golden_cases") is fewer.
        short = [
            f"{path.name}: {node.name}"
            for path in sorted((ROOT / "tests").glob("test_*.py"))
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name.startswith("test_")
            and len(node.name.removeprefix("test_").split("_")) < 4
        ]
        self.assertEqual(short, [], "name these after what they check, as a sentence")


# The pages whose rules name the function or table that enforces them (decision 0015).
RULE_PAGES = (
    DOCS / "development" / "threat-model.md",
    DOCS / "development" / "standards.md",
    ROOT / "SECURITY.md",
    *sorted((DOCS / "development" / "checklists").glob("*.md")),
)

# A span is a name in the package when it reads module.name or module.Class.name, with brackets after it or none.
PACKAGE_NAME = re.compile(r"(\w+)\.(\w+)(?:\.(\w+))?(?:\(.*\))?")
# The suffixes a file in the docs ends in. A span such as `watch.log` names a file, so it is skipped, even
# though draft.log is also a function: a missed name is better than a false finding (decision 0015).
EXTENSIONS = {"py", "md", "toml", "json", "sh", "txt", "yml", "yaml", "html", "css", "cfg", "ini", "lock", "log", "pdf"}


def top_level_names(source: str) -> dict[str, set[str] | None]:
    """What a module defines at its top level, read from its syntax tree: each class with its members, else None.

    A name it only imports is left out. A class's members are its methods, its class attributes and the
    attributes its methods assign to self.
    """
    out: dict[str, set[str] | None] = {}
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out[node.name] = None
        elif isinstance(node, ast.ClassDef):
            members = {t.id for n in node.body for t in assigned(n) if isinstance(t, ast.Name)}
            members |= {n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
            members |= {
                t.attr
                for n in ast.walk(node)
                for t in assigned(n)
                if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self"
            }
            out[node.name] = members
        else:
            out |= {t.id: None for t in assigned(node) if isinstance(t, ast.Name)}
    return out


def assigned(node: ast.AST) -> list[ast.expr]:
    """The targets a statement assigns to, with tuples unpacked."""
    if isinstance(node, ast.Assign):
        targets = list(node.targets)
    elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        targets = [node.target]
    else:
        return []
    out: list[ast.expr] = []
    while targets:
        t = targets.pop()
        if isinstance(t, (ast.Tuple, ast.List)):
            targets += t.elts
        elif isinstance(t, ast.Starred):
            targets.append(t.value)
        else:
            out.append(t)
    return out


def stale_names(text: str, modules: dict[str, str]) -> list[str]:
    """Each span in code font naming module.name or module.Class.name that the module's source does not define.

    `modules` maps each module's name to its source. A span whose first part is no module there, or
    whose name is a file extension, is not a name in the package, so it is skipped.
    """
    stale = []
    for span in sorted(set(re.findall(r"`([^`\n]+)`", text))):
        m = PACKAGE_NAME.fullmatch(span)
        if not m or m.group(1) not in modules or m.group(2) in EXTENSIONS:
            continue
        module, name, member = m.groups()
        defined = top_level_names(modules[module])
        if name not in defined or (member is not None and member not in (defined[name] or set())):
            stale.append(span)
    return stale


def package_sources() -> dict[str, str]:
    """Each module in src/rolecrawl/, by name, with its source."""
    return {p.stem: p.read_text(encoding="utf-8") for p in sorted(files.SHIPPED.glob("*.py"))}


class NamesInTheRules(unittest.TestCase):
    """Every function, table or class a rule names as its enforcer exists, so a mitigation cannot go stale."""

    def test_every_name_in_the_rule_pages_is_defined_in_its_module(self) -> None:
        modules = package_sources()
        for page in RULE_PAGES:
            with self.subTest(page=str(page.relative_to(ROOT))):
                self.assertEqual(stale_names(page.read_text(encoding="utf-8"), modules), [], "no such name")

    def test_the_name_check_catches_a_gone_name_and_spares_the_rest(self) -> None:
        modules = {
            "run": "def reachable(): ...\n",
            "roles": "from .files import UNSAFE\n",
            "files": "UNSAFE = 1\nA, (B, *C) = 1, (2, 3)\n",
            "watch": (
                "class Watcher:\n    POOL = 1\n    def add_pool(self):\n        self.queue = []\n"
                "    def other(self): self.cards, self.n = [], 0\n"
            ),
            "gate": "x: int = 1\n",
        }
        bad = "`run.network_up` and `roles.UNSAFE()` and `watch.Watcher.gone` and `files.UNSAFE.x`"
        self.assertEqual(
            stale_names(bad, modules), ["files.UNSAFE.x", "roles.UNSAFE()", "run.network_up", "watch.Watcher.gone"]
        )
        good = (
            "`run.reachable` `files.UNSAFE` `files.C` `watch.Watcher.add_pool(card)` `watch.Watcher.POOL` "
            "`watch.Watcher.queue` `watch.Watcher.n` `gate.x` `gate.py` `watch.log` `packages.find` `urllib.request.urlopen`"
        )
        self.assertEqual(stale_names(good, modules), [])


def example_command_problems(markdown: str, options: dict[str, set[str]]) -> list[str]:
    """Each line of a sh block that runs rolecrawl with a command or an option it does not have.

    `options` maps each command to its long options, as command_options() gives them. Only blocks marked sh
    are read. Each line is read on its own, after its indent and a `$ ` prompt, and only up to the first
    #, |, && or ;. A short option such as -n is a problem too: an example uses the long form (decision 0031).
    """
    problems = []
    for block in re.findall(r"(?ms)^\s*```sh[ \t]*\n(.*?)^\s*```", markdown):
        for raw in block.splitlines():
            line = raw.strip().removeprefix("$ ")
            if not re.match(r"(?:\./)?rolecrawl ", line):
                continue
            words = re.split(r"#|\||&&|;", line, maxsplit=1)[0].split()[1:]
            if not words or words in (["--help"], ["--version"]):
                continue
            command, given = words[0], {w.split("=", 1)[0] for w in words[1:] if w.startswith("--")}
            if command not in options:
                problems.append(f"{line}: no command {command}")
            elif unknown := sorted(given - options[command] - {"--help"}):
                problems.append(f"{line}: {command} has no {', '.join(unknown)}")
            if short := [w for w in words[1:] if re.match(r"-[A-Za-z0-9]", w)]:
                problems.append(f"{line}: use the long form of {', '.join(short)}")
    return problems


def example_pages() -> list[Path]:
    """The README and every page in docs/ but the design notes, which are kept as they were accepted."""
    return [ROOT / "README.md", *sorted(p for p in DOCS.rglob("*.md") if "decisions" not in p.parts)]


class ExampleCommands(unittest.TestCase):
    """Every rolecrawl command in a sh block of the docs names a command and options that exist."""

    def test_every_example_command_names_a_command_and_options_it_has(self) -> None:
        options = command_options()
        for page in example_pages():
            with self.subTest(page=str(page.relative_to(ROOT))):
                self.assertEqual(example_command_problems(page.read_text(encoding="utf-8"), options), [])

    def test_the_example_check_catches_a_short_form(self) -> None:
        sample = "```sh\n./rolecrawl run -n --limit 5\n./rolecrawl add - < links.txt\n```\n"
        problems = example_command_problems(sample, {"run": {"--dry-run", "--limit"}, "add": set()})
        self.assertEqual(problems, ["./rolecrawl run -n --limit 5: use the long form of -n"])

    def test_the_example_check_catches_a_gone_option_and_reads_only_sh_blocks(self) -> None:
        options = {"run": {"--dry-run"}, "add": {"--draft"}}
        sample = (
            "Run `./rolecrawl run --gone` here.\n\n"
            "```sh\n"
            "./rolecrawl run --dry-run --gone\n"
            "  $ rolecrawl nothing\n"
            "./rolecrawl add --draft=yes <link>  # --gone is only a comment\n"
            "./rolecrawl run --help | less --gone && ./rolecrawl add\n"
            "./rolecrawl\n"
            "rolecrawl --version\n"
            "pipx install rolecrawl --gone\n"
            "```\n\n"
            "```\n./rolecrawl run --gone\n```\n\n"
            "```toml\nrolecrawl = '--gone'\n```\n"
        )
        self.assertEqual(
            example_command_problems(sample, options),
            ["./rolecrawl run --dry-run --gone: run has no --gone", "rolecrawl nothing: no command nothing"],
        )
