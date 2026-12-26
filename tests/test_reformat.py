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
from typing import Any, ClassVar
from unittest import mock

from rolecrawl import (
    binned,
    cards,
    draft,
    files,
    init,
    layout,
    llm,
    names,
    publish,
    reformat,
    roles,
    saved_files,
    ui,
    vault_files,
)
from rolecrawl.index_note import Role

from .support import CFG, Board, made_up_ai, one_day, only_in_cloud, own_state_folder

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
pay_min: 46000
pay_max: 53000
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

- **Pay:** Stated in the advert (€54,000 to €62,000 a year), converted to GBP.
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
PAID = "Stated in the advert (€54,000 to €62,000 a year), converted to GBP."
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
    "news": "Opened in the Netherlands in March 2026, seen only in a search summary ([news](https://fennelbridge.example/news))",
    "not_found": "Nobody found a red flag",
}
LONG_AGO = time.time() - 86400
# The watcher moves these on by itself, or takes them off the board
WAITS_FOR_THE_WATCHER = (names.TO_ADD, names.ADDING, names.TO_DRAFT, names.DRAFTING, names.NOT_APPLYING)


def parts(text: str) -> dict[str, str]:
    """A text by its "### " headings."""
    split = re.split(r"(?m)^### (.+)\n+", text)
    return {h: said.strip() for h, said in zip(split[1::2], split[2::2], strict=True)}


IN_THE_BIN = f"`/documents/.bin/{ROLE}"
LONG_LOG = f"""- 2025-12-30: added by hand.
- 2026-11-30: drafting started at 10:41. It usually takes 5 to 15 minutes.
- 2026-11-30: researched in depth.
- 2026-11-30: drafted the CV and cover letter; every check passed, with 3 to reread: CV: never says when you can start; Cover letter: number 140 comes only from the advert: "140 agencies use it."; Cover letter: 2 sentences over 30 words (longest 42).
- 2026-12-01: drafting started at 09:10. It usually takes 5 to 15 minutes.
- 2026-12-01: the drafts were written but failed these checks: CV: names Moodle, which your evidence never mentions; it is in the advert; Cover letter: the reason for applying would fit another company, with 1 to reread: CV: 3 lines on one job. {draft.NEXT_STEP}
- 2026-12-01: your edit was printed to PDF again; it fails these checks: CV: names Moodle, which your evidence never mentions Fix them in the HTML and save it again.
- 2026-12-01: your edit was printed to PDF again; every check passed, with 1 to reread: CV: 3 lines on one job.
I rang them, and nobody answered.
- 2026-12-01: the files of an earlier draft are in the bin, {IN_THE_BIN}/2026-12-01-215617 CV and cover letter`. They go for good after 31 December 2026.
- 2026-12-01: the files of an earlier draft are in the bin, {IN_THE_BIN}/2026-12-01-215617 CV and cover letter 2`. They go for good after 31 December 2026.
- 2026-12-01: the files of an earlier draft are in the bin, {IN_THE_BIN}/2026-12-01-215617 CV and cover letter 3`. They go for good after 31 December 2026.
- 2026-12-02: the company was not researched again, so the research from before stays. The advert may have closed. The page was read, and no advert on it matched the link.
- 2026-12-02: you moved the card back into Shortlisted, so its CV and cover letter are in the bin, {IN_THE_BIN}/2026-12-02-155558 CV and cover letter`. They go for good after 1 January 2027.
- 2026-12-02: drafting started at 17:07. It usually takes 5 to 15 minutes.
- 2026-12-02: She rang back herself. We spoke about Utrecht, the two trips a year, the team of nurses, and who would read my first lesson.
"""
SHORT_LOG = f"""### 2 December

- She rang back herself. We spoke about Utrecht, the two trips a year, the team of nurses, and who would read my first lesson.
- Drafting started at 17:07. It usually takes 5 to 15 minutes.
- You moved the card back into Shortlisted, so its CV and cover letter are in the bin.
- The company was not researched again, so the research from before stays.

### 1 December

- The files of 3 earlier drafts are in the bin, in {IN_THE_BIN}`.
- Your edit was printed to PDF again; every check passed, with 1 to reread.
I rang them, and nobody answered.
- Your edit was printed to PDF again, but it failed 1 check.
- Wrote the drafts, but they failed 2 checks.

### 30 November

- Drafted the CV and cover letter; every check passed, with 3 to reread.
- Researched in depth.

### 30 December 2025

- Added by hand.
"""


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

    def fold(self, note: str) -> str:
        """What a note keeps of the older one. All of it is in the fold."""
        inside, around = roles.in_earlier(self.body(note).get(roles.EARLIER, ""))
        self.assertEqual(around, "")
        return inside

    def kept(self, note: str) -> dict[str, str]:
        """The same, by the heading that each part had there."""
        return parts(self.fold(note))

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
            head = head.replace("\npay_min:", '\nwebsite: "https://fennelbridge.example"\npay_min:')
            self.assertEqual(text.split("\n---", 1)[0], f"{head}\ncssclasses:\n  - {names.INDEX_CLASS}")
            self.assertEqual((body[roles.MY_NOTES], body["People"]), (MINE, "Femke, whom I met."))
            self.assertIn("A line you typed above the first heading.", text)
            self.assertEqual(self.kept(roles.INDEX)["Fit"], roles.sections(INDEX)[1]["Fit"])
            self.assertEqual(self.body(roles.COMPANY)["Whom I asked"], "A friend who left in 2024.")
            self.assertIn("researched: 2026-11-30\n", self.note(roles.COMPANY))
            application = self.body(roles.APPLICATION)
            self.assertIn("- My own list of samples", application[layout.DOCUMENTS])
            self.assertEqual(application["The call"], "- [x] Ask about Utrecht\n- [ ] Send the samples")

    def test_the_companys_website_is_found_in_the_older_notes_and_is_empty_when_they_do_not_say(self) -> None:
        def moved(index: str, company: str = "", ad: str = "") -> str:
            shutil.rmtree(self.folder)
            self.folder = self.role(index=index)
            self.save(self.folder / f"{roles.COMPANY}.md", company)
            self.save(self.folder / f"{roles.AD}.md", ad)
            self.move(with_ai=False)
            self.assertIn("website", self.note(roles.INDEX).split("\n---", 1)[0])
            return Role(self.folder, False, self.note(roles.INDEX)).value("website")

        elsewhere = INDEX.replace("https://fennelbridge.example", "https://jobs.example.org")
        self.assertEqual(moved(elsewhere), "")
        self.assertEqual(moved(elsewhere, COMPANY), "https://fennelbridge.example")
        self.assertEqual(
            moved(elsewhere, ad="Read https://www.fennelbridge.example/."), "https://www.fennelbridge.example"
        )
        self.assertEqual(moved(elsewhere, COMPANY, "It was https://fennelbridge.org before."), "")
        both, home = f"{COMPANY}- https://fennelbridge.org/team\n", "https://fennelbridge.example"
        self.assertEqual(moved(elsewhere, both), "")
        for said in (
            f"Not to be confused with [Fennelbridge]({home}/tea), which sells tea.",
            f"[This Fennelbridge]({home}) is unrelated.",
            f"There is another company of that name, at {home}.",
            f"There is another company of that name. Its site is {home}.",
            f"Another Fennelbridge, at {home}, sells tea.",
            f"Another UK company called Fennelbridge is at {home}.",
        ):
            with self.subTest(said):  # then none of the links to that one counts, wherever it is
                red = both.replace("None found.", f"Nothing is wrong. {said} They answer fast.")
                self.assertEqual(moved(elsewhere, red), "https://fennelbridge.org")
        for no_other in (
            "None found. Nobody found another company there.",
            f"Another Fennelbridge role is open at {home}/careers.",
            f"- Not to be confused with Fennelbridge Ltd.\n- It has 48 people ([people]({home}/people)).",
        ):
            with self.subTest(no_other):
                self.assertEqual(moved(elsewhere, COMPANY.replace("None found.", no_other)), home)
        yours = elsewhere.replace("\ntags:", "\nwebsite: they have none\ntags:")
        self.assertEqual(moved(yours, COMPANY), "they have none")

    def test_a_tick_you_set_and_a_box_you_put_there_stay(self) -> None:
        for _ in self.each_way():
            check = self.body(roles.INDEX)[layout.CHECK].splitlines()
            self.assertIn("- [x] **Advert age:** posted 95 days ago. An advert open this long may be filled.", check)
            self.assertIn("- [ ] Ring the nurse", check)
            self.assertTrue(any("never says which countries" in line for line in check))
            self.assertTrue(all(line.startswith(("- [ ] ", "- [x] ")) for line in check), check)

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
            self.assertIn("The older ones are in the bin", log)

    def test_the_documents_are_not_touched(self) -> None:
        before = {name: held for name, held in self.held().items() if "Alex Example" in name or name.endswith("Ad.md")}
        self.assertEqual(len(before), 3)
        for _ in self.each_way():
            now = self.held()
            self.assertEqual({name: now[name] for name in before}, before)

    def test_without_the_ai_a_cell_has_the_first_sentence_of_what_was_a_list(self) -> None:
        listed = COMPANY.replace("Fennelbridge makes a visit planner", "- Fennelbridge makes a visit planner")
        self.save(self.folder / "Company.md", listed.replace("about)).\n\n- 140", "about)).\n- 140"))
        self.move(with_ai=False)
        does = "Fennelbridge makes a visit planner ([about](https://fennelbridge.example/about))"
        self.assertIn(f"| **What it does** | {does} |", self.body(roles.COMPANY)[layout.GLANCE])
        self.assertIn("- 140 agencies use it, by one estimate", self.kept(roles.COMPANY)["Mission"])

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
            amount = "£46,000 to £53,000 a year, converted to GBP. The advert says €54,000 to €62,000 a year"
            self.assertEqual(rows["Pay"], amount)
            self.assertEqual(rows["Place"], "Remote, Europe. Two trips a year to Utrecht")
            again = "Reviewed again on 2 December 2026 because the advert changed after an earlier review"
            self.assertEqual(rows["Your rules"], f"Passes. {again}")
            links = self.note(roles.INDEX).split("\n---\n", 1)[1].split("\n\n")[0]
            self.assertIn("https://remote-learners.example/1", links)
            self.assertIn("https://fennelbridge.example/jobs/1", links)


