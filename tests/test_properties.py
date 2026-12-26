"""Tests for properties.py: the clearer properties given to existing notes, and every word of yours kept."""

from __future__ import annotations

import contextlib
import io
import itertools
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import (
    calibrate,
    cards,
    export,
    files,
    headings,
    index_note,
    init,
    layout,
    names,
    properties,
    publish,
    rename,
    restructure,
    roles,
    saved_files,
    tracker,
    vault_files,
)

from .support import CFG, own_state_folder, vault_hashes
from .test_publish import reviewed

PINNED = Path(__file__).parent / "pinned"
# The notes of one role as rolecrawl 5.9.0 wrote them, before decision 0044. {} is where the reason goes.
INDEX = """---
status: "Not applying"
motivation: "Maps save lives"
why_not:{}
applied:
company: "Acme"
role: "Engineer"
location: "Remote, UK"
advert: "https://example.com/1"
pay_min: 60000
pay_max:
pay_advertised: ""
pay_basis: "Advertised"
skills: "High"
values: ""
confidence: "Medium"
employment: "Contract"
closes:
listing: "Open"
found: 2026-12-18
source: "ashby"
tags:
  - job-role
---

[[a|b]]

## My notes

Mine.
"""
OPENING = "Researched by Claude with web search. Check anything you'll rely on."
OLDER = {
    "Index": INDEX.format(' "Too far, and too junior"'),
    "Ad": '---\nadvert: "https://example.com/1"\ncopied: 2026-12-18\ntags:\n  - job-advert\n---\n\nWe build maps.\n',
    "Company": '---\nresearched: 2026-12-18\ndepth: "light"\ntags:\n  - job-company\n---\n\n'
    f"{OPENING}\n\n## Mission\n\nMaps.\n",
    "Application": f"---\ntags:\n  - job-application\n---\n\n{roles.NOTHING_HERE}\n",
}
NEWER = {
    "Index": OLDER["Index"].replace("why_not:", "dealbreaker:").replace("tags:\n  - job-role\n", ""),
    "Ad": OLDER["Ad"].replace("tags:\n  - job-advert\n", ""),
    "Company": "---\nresearched: 2026-12-18\n---\n\n"
    "Quick research by Claude with web search. Check anything you'll rely on.\n\n## Mission\n\nMaps.\n",
    "Application": f"{roles.NOTHING_HERE}\n",
}
# A reason in each form a person or an editor may write it, and what it says
FORMS = {
    "": "",
    " Too far": "Too far",
    ' "Too far: \\"London\\", 5 days"': 'Too far: "London", 5 days',
    " 'It''s far, #1 reason'": "It's far, #1 reason",
    " Too far for me\n  and the team\n  is small": "Too far for me and the team is small",
    ' "Too far for me\n  and small"': "Too far for me and small",
    " |\n  Too far.\n  Too junior.": "Too far. Too junior.",
    " >-\n  Too far.\n\n  Too junior.": "Too far. Too junior.",
    "\n  - Too far\n  - Too junior": "Too far; Too junior",
    "\n- Too far\n- Too junior": "Too far; Too junior",
    " Too far # said Sam": "Too far",
}


def reason(text: str) -> str:
    return index_note.Role(Path("Index.md"), False, text).dealbreaker


