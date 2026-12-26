"""Tests for restructure.py: older role folders brought to the current layout without losing anything."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import files, restructure, roles, ui

from .support import CFG

INDEX = """---
company: "Acme"
role: "Frontend Engineer"
advert: "https://example.com/1"
source: "ashby"
remote: "Unclear"
employment: "Not stated"
skills_fit: "Medium"
mission: "Low"
status: Applied
posted: 2026-12-01
tags:
  - job-role
---

# Acme: Frontend Engineer

## Eligibility and pay

- **Listed as:** Remote (Remote)
- **Note:** A London visit each month.
- **Pay:** Stated in the advert.

## What they do

Widgets for schools.

## Why it fits

React is the core of the job.

## Gaps and notes

GraphQL, not evidenced; leading a team

## Check before applying

Whether applicants in the UK are accepted; whether it is permanent.

## Cover letter

- My own point about widgets.

## In this folder

- [[J/Roles/Acme, Frontend Engineer/Research|Company research]]
"""
AD = """---
tags:
  - job-advert
---

# Acme: Frontend Engineer

- **Location:** Remote (Remote)
- **Pay:** £70,000

---

We build widgets.

---

Not a rule, part of the advert.

---

Source: [ashby](https://example.com/1), copied 2026-12-18.
"""
RESEARCH = """---
tags:
  - job-research
---

# Acme, Frontend Engineer: company research

## Overview

Researched 2026-12-18 by Claude with web search. Check anything you'll rely on.

- **What they stand for:** Widgets for every school.
- **Recent news:** - Raised a seed round.
- Opened a Leeds office.
- **Red flags:** Not found

Sources:

- https://example.org/about

<!-- deep research -->

## In depth

Researched 2026-12-20 by Claude with web search. Check anything you'll rely on, and confirm the reasons to want the job before they're used.

### The company

A longer profile of Acme.

### Who to address

Not named in the advert.

### Tone

Informal: "come and build with us".

### Questions to ask them

How big is the team?

### Sources

- https://example.org/blog
"""


class OlderRoleFolders(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        vault = Path(self.tmp.name) / "vault"
        self.backups = Path(self.tmp.name) / "backups"  # outside the vault, as the real one is
        self.folder = vault / "J" / "Roles" / "Acme, Frontend Engineer"
        self.folder.mkdir(parents=True)
        for name, text in (("Index", INDEX), ("Ad", AD), ("Research", RESEARCH), ("Application Documents", "old")):
            (self.folder / f"{name}.md").write_text(text, encoding="utf-8")
        (vault / "Daily.md").write_text("[[J/Roles/Acme, Frontend Engineer/Research|Acme research]]", encoding="utf-8")
        self.vault = vault
        self.cfg = CFG | {
            "vault": str(vault),
            "roles_dir": vault / "J" / "Roles",
            "roles_folder": "J/Roles",
            "apps_dir": None,
        }

    def convert(self) -> dict[str, str]:
        with mock.patch.object(restructure, "BACKUPS", self.backups):
            self.backup, self.converted, self.relinked = restructure.apply(self.cfg)
        return {p.stem: p.read_text(encoding="utf-8") for p in self.folder.glob("*.md")}

    def test_the_folder_ends_with_the_four_current_notes_and_a_backup_of_the_old_ones(self) -> None:
        self.assertEqual([d.name for d in restructure.pending(self.cfg)], ["Acme, Frontend Engineer"])
        notes = self.convert()
        self.assertEqual(sorted(notes), ["Ad", "Application", "Company", "Index"])
        assert self.backup is not None
        self.assertEqual(
            (self.backup / "Roles" / self.folder.name / "Research.md").read_text(encoding="utf-8"), RESEARCH
        )
        self.assertEqual(restructure.pending(self.cfg), [])

    def test_a_title_in_an_older_note_is_carried_across_and_none_is_made_up(self) -> None:
        self.assertIn("\n# Acme: Frontend Engineer\n", self.convert()["Index"])
        for name in ("Company", "Application"):
            self.assertNotRegex((self.folder / f"{name}.md").read_text(encoding="utf-8"), r"(?m)^# ")

    def test_index_properties_are_renamed_and_your_own_values_kept_as_typed(self) -> None:
        index = self.convert()["Index"]
        head = index.split("\n---\n")[0]
        for line in ['skills: "Medium"', 'location: "Remote, country not stated"', "values:", "closes:"]:
            self.assertIn(line, head.splitlines())
        self.assertIn("status: Applied", head)  # typed in Obsidian without quotes: left exactly so
        for gone in ("skills_fit", "remote:", "mission"):
            self.assertNotIn(gone, head)

    def test_index_body_has_the_fixed_sections_with_each_fact_once(self) -> None:
        index = self.convert()["Index"]
        headings = [ln[3:] for ln in index.splitlines() if ln.startswith("## ")]
        self.assertEqual(headings, ["Summary", "Fit", "Before you apply", "My notes"])
        self.assertIn("## Summary\n\nWidgets for schools.", index)
        self.assertIn("- **Skills (Medium):** React is the core of the job.", index)
        self.assertIn("- **Gap:** GraphQL, not evidenced.\n- **Gap:** leading a team.", index)
        self.assertIn("- **Terms:** A London visit each month.", index)
        self.assertIn("- **Check:** Whether applicants in the UK are accepted.", index)
        self.assertNotIn("Listed as", index)
        self.assertNotIn("In this folder", index)

    def test_a_section_you_wrote_moves_under_my_notes_untouched(self) -> None:
        index = self.convert()["Index"]
        mine = index.split("## My notes")[1]
        self.assertIn("### Cover letter\n\n- My own point about widgets.", mine)

    def test_the_advert_is_kept_word_for_word_and_its_facts_become_properties(self) -> None:
        ad = self.convert()["Ad"]
        self.assertIn('advert: "https://example.com/1"', ad)
        self.assertIn("copied: 2026-12-18", ad)
        self.assertNotIn("**Location:**", ad)
        self.assertTrue(ad.rstrip().endswith("We build widgets.\n\n---\n\nNot a rule, part of the advert."))

    def test_research_is_split_between_the_company_and_the_application(self) -> None:
        notes = self.convert()
        company, application = notes["Company"], notes["Application"]
        self.assertIn("## Mission\n\nWidgets for every school.", company)
        self.assertIn("## Recent news\n\n- Raised a seed round.\n- Opened a Leeds office.", company)
        self.assertNotIn("Red flags", company)
        self.assertIn("- https://example.org/about\n- https://example.org/blog", company)
        earlier = roles.sections(company)[1][roles.EARLIER]
        self.assertEqual(roles.in_earlier(earlier), ("### The company\n\nA longer profile of Acme.", ""))
        self.assertIn("researched: 2026-12-18", company)
        self.assertIn("\nFull research by Claude with web search.", company)
        both = '## Who to address and tone\n\nNot named in the advert.\n\nInformal: "come and build with us".'
        self.assertIn(both, application)
        self.assertIn("## Questions to ask them\n\nHow big is the team?", application)
        self.assertNotIn(roles.WANT, application)
        self.assertIn("moved to the current note layout.", application.split("## Log")[1])

    def test_links_to_the_older_notes_follow_them(self) -> None:
        self.convert()
        self.assertEqual(
            (self.vault / "Daily.md").read_text(encoding="utf-8"),
            "[[J/Roles/Acme, Frontend Engineer/Company|Acme research]]",
        )
        self.assertEqual(self.relinked, 2)  # that note, and the role's own Index, which links to both older notes

    def test_a_copy_in_the_bin_stays_as_it_went_there(self) -> None:
        from rolecrawl import migrate

        old = self.vault / "J" / ".bin" / "Acme" / "2026-12-23-193500 Research" / "Company.md"
        text = "[[J/Roles/Acme, Frontend Engineer/Research|Acme research]] [[Old]]\n"
        old.parent.mkdir(parents=True)
        files.write_text(old, text)
        self.convert()
        migrate.relink(self.vault, self.cfg, {"Old": "New"}, apply=True)
        self.assertEqual(old.read_text(encoding="utf-8"), text)

    def test_a_stop_before_any_role_is_converted_leaves_the_next_init_work_and_no_old_link(self) -> None:
        with (
            mock.patch.object(restructure, "convert", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.convert()
        self.assertIn("/Company|", (self.vault / "Daily.md").read_text(encoding="utf-8"))
        self.assertEqual(len(restructure.pending(self.cfg)), 1)

    def test_a_note_that_is_not_utf8_is_named_and_the_rest_are_relinked(self) -> None:
        from rolecrawl import migrate

        (self.vault / "Another.md").write_bytes(b"caf\xe9 [[Old]]\n")
        with mock.patch.object(ui, "warn") as warn:
            self.convert()
            migrate.relink(self.vault, self.cfg, {"Old": "New"}, apply=True)
        self.assertEqual(warn.call_count, 2)
        self.assertIn("Another.md", warn.call_args.args[0])
        self.assertIn("/Company|", (self.vault / "Daily.md").read_text(encoding="utf-8"))

    def test_a_note_whose_links_change_keeps_its_own_line_endings(self) -> None:
        from rolecrawl import migrate, restructure

        note = self.vault / "Daily.md"
        note.write_bytes(b"Mine\r\n[[J/Roles/Acme, Frontend Engineer/Research]] [[Old]]\r\n")
        restructure.relink(self.cfg)
        migrate.relink(self.vault, self.cfg, {"Old": "New"}, apply=True)
        self.assertEqual(
            note.read_bytes(),
            b"Mine\r\n[[J/Roles/Acme, Frontend Engineer/Company]] [[J/Roles/New/Index|Old]]\r\n",
        )

    def test_a_folder_already_converted_is_left_alone(self) -> None:
        first = self.convert()
        self.assertEqual(self.convert(), first)
        self.assertEqual(self.converted, 0)
