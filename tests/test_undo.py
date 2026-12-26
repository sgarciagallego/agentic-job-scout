"""Tests for undo.py and cards.py: what a card that is moved back takes away, and when nothing is."""

from __future__ import annotations

import contextlib
import io
import itertools
import logging
import os
import re
import shutil
import tempfile
import threading
import time
import unittest
from collections.abc import Callable
from concurrent.futures import wait
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    binned,
    cards,
    collect,
    common,
    draft,
    files,
    headings,
    layout,
    llm,
    names,
    notify,
    properties,
    publish,
    research,
    roles,
    run,
    undo,
    watch,
    website,
    yaml_text,
)
from rolecrawl.liveness import frontmatter

from .support import (
    CFG,
    claude_answers,
    earlier_layout,
    in_the_container,
    made_up_ai,
    no_wait_for_the_disk,
    one_day,
    own_state_folder,
)

ROLE = "Acme, Engineer - UK"
CV, LETTER = "Alex Example - Acme", "Alex Example - Cover letter (Acme)"
DRAFTED = [f"{CV}.html", f"{CV}.pdf", f"{LETTER}.html", f"{LETTER}.pdf"]
ADVERT = "We build maps for hospitals. You will write TypeScript with two designers."
LINK = "https://jobs.example.com/acme/1"
BOLT = '"https://jobs.example.com/bolt/9"'  # another role's, as its note has it
WANTED = "| 1 | TypeScript | Three years of it | Strong |"
OLD: dict[str, Any] = {
    "what_it_does": "Old mission.",
    "news": ["Old news."],
    "values_fit": "Medium",
    "open_to_home": "Yes",
}
NEW: dict[str, Any] = {
    "what_it_does": "New mission",
    "news": ["New news."],
    "values_fit": "Medium",
    "open_to_home": "Yes",
}
MINUTE = undo.UNDO_AFTER


def posting(text: str = ADVERT, **more: Any) -> collect.Advert:
    """The advert as collect reads it from its page."""
    job = {"src": "careers", "co": "acme-board-id", "title": "Engineer", "url": LINK, "text": text} | more
    return collect.Advert(collect.Outcome.FOUND, job, collect.Route.CAREERS)


def ended(ends: threading.Event) -> Callable[..., draft.Outcome]:
    """A draft that goes on until this event."""
    return lambda *_: draft.Outcome() if ends.wait() else draft.Outcome(bad=["never"])