class TheReason(unittest.TestCase):
    """`why_not` is called `dealbreaker`, and no reason is lost on the way."""

    def test_only_its_name_changes_in_whatever_form_it_was_written(self) -> None:
        for written, says in FORMS.items():
            for end in ("\n", "\r\n"):
                with self.subTest(written, end=end):
                    note = INDEX.format(written).replace("\n", end)
                    new = properties.renamed(note)
                    self.assertEqual(new.encode(), note.replace("why_not:", "dealbreaker:").encode())
                    self.assertEqual((reason(note), reason(new)), (says, says))
                    self.assertEqual(properties.renamed(new), new)

    def test_the_same_word_anywhere_else_stays(self) -> None:
        note = '---\nwhy_not_yet: "x"\nmotivation: "why_not: a joke"\n---\n\nwhy_not: my own words\n\n---\nwhy_not: x\n---\n'
        self.assertEqual(properties.renamed(note), note)
        for no_properties in ("why_not: x\n", "", "---\nwhy_not: never closed\n"):
            self.assertEqual(properties.renamed(no_properties), no_properties)

    def test_a_note_with_both_keeps_both_reasons_on_one_line(self) -> None:
        for new, old, both in (
            ("", ' "Too far"', 'dealbreaker: "Too far"\n'),
            (' ""', ' "Too far"', 'dealbreaker: "Too far"\n'),
            ("", " Too far # said Sam", "dealbreaker: Too far # said Sam\n"),
            ("", "\n  - Too far\n# mine\n  - Too big", "dealbreaker:\n  - Too far\n# mine\n  - Too big\n"),
            (' "Too junior"', "", 'dealbreaker: "Too junior"\n'),
            (' "Too far"', " Too far", 'dealbreaker: "Too far"\n'),
            (' "Too junior; Too far"', " Too far", 'dealbreaker: "Too junior; Too far"\n'),
            (' "Too junior; Too far"', " 'Too junior; Too far'", 'dealbreaker: "Too junior; Too far"\n'),
            (
                ' "Too big; Too junior; Too far"',
                " Too junior; Too far",
                'dealbreaker: "Too big; Too junior; Too far"\n',
            ),
            (
                " Too junior; Too far away",
                " Too junior; Too fa",
                'dealbreaker: "Too junior; Too far away; Too junior; Too fa"\n',
            ),
            (" Too junior", " 'Too \"far\"'", 'dealbreaker: "Too junior; Too \\"far\\""\n'),
            (" Too junior\n  for me", " |\n  Too far\n  away", 'dealbreaker: "Too junior for me; Too far away"\n'),
        ):
            for note in (
                f"---\nstatus: x\ndealbreaker:{new}\napplied:\nwhy_not:{old}\nmine: 4\n---\n\nText\n",
                f"---\nstatus: x\nwhy_not:{old}\napplied:\ndealbreaker:{new}\nmine: 4\n---\n\nText\n",
            ):
                with self.subTest(note):
                    text = properties.renamed(note)
                    self.assertIn(both, text)
                    self.assertEqual(text.count("Too far"), min(1, both.count("Too far")))
                    left = text.replace(both, "")
                    self.assertEqual(left, "---\nstatus: x\napplied:\nmine: 4\n---\n\nText\n")
                    self.assertEqual(properties.renamed(text), text)
                    windows = properties.renamed(note.replace("\n", "\r\n"))
                    self.assertEqual(windows.encode(), text.replace("\n", "\r\n").encode())

    def test_two_reasons_that_cannot_be_joined_for_certain_both_stay_and_both_are_read(self) -> None:
        for new, old in (
            (" Too junior", " [Too far, too big]"),
            (" [Too junior]", " Too far"),
            (" Too junior", " Too far # said Sam"),
            (" Too junior # said Sam", " Too far"),
            (" Too junior", ' "Too far'),
            (" Too junior", "\n  - Too far\n# mine\n  - Too big"),
            ("\n  - Too junior\n# mine\n  - Too far", " Too big"),
            ("\n# mine\n  - Too junior\n  - Too far", " Too big"),
            ("\n  - Too far\n# mine\n  - Too junior", " Too far"),
        ):
            with self.subTest(new=new, old=old):
                note = f"---\ndealbreaker:{new}\nwhy_not:{old}\n---\n"
                self.assertEqual(properties.renamed(note), note)
                self.assertIn("Too junior", reason(note))
                self.assertIn("Too far", reason(note))

    def test_whatever_two_forms_meet_every_word_is_still_there(self) -> None:
        for new, old in itertools.product(FORMS, FORMS):
            with self.subTest(new=new, old=old):
                note = f"---\ndealbreaker:{new.replace('Too', 'Not')}\nwhy_not:{old}\napplied:\n---\n\nText\n"
                text = properties.renamed(note)
                for says in (FORMS[new].replace("Too", "Not"), FORMS[old]):
                    self.assertIn(says, reason(note))
                    self.assertIn(says, reason(text))
                self.assertEqual("said Sam" in note, "said Sam" in text)
                self.assertTrue(text.endswith("\napplied:\n---\n\nText\n"))


