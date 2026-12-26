"""Tests for cards.py: what is known of a card, how it is recognised and when it is forgotten."""

from __future__ import annotations

import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from rolecrawl import cards, saved_files, watch

from .support import LINK, NEW, own_state_folder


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
        with mock.patch.object(saved_files, "update_state", side_effect=OSError(28, "No space left on device")):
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
        with mock.patch.object(saved_files, "update_state", side_effect=OSError(28, "No space left on device")):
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
        with mock.patch.object(saved_files, "update_state", side_effect=OSError(28, "No space left on device")):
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
                with mock.patch.object(saved_files, "update_state", side_effect=full):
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