def lines(*notes: str) -> set[str]:
    """Each line of these notes that says something, whether or not it is in a fold, and a heading at any level."""
    every = (re.sub(r"^(?:> ?)*(?:#+ )?", "", line).strip() for note in notes for line in note.splitlines())
    return {line for line in every if line}


class NothingIsLost(OlderRoles):
    """Every line of the older notes is in the new ones, whatever you typed and wherever."""

    KEPT = "\n## Earlier research\n\nKept in case.\n\n### Values, until 2026-12-01\n\n- Be kind.\n"
    OLDER: ClassVar[dict[str, str]] = {
        roles.INDEX: INDEX,
        roles.COMPANY: COMPANY + KEPT,
        roles.APPLICATION: APPLICATION.replace("## Log\n\n", f"## Log\n\n{LONG_LOG}") + KEPT,
    }
    # What you may type: text, a line in the form of rolecrawl's own, a box, a heading, a quotation, a row of a table
    TYPED = (
        "You typed {}.",
        "- **Pay:** yours {}",
        "- **Gap:** yours {}",
        "- **Yours {}:** a label of your own",
        "- 2026-12-02: yours {}",
        "- [x] Ring number {}",
        "Skills are High when it is {}.",
        "[[Sam|Sam]] says {}, [[Roles/Acme/Ad|Advert]]",
        "| yours | {} |",
        "> yours {}",
        "> [!earlier]- Open what the older notes said",
        "### Yours {}",
        "## Yours {}",
        "## Fit",
        "## At a glance",
        "## The reason your letter gives",
        "## Earlier research",
    )

    def new(self, note: str, text: str, answer: dict[str, Any]) -> str:
        """The new notes of the role when one of its older ones has this text."""
        older = {roles.PREPARATION: "", **self.OLDER, note: text}
        raw = {name: said.encode() or None for name, said in older.items()}
        new, _ = reformat.notes(self.cfg, reformat.Old(self.folder, raw, older), answer)
        self.assertEqual(set(new), set(older))
        for name, said in new.items():
            self.assertTrue(layout.is_fixed(name, said), name)
        return "\n".join(new.values())

    def gone(self, note: str, text: str, answer: dict[str, Any]) -> set[str]:
        """The lines of this older note that are in no new one, but for a heading of rolecrawl's with nothing below it."""
        empty = {h for h, said in roles.sections(text)[1].items() if not said and h in layout.OLDER_HEADINGS[note]}
        return lines(text) - lines(self.new(note, text, answer)) - empty

    def test_every_line_of_the_older_notes_is_in_the_new_ones(self) -> None:
        for answer in (ANSWER, {}):
            for note, text in self.OLDER.items():
                with self.subTest(note, with_ai=bool(answer)):
                    self.assertEqual(self.gone(note, text, answer), set())

    def test_so_is_one_that_you_typed_of_any_kind_and_at_any_place(self) -> None:
        for note, text in self.OLDER.items():
            above = text.splitlines()
            for typed in self.TYPED:
                with self.subTest(note, typed=typed):
                    for at in range(len(above) + 1):  # with the AI and without it by turns, as each move takes its time
                        said = "\n".join([*above[:at], typed.format(at), *above[at:]])
                        self.assertEqual(self.gone(note, said, {} if at % 2 else ANSWER), set(), f"at line {at}")

    def test_so_are_lines_after_every_line(self) -> None:
        for answer in (ANSWER, {}):
            for note, text in self.OLDER.items():
                head, end, below = text.partition("\n---\n") if text.startswith("---") else ("", "", text)
                for typed in self.TYPED:
                    with self.subTest(note, typed=typed, with_ai=bool(answer)):
                        rows = enumerate(below.splitlines())
                        said = "\n".join(part for n, line in rows for part in (line, typed.format(n)))
                        self.assertEqual(self.gone(note, f"{head}{end}{said}", answer), set())

    def test_only_what_was_never_filled_in_goes(self) -> None:
        for note, text in (
            (roles.COMPANY, roles.company_note()),
            (roles.APPLICATION, roles.application_note(self.cfg, "Acme, Writer - UK")),
        ):
            with self.subTest(note):
                gone = lines(text) - lines(self.new(note, text, ANSWER))
                self.assertLessEqual(gone, {*roles.COMPANY_SECTIONS, *reformat.NEVER_FILLED, roles.NOTHING_HERE})
                self.assertNotIn(roles.EARLIER, reformat.notes(self.cfg, self.old(note, text), ANSWER)[0][note])

    def old(self, note: str, text: str) -> reformat.Old:
        self.save(self.folder / f"{note}.md", text)
        return reformat.Old.read(self.folder)

    def test_a_section_with_the_name_of_a_new_one_is_in_the_fold_and_the_new_one_says_so(self) -> None:
        self.save(self.folder / "Index.md", f"{INDEX}\n## Why it fits\n\nIt is near my sister.\n")
        self.save(self.folder / "Application.md", f"{APPLICATION}\n## {layout.REASON}\n\nI like nurses.\n")
        self.assertEqual(reformat.waiting(self.cfg)[0], [self.folder])
        self.move()
        for note, heading, said in (
            (roles.INDEX, layout.FITS, "It is near my sister."),
            (roles.APPLICATION, layout.REASON, "I like nurses."),
        ):
            with self.subTest(note):
                self.assertTrue(self.body(note)[heading].endswith(reformat.YOU_WROTE_HERE))
                self.assertEqual(self.kept(note)[heading], said)
        self.assertEqual(reformat.waiting(self.cfg)[0], [])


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

    def test_nor_a_line_that_you_typed_among_rolecrawls(self) -> None:
        typed = "You typed that Femke knows."
        for before in (
            "\nAbout the company:",
            "\n## Fit",
            "- **Values",
            "- [x] **Advert age",
            "- **Years asked",
            "\n## My notes",
        ):
            with self.subTest(before):
                self.assertIn(before, INDEX)
                self.save(self.folder / "Index.md", INDEX.replace(before, f"{typed}\n{before}", 1))
                sent = reformat.given(reformat.Old.read(self.folder))
                self.assertNotIn("Femke", sent)
                self.assertIn("Makes the app that home care agencies plan their visits with.", sent)
                self.assertIn("140 agencies use it, by one estimate", sent)

    def test_nor_a_line_with_a_tick_box_in_any_of_the_notes(self) -> None:
        for box in ("- [ ] Ask Femke", "- [x] Ask Femke", "  * [-] Ask Femke", "1. [ ] Ask Femke", "> - [ ] Ask Femke"):
            with self.subTest(box):
                index = INDEX.replace("- 140 agencies", f"{box}\n- 140 agencies", 1)
                self.save(self.folder / "Index.md", index.replace("## Fit\n\n", f"## Fit\n\n{box}\n"))
                self.save(self.folder / "Company.md", COMPANY.replace("- 140 agencies", f"{box}\n- 140 agencies", 1))
                sent = reformat.given(reformat.Old.read(self.folder))
                self.assertNotIn("Femke", sent)
                self.assertEqual(sent.count("140 agencies use it"), 2)

    def test_a_note_with_a_byte_order_mark_is_read_as_any_other(self) -> None:
        before = reformat.given(reformat.Old.read(self.folder))
        for name in (roles.INDEX, roles.COMPANY, roles.APPLICATION):
            path = self.folder / f"{name}.md"
            self.save(path, f"\ufeff{files.note_text(path)}")
        self.assertEqual(reformat.given(reformat.Old.read(self.folder)), before)
        self.move()
        self.assertTrue(self.note(roles.INDEX).startswith("---\nstatus:"))
        self.assertIn('website: "https://fennelbridge.example"', self.note(roles.INDEX))
        for name in (roles.INDEX, roles.COMPANY, roles.APPLICATION):
            self.assertNotIn("\ufeff", self.note(name))

    def test_the_prompt_names_each_field_about_the_job_and_no_other(self) -> None:
        prompt = files.prompt_file(reformat.PROMPT, shipped=True)[1]
        named = re.findall(r"(?m)^- ([a-z_]+(?:, [a-z_]+)*):", prompt)
        self.assertEqual(tuple(", ".join(named).split(", ")), (*reformat.INDEX_FIELDS, "not_found"))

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
        with self.assertRaisesRegex(reformat.RefusedError, "twice wrote something .*evil.example/x"):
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

    def test_what_the_answer_has_nothing_for_is_in_the_older_words_and_never_denied(self) -> None:
        nothing = {"news": "Not found", "what_it_does": "", "hiring_for": "", "why_it_fits": "", "to_check": []}
        self.ai.return_value = ANSWER | nothing
        self.move()
        company, index = self.body(roles.COMPANY), self.body(roles.INDEX)
        self.assertEqual(company[layout.NEWS], roles.sections(COMPANY)[1]["Recent news"])
        self.assertIn("| **What it does** | Fennelbridge makes a visit planner", company[layout.GLANCE])
        self.assertIn("\n\nMakes the app that home care agencies plan their visits with.\n", self.note(roles.INDEX))
        self.assertTrue(
            index[layout.FITS].startswith("It turns a classroom induction into short lessons on a phone, as")
        )
        self.assertIn("- [ ] **Check:** whether the 2 trips are paid for.", index[layout.CHECK])

    def test_a_section_you_changed_is_not_sent_and_the_new_note_has_your_words(self) -> None:
        before = roles.sections(COMPANY)[1]
        cards.wrote(ROLE, {"Benefits": "Something shorter.", "Mission": before["Mission"], "Red flags": "None."})
        self.ai.return_value = ANSWER | {"time_off": "Not given", "red_flags": "They pay late"}
        text = COMPANY.replace("None found.", "They pay late, says Femke.")
        self.save(self.folder / "Company.md", text)
        self.move()
        sent = self.ai.call_args.args[1]
        self.assertIn("Fennelbridge makes a visit planner", sent)
        self.assertNotIn("27 days", sent)
        self.assertNotIn("Femke", sent)
        body = self.body(roles.COMPANY)
        self.assertTrue(body[layout.BENEFITS].endswith(before["Benefits"]))
        self.assertIn("| **Time off** | See below |", body[layout.BENEFITS])
        self.assertEqual(body[layout.FLAGS], "They pay late, says Femke.")
        for heading, is_ours in ((layout.BENEFITS, False), (layout.FLAGS, False), (layout.GLANCE, True)):
            with self.subTest(heading):
                mark = layout.mark(roles.COMPANY, heading)
                self.assertEqual(cards.is_ours(ROLE, mark, body[heading]), is_ours)

    def test_an_answer_that_denies_a_gap_loses_a_doubt_or_drops_a_not_is_sent_back(self) -> None:
        self.save(self.folder / "Company.md", COMPANY.replace("None found.", "They do not pay for overtime."))
        no_gap: dict[str, Any] = {"falls_short": "", "lacks": [], "has_in_part": [], "nice_to_have": []}
        for changed, wrong, told in (
            (no_gap, "nothing about the gaps", "The old notes name gaps"),
            (
                {"news": "Opened in the Netherlands in March 2026"},
                "as certain what its notes doubt",
                "in a search summary",
            ),
            (
                {"red_flags": "They pay for overtime"},
                "the opposite of what its notes say",
                "They do not pay for overtime",
            ),
            (
                {"size": "forty-eight or 53 people, as two pages disagree"},
                "something that its notes do not say, such as 53",
                "53",
            ),
        ):
            with self.subTest(wrong):
                self.ai.reset_mock()
                self.ai.side_effect = [ANSWER | changed, dict(ANSWER)]
                old = reformat.Old.read(self.folder)
                self.assertEqual(reformat.ask(self.cfg, old), ANSWER)
                self.assertIn(told, self.ai.call_args.args[1])
                self.ai.side_effect = [ANSWER | changed] * 2
                with self.assertRaisesRegex(reformat.RefusedError, f"twice wrote {wrong}"):
                    reformat.ask(self.cfg, old)


