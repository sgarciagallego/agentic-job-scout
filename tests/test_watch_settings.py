"""Tests for watch.py: settings and keys that change while the watcher runs."""

from __future__ import annotations

import contextlib
import json
import os
import re
import tempfile
import threading
from collections.abc import Callable
from concurrent.futures import wait
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    ai_claude_code,
    ai_program,
    check_docs,
    draft,
    figures,
    files,
    listings,
    names,
    pace,
    pay,
    places,
    roles,
    settings_file,
    status,
    ui,
    verify_claims,
    wanted_jobs,
    watch,
)

from .support import PATIENCE, Board, wait_for


class SettingsThatChange(Board):
    """config.toml and the key file, changed while the watcher runs."""

    def setUp(self) -> None:
        super().setUp()
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file, self.key_file = home / "config.toml", home / "env"
        self.shipped = settings_file.config_path().read_text(encoding="utf-8")  # the tests' own
        self.change("")
        clean = {k: v for k, v in os.environ.items() if k not in files.ENV_NAMES}
        self.enterContext(mock.patch.dict(os.environ, clean | {"ROLECRAWL_CONFIG": str(self.file)}, clear=True))
        self.enterContext(mock.patch.object(files, "env_file", return_value=self.key_file))
        for module in (wanted_jobs, check_docs, verify_claims):
            self.addCleanup(module.forget_settings)
        self.addCleanup(settings_file.keep_settings, None)
        self.generate = self.stand_in(draft, "generate", return_value=draft.Outcome())
        self.watcher = self.start()
        settings_file.keep_settings(self.cfg)

    def write(self, path: Path, text: str) -> None:
        """Save a file as an editor does, with a time of its own."""
        self.now += 1
        files.write_text(path, text)
        path.chmod(0o600)
        self.dated(path, 0)

    def change(self, more: str) -> None:
        """Set this in config.toml, whose paths stay those of the test."""
        said = f'vault = {json.dumps(self.cfg["vault"])}\ntracker_folder = "Job search"\n{more}\n'
        given = "|".join(line.split(" = ")[0] for line in said.splitlines() if line)
        kept = [line for line in self.shipped.splitlines() if not re.match(rf"({given}) = ", line)]
        self.write(self.file, said + "\n".join(kept) + "\n")

    def looks(self, seconds: float = 10) -> None:
        """Look at the board every few seconds, for this long."""
        for _ in range(int(seconds / watch.POLL) + 1):
            self.now += watch.POLL
            self.watcher.look()

    def status_note(self) -> str:
        return (self.root / "Status.md").read_text(encoding="utf-8")

    def told(self, what: str) -> list[str]:
        """The text of each alert with this title."""
        return [c.args[2] for c in self.alert.call_args_list if c.args[1] == names.ALERT + what]

    def test_a_change_is_in_use_without_a_restart(self) -> None:
        self.change("draft_workers = 5\nkeep_binned_days = 7")
        with self.assertLogs("watch", "INFO") as logs:
            self.looks()
        self.assertIn("Your settings changed, and are in use from now on.", "\n".join(logs.output))
        self.assertEqual((self.watcher.cfg["draft_workers"], self.watcher.cfg["keep_binned_days"]), (5, 7))
        self.assertEqual(self.watcher.pool._max_workers, 5)
        with self.assertNoLogs("watch", "INFO"):  # and it is said once
            self.looks()

    def test_a_file_saved_with_nothing_changed_says_nothing(self) -> None:
        self.change("")
        self.looks()
        self.dated(self.file, 0)
        with self.assertNoLogs("watch", "INFO"):
            self.looks()

    def test_settings_read_once_by_a_module_are_read_again(self) -> None:
        before = wanted_jobs.QUERIES
        self.shipped = re.sub(r"(?ms)^search_terms = \[.*?\]\n", "", self.shipped)
        self.change('search_terms = ["lighthouse keeper"]')
        self.looks()
        self.assertNotEqual(wanted_jobs.QUERIES, before)
        self.assertEqual(wanted_jobs.QUERIES, ["lighthouse keeper"])

    def own_places(self) -> Path:
        """Where your own places.toml goes, with the shipped tables back in use at the end."""
        for module in (places, listings, figures):
            self.enterContext(mock.patch.dict(vars(module)))
        for module, name in (
            (pace, "HOSTS"),
            (pay, "_MARKET"),
            (verify_claims, "TOOLS"),
            (verify_claims, "ALSO_WORDS"),
        ):
            self.enterContext(mock.patch.object(module, name, vars(module)[name]))
        mine = Path(self.enterContext(tempfile.TemporaryDirectory()), "data", "places.toml")
        self.enterContext(mock.patch.dict(os.environ, {"ROLECRAWL_HOME": str(mine.parent.parent)}))
        mine.parent.mkdir()
        return mine

    def run_due(self) -> mock.Mock:
        """What starts a run, with one due from now on."""
        self.watcher.runs = True
        self.enterContext(mock.patch.object(self.watcher, "due", return_value="2026-12-26 18:00"))
        started = self.enterContext(mock.patch("rolecrawl.watch.subprocess.Popen"))
        started.return_value.poll.return_value = None
        return started

    def test_a_country_and_a_currency_that_you_add_to_your_own_list_can_be_chosen_without_a_restart(self) -> None:
        mine = self.own_places()
        shipped = (files.SHIPPED / "data/places.toml").read_text(encoding="utf-8")
        ireland = files.read_toml(files.SHIPPED / "data/places.toml")["countries"]["Ireland"]
        kenya = ireland | {"places": ["Kenya", "Nairobi"], "currency": "KES", "short": "Kenya", "code": "KE"}
        kes = "[currencies.KES]\npattern = 'KSh'\nsymbol = \"KSh\"\nusd = 0.0077\n"
        entry = "".join(f"{k} = {files.toml_value(v)}\n" for k, v in kenya.items())
        self.write(mine, f"{shipped}\n{kes}\n[countries.Kenya]\n{entry}")
        self.change('country = "Kenya"\ncurrency = "KES"\nfx_to_usd = { KES = 0.008 }')
        self.watcher.add_paused_until = self.now + 1800
        self.looks()
        self.assertEqual((self.watcher.cfg["country"], self.told(names.SETTINGS_WRONG)), ("Kenya", []))
        self.assertEqual(self.watcher.add_paused_until, 0)
        self.assertEqual(places.country(self.watcher.cfg)["currency"], "KES")
        there, plain = ({"co": "Acme", "title": f"Engineer{place}"} for place in (", Nairobi", ""))
        self.assertEqual(listings.key(there), listings.key(plain))  # its places are known in a title too
        self.assertEqual(figures.figures("KSh 90,000 a year")[0].ends, ((90000, "KES"),))  # and its money in pay

    @staticmethod
    def paid() -> bool:
        """Whether the pay of a lighthouse keeper is looked for, which no page that ships is for."""
        with mock.patch.object(pay, "itjobswatch", return_value=None) as looked:
            pay.market("Lighthouse Keeper")
        return looked.called

    def test_each_list_of_yours_that_a_card_needs_is_used_as_soon_as_you_change_it(self) -> None:
        mine = self.own_places().parent
        cases: tuple[tuple[str, str, str, Callable[[], bool]], ...] = (
            ("hosts", "default_gap = 0.25", "default_gap = 9.5", lambda: pace.gap_of("jobs.example") == 9.5),
            ("tools", "tools = [", 'tools = ["Zephyrine",', lambda: verify_claims.names_a_tool("Zephyrine")),
            ("market-pay", "[[pages]]", '[[pages]]\npage = "zephyrine"\ntitles = ["keeper"]\n[[pages]]', self.paid),
        )
        for name, line, new, said in cases:
            shipped = (files.SHIPPED / "data" / f"{name}.toml").read_text(encoding="utf-8")
            self.assertIn(line, shipped)
            for text, wanted, told in ((shipped.replace(line, new, 1), True, 0), ("x", True, 1), (shipped, False, 0)):
                self.alert.reset_mock()
                self.write(mine / f"{name}.toml", text)
                self.looks()
                with self.subTest(name, wanted=wanted):
                    wrong = self.told(names.SETTINGS_WRONG)
                    self.assertEqual((said(), len(wrong)), (wanted, told))
                    self.assertTrue(all(f"{name}.toml" in why for why in wrong), wrong)

    def test_a_list_saved_while_the_watcher_starts_is_used_from_its_first_look(self) -> None:
        mine = self.own_places().parent / "hosts.toml"
        shipped = (files.SHIPPED / "data/hosts.toml").read_text(encoding="utf-8")
        for text, gap in ((None, 0.25), (shipped.replace("default_gap = 0.25", "default_gap = 9.5"), 9.5)):
            if text:
                self.write(mine, text)  # once pace had read the list, and before main looks at the files
            with (
                self.subTest(gap),
                mock.patch("sys.argv", ["watch"]),
                mock.patch.object(watch, "config", settings_file.read_config),
                mock.patch.object(watch, "setup_logging"),
                mock.patch.object(watch, "start_work_soon", return_value=7),
                mock.patch.object(watch, "end_work"),
                mock.patch.object(watch, "watch") as looks,
            ):
                watch.main()
                watcher = watch.Watcher(looks.call_args.args[0], read=looks.call_args.args[3])
                self.addCleanup(watcher.pool.shutdown)
                self.addCleanup(watcher.add_pool.shutdown)
                with self.assertLogs("watch", "INFO") as logs:
                    watch.log.info("assertLogs fails when nothing is logged")
                    watcher.new_settings()
                self.assertEqual((pace.gap_of("jobs.example"), len(logs.output)), (gap, 2 if text else 1))
                self.assertFalse(watcher.settings.waiting)

    def test_a_data_folder_that_cannot_be_opened_is_not_called_a_mistake_in_config_toml(self) -> None:
        self.own_places()
        why = (
            f"{ui.short(files.user_dir() / 'data')} cannot be opened: Permission denied. "
            + "Give your account access. " * 9
        )
        self.watcher.tell_settings_wrong(why)
        self.assertEqual(len(told := self.told(names.SETTINGS_WRONG)), 1)
        self.assertTrue(told[0].startswith("Your last change to the data folder cannot be used."), told)

    def test_a_mistake_in_your_own_places_toml_changes_nothing_and_the_run_that_is_due_waits_for_it(self) -> None:
        mine, started = self.own_places(), self.run_due()
        started.side_effect = AssertionError("no run starts that would stop at once")
        shipped = (files.SHIPPED / "data/places.toml").read_text(encoding="utf-8")
        self.change('country = "Ireland"')
        self.watcher.runs = False
        self.looks()
        self.watcher.runs = True
        before = [dict(vars(module)) for module in (places, listings, figures)]
        head, _, ireland = shipped.partition("[countries.Ireland]\n")
        for wrong, says in (
            ("countries = [", "has a mistake on line 1: "),
            (re.sub(r"(?ms)^anywhere = \[.*?\]$", "anywhere = [1]", shipped), "anywhere that is no list of texts"),
            (
                shipped.replace('Europe = ["Europe"', 'Europe = [5, "Europe"', 1),
                "regions.Europe that is no list of texts",
            ),
            (head + "[countries.Ireland]\n" + ireland.replace("eu = true\n", "", 1), "no line for eu in"),
            (head + "[countries.Eire]\n" + ireland, "has no country 'Ireland'"),
        ):
            with self.subTest(says):
                self.alert.reset_mock()
                self.write(mine, wrong)
                self.change('country = "Ireland"\ndraft_workers = 5')
                self.looks()
                self.assertEqual([dict(vars(module)) for module in (places, listings, figures)], before)
                self.assertNotEqual(self.watcher.cfg["draft_workers"], 5)
                (said,) = self.told(names.SETTINGS_WRONG)
                self.assertTrue(said.startswith("Your last change to places.toml cannot be used."), said)
                self.assertIn("**Needs you:** 1 thing.", self.status_note())
                self.assertRegex(status.as_said(self.status_note()), rf"places\.toml .*{re.escape(says)}")
                self.write(mine, shipped)
                self.change('country = "Ireland"')
                with mock.patch.object(self.watcher, "daily_run"):
                    self.looks()
                self.assertNotIn("**Settings:**", self.status_note())
        started.side_effect = None
        self.looks()
        started.assert_called_once()

    def test_a_mistake_is_told_at_once_and_the_run_that_is_due_waits_for_it_while_a_draft_is_going(self) -> None:
        going = threading.Event()
        self.addCleanup(going.set)
        self.generate.side_effect = lambda *_args, **_known: draft.Outcome() if going.wait(9) else None
        self.role("To draft")
        self.looks()
        for broken in ("draft_workers = 'Kelp'", 'country = "Atlantis"'):
            with self.subTest(broken):
                self.alert.reset_mock()
                self.watcher.run = None
                self.change(broken)
                self.watcher.look()  # still being saved, perhaps
                started = self.run_due()
                self.looks()
                self.assertEqual((started.call_count, len(self.told(names.SETTINGS_WRONG))), (0, 1))
                self.change("")
                self.looks()
                started.assert_called_once()
                self.assertTrue(self.watcher.drafting)
                self.watcher.runs = False

    def test_a_file_that_can_be_read_again_is_used_though_its_time_and_size_are_as_they_were(self) -> None:
        started = self.run_due()
        going = threading.Event()
        self.addCleanup(going.set)
        self.generate.side_effect = lambda *_args, **_known: draft.Outcome() if going.wait(9) else None
        for drafts, workers in ((False, 5), (True, 6)):
            with self.subTest(drafts=drafts):
                if drafts:
                    self.role("To draft")
                    self.looks()
                self.watcher.run = None
                started.reset_mock()
                self.change(f"draft_workers = {workers}")
                with mock.patch.object(places, "read", side_effect=PermissionError("your account cannot open it")):
                    with self.assertLogs("watch", "WARNING") as logs:
                        self.looks(130)
                    self.assertEqual([c for c in started.call_args_list if "run" in c.args[0]], [])
                self.assertEqual(len([line for line in logs.output if "cannot open it" in line]), 1)
                self.looks(watch.JUDGE_AGAIN)
                started.assert_called_once()
                self.assertEqual(self.watcher.cfg["draft_workers"] == workers, not drafts)
        going.set()
        self.watcher.pool.shutdown(wait=True)
        self.looks()
        self.assertEqual(self.watcher.cfg["draft_workers"], 6)

    def test_a_setting_of_a_wrong_type_stops_no_look_at_the_board(self) -> None:
        for broken in ("work_setup = 5", 'work_setup = [["remote"]]', 'work_setup = ["hybrid"]\ncommutable = 5'):
            with self.subTest(broken):
                self.alert.reset_mock()
                self.change(broken)
                self.looks()
                self.assertEqual(len(self.told(names.SETTINGS_WRONG)), 1)
                self.change("")
                self.looks()

    def test_a_part_that_a_newer_places_toml_brings_stops_no_change(self) -> None:
        newer = places.tables(places.read()) | {"A_NEW_PART": ["Kelp"]}
        self.own_places()
        self.change("draft_workers = 5")
        with mock.patch.object(places, "tables", return_value=newer):
            self.looks()
        self.assertEqual(self.watcher.cfg["draft_workers"], 5)

    def test_a_file_that_is_half_saved_is_left_until_it_is_still(self) -> None:
        self.write(self.file, "salary_flo")
        self.now += 1
        self.watcher.look()
        self.change("draft_workers = 2")
        self.looks()
        self.assertEqual(self.watcher.cfg["draft_workers"], 2)
        self.assertEqual(self.told(names.SETTINGS_WRONG), [])

    def test_a_mistake_keeps_the_settings_from_before_and_is_told_once(self) -> None:
        self.change("draft_workers = 2")
        self.looks()
        for broken in ("draft_workers = 'Brightwell'", "draft_workers = 'Kelp'"):
            self.change(broken)
            with self.assertLogs("watch", "WARNING") as logs:
                self.looks(60)
            self.assertEqual(len(logs.output), 1)
        self.assertEqual(self.watcher.cfg["draft_workers"], 2)
        self.assertEqual(settings_file.config()["draft_workers"], 2)  # what a draft reads for itself
        (said,) = self.told(names.SETTINGS_WRONG)
        self.assertEqual(
            said,
            "Your last change to config.toml has a mistake, in: draft_workers. No run starts until it is right. "
            f"{files.program()} init says what is wrong.",
        )
        self.assertIn("- **Settings:** Your last change is not in use", self.status_note())
        self.assertIn("The runs stop until it is put right.", self.status_note())
        self.assertNotIn("Brightwell", self.status_note())
        self.change("draft_workers = 4")
        self.looks()
        self.assertEqual(self.watcher.cfg["draft_workers"], 4)
        self.assertNotIn("**Settings:**", self.status_note())

    def test_settings_that_name_another_vault_are_used_though_the_old_one_is_away(self) -> None:
        old, other = self.cfg["vault"], self.enterContext(tempfile.TemporaryDirectory())
        (Path(other) / "Job search" / "Roles").mkdir(parents=True)
        with mock.patch.dict(self.cfg, {"vault": other}):
            self.change("")
        real = roles.board_can_be_written

        def answer(cfg: dict[str, Any]) -> bool:
            if cfg["vault"] == old:
                raise roles.VaultAwayError("it is away", "it is away", "Check it")
            return real(cfg)

        with mock.patch.object(roles, "board_can_be_written", side_effect=answer):
            for _ in range(5):
                self.now += watch.POLL
                with contextlib.suppress(roles.VaultAwayError):
                    self.watcher.look()
        self.assertEqual(self.watcher.cfg["vault"], other)

    def test_a_config_that_goes_away_keeps_the_settings_from_before(self) -> None:
        self.file.unlink()
        self.looks()
        self.assertEqual(self.watcher.cfg, self.cfg)
        self.assertEqual(len(self.told(names.SETTINGS_WRONG)), 1)

    def test_a_change_waits_for_the_draft_in_progress_and_no_other_starts_until_it_is_in_use(self) -> None:
        self.role(names.TO_DRAFT, "Acme", documents=False)
        go, workers = threading.Event(), []

        def generate(cfg: dict[str, Any], *_args: Any, **_more: Any) -> draft.Outcome:
            workers.append(cfg.get("draft_workers"))
            wait_for(go)
            return draft.Outcome()

        self.addCleanup(go.set)
        self.generate.side_effect = generate
        self.looks(4)
        self.assertEqual(set(self.watcher.drafting), {"Acme"})
        self.change("draft_workers = 2")
        self.role(names.TO_DRAFT, "Bolt", documents=False)
        with self.assertLogs("watch", "INFO") as logs:
            self.looks(60)
        self.assertEqual(sum("They are used once the work in progress ends" in line for line in logs.output), 1)
        self.assertEqual(set(self.watcher.drafting), {"Acme"})
        self.assertNotEqual(self.watcher.cfg.get("draft_workers"), 2)
        go.set()
        wait(self.watcher.drafting.values(), timeout=PATIENCE)
        self.looks()
        self.watcher.pool.shutdown(wait=True)
        self.assertEqual(workers[1:], [2])

    def test_a_draft_ends_with_the_settings_it_began_with_except_the_limits(self) -> None:
        self.role(names.TO_DRAFT, "Acme", documents=False)
        go, read = threading.Event(), []

        def generate(*_args: Any, **_more: Any) -> draft.Outcome:
            for _ in range(3):
                wait_for(go)
                go.clear()
                cfg = settings_file.config()
                read.append((cfg["draft_model"], cfg["max_calls_per_day"], cfg["monthly_budget"]))
                done.set()
            return draft.Outcome()

        done = threading.Event()
        self.addCleanup(go.set)
        self.generate.side_effect = generate
        self.change('draft_model = "draft-1"\nmax_calls_per_day = 60\nmonthly_budget = 9')
        self.looks()
        for text in (
            'draft_model = "draft-2"\nmax_calls_per_day = 5\nmonthly_budget = 2',
            'draft_model = "draft-3"\nmax_calls_per_day = "a few"',
            'draft_model = "draft-4"\nmax_calls_per_day = 7\nmonthly_budget = 3',
        ):
            self.change(text)
            self.looks()
            go.set()
            wait_for(done)
            done.clear()
        self.assertEqual(read, [("draft-1", 5, 2), ("draft-1", 60, 9), ("draft-1", 7, 3)])
        wait(self.watcher.drafting.values(), timeout=PATIENCE)
        self.looks()
        self.assertEqual(settings_file.config()["draft_model"], "draft-4")

    def test_a_change_holds_for_the_cards_that_wait_for_a_draft_worker(self) -> None:
        for name in ("Acme", "Bolt", "Core"):
            self.role(names.TO_DRAFT, name, documents=False)
        go, models = threading.Event(), []

        def generate(cfg: dict[str, Any], *_args: Any, **_more: Any) -> draft.Outcome:
            models.append(cfg["draft_model"])
            wait_for(go)
            return draft.Outcome()

        self.addCleanup(go.set)
        self.generate.side_effect = generate
        self.change('draft_workers = 1\ndraft_model = "draft-1"')
        self.looks()
        self.assertEqual(len(self.watcher.drafting), 1)
        at_to_draft = [self.status(p) for p in self.cfg["roles_dir"].glob("*/Index.md")].count(names.TO_DRAFT)
        self.assertEqual(at_to_draft, 2)
        self.assertFalse(self.watcher.idle())  # so `watch --once` waits for them
        self.change('draft_workers = 1\ndraft_model = "draft-2"')
        self.looks()
        go.set()
        for _ in range(3):
            wait(self.watcher.drafting.values(), timeout=PATIENCE)
            self.looks()
        self.assertEqual(models, ["draft-1", "draft-2", "draft-2"])
        self.assertTrue(self.watcher.idle())

    def test_a_change_made_while_the_watcher_starts_is_seen(self) -> None:
        read = watch.SettingsFiles()
        cfg = settings_file.read_config()
        self.change("keep_binned_days = 7")  # after config.toml was read, and before the first look
        self.watcher = watch.Watcher(cfg, read=read)
        self.watcher.clock = lambda: self.now
        self.addCleanup(self.watcher.pool.shutdown)
        self.addCleanup(self.watcher.add_pool.shutdown)
        self.looks()
        self.assertEqual(self.watcher.cfg["keep_binned_days"], 7)

    def test_a_key_put_in_the_key_file_is_used_and_one_you_exported_is_not_replaced(self) -> None:
        self.write(self.key_file, "ANTHROPIC_API_KEY=made-up-1\n")
        with self.assertLogs("watch", "INFO") as logs:
            self.looks()
        self.assertEqual(os.environ["ANTHROPIC_API_KEY"], "made-up-1")
        self.assertEqual(ai_program.environment()["ANTHROPIC_API_KEY"], "made-up-1")
        self.assertNotIn(
            "ANTHROPIC_API_KEY", ai_claude_code.claude_env(ai_program.environment())
        )  # never given to Claude Code, which would bill it
        self.assertNotIn("made-up-1", "\n".join(logs.output))
        exported = os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = "-".join(("made", "up", "3"))
        self.write(self.key_file, "CLAUDE_CODE_OAUTH_TOKEN=made-up-2\n")
        self.looks()
        self.assertNotIn("ANTHROPIC_API_KEY", os.environ)
        self.assertNotIn("ANTHROPIC_API_KEY", ai_program.environment())
        self.assertEqual(os.environ["CLAUDE_CODE_OAUTH_TOKEN"], exported)

    def test_a_pause_that_a_new_setting_may_end_ends_at_once_except_the_days_calls(self) -> None:
        for by_day in (False, True):
            with self.subTest(by_day=by_day):
                until = self.now + 3600
                self.watcher.add_paused_until = until
                self.watcher.waits = {kind: watch.Wait(until, by_day, "out of reach") for kind in watch.STEPS}
                self.change(f"draft_workers = {4 + by_day}")
                with mock.patch.object(watch.Watcher, "limit_raised", return_value=False):
                    self.looks()
                self.assertEqual(self.watcher.add_paused_until, 0.0)
                self.assertEqual({w.until for w in self.watcher.waits.values()}, {until if by_day else 0.0})

    def test_another_model_is_used_for_the_cards_that_waited_for_claude(self) -> None:
        def not_in_the_plan(_cfg: dict[str, Any], folder: Path) -> draft.Outcome:
            draft.set_status(folder / "Index.md", names.TO_DRAFT, only_from=names.DRAFTING)  # as draft.generate does
            return draft.Outcome(paused="your plan does not include this model")

        self.role(names.TO_DRAFT, "Acme", documents=False)
        self.generate.side_effect = not_in_the_plan
        self.looks()
        wait(self.watcher.drafting.values(), timeout=PATIENCE)  # the draft ends in a thread of its own, and then pauses
        self.looks()
        self.assertGreater(self.watcher.waits[watch.DRAFTS].until, self.now)
        self.generate.side_effect = None
        self.change('review_model = "review-2"\ndraft_model = "draft-2"\nresearch_model = "research-2"')
        self.looks()
        self.watcher.pool.shutdown(wait=True)
        self.assertEqual(self.generate.call_count, 2)
        used = self.generate.call_args.args[0]
        self.assertEqual(
            (used["review_model"], used["draft_model"], used["research_model"]), ("review-2", "draft-2", "research-2")
        )
        self.assertEqual(settings_file.config()["research_model"], "research-2")  # what research reads for itself

    def test_other_days_or_times_say_that_the_timer_needs_schedule(self) -> None:
        self.change('run_times = ["09:15"]')
        with self.assertLogs("watch", "WARNING") as logs:
            self.looks()
        self.assertIn("schedule", "\n".join(logs.output))
        self.watcher.runs = True  # a watcher that starts the runs itself reads the times each time
        self.stand_in(watch.Watcher, "due", return_value="")  # or a real run starts, once that time has passed today
        self.change('run_times = ["10:15"]')
        with self.assertNoLogs("watch", "WARNING"):
            self.looks()
