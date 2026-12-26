"""Tests for layout.py: every note keeps to one format, and a role in the layout from before it keeps working."""

from __future__ import annotations

import contextlib
import re
import shutil
import tempfile
import tomllib
import unittest
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    ai,
    binned,
    common,
    demo,
    draft,
    files,
    gate,
    layout,
    liveness,
    llm,
    names,
    publish,
    research,
    roles,
    run,
)
from rolecrawl.pay import pay

from .support import CFG, earlier_layout, listing, own_state_folder

STARTED = datetime(2026, 12, 23, 18, 30)


def fictional_roles() -> list[dict[str, Any]]:
    """The demo's made-up adverts that an AI rated, as the stages before publish.py leave them."""
    adverts = tomllib.loads(demo.shipped("adverts.toml"))["advert"]
    return [a | {"pay_info": pay(a, [], CFG), "age": 2} for a in adverts if "verdict" in a]


def headings(text: str) -> tuple[str, ...]:
    return tuple(re.findall(r"(?m)^## (.+)$", text))


def rows(section: str) -> tuple[str, ...]:
    """The name of each row of a section's table of facts."""
    return tuple(re.findall(r"(?m)^\| \*\*(.+?)\*\* \|", section))


def words(section: str) -> int:
    """How many words of a section are there to read: not what is folded, nor an address or a table's lines."""
    shown = re.sub(r"(?m)^> \[!earlier\]-.*\n(?:^>.*\n?)*", "", section)
    shown = re.sub(r"\]\(<?[^)]*\)", "]", shown)
    shown = re.sub(r"\[\[[^\]|]*\\?\|([^\]]*)\]\]", r"\1", shown)
    return len(re.findall(r"\w[\w'.,’-]*", shown))


class Tracker(unittest.TestCase):
    """A tracker in a temporary folder, with the web and the AI played by stand-ins."""

    def setUp(self) -> None:
        own_state_folder(self)
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = root / "Job search"
        self.cfg: dict[str, Any] = CFG | {
            "vault": str(root),
            "tracker_dir": self.root,
            "roles_dir": self.root / "Roles",
            "runs_dir": self.root / "Runs",
            "evidence_file": str(root / "Evidence.md"),
            "apps_dir": None,
            "roles_folder": "Job search/Roles",
        }
        self.cfg["roles_dir"].mkdir(parents=True)
        files.write_text(root / "Evidence.md", "# Evidence\n\nRebuilt signup at Acme.\n")

    def role(self, job: dict[str, Any] | None = None) -> Path:
        """The folder of a new role, as a run writes it."""
        index = publish.write_note(job or fictional_roles()[0], self.cfg)
        assert index is not None
        return index.parent

    def note(self, folder: Path, note: str) -> str:
        return files.note_text(folder / f"{note}.md")

    def change(self, folder: Path, note: str, was: str, now: str) -> None:
        text = self.note(folder, note)
        self.assertIn(was, text)
        files.write_text(folder / f"{note}.md", text.replace(was, now, 1))

    def body(self, folder: Path, note: str) -> dict[str, str]:
        return roles.sections(self.note(folder, note))[1]

    @contextlib.contextmanager
    def answers(self, web: str = "", writing: str = "") -> Iterator[None]:
        """What the two steps of the deep research answer: the demo's own by default."""
        with (
            mock.patch.object(research, "config", return_value=self.cfg),
            mock.patch("rolecrawl.llm.research", return_value=web or demo.shipped("research-web.md")),
            mock.patch("rolecrawl.llm.writing", return_value=writing or demo.shipped("research-writing.md")),
        ):
            yield

    def researched(self, folder: Path, web: str = "", writing: str = "") -> None:
        with self.answers(web, writing):
            research.deep(folder.name)


def a_failed(company: str, n: int, fault: ai.Fault) -> dict[str, Any]:
    verdict = {"decision": "error", "fault": fault.name, "reason": "review failed: words"}
    return listing(co=company, url=f"https://jobs.example/{n}", verdict=verdict)