class AGapThatTheOlderNotesName(OlderRoles):
    """Index never says that you lack nothing while an older note names a gap."""

    NONE: ClassVar[dict[str, Any]] = {
        "falls_short": "",
        "lacks": [],
        "has_in_part": [],
        "nice_to_have": [],
        "to_check": [],
    }

    def refused(self, answer: dict[str, Any]) -> bool:
        wrong = [said for said, _ in reformat.faults(ANSWER | answer, reformat.given(reformat.Old.read(self.folder)))]
        self.assertIn(wrong, ([], ["nothing about the gaps that its notes name"]))
        return bool(wrong)

    def test_it_is_a_point_of_its_own_and_a_sentence_on_it_or_the_word_nothing_is_none(self) -> None:
        for answer in (
            {},
            {"falls_short": "You have not worked in health or social care"},
            {"lacks": ["nothing"], "nice_to_have": ["None"], "has_in_part": ["no gaps", "nothing else"]},
            {"to_check": ["Are the 2 trips paid for?"]},
        ):
            with self.subTest(answer):
                self.assertTrue(self.refused(self.NONE | answer))

    def test_it_is_named_in_any_of_the_lists_or_as_what_to_check(self) -> None:
        for answer in (
            {"lacks": ["work in health or social care"]},
            {"has_in_part": ["Dutch, from a course in 2021"]},
            {"nice_to_have": ["no work in social care"]},
            {"to_check": ["Is a course in Dutch enough?"]},
        ):
            with self.subTest(answer):
                self.assertFalse(self.refused(self.NONE | answer))

    def test_one_that_you_lack_outright_is_not_one_that_you_have_in_part(self) -> None:
        for gap, entry, wrong in (
            ("No certificate in nursing", "certificate in nursing", True),
            ("Not a member of the Dutch union", "member of the Dutch union", True),
            ("No certificate in nursing", "certificate in nursing, from a course in 2021", False),
            ("No certificate in nursing", "only a course in nursing", False),
            ("No formal teaching, although you mentored juniors", "formal teaching", False),
            ("Certificate in nursing, not in teaching", "certificate in nursing", False),
            ("No certificate in nursing, which the advert asks for", "certificate in nursing", True),
            ("No certificate in nursing, only a course", "certificate in nursing", False),
            ("Public speaking, not yet evidenced", "public speaking", True),
            ("Public speaking (not evidenced)", "public speaking", True),
            ("Public speaking not evidenced, though you taught a course", "public speaking", False),
            ("No evidence of event planning", "event planning", True),
            ("Databases (no database code of your own)", "databases", True),
            ("Rust (none, though the advert accepts curiosity)", "Rust", False),
            ("Teaching is thin. Public speaking is not evidenced", "public speaking", True),
            ("5 years of teaching, not evidenced; you have 3", "5 years of teaching", False),
            ("Public speaking not evidenced directly (close to your teaching)", "public speaking", False),
        ):
            with self.subTest(gap, entry=entry):
                given = f"- **Gap:** {gap}\n- **Gap:** Dutch: only a course in 2021"
                wrong_with = [told for _, told in reformat.faults(self.NONE | {"has_in_part": [entry]}, given)]
                named = gap.rpartition(". ")[2]  # the sentence that it is about
                self.assertEqual([f'"{named}"' in told for told in wrong_with], [True] if wrong else [])

    def test_the_new_note_never_says_that_you_lack_nothing(self) -> None:
        for answer, said in (
            ({"to_check": ["Is a course in Dutch enough?"]}, "- No work in health or social care, which"),
            ({"to_check": ["Is a course in Dutch enough?"], "lacks": ["nothing"]}, "- Dutch: only a course in 2021"),
            (
                {"to_check": ["Is a course in Dutch enough?"], "falls_short": "None."},
                "The review names these gaps.\n\n- No work in health",
            ),
            (
                {"nice_to_have": ["Dutch"], "falls_short": "You lack nothing that the advert asks for"},
                "- **Asked for, and you lack:** none noted\n",
            ),
            (
                {"nice_to_have": ["Dutch"], "falls_short": "Nothing that the advert asks for is missing."},
                "- **Asked for, and you lack:** none noted\n",
            ),
            ({"nice_to_have": ["work in social care"]}, "**Asked for, and you lack:** none noted\n"),
            (
                {"nice_to_have": ["work in social care"], "lacks": ["nothing else"]},
                "**Asked for, and you lack:** none noted\n",
            ),
        ):
            with self.subTest(answer):
                shutil.rmtree(self.folder)
                self.role()
                self.ai.return_value = ANSWER | self.NONE | answer
                self.move()
                short = self.body(roles.INDEX)[layout.SHORT]
                self.assertIn(said, short)
                self.assertNotRegex(short, "(?i)nothing")

    def test_a_gap_that_begins_with_nothing_is_one(self) -> None:
        self.ai.return_value = ANSWER | {
            "falls_short": "You lack nothing technical, but you have no Dutch",
            "lacks": ["nothing beyond a course in Dutch", "nothing formal in teaching"],
        }
        self.move()
        short = self.body(roles.INDEX)[layout.SHORT]
        self.assertIn("You lack nothing technical, but you have no Dutch.\n\n", short)
        self.assertIn("nothing beyond a course in Dutch and nothing formal in teaching\n", short)
        self.ai.return_value = ANSWER | {"falls_short": "Nothing in your evidence shows Dutch"}
        shutil.rmtree(self.folder)
        self.role()
        self.move()
        self.assertIn("Nothing in your evidence shows Dutch.\n\n", self.body(roles.INDEX)[layout.SHORT])