class TheTags(unittest.TestCase):
    """rolecrawl's own tag goes from a note, and every tag of yours stays."""

    def head(self, tags: str) -> str:
        return f"---\nstatus: x\n{tags}mine: 4\n---\n\n#job-role in the text\n"

    def test_ours_goes_and_the_property_with_it_unless_one_of_yours_is_there(self) -> None:
        for tags, left in (
            ("tags:\n  - job-role\n", ""),
            ("tags:\n- job-role\n", ""),
            ('tags:\n  - "job-role"\n', ""),
            ("tags:\n", ""),
            ("tags: []\n", ""),
            ("tags: job-role\n", ""),
            ("tags: [job-role]\n", ""),
            ("tags:\n  - job-role\n  - remote\n", "tags:\n  - remote\n"),
            ("tags:\n  - remote\n  - 'job-role'\n  - 'my pick'\n", "tags:\n  - remote\n  - 'my pick'\n"),
            ("tags:\n  - job-role # rolecrawl's\n", "tags:\n  - job-role # rolecrawl's\n"),
            ("tags:\n  # mine\n  - job-role\n", "tags:\n  # mine\n"),
            ('tags: [job-role, remote, "my pick"]\n', 'tags: [remote, "my pick"]\n'),
            ("tags: ['job-role', 'my pick']\n", "tags: ['my pick']\n"),
            ("tags: [remote, job-role]\n", "tags: [remote]\n"),
            ('tags: ["a, job-role, b"]\n', 'tags: ["a, job-role, b"]\n'),
            ("tags: [job-role] # [mine]\n", "tags: [job-role] # [mine]\n"),
            ("tags:\n  - job-role\n# mine\n", "# mine\n"),
            ("tags:\n  - job-role\n# mine\n  - dream\n", "tags:\n  - job-role\n# mine\n  - dream\n"),
            ("tags:\n- job-role\n\n# mine\n- dream\n", "tags:\n- job-role\n\n# mine\n- dream\n"),
            ("tags:\n# mine\n\n# too\n  - job-role\n", "tags:\n# mine\n\n# too\n  - job-role\n"),
            ("tags: [job-role,\n  remote]\n", "tags: [job-role,\n  remote]\n"),
            ("tags: remote\n", "tags: remote\n"),
            ("tags: job-role, remote\n", "tags: job-role, remote\n"),
            ("tags:\n  - job-roles\n  - job-company\n", "tags:\n  - job-roles\n  - job-company\n"),
        ):
            for end in ("\n", "\r\n"):
                with self.subTest(tags, end=end):
                    text = properties.without_tag(self.head(tags).replace("\n", end), "job-role")
                    self.assertEqual(text.encode(), self.head(left).replace("\n", end).encode())
                    self.assertEqual(properties.without_tag(text, "job-role"), text)

    def test_a_note_left_with_no_properties_has_no_empty_block_at_its_top(self) -> None:
        for end in ("\n", "\r\n"):
            note = "---\ntags:\n  - job-application\n---\n\n## Log\n\n- x\n".replace("\n", end)
            text = properties.without_tag(note, "job-application")
            self.assertEqual(text.encode(), "## Log\n\n- x\n".replace("\n", end).encode())


class TheDepthOfTheResearch(unittest.TestCase):
    """The first sentence of a Company note says how deep its research is, in place of `depth`."""

    def test_the_sentence_says_it_and_the_property_goes(self) -> None:
        for depth, said in (("light", "Quick research"), ("deep", "Full research")):
            for quoted in (f'"{depth}"', depth, f"'{depth}'"):
                with self.subTest(quoted):
                    note = OLDER["Company"].replace('"light"', quoted)
                    text = properties.without_depth(note)
                    self.assertEqual(
                        text,
                        note.replace(f"depth: {quoted}\n", "").replace("Researched", said),
                    )
                    self.assertEqual(properties.without_depth(text), text)

    def test_a_company_that_is_not_researched_yet_loses_an_empty_one(self) -> None:
        note = '---\nresearched:\ndepth: ""\n---\n\nNot researched yet. Moving the role to To draft does it.\n'
        self.assertEqual(properties.without_depth(note), note.replace('depth: ""\n', ""))

    def test_what_you_wrote_there_stays(self) -> None:
        for note in (
            OLDER["Company"].replace('"light"', "ask Sam"),
            OLDER["Company"].replace('"light"', '"light"\n  and more'),
            OLDER["Company"].replace('"light"', '"light"\n\n  and more'),
            OLDER["Company"].replace(' "light"', "\n# mine\n  - light"),
            OLDER["Company"].replace(' "light"', "\n- light"),
            "No properties, and depth: light\n",
        ):
            self.assertEqual(properties.without_depth(note), note)
        mine = OLDER["Company"].replace(OPENING, "Sam works here.").replace("Maps.", OPENING)
        self.assertEqual(properties.without_depth(mine), mine.replace('depth: "light"\n', ""))