def a_full_run(cfg: dict[str, Any]) -> Path:
    """The note of a made-up run in which everything that such a note can say has happened."""
    jobs = fictional_roles()
    near = [j | {"co": f"{j['co']} {n}", "url": f"https://jobs.example/near/{n}"} for n, j in enumerate([*jobs, *jobs])]
    adverts = [
        *(
            listing(co=f"Hexfen {n}", employment="Contract", url=f"https://jobs.example/{n}", title=title)
            for n, title in enumerate(["Junior Frontend Engineer", *["Frontend Engineer"] * 6])
        ),
        listing(
            co="Pebblecross", loc="Gaillimh (Hybrid)", url="https://jobs.example/8", text="Two days in the office."
        ),
        listing(co="Fennelbridge", loc="France (remote)", url="https://jobs.example/9", employment="Contract"),
    ]
    discards: list[dict[str, Any]] = []
    gate.gate(adverts, CFG, set(), set(), discards)
    boards = {"ashby": (0, ""), "workday": (41, common.Refusal.BUSY), "smartrecruiters": (50, common.Refusal.ROBOTS)}
    health = {
        f"{ats}:{n}": {"count": 0, "ok": False, "why": str(why)} if n < unread else {"count": 3, "ok": True}
        for ats, (unread, why) in boards.items()
        for n in range(50)
    }
    with mock.patch.object(run, "load_state", return_value={}), mock.patch.object(run, "save_state"):
        found = run.source_health(health | {"remotive:None": {"count": 0, "ok": False}})
    stats = {
        "collected": 1480,
        "gated": 41,
        "reviewed": 12,
        "dropped": {"title": 1210, "location": 214, "employment type": 8, "already seen": 7},
        "failed": [a_failed("Dyno", 1, ai.Fault.SLOW), a_failed("Echo", 2, ai.Fault.UNREADABLE)],
        "unwritten": [jobs[1]],
        "board_only": [jobs[0] | {"src": "himalayas"}],
        "changed": ["Quillhaven Museums"],
        "live": (3, ["Brindlecroft"]),
        "discards": discards,
        "adverts": adverts,
        "edited": [jobs[2]],
        "unresearched": ["research stopped: the usage limit is reached (resets 3:45pm)"],
        "health": found,
    }
    added = [cfg["roles_dir"] / publish.note_name(j) / "Index.md" for j in jobs[:2]]
    page = [{"name": "Marrowdene Trust", "url": "https://marrowdene.example/jobs"}]
    return publish.write_run_note(cfg | {"manual_check": page}, stats, added, near, jobs[3:4], started=STARTED)


class TheFormat(Tracker):
    """The notes of made-up roles and a made-up run, held to the headings, the rows and the lengths of layout.py."""

    def holds(self, note: str, text: str, body: dict[str, str] | None = None) -> None:
        """This text of a note has every heading and row, in order, and no section that is long to read."""
        body = body or roles.sections(text)[1]
        self.assertEqual(headings(text), layout.HEADINGS[note])
        for heading, section in body.items():
            with self.subTest(note, heading=heading):
                self.assertNotEqual(section.strip(), "")
                if (note, heading) in layout.ROWS:
                    self.assertEqual(rows(section), layout.ROWS[note, heading])
                self.assertLessEqual(words(section), layout.WORDS.get((note, heading), 10_000), section)

    def test_every_new_role_has_every_heading_and_row_in_the_same_order(self) -> None:
        for job in fictional_roles():
            folder = self.role(job)
            self.assertEqual({p.stem for p in folder.iterdir()}, set(roles.NOTES))
            for note in roles.NOTES:
                if note != roles.AD:
                    self.holds(note, self.note(folder, note))

    def test_so_has_one_that_is_researched_and_drafted(self) -> None:
        folder = self.role()
        self.researched(folder)
        layout.record(
            self.cfg,
            folder,
            layout.Drafted(
                warn=["Cover letter: 38 words in one sentence. Read it aloud", "The letter says 1,200 people"],
                reasons=["Ferries are how the islands get to school"],
                whose="**The reason is the AI's.** Make it yours, or take it out.",
            ),
        )
        for note in roles.NOTES:
            if note != roles.AD:
                self.holds(note, self.note(folder, note))

    def test_a_role_with_nothing_known_keeps_them_all_and_says_so(self) -> None:
        verdict = {"decision": "include", "skills_fit": "Medium", "remote": "Unclear", "employment": "Not stated"}
        verdict |= {"reason": "React.", "gaps": ""}
        with mock.patch("rolecrawl.pay.itjobswatch", return_value=None):  # the page of salaries does not know the title
            folder = self.role(listing(verdict=verdict, pay_info=pay(listing(), [], CFG)))
        for note in (roles.INDEX, roles.COMPANY, roles.APPLICATION, roles.PREPARATION):
            self.holds(note, self.note(folder, note))
        self.assertIn("| **Closes** | Not given |", self.note(folder, roles.INDEX))
        self.assertIn("| **Size** | Not looked up yet |", self.note(folder, roles.COMPANY))
        web, writing = (
            "\n\n".join(f"## {h}\n\nNot found." for h in asked)
            for asked in (research.WEB_SECTIONS, research.WRITING_SECTIONS)
        )
        self.researched(folder, web, writing)
        for note in (roles.COMPANY, roles.PREPARATION):
            self.holds(note, self.note(folder, note))
        company = self.body(folder, roles.COMPANY)
        self.assertEqual(company[layout.FLAGS], "None found.")
        self.assertEqual(company[layout.TEAM], "Not found.")
        self.assertIn("| **Learning** | Not given |", company[layout.BENEFITS])

    def test_so_do_the_notes_of_a_run_in_which_everything_happened_and_of_one_in_which_nothing_did(self) -> None:
        self.holds(layout.RUN, files.note_text(a_full_run(self.cfg)))
        nothing = {"collected": 0, "gated": 0, "reviewed": 0, "dropped": {}}
        self.holds(layout.RUN, files.note_text(publish.write_run_note(self.cfg, nothing, [], [], started=STARTED)))

    def test_every_heading_that_is_not_folded_or_yours_has_a_length(self) -> None:
        every = {(note, heading) for note, all_of_it in layout.HEADINGS.items() for heading in all_of_it}
        free = {
            (roles.INDEX, roles.MY_NOTES),
            (roles.APPLICATION, layout.LOG),
            (roles.PREPARATION, layout.WORKING_NOTES),
            (layout.RUN, layout.NUMBERS),
        }
        self.assertEqual(set(layout.WORDS), every - free)
        self.assertLessEqual(set(layout.ROWS), every)

    def test_an_index_shows_only_the_properties_you_fill_in(self) -> None:
        self.assertIn(f"cssclasses:\n  - {names.INDEX_CLASS}\n", self.note(self.role(), roles.INDEX))


