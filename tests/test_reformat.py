"""Tests for reformat.py: moving the notes of older roles to the headings every note has, and losing nothing."""

from __future__ import annotations

import contextlib
import errno
import io
import os
import re
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import binned, cards, common, draft, files, init, layout, llm, names, reformat, roles, ui

from . import test_undo
from .support import CFG, made_up_ai, one_day, only_in_cloud, own_state_folder

ROLE = "Fennelbridge, Learning Designer - Europe"
MINE = """I met one of their nurses in 2019, and she still talks about 3 of the lessons.

- Ask her for a name before 4 January."""
INDEX = f"""---
status: "Ready to apply"
motivation: "My mother was a home carer"
dealbreaker:
applied:
company: "Fennelbridge"
role: "Learning Designer"
location: "Remote, Europe"
advert: "https://fennelbridge.example/jobs/learning-designer"
pay_advertised: "€54,000 to €62,000 a year"
skills: "High"
values: "Medium"
employment: "Contract of six months"
closes: 2027-01-13
found: 2026-11-28
my_order: 3  # a property of your own
tags:
  - care
---

[[Roles/{ROLE}/Ad|Advert]] · [[Roles/{ROLE}/Company|Company]] · [[Roles/{ROLE}/Application|Application]]

A line you typed above the first heading.

## Summary

Makes the app that home care agencies plan their visits with.

About the company:

- 140 agencies use it, by one estimate ([about](https://fennelbridge.example/about)).

## Fit

- **Skills (High):** It turns a classroom induction into short lessons on a phone, as you did in 9 days for warehouse staff.
- **Values (Medium):** Its own rule is to "ask the carer first".
- **Gap:** No work in health or social care, which the advert says would help
- **Gap:** Dutch: only a course in 2021
A line of yours under Fit.

Skills are High when the core of the job is your proven strengths. [What the ratings mean](https://example.com)

## Before you apply

- **Location:** the advert never says which countries it's open to. Confirm before applying.
- [x] **Advert age:** posted 95 days ago. An advert open this long may be filled.
- [ ] Ring the nurse
- **Terms:** Two trips a year to Utrecht.
- **Check:** whether the 2 trips are paid for.

## Details

- **Pay:** Stated in the advert, for 40 hours.
- **Years asked:** 4
- **Posted:** 2026-11-23
- **Found on:** [Remote Learners](https://remote-learners.example/1)
- **Employer's own page:** [Fennelbridge](https://fennelbridge.example/jobs/1). The advert's text is from there.
- **Advert edited:** reviewed again on 2026-12-02 because the advert changed after an earlier review.

## My notes

{MINE}

## People

Femke, whom I met.
"""
COMPANY = """---
researched: 2026-11-30
---

Full research by the AI with web search. Check anything you'll rely on.

## Mission

Fennelbridge makes a visit planner ([about](https://fennelbridge.example/about)).

- 140 agencies use it, by one estimate ([about](https://fennelbridge.example/about)).
- It has 48 people, or 52: two pages disagree ([people](https://fennelbridge.example/people)).

## Benefits

27 days of leave ([careers](https://fennelbridge.example/careers)). A bonus of 5% is not confirmed.

## Recent news

- Opened in the Netherlands in March 2026, seen only in a search summary ([news](https://fennelbridge.example/news#:~:text=opened)).
- "We wrote it once too few" ([blog](https://fennelbridge.example/blog)).

## Red flags

None found.

## Sources

- https://fennelbridge.example/about
- https://fennelbridge.example/people

## Whom I asked

A friend who left in 2024.
"""
APPLICATION = f"""## What they want most

| # | What they want | Your best evidence | Strength |
|---|---|---|---|
| 1 | "Short lessons" | 14 lessons of under five minutes | Strong |

## Gaps for the letter

### "Dutch"

- **What is missing:** Dutch, beyond a course.
- **If they ask:** "I took a course in 2021."

## Reasons to want this job

- They moved an induction onto a phone.

{draft.USED_FROM[""]}

- They read their messages aloud to 30 carers

Keep only the ones true for you, then edit the letter.

## Documents

- [[Roles/{ROLE}/Alex Example - Fennelbridge.html|Alex Example - Fennelbridge.html]]
- My own list of samples

## Log

- 2025-12-30: added by hand.
- 2026-11-30: researched in depth.
- 2026-12-01: drafted the CV and cover letter; every check passed, with 2 to reread: CV: 3 lines on one job; Cover letter: 38 words in one sentence.{draft.LOGGED_FROM[""]}
I rang them, and nobody answered.
- 2026-12-01: ready to apply.

## The call

- [x] Ask about Utrecht
- [ ] Send the samples
"""
ANSWER: dict[str, Any] = {
    "hiring_for": "Fennelbridge makes an app for home care agencies, and wants someone to design its lessons",
    "why_it_fits": "It turns a classroom induction into short lessons on a phone, and you did that in 9 days",
    "values_why": 'Its own rule is to "ask the carer first"',
    "falls_short": "You have not worked in health or social care",
    "lacks": [],
    "has_in_part": ["Dutch: only a course in 2021"],
    "nice_to_have": ["Work in health or social care"],
    "to_check": ["Do two trips a year to Utrecht suit you?", "Are the 2 trips paid for?"],
    "what_it_does": "Makes a visit planner ([about](https://fennelbridge.example/about))",
    "size": "48 people, or 52, as two pages disagree ([people](https://fennelbridge.example/people))",
    "stage": "Not found",
    "hires_from": "Not found",
    "values": "Not found",
    "pay": "Not given",
    "time_off": "27 days ([careers](https://fennelbridge.example/careers))",
    "money": "Not given",
    "health_and_family": "Not given",
    "learning": "Not given",
    "red_flags": "None found",
    "team": "Not found",
    "interview": "Not found",
    "working_there": "Not found",
    "employees_say": "Not found",
    "news": "Opened in the Netherlands in March 2026 ([news](https://fennelbridge.example/news))",
}
LONG_AGO = time.time() - 86400
# The watcher moves these on by itself, or takes them off the board
WAITS_FOR_THE_WATCHER = (names.TO_ADD, names.ADDING, names.TO_DRAFT, names.DRAFTING, names.NOT_APPLYING)


