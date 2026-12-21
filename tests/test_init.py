"""Tests for init.py: setup, its questions, and running it again."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

from rolecrawl import common, files, settings

from .support import CFG, EXAMPLE, TEST_CONFIG


class WhereYouWork(unittest.TestCase):
    def test_work_setup_takes_numbers_or_names(self) -> None:
        from rolecrawl.init import work_setup_answer

        self.assertEqual(work_setup_answer("2, 1"), ["remote", "hybrid"])
        self.assertEqual(work_setup_answer("onsite hybrid"), ["hybrid", "on-site"])
        self.assertEqual(work_setup_answer("somewhere"), [])

    def test_hybrid_asks_for_office_days_and_places(self) -> None:
        from rolecrawl import init

        answers = iter(["Leeds", "1 2", "", "3"])  # home, setup, places (Enter keeps Leeds), days
        with mock.patch("builtins.input", lambda _: next(answers)), mock.patch("builtins.print"):
            got = init.where_you_work(False)
        self.assertEqual(
            got, {"home": "Leeds", "work_setup": ["remote", "hybrid"], "commutable": ["Leeds"], "office_days_max": 3}
        )

    def test_remote_only_skips_office_questions(self) -> None:
        from rolecrawl import init

        answers = iter(["", "1"])
        with mock.patch("builtins.input", lambda _: next(answers)), mock.patch("builtins.print"):
            self.assertEqual(init.where_you_work(False), {"home": "", "work_setup": ["remote"]})

    def test_office_roles_need_a_place(self) -> None:
        self.assertTrue(
            any("commutable" in p for p in settings.problems(dict(CFG, work_setup=["hybrid"], commutable=[])))
        )
        self.assertTrue(any("office_days_max" in p for p in settings.problems(dict(CFG, office_days_max=6))))

    def test_review_rule_matches_the_setup(self) -> None:
        from rolecrawl.review import where_they_work

        self.assertEqual(where_they_work(CFG, "United Kingdom"), "remote and open to someone living in United Kingdom")
        cfg = CFG | {"work_setup": ["remote", "hybrid"], "commutable": ["Leeds", "York"], "office_days_max": 2}
        self.assertEqual(
            where_they_work(cfg, "United Kingdom"),
            "remote and open to someone living in United Kingdom or hybrid asking at most 2 office days a week,"
            " with the office in or near Leeds, York",
        )

    def test_rules_from_your_answers(self) -> None:
        from rolecrawl import init

        with mock.patch("builtins.print"):
            watch = init._watchlist("Acme https://acme.com/careers, https://www.example.org/jobs, no link")
        self.assertEqual(
            watch,
            [
                {"name": "Acme", "careers_url": "https://acme.com/careers"},
                {"name": "Example", "careers_url": "https://www.example.org/jobs"},
            ],
        )
        rule = init._claims("Vue.js")[0]
        self.assertTrue(settings.rule_regex(rule).search("I built it in Vue.js"))
        self.assertFalse(settings.rule_regex(rule).search("I built it in Vuex"))

    def test_setup_with_every_default_checks_out(self) -> None:
        from rolecrawl import init

        with mock.patch("builtins.print"):
            cfg = init.new_config(True)
        self.assertEqual(settings.problems(cfg), [])
        self.assertEqual(cfg["work_setup"], ["remote"])
        self.assertEqual(cfg["locale"], "en-GB")


class SetupRerun(unittest.TestCase):
    """Running ./rolecrawl init again lists what's set and keeps it, as npm init and aws configure do."""

    def test_values_read_on_one_line_as_config_toml_would(self) -> None:
        from rolecrawl import init

        self.assertEqual(init.shown(True), "yes")
        self.assertEqual(init.shown(""), "(empty)")
        self.assertEqual(init.shown([]), "(none)")
        self.assertEqual(init.shown(["a", "b"]), "a, b")
        self.assertEqual(init.shown([{"name": "Acme", "url": "u"}]), "name = Acme, url = u")
        self.assertEqual(init.shown(str(Path.home() / "Notes")), "~/Notes")

    def test_rerun_lists_set_values_by_group_and_counts_the_rest(self) -> None:
        from rolecrawl import init

        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.dict(os.environ, {"NO_COLOR": "1"}):
            init.show_settings({"applicant_name": "Alex Example", "salary_floor": 60000}, Path("config.toml"))
        text = out.getvalue()
        self.assertIn("Already set", text)
        self.assertRegex(text, r"About you\n  applicant_name\s+Alex Example")
        self.assertIn("salary_floor", text)
        self.assertNotIn("candidate", text)  # not in the file, so not listed as set
        self.assertIn(f"{len(settings.SETTINGS) - 2} more are still unset, so they use their defaults", text)