class WhatTheAIAnswers(unittest.TestCase):
    """The code writes each heading and row, so an answer with one missing, or one too many, breaks no note."""

    ROWS = layout.ROWS[roles.COMPANY, layout.GLANCE]

    def test_a_row_is_found_by_its_name_however_it_is_written(self) -> None:
        for said in (
            "- **Size:** 40 people",
            "- **Size**: 40 people",
            "* Size: 40 people",
            "**Size:** 40 people",
            "size: 40 people",
            "| **Size** | 40 people |",
            "- **Size:**\n  40 people",
        ):
            with self.subTest(said):
                found, rest = layout.read_rows(said, self.ROWS)
                self.assertEqual((found, rest), ({"Size": "40 people"}, ""))

    def test_what_belongs_to_no_row_is_kept_below_the_table(self) -> None:
        said = "They say little.\n- **Size:** 40 people\n- **Office:** Turku\n- **Stage:** Seed"
        body = layout.company_sections("Acme", {layout.GLANCE: said})
        self.assertEqual(rows(body[layout.GLANCE]), self.ROWS)
        self.assertIn("| **Size** | 40 people |", body[layout.GLANCE])
        self.assertTrue(body[layout.GLANCE].endswith("\n\nThey say little.\n- **Office:** Turku"))

    def test_a_cell_can_neither_end_the_row_nor_load_anything(self) -> None:
        said = "- **Size:** 40 | 50 ![](https://t.example/m.png) <img src=x>"
        [row] = [
            x for x in layout.company_sections("Acme", {layout.GLANCE: said})[layout.GLANCE].splitlines() if "40" in x
        ]
        self.assertTrue(row.startswith("| **Size** | 40 \\| 50 "), row)
        self.assertNotRegex(row, r"(?<!\\)!\[|(?<!\\)<img")

    def test_an_answer_that_nothing_was_found_leaves_the_words_the_code_has_for_that(self) -> None:
        for said in ("Not found", "not found.", "None", "Not given", ""):
            with self.subTest(said):
                body = layout.company_sections("Acme", {layout.GLANCE: f"- **Size:** {said}", layout.TEAM: said})
                self.assertIn("| **Size** | Not found |", body[layout.GLANCE])
                self.assertEqual(body[layout.TEAM], "Not found.")

    def test_a_prompt_of_your_own_from_before_still_fills_the_note(self) -> None:
        earlier = {h: f"{h}, as they said. More." for h in roles.COMPANY_SECTIONS}
        body = layout.company_sections("Acme", earlier)
        self.assertIn("| **What it does** | Mission, as they said |", body[layout.GLANCE])
        self.assertIn("| **Where it hires** | Where they hire, as they said |", body[layout.GLANCE])
        self.assertIn("| **What it values** | Values, as they said |", body[layout.GLANCE])
        self.assertEqual(body[layout.WORKING], "Culture, as they said. More.")
        self.assertEqual(body[layout.NEWS], "Recent news, as they said. More.\n\nCertifications, as they said. More.")
        self.assertTrue(body[layout.BENEFITS].endswith("Benefits, as they said. More."))

    def test_light_research_from_before_does_too(self) -> None:
        found = layout.from_light({"stands_for": "Maps for all.", "culture": "Calm.", "benefits": "30 days off."})
        body = layout.company_sections("Acme", found)
        self.assertIn("| **What it does** | Maps for all |", body[layout.GLANCE])
        self.assertEqual(body[layout.WORKING], "Calm.")
        self.assertIn("30 days off.", body[layout.BENEFITS])

    def test_several_things_read_as_a_person_writes_them(self) -> None:
        for things, said in (
            ([], ""),
            (["Go"], "Go"),
            (["Go", "Rust."], "Go and Rust"),
            (["Go", "None", "Rust", "C"], "Go, Rust and C"),
            (["Go, at work", "Rust"], "Go, at work, and Rust"),
            (["Go, at work", "Rust", "C"], "Go, at work; Rust; and C"),
        ):
            with self.subTest(things):
                self.assertEqual(layout.listed(things), said)

    def test_folded_text_comes_out_word_for_word(self) -> None:
        text = "### One\n\n| a | b |\n|---|---|\n\n> quoted\n\n- a point\n  and more"
        for after in ("", "\n\nMine.", "\n\n> [!earlier]- Another\n> not this"):
            with self.subTest(after):
                self.assertEqual(roles.unfolded(roles.folded("Title", text) + after, "Title"), text)
        self.assertEqual(roles.unfolded("> [!earlier]- Another\n> x", "Title"), "")