class OlderVault(unittest.TestCase):
    """A vault with one role on the board and one in Archive, as 5.9.0 wrote them, a run note and a board."""

    def setUp(self) -> None:
        own_state_folder(self)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.tracker = self.root / "Job Search"
        self.cfg = CFG | {
            "vault": str(self.root),
            "tracker_dir": self.tracker,
            "roles_dir": self.tracker / "Roles",
            "runs_dir": self.tracker / "Runs",
        }
        self.backups = self.root / "backups"
        for module in (headings, saved_files):
            self.enterContext(mock.patch.object(module, "BACKUPS", self.backups))
        self.acme = self.role("Roles/Acme, Engineer - UK")
        self.bolt = self.role("Archive/Bolt, Engineer - UK")
        self.run_note = self.write(
            self.tracker / "Runs/2026-12-20-1800.md", "---\ndate: 2026-12-20\ntags:\n  - job-run\n---\n\n- x\n"
        )
        self.board = self.tracker / tracker.BASE
        self.write(self.board, (PINNED / "base-5.9.0.base").read_text(encoding="utf-8"))

    def role(self, where: str) -> Path:
        for name, text in OLDER.items():
            self.write(self.tracker / where / f"{name}.md", text)
        return self.tracker / where

    def write(self, path: Path, text: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
        os.utime(path, (1_700_000_000, 1_700_000_000))
        return path

    def offer(self, answer: bool = True, d: bool = False, force: bool = False) -> tuple[mock.Mock, str]:
        err = io.StringIO()
        with mock.patch.object(init, "yes", return_value=answer) as yes, contextlib.redirect_stderr(err):
            init.offer_note_changes(self.cfg, d, force)
        return yes, " ".join(err.getvalue().split())

    def hashes(self) -> dict[str, str]:
        return vault_hashes(self.tracker)

    def text(self, folder: Path, name: str) -> str:
        return (folder / f"{name}.md").read_bytes().decode()


class WhatInitChanges(OlderVault):
    def test_every_note_and_the_board_change_once_and_a_second_init_asks_nothing(self) -> None:
        before = {p: p.read_bytes() for p in self.tracker.rglob("*") if p.is_file()}
        with mock.patch.object(headings, "write_note", side_effect=vault_files.write_note) as write:
            yes, said = self.offer()
        yes.assert_called_once_with("Change them now?", False, default=True)
        for folder in (self.acme, self.bolt):
            for name, text in NEWER.items():
                with self.subTest(folder=folder.parent.name, note=name):
                    self.assertEqual(self.text(folder, name), text)
        self.assertEqual(self.run_note.read_text(encoding="utf-8"), "---\ndate: 2026-12-20\n---\n\n- x\n")
        # init offers the newer views after this, on their own
        self.assertEqual(
            self.board.read_text(encoding="utf-8"), (PINNED / "base-5.14.0.base").read_text(encoding="utf-8")
        )
        self.assertEqual(write.call_count, 9)
        self.assertEqual(len({c.args[0] for c in write.call_args_list}), 9)
        for line in (
            "why_not becomes dealbreaker in 2 notes, with all you wrote there",
            "rolecrawl's own tag, such as job-role, goes from 9 notes. Yours stay",
            "depth goes from 2 Company notes.",
            "The column for why_not in Tracker.base becomes Dealbreaker",
            "Changed 9 notes",
        ):
            self.assertIn(line, said)
        copies = {p.relative_to(self.backups).parts[1:]: p.read_bytes() for p in self.backups.rglob("*") if p.is_file()}
        self.assertEqual(copies, {p.relative_to(self.tracker).parts: raw for p, raw in before.items()})
        after = self.hashes()
        yes, said = self.offer()
        yes.assert_not_called()
        self.assertEqual((said, self.hashes()), ("", after))

    def test_the_words_properties_and_tags_of_yours_are_all_there_after(self) -> None:
        mine = INDEX.format(" |\n  Too far.\n  Too junior.").replace(
            "  - job-role\n", "  - job-role\n  - dream\nrank: 1\n"
        )
        mine = mine.replace("Mine.\n", "why_not: ask Sam  \n\n\n#job-role 🚀\n")
        self.write(self.acme / "Index.md", mine)
        self.offer()
        self.assertEqual(
            self.text(self.acme, "Index"), mine.replace("why_not: |", "dealbreaker: |").replace("  - job-role\n", "")
        )

    def test_a_note_with_a_title_too_is_copied_and_written_once(self) -> None:
        titled = OLDER["Company"].replace(OPENING, f"# Acme\n\n{OPENING}")
        self.write(self.acme / "Company.md", titled)
        with mock.patch.object(headings, "write_note", side_effect=vault_files.write_note) as write:
            yes, _ = self.offer()
        self.assertEqual(yes.call_count, 2)
        self.assertEqual(self.text(self.acme, "Company"), NEWER["Company"])
        self.assertEqual([c.args[0] for c in write.call_args_list].count(self.acme / "Company.md"), 1)
        self.assertEqual([p.read_text(encoding="utf-8") for p in self.backups.glob("*/Roles/*/Company.md")], [titled])

    def test_no_changes_nothing_and_is_asked_again(self) -> None:
        before = self.hashes()
        _, said = self.offer(answer=False)
        self.assertIn("Nothing changed, and nothing waits for it", said)
        self.assertEqual(self.hashes(), before)
        self.assertFalse(self.backups.exists())
        self.offer(answer=False)[0].assert_called_once()

    def test_defaults_says_what_there_is_to_do_and_only_force_does_it(self) -> None:
        before = self.hashes()
        yes, said = self.offer(d=True)
        yes.assert_not_called()
        self.assertIn("init --force from a script", said)
        self.assertEqual(self.hashes(), before)
        yes, _ = self.offer(d=True, force=True)
        yes.assert_not_called()
        self.assertEqual(self.text(self.bolt, "Index"), NEWER["Index"])

    def test_a_note_that_is_in_use_waits_for_the_next_init(self) -> None:
        now = self.acme / "Index.md"
        os.utime(now)
        drafting = self.role("Roles/Cove, Engineer - UK")
        self.write(drafting / "Index.md", OLDER["Index"].replace("Not applying", names.DRAFTING))
        _, said = self.offer()
        self.assertIn("Left 5 notes as before", said)
        self.assertEqual(self.text(self.acme, "Index"), OLDER["Index"])
        self.assertEqual(self.text(drafting, "Company"), OLDER["Company"])
        self.assertEqual(self.text(self.acme, "Company"), NEWER["Company"])

    def test_what_you_write_while_it_runs_is_kept(self) -> None:
        index = self.acme / "Index.md"
        yours = OLDER["Index"].replace("Too far", "Much too far")
        real = Path.write_bytes

        def copied(path: Path, raw: bytes) -> int:
            if path.name == "Index.md" and "Roles" in path.parts and self.backups in path.parents:
                real(index, yours.encode())  # Obsidian saves the note while its copy is made
            return real(path, raw)

        with mock.patch.object(Path, "write_bytes", copied):
            _, said = self.offer()
        self.assertIn("Left 1 note as before", said)
        self.assertEqual(self.text(self.acme, "Index"), yours)
        os.utime(index, (1_700_000_000, 1_700_000_000))
        self.offer()
        self.assertIn('dealbreaker: "Much too far, and too junior"', self.text(self.acme, "Index"))

    def test_a_property_rolecrawl_sets_at_that_moment_is_kept(self) -> None:
        index = self.acme / "Index.md"
        real = Path.write_bytes
        a_run = threading.Thread(target=vault_files.change_field, args=(index, "listing", "Closed"))
        waited = []

        def copied(path: Path, raw: bytes) -> int:
            if path.name == "Index.md" and "Roles" in path.parts and self.backups in path.parents:
                a_run.start()  # a run finds the advert closed while the note is copied, and has to wait
                a_run.join(0.2)
                waited.append(a_run.is_alive())
            return real(path, raw)

        with mock.patch.object(Path, "write_bytes", copied):
            _, said = self.offer()
        a_run.join()
        self.assertEqual(waited, [True])
        self.assertNotIn("as before", said)
        self.assertEqual(self.text(self.acme, "Index"), NEWER["Index"].replace('"Open"', '"Closed"'))

    def test_why_not_typed_again_later_is_taken_in_at_the_next_init(self) -> None:
        self.offer()
        index = self.acme / "Index.md"
        self.write(index, NEWER["Index"].replace("applied:", "why_not: Too big\napplied:"))
        _, said = self.offer()
        self.assertIn("why_not becomes dealbreaker in 1 note,", said)
        self.assertIn('dealbreaker: "Too far, and too junior; Too big"\napplied:', self.text(self.acme, "Index"))

    def test_a_note_that_keeps_both_names_is_named_once_there_is_something_to_do(self) -> None:
        self.write(self.acme / "Index.md", NEWER["Index"].replace("applied:", "why_not: [Too big]\napplied:"))
        self.assertIn("1 note keeps both why_not and dealbreaker", self.offer()[1])
        self.assertIn("why_not: [Too big]\n", self.text(self.acme, "Index"))
        yes, said = self.offer()
        yes.assert_not_called()
        self.assertEqual(said, "")

    def test_a_byte_order_mark_stays_and_stops_no_change(self) -> None:
        for name, text in OLDER.items():
            self.write(self.acme / f"{name}.md", "\ufeff" + text)
        yes, said = self.offer()
        yes.assert_called_once()
        self.assertNotIn("both", said)
        for name, text in NEWER.items():
            with self.subTest(name):
                self.assertEqual(self.text(self.acme, name), "\ufeff" + text)
        self.offer()[0].assert_not_called()

    def test_a_note_with_the_earlier_name_alone_is_never_said_to_have_both(self) -> None:
        index = self.write(self.acme / "Index.md", " " + OLDER["Index"])
        found = properties.find(self.cfg, [index])
        self.assertEqual(
            (found.notes, found.both), ([], [])
        )  # a space before the first line, so Obsidian sees no properties

    def test_it_stops_on_yes_while_a_note_is_only_in_the_cloud(self) -> None:
        before = self.hashes()
        with (
            mock.patch.object(files, "in_cloud", side_effect=lambda p: p == self.bolt / "Company.md"),
            self.assertRaises(SystemExit) as stop,
        ):
            self.offer()
        self.assertIn("1 of your notes", str(stop.exception.code))
        self.assertEqual(self.hashes(), before)

    def test_notes_in_an_older_layout_or_with_an_old_status_wait_for_their_own_step(self) -> None:
        for module, name in ((restructure, "pending"), (rename, "pending_step")):
            with mock.patch.object(module, name, return_value=[self.acme]):
                self.assertEqual(self.offer(force=True)[1], "")

    def test_a_card_you_add_and_a_note_of_your_own_are_never_touched(self) -> None:
        card = self.write(self.tracker / "Roles/Dune.md", '---\nstatus: "To add"\ntags:\n  - job-role\n---\n')
        own = self.write(self.acme / "Interview.md", "---\nwhy_not: x\ndepth: light\ntags:\n  - job-role\n---\n")
        before = card.read_bytes(), own.read_bytes()
        self.offer()
        self.assertEqual((card.read_bytes(), own.read_bytes()), before)

    def test_what_it_leaves_is_what_new_notes_have_so_a_run_rewrites_none(self) -> None:
        self.offer()
        after = self.hashes()
        self.assertEqual(layout.refresh_documents(self.cfg), 0)
        self.assertEqual(self.hashes(), after)
        self.assertEqual(roles.application_note(self.cfg, self.acme.name), NEWER["Application"])
        new = NEWER["Company"].replace("by Claude", "by the AI")  # an older note goes on saying which AI it was
        self.assertEqual(roles.company_note({"Mission": "Maps."}, "light", "2026-12-18"), new)

    def test_new_notes_give_it_nothing_to_do(self) -> None:
        path = publish.write_note(reviewed(research={"stands_for": "Maps."}), self.cfg)
        assert path is not None
        self.offer()
        found = properties.find(self.cfg, headings.notes(self.cfg))
        self.assertEqual((found.notes, found.both), ([], []))
        for note in path.parent.iterdir():
            self.assertNotRegex(note.read_text(encoding="utf-8"), r"(?m)^(why_not|tags|depth):")


class TheBoard(OlderVault):
    """The board's column gets the new name, whoever wrote the file."""

    def test_a_board_you_changed_has_only_the_column_changed(self) -> None:
        for as_saved in (str, lambda t: t.replace("\n", "\r\n")):
            mine = self.board.read_text(encoding="utf-8").replace('name: "All roles"', 'name: "why_not, all"')
            mine = as_saved(mine.replace("views:\n", "views:\n  # mine\n", 1))
            self.write(self.board, mine)
            self.assertFalse(tracker.same_views(mine, self.cfg))
            self.offer()
            expected = mine.replace("note.why_not", "note.dealbreaker").replace('"Why not"', '"Dealbreaker"')
            self.assertEqual(self.board.read_bytes().decode(), expected)

    def test_a_label_of_yours_stays_and_so_does_a_board_that_has_both(self) -> None:
        mine = self.board.read_text(encoding="utf-8").replace('"Why not"', '"No because"')
        self.assertEqual(tracker.renamed(mine), mine.replace("why_not", "dealbreaker"))
        own = "  formula.mine:\n    displayName: Why not\n"
        self.assertEqual(tracker.renamed(own), own)
        both = mine.replace("- note.why_not\n", "- note.why_not\n      - note.dealbreaker\n")
        self.assertNotEqual(both, mine)
        self.assertEqual(tracker.renamed(both), both)

    def test_a_filter_or_a_formula_of_yours_that_names_it_goes_on_working(self) -> None:
        for mine, now in (
            (
                '  why: "if(note.why_not, note.why_not, \\"\\")"\n',
                '  why: "if(note.dealbreaker, note.dealbreaker, \\"\\")"\n',
            ),
            ('    - why_not != ""\n', '    - dealbreaker != ""\n'),
            ('  why: note["why_not"]\n', '  why: note["dealbreaker"]\n'),
            ("  my_why_not: note.why_not_yet\n", "  my_why_not: note.why_not_yet\n"),
        ):
            self.assertEqual(tracker.renamed(mine), now)

    def test_boards_of_earlier_versions_are_still_known_as_theirs_once_renamed(self) -> None:
        for name in ("5.0.0", "5.5.0", "5.9.0"):
            text = (PINNED / f"base-{name}.base").read_text(encoding="utf-8")
            with self.subTest(name):
                self.assertTrue(tracker.views_are_earlier(text, self.cfg))
                self.assertIn(tracker.views_digest(tracker.renamed(text)), tracker.SHIPPED_VIEWS)

    def test_with_no_board_or_one_that_cannot_be_read_the_notes_change_all_the_same(self) -> None:
        self.board.write_bytes(b"\xff\xfe")
        self.offer()
        self.assertEqual(self.text(self.acme, "Index"), NEWER["Index"])
        self.board.unlink()
        self.write(self.acme / "Index.md", OLDER["Index"])
        self.offer()
        self.assertEqual(self.text(self.acme, "Index"), NEWER["Index"])

    def test_a_board_that_cannot_be_changed_is_said_and_stops_nothing(self) -> None:
        was = self.board.read_bytes()
        real = vault_files.write_note

        def held(path: Path, text: str) -> None:
            if path == self.board:
                raise PermissionError(13, "Permission denied", str(path))
            real(path, text)

        for where, what in (
            (mock.patch.object(vault_files, "write_note", held), "Permission denied"),
            (mock.patch("shutil.copy2", side_effect=OSError(28, "No space left on device")), "No space"),
            (mock.patch.object(init, "tracker_copy", side_effect=OSError(30, "Read-only file system")), "Read-only"),
        ):
            with self.subTest(what), where:
                self.write(self.acme / "Index.md", OLDER["Index"])
                _, said = self.offer()
                self.assertIn("Tracker.base could not be changed, and still names why_not", said)
                self.assertIn(what, said)
                self.assertIn("init again", said)
                self.assertNotIn("has the column Dealbreaker", said)
                self.assertEqual(self.text(self.acme, "Index"), NEWER["Index"])
                self.assertEqual(self.board.read_bytes(), was)
        yes, said = self.offer()  # the next init has the board left to do
        yes.assert_called_once()
        self.assertIn("Tracker.base has the column Dealbreaker", said)


class ReasonsTheTrackerDoesNotShow(OlderVault):
    """The new views have no column for `why_not`, so what a note still has there is said before they are written."""

    def views(self, d: bool = False) -> str:
        """What init says about the tracker's views before it asks."""
        err = io.StringIO()
        asked = mock.Mock(side_effect=lambda *_, **__: print("ASKED", file=err))
        with (
            mock.patch.object(init, "yes", asked),
            mock.patch.object(init, "write_tracker_views"),
            contextlib.redirect_stderr(err),
        ):
            init.offer_tracker_views(self.cfg, d)
        return " ".join(err.getvalue().partition("ASKED")[0].split())

    def tracker_says(self) -> str:
        err = io.StringIO()
        with (
            mock.patch.object(tracker, "config", return_value=self.cfg),
            mock.patch("sys.argv", ["tracker"]),
            contextlib.redirect_stderr(err),
        ):
            tracker.main()
        return " ".join(err.getvalue().split())

    def test_init_says_it_before_it_asks_and_tracker_after_it_has_written(self) -> None:
        hidden = "a reason under why_not, which the Dealbreaker column does not show."
        self.assertIn(f"1 note has {hidden} A later question offers to change that.", self.views())
        self.role("Roles/Cove, Engineer - UK")
        said = self.tracker_says()
        self.assertIn(f"2 notes have {hidden} {files.program()} init offers to change that.", said)

    def test_a_note_that_init_cannot_change_is_not_counted_as_one_it_offers_to(self) -> None:
        hidden = "a reason under why_not, which the Dealbreaker column does not show."
        both = INDEX.format(' "Too far"  # ask Sam\ndealbreaker: "Too junior"')
        self.assertEqual(properties.renamed(both), both)
        self.role("Roles/Cove, Engineer - UK")
        self.write(self.tracker / "Roles/Cove, Engineer - UK/Index.md", both)
        self.assertIn(f"1 note has {hidden} A later question offers to change that.", self.views())
        self.assertIn(f"1 note has {hidden} {files.program()} init offers to change that.", self.tracker_says())
        self.write(self.acme / "Index.md", both)
        self.assertNotIn("why_not", self.tracker_says())

    def test_with_no_reason_there_nothing_is_said(self) -> None:
        # A role in Archive is in no view, and one only in the cloud is never downloaded to look
        self.role("Roles/Cove, Engineer - UK")
        with mock.patch.object(files, "in_cloud", side_effect=lambda p: "Cove, Engineer - UK" in p.parts):
            for empty in ("", ' ""', " # ask Sam"):
                with self.subTest(empty):
                    self.write(self.board, (PINNED / "base-5.9.0.base").read_text(encoding="utf-8"))
                    self.write(self.acme / "Index.md", INDEX.format(empty))
                    self.assertNotIn("why_not", self.views())
                    self.assertNotIn("why_not", self.tracker_says())
        self.write(self.acme / "Index.md", NEWER["Index"])
        (self.tracker / "Roles/Cove, Engineer - UK/Index.md").write_bytes(b"why_not: \xff\n")
        self.assertNotIn("why_not", self.tracker_says())


class BeforeInitRuns(OlderVault):
    """A note with `why_not` works as before, whether or not `init` ever runs."""

    def test_a_run_after_the_update_writes_none_of_the_older_notes(self) -> None:
        before = self.hashes()
        self.assertEqual(layout.refresh_documents(self.cfg), 0)
        self.assertEqual(self.hashes(), before)

    def test_calibrate_counts_a_reason_under_either_name_and_both_when_there_are_two(self) -> None:
        self.write(self.bolt / "Index.md", NEWER["Index"])
        report = calibrate.report(self.cfg)
        self.assertIn("- Why you passed (`dealbreaker`):\n  - Too far, and too junior (2)\n", report)
        self.write(self.bolt / "Index.md", NEWER["Index"].replace("applied:", "why_not: Too big\napplied:"))
        self.assertIn("  - Too far, and too junior; Too big (1)\n", calibrate.report(self.cfg))

    def test_the_export_has_the_reason_in_both_columns_and_the_tags_a_note_has(self) -> None:
        self.write(self.bolt / "Index.md", NEWER["Index"].replace("source:", "tags:\n  - dream\nsource:"))
        header, *rows = export.Csv().render(list(publish.tracked_roles(self.cfg)), False).decode().splitlines()
        self.assertIn(",why_not,tags,motivation,dealbreaker,website,archived,folder", header)
        for row, tags in zip(rows, ("job-role", "dream"), strict=True):
            why = '"Too far, and too junior"'
            self.assertIn(f",{why},{tags},Maps save lives,{why},", row)

    def test_the_fingerprint_kept_by_the_version_before_still_fits_the_note_and_the_renamed_one(self) -> None:
        # What cards.rest_of gave before `dealbreaker`, for a note with this reason
        # and these tags of yours below rolecrawl's
        for (written, yours), kept in {
            ("", ""): "23767af987e8785d",
            (' "Too far, and too junior"', ""): "8109a29b6b88e20d",
            (" 'It''s far'", ""): "b3da07949333f0c2",
            (" Too far\n  to go", ""): "6a593458dcfa76dc",
            (' "Too far"', "  - dream\n"): "cc68c1915f9b6657",
            (' "Too far"', "  - job-role/uk\n"): "feab1836b368b7da",
            (' "Too far"', "  - my-job-role\n"): "ab2f054ebb668ad4",
            (' "Too far"', "  - 2026-12-01\n"): "5f49624b27a2a99b",
        }.items():
            with self.subTest(written=written, yours=yours):
                note = INDEX.format(written).replace("  - job-role\n", f"  - job-role\n{yours}")
                self.assertEqual(cards.rest_of(note), kept)
                self.assertEqual(cards.rest_of(properties.brought_up(self.cfg, self.acme / "Index.md", note)), kept)

    def test_the_place_of_rolecrawls_own_tag_among_yours_does_not_count(self) -> None:
        listed = "tags:\n  - job-role\n"
        for yours in ("dream", "job-role/uk", "my-job-role"):
            first = INDEX.format("").replace(listed, f"{listed}  - {yours}\n")
            for tags in (f"tags:\n  - {yours}\n  - job-role\n", f"tags: [{yours}, job-role]\n", f"tags: {yours}\n"):
                with self.subTest(tags):
                    note = INDEX.format("").replace(listed, tags)
                    after = properties.brought_up(self.cfg, self.acme / "Index.md", note)
                    self.assertNotIn("job-role", after.replace(yours, ""))
                    self.assertEqual(cards.rest_of(note), cards.rest_of(first))
                    self.assertEqual(cards.rest_of(after), cards.rest_of(first))


if __name__ == "__main__":
    unittest.main()