class Setup(unittest.TestCase):
    ANSWERS: ClassVar[dict[str, str]] = {
        "name": "Sam Lee",
        "candidate": "a data analyst in Cork",
        "field": "data analysis",
        "country": "Ireland",
        "currency": "",
        "floor": "55000",
        "titles": "data analyst, analytics engineer",
        "strengths": "SQL, dashboards in Looker",
        "career_dir": "~/Jobs",
        "master_cv": "~/Jobs/CV.pdf",
        "documents_dir": "~/Jobs/Applications",
        "notes_dir": "~/Vault",
        "tracker_folder": "Job Scout",
        "days": "Mon, thu",
        "times": "07:30, 13:00",
        "backend": "api",
    }

    def test_build_config_fills_in_the_answers(self) -> None:
        from rolecrawl import init, settings

        example = files.read_toml(EXAMPLE)
        c = init.build_config(example, self.ANSWERS)
        self.assertEqual((c["first_name"], c["salary_floor"], c["country"]), ("Sam", 55000, "Ireland"))
        self.assertEqual(c["evidence_file"], "~/Jobs/Evidence.md")
        self.assertEqual(c["job_titles"], ["data analyst", "analytics engineer"])
        self.assertEqual((c["run_days"], c["run_times"]), (["Mon", "Thu"], ["07:30", "13:00"]))
        self.assertLessEqual(set(c), set(settings.SETTINGS))  # nothing that isn't a setting
        self.assertEqual(settings.problems(c), [])  # every placeholder filled

    def test_your_own_words_go_into_the_config(self) -> None:
        from rolecrawl import init, settings

        example = files.read_toml(EXAMPLE)
        answers = iter(["I make data make sense.", "honesty, teaching", "running, chess", "Irish citizen"])
        with mock.patch("builtins.input", lambda _: next(answers)), mock.patch("builtins.print"):
            own = init.in_your_own_words(False)
        c = init.build_config(example, self.ANSWERS, own)
        self.assertEqual(c["personal_values"], ["honesty", "teaching"])
        self.assertEqual((c["elevator_pitch"], c["right_to_work"]), ("I make data make sense.", "Irish citizen"))
        self.assertEqual(settings.problems(c), [])
        with mock.patch("builtins.print"):
            self.assertEqual(init.in_your_own_words(True, {"right_to_work"}), {"right_to_work": ""})

    def test_example_config_is_generic_and_flags_what_to_fill_in(self) -> None:
        from rolecrawl import settings

        example = files.read_toml(EXAMPLE)
        unfilled = {p.split(":")[0] for p in settings.problems(example)}
        self.assertEqual(unfilled, {"applicant_name", "candidate", "field", "job_titles", "search_terms", "strengths"})
        text = EXAMPLE.read_text()
        for personal in ("react", "frontend", "storyblok", "sergio", "next.js"):
            self.assertNotIn(personal, json.dumps(example).lower())
        for k in settings.SETTINGS:  # every setting is in the template, set or commented out at its default
            self.assertRegex(text, rf"(?m)^(# )?{k} = ")

    def test_units_point_at_this_copy_of_the_repo(self) -> None:
        from rolecrawl import schedule

        unit = "WorkingDirectory=%h/Projects/rolecrawl\nExecStart=/usr/bin/python3 %h/Projects/rolecrawl/run.py"
        out = schedule.render_unit(unit, Path.home() / "code" / "scout", "/opt/venv/bin/python")
        self.assertEqual(out, "WorkingDirectory=%h/code/scout\nExecStart=/opt/venv/bin/python %h/code/scout/run.py")

    def test_units_and_cron_log_to_your_state_folder(self) -> None:
        from rolecrawl import schedule

        unit = "StandardOutput=append:%h/.local/state/rolecrawl/logs/pipeline.log"
        out = schedule.render_unit(unit, common.ROOT, "python3", Path.home() / "state" / "logs")
        self.assertEqual(out, "StandardOutput=append:%h/state/logs/pipeline.log")
        cron = schedule.cron_line({"run_days": "daily", "run_times": ["07:00"]}, "python3")
        self.assertIn(f">> {common.LOGS / 'pipeline.log'} 2>&1", cron[0])
        shipped = (schedule.UNITS / "rolecrawl.service").read_text()
        self.assertIn(schedule.DEFAULT_LOGS, shipped)
        self.assertNotIn("runs/", shipped)

    def test_units_from_the_previous_layout_are_not_taken_for_edits(self) -> None:
        from rolecrawl import schedule

        name = "agentic-job-scout.service"
        old = schedule.render_unit(schedule.PREVIOUS[name][0], common.ROOT, sys.executable, schedule.OLD_LOGS)
        self.assertIn(old, schedule.generated(name, schedule.OLD_LOGS))

    def test_units_from_before_the_rename_still_point_at_this_copy(self) -> None:
        from rolecrawl import schedule

        unit = "PYTHONPATH=%h/Projects/agentic-job-scout/src\nWorkingDirectory=%h/Projects/agentic-job-scout"
        out = schedule.render_unit(
            unit, Path.home() / "code" / "rc", "python3", code=Path.home() / "code" / "rc" / "src"
        )
        self.assertEqual(out, "PYTHONPATH=%h/code/rc/src\nWorkingDirectory=%h/code/rc")

    def test_old_units_are_retired_and_an_edited_one_kept(self) -> None:
        import contextlib
        import io

        from rolecrawl import schedule

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(schedule, "USER_UNITS", Path(tmp)):
            units = Path(tmp)
            generated = schedule.render_unit(schedule.OLD_FAILED, common.ROOT, sys.executable, schedule.OLD_LOGS)
            (units / "agentic-job-scout-failed.service").write_text(generated)
            (units / "agentic-job-scout.service").write_text("[Service]\nExecStart=/my/own/thing\n")
            (units / "agentic-job-scout.timer").write_text("[Timer]\n")
            with mock.patch.object(schedule, "systemctl") as systemctl, contextlib.redirect_stdout(io.StringIO()):
                schedule.retire()
            left = sorted(p.name for p in units.iterdir())
            self.assertEqual(len(left), 1)  # only the backup of the edited service
            self.assertTrue(left[0].startswith("agentic-job-scout.service.") and left[0].endswith(".bak"))
            systemctl.assert_any_call("disable", "--now", "agentic-job-scout.timer")
            self.assertEqual(schedule.retired(), [])

    def test_an_old_unit_written_for_the_clone_before_its_rename_is_not_an_edit(self) -> None:
        from rolecrawl import schedule

        name = "agentic-job-scout.service"
        old_clone = schedule.render_unit(
            schedule.OLD_SERVICE, schedule.OLD_CLONE, sys.executable, schedule.OLD_LOGS, schedule.OLD_CLONE / "src"
        )
        self.assertIn("Projects/agentic-job-scout/src", old_clone)
        self.assertIn(old_clone, schedule.generated(name, schedule.OLD_LOGS))

    def test_systemctl_keeps_its_own_messages_out_and_warns_on_failure(self) -> None:
        from types import SimpleNamespace

        from rolecrawl import schedule

        for code, quiet, shown in [(0, False, ""), (1, False, "not loaded"), (1, True, "")]:
            done = SimpleNamespace(returncode=code, stdout="Created symlink ...", stderr="Unit x not loaded.")
            out = io.StringIO()
            with (
                self.subTest(code=code, quiet=quiet),
                mock.patch("rolecrawl.schedule.subprocess.run", return_value=done) as run,
                contextlib.redirect_stdout(out),
                contextlib.redirect_stderr(out),
            ):
                self.assertEqual(schedule.systemctl("reset-failed", "x", quiet=quiet), code == 0)
            self.assertTrue(run.call_args.kwargs["capture_output"])
            self.assertNotIn("Created symlink", out.getvalue())
            if shown:
                self.assertIn(shown, out.getvalue())
            else:
                self.assertNotIn("not loaded", out.getvalue())

    def test_schedule_from_days_and_times(self) -> None:
        from rolecrawl import schedule

        self.assertEqual(schedule.on_calendar({"run_days": "daily", "run_times": ["07:00"]}), ["*-*-* 07:00:00"])
        weekdays = {"run_days": "weekdays", "run_times": ["07:00", "13:30"]}
        self.assertEqual(
            schedule.on_calendar(weekdays), ["Mon,Tue,Wed,Thu,Fri *-*-* 07:00:00", "Mon,Tue,Wed,Thu,Fri *-*-* 13:30:00"]
        )
        cron = schedule.cron_line({"run_days": ["Mon", "Sun"], "run_times": ["06:05"]}, "python3")
        self.assertTrue(cron[0].startswith("5 6 * * 1,0 cd "))

    def test_next_run_is_said_in_words_not_as_systemctls_table(self) -> None:
        from types import SimpleNamespace

        from rolecrawl import schedule

        for raw, said in [
            ("Sun 2026-12-20 07:03:34 GMT", "Sunday 20 December at 07:03"),
            ("Mon 2026-06-01 13:30:00 BST", "Monday 1 June at 13:30"),
            ("n/a", "n/a"),  # systemd's own words when it can't say
            ("", ""),
        ]:
            with (
                self.subTest(raw),
                mock.patch("rolecrawl.schedule.subprocess.run", return_value=SimpleNamespace(stdout=raw)) as run,
            ):
                self.assertEqual(schedule.next_run(), said)
            self.assertEqual(run.call_args.args[0][:4], ["systemctl", "--user", "show", schedule.TIMER])

    def test_scheduled_runs_use_this_python_and_quote_paths(self) -> None:
        import sys

        from rolecrawl import schedule

        self.assertEqual(schedule.python_for({"claude_backend": "claude-code"}), sys.executable)
        cron = schedule.cron_line({"run_days": "daily", "run_times": ["07:00"]}, "/Apps/My Python/python3")
        self.assertIn("'/Apps/My Python/python3' -m rolecrawl run", cron[0])

    def test_shipped_unit_runs_the_package_from_this_copy(self) -> None:
        from rolecrawl import schedule

        shipped = (schedule.UNITS / "rolecrawl.service").read_text()
        installed = Path("/opt/venv/lib/python3.12/site-packages")
        unit = schedule.render_unit(shipped, common.ROOT, "/opt/venv/bin/python", code=installed)
        self.assertIn("ExecStart=/opt/venv/bin/python -m rolecrawl run", unit)
        self.assertIn(f"Environment=PYTHONPATH={installed}", unit)
        self.assertNotIn("scout run", unit.replace("rolecrawl run", ""))

    def test_one_command_can_start_another_from_any_folder(self) -> None:
        import subprocess

        cmd, env = files.command("--help")
        out = subprocess.run(cmd, env=env, cwd=tempfile.gettempdir(), capture_output=True, text=True, check=True)
        self.assertIn("usage: ./rolecrawl", out.stdout)

    def test_rerunning_setup_keeps_a_master_cv_that_is_missing_for_now(self) -> None:
        from rolecrawl import init

        good = files.read_toml(TEST_CONFIG)
        with mock.patch("builtins.print"):
            raw, changes, _ = init.existing_config(good | {"master_cv": "/not/mounted/CV.html"}, True)
        self.assertEqual(raw["master_cv"], "/not/mounted/CV.html")
        self.assertNotIn("master_cv", changes)

    def test_runs_stop_while_old_one_file_notes_remain(self) -> None:
        from rolecrawl import run

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "Acme, Frontend Engineer.md").write_text(
                '---\ncompany: "Acme"\nrole: "Frontend Engineer"\n---\n'
            )
            with (
                mock.patch.object(run, "config", return_value=CFG | {"roles_dir": Path(tmp)}),
                mock.patch("sys.argv", ["scout run"]),
                mock.patch.object(run, "collect_listings") as collect_listings,
                self.assertRaises(SystemExit) as stop,
            ):
                run.main()
        self.assertIn("./rolecrawl migrate", str(stop.exception))
        collect_listings.assert_not_called()

    def test_only_role_notes_count_as_old_notes(self) -> None:
        from rolecrawl import roles

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "Roles.md").write_text("A folder note, not a role.\n")
            (Path(tmp) / "README.md").write_text("---\ntags:\n  - readme\n---\n")
            (Path(tmp) / "Acme, Engineer.md").write_text('---\ncompany: "Acme"\nrole: "Engineer"\n---\n')
            found = [p.name for p in roles.flat_notes(CFG | {"roles_dir": Path(tmp)})]
        self.assertEqual(found, ["Acme, Engineer.md"])

    def test_a_failed_migration_still_relinks_the_notes_it_moved(self) -> None:
        from rolecrawl import migrate

        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            roles_dir = vault / "J" / "Roles"
            roles_dir.mkdir(parents=True)
            for co in ("Acme", "Bolt"):
                (roles_dir / f"{co}, Engineer.md").write_text(
                    f'---\ncompany: "{co}"\nrole: "Engineer"\nremote: "UK"\n---\n'
                )
            (vault / "Daily.md").write_text("[[Acme, Engineer]]")
            cfg = CFG | {"vault": str(vault), "roles_dir": roles_dir, "roles_folder": "J/Roles", "apps_dir": None}

            real, calls = migrate.research_note, []

            def research_note(name: str, *parts: Any) -> str:
                calls.append(name)
                if len(calls) == 2:  # the second note fails partway
                    raise OSError("disk full")
                return real(name, *parts)

            with (
                mock.patch.object(migrate, "config", return_value=cfg),
                mock.patch.object(migrate, "BACKUPS", vault / "backups"),
                mock.patch.object(migrate, "research_note", side_effect=research_note),
                mock.patch.object(migrate, "saved_listing", return_value=None),  # not the real runs/ folder
                mock.patch.object(migrate, "load_state", return_value={"tracked:Acme, Engineer": {"fp": "x"}}),
                mock.patch.object(migrate, "save_state") as saved,
                mock.patch("sys.argv", ["scout migrate", "--apply"]),
                mock.patch("builtins.print"),
                self.assertRaises(OSError),
            ):
                migrate.main()
            self.assertEqual((vault / "Daily.md").read_text(), "[[J/Roles/Acme, Engineer - UK/Index|Acme, Engineer]]")
            self.assertIn("tracked:Acme, Engineer - UK", saved.call_args.args[1])

    def test_config_backups_on_the_same_day_are_all_kept(self) -> None:
        from rolecrawl import init

        with tempfile.TemporaryDirectory() as tmp, mock.patch("builtins.print"):
            path = Path(tmp) / "config.toml"
            path.write_text("v = 1\n")
            init.backup(path)
            path.write_text("v = 2\n")
            with mock.patch.object(init, "datetime") as clock:
                clock.now.return_value = __import__("datetime").datetime(2099, 1, 1, 9, 0, 1)
                init.backup(path)
            backups = sorted(p.read_text() for p in Path(tmp).glob("config.toml.*.bak"))
        self.assertEqual(backups, ["v = 1\n", "v = 2\n"])

    def test_removed_characters_leave_no_double_spaces(self) -> None:
        from rolecrawl import roles

        name = roles.folder_name("Wansom AI", "Senior Full-Stack Engineer (Next.js / TypeScript)", "Worldwide")
        self.assertEqual(name, "Wansom AI, Senior Full-Stack Engineer (Next.js TypeScript) - Worldwide")

    def test_long_folder_names_never_end_in_a_space_or_dot(self) -> None:
        from rolecrawl import roles

        name = roles.folder_name("Acme", "Engineer" + " x" * 60 + " .tail", "UK")
        self.assertEqual(name, name.rstrip(". "))
        self.assertLessEqual(len(name), 120)

    def test_migration_finds_name_clashes_before_moving_anything(self) -> None:
        from rolecrawl import migrate as module

        with tempfile.TemporaryDirectory() as tmp:
            for stem, role in (("Acme, Engineer", "Engineer"), ("Acme, Engineer UK", "Engineer")):
                (Path(tmp) / f"{stem}.md").write_text(f'---\ncompany: "Acme"\nrole: "{role}"\nremote: "UK"\n---\n')
            moves = module.plan(CFG | {"roles_dir": Path(tmp), "apps_dir": None})
        self.assertEqual([m["name"] for m in moves], ["Acme, Engineer - UK", "Acme, Engineer - UK"])
        self.assertEqual([bool(m["skip"]) for m in moves], [False, True])
        with tempfile.TemporaryDirectory() as tmp:
            note = Path(tmp) / "Daily.md"
            note.write_text("[[Acme, Engineer]] [[Acme, Engineer#Gaps|gaps]] ![[Acme, Engineer#Pay]]")
            module.relink(Path(tmp), CFG | {"roles_folder": "J/Roles"}, {"Acme, Engineer": "Acme - UK"}, apply=True)
            self.assertEqual(
                note.read_text(),
                "[[J/Roles/Acme - UK/Index|Acme, Engineer]] [[J/Roles/Acme - UK/Index#Gaps|gaps]] "
                "![[J/Roles/Acme - UK/Index#Pay|Acme, Engineer]]",
            )

    def test_discovery_due_every_n_days(self) -> None:
        from rolecrawl import run

        with (
            mock.patch.object(run, "load_state", return_value={"date": "2026-12-15"}),
            mock.patch.object(run, "date") as d,
        ):
            d.today.return_value = __import__("datetime").date(2026, 12, 18)
            d.fromisoformat = __import__("datetime").date.fromisoformat
            self.assertTrue(run.discovery_due({"discover_every_days": 3}))
            self.assertFalse(run.discovery_due({"discover_every_days": 4}))
            self.assertFalse(run.discovery_due({"discover_every_days": 0}))