class EarlierResearch(unittest.TestCase):
    """What a note had before is in a fold, whoever puts it there and whichever version of rolecrawl it was."""

    BEFORE = (
        "What later research or a new draft replaced, kept in case you had typed in it. Delete what you do not need."
    )

    def test_what_is_put_there_is_folded_below_what_was(self) -> None:
        one = roles.with_earlier("", ["### Values\n\n- Be kind."])
        two = roles.with_earlier(one, ["### Culture\n\nQuiet."])
        self.assertEqual(roles.in_earlier(two), ("### Values\n\n- Be kind.\n\n### Culture\n\nQuiet.", ""))
        self.assertEqual(two.count(roles.EARLIER_TITLE), 1)
        self.assertTrue(two.startswith(f"{roles.EARLIER_INTRO}\n\n> [!{roles.FOLDED}]- {roles.EARLIER_TITLE}\n"), two)
        shown = [line for line in two.splitlines() if line and not line.startswith(">")]
        self.assertEqual(shown, [roles.EARLIER_INTRO])

    def test_text_from_before_it_was_folded_is_folded_with_the_next(self) -> None:
        open_text = f"{self.BEFORE}\n\n### Values, until 2026-12-01\n\n- Be kind."
        folded = roles.with_earlier(open_text)
        self.assertEqual(roles.in_earlier(folded), ("### Values, until 2026-12-01\n\n- Be kind.", ""))
        self.assertNotIn(self.BEFORE, folded)

    def test_what_you_typed_beside_the_fold_stays_beside_it(self) -> None:
        mine = f"{roles.with_earlier('', ['### Values'])}\n\nAna says this is out of date."
        again = roles.with_earlier(mine, ["### Culture"])
        self.assertEqual(roles.in_earlier(again), ("### Values\n\n### Culture", "Ana says this is out of date."))
        self.assertTrue(again.endswith("\n\nAna says this is out of date."))

    def test_there_is_no_section_for_nothing(self) -> None:
        self.assertEqual((roles.with_earlier(""), roles.with_earlier(self.BEFORE)), ("", ""))

    def test_a_section_kept_already_is_not_kept_again(self) -> None:
        note = roles.replaced({"Values": "Be kind."}, {"Values": "Be bold."})
        again = roles.replaced(note | {"Values": "Be kind."}, {"Values": "Be bold."})
        self.assertEqual(again[roles.EARLIER], note[roles.EARLIER])


class WhatTheyWant(unittest.TestCase):
    """Preparation's tables from the research, whoever wrote it and when."""

    HEAD = "| # | What they want | Your best evidence | Strength |\n|---|---|---|---|\n"
    ROW = "| 1 | {} | Built one in 2024 | Strong |"

    def prepared(self, want: str) -> dict[str, str]:
        return layout.preparation_sections({roles.WANT: self.HEAD + self.ROW.format(want)})

    def test_the_table_has_the_first_of_several_quotations_and_no_loose_marks(self) -> None:
        for want, said in (
            (
                '"Run the tests and keep what works." and "A track record of small changes"',
                "Run the tests and keep what works",
            ),
            ('"Plan the rota" / "Order the stock"', "Plan the rota"),
            ('"Keep a serious ledger" (The Bar)', "Keep a serious ledger"),
            ('"Order "own brand" goods"', 'Order "own brand" goods'),
            ("Plans a rota", "Plans a rota"),
        ):
            with self.subTest(want):
                prepared = self.prepared(want)
                self.assertIn(f"| {said} | Strong |", prepared[layout.WANT])
                self.assertIn(want, prepared[layout.WORKING_NOTES])

    def test_an_example_has_a_label_of_a_few_words(self) -> None:
        for want, label in (
            ('"Plan the rota for the whole shop"', "Plan the rota for the whole shop"),
            (
                '"A good grasp of stock control from the buying side: orders, returns, waste, audits and shelf space"',
                "A good grasp of stock control from the buying side",
            ),
            (
                '"Build the pages where customers see and compare the prices of every shop near them"',
                "Build the pages where customers see and compare...",
            ),
        ):
            with self.subTest(want):
                self.assertEqual(self.prepared(want)[layout.EXAMPLES], f"- **{label}:** Built one in 2024")

    def test_research_from_before_the_ranking_gives_its_must_haves(self) -> None:
        rows = "\n".join(f"| Skill {n} | Shown in {n} | {'Strong' if n % 2 else 'Gap'} |" for n in range(1, 9))
        table = f"| Must-have (from the advert) | Evidence | Strength |\n|---|---|---|\n{rows}\n\nMore on it."
        found = layout.preparation_sections({roles.MUST_HAVES: table, roles.LETTER_GAPS: "- Skill 2 is missing."})
        self.assertEqual(found[layout.WANT].count("\n| "), layout.MOST_WANTED)
        self.assertIn("| Skill 2 | **Gap** |", found[layout.WANT])
        self.assertTrue(found[layout.EXAMPLES].startswith("- **Skill 1:** Shown in 1\n- **Skill 3:** Shown in 3"))
        self.assertEqual(found[layout.ANSWERS], layout.NO_ANSWERS)


