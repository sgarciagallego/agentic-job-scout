"""Tests for publish.py: the role notes written to the tracker."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from agentic_job_scout.pay import pay
from agentic_job_scout.publish import PROPERTIES, frontmatter_block, write_note

from .support import CFG, listing


class NoteWithResearch(unittest.TestCase):
    def test_research_goes_in_the_first_write(self) -> None:
        verdict = {
            "decision": "include",
            "skills_fit": "High",
            "mission": "Low",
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
            research={"stands_for": "Good widgets.", "sources": ["https://example.org"]},
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = write_note(job, CFG | {"roles_dir": Path(tmp)})
            assert path is not None
            text = path.read_text()
            research = (path.parent / "Research.md").read_text()
        self.assertIn("research: true", text)
        self.assertIn("## Overview", research)
        self.assertIn("- **Mission:** Good widgets.", research)
        self.assertIn("- **Red flags:** Not found", research)


class NoteProperties(unittest.TestCase):
    def test_written_note_is_in_standard_form(self) -> None:
        verdict = {
            "decision": "include",
            "skills_fit": "Medium",
            "mission": "Low",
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
        self.assertEqual(siblings, ["Ad.md", "Application Documents.md", "Index.md", "Research.md"])
        self.assertIn("We use React and TypeScript.", ad)
        self.assertTrue(ad.rstrip().endswith("copied " + __import__("agentic_job_scout.common").common.today() + "."))
        self.assertIn("(https://example.com/1)", ad)
        keys = [ln.split(":")[0] for ln in text.split("\n---\n")[0].splitlines()[1:] if not ln.startswith("  ")]
        self.assertEqual(keys, PROPERTIES)
        for line in [
            'company: "Rare Candy"',
            'remote: "Worldwide"',
            "pay_min: 50000",
            "pay_max: 80000",
            'pay_basis: "Advertised"',
            "research: false",
            "posted: 2026-12-01",
            "# Rare Candy: Frontend Engineer",
            "## Eligibility and pay",
            "- **Note:** No country stated.",
        ]:
            self.assertIn(line, text)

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