class Board(unittest.TestCase):
    """A board with a clock to set, one role with research and a draft, and Claude and the web played by stand-ins."""

    EARLIER = False  # whether its roles have the layout from before decision 0067, as one nobody has moved does

    def setUp(self) -> None:
        self.prepared = roles.APPLICATION if self.EARLIER else roles.PREPARATION  # the note with what they want most
        self.reason = roles.REASONS if self.EARLIER else layout.REASON
        self.researched = sorted(f"{note}.md" for note in (roles.COMPANY, self.prepared))  # the notes research fills
        self.culture = "Culture" if self.EARLIER else layout.mark(roles.COMPANY, layout.WORKING)  # as cards.json has it
        tmp = Path(tempfile.mkdtemp(prefix="rolecrawl-undo-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        own_state_folder(self)
        no_wait_for_the_disk(self)
        self.root = tmp / "Job search"
        for name in ("watch", "cards"):  # what is logged is asserted where it matters, and is no part of the output
            quiet = logging.NullHandler()
            logging.getLogger(name).addHandler(quiet)
            self.addCleanup(logging.getLogger(name).removeHandler, quiet)
        self.cfg: dict[str, Any] = CFG | {
            "vault": str(tmp),
            "tracker_dir": self.root,
            "roles_dir": self.root / "Roles",
            "roles_folder": "Job search/Roles",
            "apps_dir": None,
            "keep_binned_days": 30,
            "applicant_name": "Alex Example",
        }
        self.now = time.time()
        self.claude = self.stand_in(research, "light", return_value=dict(NEW))
        self.web = self.stand_in(collect, "advert", return_value=posting())
        self.alert = self.stand_in(notify, "send")
        claude_answers(self)
        self.stand_in(time, "time", side_effect=lambda: self.now)
        self.stand_in(binned, "now", side_effect=lambda: datetime.fromtimestamp(self.now))
        self.stand_in(files, "write_text", side_effect=self.write_as_the_disk_does(files.write_text))
        self.stand_in(watch, "config", return_value=self.cfg)
        self.watcher = self.start()

    def stand_in(self, where: Any, name: str, **answer: Any) -> mock.Mock:
        patch = mock.patch.object(where, name, **answer)
        self.addCleanup(patch.stop)
        made: mock.Mock = patch.start()
        return made

    def write_as_the_disk_does(self, write: Callable[..., None]) -> Callable[..., None]:
        """A note that rolecrawl writes gets a time a moment after the one cards.told() kept just before."""

        def written(path: Path, text: str, flush: bool = False) -> None:
            write(path, text, flush=flush)
            if flush:  # only common.write_note asks for it
                self.dated(path, 0.1)

        return written

    def start(self) -> watch.Watcher:
        """A watcher that has just started, with its clock on the test's."""
        w = watch.Watcher(self.cfg)
        w.clock = lambda: self.now
        self.addCleanup(w.pool.shutdown)
        self.addCleanup(w.add_pool.shutdown)
        return w

    # ---------- the role ----------

    def role(
        self, status: str, name: str = ROLE, documents: bool = True, deep: bool = True, typed: bool = True, **props: str
    ) -> Path:
        """A role as rolecrawl writes it: published with light research, then researched in depth and drafted.

        With `typed`, you have written in its note since.
        """
        job = {
            "src": "ashby", "co": "Acme", "title": "Engineer", "url": LINK, "text": ADVERT, "research": dict(OLD),
            "verdict": {
                "decision": "include", "remote": "UK", "skills_fit": "High", "values": "Medium", "reason": "Good.",
                "hiring_for": "Maps.", "gaps": "", "open_to_home": "Yes",
            },
            "pay_info": {"pay_min": 60000, "pay_max": 70000, "pay_basis": "Advertised", "pay_advertised": "£60k", "detail": "d"},
        }  # fmt: skip
        with mock.patch.object(publish, "note_name", return_value=name):
            index = publish.write_note(job, self.cfg, status)
        assert index is not None
        if self.EARLIER:
            earlier_layout(self.cfg, index, layout.light_in_earlier_sections(OLD))
        if deep:
            found = {h: f"Deep {h}." for h in research.WEB_SECTIONS} | {h: f"Prepared {h}." for h in roles.PREPARED}
            found |= {layout.GLANCE: "- **What it does:** Deep Mission.", layout.WORKING: "Deep Culture."}
            found[roles.WANT] = f"| # | Want | Evidence | Strength |\n|---|---|---|---|\n{WANTED}"
            with (
                mock.patch.object(research, "config", return_value=self.cfg),
                mock.patch.object(research, "find_role", return_value=index.parent),
                mock.patch.object(research, "read_evidence", return_value="evidence"),
                mock.patch.object(research, "find_out", return_value=found),
                mock.patch.object(research, "write_up", return_value={}),
            ):
                research.deep(name)
            for home in {self.root, self.cfg["apps_dir"]} - {None}:  # the light research that this replaced
                shutil.rmtree(home / ".bin" / name, ignore_errors=True)
                with contextlib.suppress(OSError):
                    (home / ".bin").rmdir()
        if documents:
            for document in DRAFTED:
                files.write_text(index.parent / document, f"the {document}")
                self.dated(index.parent / document, -3600)
            draft.record(self.cfg, index.parent, draft.Outcome(reasons=["They map hospitals"]))
        if not typed:
            return index
        text = index.read_text(encoding="utf-8").replace(roles.YOUR_NOTES, "I met their designer.")
        text = text.replace('motivation: ""', "motivation:").replace("motivation:", 'motivation: "Maps save lives"')
        for key, value in props.items():
            text = re.sub(rf"(?m)^{key}:.*$", f"{key}: {value}", text)
        files.write_text(index, text)
        self.dated(index, -600)
        return index

    def dated(self, path: Path, after: float) -> None:
        """Give a file a time this many seconds after now, or before it."""
        os.utime(path, (self.now + after,) * 2)

    def then_drag(self, index: Path, to: str) -> Callable[..., dict[str, str]]:
        """Claude's research, during which you move the card."""

        def answer(*_: Any) -> dict[str, str]:
            self.drag(index, to)
            return dict(NEW)

        return answer

    def drag(self, index: Path, to: str, edit: Callable[[str], str] = str) -> None:
        """Move a card as Obsidian does: the note is saved at once, with the quotes round its properties gone."""
        text = re.sub(r'(?m)^(\w+): "([^"]*)"$', r"\1: \2", index.read_text(encoding="utf-8"))
        text = edit(re.sub(r"(?m)^status:.*$", f"status: {to}", text))
        files.write_text(index, text)
        self.dated(index, 0)

    def wait(self, seconds: float) -> None:
        """Let time pass, with a look at the board every two seconds as the watcher takes them."""
        for _ in range(int(seconds // watch.POLL)):
            self.now += watch.POLL
            self.look()

    def look(self) -> None:
        if self.cfg["roles_dir"].is_dir() or not cards.any_known():
            self.assertTrue(self.watcher.look())
        else:  # its roles are away, as a disk that is taken out has them
            self.assertRaises(roles.VaultAwayError, self.watcher.look)
        self.watcher.add_pool.submit(int).result()  # what a look gave to the pools has ended
        wait(self.watcher.drafting.values())
        wait([kind.asked for kind in self.watcher.waits.values() if kind.asked])

    def moved_back(self, index: Path, to: str, edit: Callable[[str], str] = str) -> None:
        """The watcher has seen the card where it is, then you move it, and well over a minute passes."""
        self.wait(6)
        self.drag(index, to, edit)
        self.wait(MINUTE + 10)

    # ---------- what became of it ----------

    def note(self, index: Path, name: str = roles.APPLICATION) -> str:
        return (index.parent / f"{name}.md").read_text(encoding="utf-8")

    def status(self, index: Path) -> str:
        return publish.Role(index, False, index.read_text(encoding="utf-8")).value("status")

    def log_of(self, index: Path) -> str:
        """The Log of its Application note, without the dates, in the words of the earlier layout."""
        log = roles.sections(self.note(index))[1].get(roles.LOG, "")
        if self.EARLIER:
            return re.sub(r"(?m)^- \d{4}-\d\d-\d\d: ", "- ", log)
        lines = re.findall(r"(?m)^- \*\*\d\d:\d\d\*\* (.+)$", log)
        return "\n".join(f"- {line[0].lower()}{line[1:]}" for line in reversed(lines))

    def wants(self, index: Path) -> list[str]:
        """What a draft would aim at."""
        return draft.top_wants(layout.working_notes(index.parent))

    def documents(self, index: Path) -> list[str]:
        return [name for name in DRAFTED if (index.parent / name).exists()]

    def in_bin(self, name: str = ROLE) -> dict[str, list[str]]:
        """What the bin has of a role: the files in each item, by what the item is called."""
        home = self.root / ".bin" / name
        items = sorted(home.iterdir()) if home.is_dir() else []
        return {i.name[18:]: sorted(p.name for p in i.iterdir() if p.name != binned.ABOUT) for i in items}

    def binned_text(self, what: str, name: str) -> str:
        [item] = [i for i in (self.root / ".bin" / ROLE).iterdir() if i.name.endswith(what)]
        return (item / name).read_text(encoding="utf-8")

    def assert_yours_is_there(self, index: Path) -> None:
        text = index.read_text(encoding="utf-8")
        self.assertIn("I met their designer.", text)
        self.assertIn("Maps save lives", text)

    def assert_nothing_went(self, index: Path) -> None:
        self.assertEqual(self.documents(index), DRAFTED)
        self.assertEqual(self.in_bin(), {})
        self.assertIn(WANTED, self.note(index, self.prepared))
        self.claude.assert_not_called()


class WhatAMoveBackUndoes(Board):
    def test_from_ready_to_apply_or_draft_failed_to_shortlisted_the_draft_goes_to_the_bin(self) -> None:
        for was in ("Ready to apply", "Draft failed"):
            with self.subTest(was):
                index = self.role(was, f"{was}, Engineer")
                own = index.parent / "Portfolio.pdf"
                own.write_bytes(b"yours")
                self.moved_back(index, "Shortlisted")
                self.assertEqual(self.documents(index), [])
                self.assertEqual(self.in_bin(index.parent.name), {"CV and cover letter": DRAFTED})
                self.assertTrue(own.exists())
                self.assertEqual(self.status(index), "Shortlisted")
                self.assert_yours_is_there(index)
                self.assertIn(WANTED, self.note(index, self.prepared))  # the research stays
        self.claude.assert_not_called()

    def test_a_card_moved_back_on_a_device_where_status_is_a_list_is_undone_too(self) -> None:
        index = self.role("Ready to apply")
        self.moved_back(index, "\n  - Shortlisted")
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_status_saved_again_as_a_list_of_one_is_no_move(self) -> None:
        for status in ("Shortlisted", "Ready to apply", "Applied"):
            with self.subTest(status):
                index = self.role(status, f"{status}, Engineer")
                self.wait(6)
                self.drag(index, f"\n  - {status}")
                saved = index.read_text(encoding="utf-8")
                self.wait(MINUTE + 10)
                card = cards.known(index.parent.name)
                assert card is not None
                self.assertEqual((card.status, card.back, card.applied), (status, None, ""))
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertEqual(self.in_bin(index.parent.name), {})
                self.assertEqual(index.read_text(encoding="utf-8"), saved)
        self.claude.assert_not_called()
        self.alert.assert_not_called()

    def test_the_application_note_says_where_the_draft_went_and_no_longer_has_its_links_or_reasons(self) -> None:
        index = self.role("Ready to apply")
        self.assertIn("They map hospitals", roles.sections(self.note(index))[1][self.reason])
        self.moved_back(index, "Shortlisted")
        self.assertRegex(
            self.log_of(index),
            r"- you moved the card back into Shortlisted, so its CV and cover letter are in the bin, "
            r"`Job search/\.bin/Acme, Engineer - UK/\S+ CV and cover letter`\. They go for good after \d+ \w+ \d{4}\.$",
        )
        sections = roles.sections(self.note(index))[1]
        if self.EARLIER:
            self.assertNotIn(roles.DOCUMENTS, sections)
            self.assertEqual(sections[roles.REASONS], f"Prepared {roles.REASONS}.")
            self.assertIn("They map hospitals", sections[roles.EARLIER])  # you may have changed the list, so it is kept
        else:
            self.assertNotIn(CV, sections[roles.DOCUMENTS])
            self.assertEqual((sections[layout.REREAD], sections[layout.REASON]), (layout.NOT_DRAFTED, layout.NO_REASON))
            self.assertNotIn("They map hospitals", self.note(index))  # it is known as rolecrawl's own
        [item] = (self.root / ".bin" / ROLE).iterdir()
        about = (item / binned.ABOUT).read_text(encoding="utf-8")
        self.assertIn("You moved the card back into Shortlisted.", about)

    def test_from_shortlisted_to_to_add_the_research_goes_to_the_bin_and_is_done_again(self) -> None:
        index = self.role("Shortlisted", documents=False)
        company, prepared = self.note(index, roles.COMPANY), self.note(index, self.prepared)
        self.moved_back(index, "To add")
        self.assertEqual(self.status(index), "Shortlisted")
        self.claude.assert_called_once()
        self.assertEqual(self.claude.call_args.args[:3], ("Acme", "Engineer", LINK))
        self.assertIn("New mission", self.note(index, roles.COMPANY))
        self.assertNotIn("Deep Mission", self.note(index, roles.COMPANY))
        self.assertNotIn(WANTED, self.note(index, self.prepared))
        self.assertEqual(self.in_bin(), {"Research": self.researched})
        self.assertEqual(self.binned_text("Research", "Company.md"), company)  # the whole notes, as they were
        self.assertEqual(self.binned_text("Research", f"{self.prepared}.md"), prepared)
        self.assertRegex(
            self.log_of(index), r"researched again.* Copies of its notes from before are in the bin, `[^`]+ Research`\."
        )
        self.assert_yours_is_there(index)
        self.alert.assert_not_called()

    def test_the_website_it_finds_goes_into_an_empty_property_in_the_same_write_as_the_status(self) -> None:
        for n, (typed, kept) in enumerate({"": "https://www.acme.example", "https://mine.example": ""}.items()):
            with self.subTest(typed):
                index = self.role("Shortlisted", f"Acme {n}, Engineer", documents=False)
                files.write_text(index, website.filled(files.note_text(index), typed))
                self.claude.side_effect = lambda *_: NEW | {"website": "https://www.acme.example/?utm_source=x"}
                with mock.patch.object(common, "write_note", side_effect=common.write_note) as write:
                    self.moved_back(index, "To add")
                writes = [call.args[1] for call in write.call_args_list if call.args[0] == index]
                self.assertEqual([frontmatter(text, "status") for text in writes], ["Adding", "Shortlisted"])
                self.assertEqual(frontmatter(files.note_text(index), "website"), kept or typed)
                self.assertEqual(self.status(index), "Shortlisted")

    def test_from_ready_to_apply_to_to_add_both_go(self) -> None:
        for was in ("Ready to apply", "Draft failed"):
            with self.subTest(was):
                self.claude.reset_mock()
                index = self.role(was, f"{was}, Engineer")
                self.moved_back(index, "To add")
                self.wait(10)
                self.assertEqual(self.documents(index), [])
                self.assertEqual(
                    self.in_bin(index.parent.name),
                    {"CV and cover letter": DRAFTED, "Research": self.researched},
                )
                self.assertEqual(self.status(index), "Shortlisted")
                self.claude.assert_called_once()

    def test_a_status_typed_with_quotes_is_the_same_move_as_a_drag(self) -> None:
        index = self.role("Ready to apply")
        self.moved_back(index, '"Shortlisted"')
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_card_moved_forward_or_to_a_column_that_undoes_nothing_keeps_everything(self) -> None:
        for was, to in (("Shortlisted", "Ready to apply"), ("Ready to apply", "Applied"), ("Draft failed", "Offer")):
            with self.subTest(f"{was} to {to}"):
                index = self.role(was, f"{was}, {to}")
                self.moved_back(index, to)
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertEqual(self.in_bin(index.parent.name), {})
        self.claude.assert_not_called()

    def test_the_documents_in_documents_dir_go_to_the_bin_there(self) -> None:
        self.cfg["apps_dir"] = self.root.parent / "Applications"
        index = self.role("Ready to apply", documents=False)
        docs = self.cfg["apps_dir"] / ROLE
        docs.mkdir(parents=True)
        for name in DRAFTED:
            files.write_text(docs / name, name)
            self.dated(docs / name, -3600)
        self.moved_back(index, "To add")
        self.wait(10)
        self.assertEqual(list(docs.iterdir()), [])
        found = sorted(p.name[18:] for p in (self.cfg["apps_dir"] / ".bin" / ROLE).iterdir())
        self.assertEqual(found, ["CV and cover letter", "Research"])

    def test_with_its_documents_folder_away_the_log_says_that_none_moved(self) -> None:
        index = self.role("Ready to apply", documents=False)
        self.cfg["apps_dir"] = self.root.parent / "A disk that is not in"
        self.moved_back(index, "Shortlisted")
        self.assertIn("Its CV and cover letter are not in", self.log_of(index))
        self.assertFalse(self.cfg["apps_dir"].exists())


class TheMinute(Board):
    def test_nothing_happens_before_it_is_over(self) -> None:
        for to in ("Shortlisted", "To add"):
            with self.subTest(to):
                index = self.role("Ready to apply", f"Acme, {to}")
                self.wait(6)
                self.drag(index, to)
                self.wait(MINUTE - 4)
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertEqual(self.status(index), to)
        self.claude.assert_not_called()

    def test_a_slip_dragged_back_within_it_changes_nothing(self) -> None:
        index = self.role("Ready to apply")
        for slip in ("Shortlisted", "To add"):
            self.wait(6)
            self.drag(index, slip)
            self.wait(20)
            self.drag(index, "Ready to apply")
            self.wait(MINUTE * 2)
        self.assert_nothing_went(index)
        self.assertEqual(self.log_of(index).count("\n"), 1)  # the research and the draft, and no more

    def test_a_card_dragged_a_moment_after_you_typed_in_its_note_is_still_your_move(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Ready to apply", lambda t: t.replace("Maps save lives", "I was a nurse"))
        self.now += 1
        self.look()
        self.now += 1
        self.drag(index, "Shortlisted")
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_role_that_was_just_added_can_be_moved_back_before_the_first_look(self) -> None:
        index = self.role("Shortlisted", documents=False, deep=False, typed=False)
        self.now += 1
        self.drag(index, "To add")
        self.wait(MINUTE + 10)
        self.claude.assert_called_once()
        self.assertEqual(self.in_bin(), {"Research": ["Company.md"]})

    def test_a_card_moved_on_within_it_does_what_the_last_column_asks(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")
        self.wait(20)
        self.drag(index, "To add")
        self.wait(MINUTE + 20)
        self.assertEqual(sorted(self.in_bin()), ["CV and cover letter", "Research"])
        other = self.role("Ready to apply", "Bolt, Engineer")
        self.wait(6)
        self.drag(other, "To add")
        self.wait(20)
        self.drag(other, "Shortlisted")
        self.wait(MINUTE + 20)
        self.assertEqual(self.in_bin("Bolt, Engineer"), {"CV and cover letter": DRAFTED})
        self.claude.assert_called_once()  # for the first

    def test_a_note_written_in_during_it_starts_the_minute_again_and_is_kept(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")
        self.wait(40)
        self.drag(index, "Shortlisted", lambda t: t.replace("Maps save lives", "I was a nurse"))
        self.wait(40)
        self.assertEqual(self.documents(index), DRAFTED)
        self.wait(30)
        self.assertEqual(self.documents(index), [])
        self.assertIn("I was a nurse", index.read_text(encoding="utf-8"))

    def test_a_card_that_slips_into_adding_goes_back_to_the_column_it_came_from(self) -> None:
        for was in ("Ready to apply", "Draft failed", "Applied", "Shortlisted"):
            with self.subTest(was):
                index = self.role(was, f"Acme, {was}")
                self.moved_back(index, "Adding")
                self.assertEqual(self.status(index), was)
                self.assert_nothing_went(index)
                self.assertIn(f"it is in {was} now", self.log_of(index))

    def test_one_that_goes_on_from_adding_is_moved_back_from_the_column_before_it(self) -> None:
        for to, went in (("Shortlisted", ["CV and cover letter"]), ("To add", ["CV and cover letter", "Research"])):
            with self.subTest(to):
                index = self.role("Ready to apply", f"Acme, {to}")
                self.wait(6)
                self.drag(index, "Adding")
                self.wait(20)
                self.drag(index, to)
                self.wait(MINUTE + 20)
                self.assertEqual(self.documents(index), [])
                self.assertEqual(sorted(self.in_bin(index.parent.name)), went)
                self.assertEqual(self.status(index), "Shortlisted")

    def test_one_that_goes_from_to_add_to_adding_goes_back_to_where_it_was_before_both(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        for slip in ("To add", "Adding"):
            self.drag(index, slip)
            self.wait(20)
        self.wait(MINUTE)
        self.assertEqual(self.status(index), "Ready to apply")
        self.assert_nothing_went(index)

    def test_a_card_moved_to_to_draft_within_it_is_drafted(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")
        self.wait(20)
        with mock.patch.object(draft, "generate", return_value=draft.Outcome()) as generate:
            self.drag(index, "To draft")
            self.wait(MINUTE * 2)
        generate.assert_called_once()
        self.assert_nothing_went(index)


class WhenItIsNotCertain(Board):
    """Every way a card can look moved back without anyone moving it, or without rolecrawl knowing what came before."""

    def before_this_version(self) -> None:
        """Nothing is known of any card, as in a home that an earlier version wrote."""
        common.saved(cards.CARDS).unlink()

    def test_the_first_look_after_an_update_takes_nothing_away(self) -> None:
        index = self.role("Ready to apply")
        self.before_this_version()
        self.drag(index, "Shortlisted")
        self.wait(MINUTE * 2)
        self.assert_nothing_went(index)
        self.assertNotIn("moved", self.log_of(index))

    def test_a_role_already_at_to_add_after_an_update_goes_to_shortlisted_and_says_why(self) -> None:
        index = self.role("To add")
        self.before_this_version()
        self.wait(MINUTE + 10)
        self.assertEqual(self.status(index), "Shortlisted")
        self.assert_nothing_went(index)
        self.assertIn("rolecrawl was not certain that you moved it", self.log_of(index))
        self.alert.assert_called_once()

    def test_a_move_made_while_the_watcher_was_off_keeps_the_documents_and_researches_again(self) -> None:
        shortlisted, to_add = self.role("Ready to apply"), self.role("Ready to apply", "Bolt, Engineer")
        self.wait(6)
        self.now += 3600  # the watcher is off, and the cards could be in Applied for most of it
        self.drag(shortlisted, "Shortlisted")
        self.drag(to_add, "To add")
        self.now += 10
        self.watcher = self.start()
        self.wait(MINUTE + 20)
        self.assert_no_documents_went(shortlisted, to_add)
        self.assertIn("could have been in Applied", self.log_of(shortlisted))
        self.assertEqual(self.status(to_add), "Shortlisted")
        self.assertEqual(self.in_bin("Bolt, Engineer"), {"Research": self.researched})
        self.claude.assert_called_once()

    def assert_no_documents_went(self, *indexes: Path) -> None:
        for index in indexes:
            self.assertEqual(self.documents(index), DRAFTED)
            self.assertNotIn("CV and cover letter", self.in_bin(index.parent.name))

    def test_a_move_seen_long_after_it_was_made_keeps_the_documents(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")  # on a phone with no signal
        text, moved = index.read_text(encoding="utf-8"), self.now
        self.drag(index, "Ready to apply")
        self.dated(index, -1)  # the watcher's copy, which has not changed yet
        self.wait(1800)
        files.write_text(index, text)
        os.utime(index, (moved, moved))
        self.wait(MINUTE + 10)
        self.assert_no_documents_went(index)

    def test_a_computer_that_slept_did_not_see_where_the_card_went(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.now += 8 * 3600
        self.drag(index, "Shortlisted")
        self.wait(MINUTE + 10)
        self.assert_no_documents_went(index)

    def test_a_watcher_started_again_a_moment_later_still_sees_the_move(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        watch.beat(False, self.now)
        self.drag(index, "Shortlisted")
        self.now += 20
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_watcher_stopped_during_the_minute_does_it_after_it_starts_again(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")
        self.wait(20)
        watch.beat(False, self.now)
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_one_that_stayed_off_after_that_keeps_the_documents(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")
        self.wait(20)
        watch.beat(False, self.now)
        self.now += 7200
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assert_no_documents_went(index)

    def test_an_old_copy_that_arrives_late_takes_nothing_away(self) -> None:
        for old in ("Shortlisted", "To add"):
            with self.subTest(old):
                index = self.role(old, f"Acme, {old}")
                text, when = index.read_text(encoding="utf-8"), index.stat().st_mtime
                self.drag(index, "Ready to apply")
                self.wait(6)
                files.write_text(index, text)
                os.utime(index, (when, when))  # a sync tool keeps the time it was saved
                self.wait(MINUTE + 10)
                self.assert_no_documents_went(index)
                self.assertIn(WANTED, self.note(index, self.prepared))
                self.assertEqual(self.status(index), "Shortlisted" if old == "Shortlisted" else "Ready to apply")
        self.claude.assert_not_called()

    def test_a_copy_edited_on_a_device_that_was_behind_takes_nothing_away(self) -> None:
        for to in ("Shortlisted", "To add"):
            with self.subTest(to):
                index = self.role("Ready to apply", f"Acme, {to}")
                self.moved_back(index, to, lambda t: t.replace("Maps save lives", "Written on a phone that was behind"))
                self.assert_nothing_went(index)
                self.assertIn("rolecrawl was not certain that you moved it", self.log_of(index))
                self.assertIn("Written on a phone", index.read_text(encoding="utf-8"))
                self.assertEqual(self.status(index), "Shortlisted" if to == "Shortlisted" else "Ready to apply")

    def test_a_plugin_that_keeps_a_property_of_its_own_does_not_make_it_uncertain(self) -> None:
        index = self.role("Ready to apply")
        self.moved_back(index, "Shortlisted", lambda t: t.replace("status:", "updated: 2026-12-23T10:00\nstatus:", 1))
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_tag_or_a_property_of_yours_changed_on_a_device_that_was_behind_keeps_the_documents(self) -> None:
        for name, edit in (
            ("a tag", lambda t: t.replace("status:", "tags:\n  - favourite\nstatus:", 1)),
            ("a new property", lambda t: t.replace("status:", "recruiter: Sam\nstatus:", 1)),
            ("a changed one", lambda t: t.replace("stars: 3", "stars: 4")),
            ("a list", lambda t: t.replace("  - Ana", "  - Ana\n  - Li")),
            ("one taken away", lambda t: t.replace("stars: 3\n", "")),
        ):
            with self.subTest(name):
                index = self.role("Ready to apply", f"Acme, {name}")
                text = index.read_text(encoding="utf-8").replace("status:", "stars: 3\nknows:\n  - Ana\nstatus:", 1)
                files.write_text(index, text)
                self.dated(index, -600)
                self.moved_back(index, "Shortlisted", edit)
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertEqual(self.in_bin(index.parent.name), {})
                self.assertIn("rolecrawl was not certain that you moved it", self.log_of(index))

    def test_a_clock_that_was_ahead_leaves_no_card_uncertain_until_that_time_comes(self) -> None:
        index = self.role("Draft failed")
        self.now += 5 * 3600  # this computer's clock is wrong, and rolecrawl sets a status by it
        draft.set_status(index, "Ready to apply", only_from="Draft failed")
        self.wait(10)
        self.now -= 5 * 3600
        self.wait(6)
        self.drag(index, "Shortlisted")
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_after_a_clock_that_was_ahead_the_advice_in_the_log_works(self) -> None:
        index = self.role("Ready to apply")
        self.now += 5 * 3600
        draft.set_status(index, "Draft failed", only_from="Ready to apply")
        self.now -= 5 * 3600
        self.drag(index, "Shortlisted")  # before any look at the board with the clock put right
        self.wait(MINUTE + 10)
        self.assert_no_documents_went(index)
        self.assertIn("rolecrawl was not certain that you moved it", self.log_of(index))
        self.drag(index, "Ready to apply")
        self.wait(10)
        self.drag(index, "Shortlisted")
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_an_old_copy_takes_nothing_away_after_a_clock_that_was_ahead(self) -> None:
        for name, saved in (("a right time", 0.0), ("a time ahead", 5 * 3600.0)):
            with self.subTest(name):
                index = self.role("Shortlisted", f"Acme, {name}")
                text, when = index.read_text(encoding="utf-8"), self.now + saved
                self.now += 5 * 3600 + 60
                draft.set_status(index, "Ready to apply", only_from="Shortlisted")
                self.wait(10)
                self.now -= 5 * 3600
                self.wait(6)
                files.write_text(index, text)
                os.utime(index, (when, when))
                self.wait(MINUTE * 3)
                self.assert_no_documents_went(index)

    def test_a_status_half_typed_is_no_column_and_forgets_nothing(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        for typed in ("Short", ""):
            self.drag(index, typed)
            self.wait(MINUTE * 2)
        self.assert_nothing_went(index)
        self.drag(index, "Shortlisted")
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_note_read_in_the_moment_it_is_written_forgets_nothing(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        text, when = index.read_text(encoding="utf-8"), index.stat().st_mtime
        index.write_bytes(b"")
        os.utime(index, (when, when))
        self.look()
        files.write_text(index, text)
        os.utime(index, (when, when))
        self.moved_back(index, "Shortlisted")
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_role_whose_folder_you_renamed_is_still_known(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        new = index.parent.with_name("Acme, the good one") / index.name
        index.parent.rename(new.parent)
        files.write_text(new, new.read_text(encoding="utf-8").replace(f"/{ROLE}/", f"/{new.parent.name}/"))
        self.dated(new, 0)
        self.moved_back(new, "Shortlisted")
        self.assertEqual(self.in_bin(new.parent.name), {"CV and cover letter": DRAFTED})
        self.assertIsNone(cards.known(ROLE))

    def test_one_that_shares_its_advert_with_a_role_that_is_there_is_another(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        copy = index.parent.with_name("Acme, a copy")
        shutil.copytree(index.parent, copy)
        self.wait(6)
        self.assertIsNotNone(cards.known(ROLE))
        self.assertIsNotNone(cards.known(copy.name))

    def test_a_time_ahead_of_the_clock_is_not_trusted_for_the_documents(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")
        self.dated(index, 3 * 24 * 3600)
        self.wait(MINUTE * 2)
        self.assert_no_documents_went(index)

    def test_what_is_kept_about_the_cards_can_be_lost_or_damaged(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        for damage in ("{", '["a list"]', f'{{"{ROLE}": {{"status": 3}}}}', f'{{"{ROLE}": "Ready to apply"}}'):
            with self.subTest(damage):
                common.saved(cards.CARDS).write_text(damage, encoding="utf-8")
                self.watcher = self.start()
                self.drag(index, "Shortlisted")
                self.wait(MINUTE + 10)
                self.assert_nothing_went(index)
                self.drag(index, "Ready to apply")

    def test_what_happened_is_logged_once_when_that_it_did_cannot_be_saved(self) -> None:
        for name, taken in (("binned", True), ("kept", False)):
            with self.subTest(name):
                index = self.role("Ready to apply", f"Acme, {name}", applied="" if taken else "2026-12-10")
                self.wait(6)
                self.drag(index, "Shortlisted")
                self.wait(20)
                before = self.log_of(index).count("\n")
                with mock.patch.object(common, "update_state", side_effect=OSError(28, "No space left on device")):
                    self.wait(MINUTE * 3)
                self.wait(MINUTE * 3)
                self.assertEqual(self.documents(index), [] if taken else DRAFTED)
                self.assertEqual(self.log_of(index).count("\n"), before + 1)

    def test_a_status_it_set_and_could_not_save_is_no_move_of_yours(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        with mock.patch.object(common, "update_state", side_effect=OSError(28, "No space left on device")):
            draft.set_status(index, "Shortlisted", only_from="Ready to apply")
            self.wait(10)
        self.wait(MINUTE * 2)
        self.assert_nothing_went(index)

    def test_a_state_folder_that_takes_no_writes_stops_no_card(self) -> None:
        index, other = self.role("Ready to apply"), self.role("Not applying", "Bolt, Engineer")
        with mock.patch.object(common, "update_state", side_effect=common.StateBusyError("busy")):
            self.wait(MINUTE + 10)
        self.assertFalse(other.exists())
        self.assert_nothing_went(index)
        self.alert.assert_not_called()

    def test_a_file_that_cannot_be_saved_is_logged_once_until_it_can_be_again(self) -> None:
        cards_there = [self.role("Ready to apply", f"{name}, Engineer") for name in ("Acme", "Bolt", "Core")]
        self.wait(6)
        full = mock.patch.object(common, "update_state", side_effect=OSError(28, "No space left on device"))
        for to in ("Draft failed", "Ready to apply"):  # there is room in between, so the second time is said too
            with self.subTest(to), self.assertLogs("cards", "INFO") as said:
                with full:
                    for index in cards_there:
                        self.drag(index, to)
                        self.wait(10)
                    cards.told("Dale, Engineer", to, "")
                self.wait(10)
            [line] = [r.getMessage() for r in said.records]
            self.assertIn("cards.json could not be saved", line)
            self.assertIn("No space left on device", line)

    def test_a_save_with_nothing_to_change_does_not_say_that_there_is_room_again(self) -> None:
        cards.told("Acme", "Shortlisted", "")
        with self.assertLogs("cards", "INFO") as said:
            for _ in range(3):
                with mock.patch.object(common, "save_state", side_effect=OSError(28, "No space left on device")):
                    cards.told("Bolt", "Shortlisted", "")
                    cards.settled("Acme")
        self.assertEqual(len(said.records), 1)


class MovesRolecrawlMakesItself(Board):
    def test_each_status_it_sets_is_known_as_its_own(self) -> None:
        index = self.role("Draft failed")
        self.wait(6)
        for was, to in (("Draft failed", "Shortlisted"), ("Shortlisted", "To add")):
            self.assertTrue(draft.set_status(index, to, only_from=was))
            self.dated(index, 0)
            now_is = cards.known(ROLE)
            self.assertEqual(now_is and now_is.status, to)
        self.wait(10)
        self.assert_nothing_went(index)

    def test_ctrl_c_on_a_draft_of_a_role_in_ready_to_apply_or_shortlisted(self) -> None:
        for was in ("Ready to apply", "Shortlisted"):
            with self.subTest(was):
                index = self.role(was, f"Acme, {was}")
                self.wait(6)
                with (
                    mock.patch.object(draft, "config", return_value=self.cfg),
                    mock.patch("sys.argv", ["draft", index.parent.name]),
                    mock.patch.object(draft, "stop_if_it_cannot_start"),
                    mock.patch.object(draft, "generate", side_effect=lambda *_: self.stopped()),
                    contextlib.redirect_stderr(io.StringIO()),
                    self.assertRaises(KeyboardInterrupt),
                ):
                    draft.main()
                self.assertEqual(self.status(index), was)
                self.wait(MINUTE + 10)
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertEqual(self.in_bin(index.parent.name), {})

    def stopped(self) -> None:
        self.wait(10)  # the watcher sees the card in Drafting meanwhile
        raise KeyboardInterrupt

    def test_a_restored_role_keeps_what_it_has(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Not applying")
        self.wait(MINUTE + 10)
        self.assertFalse(index.exists())
        roles.restore(self.cfg, ROLE)
        self.wait(MINUTE + 10)
        self.assertEqual(self.status(index), "Shortlisted")
        self.assert_nothing_went(index)

    def test_a_card_a_device_left_at_an_old_status_name_and_a_draft_queued_again(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        with mock.patch.dict(names.RENAMED, {"To review": "Shortlisted"}):
            self.drag(index, "To review")
            self.wait(MINUTE + 10)
        self.assertEqual(self.status(index), "Shortlisted")
        self.assert_nothing_went(index)


class WhatAnEmployerMayHave(Board):
    def test_a_role_moved_back_from_a_column_after_applying_keeps_its_documents(self) -> None:
        for was in ("Applied", "Interviewing", "Offer", "Rejected"):
            for to in ("Shortlisted", "To add"):
                with self.subTest(f"{was} to {to}"):
                    index = self.role(was, f"{was}, {to}")
                    self.moved_back(index, to)
                    self.assertEqual(self.documents(index), DRAFTED)
                    self.assertNotIn("CV and cover letter", self.in_bin(index.parent.name))
                    self.assertEqual(self.status(index), "Shortlisted")

    def test_a_role_with_an_applied_date_keeps_them_and_the_log_says_why(self) -> None:
        index = self.role("Ready to apply", applied="2026-12-10")
        self.moved_back(index, "Shortlisted")
        self.assertEqual(self.documents(index), DRAFTED)
        self.assertEqual(self.in_bin(), {})
        self.assertIn("The employer may have its CV and cover letter, so they stay where they are.", self.log_of(index))

    def test_one_that_goes_back_in_two_steps_keeps_them(self) -> None:
        index = self.role("Applied")
        self.moved_back(index, "Ready to apply")
        self.moved_back(index, "Shortlisted")
        self.assertEqual(self.documents(index), DRAFTED)
        self.assertEqual(self.in_bin(), {})

    def test_one_whose_mark_is_still_owed_keeps_them(self) -> None:
        full = OSError(28, "No space left on device")
        for saved in (True, False):  # whether watch.json could take its name
            with self.subTest(saved=saved):
                index = self.role("Applied", f"Acme, {saved}")
                refused = (
                    contextlib.nullcontext() if saved else mock.patch.object(watch, "save_state", side_effect=full)
                )
                with mock.patch.object(binned, "mark", side_effect=full), refused, self.assertLogs("watch"):
                    self.moved_back(index, "Ready to apply")
                    self.moved_back(index, "Shortlisted")
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertEqual(self.in_bin(index.parent.name), {})

    def test_what_the_letter_they_may_have_used_stays_in_the_note_when_the_company_is_researched_again(self) -> None:
        index = self.role("Applied")
        self.moved_back(index, "To add")
        sections = roles.sections(self.note(index))[1]
        self.assertIn("They map hospitals", sections[self.reason])
        self.assertNotIn(f"Prepared {roles.REASONS}.", self.note(index, self.prepared))
        self.assertIn(CV, sections[roles.DOCUMENTS])


class AStopHalfway(Board):
    def test_one_between_the_bin_and_the_log_still_says_where_the_documents_are(self) -> None:
        for step in ("log_line", "taken"):
            with self.subTest(step):
                index = self.role("Ready to apply", f"Acme, {step}")
                self.wait(6)
                self.drag(index, "Shortlisted")
                where = cards if step == "taken" else roles if self.EARLIER else layout
                stopped = mock.patch.object(where, step, side_effect=KeyboardInterrupt)
                with stopped, self.assertRaises(KeyboardInterrupt):
                    self.wait(MINUTE + 10)
                self.assertEqual(self.documents(index), [])
                watch.beat(False, self.now)
                self.watcher = self.start()
                self.wait(MINUTE + 10)
                self.assertEqual(self.in_bin(index.parent.name), {"CV and cover letter": DRAFTED})
                self.assertNotIn("are not in", self.log_of(index))
                self.assertEqual(self.log_of(index).count("its CV and cover letter are in the bin, `"), 1)
                sections = roles.sections(self.note(index))[1]
                if self.EARLIER:
                    self.assertIn("They map hospitals", sections[roles.EARLIER])
                else:
                    self.assertEqual(sections[layout.REASON], layout.NO_REASON)

    def test_one_before_the_copies_were_in_the_bin_takes_no_research_without_them(self) -> None:
        def none(item: Path, called: dict[Path, str]) -> None:
            pass

        def one_cut_off(item: Path, called: dict[Path, str]) -> None:
            for p, name in called.items():
                (item / name).write_bytes(p.read_bytes()[:40])

        def all_but_one(item: Path, called: dict[Path, str]) -> None:
            for p, name in list(called.items())[1:]:
                (item / name).write_bytes(p.read_bytes())

        for copied in (none, one_cut_off, all_but_one):
            for ends in (KeyboardInterrupt, binned.BinError):  # the watcher is killed, or the bin's drive drops out
                with self.subTest(copied.__name__, ends=ends.__name__):
                    self.claude.reset_mock()
                    index = self.role("Shortlisted", f"Acme, {copied.__name__} {ends.__name__}", documents=False)
                    before = self.note(index, roles.COMPANY)
                    fill = mock.patch.object(binned, "_fill", side_effect=self.stopped(copied, ends))
                    with fill, self.assertLogs("watch"):
                        self.moved_back(index, "To add")
                    self.assertEqual(self.note(index, roles.COMPANY), before)
                    self.watcher = self.start()
                    self.wait(MINUTE * 2)
                    self.assertIn("New mission", self.note(index, roles.COMPANY))
                    self.claude.assert_called_once()
                    self.assertEqual(self.in_bin(index.parent.name)["Research"], self.researched)
                    said = re.findall(r"`[^`]*/(\.bin/[^`]*)`", self.log_of(index))[
                        -1
                    ]  # of the new research, not the first
                    self.assertEqual((self.root / said / "Company.md").read_text(encoding="utf-8"), before)

    def stopped(
        self, copied: Callable[[Path, dict[Path, str]], None], ends: type[BaseException], says: bool = True
    ) -> Any:
        """binned._fill as a kill, or a drive that drops out, leaves it: nothing is tidied. `says` is for its text."""

        def fill(item: Path, called: dict[Path, str], about: str, *_: Any) -> None:
            if says:
                files.write_text(item / binned.ABOUT, about)
            copied(item, called)
            raise ends("stopped")

        return fill

    def test_an_item_of_the_bin_without_its_files_is_not_said_to_have_the_documents(self) -> None:
        def nothing(_: Path, called: dict[Path, str]) -> None:
            for p in called:
                p.unlink()  # as when you move them yourself meanwhile

        for says in (True, False):
            with self.subTest(says=says):
                index = self.role("Ready to apply", f"Acme, {says}")
                self.wait(6)
                self.drag(index, "Shortlisted")
                fill = mock.patch.object(binned, "_fill", side_effect=self.stopped(nothing, KeyboardInterrupt, says))
                with fill, self.assertRaises(KeyboardInterrupt):
                    self.wait(MINUTE + 10)
                watch.beat(False, self.now)
                self.watcher = self.start()
                self.wait(MINUTE + 10)
                self.assertEqual(self.in_bin(index.parent.name), {"CV and cover letter": []})
                self.assertNotIn("cover letter are in the bin", self.log_of(index))
                self.assertIn("Its CV and cover letter are not in", self.log_of(index))

    def test_documents_you_took_away_yourself_are_not_said_to_be_in_an_older_item_of_the_bin(self) -> None:
        index = self.role("Ready to apply")
        self.moved_back(index, "Shortlisted")
        self.drag(index, "Ready to apply")
        self.wait(20)
        self.drag(index, "Shortlisted")
        self.wait(MINUTE + 10)
        self.assertIn("Its CV and cover letter are not in", self.log_of(index))


class ACardThatMovesMeanwhile(Board):
    def test_a_card_moved_back_during_its_draft_keeps_what_the_draft_writes(self) -> None:
        for to in ("Shortlisted", "To add"):
            with self.subTest(to):
                self.claude.reset_mock()
                index = self.role("To draft", f"Acme, {to}")
                ends = threading.Event()
                self.addCleanup(ends.set)
                with mock.patch.object(draft, "generate", side_effect=ended(ends)):
                    self.assertTrue(self.watcher.look())
                    self.assertEqual(self.status(index), "Drafting")
                    self.now += 10
                    for step in ("Ready to apply", to):  # through a column a draft ends in, too
                        self.drag(index, step)
                        self.now += 10
                        self.assertTrue(self.watcher.look())
                    self.now += MINUTE * 2
                    self.assertTrue(self.watcher.look())
                    self.claude.assert_not_called()  # it waits for the draft to end
                    ends.set()
                    self.wait(MINUTE + 10)
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertNotIn("CV and cover letter", self.in_bin(index.parent.name))
                self.assertEqual(self.claude.call_count, to == "To add")
                self.assertEqual(self.status(index), "Shortlisted")

    def test_a_card_moved_back_while_the_draft_command_is_at_work_keeps_what_it_writes(self) -> None:
        index = self.role("Drafting")
        self.wait(6)
        work = common.start_work(draft.work_name(index.parent))
        assert work is not None
        for step in ("Ready to apply", "Shortlisted"):
            self.drag(index, step)
            self.wait(10)
        common.end_work(work)
        self.wait(MINUTE + 10)
        self.assert_nothing_went(index)

    def test_a_card_moved_back_the_moment_its_draft_ends_is_your_move(self) -> None:
        index = self.role("To draft")
        ends = threading.Event()
        self.addCleanup(ends.set)

        def generate(*_: Any) -> draft.Outcome:
            ends.wait()
            draft.set_status(index, "Ready to apply", only_from="Drafting")
            self.dated(index, -1)
            return draft.Outcome()

        with mock.patch.object(draft, "generate", side_effect=generate):
            self.assertTrue(self.watcher.look())
            self.dated(index, 0)
            for _ in range(20):  # ten minutes of drafting
                self.now += 30
                self.assertTrue(self.watcher.look())
            ends.set()
            wait(self.watcher.drafting.values())
        self.now += 1
        self.drag(index, "Shortlisted")
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_card_that_moves_on_at_the_very_moment_keeps_its_documents_until_that_move_is_read(self) -> None:
        index = self.role("To add")
        back = cards.Back("Ready to apply", self.now, cards.TAKE)
        self.assertFalse(undo.take_documents(self.cfg, index.parent, "Shortlisted", back, owed=False))
        self.assert_nothing_went(index)

    def test_a_card_moved_while_it_is_researched_again_stays_there_and_has_the_new_research(self) -> None:
        for to in ("Shortlisted", "Not applying", "Applied"):
            with self.subTest(to):
                index = self.role("Shortlisted", f"Acme, {to}", documents=False)
                self.claude.side_effect = self.then_drag(index, to)
                self.moved_back(index, "To add")
                if to != "Not applying":
                    self.assertEqual(self.status(index), to)
                    self.assertIn("New mission", self.note(index, roles.COMPANY))
                self.assertEqual(self.in_bin(index.parent.name), {"Research": self.researched})

    def test_one_dragged_to_to_add_again_during_it_is_not_researched_twice(self) -> None:
        index = self.role("Shortlisted", documents=False)
        self.claude.side_effect = self.then_drag(index, "To add")
        self.moved_back(index, "To add")
        self.wait(MINUTE * 2)
        self.claude.assert_called_once()
        self.assertEqual(self.status(index), "Shortlisted")

    def test_one_moved_before_claude_is_asked_costs_nothing(self) -> None:
        index = self.role("Shortlisted", documents=False)

        def read(*_: Any, **__: Any) -> collect.Advert:
            self.drag(index, "Shortlisted")
            return posting()

        self.web.side_effect = read
        self.moved_back(index, "To add")
        self.assertIn(WANTED, self.note(index, self.prepared))
        self.claude.assert_not_called()
        self.assertEqual(self.in_bin(), {})

    def test_a_role_archived_during_it_gets_no_new_folder(self) -> None:
        index = self.role("Shortlisted", documents=False)

        def archived(*_: Any) -> dict[str, str]:
            roles.archive(self.cfg, index.parent)
            return dict(NEW)

        self.claude.side_effect = archived
        self.moved_back(index, "To add")
        self.assertFalse(index.parent.exists())
        self.alert.assert_not_called()

    def test_a_card_moved_to_to_draft_during_it_is_drafted_only_after_it_ends(self) -> None:
        index = self.role("Shortlisted", documents=False)
        seen: list[str] = []

        def researched(*_: Any) -> dict[str, str]:
            self.drag(index, "To draft")
            seen.append("researched")
            return dict(NEW)

        self.claude.side_effect = researched

        def generate(*_: Any) -> draft.Outcome:
            seen.append(f"drafted with {'the new' if 'New mission' in self.note(index, roles.COMPANY) else 'the old'}")
            return draft.Outcome()

        with mock.patch.object(draft, "generate", side_effect=generate):
            self.moved_back(index, "To add")
        self.assertEqual(seen, ["researched", "drafted with the new"])

    def test_the_draft_command_waits_for_it_too(self) -> None:
        index = self.role("Shortlisted", documents=False)

        def meanwhile(*_: Any) -> dict[str, str]:
            with (
                mock.patch.object(draft, "config", return_value=self.cfg),
                mock.patch("sys.argv", ["draft", ROLE]),
                self.assertRaisesRegex(SystemExit, "is being researched again"),
            ):
                draft.main()
            return dict(NEW)

        self.claude.side_effect = meanwhile
        self.moved_back(index, "To add")
        self.claude.assert_called_once()
        self.assertEqual(self.status(index), "Shortlisted")

    def test_a_page_changed_after_the_move_keeps_the_draft(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")
        self.wait(20)
        self.dated(index.parent / f"{LETTER}.html", 0)
        with mock.patch.object(draft, "recheck") as recheck:
            self.wait(MINUTE - 16)
        recheck.assert_not_called()
        self.assertEqual(self.documents(index), DRAFTED)
        self.assertEqual(self.in_bin(), {})
        self.assertIn(f"`{LETTER}.html` changed after you moved the card", self.log_of(index))

    def test_a_page_edited_before_it_goes_with_the_edit_whether_or_not_its_pdf_was_printed_again(self) -> None:
        index = self.role("Ready to apply")
        with mock.patch.object(draft, "recheck", return_value=draft.Outcome()):
            self.wait(6)
            files.write_text(index.parent / f"{CV}.html", "my own words")
            self.dated(index.parent / f"{CV}.html", 0)
            self.now += 1
            self.drag(index, "Shortlisted")
            self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})
        self.assertEqual(self.binned_text("CV and cover letter", f"{CV}.html"), "my own words")


class ResearchedAgain(Board):
    def test_a_reason_that_an_earlier_rolecrawl_kept_has_no_short_form_and_is_told_as_it_is(self) -> None:
        index = self.role("Adding", documents=False)
        kept = {"stays": "The AI's research failed.", "in_full": "The AI's research failed."}
        ended = undo._filed(self.cfg, index.parent, index, kept)
        self.assertEqual((ended.how, names.short(ended.why)), (undo.KEPT, "The AI's research failed."))

    def test_an_advert_that_is_gone_or_cannot_be_read_keeps_the_old_research_and_says_why(self) -> None:
        gone, unread = "its advert may have closed.", "its advert's page could not be read."
        for outcome, said, told in (
            (collect.Outcome.NO_POSTING, "no advert on it matched the link", gone),
            (collect.Outcome.NO_ANSWER, "gave no answer, or an error", gone),
            (collect.Outcome.NEVER_READ, "its terms ban automated reading", unread),
            (
                collect.Outcome.UNREACHED,
                "could not be reached. Check your internet connection and the link. Move the card into To add to try again.",
                unread,
            ),
        ):
            with self.subTest(outcome):
                self.alert.reset_mock()
                self.web.return_value = collect.Advert(outcome)
                index = self.role("Shortlisted", f"Acme, {outcome}", documents=False)
                before = self.note(index, roles.COMPANY)
                self.moved_back(index, "To add")
                self.assertEqual(self.status(index), "Shortlisted")
                self.assertEqual(self.note(index, roles.COMPANY), before)
                self.assertIn(WANTED, self.note(index, self.prepared))
                self.assertEqual(self.in_bin(index.parent.name), {})
                self.assertIn("the research from before stays", self.log_of(index))
                self.assertIn(said, self.log_of(index))
                self.alert.assert_called_once()
                self.assertEqual(
                    self.alert.call_args.args[2], f"{index.parent.name}: {told} The earlier research stays."
                )
        self.claude.assert_not_called()

    def test_the_employer_s_own_page_is_read_where_the_note_has_one(self) -> None:
        index = self.role("Shortlisted", documents=False)
        page = "https://acme.example/jobs/1"
        text = index.read_text(encoding="utf-8")
        now = (
            text.replace("## My notes", f"- **Employer's own page:** [acme]({page}).\n\n## My notes")
            if self.EARLIER
            else text.replace("|Advert]]", f"|Advert]] · [Employer's own page](<{page}>)")
        )
        self.assertIn(page, now)
        files.write_text(index, now)
        self.dated(index, -600)
        self.moved_back(index, "To add")
        self.assertEqual(self.web.call_args.args[0], page)
        self.assertEqual(self.claude.call_args.args[2], LINK)

    def test_an_advert_you_pasted_is_taken_from_the_ad_note_and_its_text_is_not_sent(self) -> None:
        index = self.role("Shortlisted", documents=False)
        ad = index.parent / "Ad.md"
        files.write_text(ad, ad.read_text(encoding="utf-8").replace('"ashby"', '"pasted"'))
        before = ad.read_text(encoding="utf-8")
        self.moved_back(index, "To add")
        self.web.assert_not_called()
        self.assertEqual(self.claude.call_args.args[3], "")  # it can hold a message that names you
        self.assertEqual(ad.read_text(encoding="utf-8"), before)
        self.assertIn("New mission", self.note(index, roles.COMPANY))

    def test_an_advert_whose_words_changed_replaces_the_ad_note_and_the_old_text_goes_with_the_research(self) -> None:
        self.web.return_value = posting("We build maps for schools now.")
        index = self.role("Shortlisted", documents=False)
        ad = self.note(index, roles.AD)
        self.moved_back(index, "To add")
        self.assertIn("maps for schools", self.note(index, roles.AD))
        self.assertNotIn("hospitals", self.note(index, roles.AD))
        self.assertIn('source: "ashby"', self.note(index, roles.AD))
        self.assertEqual(self.binned_text("Research", "Ad.md"), ad)
        self.assertIn("The advert's text has changed", self.log_of(index))

    def test_an_advert_that_is_read_again_keeps_its_headings_and_lists(self) -> None:
        self.web.return_value = posting("The work\nWe build maps for schools now.", shape="#-")
        index = self.role("Shortlisted", documents=False)
        self.moved_back(index, "To add")
        self.assertIn("\n## The work\n- We build maps for schools now.\n", self.note(index, roles.AD))

    def test_an_ad_note_you_wrote_in_stays_and_the_log_says_that_the_advert_changed(self) -> None:
        self.web.return_value = posting("We build maps for schools now.")
        index = self.role("Shortlisted", documents=False)
        ad = index.parent / "Ad.md"
        files.write_text(ad, ad.read_text(encoding="utf-8") + "\nAsk about the night shifts.\n")
        before = ad.read_text(encoding="utf-8")
        self.moved_back(index, "To add")
        self.assertEqual(ad.read_text(encoding="utf-8"), before)
        self.assertIn("The Ad note keeps the text from before", self.log_of(index))

    def test_the_advert_you_applied_to_stays_in_the_ad_note_when_its_words_have_changed(self) -> None:
        self.web.return_value = posting("We build maps for schools now.")
        index = self.role("Applied")
        before = self.note(index, roles.AD)
        self.moved_back(index, "To add")
        self.assertEqual(self.note(index, roles.AD), before)
        self.assertIn("New mission", self.note(index, roles.COMPANY))
        self.assertNotIn("Ad.md", self.in_bin()["Research"])
        self.assertIn("from before, as it is the one you may have applied to.", self.log_of(index))

    def test_what_you_typed_in_the_research_stays_in_the_note_and_no_draft_aims_at_it(self) -> None:
        index = self.role("Shortlisted", documents=False)
        for name, was, now in (
            (roles.COMPANY, "Deep Culture.", "Deep Culture.\n\nMy cousin works there."),
            (self.prepared, WANTED, WANTED.replace("Three years", "Five years, I counted")),
        ):
            path = index.parent / f"{name}.md"
            files.write_text(
                path, path.read_text(encoding="utf-8").replace(was, now) + "\n## Mine\n\nCall them Monday.\n"
            )
        self.moved_back(index, "To add")
        company = roles.sections(self.note(index, roles.COMPANY))[1]
        self.assertIn("My cousin works there.", company[roles.EARLIER])
        if self.EARLIER:
            self.assertNotIn("Culture", company)  # the new research has nothing for it
        else:
            self.assertEqual(company[layout.WORKING], "Not found.")
        kept = roles.sections(self.note(index, self.prepared))[1]
        self.assertIn("Five years, I counted", kept[roles.EARLIER])
        self.assertEqual(self.wants(index), [])
        for name in (roles.COMPANY, self.prepared):
            self.assertIn("Call them Monday.", self.note(index, name))
        self.assertNotIn("Deep Mission", self.note(index, roles.COMPANY))
        self.assertNotIn(f"Prepared {roles.QUESTIONS}.", self.note(index, self.prepared))

    def test_research_from_before_this_version_stays_in_the_notes_as_nothing_shows_who_wrote_it(self) -> None:
        index = self.role("Shortlisted", documents=False)
        common.saved(cards.CARDS).unlink()
        self.moved_back(index, "To add")
        self.assertEqual(self.in_bin(), {})
        self.assertIn("Deep Mission", roles.sections(self.note(index, roles.COMPANY))[1][roles.EARLIER])
        self.assertIn(WANTED, roles.sections(self.note(index, self.prepared))[1][roles.EARLIER])
        self.assertEqual(self.wants(index), [])
        self.assertIn('under "Earlier research"', self.log_of(index))

    def test_the_ratings_and_the_pay_stay_and_the_log_says_where_the_new_research_differs(self) -> None:
        self.claude.return_value = NEW | {"values_fit": "Low", "open_to_home": "No"}
        index = self.role("Shortlisted", documents=False)
        before = index.read_text(encoding="utf-8")
        self.moved_back(index, "To add")
        after = index.read_text(encoding="utf-8")
        for key in ("skills", "values", "pay_min", "pay_max", "confidence"):
            self.assertEqual(publish.Role(index, False, after).get(key), publish.Role(index, False, before).get(key))
        self.assertIn("It rates their values Low, and `values` in this role's Index is Medium.", self.log_of(index))
        self.assertIn("closed to someone living in", self.log_of(index))

    def test_while_claude_is_out_of_reach_the_card_waits_in_to_add(self) -> None:
        for error, pause in (
            (llm.UnavailableError("Claude Code is not signed in."), watch.PAUSE),
            (llm.CallLimitError(3), 24 * 3600),
        ):
            with self.subTest(type(error).__name__):
                index = self.role("Shortlisted", f"Acme, {pause}", documents=False)
                self.claude.side_effect = error
                with (
                    self.assertLogs("watch", "WARNING"),
                    mock.patch.object(watch, "calls_resume_at", return_value=None),
                ):
                    self.moved_back(index, "To add")
                    self.assertEqual(self.status(index), "To add")
                    self.assertIn(WANTED, self.note(index, self.prepared))
                    self.assertEqual(self.in_bin(index.parent.name), {})
                    calls = self.claude.call_count
                    self.wait(120)
                    self.assertEqual(self.claude.call_count, calls)
                    self.claude.side_effect = None
                    self.watcher = self.start()  # a wait of hours sees the watcher start again
                    self.now += pause
                    self.wait(MINUTE + 10)
                self.assertEqual(self.status(index), "Shortlisted")
                self.assertIn("New mission", self.note(index, roles.COMPANY))

    def test_a_stop_after_claude_answered_goes_on_from_the_answer_and_does_nothing_twice(self) -> None:
        for where, step in ((binned, "put"), (research, "write_if_changed"), (cards, "wrote"), (cards, "ended")):
            with self.subTest(step):
                self.claude.reset_mock()
                index = self.role("Shortlisted", f"Acme, {step}", documents=False)
                with mock.patch.object(where, step, side_effect=KeyboardInterrupt), self.assertLogs("watch"):
                    self.moved_back(index, "To add")  # the pool's thread ends as a stop would end it
                self.watcher = self.start()
                self.wait(20)
                self.claude.assert_called_once()
                self.assertEqual(self.status(index), "Shortlisted")
                self.assertIn("New mission", self.note(index, roles.COMPANY))
                self.assertNotIn("Deep Mission", self.note(index, roles.COMPANY))
                self.assertEqual(self.in_bin(index.parent.name), {"Research": self.researched})
                self.assertEqual(self.log_of(index).count("researched again"), 1)
                self.assertEqual(cards.again(index.parent.name), (False, None))

    def test_new_research_that_a_note_cannot_take_is_kept_and_tried_again_and_holds_up_no_other_move(self) -> None:
        index = self.role("Shortlisted", documents=False)
        held = mock.patch.object(research, "write_if_changed", side_effect=PermissionError(13, "used by another"))
        with held, self.assertLogs("watch", "WARNING") as logs:
            self.moved_back(index, "To add")
            self.wait(MINUTE * 3)
            self.assertEqual(self.status(index), "Adding")
            self.drag(index, "Not applying")
            self.wait(10)
        self.assertEqual(len(logs.output), 1)
        self.wait(MINUTE)
        self.claude.assert_called_once()
        self.assertFalse(index.exists())  # archived, as you asked meanwhile
        roles.restore(self.cfg, ROLE)
        self.wait(MINUTE + 10)
        self.claude.assert_called_once()
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn("New mission", self.note(index, roles.COMPANY))
        self.assertEqual(self.in_bin(), {"Research": self.researched})

    def away(self) -> Path:
        """The vault goes away, as a disk that is taken out does. Returns where it is meanwhile."""
        out = self.root / "Roles, on a disk that is out"
        self.cfg["roles_dir"].rename(out)
        return out

    def assert_new_research_came(self, index: Path) -> None:
        """It is in the notes, and was paid for once."""
        self.claude.assert_called_once()
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn("New mission", self.note(index, roles.COMPANY))
        self.assertNotIn("Deep Mission", self.note(index, roles.COMPANY))
        self.assertEqual(self.in_bin(index.parent.name), {"Research": self.researched})
        self.assertEqual(self.log_of(index).count("the company was"), 1)
        self.assertEqual(cards.again(index.parent.name), (False, None))

    def test_a_vault_that_goes_away_while_claude_is_asked_costs_no_second_call(self) -> None:
        index = self.role("Shortlisted", documents=False)
        out: list[Path] = []

        def answer(*_: Any) -> dict[str, str]:
            out.append(self.away())
            return dict(NEW)

        self.claude.side_effect = answer
        self.moved_back(index, "To add")
        self.watcher = self.start()  # and rolecrawl is started again meanwhile
        self.wait(MINUTE)
        out[0].rename(self.cfg["roles_dir"])
        self.wait(MINUTE + 10)
        self.assert_new_research_came(index)

    def test_one_that_goes_away_once_the_notes_have_it_costs_none_either(self) -> None:
        index = self.role("Shortlisted", documents=False)
        out: list[Path] = []
        wrote = cards.wrote

        def gone(role: str, sections: dict[str, str]) -> None:
            wrote(role, sections)
            out.append(self.away())

        self.wait(6)
        self.drag(index, "To add")
        with mock.patch.object(cards, "wrote", side_effect=gone):
            self.wait(MINUTE + 10)
        out[0].rename(self.cfg["roles_dir"])
        self.wait(MINUTE + 10)
        self.assert_new_research_came(index)

    def test_research_that_fails_while_the_vault_is_away_is_not_paid_for_again(self) -> None:
        index = self.role("Shortlisted", documents=False)
        out: list[Path] = []

        def answer(*_: Any) -> dict[str, str]:
            out.append(self.away())
            raise TypeError("research came back without its JSON")

        self.claude.side_effect = answer
        with self.assertLogs("watch"):
            self.moved_back(index, "To add")
            out[0].rename(self.cfg["roles_dir"])
            self.wait(MINUTE + 10)
        self.claude.assert_called_once()
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn("The AI's research failed", self.log_of(index))
        self.assertNotIn("rolecrawl stopped", self.log_of(index))
        self.alert.assert_called_once()

    def rename(self, index: Path) -> Path:
        """You give the role's folder another name in Obsidian, which changes the links to it."""
        new = index.parent.with_name("Acme, the good one") / index.name
        index.parent.rename(new.parent)
        files.write_text(new, new.read_text(encoding="utf-8").replace(f"/{ROLE}/", f"/{new.parent.name}/"))
        self.dated(new, 0)
        return new

    def rename_while_claude_is_asked(self, index: Path, a_new_day: bool) -> Path:
        """You rename the role's folder before Claude has answered, and midnight passes then or not."""
        new = []

        def answer(*_: Any) -> dict[str, str]:
            new.append(self.rename(index))
            for _look in range(2):  # it is there before Claude has answered
                if a_new_day:
                    self.watcher.pruned = None
                self.assertTrue(self.watcher.look())
                self.now += 10
            return dict(NEW)

        self.claude.side_effect = answer
        self.moved_back(index, "To add")
        return new[0]

    def test_a_folder_you_rename_while_claude_is_asked_gets_the_new_research(self) -> None:
        index = self.role("Shortlisted", documents=False)
        new = self.rename_while_claude_is_asked(index, a_new_day=False)
        self.wait(MINUTE + 10)
        self.assertFalse(index.exists())
        self.assert_new_research_came(new)

    def test_so_does_one_you_rename_while_a_new_day_begins(self) -> None:
        index = self.role("Shortlisted", documents=False)
        new = self.rename_while_claude_is_asked(index, a_new_day=True)
        self.wait(MINUTE + 10)
        self.assert_new_research_came(new)

    def test_what_is_known_of_a_role_you_deleted_goes_the_next_day_and_of_no_other(self) -> None:
        self.role("Shortlisted", "Another", documents=False)
        passed_on = self.role("Shortlisted", "Passed on", documents=False)
        index = self.role("Shortlisted", documents=False)
        with one_day(watch):
            self.wait(6)
            (self.root / "Archive").mkdir()
            passed_on.parent.rename(self.root / "Archive" / "Passed on")
            shutil.rmtree(index.parent)
            self.wait(6)
            self.assertIsNotNone(cards.known(ROLE))
        self.watcher.pruned = None  # a day later
        self.look()
        self.assertIsNone(cards.known(ROLE))
        for name in ("Another", "Passed on"):
            self.assertIsNotNone(cards.known(name))

    def test_what_is_known_of_its_research_goes_with_a_role_you_rename_as_a_new_day_begins(self) -> None:
        index = self.role("Shortlisted", documents=False)
        self.wait(6)
        new = self.rename(index)
        self.watcher.pruned = None  # its note is not still yet, so the look cannot tell which role this is
        self.wait(6)
        self.moved_back(new, "To add")
        self.assert_new_research_came(new)

    def test_so_does_it_when_a_draft_under_its_old_name_ends_then(self) -> None:
        index = self.role("Drafting", documents=False)
        self.wait(6)
        ends = threading.Event()
        self.addCleanup(ends.set)
        self.watcher.drafting[ROLE] = self.watcher.pool.submit(ended(ends))
        new = self.rename(index)
        self.now += 10
        for what in ("it goes on", "it has ended", "you have moved the card"):
            if what == "it has ended":
                ends.set()
                self.watcher.drafting[ROLE].result()
            elif what == "you have moved the card":
                self.drag(new, "Shortlisted")
            self.watcher.pruned = None
            self.assertTrue(self.watcher.look())
        self.assertEqual(self.watcher.drafting, {})
        self.moved_back(new, "To add")
        self.assert_new_research_came(new)

    def test_a_role_whose_folder_is_away_during_its_draft_is_still_known(self) -> None:
        self.role("Shortlisted", "Another", documents=False)
        index = self.role("Drafting", documents=False)
        self.wait(6)
        ends = threading.Event()
        self.addCleanup(ends.set)
        self.watcher.drafting[ROLE] = self.watcher.pool.submit(ended(ends))
        index.parent.rename(self.root / "being synced")
        self.watcher.pruned = None
        self.assertTrue(self.watcher.look())
        self.assertIsNotNone(cards.known(ROLE))

    def test_an_answer_stays_while_the_folder_is_away_and_goes_with_its_new_name(self) -> None:
        self.role("Shortlisted", "Another", documents=False)  # or the whole vault would seem to be away
        index = self.role("Shortlisted", documents=False)
        away = self.root / "being synced"

        def answer(*_: Any) -> dict[str, str]:
            index.parent.rename(away)  # a sync tool removes the old folder first, and brings the new one later
            return dict(NEW)

        self.claude.side_effect = answer
        self.moved_back(index, "To add")
        for _ in range(3):
            self.watcher.pruned = None  # each on a later day
            self.now += 24 * 3600
            self.look()
        new = index.parent.with_name("Acme, the good one") / index.name
        away.rename(new.parent)
        self.wait(MINUTE + 10)
        self.assert_new_research_came(new)

    def test_a_card_that_never_becomes_known_puts_the_forgetting_off_for_an_hour_at_most(self) -> None:
        self.role("Shortlisted", "Another", documents=False)
        typed_wrong = self.role("Shortlisted", "Mistyped", documents=False, advert=BOLT)
        files.write_text(typed_wrong, re.sub(r"(?m)^status:.*$", "status: Shortlised", self.note(typed_wrong, "Index")))
        self.dated(typed_wrong, -600)
        cards.forget_all_but({"Another"})  # as for a note that came with this status from another device
        for day in (1, 2):
            index = self.role("Shortlisted", documents=False)
            with self.subTest(day=day), one_day(watch):
                self.watcher.pruned = None
                self.wait(6)
                shutil.rmtree(index.parent)
                for minutes, there in ((30, True), (31, False)):
                    self.now += minutes * 60
                    self.look()
                    self.assertIs(cards.known(ROLE) is not None, there)
        self.assertIsNone(cards.known("Mistyped"))

    def deleted_and_its_name_given_to_another(self, index: Path, advert: str) -> None:
        """You delete a role, and give the folder of another one its name."""
        shutil.rmtree(index.parent)
        other = self.role("Shortlisted", "Bolt, Designer", documents=False, advert=advert, company='"Bolt"')
        self.wait(6)
        other.parent.rename(index.parent)

    def notes_of(self, index: Path) -> dict[str, str]:
        return {p.name: p.read_text(encoding="utf-8") for p in sorted(index.parent.glob("*.md"))}

    def test_an_answer_is_never_written_to_another_role_that_you_give_the_name(self) -> None:
        for link in (BOLT, '""'):
            for off in (False, True):
                with self.subTest(link=link, off=off):
                    index = self.role("Shortlisted", documents=False)
                    if link == '""':  # neither has a link, as when you gave the adverts' text yourself
                        text = re.sub(r"(?m)^advert:.*$", 'advert: ""', index.read_text(encoding="utf-8"))
                        files.write_text(index, text)
                        ad = index.parent / "Ad.md"
                        files.write_text(ad, ad.read_text(encoding="utf-8").replace('"ashby"', '"pasted"'))
                        self.dated(index, -600)
                    with self.held_notes():
                        self.moved_back(index, "To add")
                    self.assertIsNotNone(cards.again(ROLE)[1])
                    self.deleted_and_its_name_given_to_another(index, link)
                    before = self.notes_of(index)
                    if off:  # it was renamed while no watcher ran
                        self.watcher = self.start()
                    self.wait(MINUTE * 5)
                    self.assertEqual(self.notes_of(index), before)
                    self.assertEqual(cards.again(ROLE), (False, None))
                    self.assertTrue(
                        cards.is_ours(ROLE, self.culture, "Deep Culture.")
                    )  # and it is known by its own past
                    self.assertIsNone(cards.known("Bolt, Designer"))
                    shutil.rmtree(index.parent)
                    common.saved(cards.CARDS).unlink()

    def test_nor_to_one_you_give_the_name_while_claude_is_asked(self) -> None:
        for company, ads in (("Bolt", True), ("Acme", True), ("Acme", False)):  # another job of one title there too
            with self.subTest(company, ads=ads):
                index = self.role("Shortlisted", documents=False)
                if not ads:
                    (index.parent / "Ad.md").unlink()
                before: list[dict[str, str]] = []

                def answer(
                    *_: Any,
                    index: Path = index,
                    company: str = company,
                    ads: bool = ads,
                    before: list[dict[str, str]] = before,
                ) -> dict[str, str]:
                    shutil.rmtree(index.parent)
                    self.role("Shortlisted", documents=False, advert=BOLT, company=f'"{company}"')
                    ad = index.parent / "Ad.md"
                    files.write_text(ad, self.note(index, "Ad").replace("hospitals", "schools"))
                    if not ads:
                        ad.unlink()
                    before.append(self.notes_of(index))
                    return dict(NEW)

                self.claude.side_effect = answer
                self.moved_back(index, "To add")
                self.wait(MINUTE * 5)
                self.assertEqual(self.notes_of(index), before[0])
                self.assertEqual(cards.again(ROLE), (False, None))
                shutil.rmtree(index.parent)
                common.saved(cards.CARDS).unlink()

    def test_nor_is_a_date_or_a_move_that_waits_done_to_it(self) -> None:
        for was, to in (("Ready to apply", "Shortlisted"), ("Ready to apply", "Applied")):
            with self.subTest(to):
                index = self.role(was)
                self.wait(6)
                self.drag(index, to)
                self.wait(6)
                shutil.rmtree(index.parent)
                self.wait(4)
                other = self.role(to, "Bolt, Designer", advert=BOLT, company='"Bolt"')
                other.parent.rename(index.parent)
                before = self.notes_of(index)
                self.wait(MINUTE * 3)
                self.assertEqual(self.notes_of(index), before)
                self.assertEqual(self.documents(index), DRAFTED)
                shutil.rmtree(index.parent)
                common.saved(cards.CARDS).unlink()

    def before_the_look(self, how: str, index: Path) -> None:
        """What reads or writes a note before the watcher has looked at it as a still one."""
        if how == "a status rolecrawl sets":
            draft.set_status(index, "Ready to apply", only_from="Shortlisted")
        elif how == "a note you are typing in":
            self.dated(index, 0)
        elif how == "init":
            self.assertTrue(headings.is_kept(self.cfg, index, files.note_text(index), index.stat().st_mtime))

    def test_nor_is_an_answer_the_version_before_kept_which_does_not_say_what_it_is_about(self) -> None:
        full = mock.patch.object(common, "update_state", side_effect=OSError(28, "No space left on device"))
        nothing: contextlib.AbstractContextManager[Any] = contextlib.nullcontext()
        for how in (
            "a status rolecrawl sets",
            "a note you are typing in",
            "init",
            "a full disk",
            "a disk that was full",
        ):
            with self.subTest(how):
                index = self.role("Shortlisted", documents=False)
                self.wait(6)
                with full if how == "a disk that was full" else nothing:  # then it is held in memory
                    cards.answered(ROLE, {"asked": self.now, "research": dict(NEW), "advert": ""})
                self.deleted_and_its_name_given_to_another(index, BOLT)
                self.before_the_look(how, index)
                company = self.note(index, roles.COMPANY)
                with full if how == "a full disk" else nothing:
                    self.wait(MINUTE * 3)
                    self.assertEqual(self.note(index, roles.COMPANY), company)
                self.wait(MINUTE * 3)
                self.assertEqual(self.note(index, roles.COMPANY), company)
                self.assertEqual(cards.again(ROLE), (False, None))
                shutil.rmtree(index.parent)
                common.saved(cards.CARDS).unlink()

    def test_nor_does_its_draft_go_to_the_bin_for_a_move_of_the_older_role(self) -> None:
        for how, known in (("a note you are typing in", True), ("a note you are typing in", False), ("init", True)):
            with self.subTest(how, known=known):
                index = self.role("Ready to apply")
                other = self.role("Shortlisted", "Bolt, Designer", advert=BOLT, company='"Bolt"')
                self.wait(6)
                self.drag(index, "Shortlisted")
                self.wait(6)
                if not known:
                    cards.forget_all_but({ROLE})
                shutil.rmtree(index.parent)
                other.parent.rename(index.parent)
                self.before_the_look(how, index)
                before = self.notes_of(index)
                self.wait(MINUTE * 3)
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertEqual(self.notes_of(index), before)
                shutil.rmtree(index.parent)
                common.saved(cards.CARDS).unlink()

    def correct_the_link(self, index: Path, to: str = f"{LINK}?from=you") -> None:
        text = re.sub(r"(?m)^advert:.*$", f"advert: {to}", self.note(index, "Index"))
        files.write_text(index, text)
        self.dated(index, 0)

    def test_a_link_you_correct_while_claude_is_asked_or_its_answer_waits_loses_no_answer(self) -> None:
        for when in ("asked", "waits"):
            with self.subTest(when):
                self.claude.reset_mock()
                index = self.role("Shortlisted", documents=False)

                def answer(*_: Any, when: str = when, index: Path = index) -> dict[str, str]:
                    if when == "asked":
                        self.correct_the_link(index)
                        for _look in range(3):
                            self.now += 2
                            self.assertTrue(self.watcher.look())
                    return dict(NEW)

                self.claude.side_effect = answer
                with self.held_notes() if when == "waits" else contextlib.nullcontext():
                    self.moved_back(index, "To add")
                    if when == "waits":
                        self.correct_the_link(index)
                        self.wait(10)
                self.wait(MINUTE * 3)
                self.assert_new_research_came(index)
                self.assertNotIn("not certain", self.log_of(index))
                shutil.rmtree(index.parent)
                shutil.rmtree(self.root / ".bin")
                common.saved(cards.CARDS).unlink()

    def test_a_card_dragged_a_moment_after_you_paste_or_correct_its_link_is_still_your_move(self) -> None:
        for was in ('""', LINK):
            with self.subTest(was):
                self.claude.reset_mock()
                index = self.role("Shortlisted", documents=False, advert=was)
                self.wait(6)
                self.correct_the_link(index)
                self.now += 2
                self.look()
                self.drag(index, "To add")
                self.wait(MINUTE + 10)
                self.assert_new_research_came(index)
                shutil.rmtree(index.parent)
                shutil.rmtree(self.root / ".bin")
                common.saved(cards.CARDS).unlink()

    def test_a_role_that_gets_a_deleted_ones_name_brings_what_is_known_of_it_however_new_its_note_is(self) -> None:
        index = self.role("Shortlisted", documents=False)  # with nothing that waits
        self.wait(6)
        self.deleted_and_its_name_given_to_another(index, BOLT)
        self.dated(index, 0)  # Obsidian has just put the links in it right
        self.wait(6)
        self.assertIsNone(cards.known("Bolt, Designer"))

    def test_a_link_you_correct_loses_no_more_than_what_waited(self) -> None:
        index = self.role("Applied", documents=False)
        self.wait(6)
        files.write_text(index, self.note(index, "Index").replace(LINK, f"{LINK}?from=you"))
        self.dated(index, 0)
        self.wait(6)
        self.assertTrue(cards.is_ours(ROLE, self.culture, "Deep Culture."))
        known = cards.known(ROLE)
        assert known is not None
        self.assertEqual((known.status, known.link), ("Applied", f"{LINK}?from=you"))
        self.drag(index, "Shortlisted")
        self.wait(6)
        known = cards.known(ROLE)
        assert known is not None
        self.assertTrue(known.undated)  # it was in Applied, so an employer may have its documents
        files.write_text(index, self.note(index, "Index").replace("?from=you", ""))
        self.dated(index, 0)
        with mock.patch.object(binned, "was_sent", return_value=False):  # even with its mark gone
            self.wait(6)
        known = cards.known(ROLE)
        assert known is not None
        self.assertEqual((known.link, known.undated), (LINK, True))

    def test_one_you_move_to_archive_by_hand_gets_it_once_it_is_back(self) -> None:
        index = self.role("Shortlisted", documents=False)
        archived = self.root / "Archive" / ROLE

        def answer(*_: Any) -> dict[str, str]:
            archived.parent.mkdir()
            index.parent.rename(archived)
            return dict(NEW)

        self.claude.side_effect = answer
        self.moved_back(index, "To add")
        self.watcher.pruned = None  # a day later
        self.wait(10)
        archived.rename(index.parent)
        self.wait(MINUTE + 10)
        self.assert_new_research_came(index)

    def test_an_answer_that_cannot_be_saved_is_held_until_the_notes_have_it(self) -> None:
        index = self.role("Shortlisted", documents=False)
        full = OSError(28, "No space left on device")
        refused = [mock.patch.object(common, "update_state", side_effect=full)]
        refused.append(mock.patch.object(binned, "put", side_effect=binned.BinError(binned.DISK_FULL)))

        def answer(*_: Any) -> dict[str, str]:
            for patch in refused:
                patch.start()
                self.addCleanup(patch.stop)
            return dict(NEW)

        self.claude.side_effect = answer
        self.moved_back(index, "To add")
        self.wait(MINUTE * 2)
        self.assertEqual(self.status(index), "Adding")
        self.assertNotIn("rolecrawl stopped", self.log_of(index))
        for patch in refused:
            patch.stop()
        self.wait(MINUTE + 10)
        self.assert_new_research_came(index)

    def test_new_research_is_written_once_when_that_it_was_cannot_be_saved(self) -> None:
        index = self.role("Shortlisted", documents=False)
        self.wait(6)
        self.drag(index, "To add")
        saved, full = cards.wrote, mock.patch.object(common, "update_state", side_effect=OSError(28, "No space left"))

        def wrote(role: str, sections: dict[str, str]) -> None:
            saved(role, sections)
            full.start()

        with mock.patch.object(cards, "wrote", side_effect=wrote):
            self.wait(MINUTE + 10)
        text = index.read_text(encoding="utf-8")
        self.wait(MINUTE)
        full.stop()
        self.wait(MINUTE)
        self.watcher = self.start()
        self.wait(MINUTE)
        self.assert_new_research_came(index)
        self.assertEqual(index.read_text(encoding="utf-8"), text)

    def test_a_note_in_another_encoding_stops_it_before_claude_is_asked(self) -> None:
        for name in (roles.COMPANY, roles.APPLICATION, roles.AD):
            with self.subTest(name):
                self.alert.reset_mock()
                index = self.role("Shortlisted", f"Acme, {name}", documents=False)
                note = index.parent / f"{name}.md"
                note.write_bytes(note.read_bytes() + "caf\xe9".encode("latin-1"))
                self.moved_back(index, "To add")
                self.claude.assert_not_called()
                self.assertEqual(self.status(index), "Shortlisted")
                self.assertEqual(self.in_bin(index.parent.name), {})
                self.alert.assert_called_once()
                self.assertIn(f"{name}.md", self.alert.call_args.args[2])
                if name != roles.APPLICATION:  # which has the Log
                    self.assertIn(f"{name}.md", self.log_of(index))

    def test_a_note_that_becomes_unreadable_during_it_costs_no_second_call(self) -> None:
        index = self.role("Shortlisted", documents=False)
        note = index.parent / "Company.md"
        before = note.read_bytes()

        def answer(*_: Any) -> dict[str, str]:
            note.write_bytes(before + "caf\xe9".encode("latin-1"))
            return dict(NEW)

        self.claude.side_effect = answer
        self.moved_back(index, "To add")
        note.write_bytes(before)
        self.wait(MINUTE + 10)
        self.assert_new_research_came(index)

    def held_notes(self) -> contextlib.AbstractContextManager[Any]:
        """Another program has the Company note open, as only Windows minds."""
        write = research.write_if_changed

        def refuse(path: Path, text: str, *was: Any) -> None:
            if path.name == "Company.md":
                raise PermissionError(13, "used by another process")
            write(path, text, *was)

        return mock.patch.object(research, "write_if_changed", side_effect=refuse)

    def test_a_card_moved_to_to_draft_waits_for_new_research_that_its_notes_cannot_take(self) -> None:
        index = self.role("Shortlisted", documents=False)
        aims: list[list[Any]] = []

        def generate(*_: Any) -> draft.Outcome:
            aims.append(draft.top_wants(self.note(index)))
            return draft.Outcome()

        with mock.patch.object(draft, "generate", side_effect=generate):
            with self.held_notes(), self.assertLogs("watch", "WARNING"):
                self.moved_back(index, "To add")
                self.drag(index, "To draft")
                self.wait(MINUTE * 4)
                self.assertEqual(aims, [])
                self.assertEqual(self.status(index), "To draft")
                self.assertNotIn("not in its notes yet", self.log_of(index))
                self.wait(MINUTE * 10)
                self.assertEqual(self.log_of(index).count("not in its notes yet"), 1)
            self.wait(MINUTE + 10)
        self.assertEqual(aims, [[]])  # the old table is gone, so the draft prepares the role again
        self.claude.assert_called_once()
        self.assertIn("New mission", self.note(index, roles.COMPANY))

    def test_new_research_that_waits_long_sends_one_alert_whatever_note_is_held(self) -> None:
        write = research.write_if_changed
        for held in ("Company.md", "Application.md"):
            with self.subTest(held):
                self.alert.reset_mock()
                index = self.role("Shortlisted", f"Acme, {held}", documents=False)

                def refuse(path: Path, text: str, *was: Any, name: str = held) -> None:
                    if path.name == name:
                        raise PermissionError(13, "used by another process", str(path))
                    write(path, text, *was)

                refused = mock.patch.object(research, "write_if_changed", side_effect=refuse)
                with refused, self.assertLogs("watch", "WARNING"):
                    self.moved_back(index, "To add")
                    self.wait(watch.SAY_IT_WAITS / 2)
                    self.alert.assert_not_called()
                    self.wait(watch.SAY_IT_WAITS * 3)
                    self.alert.assert_called_once()
                    title, message = self.alert.call_args.args[1:]
                    self.assertEqual(title, "rolecrawl: new research is waiting")
                    self.assertTrue(message.startswith(f"{index.parent.name}: "), message)
                    self.assertNotIn(str(self.root), message)
                self.wait(MINUTE + 10)
                self.assertEqual(self.status(index), "Shortlisted")
                self.assertIn("New mission", self.note(index, roles.COMPANY))
                self.alert.assert_called_once()

    def test_each_long_wait_is_said_in_the_log(self) -> None:
        index = self.role("Shortlisted", documents=False)
        for times in (1, 2):
            with self.held_notes(), self.assertLogs("watch", "WARNING"):
                self.moved_back(index, "To add")
                self.wait(watch.SAY_IT_WAITS / 2)
                self.assertEqual(self.log_of(index).count("not in its notes yet"), times - 1)
                self.wait(watch.SAY_IT_WAITS)
                self.assertEqual(self.log_of(index).count("not in its notes yet"), times)
            self.wait(MINUTE + 10)
            self.assertEqual(self.status(index), "Shortlisted")

    def test_why_it_was_not_researched_is_said_once_while_its_card_cannot_be_moved_on(self) -> None:
        self.web.return_value = collect.Advert(collect.Outcome.NO_POSTING)
        set_status = draft.set_status
        for error in (PermissionError(13, "used by another process"), TypeError("no reason to be known")):
            with self.subTest(type(error).__name__):
                self.alert.reset_mock()
                index = self.role("Shortlisted", f"Acme, {type(error).__name__}", documents=False)

                def refused(note: Path, new: str, only_from: str, *more: Any, why: Exception = error) -> bool:
                    if new == "Shortlisted":
                        raise why
                    return set_status(note, new, only_from, *more)

                with mock.patch.object(draft, "set_status", side_effect=refused), self.assertLogs("watch"):
                    self.moved_back(index, "To add")
                    self.wait(MINUTE * 4)
                self.assertEqual(self.status(index), "Adding")
                self.wait(MINUTE + 10)
                self.assertEqual(self.status(index), "Shortlisted")
                self.assertEqual(self.log_of(index).count("the company was not researched again"), 1)
                self.alert.assert_called_once()

    def test_a_vault_that_goes_away_while_claude_is_out_of_reach_only_waits(self) -> None:
        index = self.role("Shortlisted", documents=False)
        out: list[Path] = []

        def unreachable(*_: Any) -> None:
            out.append(self.away())
            raise llm.UnavailableError("Claude Code is not signed in.")

        self.claude.side_effect = unreachable
        with self.assertLogs("watch", "WARNING"), mock.patch.object(watch, "calls_resume_at", return_value=None):
            self.moved_back(index, "To add")
            self.claude.side_effect = None
            self.claude.reset_mock()
            out[0].rename(self.cfg["roles_dir"])
            self.wait(watch.PAUSE + MINUTE)
        self.assertNotIn("rolecrawl stopped", self.log_of(index))
        self.assert_new_research_came(index)

    def test_the_draft_command_does_not_use_the_old_research_then_either(self) -> None:
        index = self.role("Shortlisted", documents=False)
        with self.held_notes(), self.assertLogs("watch", "WARNING"):
            self.moved_back(index, "To add")
            self.drag(index, "Shortlisted")
            with (
                mock.patch.object(draft, "config", return_value=self.cfg),
                mock.patch("sys.argv", ["draft", ROLE]),
                mock.patch.object(draft, "generate") as generate,
                self.assertRaisesRegex(SystemExit, f"does that, so keep it on: {re.escape(files.program())} watch"),
            ):
                draft.main()
            with in_the_container(), self.assertRaisesRegex(SystemExit, "so keep it on: docker compose up -d"):
                research.stop_if_researched_again(index.parent)
        generate.assert_not_called()
        self.assertEqual(self.status(index), "Shortlisted")

    def test_the_research_command_waits_for_it_too_or_the_older_would_replace_the_newer(self) -> None:
        index = self.role("Shortlisted", documents=False)

        def deep() -> None:
            with (
                mock.patch.object(research, "config", return_value=self.cfg),
                mock.patch("sys.argv", ["research", ROLE]),
                mock.patch.object(research, "find_out") as find_out,
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaisesRegex(SystemExit, "is being researched again"),
            ):
                research.main()
            find_out.assert_not_called()

        def answer(*_: Any) -> dict[str, str]:
            deep()
            return dict(NEW)

        self.claude.side_effect = answer
        with self.held_notes(), self.assertLogs("watch", "WARNING"):
            self.moved_back(index, "To add")
            deep()
        self.wait(MINUTE + 10)
        self.assert_new_research_came(index)

    def test_a_stop_just_after_the_copies_went_to_the_bin_makes_no_second_ones(self) -> None:
        index = self.role("Shortlisted", documents=False)
        put = binned.put

        def stopped(*args: Any, **kwargs: Any) -> None:
            put(*args, **kwargs)
            raise KeyboardInterrupt

        with mock.patch.object(binned, "put", side_effect=stopped), self.assertLogs("watch"):
            self.moved_back(index, "To add")
        self.watcher = self.start()
        self.wait(MINUTE)
        self.assert_new_research_came(index)
        self.assertEqual(len(list((self.root / ".bin" / ROLE).iterdir())), 1)

    def test_a_new_role_of_the_name_of_an_archived_one_does_not_get_its_research(self) -> None:
        index = self.role("Shortlisted", documents=False)
        with self.held_notes(), self.assertLogs("watch", "WARNING"):
            self.moved_back(index, "To add")
            self.drag(index, "Not applying")
            self.wait(MINUTE + 10)
        self.assertFalse(index.exists())
        index = self.role("Shortlisted", documents=False)
        before = self.note(index, roles.COMPANY)
        self.wait(MINUTE)
        self.assertEqual(self.note(index, roles.COMPANY), before)

    def test_with_no_way_to_save_that_claude_is_asked_it_is_not(self) -> None:
        index = self.role("Shortlisted", documents=False)
        with mock.patch.object(cards, "ask", return_value=False):
            self.moved_back(index, "To add")
        self.claude.assert_not_called()
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn("could not save that it asks the AI", self.log_of(index))

    def test_a_card_dragged_to_adding_goes_back_to_shortlisted(self) -> None:
        index = self.role("Shortlisted", documents=False)
        self.moved_back(index, "Adding")
        self.assertEqual(self.status(index), "Shortlisted")
        self.assert_nothing_went_of_the_research(index)

    def assert_nothing_went_of_the_research(self, index: Path) -> None:
        self.assertIn(WANTED, self.note(index, self.prepared))
        self.assertEqual(self.in_bin(index.parent.name), {})
        self.claude.assert_not_called()

    def test_a_stop_while_claude_is_asked_ends_it_and_loses_nothing(self) -> None:
        index = self.role("Shortlisted", documents=False)
        self.wait(6)
        self.drag(index, "To add")
        self.wait(20)
        draft.set_status(index, "Adding", only_from="To add")  # a watcher killed during the call leaves this
        cards.ask(ROLE)
        self.watcher = self.start()
        self.wait(20)
        self.assertEqual(self.status(index), "Shortlisted")
        self.claude.assert_not_called()
        self.assertIn(WANTED, self.note(index, self.prepared))
        self.assertIn("stopped while the AI was at work on it", self.log_of(index))
        self.moved_back(index, "To add")  # you ask for it again
        self.claude.assert_called_once()

    def test_a_stop_before_claude_is_asked_starts_it_again(self) -> None:
        index = self.role("Shortlisted", documents=False)
        self.wait(6)
        self.drag(index, "To add")
        self.wait(20)
        draft.set_status(index, "Adding", only_from="To add")
        self.watcher = self.start()
        self.wait(20)
        self.claude.assert_called_once()
        self.assertEqual(self.status(index), "Shortlisted")

    def test_research_that_fails_keeps_the_old_and_says_so_without_quoting_it(self) -> None:
        self.claude.side_effect = TypeError("research came back without its JSON: secret words")
        index = self.role("Shortlisted", documents=False)
        with self.assertLogs("watch", "ERROR"):
            self.moved_back(index, "To add")
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn(WANTED, self.note(index, self.prepared))
        self.assertEqual(self.in_bin(), {})
        self.assertIn("The AI's research failed", self.log_of(index))
        self.assertNotIn("secret words", self.log_of(index) + self.alert.call_args.args[2])

    def test_an_ai_that_does_no_research_on_the_web_ends_it_and_names_the_setting(self) -> None:
        index = self.role("Shortlisted", documents=False)
        with made_up_ai(), mock.patch.dict(self.cfg, {"ai_provider": "robin", "research_model": ""}):
            self.moved_back(index, "To add")
        self.claude.assert_not_called()
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn(
            "Robin does no research on the web here. Name an AI that does in research_provider", self.log_of(index)
        )

    def test_a_check_that_stops_it_is_yours_to_mend_and_is_not_called_a_bug(self) -> None:
        self.claude.side_effect = SystemExit("research-light.md has a mistake on line 3")
        index = self.role("Shortlisted", documents=False)
        with self.assertLogs("watch", "ERROR") as logs:
            self.moved_back(index, "To add")
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn(undo.CHECK_STOPPED, self.log_of(index))
        self.assertNotIn("bug", self.log_of(index))
        self.assertIn("research-light.md has a mistake on line 3", " ".join(logs.output))
        self.assertEqual([r.getMessage() for r in logs.records if r.exc_info], [])

    def test_a_fault_that_is_tried_again_by_itself_asks_nothing_of_you(self) -> None:
        index = self.role("Shortlisted", documents=False)
        with mock.patch.object(undo, "research_again", side_effect=MemoryError), self.assertLogs("watch", "ERROR"):
            self.moved_back(index, "To add")
            self.wait(watch.SAY_IT_WAITS + MINUTE)
        said = self.log_of(index)
        self.assertIn(f"is not in its notes yet. {undo.NOT_YET} rolecrawl keeps trying", said)
        self.assertNotIn("to try again", said)
        self.assertNotIn("bug", said)

    def test_a_bin_that_cannot_be_written_to_stops_it_before_claude_is_asked(self) -> None:
        index = self.role("Shortlisted", documents=False)
        files.write_text(self.root / ".bin", "a file in the bin's place")
        self.moved_back(index, "To add")
        self.claude.assert_not_called()
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn("is a link or a file", self.log_of(index))

    def test_a_document_another_program_holds_is_tried_again_and_said_once(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")
        held = mock.patch.object(binned, "_move", side_effect=PermissionError(13, "used by another process"))
        with held, self.assertLogs("watch", "WARNING") as logs:
            self.wait(MINUTE * 4)
        self.assertEqual(len(logs.output), 1)
        self.assertEqual(self.documents(index), DRAFTED)
        self.assertEqual(self.log_of(index).count("could not be moved to the bin yet"), 1)
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_card_you_add_and_a_role_researched_again_never_run_at_once(self) -> None:
        index = self.role("Shortlisted", documents=False)
        self.wait(6)
        self.drag(index, "To add")
        self.wait(20)
        self.watcher.adding = (self.root / "Roles" / "Bolt.md", mock.Mock(done=lambda: False))
        self.wait(MINUTE * 2)
        self.claude.assert_not_called()
        self.assertEqual(self.status(index), "To add")
        self.watcher.adding = None
        self.wait(10)
        self.claude.assert_called_once()
        self.watcher.again = ROLE, mock.Mock(done=lambda: False)
        card = self.root / "Roles" / "Bolt.md"
        files.write_text(card, f'---\nstatus: "To add"\nadvert: "{LINK}"\n---\n')
        added = watch.AddEnded("moved")
        with (
            mock.patch.object(watch, "add_card", return_value=added) as add_card,
            mock.patch.object(run, "stop_for_unfilled_evidence"),
        ):
            self.wait(MINUTE)
            add_card.assert_not_called()
            self.watcher.again = None
            self.wait(10)
            add_card.assert_called_once()


class AfterNotesGetTheirNewNames(Board):
    """`init` writes every note again with `dealbreaker`: that is no move of yours, and hides none (decision 0044)."""

    def older(self, status: str, name: str = ROLE) -> Path:
        """A role whose notes are as the version before wrote them, with a reason typed in, and seen by its watcher."""
        index = self.role(status, name)
        text = index.read_text(encoding="utf-8")
        text = re.sub(r"(?m)^dealbreaker:.*$", 'why_not: "Too far"', text)
        files.write_text(index, text.replace("\n---\n", "\ntags:\n  - job-role\n---\n", 1))
        company = index.with_name("Company.md")
        text = files.note_text(company).replace("\n---\n", '\ndepth: "deep"\n---\n', 1)
        files.write_text(company, text.replace("Full research", "Researched"))
        for note in (index, company):
            self.dated(note, -600)
        return index

    def init(self, *left: Path) -> None:
        """What init does to the notes once you say yes, and the notes it has to leave."""
        with mock.patch.object(headings, "BACKUPS", self.root.parent / "backups"):
            todo = properties.find(self.cfg, headings.notes(self.cfg)).notes
            done = headings.apply(self.cfg, todo, [properties.brought_up])
        self.assertEqual(done.left, list(left))

    def changed_elsewhere(self, text: str) -> str:
        """An Index note as init leaves it on another device."""
        return properties.brought_up(self.cfg, Path("Index.md"), text)

    def test_a_card_moved_back_right_after_the_update_is_your_move_before_init_and_after_it(self) -> None:
        for name, runs in (("Acme, before", False), ("Acme, after", True)):
            with self.subTest(name):
                index = self.older("Ready to apply", name)
                self.wait(6)
                if runs:
                    self.init()
                    self.assertIn('dealbreaker: "Too far"', index.read_text(encoding="utf-8"))
                self.moved_back(index, "Shortlisted")
                self.assertEqual(self.in_bin(name), {"CV and cover letter": DRAFTED})

    def test_a_move_that_comes_with_what_init_changed_on_another_device_is_still_your_move(self) -> None:
        for name, tags in (
            ("Acme, ours", "  - job-role"),
            ("Acme, yours after it", "  - job-role\n  - dream"),
            ("Acme, yours before it", "  - dream\n  - job-role"),
        ):
            with self.subTest(name):
                index = self.older("Ready to apply", name)
                files.write_text(index, files.note_text(index).replace("  - job-role", tags))
                self.dated(index, -600)
                self.moved_back(index, "Shortlisted", self.changed_elsewhere)
                self.assertNotIn("job-role", files.note_text(index))
                self.assertEqual("  - dream" in files.note_text(index), "dream" in tags)
                self.assertEqual(self.in_bin(name), {"CV and cover letter": DRAFTED})

    def test_a_tag_of_yours_that_came_with_it_is_a_change_of_its_own(self) -> None:
        index = self.older("Ready to apply")
        self.moved_back(
            index, "Shortlisted", lambda t: self.changed_elsewhere(t.replace("  - job-role", "  - job-role\n  - dream"))
        )
        self.assertEqual(self.documents(index), DRAFTED)
        self.assertIn("rolecrawl was not certain that you moved it", self.log_of(index))

    def test_a_fingerprint_another_version_made_of_the_same_note_makes_no_move_uncertain(self) -> None:
        index = self.older("Ready to apply")  # you had taken rolecrawl's tag out, so before it counted for nothing
        self.wait(6)
        known = cards.known(ROLE)
        assert known is not None
        cards.keep(ROLE, replace(known, rest="as before", saved=index.stat().st_mtime))
        self.watcher = self.start()
        self.moved_back(index, "Shortlisted")
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_all_that_is_known_of_a_card_but_its_time_is_the_same_after_init(self) -> None:
        since = self.now - 30
        kept: dict[str, dict[str, Any]] = {
            "Shortlisted": {"undated": True, "back": cards.Back("Ready to apply", since, cards.TAKE)},
            "To add": {"back": cards.Back("Draft failed", since, cards.LATE, research=True)},
            "Applied": {"applied": "2026-12-01", "sent": since},
            "Interviewing": {"sent": since},
        }
        for status, more in kept.items():
            with self.subTest(status):
                name = f"Acme, {status}"
                index = self.older(status, name)
                self.dated(index, -30)
                rest, link = cards.rest_of(files.note_text(index)), cards.advert_in(files.note_text(index))
                self.assertEqual(link, LINK)
                cards.keep(name, cards.Card(status, since, rest, link=link, **more))
                cards.answered(name, {"research": NEW})
                ad = files.note_text(index.with_name("Ad.md"))
                before = cards._entry(name)
                self.assertIn("wrote", before)
                self.init()
                self.assertEqual(cards._entry(name), before | {"saved": index.stat().st_mtime})
                self.assertTrue(cards.is_ours(name, roles.AD, roles.ad_text(ad)))
                for note in (roles.COMPANY, self.prepared):
                    wrote = layout.marks(note, files.note_text(index.with_name(f"{note}.md")))
                    self.assertNotEqual([h for h, text in wrote.items() if cards.is_ours(name, h, text)], [])

    def test_init_keeps_of_any_move_what_the_next_look_of_the_watcher_would_have_kept(self) -> None:
        index = self.older("Shortlisted")
        note, day = files.note_text(index), 24 * 3600.0
        columns = ("To add", "Shortlisted", "Ready to apply", "Applied", "Interviewing")
        moves = itertools.product(columns, columns, (False, True), (5.0, 3 * day), (-10.0, -2 * day, -9 * day))
        for was, to, edited, looked, saved in moves:
            for ahead in (0.0, 5 * day) if saved == -10.0 else (0.0,):  # the clock was wrong when it was kept
                with self.subTest(was=was, to=to, edited=edited, looked=looked, saved=saved, ahead=ahead):
                    before = re.sub(r"(?m)^status:.*$", f"status: {was}", note)
                    dates: dict[str, Any] = (
                        {"applied": "2026-12-01", "sent": self.now - 6 * day} if was == "Applied" else {}
                    )
                    card = cards.Card(was, self.now - 5 * day + 2 * ahead, cards.rest_of(before), link=LINK, **dates)
                    after = before.replace(f"status: {was}", f"status: {to}")
                    files.write_text(index, after.replace("met their", "met the") if edited else after)
                    kept = []
                    for init_first in (False, True):
                        self.dated(index, saved)
                        common.save_state(cards.CARDS, {})
                        cards.keep(ROLE, card)
                        watcher = self.start()
                        watcher.seen_before = self.now - looked
                        if init_first:
                            with mock.patch.object(headings, "last_look", return_value=self.now - looked):
                                self.init()
                            self.assertIn("dealbreaker:", files.note_text(index))
                        watcher.moved_back(index, ROLE, to, files.note_text(index), index.stat(), self.now)
                        kept.append({k: v for k, v in cards._entry(ROLE).items() if k != "saved"})
                    self.assertEqual(kept[1], kept[0])

    def test_init_asks_of_a_card_from_before_whether_it_ever_left_applied_as_that_look_would(self) -> None:
        index = self.older("Shortlisted")
        note, day = files.note_text(index), 24 * 3600.0
        columns = ("To add", "Shortlisted", "Ready to apply", "Applied", "Interviewing")
        for was, to, marked in itertools.product(columns, columns, (False, True)):
            with self.subTest(was=was, to=to, marked=marked):
                before = re.sub(r"(?m)^status:.*$", f"status: {was}", note)
                files.write_text(index, before.replace(f"status: {was}", f"status: {to}"))
                (index.parent / binned.MARK).unlink(missing_ok=True)
                if marked:
                    binned.mark(self.cfg, ROLE)
                kept = []
                for init_first in (False, True):
                    self.dated(index, -2 * day)
                    # all that 5.10.0 kept
                    entry = {"status": was, "saved": self.now - 5 * day, "rest": cards.rest_of(before), "link": LINK}
                    common.save_state(cards.CARDS, {ROLE: entry})
                    if init_first:
                        self.init()
                        self.assertIn("dealbreaker:", files.note_text(index))
                    self.start().moved_back(index, ROLE, to, files.note_text(index), index.stat(), self.now)
                    kept.append({k: v for k, v in cards._entry(ROLE).items() if k != "saved"})
                self.assertEqual(kept[1], kept[0])

    def test_a_card_from_before_that_you_applied_for_is_not_dated_after_init(self) -> None:
        for name, watching in (("Acme, watched", True), ("Acme, not watched", False)):
            with self.subTest(name):
                index = self.older("Ready to apply", name)  # it was in Applied before the watcher kept any of this
                binned.mark(self.cfg, name)
                entry = {"status": "Ready to apply", "saved": index.stat().st_mtime, "link": LINK}
                common.save_state(cards.CARDS, {name: entry | {"rest": cards.rest_of(files.note_text(index))}})
                if not watching:
                    self.drag(index, "Applied")
                    self.now += 60
                self.init()
                self.watcher = self.start()
                if watching:
                    self.wait(6)
                    self.drag(index, "Applied")
                self.wait(2 * MINUTE)
                self.assertRegex(files.note_text(index), r"(?m)^applied:\s*$")

    def test_a_date_in_a_property_of_yours_alone_leaves_the_day_of_a_move_unsure(self) -> None:
        for what, line, sure in (
            ("a reason", "why_not: 2026-12-01", True),
            ("a tag", "tags:\n  - 2026-12-01", True),
            ("yours", "seen: 2026-12-01", False),
        ):
            for runs in (False, True):
                with self.subTest(what, init=runs):
                    index = self.older("Ready to apply", f"Acme, {what}, {runs}")
                    text = files.note_text(index)
                    key = line.partition(":")[0]
                    there = {"why_not": 'why_not: "Too far"', "tags": "tags:\n  - job-role"}.get(key, "status:")
                    self.assertIn(there, text)
                    files.write_text(index, text.replace(there, line if key != "seen" else f"{line}\nstatus:", 1))
                    self.dated(index, -600)
                    self.wait(6)
                    self.drag(index, "Applied")  # with the watcher off for the update
                    day = date.fromtimestamp(self.now).isoformat()
                    self.now += 3 * 24 * 3600
                    if runs:
                        self.init()
                    self.watcher = self.start()
                    self.wait(MINUTE + 10)
                    applied = yaml_text.read(files.note_text(index), "applied")
                    self.assertEqual(applied, day if sure else "")

    def test_a_date_that_waits_for_its_minute_is_still_written_after_init(self) -> None:
        index = self.older("Ready to apply")
        self.wait(6)
        self.drag(index, "Applied")
        day = date.fromtimestamp(self.now).isoformat()
        self.wait(20)
        self.assertRegex(files.note_text(index), r"(?m)^applied:\s*$")
        self.init()
        self.wait(MINUTE + 10)
        self.assertIn(f"\napplied: {day}\n", files.note_text(index))

    def test_a_card_that_left_applied_with_no_date_before_init_is_never_dated(self) -> None:
        index = self.older("Applied")
        self.wait(6)
        self.now += 3600
        self.drag(index, "Shortlisted")  # with the watcher off for the update
        self.now += 60
        self.init()
        self.watcher = self.start()
        self.wait(6)
        self.drag(index, "Applied")
        self.wait(2 * MINUTE)
        self.assertRegex(files.note_text(index), r"(?m)^applied:\s*$")

    def test_a_note_waits_while_what_is_known_of_its_card_cannot_be_saved(self) -> None:
        index = self.older("Ready to apply")
        self.wait(6)
        self.drag(index, "Applied")
        day, before = date.fromtimestamp(self.now).isoformat(), index.read_bytes()
        self.now += 3 * 24 * 3600
        with mock.patch.object(common, "update_state", side_effect=OSError(28, "No space left on device")):
            self.init(index)
        self.assertEqual(index.read_bytes(), before)
        self.assertNotIn("depth:", files.note_text(index.with_name("Company.md")))  # no other note waits for it
        self.init(index)  # nothing is known of the card for as long as this init runs
        cards._lost.clear()  # as in the next one
        self.init()
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assertIn(f"\napplied: {day}\n", files.note_text(index))

    def test_a_card_nothing_is_known_of_is_not_made_known_by_init(self) -> None:
        index = self.older("Applied")
        common.saved(cards.CARDS).unlink()
        self.init()
        self.assertIn("dealbreaker:", files.note_text(index))
        self.assertIsNone(cards.known(ROLE))

    def test_a_status_you_are_still_typing_changes_nothing_that_is_known_of_the_card(self) -> None:
        index = self.older("Ready to apply")
        self.wait(6)
        before = cards._entry(ROLE)
        self.drag(index, "Short")
        self.now += 60
        self.init()
        self.assertEqual(cards._entry(ROLE), before)

    def test_a_role_you_renamed_is_known_by_its_advert_before_its_note_gets_a_new_time(self) -> None:
        index = self.older("Ready to apply")
        self.wait(6)
        renamed = index.parent.rename(index.parent.with_name("Acme maps, Engineer")) / "Index.md"
        self.drag(renamed, "Applied")  # with the watcher off for the update
        day = date.fromtimestamp(self.now).isoformat()
        self.now += 3 * 24 * 3600
        work = common.start_work(draft.work_name(index.parent))
        assert work is not None
        self.init(renamed)  # a draft that began under the old name is still at work
        common.end_work(work)
        self.init()
        self.assertIsNone(cards.known(ROLE))
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assertIn(f"\napplied: {day}\n", files.note_text(renamed))

    def test_a_role_that_is_being_drafted_by_the_command_waits_wherever_its_card_is(self) -> None:
        index = self.older("Ready to apply")
        work = common.start_work(draft.work_name(index.parent))
        assert work is not None
        before = {p: p.read_bytes() for p in index.parent.glob("*.md")}
        self.init(*(index.with_name(f"{note}.md") for note in (roles.INDEX, roles.COMPANY)))
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        common.end_work(work)
        self.init()

    def test_when_nobody_moved_a_card_nothing_is_done_in_any_column(self) -> None:
        columns = ("Shortlisted", "Ready to apply", "Draft failed", "Applied", "Interviewing")
        cards_there = {to: self.older(to, f"Acme, {to}") for to in columns}
        self.wait(6)
        for watching in (True, False):
            with self.subTest(watching=watching):
                self.init()
                if not watching:
                    self.watcher = self.start()
                self.wait(MINUTE + 10)
                for status, index in cards_there.items():
                    self.assert_nothing_went(index)
                    self.assertEqual(self.status(index), status)
                    self.assertRegex(index.read_text(encoding="utf-8"), r"(?m)^applied:\s*$")
                    known = cards.known(index.parent.name)
                    assert known is not None
                    self.assertEqual((known.status, known.back, known.applied), (status, None, ""))
                    files.write_text(index, index.read_text(encoding="utf-8").replace("dealbreaker:", "why_not:"))
                    self.dated(index, -10)

    def test_a_card_moved_to_applied_before_init_has_the_day_of_that_move(self) -> None:
        index = self.older("Ready to apply")
        self.wait(6)
        self.drag(index, "Applied")  # with the watcher off for the update
        day = date.fromtimestamp(self.now).isoformat()
        self.now += 3 * 24 * 3600
        self.init()
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assertIn(f"\napplied: {day}\n", index.read_text(encoding="utf-8"))

    def test_a_card_moved_back_before_init_is_judged_by_when_it_moved(self) -> None:
        seen, unseen = self.older("Ready to apply", "Acme, seen"), self.older("Ready to apply", "Acme, unseen")
        logs = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(watch, "LOGS", logs))
        self.wait(6)
        watch.beat(False, self.now)
        self.drag(seen, "Shortlisted")
        self.now += 10
        self.init()  # the watcher is off for the update
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin("Acme, seen"), {"CV and cover letter": DRAFTED})
        watch.beat(False, self.now)
        self.now += 3600
        self.drag(unseen, "Shortlisted", lambda t: t.replace("dealbreaker:", "why_not:"))
        self.now += 3600
        self.init()
        watch.beat(False, self.now)
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assertEqual(self.documents(unseen), DRAFTED)
        self.assertIn("could have been in Applied", self.log_of(unseen))

    def test_an_old_copy_that_came_just_before_init_is_no_move_of_yours(self) -> None:
        for name, end in (("Acme, Linux", "\n"), ("Acme, Windows", "\r\n")):
            with self.subTest(name):
                index = self.older("Shortlisted", name)
                text, when = index.read_text(encoding="utf-8"), index.stat().st_mtime
                self.drag(index, "Ready to apply")
                self.wait(6)
                files.write_text(index, text.replace("\n", end))
                os.utime(index, (when, when))
                with mock.patch.object(headings, "last_look", return_value=self.now):
                    self.init()
                self.assertIn(f'dealbreaker: "Too far"{end}'.encode(), index.read_bytes())
                self.wait(MINUTE + 10)
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertIn("rolecrawl was not certain that you moved it", self.log_of(index))

    def test_a_note_with_windows_line_ends_is_known_after_init_as_the_watcher_reads_it(self) -> None:
        index = self.older("Ready to apply")
        self.wait(6)
        text = index.read_text(encoding="utf-8").replace('"Too far"', '"Too far')  # a quote you never closed
        files.write_text(index, text.replace("\n", "\r\n"))
        self.dated(index, -10)
        self.init()
        known = cards.known(ROLE)
        assert known is not None
        self.assertEqual(known.saved, index.stat().st_mtime)
        self.assertEqual(known.rest, cards.rest_of(files.note_text(index)))
        self.now += 1
        self.drag(index, "Shortlisted")
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_an_archived_role_of_the_same_name_changes_nothing_known_of_the_card(self) -> None:
        index = self.older("Ready to apply")
        archived = self.root / "Archive" / ROLE / "Index.md"
        archived.parent.mkdir(parents=True)
        files.write_text(archived, index.read_text(encoding="utf-8").replace("Ready to apply", "Not applying"))
        self.dated(archived, -600)
        self.wait(6)
        self.init()
        self.assertIn("dealbreaker:", archived.read_text(encoding="utf-8"))
        known = cards.known(ROLE)
        assert known is not None
        self.assertEqual((known.status, known.saved), ("Ready to apply", index.stat().st_mtime))

    def test_a_title_taken_out_with_it_leaves_a_later_move_yours(self) -> None:
        index = self.older("Ready to apply")
        text = index.read_text(encoding="utf-8").replace("\n---\n\n", "\n---\n\n# Acme: Engineer\n\n", 1)
        files.write_text(index, text)
        self.dated(index, -600)
        self.wait(6)
        self.now += 10
        with mock.patch.object(headings, "BACKUPS", self.root.parent / "backups"):
            headings.apply(self.cfg, [index], [properties.brought_up, headings.title_out])
        self.assertNotIn("# Acme: Engineer", index.read_text(encoding="utf-8"))
        self.now += 1
        self.drag(index, "Shortlisted")  # before the watcher has looked
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})


class WhatIsKnownOfACard(unittest.TestCase):
    """cards.py: the text a move must leave as it was, and what rolecrawl wrote itself."""

    def setUp(self) -> None:
        own_state_folder(self)

    def test_the_way_obsidian_writes_properties_changes_no_fingerprint(self) -> None:
        # Each pair is a property as rolecrawl wrote it and as Obsidian 1.16 saved it when the card was dragged
        for ours, theirs in (
            ('company: "Acme"', "company: Acme"),
            ('motivation: "I want: it, \\"really\\""', "motivation: 'I want: it, \"really\"'"),
            ('pay_advertised: "£60,000 + 10%: \\"OTE\\""', "pay_advertised: '£60,000 + 10%: \"OTE\"'"),
            ("applied:", "applied: "),
        ):
            with self.subTest(ours):
                a, b = (f'---\nstatus: "Shortlisted"\n{p}\n---\n\nText\n' for p in (ours, theirs))
                self.assertEqual(cards.rest_of(a), cards.rest_of(b.replace('"Shortlisted"', "Ready to apply")))

    def test_when_every_card_was_last_read_is_known_to_the_next_watcher(self) -> None:
        logs = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with mock.patch.object(watch, "LOGS", logs):
            self.assertEqual(watch.last_look(), 0)
            watch.beat(True, 1_000_000_000.5)
            self.assertEqual(watch.last_look(), 1_000_000_000.5)
            watch.beat(True)  # some were not read, as one only in the cloud is not
            self.assertEqual(watch.last_look(), 0)
            for damaged in ("", "now\nruns=yes\nlooked=soon\n", "now\nruns=yes\n\n"):
                (logs / "watch.alive").write_text(damaged, encoding="utf-8")
                self.assertEqual(watch.last_look(), 0)

    def test_a_changed_property_or_word_does(self) -> None:
        note = '---\nstatus: "Shortlisted"\nmotivation: "Maps"\n---\n\nText\n'
        for was, now in (("Maps", "Cars"), ("Text", "Texts")):
            self.assertNotEqual(cards.rest_of(note), cards.rest_of(note.replace(was, now)))

    def test_roles_that_are_gone_are_forgotten(self) -> None:
        for name in ("Acme", "Bolt"):
            cards.told(name, "Shortlisted", "")
        cards.forget_all_but({"Acme"})
        self.assertIsNotNone(cards.known("Acme"))
        self.assertIsNone(cards.known("Bolt"))
        cards.forget_all_but(set())  # a vault that is away has no roles, and says nothing of them
        self.assertIsNotNone(cards.known("Acme"))

    def test_so_is_what_claude_answered_for_them_saved_or_not(self) -> None:
        cards.answered("Acme", {"research": NEW})
        with mock.patch.object(common, "update_state", side_effect=OSError(28, "No space left on device")):
            cards.answered("Bolt", {"research": NEW})
        cards.answered("Core", {"research": NEW})
        for name in ("Acme", "Bolt", "Core"):
            self.assertEqual(cards.again(name)[1], {"research": NEW})
        cards.forget_all_but({"Core"})
        for name in ("Acme", "Bolt"):
            self.assertEqual(cards.again(name), (False, None))
        self.assertEqual(cards.again("Core")[1], {"research": NEW})

    def test_a_role_that_is_gone_is_kept_while_an_answer_or_a_move_waits_for_30_days_at_most(self) -> None:
        now = time.time()
        waits = cards.Card("Shortlisted", now, "")
        cards.keep("A move back", replace(waits, back=cards.Back("Ready to apply", now, cards.TAKE)))
        cards.keep("The day of a move", replace(waits, status="Applied", applied="2026-12-10"))
        for name in ("An answer", "Asked"):
            cards.keep(name, waits)
        cards.answered("An answer", {"research": NEW})
        cards.ask("Asked")
        cards.keep("Nothing", waits)
        kept = ("A move back", "The day of a move", "An answer", "Asked")
        for days, there in ((29, kept), (31, ())):
            with self.subTest(days=days), mock.patch.object(time, "time", return_value=now + days * 24 * 3600):
                cards.forget_all_but({"Another"})
                self.assertEqual([name for name in (*kept, "Nothing") if cards.known(name)], [*there])

    def test_one_that_is_being_worked_on_is_not_gone(self) -> None:
        cards.told("Acme", "Drafting", "")
        cards.forget_all_but({"Another"}, at_work={"Acme"})
        self.assertIsNotNone(cards.known("Acme"))
        cards.forget_all_but(set(), at_work={"Bolt"})  # that says nothing of a vault that is away
        self.assertIsNotNone(cards.known("Acme"))

    def test_an_answer_the_notes_have_is_not_waiting_again_when_a_role_cannot_be_forgotten(self) -> None:
        cards.told("Acme", "Shortlisted", "")
        cards.answered("Acme", {"research": NEW})
        with mock.patch.object(common, "update_state", side_effect=OSError(28, "No space left on device")):
            cards.ended("Acme")
            cards.forget_all_but({"Another"})
            self.assertEqual(cards.again("Acme"), (False, None))

    def test_a_role_is_known_again_by_its_advert_alone(self) -> None:
        cards.told("Acme", "Shortlisted", f'---\nadvert: "{LINK}"\n---\n')
        cards.told("Bolt", "Shortlisted", "---\nadvert:\n---\n")
        self.assertEqual(cards.once_called(LINK, lambda _: False), "Acme")
        self.assertEqual(cards.once_called(LINK, lambda _: True), "")
        self.assertEqual(cards.once_called("", lambda _: False), "")  # two roles with no link have nothing in common

    def test_what_claude_answered_goes_with_a_renamed_role_saved_or_not(self) -> None:
        cards.answered("Acme", {"research": NEW})
        with mock.patch.object(common, "update_state", side_effect=OSError(28, "No space left on device")):
            cards.carry("Acme", "Bolt")
            self.assertEqual(cards.again("Bolt")[1], {"research": NEW})
        cards.carry("Bolt", "Core")
        self.assertEqual(cards.again("Core")[1], {"research": NEW})
        self.assertEqual(cards.again("Bolt"), (False, None))

    def test_an_answer_held_for_a_renamed_role_wins_over_what_was_saved_before_it(self) -> None:
        full = OSError(28, "No space left on device")
        for came, then in (({"research": NEW}, (False, {"research": NEW})), (None, (False, None))):
            with self.subTest(came=came):
                cards.told("Acme", "Adding", f'---\nadvert: "{LINK}"\n---\n')
                self.assertTrue(cards.ask("Acme"))
                with mock.patch.object(common, "update_state", side_effect=full):
                    cards.answered("Acme", {"research": NEW})
                    cards.carry("Acme", "Bolt")
                    if came is None:
                        cards.ended("Bolt")
                    cards.carry("Acme", "Bolt")  # at each look, until it can be saved
                    self.assertEqual(cards.again("Bolt"), then)
                cards.carry("Acme", "Bolt")
                self.assertEqual(cards.again("Bolt"), then)
                self.assertEqual(cards.once_called(LINK, lambda name: name == "Bolt"), "")
                known = cards.known("Bolt")
                assert known is not None
                self.assertEqual(known.status, "Adding")

    def test_a_date_or_a_time_in_a_property_of_yours_changes_no_fingerprint(self) -> None:
        note = "---\nstatus: Shortlisted\nmine: {}\n---\n\nText\n"
        dates = (
            "2026-12-23", "2026-12-23T10:00", '"2026-12-23 10:00:05"', "2026-12-23T10:00:05.123+01:00", "23/12/2026",
            "10:42", "Wednesday, December 23rd 2026, 10:00:05 am", "23 Dec 2026", "2026-12-23T10:00:05Z",
        )  # fmt: skip
        for moment in dates:
            with self.subTest(moment):
                self.assertEqual(cards.rest_of(note.format(moment)), cards.rest_of(note.format("2027-01-01")))
        for other in ("3", "2026", "Sam", "Call on 2026-12-23", "", "May", "10", "[2026-12-23, 3]"):
            with self.subTest(other):
                self.assertNotEqual(cards.rest_of(note.format(other)), cards.rest_of(note.format("2027-01-01")))
        self.assertNotEqual(  # one of rolecrawl's own is no plugin's
            cards.rest_of(note.replace("mine", "applied").format("2026-12-23")),
            cards.rest_of(note.replace("mine", "applied").format("2026-12-24")),
        )


if __name__ == "__main__":
    unittest.main()


class BackInTheEarlierLayout(WhatAMoveBackUndoes):
    """The same moves with a role from before decision 0067, which nobody has moved to the new format."""

    EARLIER = True


class ResearchedAgainInTheEarlierLayout(ResearchedAgain):
    """The same for its research, which goes under the headings its notes have."""

    EARLIER = True