class LightResearch(Tracker):
    """What a run's research fills the tables of a Company note with, which has to be quick to read."""

    PAY = "Between £70,000 and £80,000 ([advert](https://jobs.example/1/with/a/long/path))."
    MORE = "One estimate for the same job in Leeds is £62,000, seen only in a search summary, and it is not confirmed."

    def company(self, **found: Any) -> dict[str, str]:
        job = fictional_roles()[0]
        return self.body(self.role(job | {"research": job["research"] | found}), roles.COMPANY)

    def test_a_cell_keeps_the_sentences_that_fit_and_the_rest_stands_below_the_table(self) -> None:
        said = self.company(pay=f"{self.PAY} {self.MORE}")[layout.BENEFITS]
        self.assertIn(f"| **Pay** | {self.PAY.rstrip('.')} |", said)
        self.assertTrue(said.endswith(f"\n\n- **More on pay:** {self.MORE}"), said)
        self.assertEqual(rows(said), layout.ROWS[roles.COMPANY, layout.BENEFITS])

    def test_a_sentence_is_never_cut_however_long(self) -> None:
        long = f"They hire in {', '.join(f'Country {n}' for n in range(30))} and nowhere else."
        said = self.company(hires_from=long)[layout.GLANCE]
        self.assertIn(f"| **Where it hires** | {long.rstrip('.')} |", said)
        self.assertNotIn("More on", said)

    def test_a_role_from_before_gets_the_whole_text_in_its_one_section(self) -> None:
        found = fictional_roles()[0]["research"] | {"hires_from": f"{self.PAY} {self.MORE}"}
        self.assertEqual(layout.light_in_earlier_sections(found)["Where they hire"], f"{self.PAY} {self.MORE}")

    def test_the_ai_is_told_how_long_each_cell_may_be(self) -> None:
        asked: Any = research.LIGHT_SCHEMA["properties"]
        for name in (field for fields in layout.LIGHT_ROWS.values() for field in fields.values()):
            with self.subTest(name):
                self.assertIn(research.CELL, asked[name]["description"])
        self.assertIn("source right after it as a Markdown link", research.CELL)


class WhatADraftIsWrittenFrom(Tracker):
    """The letter's sources are the same words, wherever the role's layout has them."""

    def briefs(self) -> tuple[str, str]:
        """What a draft is given for the same role and research, in this layout and in the one before."""
        given = []
        for earlier in (False, True):
            folder = self.role()
            if earlier:
                earlier_layout(self.cfg, folder / "Index.md")
            self.researched(folder)
            with mock.patch.object(draft, "master_parts", return_value=("", "")):
                given.append(draft.brief(self.cfg, folder, self.note(folder, roles.INDEX))[1])
            shutil.rmtree(folder)
        return given[0], given[1]

    def test_a_draft_is_given_the_same_in_both_layouts(self) -> None:
        now, before = self.briefs()
        self.assertEqual(now, before)
        for heading in (*roles.PREPARED, *layout.PROFILE):
            self.assertIn(f"## {heading}\n", now)

    def test_every_word_the_writing_step_wrote_is_in_it(self) -> None:
        folder = self.role()
        self.researched(folder)
        written: dict[str, str] = {}
        for step in ("research-web.md", "research-writing.md"):
            written |= roles.sections(demo.shipped(step))[1]
        given = roles.sections(layout.working_notes(folder))[1]
        for heading in (*roles.PREPARED, *layout.PROFILE):
            with self.subTest(heading):
                self.assertEqual(given[heading], written[heading].strip())
        self.assertFalse(draft.needs_research(folder))

    def test_a_new_role_has_nothing_to_draft_from_and_is_researched_first(self) -> None:
        folder = self.role()
        self.assertEqual(layout.working_notes(folder), "")
        self.assertTrue(draft.needs_research(folder))

    def test_the_visible_sections_come_from_it(self) -> None:
        folder = self.role()
        self.researched(folder)
        body = self.body(folder, roles.PREPARATION)
        ranked = layout.want_rows(roles.sections(layout.working_notes(folder))[1][roles.WANT])
        self.assertEqual(len(re.findall(r"(?m)^\| (?!They want|---)", body[layout.WANT])), len(ranked))
        written = roles.sections(demo.shipped("research-writing.md"))[1][roles.LETTER_GAPS]
        said = re.findall(r'(?m)^> "(.+)"$', body[layout.ANSWERS])
        self.assertNotEqual(said, [])
        for answer in said:  # word for word, as the letter and an interview must not differ
            self.assertIn(answer, " ".join(written.split()))

    def test_the_same_answers_are_checked_for_what_you_lack(self) -> None:
        folder = self.role()
        self.assertIn(layout.ANSWERS, layout.answers_in(folder))
        earlier_layout(self.cfg, folder / "Index.md")
        self.assertIn(roles.LETTER_GAPS, layout.answers_in(folder))