class OlderRoles(unittest.TestCase):
    """A tracker in a temporary folder with one older role, and the AI played by a stand-in."""

    def setUp(self) -> None:
        self.state = own_state_folder(self)
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = root / "Job search"
        self.cfg: dict[str, Any] = CFG | {
            "vault": str(root),
            "tracker_dir": self.root,
            "roles_dir": self.root / "Roles",
            "runs_dir": self.root / "Runs",
            "apps_dir": None,
            "roles_folder": "Job search/Roles",
            "applicant_name": "Alex Example",
            "keep_binned_days": 30,
        }
        self.folder = self.role()
        self.ai = self.enterContext(mock.patch.object(llm, "verdict", return_value=dict(ANSWER)))

    def role(self, name: str = ROLE, index: str = INDEX, where: str = "Roles") -> Path:
        folder = self.root / where / name
        notes = {roles.INDEX: index, roles.COMPANY: COMPANY, roles.APPLICATION: APPLICATION, roles.AD: "## The job\n"}
        for note, text in notes.items():
            self.save(folder / f"{note}.md", text)
        for document in ("Alex Example - Fennelbridge.html", "Alex Example - Fennelbridge.pdf"):
            self.save(folder / document, "a document")
        return folder

    def save(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        files.write_text(path, text)
        os.utime(path, (LONG_AGO, LONG_AGO))

    def note(self, note: str, folder: Path | None = None) -> str:
        return files.note_text((folder or self.folder) / f"{note}.md")

    def body(self, note: str) -> dict[str, str]:
        return roles.sections(self.note(note))[1]

    def held(self) -> dict[str, tuple[bytes, float]]:
        """Every file of the tracker, but for the bin: what it holds and when it was changed."""
        there = [p for p in self.root.rglob("*") if p.is_file() and binned.folder(self.cfg) not in p.parents]
        return {str(p.relative_to(self.root)): (p.read_bytes(), p.stat().st_mtime) for p in there}

    def binned(self) -> list[Path]:
        return sorted(p for p in binned.folder(self.cfg).rglob("*.md") if p.is_file())

    def move(self, with_ai: bool = True) -> None:
        reformat.move(self.cfg, self.folder, with_ai)


class WhatAMoveKeeps(OlderRoles):
    """With the AI and without it, nothing of yours and no fact goes."""

    def each_way(self) -> Any:
        for with_ai in (True, False):
            shutil.rmtree(self.folder)
            self.folder = self.role()
            with self.subTest(with_ai=with_ai):
                self.move(with_ai)
                yield with_ai

    def test_every_note_has_the_headings_and_the_rows_of_a_new_one(self) -> None:
        for _ in self.each_way():
            for note in (roles.INDEX, roles.COMPANY, roles.APPLICATION, roles.PREPARATION):
                body = self.body(note)
                there = [h for h in body if h in layout.HEADINGS[note]]
                self.assertEqual(there, list(layout.HEADINGS[note]))
                self.assertEqual([h for h in there if not body[h].strip()], [])
                for (of, heading), names_of_rows in layout.ROWS.items():
                    if of == note:
                        rows = re.findall(r"(?m)^\| \*\*(.+?)\*\* \|", body[heading])
                        self.assertEqual(rows, list(names_of_rows))
            self.assertEqual(reformat.waiting(self.cfg), ([], []))

    def test_your_properties_notes_and_sections_stay_word_for_word(self) -> None:
        for _ in self.each_way():
            text, body = self.note(roles.INDEX), self.body(roles.INDEX)
            head = INDEX.split("\n---", 1)[0]
            self.assertEqual(text.split("\n---", 1)[0], f"{head}\ncssclasses:\n  - {layout.CSS_CLASS}")
            self.assertEqual((body[roles.MY_NOTES], body["People"]), (MINE, "Femke, whom I met."))
            self.assertIn("A line you typed above the first heading.", text)
            self.assertIn("### Fit\n\nA line of yours under Fit.", body[roles.EARLIER])
            self.assertEqual(self.body(roles.COMPANY)["Whom I asked"], "A friend who left in 2024.")
            self.assertIn("researched: 2026-11-30\n", self.note(roles.COMPANY))
            application = self.body(roles.APPLICATION)
            self.assertIn("- My own list of samples", application[layout.DOCUMENTS])
            self.assertEqual(application["The call"], "- [x] Ask about Utrecht\n- [ ] Send the samples")

    def test_a_tick_you_set_and_a_box_you_put_there_stay(self) -> None:
        for _ in self.each_way():
            check = self.body(roles.INDEX)[layout.CHECK].splitlines()
            self.assertIn("- [x] **Advert age:** posted 95 days ago. An advert open this long may be filled.", check)
            self.assertIn("- [ ] Ring the nurse", check)
            self.assertTrue(any("never says which countries" in line for line in check))
            self.assertTrue(all(line.startswith(("- [ ] ", "- [x] ")) for line in check), check)

    def test_a_line_you_may_have_typed_in_a_section_of_rolecrawls_stays(self) -> None:
        typed = {roles.COMPANY: "It sounds fine to me.", roles.INDEX: "My sister uses their app."}
        before = {roles.COMPANY: (COMPANY, "\n## Benefits"), roles.INDEX: (INDEX, "\n## Fit")}
        for with_ai in (True, False):
            for note, (text, below) in before.items():
                self.save(self.folder / f"{note}.md", text.replace(below, f"\n{typed[note]}\n{below}", 1))
            self.move(with_ai)
            for note, said in typed.items():
                with self.subTest(note, with_ai=with_ai):
                    self.assertIn(said, self.note(note))
            shutil.rmtree(self.folder)
            self.role()

    def test_words_that_may_be_yours_are_not_recorded_as_rolecrawls(self) -> None:
        for with_ai in self.each_way():
            working = self.body(roles.COMPANY)[layout.NEWS]
            self.assertEqual(cards.is_ours(ROLE, layout.mark(roles.COMPANY, layout.NEWS), working), with_ai)
            cards.wrote(ROLE, {layout.mark(roles.COMPANY, layout.NEWS): ""})
        known = {h: text for h, text in roles.sections(COMPANY)[1].items() if h in roles.COMPANY_SECTIONS}
        cards.wrote(ROLE, known)
        shutil.rmtree(self.folder)
        self.role()
        self.move(with_ai=False)
        working = self.body(roles.COMPANY)[layout.NEWS]
        self.assertTrue(cards.is_ours(ROLE, layout.mark(roles.COMPANY, layout.NEWS), working))

    def test_the_log_has_every_line_by_day_with_the_newest_first(self) -> None:
        self.enterContext(one_day(reformat))
        for _ in self.each_way():
            log = self.body(roles.APPLICATION)[layout.LOG]
            days = re.findall(r"(?m)^### (.+)$", log)
            self.assertEqual(days[-3:], ["1 December", "30 November", "30 December 2025"])
            first = log.split(f"### {days[-3]}\n\n")[1].split("\n\n###")[0].splitlines()
            self.assertEqual(first[0], "- Ready to apply.")
            self.assertTrue(first[1].startswith("- Drafted the CV and cover letter; every check passed"), first[1])
            self.assertEqual(first[2], "I rang them, and nobody answered.")
            self.assertIn("Copies of the ones from before are in the bin", log)

    def test_the_documents_are_not_touched(self) -> None:
        before = {name: held for name, held in self.held().items() if "Alex Example" in name or name.endswith("Ad.md")}
        self.assertEqual(len(before), 3)
        for _ in self.each_way():
            now = self.held()
            self.assertEqual({name: now[name] for name in before}, before)

    def test_every_link_number_date_quotation_and_doubt_is_in_the_notes_afterwards(self) -> None:
        old = "\n".join((INDEX, COMPANY, APPLICATION))
        for _ in self.each_way():
            new = "\n".join(self.note(n) for n in (roles.INDEX, roles.COMPANY, roles.APPLICATION, roles.PREPARATION))
            gone = reformat.facts(old) - reformat.facts(new)
            self.assertEqual(gone, {"https://example.com"})  # what the ratings mean
            for said in ("by one estimate", "not confirmed", "seen only in a search summary", "once too few"):
                self.assertIn(said, new)
            self.assertRegex(new, "two pages disagree")

    def test_without_the_ai_a_cell_has_the_first_sentence_of_what_was_a_list(self) -> None:
        listed = COMPANY.replace("Fennelbridge makes a visit planner", "- Fennelbridge makes a visit planner")
        self.save(self.folder / "Company.md", listed.replace("about)).\n\n- 140", "about)).\n- 140"))
        self.move(with_ai=False)
        does = "Fennelbridge makes a visit planner ([about](https://fennelbridge.example/about))"
        self.assertIn(f"| **What it does** | {does} |", self.body(roles.COMPANY)[layout.GLANCE])
        self.assertIn("- 140 agencies use it, by one estimate", self.body(roles.COMPANY)[roles.EARLIER])

    def test_the_old_notes_are_in_the_bin_as_they_were(self) -> None:
        self.move()
        there = {p.stem: p.read_text(encoding="utf-8") for p in self.binned()}
        self.assertEqual(there, {roles.INDEX: INDEX, roles.COMPANY: COMPANY, roles.APPLICATION: APPLICATION})

    def test_what_the_letter_was_written_from_is_in_preparation_word_for_word(self) -> None:
        for _ in self.each_way():
            working = layout.working_notes(self.folder)
            self.assertEqual(draft.top_wants(working), ['"Short lessons"'])
            self.assertIn("- They moved an induction onto a phone.", working)
            self.assertNotIn("Used in the letter", working)
            application = self.body(roles.APPLICATION)
            self.assertIn("They read their messages aloud to 30 carers.", application[layout.REASON])
            reread = application[layout.REREAD]
            self.assertIn("- [ ] **CV:** 3 lines on one job", reread)
            self.assertIn("- [ ] **Cover letter:** 38 words in one sentence", reread)
            self.assertIn("- [ ] **The reason for wanting the job is the AI's, not yours,**", reread)

    def test_the_table_at_the_top_has_the_facts_of_the_old_details(self) -> None:
        for _ in self.each_way():
            glance = self.body(roles.INDEX)[layout.GLANCE]
            rows = dict(re.findall(r"(?m)^\| \*\*(.+?)\*\* \| (.+) \|$", glance))
            self.assertEqual(rows["Closes"], "13 January 2027. Posted 23 November 2026")
            self.assertEqual(rows["Skills"], "High. The advert asks for 4 years")
            self.assertEqual(rows["Pay"], "Stated in the advert, for 40 hours")
            self.assertIn("reviewed again on 2026-12-02", rows["Your rules"].replace("Reviewed", "reviewed"))
            links = self.note(roles.INDEX).split("\n---\n", 1)[1].split("\n\n")[0]
            self.assertIn("https://remote-learners.example/1", links)
            self.assertIn("https://fennelbridge.example/jobs/1", links)


class WhatTheAIIsAsked(OlderRoles):
    def test_it_is_sent_nothing_that_you_wrote_for_yourself(self) -> None:
        self.move()
        [call] = self.ai.call_args_list
        sent = "\n".join(map(str, call.args[:2]))
        for yours in (
            "nurse",
            "home carer",
            "Femke",
            "whom I",
            "friend who left",
            "my_order",
            "rang them",
            "read their",
        ):
            self.assertNotIn(yours, sent)
        self.assertIn("140 agencies use it, by one estimate", sent)

    def test_the_prompt_names_each_field_about_the_job_and_no_other(self) -> None:
        prompt = files.prompt_file(reformat.PROMPT, shipped=True)[1]
        named = re.findall(r"(?m)^- ([a-z_]+(?:, [a-z_]+)*):", prompt)
        self.assertEqual(tuple(", ".join(named).split(", ")), reformat.INDEX_FIELDS)

    def test_it_is_asked_about_the_employer_only_when_somebody_looked_it_up(self) -> None:
        self.assertEqual(set(reformat.schema(True)["required"]), set(ANSWER))
        self.save(self.folder / "Company.md", roles.company_note())
        self.ai.return_value = {name: ANSWER[name] for name in reformat.INDEX_FIELDS}
        self.move()
        self.assertEqual(self.ai.call_args.args[2]["required"], list(reformat.INDEX_FIELDS))
        self.assertEqual(
            self.note(roles.COMPANY).split("## ", 1)[1], layout.company_note("Fennelbridge").split("## ", 1)[1]
        )

    def test_an_answer_with_something_new_is_sent_back_once_with_what_it_was(self) -> None:
        self.ai.side_effect = [ANSWER | {"size": "600 people since May 2020"}, dict(ANSWER)]
        self.move()
        again = self.ai.call_args.args[1]
        self.assertIn("2020, 600, may", again)
        self.assertNotIn("600 people", self.note(roles.COMPANY))

    def test_one_that_does_it_twice_leaves_the_role_as_it_was(self) -> None:
        before = self.held()
        self.ai.return_value = ANSWER | {"why_it_fits": "See [this](https://evil.example/x)"}
        with self.assertRaisesRegex(reformat.FaultError, "twice wrote something .*evil.example/x"):
            self.move()
        self.assertEqual((self.held(), self.binned(), self.ai.call_count), (before, [], 2))

    def test_nothing_in_an_answer_can_load_an_image_or_start_a_section(self) -> None:
        image = "![x](https://fennelbridge.example/about)\n\n## My notes\n\n<img src=x>"
        self.ai.return_value = {k: [image] if isinstance(v, list) else image for k, v in ANSWER.items()}
        self.move()
        for note in (roles.INDEX, roles.COMPANY):
            text = self.note(note)
            self.assertNotRegex(text, r"(?<!\\)!\[x\]")
            self.assertNotRegex(text, r"(?<!\\)<img")
        self.assertEqual(self.note(roles.INDEX).count("\n## My notes\n"), 1)
        self.assertEqual(self.body(roles.INDEX)[roles.MY_NOTES], MINE)

    def test_a_section_that_the_answer_says_nothing_for_stays_whole(self) -> None:
        self.ai.return_value = ANSWER | {"news": "Not found", "falls_short": "", "has_in_part": [], "nice_to_have": []}
        self.move()
        self.assertIn(roles.sections(COMPANY)[1]["Recent news"], self.body(roles.COMPANY)[roles.EARLIER])
        self.assertIn("No work in health or social care", self.body(roles.INDEX)[roles.EARLIER])

    def test_so_does_one_you_changed_after_rolecrawl_wrote_it(self) -> None:
        benefits = roles.sections(COMPANY)[1]["Benefits"]
        cards.wrote(ROLE, {"Benefits": "Something shorter.", "Mission": roles.sections(COMPANY)[1]["Mission"]})
        self.move()
        self.assertIn(f"### Benefits\n\n{benefits}", self.body(roles.COMPANY)[roles.EARLIER])


class Facts(unittest.TestCase):
    """facts(): one form for a number, a date and a link, however each is written."""

    def test_the_same_fact_written_in_two_ways_is_one(self) -> None:
        for one, other in (
            ("£65,000", "65k"),
            ("2026-12-01", "1 December 2026"),
            ("[a](https://x.example/a#:~:text=b)", "https://x.example/a/"),
            ("1,200 people", "about 1200 staff"),
            ("7.5%", "7.5 per cent"),
            ("2026-03", "March 2026"),
            ("Sept. 2026", "September 2026"),
        ):
            with self.subTest(one):
                self.assertEqual(reformat.facts(one), reformat.facts(other))

    def test_two_facts_are_two(self) -> None:
        for one, other in (("1 May 2026", "1 June 2026"), ("48 people", "480 people"), ("7.5%", "75%")):
            with self.subTest(one):
                self.assertNotEqual(reformat.facts(one), reformat.facts(other))

    def test_a_word_that_starts_as_a_month_does_is_none(self) -> None:
        self.assertEqual(reformat.facts("Marketing 5, 5 Junior roles. You may 5"), {"5"})

    def test_the_number_of_a_list_and_the_name_of_a_note_are_none(self) -> None:
        self.assertEqual(reformat.facts("1. First\n2. Second, in [[Roles/Acme 9/Ad|the advert]]. It may help"), set())

    def test_a_doubt_has_to_stand_beside_its_own_fact(self) -> None:
        line = "- It has 48 people, by one estimate."
        self.assertTrue(reformat.New("48 people by an estimate").has(line))
        self.assertFalse(reformat.New("48 people\nPay of 60k is an estimate").has(line))

    def test_a_line_with_nothing_to_compare_is_missed_only_when_it_may_be_yours(self) -> None:
        new = reformat.New("They ship weekly.")
        for line, unsure, there in (
            ("I like them.", False, True),
            ("I like them.", True, False),
            ("they ship", True, True),
        ):
            self.assertEqual(new.has(line, unsure), there, (line, unsure))

    def test_a_number_in_words_may_come_back_in_figures_and_no_other(self) -> None:
        self.assertEqual(reformat.invented({"pay": "6 months of 2 trips"}, "Six months, two trips."), [])
        self.assertEqual(reformat.invented({"pay": "7 months"}, "Six months, two trips."), ["7"])


class SafeToStop(OlderRoles):
    """A role is moved whole or not at all, and an answer is paid for once."""

    def failing(self) -> Any:
        """The disk is full when Index, the last of the notes, is written."""
        real = files.write_text

        def write(path: Path, text: str, flush: bool = False) -> None:
            if path == self.folder / "Index.md" and layout.GLANCE in text:
                raise OSError(errno.ENOSPC, "No space left on device")
            real(path, text, flush)

        return mock.patch.object(files, "write_text", side_effect=write)

    def test_a_full_disk_leaves_every_note_as_it_was_and_the_answer_is_used_the_next_time(self) -> None:
        before = {name: held for name, (held, _) in self.held().items()}
        with self.failing(), self.assertRaisesRegex(reformat.FaultError, "No space left on device"):
            self.move()
        self.assertEqual({name: held for name, (held, _) in self.held().items()}, before)
        self.assertEqual((reformat.waiting(self.cfg)[0], reformat.calls([self.folder])), ([self.folder], 0))
        for note in before:
            os.utime(self.root / note, (LONG_AGO, LONG_AGO))
        self.move()
        self.ai.assert_called_once()
        self.assertEqual(reformat.waiting(self.cfg)[0], [])
        self.assertEqual(common.load_state(reformat.ANSWERS, {}), {})

    def test_an_answer_for_notes_that_said_something_else_is_not_used(self) -> None:
        with self.failing(), self.assertRaises(reformat.FaultError):
            self.move()
        self.save(self.folder / "Index.md", INDEX.replace("as you did in 9 days", "as you did in 9 or 10 days"))
        self.assertEqual(reformat.calls([self.folder]), 1)

    def test_a_note_you_save_while_the_ai_answers_is_kept(self) -> None:
        def typed(*_: Any, **__: Any) -> dict[str, Any]:
            files.write_text(self.folder / "Index.md", INDEX.replace("still talks", "still raves"))
            return dict(ANSWER)

        self.ai.side_effect = typed
        with self.assertRaisesRegex(reformat.LeftError, "changed a moment ago"):
            self.move()
        self.assertIn("still raves", self.note(roles.INDEX))
        os.utime(self.folder / "Index.md", (LONG_AGO, LONG_AGO))
        self.move()
        self.ai.assert_called_once()
        self.assertIn("still raves", self.body(roles.INDEX)[roles.MY_NOTES])

    def test_a_role_that_was_archived_meanwhile_is_left_out(self) -> None:
        self.folder.rename(self.root / "gone")
        with self.assertRaisesRegex(reformat.LeftError, "not on the board any more"):
            self.move()
        self.assertFalse(self.folder.exists())

    def test_a_role_at_work_waits_and_costs_nothing(self) -> None:
        for status in (names.DRAFTING, names.TO_ADD, names.ADDING):
            self.save(self.folder / "Index.md", INDEX.replace("Ready to apply", status))
            with self.subTest(status), self.assertRaises(reformat.LeftError):
                self.move()
        self.ai.assert_not_called()

    def test_notes_put_back_from_the_bin_by_hand_are_older_ones_again(self) -> None:
        self.move()
        for note in self.binned():
            self.save(self.folder / note.name, files.note_text(note))
        os.utime(self.folder / "Preparation.md", (LONG_AGO, LONG_AGO))
        self.assertEqual(reformat.waiting(self.cfg)[0], [self.folder])
        self.assertEqual(self.note(roles.INDEX), INDEX)
        self.assertEqual(draft.top_wants(layout.working_notes(self.folder)), ['"Short lessons"'])
        self.move()
        self.assertEqual(reformat.waiting(self.cfg)[0], [])
        self.assertEqual(self.note(roles.PREPARATION).count("### What they want most"), 1)

    def test_archived_roles_and_those_in_the_cloud_stay_as_they_are(self) -> None:
        self.role(where="Archive")
        away = self.role("Acme, Writer - UK")
        with only_in_cloud({away / "Company.md"}):
            self.assertEqual(reformat.waiting(self.cfg), ([self.folder], [away]))


class TheWatcherAfterwards(test_undo.Board):
    """The watcher takes nothing of a move for a change of yours, in any column."""

    EARLIER = True

    def answer(self) -> Any:
        """Nothing new: just enough that the notes are written again."""
        empty = {name: [] if name in ("lacks", "has_in_part", "nice_to_have", "to_check") else "" for name in ANSWER}
        return mock.patch.object(llm, "verdict", return_value=empty | {"hiring_for": "Maps"})

    def moved(self, index: Path) -> None:
        for note in index.parent.glob("*.md"):
            self.dated(note, -600)
        with self.answer():
            reformat.move(self.cfg, index.parent)

    def test_it_starts_and_undoes_nothing_whatever_the_column(self) -> None:
        for status in [s for s in names.STATUSES if s not in WAITS_FOR_THE_WATCHER]:
            with self.subTest(status), mock.patch.object(draft, "generate") as drafts:
                index = self.role(status, name=f"Acme, {status} - UK")
                self.wait(6)
                before = {p.name: (p.read_bytes(), p.stat().st_mtime) for p in index.parent.glob("Alex*")}
                in_bin = self.in_bin(index.parent.name)
                self.moved(index)
                self.assertTrue(layout.fixed(index.parent))
                self.dated(index, 0)
                written = index.read_bytes()
                self.wait(300)
                self.watcher = self.start()  # and one that starts afterwards
                self.wait(300)
                self.assertEqual(index.read_bytes(), written)
                now = {p.name: (p.read_bytes(), p.stat().st_mtime) for p in index.parent.glob("Alex*")}
                self.assertEqual(now, before)
                self.assertEqual(set(self.in_bin(index.parent.name)) - set(in_bin), {"Notes"})
                self.assert_yours_is_there(index)
                drafts.assert_not_called()
        self.alert.assert_not_called()
        self.claude.assert_not_called()

    def test_a_card_you_move_back_afterwards_is_undone_as_any_other(self) -> None:
        index = self.role(names.READY_TO_APPLY)
        self.wait(6)
        self.moved(index)
        self.wait(6)
        self.moved_back(index, names.SHORTLISTED)
        self.assertEqual(self.documents(index), [])
        self.assert_yours_is_there(index)


class TheStepOfInit(OlderRoles):
    """What init says and asks, and where it stops."""

    def setUp(self) -> None:
        super().setUp()
        self.enterContext(made_up_ai())
        self.enterContext(mock.patch.object(reformat, "SETTLE", 0.0))
        self.out = self.enterContext(mock.patch.object(llm, "signed_out", return_value=None))

    def offer(self, *answers: bool, d: bool = False) -> str:
        """What the step says, with these answers to its questions."""
        err = io.StringIO()
        with mock.patch.object(ui, "confirm", side_effect=answers) as asked, contextlib.redirect_stderr(err):
            init.offer_one_format(self.cfg, d)
        self.assertEqual(asked.call_count, len(answers))
        return " ".join(err.getvalue().split())

    def test_it_says_how_many_calls_it_takes_and_a_no_changes_nothing(self) -> None:
        self.role("Acme, Writer - UK")
        before = self.held()
        said = self.offer(False, False)
        self.assertIn("2 roles have notes from before", said)
        self.assertIn("It takes 2 calls to the AI, one for each role", said)
        self.assertEqual((self.held(), self.ai.call_count), (before, 0))

    def test_an_answer_from_before_is_not_counted_as_a_call(self) -> None:
        self.role("Acme, Writer - UK")
        with mock.patch.object(common, "write_together", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            self.assertIn("2 roles still have their older notes", self.offer(True))
        said = self.offer(True)
        self.assertIn("It takes 0 calls to the AI", said)
        self.assertIn("The answers for 2 are here from before.", said)
        self.assertEqual(self.ai.call_count, 2)
        self.assertEqual(reformat.waiting(self.cfg)[0], [])

    def test_a_script_changes_nothing_and_is_told_how(self) -> None:
        before = self.held()
        self.assertIn("Run rolecrawl init in a terminal", self.offer(d=True).replace("./", ""))
        self.assertEqual((self.held(), self.ai.call_count), (before, 0))

    def test_a_yes_moves_every_role_and_the_next_init_says_nothing(self) -> None:
        self.role("Acme, Writer - UK")
        said = self.offer(True)
        self.assertIn(f"Moved {ROLE} 2 of 2".replace(" ", ""), said.replace(" ", "").replace("(", "").replace(")", ""))
        self.assertEqual(self.ai.call_count, 2)
        self.assertEqual(self.offer(), "")

    def test_a_usage_limit_leaves_the_rest_and_says_how_to_go_on(self) -> None:
        folders = [self.role(f"Acme {n}, Writer - UK") for n in range(3)]
        limit = llm.LimitError("the usage limit is reached (resets 3:45pm)")
        self.ai.side_effect = [dict(ANSWER), limit]
        said = self.offer(True)
        self.assertIn("3 roles still have their older notes", said)
        self.assertIn("resets 3:45pm", said)
        self.assertIn("init again to go on from there", said)
        self.assertEqual(reformat.waiting(self.cfg)[0], [*folders[1:], self.folder])
        self.ai.side_effect = None
        self.assertIn("It takes 3 calls to the AI", self.offer(True))
        self.assertEqual(reformat.waiting(self.cfg)[0], [])

    def test_ctrl_c_says_what_is_left_too(self) -> None:
        self.ai.side_effect = KeyboardInterrupt
        err, before = io.StringIO(), self.held()
        with (
            mock.patch.object(ui, "confirm", return_value=True),
            contextlib.redirect_stderr(err),
            self.assertRaises(KeyboardInterrupt),
        ):
            init.offer_one_format(self.cfg, False)
        self.assertIn("1 role still has its older notes", " ".join(err.getvalue().split()))
        self.assertEqual(self.held(), before)

    def test_three_failures_in_a_row_stop_it(self) -> None:
        for n in range(4):
            self.role(f"Acme {n}, Writer - UK")
        self.ai.side_effect = llm.ClaudeError("no JSON in the answer")
        said = self.offer(True)
        self.assertIn("3 roles in a row failed, so the others were not tried.", said)
        self.assertEqual(self.ai.call_count, 3)

    def test_with_no_ai_to_ask_it_offers_the_words_they_have(self) -> None:
        self.out.return_value = llm.SignInError("Claude Code is not signed in.")
        said = self.offer(True)
        self.assertIn("The AI cannot be asked now", said)
        self.ai.assert_not_called()
        self.assertEqual(reformat.waiting(self.cfg)[0], [])