class ADayThatDoesNotExist(OlderRoles):
    """A date you mistyped is text, and stops nothing."""

    def test_an_entry_of_the_log_stays_where_it_is_and_the_table_gives_no_such_date(self) -> None:
        entry = "- 2026-02-30: rang them"
        self.save(
            self.folder / "Application.md", APPLICATION.replace("- 2026-12-01: ready", f"{entry}\n- 2026-12-01: ready")
        )
        index = re.sub(r"(?m)^closes: .*$", "closes: 2026-02-30", INDEX)
        index = index.replace("**Posted:** 2026-11-23", "**Posted:** 2026-11-31")
        self.assertIn("2026-11-31", index)
        self.save(self.folder / "Index.md", index.replace("reviewed again on 2026-12-02", "last on 2026-13-01"))
        self.move()
        self.assertIn(f"\n{entry}\n", self.note(roles.APPLICATION))
        glance = self.body(roles.INDEX)[layout.GLANCE]
        self.assertIn("| **Closes** | Not given |", glance)
        self.assertIn("Last on 2026-13-01 because", glance)


class ADraftOfWhichTheLogSaysNothing(OlderRoles):
    """With documents and no result in the Log, nobody says that there is nothing to reread."""

    def test_the_result_is_not_known_and_the_next_check_takes_the_place_of_that(self) -> None:
        for log in ("- 2026-12-01: drafted the CV and cover letter.", "", "I sent it."):
            with self.subTest(log):
                shutil.rmtree(self.folder)
                self.role()
                self.save(self.folder / "Application.md", f"## Log\n\n{log}\n")
                self.move(with_ai=False)
                said = self.body(roles.APPLICATION)[layout.REREAD]
                self.assertEqual(said, f"{layout.NOT_KNOWN} {draft.NEXT_STEP}")
                layout.record(self.cfg, self.folder, layout.Drafted(warn=["CV: 3 lines on one job"]), again=True)
                said = self.body(roles.APPLICATION)[layout.REREAD]
                self.assertEqual(said, "- [ ] **CV:** 3 lines on one job.")

    def test_without_documents_it_says_that_nothing_is_drafted(self) -> None:
        for document in self.folder.glob("Alex Example*"):
            document.unlink()
        self.move()
        self.assertEqual(self.body(roles.APPLICATION)[layout.REREAD], layout.NOT_DRAFTED)