class NewerResearch(Tracker):
    """What newer research takes the place of goes to the bin, and what you wrote stays in the note."""

    def log(self, folder: Path) -> str:
        return self.body(folder, roles.APPLICATION)[layout.LOG]

    def binned(self, folder: Path) -> list[str]:
        return sorted(p.name for p in (self.root / ".bin" / folder.name).rglob("*.md"))

    def light(self, news: str) -> Path:
        """A role whose light research found this one piece of news."""
        job = fictional_roles()[0]
        return self.role(job | {"research": job["research"] | {"news": [news]}})

    def test_light_research_that_is_all_in_the_new_one_leaves_nothing_in_the_bin(self) -> None:
        web = demo.shipped("research-web.md")
        [link, *_] = layout.links_in({"": web})
        folder = self.light(f"**Hiring:** they are growing ([their site]({link})).")
        self.researched(folder)
        self.assertEqual(self.binned(folder), [])
        self.assertNotIn(binned.NAME, self.log(folder))
        self.assertNotIn("they are growing", self.note(folder, roles.COMPANY))

    def test_light_research_whose_source_is_gone_from_the_notes_goes_to_the_bin(self) -> None:
        folder = self.light("**Award:** the best of 2025 ([the jury](https://jury.example/2025)).")
        before = self.note(folder, roles.COMPANY)
        self.researched(folder)
        [kept] = (self.root / ".bin" / folder.name).rglob("Company.md")
        self.assertEqual(files.note_text(kept), before)
        self.assertNotIn(roles.EARLIER, self.body(folder, roles.COMPANY))
        self.assertEqual(self.binned(folder), ["Company.md"])  # Preparation had nothing to lose
        self.assertIn(
            f"Copies of its notes from before are in the bin, `{binned.where(self.cfg, kept.parent)}`. ",
            self.log(folder),
        )

    def test_light_research_that_you_changed_goes_to_the_bin(self) -> None:
        folder = self.light("**Hiring:** they are growing.")
        self.change(folder, roles.COMPANY, "## The team\n\n", "## The team\n\nAna leads it, she told me.\n\n")
        self.researched(folder)
        self.assertEqual(self.binned(folder), ["Company.md"])
        self.assertIn("Ana leads it, she told me.", self.body(folder, roles.COMPANY)[roles.EARLIER])

    def test_research_in_depth_that_newer_research_replaces_always_goes_to_the_bin(self) -> None:
        folder = self.light("**Hiring:** they are growing.")
        self.researched(folder)
        self.assertEqual(self.binned(folder), [])
        self.researched(folder, writing=demo.shipped("research-writing.md").replace("Strong", "Partial"))
        self.assertEqual(self.binned(folder), ["Preparation.md"])

    def test_what_you_changed_in_a_section_stays_under_earlier_research(self) -> None:
        folder = self.role()
        self.researched(folder)
        self.change(folder, roles.COMPANY, "## The team\n\n", "## The team\n\nAna leads it, she told me.\n\n")
        self.change(
            folder, roles.PREPARATION, f"## {layout.QUESTIONS}\n\n", f"## {layout.QUESTIONS}\n\nMine first.\n\n"
        )
        self.researched(folder)
        company, prepared = self.body(folder, roles.COMPANY), self.body(folder, roles.PREPARATION)
        self.assertIn("Ana leads it, she told me.", company[roles.EARLIER])
        self.assertIn("Mine first.", prepared[roles.EARLIER])
        self.assertNotIn("Ana leads it", company[layout.TEAM])
        self.assertNotIn(roles.EARLIER, layout.working_notes(folder))  # no draft reads it

    def test_a_section_of_your_own_stays_where_it_is_read_after_the_others(self) -> None:
        folder = self.role()
        for note in (roles.COMPANY, roles.PREPARATION):
            files.write_text(folder / f"{note}.md", self.note(folder, note).rstrip() + "\n\n## People\n\nAna.\n")
        self.researched(folder)
        for note in (roles.COMPANY, roles.PREPARATION):
            self.assertEqual(self.body(folder, note)["People"], "Ana.")
            self.assertEqual(headings(self.note(folder, note)), (*layout.HEADINGS[note], "People"))

    def test_a_bin_that_refuses_stops_it_before_any_call(self) -> None:
        folder = self.role()
        before = {note: self.note(folder, note) for note in roles.NOTES}
        files.write_text(self.root / ".bin", "a file in the bin's place")
        with self.answers(), self.assertRaises(binned.BinError):
            research.deep(folder.name)
        self.assertEqual({note: self.note(folder, note) for note in roles.NOTES}, before)

    def test_a_role_from_before_keeps_its_layout_and_its_earlier_research(self) -> None:
        folder = self.role()
        earlier_layout(self.cfg, folder / "Index.md", {"Mission": "Maps, at first."})
        self.researched(folder)
        self.assertFalse((folder / "Preparation.md").exists())
        self.assertEqual(self.binned(folder), [])
        company = self.body(folder, roles.COMPANY)
        self.assertLessEqual(set(company), {*roles.COMPANY_SECTIONS, roles.EARLIER})
        self.assertIn("Maps, at first.", company[roles.EARLIER])
        self.assertEqual(list(self.body(folder, roles.APPLICATION))[: len(roles.PREPARED)], list(roles.PREPARED))


