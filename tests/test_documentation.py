"""Tests for the documentation: every link reaches a real file and heading."""

from __future__ import annotations

import re
import unittest

from rolecrawl import files

ROOT = files.ROOT


def anchors(markdown: str) -> set[str]:
    """The fragment each heading and explicit anchor in a Markdown file can be linked by, as GitHub makes them."""
    out = set(re.findall(r'<a id="([^"]+)"', markdown))
    for line in markdown.splitlines():
        if m := re.match(r"#{1,6} (.+)", line):
            text = re.sub(r"[`*]", "", m.group(1)).strip().lower()
            out.add(re.sub(r"[^\w\- ]", "", text).strip().replace(" ", "-"))
    return out


class Links(unittest.TestCase):
    def test_every_link_in_the_docs_reaches_a_file_and_a_heading_that_exist(self) -> None:
        pages = [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md")]
        for page in pages:
            text = page.read_text()
            for m in re.finditer(r"\]\((?!https?:|mailto:)([^)\s]+)\)", text):
                target = m.group(1).strip("<>")
                path, _, fragment = target.partition("#")
                dest = (page.parent / path).resolve() if path else page.resolve()
                with self.subTest(page=page.name, link=target):
                    self.assertTrue(dest.exists(), "no such file")
                    if fragment and dest.suffix == ".md":
                        self.assertIn(fragment, anchors(dest.read_text()), "no such heading")