class WhatAReaderWouldTripOver(OlderRoles):
    """What a move of eight real roles showed: words said twice, words of the old notes, and claims that nobody made."""

    def index(self, *changes: tuple[str, str]) -> None:
        """The older role as it was, but for these changes in its Index."""
        shutil.rmtree(self.folder)
        self.role()
        text = INDEX
        for old, new in changes:
            self.assertIn(old, text)
            text = text.replace(old, new)
        self.save(self.folder / "Index.md", text)

    def rows(self) -> dict[str, str]:
        rows = layout.read_rows(self.body(roles.INDEX)[layout.GLANCE], layout.ROWS[roles.INDEX, layout.GLANCE])
        return rows[0]

    def below(self) -> str:
        """What is in the fold below the table of Index."""
        return roles.unfolded(self.body(roles.INDEX)[layout.GLANCE], layout.MORE_TITLE)

    def test_an_answer_that_speaks_of_the_old_notes_or_the_rating_is_sent_back(self) -> None:
        for name, said, wrong in (
            ("why_it_fits", "It suits you, although the old notes rule it out", "the old notes"),
            ("red_flags", ["**No pay.** The notes do not say what it is."], "The notes"),
            ("why_it_fits", "You did this in 9 days, so it is a Medium fit", "Medium fit"),
            ("values_why", "The match is only medium", "match is only medium"),
        ):
            with self.subTest(said):
                self.ai.reset_mock()
                self.ai.side_effect = [ANSWER | {name: said}, dict(ANSWER)]
                self.assertEqual(reformat.ask(self.cfg, reformat.Old.read(self.folder)), ANSWER)
                self.assertIn(f'You wrote "{wrong}"', self.ai.call_args.args[1])
        self.ai.side_effect = None
        self.ai.return_value = ANSWER | {"falls_short": "The skills fit is low"}
        with self.assertRaisesRegex(reformat.RefusedError, "the rating where the reason goes"):
            self.move()

    def test_words_that_the_notes_have_themselves_are_let_through(self) -> None:
        said = {"why_it_fits": "They fit the notes that nurses take", "values_why": "High standards fit you"}
        self.assertEqual(reformat.faults(said, "It fits the notes that nurses take"), [])

    def test_pay_that_the_advert_states_is_an_amount_in_the_table(self) -> None:
        for said, cell in (
            ("Stated in the advert.", "£46,000 to £53,000 a year"),
            (
                "Stated in the advert (£3,833 to £4,416 a month). The year shown is 12 months of it.",
                "£46,000 to £53,000 a year, for 12 months. The advert says £3,833 to £4,416 a month",
            ),
            (
                "Stated in the advert (£200 a day). That is at most £52,000 a year, for 260 days.",
                "£200 a day. That is at most £52,000 a year, for 260 days",
            ),
        ):
            with self.subTest(said):
                self.index((PAID, said))
                self.move()
                self.assertEqual(self.rows()["Pay"], cell)

    def test_the_rate_of_the_market_is_short_in_the_table_and_whole_below_it(self) -> None:
        market = (
            "UK market rate, not this company's: ITJobsWatch 'learning designer', permanent adverts, 6 months to "
            "17 Dec 2026: median £45,999, middle half £38,250 to £52,000, 1137 salaries quoted. Data CC BY-NC-SA, "
            "itjobswatch.co.uk."
        )
        rate = (
            "The middle half of UK adverts for a learning designer pay about £40,000 to £50,000 "
            "([ITJobsWatch](https://www.itjobswatch.co.uk), CC BY-NC-SA)"
        )
        unread = 'The advert states pay, but rolecrawl could not read it as a year\'s: "£9/year".'
        for before, cell in (("", f"Not given. {rate}"), (f"{unread} ", f"{unread} {rate}")):
            with self.subTest(before):
                self.index((PAID, before + market))
                self.move()
                self.assertEqual(self.rows()["Pay"], cell)
                self.assertIn("The middle half is £38,250 to £52,000 and the median £45,999, from 1,137", self.below())

    def test_the_kinds_of_rule_are_in_the_table_and_the_reasons_below_it(self) -> None:
        why = (
            "its title is outside `job_titles`, or matches `title_exclude` or `core_title_exclude`; "
            'Claude\'s review excluded it: "Hybrid in Utrecht; not remote."'
        )
        self.index(
            ("- **Terms:** Two", f"- **Added by hand:** A run would have left this out: {why}.\n- **Terms:** Two")
        )
        self.move()
        cell = "A run would have left it out, for its title and because it is not fully remote"
        self.assertTrue(self.rows()["Your rules"].startswith(cell), self.rows())
        self.assertIn(f"- **Your rules:** A run would have left it out: {why}", self.below())

    def test_the_place_was_not_checked_only_when_the_table_names_none(self) -> None:
        rules = "- **Location rules:** The location rules were not checked: the advert gives no location.\n"
        for location, unchecked in (("Hybrid, Utrecht", False), ("Remote, country not stated", True)):
            with self.subTest(location):
                self.index(
                    ('location: "Remote, Europe"', f'location: "{location}"'),
                    ("- **Terms:** Two trips a year to Utrecht.\n", rules),
                )
                self.move()
                self.assertEqual(publish.PLACE_UNCHECKED in self.rows()["Your rules"], unchecked)

    def test_the_lists_of_gaps_claim_nothing_of_an_advert_that_nobody_read_again(self) -> None:
        self.ai.return_value = ANSWER | {"lacks": ["evidence of home care", "Dutch"], "nice_to_have": []}
        self.move()
        short = self.body(roles.INDEX)[layout.SHORT]
        self.assertIn("**Asked for, and you lack:** home care and Dutch", short)
        self.assertIn("**Nice to have, and you lack:** none noted", short)
        self.assertIn('never "evidence of', files.prompt_file(reformat.PROMPT, shipped=True)[1])

    def test_a_place_that_the_advert_says_again_is_said_once(self) -> None:
        for said, terms, place, below in (
            ('the advert says "Europe (Remote)".', "", "Remote, Europe", ""),
            (
                'the advert says "Location: "Europe" only".',
                "",
                "Remote, Europe. The advert says \"Location: 'Europe' only\"",
                "",
            ),
            (
                'the advert says "Anywhere within 2 hours of Utrecht".',
                "- **Terms:** Two trips a year to Utrecht.\n",
                "Remote, Europe. Two trips a year to Utrecht",
                '- **Place:** The advert says "Anywhere within 2 hours of Utrecht".',
            ),
        ):
            with self.subTest(said):
                self.index(
                    ("- **Terms:** Two trips a year to Utrecht.\n", terms),
                    ("- **Years asked:** 4", f"- **Location:** {said}\n- **Years asked:** 4"),
                )
                self.move()
                self.assertEqual((self.rows()["Place"], self.below()), (place, below))

    def test_notes_that_give_no_reason_and_no_gap_say_so_and_claim_nothing(self) -> None:
        changes = (
            (
                "It turns a classroom induction into short lessons on a phone, as you did in 9 days for warehouse staff.",
                "not recorded.",
            ),
            ('Its own rule is to "ask the carer first".', "not rated."),
            ("- **Gap:** No work in health or social care, which the advert says would help\n", ""),
            ("- **Gap:** Dutch: only a course in 2021\n", ""),
            ("- **Check:** whether the 2 trips are paid for.", "- **Employment:** Not stated: confirm"),
        )
        nothing: dict[str, Any] = {"why_it_fits": "", "values_why": "", "falls_short": "", "has_in_part": []}
        self.ai.return_value = ANSWER | nothing | {"nice_to_have": [], "to_check": ["Is the job permanent?"]}
        for with_ai in (True, False):
            with self.subTest(with_ai=with_ai):
                self.index(*changes)
                self.move(with_ai)
                body = self.body(roles.INDEX)
                self.assertEqual(body[layout.FITS], "No reason was written down.")
                self.assertEqual(body[layout.SHORT], "No gap was written down.")
                self.assertEqual(sum("permanent" in line for line in body[layout.CHECK].splitlines()), 1)

    def test_what_nobody_found_is_asked_for_and_stands_under_its_heading(self) -> None:
        self.move()
        self.assertEqual(self.body(roles.COMPANY)[layout.MISSING], "Nobody found a red flag")
        self.assertIn("not_found", self.ai.call_args.args[2]["required"])

    def test_what_nobody_found_is_read_from_the_old_notes_when_the_ai_names_nothing(self) -> None:
        news = "None found in the last year. The careers page did not load."
        for text, said in (
            (
                COMPANY.replace("## Recent news\n", f"## Recent news\n\n{news}\n"),
                "- **Recent news:** None found in the last year.",
            ),
            (COMPANY, "Nothing was written down as missing."),
        ):
            for answer in (ANSWER | {"not_found": ""}, None):
                with self.subTest(said, with_ai=bool(answer)):
                    self.index()
                    self.save(self.folder / "Company.md", text)
                    self.ai.return_value = answer
                    self.move(bool(answer))
                    self.assertEqual(self.body(roles.COMPANY)[layout.MISSING], said)

    def test_what_was_under_earlier_research_is_folded_with_the_rest(self) -> None:
        open_text = "\n## Earlier research\n\nKept in case.\n\n### Values, until 2026-12-01\n\n- Be kind.\n"
        self.save(self.folder / "Company.md", f"{COMPANY}{open_text}")
        self.save(self.folder / "Application.md", f"{APPLICATION}{open_text}")
        self.move()
        for note in (roles.COMPANY, roles.APPLICATION):
            self.assertEqual(self.kept(note)["Values, until 2026-12-01"], "- Be kind.")
        self.assertEqual(self.body(roles.COMPANY)[roles.EARLIER].count(roles.EARLIER_TITLE), 1)

    def test_research_from_before_the_fixed_headings_is_what_the_ai_writes_from(self) -> None:
        first = "It makes a visit planner ([about](https://fennelbridge.example/about)). Its founder keeps bees."
        earlier = f"From before the company notes had fixed sections. The next research replaces it.\n\n### The company\n\n{first}"
        self.save(self.folder / "Company.md", f"---\nresearched: 2026-11-30\n---\n\n## Earlier research\n\n{earlier}\n")
        self.ai.return_value = ANSWER | {
            name: "Not found" for name in reformat.COMPANY_FIELDS if name != "what_it_does"
        }
        self.move()
        self.assertIn(first, self.ai.call_args.args[1])
        self.assertIn("| **What it does** | Makes a visit planner", self.body(roles.COMPANY)[layout.GLANCE])
        self.assertEqual(self.kept(roles.COMPANY), {reformat.THE_COMPANY: first})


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
        self.assertEqual(saved_files.load_state(reformat.ANSWERS, {}), {})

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