class WhatADraftCameTo(Tracker):
    """The Application note after a draft: what to reread, the documents, the reason and the log."""

    WHOSE = "**The reason is the AI's.** Make it yours, or take it out."

    def setUp(self) -> None:
        super().setUp()
        self.folder = self.role()

    def drafted(self, *warn: str, again: bool = False, **more: Any) -> dict[str, str]:
        layout.record(self.cfg, self.folder, layout.Drafted(warn=warn, **more), again=again)
        return self.body(self.folder, roles.APPLICATION)

    def test_what_to_reread_is_a_list_to_tick_and_a_failure_stands_above_it(self) -> None:
        body = self.drafted("Cover letter: it is long", bad=["Cover letter: 2 pages"], next_step="Shorten it.")
        self.assertEqual(
            body[layout.REREAD],
            "> [!failure] This draft did not pass its checks\n> - Cover letter: 2 pages\n>\n> Shorten it.\n\n"
            "- [ ] **Cover letter:** It is long.",
        )
        self.assertEqual(self.drafted()[layout.REREAD], "None.")

    def test_a_draft_that_stopped_says_why_at_the_top_and_leaves_the_rest(self) -> None:
        at_first = f"> [!failure] The draft stopped\n> - no browser was found\n>\n> Move the card into {names.TO_DRAFT} to try again."
        for warn, below in (((), layout.NOT_DRAFTED), (("CV: it names Go",), "- [ ] **CV:** It names Go.")):
            if warn:
                self.drafted(*warn, reasons=["Maps save lives"])
            with mock.patch.object(draft, "draft", side_effect=draft.DraftError("no browser was found")):
                draft.generate(self.cfg, self.folder)
            body = self.body(self.folder, roles.APPLICATION)
            self.assertEqual(body[layout.REREAD], f"{at_first}\n\n{below}")
            self.assertIn(f'The draft stopped. "{layout.REREAD}" says why.\n', body[layout.LOG])
        self.assertIn("Maps save lives", body[layout.REASON])
        self.assertNotIn("The draft stopped", self.drafted("CV: it names Go")[layout.REREAD])

    def test_a_draft_that_waits_is_one_short_line_in_the_log(self) -> None:
        with mock.patch.object(draft, "draft", side_effect=llm.CallLimitError(400)):
            draft.generate(self.cfg, self.folder)
        body = self.body(self.folder, roles.APPLICATION)
        waits = f"Drafting is waiting, and the card is back in {names.TO_DRAFT}. Today's limit of 400 calls to the AI is reached."
        self.assertIn(f"{waits}\n", body[layout.LOG])
        self.assertEqual(body[layout.REREAD], layout.NOT_DRAFTED)

    def test_the_log_counts_what_there_is_to_reread_and_never_repeats_it(self) -> None:
        many = [f"Cover letter: sentence {n} says more than your evidence, so read it again" for n in range(9)]
        both = ["CV: fitted to 2 pages with compact spacing", "Cover letter: fitted to 1 page with compact spacing"]
        for more in ({"fitted": both}, {"bad": many, "next_step": "Edit it."}):
            with self.subTest(more):
                line = self.drafted(*many, **more)[layout.LOG].split("** ", 1)[1].splitlines()[0]
                self.assertNotIn("your evidence", line)
                self.assertLessEqual(len(line.split()), layout.ENTRY + 5, line)

    def test_what_you_ticked_stays_ticked_and_what_you_added_stays(self) -> None:
        self.drafted("Cover letter: it is long", "CV: it names Go")
        self.change(self.folder, roles.APPLICATION, "- [ ] **CV:**", "- [x] **CV:**")
        yours = "- [ ] **Ana:** ask her about it\n- [x] Print it\nMy own line."
        self.change(self.folder, roles.APPLICATION, "It is long.\n", f"It is long.\n{yours}\n")
        said = self.drafted("CV: it names Go", "Cover letter: it opens flat")[layout.REREAD]
        self.assertEqual(said, f"- [x] **CV:** It names Go.\n- [ ] **Cover letter:** It opens flat.\n\n{yours}")

    def test_a_check_of_your_own_edit_adds_to_the_list_and_leaves_the_reason(self) -> None:
        self.drafted("CV: it names Go", reasons=["Maps save lives"], whose=self.WHOSE)
        body = self.drafted("Cover letter: it is long", again=True, log="checked again after your edit.")
        self.assertEqual(
            re.findall(r"\*\*(CV|Cover letter|The reason is the AI's)\b", body[layout.REREAD]),
            ["The reason is the AI's", "CV", "Cover letter"],
        )
        self.assertEqual(body[layout.REASON], f"Maps save lives. {layout.IF_NOT_TRUE}")
        self.assertIn("Checked again after your edit.", body[layout.LOG])

    def test_a_reason_you_wrote_over_is_kept_when_the_next_letter_gives_another(self) -> None:
        self.drafted(reasons=["Maps save lives"])
        self.change(self.folder, roles.APPLICATION, "Maps save lives.", "My brother sails.")
        body = self.drafted(reasons=["Ferries reach the islands"])
        self.assertEqual(body[layout.REASON], f"Ferries reach the islands. {layout.IF_NOT_TRUE}")
        self.assertIn("My brother sails.", body[roles.EARLIER])

    def test_documents_have_a_link_to_read_and_one_to_change_and_your_own_row_stays(self) -> None:
        name = self.cfg["applicant_name"]
        for file in (f"{name} - CV (Fennelbridge)", f"{name} - Cover letter (Fennelbridge)"):
            for suffix in (".pdf", ".html"):
                files.write_text(self.folder / f"{file}{suffix}", "x")
        table = self.drafted()[layout.DOCUMENTS]
        self.assertEqual(rows(table), layout.ROWS[roles.APPLICATION, layout.DOCUMENTS])
        self.assertEqual(table.count("\\|PDF]]"), 2)
        self.assertEqual(table.count("\\|Edit]]"), 2)
        mine = "| **Portfolio** | [Mine](<https://robin.example>) | |"
        self.change(self.folder, roles.APPLICATION, table, f"{table}\n{mine}\n\nSent by post too.")
        for page in self.folder.glob("*Cover letter*"):
            page.unlink()
        self.assertEqual(layout.refresh_documents(self.cfg), 1)
        now = self.body(self.folder, roles.APPLICATION)[layout.DOCUMENTS]
        self.assertIn("| **Cover letter** | None yet | None yet |", now)
        self.assertTrue(now.endswith(f"{mine}\n\nSent by post too."), now)
        self.assertEqual(layout.refresh_documents(self.cfg), 0)  # no write, and so no new revision to sync


