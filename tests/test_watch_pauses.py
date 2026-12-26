"""Tests for watch.py: work that waits while the AI is out of reach."""

from __future__ import annotations

import os
import time
from concurrent.futures import Future
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import draft, llm, names, notify, vault_files, watch

from .support import RoleBoard, StubBoard, claude_answers, made_up_ai, own_state_folder

WHETHER_CLAUDE_ANSWERS = llm.out_of_reach  # the real one, before a board puts a stand-in there


class AtOnce:
    """A pool that does its work when it is given it, so no thread decides the order."""

    def submit(self, fn: Any, *args: Any) -> Future[Any]:
        future: Future[Any] = Future()
        try:
            future.set_result(fn(*args))
        except BaseException as e:  # noqa: BLE001 - a real pool keeps any exception, for the watcher to find
            future.set_exception(e)
        return future


class ClaudeOutOfReach(RoleBoard):
    """A reason that lasts for days is told once, and leaves the cards and their notes alone meanwhile."""

    WEEKLY = "Claude's usage limit is reached for now (You've hit your weekly limit · resets Mon 12:00am). Try later."
    LATER = "Claude's usage limit is reached for now (You've hit your session limit · resets 3:45pm). Try later."

    def setUp(self) -> None:
        super().setUp()
        own_state_folder(self)
        self.now = time.time()
        self.ends = float("inf")  # when Claude answers again
        self.stop: llm.UnavailableError = llm.LimitError(self.WEEKLY)
        self.send = self.enter(mock.patch.object(notify, "send"))
        self.asked = self.enter(mock.patch.object(llm, "out_of_reach", side_effect=self.question))
        self.drafted = self.enter(mock.patch.object(draft, "draft", side_effect=self.draft))
        clock = mock.Mock(wraps=time, time=lambda: self.now, monotonic=lambda: self.now)
        self.enter(mock.patch.object(watch, "time", clock))
        self.writes: list[str] = []
        self.note_written = vault_files.write_note
        self.enter(mock.patch.object(vault_files, "write_note", side_effect=self.write))
        self.index = self.role("Acme", "To draft")

    def enter(self, patcher: Any) -> mock.Mock:
        started: mock.Mock = patcher.start()
        self.addCleanup(patcher.stop)
        return started

    def write(self, path: Path, text: str, *was: Any) -> None:
        self.note_written(path, text, *was)
        if path.name != "Status.md":  # which has the time of day in it, so it is written when a minute has gone by
            self.writes.append(path.name)
            os.utime(path, (self.now, self.now))

    def question(self, _cfg: Any, _settings: Any) -> llm.UnavailableError | None:
        return self.stop if self.now < self.ends else None

    def draft(self, *_: Any) -> draft.Outcome:
        if self.now < self.ends:
            raise self.stop
        return draft.Outcome(files=[Path("CV.pdf")])

    def watcher(self) -> watch.Watcher:
        w = super().watcher()
        w.pool = AtOnce()  # type: ignore[assignment]
        return w

    def pass_time(self, w: watch.Watcher, hours: float) -> None:
        """Look every five minutes for so many hours."""
        for _ in range(int(hours * 12)):
            w.look()
            self.now += 5 * 60

    def alerts(self) -> list[str]:
        """What each alert says, but for the one that a draft is ready."""
        return [str(c.args[2]) for c in self.send.call_args_list if c.kwargs.get("about") != names.DRAFTS]

    def test_a_limit_of_three_days_is_told_once_and_moves_the_card_once(self) -> None:
        self.ends = self.now + 72 * 3600
        w = self.watcher()
        self.pass_time(w, 72)
        self.assertEqual(len(self.alerts()), 1)
        self.assertEqual(self.drafted.call_count, 1)
        # Drafting, the Log's two lines, and To draft again: all at the first try
        self.assertEqual(self.writes, ["Index.md", "Application.md", "Application.md", "Index.md"])
        self.assertIn('status: "To draft"', self.index.read_text(encoding="utf-8"))
        self.assertEqual(w.shown and w.shown[1], self.WEEKLY)  # the status note says it all along
        self.pass_time(w, 1)
        self.assertEqual(self.drafted.call_count, 2)
        self.assertIn('status: "Ready to apply"', self.index.read_text(encoding="utf-8"))
        self.assertEqual(len(self.alerts()), 1)
        self.assertEqual((w.waits[watch.DRAFTS].why, w.waits[watch.DRAFTS].told), ("", ""))

    def test_another_reason_is_told_and_another_time_in_the_same_one_is_not(self) -> None:
        w = self.watcher()
        self.pass_time(w, 2)
        self.stop = llm.LimitError(self.LATER)
        self.pass_time(w, 2)
        self.assertEqual(len(self.alerts()), 1)
        self.stop = llm.SignInError(names.Reason("Claude is signed out. Sign in.", "Claude is signed out."))
        self.pass_time(w, 2)
        self.assertEqual(len(self.alerts()), 2)
        self.assertEqual(self.alerts()[1], "Claude is signed out. Your cards wait in To draft.")

    def test_the_same_reason_is_told_again_after_a_draft_has_worked(self) -> None:
        self.ends = self.now + 3600
        w = self.watcher()
        self.pass_time(w, 3)
        self.assertIn('status: "Ready to apply"', self.index.read_text(encoding="utf-8"))
        self.ends = float("inf")
        self.role("Bolt", "To draft")
        self.pass_time(w, 2)
        self.assertEqual(len(self.alerts()), 2)

    def test_the_same_reason_is_told_again_when_nothing_waited_for_claude_in_between(self) -> None:
        w = self.watcher()
        w.look()
        draft.set_status(self.index, "Shortlisted", only_from="To draft")
        self.pass_time(w, 24)
        self.asked.assert_not_called()
        self.assertEqual(w.shown and w.shown[1], "")
        self.role("Bolt", "To draft")
        self.pass_time(w, 1)
        self.assertEqual(len(self.alerts()), 2)

    def test_the_same_reason_is_told_again_when_the_card_moved_away_while_claude_was_asked(self) -> None:
        for answer in (None, self.stop):  # what the question comes back with, once no card waits for it
            with self.subTest(answer=answer):
                self.send.reset_mock()
                index = self.role(f"Moved, {answer is None}", "To draft")
                w = self.watcher()
                w.look()
                self.assertEqual(len(self.alerts()), 1)
                self.now += watch.PAUSE
                out: Future[Any] = Future()
                with mock.patch.object(w.pool, "submit", return_value=out):
                    w.look()  # the question goes out
                for card in (index, self.index):
                    draft.set_status(card, "Shortlisted", only_from="To draft")
                w.look()
                out.set_result(answer)
                self.pass_time(w, 72)
                later = self.role(f"Later, {answer is None}", "To draft")
                self.pass_time(w, 1)
                self.assertEqual(len(self.alerts()), 2)
                draft.set_status(later, "Shortlisted", only_from="To draft")

    def test_a_draft_that_began_before_the_pause_and_ends_well_does_not_bring_the_alert_back(self) -> None:
        w = self.watcher()
        w.look()
        done: Future[draft.Outcome] = Future()
        done.set_result(draft.Outcome(files=[Path("CV.pdf")]))
        w.drafting["Bolt"] = done
        self.pass_time(w, 2)
        self.assertEqual(len(self.alerts()), 1)

    def test_a_reason_with_another_request_number_in_its_quote_is_the_same_reason(self) -> None:
        w = self.watcher()
        for number in range(6):
            self.stop = llm.BudgetError(f"The account is out of credit (Error code: 400 (request req_{number})).")
            self.pass_time(w, 1)
        self.assertEqual(len(self.alerts()), 1)

    def test_a_watcher_that_is_asking_claude_is_not_at_rest(self) -> None:
        w = self.watcher()
        self.assertTrue(w.idle())
        w.waits[watch.ADDS].asked = Future()
        self.assertFalse(w.idle())

    def test_claude_is_asked_once_for_each_pause_and_never_during_one(self) -> None:
        for name in ("Bolt", "Core"):
            self.role(name, "To draft")
        self.pass_time(self.watcher(), 10)
        self.assertLessEqual(self.asked.call_count, 20)
        self.assertGreaterEqual(self.asked.call_count, 17)  # five minutes a look, so a pause is 35