class ALongLog(OlderRoles):
    """The Log of a role that was drafted often is read in a glance, and each entry is whole in the fold of the note."""

    def setUp(self) -> None:
        super().setUp()
        self.enterContext(one_day(reformat))
        self.move_with(LONG_LOG)

    def move_with(self, log: str) -> None:
        self.save(self.folder / "Application.md", f"## Log\n\n{log}")
        self.move(with_ai=False)

    def log(self) -> str:
        """The Log without what the move itself wrote in it."""
        return re.split(r"\n\n(?=### )", self.body(roles.APPLICATION)[layout.LOG], maxsplit=1)[1]

    def test_each_entry_has_its_main_point_and_the_newest_comes_first(self) -> None:
        self.assertEqual(self.log(), SHORT_LOG.strip())

    def test_all_of_it_is_word_for_word_in_the_fold(self) -> None:
        self.assertEqual(self.kept(roles.APPLICATION)[roles.LOG], LONG_LOG.strip())

    def test_an_entry_of_rolecrawls_shows_about_twenty_words_at_most(self) -> None:
        shown = [line for line in self.log().splitlines() if line.startswith("- ") and "She rang back" not in line]
        self.assertLessEqual(max(len(line.split()) - 1 for line in shown), layout.ENTRY + 5)

    def test_a_short_log_is_in_the_open_and_in_the_fold(self) -> None:
        shutil.rmtree(self.folder)
        self.role()
        log = "- 2026-12-01: researched in depth.\n- 2026-12-01: drafted the CV and cover letter; every check passed."
        self.move_with(f"{log}\n")
        self.assertEqual(self.kept(roles.APPLICATION)[roles.LOG], log)
        self.assertIn("- Drafted the CV and cover letter; every check passed.\n- Researched in depth.", self.log())

    def test_the_same_twice_in_a_row_is_one_entry_that_counts(self) -> None:
        shutil.rmtree(self.folder)
        self.role()
        self.move_with(
            "- 2026-12-01: researched in depth.\n- 2026-12-01: researched in depth.\n- 2026-12-02: researched in depth.\n"
        )
        self.assertEqual(
            self.log(), "### 2 December\n\n- Researched in depth.\n\n### 1 December\n\n- Researched in depth (2 times)."
        )

    def test_each_check_that_failed_is_a_point_at_the_top_also_one_with_a_semicolon(self) -> None:
        came_to = reformat._last_draft(LONG_LOG.split("- 2026-12-01: your edit")[0], "")
        assert came_to is not None
        self.assertEqual([said.split(":")[0] for said in came_to.bad], ["CV", "Cover letter"])
        self.assertIn("never mentions; it is in the advert", came_to.bad[0])


