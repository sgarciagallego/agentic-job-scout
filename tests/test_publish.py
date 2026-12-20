"""Tests for publish.py: the role notes written to the tracker."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from rolecrawl.pay import pay
from rolecrawl.publish import PROPERTIES, frontmatter_block, write_note

from .support import CFG, listing


class NoteWithResearch(unittest.TestCase):
    def test_research_goes_in_the_first_write(self) -> None:
        verdict = {
            "decision": "include",
            "skills_fit": "High",
            "values": "Low",
            "values_why": "The advert says nothing that matches.",
            "company_name": "Acme",
            "remote": "UK",
            "employment": "Not stated",
            "eligibility_note": "",
            "what_they_do": "Widgets.",
            "reason": "React.",
            "gaps": "",
            "confidence": "High",
            "needs_check": False,
            "would_change": "",
        }
        job = listing(
            co="acme",
            verdict=verdict,
            age=1,
            date="2026-12-01",
            pay_info=pay(listing(pay="£70,000"), [], None),
            research={
                "stands_for": "Good widgets.",
                "values_fit": "High",
                "values_why": "Open source, which matters to you.",
                "sources": ["https://example.org"],
            },
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = write_note(job, CFG | {"roles_dir": Path(tmp)})
            assert path is not None
            text = path.read_text()
            company = (path.parent / "Company.md").read_text()
        self.assertIn("## Mission\n\nGood widgets.", company)
        self.assertIn("## Red flags\n\nNot found", company)
        self.assertIn("## Sources\n\n- https://example.org", company)
        self.assertIn('depth: "light"', company)
        # The research has read the company's own pages, so its values rating replaces the review's.
        self.assertIn('values: "High"', text)
        self.assertIn("- **Values (High):** Open source, which matters to you.", text)


class NoteProperties(unittest.TestCase):
    def test_written_note_is_in_standard_form(self) -> None:
        verdict = {
            "decision": "include",
            "skills_fit": "Medium",
            "values": "Medium",
            "values_why": "Matches mentoring.",
            "location": "Remote, worldwide",
            "closes": "2027-01-15",
            "open_to_home": "Not stated",
            "company_name": "Rare Candy",
            "remote": "Worldwide",
            "employment": "Not stated",
            "eligibility_note": "No country stated.",
            "what_they_do": "Games.",
            "reason": "React core.",
            "gaps": "",
            "confidence": "Medium",
            "needs_check": True,
            "would_change": "",
        }
        job = listing(
            co="rarecandy",
            verdict=verdict,
            years=3,
            age=5,
            date="2026-12-01",
            pay_info=pay(listing(pay="£50,000 - £80,000"), [], None),
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = write_note(job, CFG | {"roles_dir": Path(tmp)})
            assert path is not None
            text = path.read_text()
            siblings = sorted(p.name for p in path.parent.iterdir())
            ad = (path.parent / "Ad.md").read_text()
        self.assertEqual(path.parent.name, "Rare Candy, Frontend Engineer - Worldwide")
        self.assertEqual(siblings, ["Ad.md", "Application.md", "Company.md", "Index.md"])
        self.assertTrue(ad.rstrip().endswith("We use React and TypeScript. Fully remote within the UK."))
        self.assertIn('advert: "https://example.com/1"', ad)
        self.assertIn("copied: " + __import__("rolecrawl.common").common.today(), ad)
        self.assertNotIn("**Location:**", ad)  # where and what it pays are Index's properties, said once
        keys = [ln.split(":")[0] for ln in text.split("\n---\n")[0].splitlines()[1:] if not ln.startswith("  ")]
        self.assertEqual(keys, PROPERTIES)
        for line in [
            'company: "Rare Candy"',
            'location: "Remote, worldwide"',
            'skills: "Medium"',
            'values: "Medium"',
            "closes: 2027-01-15",
            "pay_min: 50000",
            "pay_max: 80000",
            'pay_basis: "Advertised"',
            "research: false",
            "posted: 2026-12-01",
            "# Rare Candy: Frontend Engineer",
            "- **Terms:** No country stated.",
            "- **Location:** the advert doesn't say which countries it's open to. Confirm before applying.",
            "- **Skills (Medium):** React core.",
            "- **Values (Medium):** Matches mentoring.",
        ]:
            self.assertIn(line, text)
        headings = [ln[3:] for ln in text.splitlines() if ln.startswith("## ")]
        self.assertEqual(headings, ["Summary", "Fit", "Gaps", "Before you apply", "My notes"])

    def test_every_property_in_order_with_standard_formats(self) -> None:
        lines = frontmatter_block(
            {"company": "Rare Candy", "pay_min": 50000, "needs_check": True, "found": "2026-12-18"}
        )
        keys = [ln.split(":")[0] for ln in lines[1:-2] if not ln.startswith("  ")]
        self.assertEqual(keys, PROPERTIES)
        self.assertIn('company: "Rare Candy"', lines)
        self.assertIn("pay_min: 50000", lines)
        self.assertIn("pay_max:", lines)
        self.assertIn("needs_check: true", lines)
        self.assertIn("found: 2026-12-18", lines)
        self.assertEqual(lines[-3:], ["  - job-role", "---", ""])
