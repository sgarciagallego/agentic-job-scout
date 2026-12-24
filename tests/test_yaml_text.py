"""Tests for yaml_text.py: a property you typed is read whole in each form YAML allows, or said to be unread."""

from __future__ import annotations

import unittest

from rolecrawl import yaml_text


def read(value: str, after: str = "role: x") -> str | None:
    """`motivation` as read from a note whose property is written as `value`, with another property below it."""
    return yaml_text.read(f"---\ncompany: Acme\nmotivation:{value}\n{after}\n---\n\nmotivation: body\n", "motivation")


class ReadingWhatYouTyped(unittest.TestCase):
    """A sentence comes back on one line, whole. What cannot be read for certain is None, never empty."""

    def test_a_sentence_reads_the_same_in_every_form(self) -> None:
        for value in (
            " My sister reads braille.",
            " My sister\n  reads\n\n    braille.",
            "\n  My sister\n  reads braille.",
            "\n\n  # why\n  My sister reads braille. # true",
            ' "My sister reads braille."',
            ' "My sister\n  reads braille." # true',
            '\n  "My sister\n\n  reads braille."',
            ' "My sister re\\\n  ads\\\n  \\ braille."',
            ' "My\\x20sister\\_reads\\tbraille."',
            " 'My sister\n  reads braille.'",
            " |\n  My sister\n  reads braille.",
            " |2-\n  My sister reads braille.",
            " >+\n  My sister\n\n  reads braille.\n",
            " >- # why\n  My sister reads braille.",
            "\n  >-\n    My sister reads braille.",
            "\n  - My sister\n    reads braille.",
            "\n- My sister reads braille.",
            "\n- My sister reads braille.\n\n# why, at the margin\n# and more",
        ):
            with self.subTest(value):
                said = read(value)
                self.assertIsNotNone(said)
                self.assertEqual(" ".join((said or "").split()), "My sister reads braille.")

    def test_it_reads_the_same_with_windows_line_ends_and_as_the_last_property(self) -> None:
        text = "---\r\nmotivation: My sister\r\n  reads braille.\r\n---\r\n"
        self.assertEqual(yaml_text.read(text, "motivation"), "My sister reads braille.")

    def test_quotes_and_hashes_inside_a_sentence_are_kept(self) -> None:
        for value, said in (
            (" 'It''s\n  C# I like'", "It's C# I like"),
            (' "They say \\"open\\"\n  and # mean it"', 'They say "open" and # mean it'),
            (" |\n  # one\n  key: two", "# one key: two"),
            (" One thing: the team", "One thing: the team"),
            (' "\\ud83d\\ude00 \\U0001F600"', "\U0001f600 \U0001f600"),
        ):
            self.assertEqual(read(value), said)

    def test_nothing_null_a_tilde_and_a_comment_alone_are_empty(self) -> None:
        for value in (
            "",
            " ",
            " null",
            " ~",
            " Null # later",
            " []",
            ' ""',
            " ''",
            " |-",
            " # later",
            "\n  null",
            "\n  -",
        ):
            with self.subTest(value):
                self.assertEqual(read(value), "")
        self.assertEqual(yaml_text.read("---\nrole: x\n---\n", "motivation"), "")
        self.assertEqual(read(' "null"'), "null")

    def test_the_names_of_the_properties_are_those_at_the_margin(self) -> None:
        note = """---
company: Acme
"why now": |
  because: of this
people:
- Ana: 1
  - Li
a:b: c
empty:
# not: one
---

body: text
"""
        self.assertEqual(yaml_text.keys(note), ["company", '"why now"', "people", "a:b", "empty"])
        for name, said in (('"why now"', "because: of this"), ("a:b", "c"), ("empty", "")):
            self.assertEqual(yaml_text.read(note, name), said)

    def test_a_property_is_empty_only_when_nothing_of_yours_stands_beside_it(self) -> None:
        for value in ("", " ", ' ""', " ''", " null", " ~"):
            with self.subTest(value):
                self.assertTrue(yaml_text.is_empty(f"---\napplied:{value}\nrole: x\n---\n", "applied"))
        self.assertTrue(yaml_text.is_empty("---\nrole: x\n---\napplied: in the text\n", "applied"))
        for value in (
            " 2026-12-09",
            " # ask Sam",
            "\n  2026-12-09",
            "\n  # ask Sam",
            "\napplied: 2026-12-09",
            " {a: b}",
        ):
            with self.subTest(value):
                self.assertFalse(yaml_text.is_empty(f"---\napplied:{value}\nrole: x\n---\n", "applied"))

    def test_a_form_that_cannot_be_read_for_certain_is_none(self) -> None:
        for value in (
            " {why: braille}",
            " [braille, sister]",
            " &why braille",
            " *why",
            " !!str braille",
            " @braille",
            "\n  why: braille",
            "\n  - why: braille\n  - [a]",
            ' "never closed',
            " 'never closed\n  at all",
            ' "Great" is what they say',
            ' "no such \\q escape"',
            ' "past the last \\UFFFFFFFF character"',
            " My sister # reads\n  braille.",
            " My sister\nreads braille.",
            "\n  - My sister\n# why, at the margin\n  - reads braille",
            "\n- My sister\n\n# why, at the margin\n# and more\n- reads braille",
            "\n# why, at the margin\n  My sister reads braille",
            " once\nmotivation: twice",
            " |x\n  braille",
        ):
            with self.subTest(value):
                self.assertIsNone(read(value))