class TheWatcherAfterwards(Board):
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

    def test_older_notes_put_back_as_the_guide_says_move_no_card(self) -> None:
        # docs/older-roles.md, "Put the older notes back": its card went on after the notes were moved
        index = self.role(names.READY_TO_APPLY)
        self.wait(6)
        self.moved(index)
        folder, [item] = index.parent, list((self.root / ".bin" / index.parent.name).glob("* Notes"))
        older = item / index.name
        self.assertIn("## Summary", older.read_text(encoding="utf-8"))
        draft.set_status(index, names.APPLIED, only_from=names.READY_TO_APPLY)
        self.dated(index, 0)
        self.wait(300)
        documents = self.documents(index)
        older.write_text(
            older.read_text(encoding="utf-8").replace(names.READY_TO_APPLY, names.APPLIED), encoding="utf-8"
        )
        for note in (roles.INDEX, roles.COMPANY, roles.APPLICATION, roles.PREPARATION):
            (folder / f"{note}.md").unlink()
        for copy in item.glob("*.md"):
            shutil.copy(copy, folder / copy.name)
            self.dated(folder / copy.name, 0)
        self.wait(300)
        self.assertFalse(layout.fixed(folder))
        self.assertEqual(self.status(index), names.APPLIED)
        self.assertEqual(self.documents(index), documents)
        self.assertTrue(documents)
        self.assert_yours_is_there(index)
        self.assertEqual(reformat.waiting(self.cfg)[0], [folder])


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
        with mock.patch.object(
            vault_files, "write_together", side_effect=OSError(errno.ENOSPC, "No space left on device")
        ):
            self.assertIn("2 roles still have their older notes", self.offer(True))
        said = self.offer(True)
        self.assertIn("It takes 0 calls to the AI", said)
        self.assertIn("The answers for 2 are here from before.", said)
        self.assertEqual(self.ai.call_count, 2)
        self.assertEqual(reformat.waiting(self.cfg)[0], [])

    def test_a_script_changes_nothing_and_is_told_how(self) -> None:
        before = self.held()
        self.assertIn(f"Run {files.program()} init in a terminal", self.offer(d=True))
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

    def test_a_refused_answer_between_two_failures_shows_that_the_ai_answers(self) -> None:
        for n in range(4):
            self.role(f"Acme {n}, Writer - UK")
        refused, failed = ANSWER | {"why_it_fits": "You did it in 77 days"}, llm.ClaudeError("no JSON in the answer")
        self.ai.side_effect = [failed, refused, refused, failed, refused, refused, failed]
        said = self.offer(True, False)
        self.assertNotIn("in a row", said)
        self.assertEqual(self.ai.call_count, 7)

    def test_before_it_asks_it_names_the_ai_and_what_that_is_sent(self) -> None:
        said = self.offer(False, False)
        self.assertRegex(said, r"\S+ is sent what the two say of the job, your fit and the employer\. With it go")
        self.assertIn("the company, the job title, your first name, and your language and candidate line from", said)
        self.assertIn('The whole older text stays in each note, folded under "Earlier research".', said)

    def test_roles_whose_answers_were_refused_are_counted_and_can_be_moved_without_the_ai(self) -> None:
        refused = self.role("Acme, Writer - UK", index=INDEX.replace("Dutch: only", "Danish: only"))
        for name in ("Bolt, Writer - UK", "Cove, Writer - UK"):
            self.role(name)
        invented = ANSWER | {"why_it_fits": "You did it in 77 days"}

        def answer(_: str, asked: str, *__: Any, **___: Any) -> dict[str, Any]:
            return dict(invented if "Danish" in asked else ANSWER)

        self.ai.side_effect = answer
        said = self.offer(True, False)
        self.assertIn(f"Left {refused.name} as it was", said)
        self.assertIn("1 role still has its older notes", said)
        self.assertIn("What the AI wrote for 1 of them failed the check.", said)
        self.assertIn("init again to go on from there. It asks the AI about those once more.", said)
        self.assertEqual((reformat.waiting(self.cfg)[0], self.ai.call_count), ([refused], 5))
        said = self.offer(True, True)  # asked twice more, and then moved in its own words
        self.assertEqual((reformat.waiting(self.cfg)[0], self.ai.call_count), ([], 7))
        self.assertIn("Danish: only a course in 2021", files.note_text(refused / "Index.md"))

    def test_answers_that_are_refused_do_not_stop_the_others(self) -> None:
        for name in ("Acme, Writer - UK", "Bolt, Writer - UK", "Cove, Writer - UK", "Dove, Writer - UK"):
            self.role(name)
        self.ai.return_value = ANSWER | {"why_it_fits": "You did it in 77 days"}
        said = self.offer(True, False)
        self.assertIn("What the AI wrote for 5 of them failed the check.", said)
        self.assertNotIn("in a row", said)
        self.assertEqual(self.ai.call_count, 10)

    def test_with_no_ai_to_ask_it_offers_the_words_they_have(self) -> None:
        self.out.return_value = llm.SignInError("Claude Code is not signed in.")
        said = self.offer(True)
        self.assertIn("The AI cannot be asked now", said)
        self.ai.assert_not_called()
        self.assertEqual(reformat.waiting(self.cfg)[0], [])