class TheLog(Tracker):
    """The newest day first, and the newest line first in it, with its time in bold."""

    def log(self, *lines: tuple[datetime, str], text: str = "") -> str:
        text = text or layout.application_note(self.cfg, "Acme, Engineer")
        for when, line in lines:
            text = layout.log_line(text, line, now=when)
        return roles.sections(text)[1][layout.LOG]

    def test_lines_stand_under_their_day_with_the_newest_first(self) -> None:
        log = self.log(
            (datetime(2026, 12, 23, 9, 5), "researched in depth."),
            (datetime(2026, 12, 24, 10, 0), "drafting started at 10:00."),
            (datetime(2026, 12, 24, 10, 12), "drafted the CV and letter."),
        )
        self.assertEqual(
            log,
            "### 24 December\n\n- **10:12** Drafted the CV and letter.\n- **10:00** Drafting started.\n\n"
            "### 23 December\n\n- **09:05** Researched in depth.",
        )

    def test_what_you_wrote_in_it_stays(self) -> None:
        text = roles.with_sections(
            "", {layout.REREAD: "None.", layout.LOG: "Rang them.\n\n### 23 December\n\n- Ana called"}
        )
        log = self.log((datetime(2026, 12, 23, 9, 5), "researched in depth."), text=text)
        self.assertEqual(log, "Rang them.\n\n### 23 December\n\n- **09:05** Researched in depth.\n- Ana called")

    def test_a_note_in_the_layout_before_gets_its_line_as_it_always_did(self) -> None:
        old = roles.application_note(self.cfg, "Acme, Engineer")
        self.assertEqual(layout.log_line(old, "researched in depth."), roles.log_line(old, "researched in depth."))

    def test_a_line_is_known_to_be_there_in_either_layout(self) -> None:
        for note in (roles.application_note, layout.application_note):
            text = layout.log_line(note(self.cfg, "Acme, Engineer"), "drafting started at 10:00.")
            self.assertTrue(layout.is_logged(text, "drafting started at 10:00."))
            self.assertFalse(layout.is_logged(text, "researched in depth."))


class WhichLayoutARoleHas(Tracker):
    def test_an_index_note_alone_tells(self) -> None:
        folder = self.role()
        (folder / "Preparation.md").unlink()
        self.assertTrue(layout.fixed(folder))
        earlier_layout_of = self.role(fictional_roles()[1])
        earlier_layout(self.cfg, earlier_layout_of / "Index.md")
        self.assertFalse(layout.fixed(earlier_layout_of))
        self.assertFalse(layout.fixed(self.root / "Roles" / "Nobody"))

    def test_a_section_of_your_own_with_a_name_of_the_other_layout_changes_nothing(self) -> None:
        def note(*headings: str) -> str:
            return "".join(f"## {h}\n\nText.\n\n" for h in headings)

        new, older = layout.HEADINGS, layout.OLDER_HEADINGS
        for name, yours in (
            (roles.INDEX, ("Details", "At a glance")),
            (roles.COMPANY, ("Culture", "At a glance")),
            (roles.APPLICATION, ("Their words", "Reread before you send")),
        ):
            with self.subTest(name):
                self.assertTrue(layout.is_fixed(name, note(*new[name], yours[0])))
                self.assertFalse(layout.is_fixed(name, note(*older[name], yours[1])))
        self.assertFalse(layout.is_fixed(roles.INDEX, note("Fit", "At a glance", roles.MY_NOTES)))
        self.assertTrue(layout.is_fixed(roles.INDEX, note("At a glance", roles.MY_NOTES)))  # you took out the others

    def test_the_links_of_an_advert_are_read_in_both(self) -> None:
        job = fictional_roles()[0] | {
            "via": "Himalayas",
            "via_url": "https://himalayas.example/1",
            "employer_page": "https://acme.example/jobs/1",
        }
        index = self.note(self.role(job), roles.INDEX)
        self.assertEqual(liveness.employer_page(index), "https://acme.example/jobs/1")
        self.assertEqual(liveness.found_on(index), "https://himalayas.example/1")
        before = "- **Advert:** [Himalayas](https://himalayas.example/1).\n"
        before += "- **Employer's own page:** [acme.example](https://acme.example/jobs/1).\n"
        self.assertEqual(liveness.employer_page(f"## Details\n\n{before}"), "https://acme.example/jobs/1")

    def test_an_index_note_changes_only_in_its_properties_after_it_is_made(self) -> None:
        folder = self.role()
        _, before = roles.sections(self.note(folder, roles.INDEX))
        self.researched(folder)
        layout.record(self.cfg, folder, layout.Drafted())
        draft.set_status(folder / "Index.md", names.READY_TO_APPLY, only_from=names.SHORTLISTED)
        self.assertEqual(roles.sections(self.note(folder, roles.INDEX))[1], before)