class OneKindOfWorkWaits(StubBoard):
    """Each kind of work asks its own models, so a limit on one model holds only the work that needs it."""

    OPUS = "Claude's usage limit is reached for now (You've hit your Opus limit). Try later."
    SONNET = "Claude's usage limit is reached for now (You've hit your Sonnet limit). Try later."

    def setUp(self) -> None:
        super().setUp()
        own_state_folder(self)
        self.cfg |= {"review_model": "sonnet", "research_model": "haiku", "draft_model": "opus"}
        self.now = time.time()
        self.enter(mock.patch.object(watch, "time", mock.Mock(wraps=time, time=lambda: self.now)))
        self.limits = {"opus": self.OPUS}
        self.asked: list[str] = []
        claude_answers(self).side_effect = WHETHER_CLAUDE_ANSWERS
        self.enter(mock.patch.object(llm, "writing", side_effect=self.call))
        self.drafted = self.enter(mock.patch.object(draft, "draft", side_effect=self.draft))
        self.added = self.enter(mock.patch.object(self.add, "add_advert", side_effect=self.review))
        self.unresearched: set[str] = set()  # the roles that a draft would research first
        self.enter(mock.patch.object(draft, "needs_research", side_effect=lambda f: f.name in self.unresearched))

    def call(self, *_: Any, by: llm.Chosen, **__: Any) -> str:
        model = by.model
        self.asked.append(model)
        if model in self.limits:
            raise llm.LimitError(self.limits[model])
        return "OK"

    def draft(self, _cfg: Any, folder: Path, *_: Any) -> draft.Outcome:
        if folder.name in self.unresearched and "haiku" in self.limits:
            raise llm.LimitError(self.limits["haiku"])
        if "opus" in self.limits:
            raise llm.LimitError(self.limits["opus"])
        return draft.Outcome(files=[Path("CV.pdf")])

    def review(self, *_: Any, **__: Any) -> Any:
        if "sonnet" in self.limits:
            raise llm.LimitError(self.limits["sonnet"])
        return self.add.Result(self.add.ADDED, self.role(f"Added {self.now}"))

    def to_draft(self, name: str = "Bolt, Engineer") -> Path:
        index = self.role(name)
        text = index.read_text(encoding="utf-8").replace("Shortlisted", watch.TO_DRAFT)
        index.write_text(text, encoding="utf-8")
        long_ago = self.now - 60
        os.utime(index, (long_ago, long_ago))
        return index

    def watcher(self) -> watch.Watcher:
        w = super().watcher()
        w.pool, w.add_pool = AtOnce(), AtOnce()  # type: ignore[assignment]
        return w

    def pass_time(self, w: watch.Watcher, hours: float) -> None:
        """Look every five minutes for so many hours."""
        for _ in range(int(hours * 12)):
            w.look()
            self.now += 5 * 60
            self.t += 5 * 60

    def titles(self) -> list[str]:
        return [str(call.args[1]).removeprefix("rolecrawl: ") for call in self.send.call_args_list]

    def test_opus_at_its_limit_holds_drafting_and_leaves_adding_to_sonnet(self) -> None:
        self.to_draft()
        w = self.watcher()
        w.look()
        self.assertEqual(self.titles(), ["drafting is waiting"])
        self.assertEqual(
            self.send.call_args.args[2], "The AI could not be used. Status.md says why. Your cards wait in To draft."
        )
        self.stub()
        self.pass_time(w, 24)
        self.added.assert_called_once()
        self.assertEqual(len([*self.roles.glob("Added*")]), 1)
        self.assertIn(f"Drafting is waiting: {self.OPUS}", self.waiting_line())
        self.assertEqual(set(self.asked), {"opus"})  # it refuses first, so no other model is asked, or counted
        self.assertEqual(len(self.titles()), 1)

    def test_the_research_model_at_its_limit_holds_only_a_draft_that_needs_research_first(self) -> None:
        self.limits = {"haiku": "Claude's usage limit is reached for now."}
        self.unresearched = {"Bolt, Engineer", "Crane, Engineer"}
        self.to_draft()
        w = self.watcher()
        w.look()
        self.assertEqual(self.titles(), ["drafting is waiting"])
        self.assertIn("Cards that are not researched yet wait in To draft.", self.send.call_args.args[2])
        researched, waits = self.to_draft("Acme, Engineer"), self.to_draft("Crane, Engineer")
        self.pass_time(w, 5)
        self.assertNotIn(watch.TO_DRAFT, researched.read_text(encoding="utf-8"))
        self.assertIn(watch.TO_DRAFT, waits.read_text(encoding="utf-8"))
        self.assertEqual([c.args[1].name for c in self.drafted.call_args_list], ["Bolt, Engineer", "Acme, Engineer"])
        self.assertEqual(set(self.asked), {"haiku"})
        self.limits = {}
        self.pass_time(w, 1)
        self.assertNotIn(watch.TO_DRAFT, waits.read_text(encoding="utf-8"))

    def test_sonnet_at_its_limit_holds_adding_and_nothing_is_asked_for_work_that_does_not_wait(self) -> None:
        self.limits = {"sonnet": self.SONNET}
        stub = self.stub()
        w = self.watcher()
        self.pass_time(w, 24)
        self.assertIn('status: "To add"', stub.read_text(encoding="utf-8"))
        self.assertEqual(self.titles(), ["adding is waiting"])
        self.assertIn(f"Adding is waiting: {self.SONNET}", self.waiting_line())
        self.assertEqual(set(self.asked), {"sonnet"})
        self.assertEqual(self.added.call_count, 1)

    def test_the_ai_is_asked_nothing_for_a_card_that_waits_for_something_else(self) -> None:
        name, going = self.to_draft().parent.name, mock.Mock(done=lambda: False)
        self.stub()
        for why in ("a card is added", "a company is researched", "a check stopped", "new settings"):
            with self.subTest(why):
                w = self.watcher()
                if why == "new settings":  # they wait for a draft to end, and each card waits for them
                    w.drafting, w.settings.read = {"Core": going}, [None, None]
                else:
                    w.unmarked = {name: float("inf")}  # what you sent for it is still to be marked
                w.adding = (self.roles / "Core.md", going) if why == "a card is added" else None
                w.again = ("Core", going) if why == "a company is researched" else None
                w.add_paused_until = float("inf") if why == "a check stopped" else 0.0
                for _ in range(3):
                    w.waits |= {kind: watch.Wait(why="a limit") for kind in (watch.DRAFTS, watch.ADDS)}
                    w.look()
                    self.t += watch.STUB_SETTLE
                self.assertEqual(self.asked, [])

    def test_a_long_draft_does_not_hold_the_question_that_adding_waits_for(self) -> None:
        self.limits = {"sonnet": self.SONNET}
        self.stub()
        w = self.watcher()
        self.pass_time(w, 0.25)
        self.added.assert_called_once()  # and it was refused
        w.pool = mock.Mock(submit=lambda *_: Future())  # a draft is at work, and whatever comes after it waits
        self.limits = {}
        self.pass_time(w, 1)
        self.assertEqual(self.asked, ["sonnet"])
        self.assertEqual(len([*self.roles.glob("Added*")]), 1)

    def test_two_kinds_of_work_that_wait_for_two_reasons_are_told_apart(self) -> None:
        self.limits["sonnet"] = self.SONNET
        self.to_draft()
        self.stub()
        w = self.watcher()
        self.pass_time(w, 5)
        self.assertEqual(sorted(self.titles()), ["adding is waiting", "drafting is waiting"])
        self.assertIn(f"Drafting and adding are waiting: {self.OPUS} {self.SONNET}", self.waiting_line())

    def test_two_kinds_of_work_that_wait_for_the_same_reason_give_one_alert(self) -> None:
        self.limits = dict.fromkeys(("opus", "sonnet"), "Claude is signed out.")
        self.to_draft()
        self.stub()
        w = self.watcher()
        self.pass_time(w, 24)
        self.assertEqual(self.titles(), ["drafting is waiting"])
        self.assertIn("Drafting and adding are waiting: Claude is signed out.", self.waiting_line())

    def test_each_kind_of_work_waits_for_its_own_models(self) -> None:
        for model, held in (
            ("opus", {watch.DRAFTS}),
            ("sonnet", {watch.DRAFTS, watch.ADDS}),  # a draft ends with the review model reading the letter
            ("haiku", {watch.FIRST, watch.AGAIN}),
        ):
            with self.subTest(model=model):
                self.limits = {model: f"{model} is at its limit."}
                found = {kind for kind, steps in watch.STEPS.items() if WHETHER_CLAUDE_ANSWERS(self.cfg, steps)}
                self.assertEqual(found, held)

    def test_an_ai_that_does_no_research_on_the_web_is_never_asked_whether_it_can(self) -> None:
        with made_up_ai():
            cfg = self.cfg | {"ai_provider": "robin", "research_model": "", "draft_provider": "claude-code"}
            self.assertIsNone(WHETHER_CLAUDE_ANSWERS(cfg, watch.STEPS[watch.AGAIN]))
        self.assertEqual(self.asked, [])