class PlugAndPlay(unittest.TestCase):
    """What a new user gets without being told to go and find it."""

    def test_the_schedule_also_starts_the_board_watcher_and_off_stops_both(self) -> None:
        from rolecrawl import schedule

        with tempfile.TemporaryDirectory() as tmp:
            calls: list[tuple[str, ...]] = []

            def record(*args: str, **_: object) -> bool:
                calls.append(args)
                return True

            with (
                mock.patch.object(schedule, "USER_UNITS", Path(tmp)),
                mock.patch.object(schedule, "LOGS", Path(tmp) / "logs"),
                mock.patch.object(schedule, "systemctl", side_effect=record),
                mock.patch.object(schedule, "retire"),
                mock.patch("builtins.print"),
            ):
                schedule.install(CFG, "/usr/bin/python3")
                unit = (Path(tmp) / "rolecrawl-watch.service").read_text()
                schedule.off()
        self.assertIn("-m rolecrawl watch", unit)
        self.assertIn("Restart=on-failure", unit)
        self.assertIn(("enable", "rolecrawl-watch.service"), calls)
        self.assertIn(("restart", "rolecrawl-watch.service"), calls)
        self.assertIn(("disable", "--now", "rolecrawl-watch.service"), calls)

    def test_the_master_cv_template_splits_where_drafting_expects_and_is_refused_until_filled_in(self) -> None:
        from rolecrawl import draft, files

        template = files.find("templates/master-cv.html")
        text = template.read_text()
        self.assertLess(text.index('class="contact"'), text.index("<h2"))  # the header ends at the first section
        self.assertIn(".letter", text)  # letters borrow these styles
        with self.assertRaises(draft.DraftError) as stop:
            draft.master_parts(CFG | {"master_cv_path": template})
        self.assertIn("still the template", str(stop.exception))

    def test_the_same_role_in_another_country_or_region_is_one_role(self) -> None:
        from rolecrawl.common import key

        base = key({"co": "Acme", "title": "Frontend Engineer"})
        for title in ("Frontend Engineer - Germany", "Frontend Engineer (Remote, APAC)", "Frontend Engineer, Canada"):
            with self.subTest(title):
                self.assertEqual(key({"co": "Acme", "title": title}), base)
        self.assertNotEqual(key({"co": "Acme", "title": "Backend Engineer"}), base)

    def test_the_shipped_compose_file_matches_the_image(self) -> None:
        from rolecrawl import files

        root = files.ROOT
        compose = (root / "deploy" / "compose.yaml").read_text()
        dockerfile = (root / "Dockerfile").read_text()
        for mount in ("/config", "/profile", "/data", "/vault", "/documents"):
            self.assertIn(f":{mount}", compose)
        for arg in ("CLAUDE_CODE", "UID", "GID"):
            self.assertIn(f"ARG {arg}", dockerfile)
            self.assertIn(f"{arg}:", compose)
        env = (root / "deploy" / ".env.example").read_text()
        for name in ("VAULT_DIR", "TZ", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "PUID", "PGID"):
            self.assertIn(name, env)
