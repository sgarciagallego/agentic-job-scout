"""The demo: its real run in a home of its own, its made-up people and adverts, and what it may touch."""

from __future__ import annotations

import contextlib
import functools
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from datetime import date
from pathlib import Path
from typing import Any, NamedTuple
from unittest import mock

from rolecrawl import (
    ai,
    cli,
    demo,
    draft,
    files,
    gate,
    names,
    pdf_pages,
    places,
    render,
    research,
    review,
    settings,
    systems,
)
from tests.support import FOLDER_VARIABLES, in_the_container, posix_only

SHIPPED = files.SHIPPED / "data" / "demo"
# Runs rolecrawl as its launcher does, with every file it opens and program or connection it starts noted down.
WATCHED = """
import json, os, sys
log, sys.argv = open(sys.argv[1], "w", encoding="utf-8"), ["rolecrawl", *sys.argv[2:]]
KINDS = ("open", "os.", "shutil.", "socket.", "subprocess.", "urllib.", "winreg.")
def note(event, args):
    if event.startswith(KINDS) and not log.closed:
        named = args[:1] if event == "open" else args[:2]
        paths = [os.path.abspath(os.fsdecode(a)) for a in named if isinstance(a, (str, bytes, os.PathLike)) and a]
        changes = event != "open" or any(c in str(args[1]) for c in "wax+") or (args[1] is None and args[2] & 3)
        log.write(json.dumps([event, bool(changes), paths]) + chr(10))
sys.addaudithook(note)
from rolecrawl import cli
try:
    cli.main()
finally:
    log.close()
"""
# Runs the demo, ended as asked, and says what is in the AI's place while it runs and once it has ended.
ENDED = """
import sys
from rolecrawl import demo
how, sys.argv = sys.argv[1], ["rolecrawl demo", "--folder", sys.argv[2]]
drafted = demo.draft_one
def draft_one(cfg):
    from rolecrawl import llm
    print("during:", llm.saved is not None, file=sys.stderr)
    if how != "well":
        raise {"failure": RuntimeError, "Ctrl+C": KeyboardInterrupt}[how]
    drafted(cfg)
demo.draft_one = draft_one
try:
    demo.main()
except (RuntimeError, KeyboardInterrupt):
    pass
from rolecrawl import llm
print("after:", llm.saved, file=sys.stderr)
"""
# A browser that ends well and leaves a PDF whose pages nothing can count.
BROKEN_BROWSER = """#!/bin/sh
for arg; do case $arg in --print-to-pdf=*) echo "%PDF-1.7 and no more" > "${arg#*=}";; esac; done
"""
# What someone who uses rolecrawl has already. None of it can be read as what it should be, so a use of it would show.
YOURS = {
    ".config/rolecrawl/config.toml": "this is = not [TOML",
    ".config/rolecrawl/env": "ANTHROPIC_API_KEY=sk-yours\n",
    ".config/rolecrawl/data/demo/adverts.toml": "your own copy",
    ".config/rolecrawl/templates/master-cv.html": "your own copy",
    ".local/share/rolecrawl/companies.json": "{not JSON",
    ".local/share/rolecrawl/reviews/2026-12-23_reviewed.json": "{not JSON",
    ".local/state/rolecrawl/seen.json": "{not JSON",
    ".local/state/rolecrawl/writing.json": "{not JSON",
    ".cache/rolecrawl/listings/2026-12-23_discards.jsonl": "{not JSON",
    ".claude/plugins/cache/any/file.txt": "yours",
    "Notes/Job search/Roles/Acme, Engineer - UK/Index.md": '---\nstatus: "To draft"\n---\n',
    "Career/Evidence.md": "yours",
}


class Ran(NamedTuple):
    """One run of the demo: what it printed, what it did, and the home it ran in."""

    code: int
    printed: str
    said: str
    did: list[tuple[str, bool, list[str]]]
    home: Path
    folder: Path


def environment(home: Path) -> dict[str, str]:
    """The variables of a process for which `home` is your home folder, with no browser to be found."""
    env = {k: v for k, v in os.environ.items() if k not in FOLDER_VARIABLES and not k.startswith("ROLECRAWL_")}
    return env | {
        "HOME": str(home),
        "USERPROFILE": str(home),
        "APPDATA": str(home / ".config"),
        "LOCALAPPDATA": str(home / ".local"),
        "PYTHONPATH": str(files.ROOT / "src"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONIOENCODING": "utf-8",
        "CHROME_PATH": str(home / "no browser"),
        "COLUMNS": "88",
    }


def run_demo(home: Path, *args: str, **variables: str) -> Ran:
    """`rolecrawl demo` as its own process, in that environment."""
    log = home.parent / f"{home.name}.log"
    done = subprocess.run(
        [sys.executable, "-c", WATCHED, str(log), "demo", *args],
        env=environment(home) | variables,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )
    did = [
        (event, changes, paths)
        for event, changes, paths in map(json.loads, log.read_text(encoding="utf-8").splitlines())
    ]
    return Ran(done.returncode, done.stdout, done.stderr, did, home, home / "rolecrawl-demo")


def contents(folder: Path) -> dict[str, bytes]:
    """Every file under a folder, by its path from there."""
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


@functools.cache
def beside_a_setup() -> tuple[Ran, dict[str, bytes]]:
    """The demo in the home of someone who uses rolecrawl already, and what that home held before. Run once."""
    home = Path(tempfile.mkdtemp()) / "home"
    for name, text in YOURS.items():
        (home / name).parent.mkdir(parents=True, exist_ok=True)
        (home / name).write_text(text, encoding="utf-8")
    before = contents(home)
    return run_demo(home), before


def saved(name: str) -> dict[str, Any]:
    return tomllib.loads(demo.shipped(name))


def every_link(text: str) -> list[str]:
    """The host of every web and email address in a text."""
    return re.findall(r"https?://([^/\s)\"'<>\]]+)", text) + re.findall(r"[\w.+-]+@([\w.-]+\w)", text)


class DemoRun(unittest.TestCase):
    """A stranger's first minute with rolecrawl."""

    def setUp(self) -> None:
        self.ran, self.before = beside_a_setup()
        self.assertEqual(self.ran.code, 0, self.ran.said + self.ran.printed)

    def note(self, pattern: str) -> str:
        (path,) = self.ran.folder.glob(pattern)
        return path.read_text(encoding="utf-8")

    def test_it_prints_the_five_steps_and_what_each_advert_came_to(self) -> None:
        adverts = saved("adverts.toml")["advert"]
        left_out = [a for a in adverts if "left_out" in a]
        rated = [a for a in adverts if "verdict" in a]
        printed = " ".join(self.ran.printed.split())
        for step in (
            f"1. Read {len(adverts)} adverts from 5 job boards",
            f"2. Filter {len(left_out)} break a rule",
            f"3. Rate {len(rated)} rated",
            f"4. Track {len(rated) - 1} on the board",
            "5. Draft Robin picks Fennelbridge",
        ):
            self.assertIn(step, printed)
        for a in left_out:
            self.assertIn(f"{a['co']}: {a['left_out']['why']}", printed)
        for a in rated:
            self.assertIn(f"{a['verdict']['skills_fit']} {a['co']}: {a['title']}", printed)
            self.assertIn(a["verdict"]["reason"], printed)
        self.assertEqual(self.ran.said, "")

    def test_it_says_what_is_saved_what_it_never_does_and_what_to_do_next(self) -> None:
        printed = " ".join(self.ran.printed.split())
        for said in (
            "Robin is made up",
            "no AI is asked: what one would answer was saved beforehand",
            "rolecrawl never applies for you",
            "Your ratings will depend on what you have done, and on the AI you choose",
            "rolecrawl init",
            f"To remove the demo, delete ~{os.sep}rolecrawl-demo.",
        ):
            self.assertIn(said, printed)

    def test_no_line_is_wider_than_the_terminal_but_a_path(self) -> None:
        lines = self.ran.printed.splitlines()
        wide = [x for x in lines if len(x) > 88 and "rolecrawl-demo" not in x and str(self.ran.home) not in x]
        self.assertEqual(wide, [])

    def test_the_board_holds_every_role_with_the_drafted_one_ready_to_apply(self) -> None:
        statuses = [
            re.findall(r'^status: "(.+)"$', p.read_text(encoding="utf-8"), re.M)[0]
            for p in sorted(self.ran.folder.glob("Roles/*/Index.md"))
        ]
        self.assertEqual(statuses, [names.SHORTLISTED, names.READY_TO_APPLY, names.SHORTLISTED, names.SHORTLISTED])
        self.assertIn('file.inFolder(\\"Roles\\")', self.note("Tracker.base"))
        self.assertIn("job-tracker", self.note(".obsidian/appearance.json"))

    def test_the_cv_and_the_letter_pass_every_check_a_real_draft_has_to(self) -> None:
        self.assertIn("Every check passed", self.note("Roles/Fennelbridge*/Application.md"))
        pages = sorted(p.name for p in self.ran.folder.glob("Roles/Fennelbridge*/*.html"))
        self.assertEqual(
            pages, ["Robin Example - Cover letter (Fennelbridge).html", "Robin Example - Fennelbridge.html"]
        )
        for page in pages:
            self.assertIn(page, " ".join(self.ran.printed.split()))
        self.assertIn("They are web pages for now: CHROME_PATH is", " ".join(self.ran.printed.split()))

    def test_every_link_between_its_notes_leads_to_one(self) -> None:
        notes = {p.relative_to(self.ran.folder).as_posix() for p in self.ran.folder.rglob("*") if p.is_file()}
        for path in sorted(notes):
            if path.endswith(".md"):
                for link in re.findall(r"\[\[([^\]|\\]+)", (self.ran.folder / path).read_text(encoding="utf-8")):
                    with self.subTest(path, link=link):
                        self.assertTrue({link, f"{link}.md"} & notes)

    def test_the_tutorial_shows_what_it_prints_and_what_its_notes_say(self) -> None:
        page = (files.ROOT / "docs" / "tutorial.md").read_text(encoding="utf-8")
        printed = self.ran.printed.splitlines()
        shown = page.partition("They start like this:\n\n```\n")[2].partition("```\n")[0]
        self.assertGreater(shown.count("\n"), 5)
        for line in shown.splitlines():
            if line.strip() != "...":
                self.assertIn(line, printed)
        for pattern, says in {
            "Roles/Fennelbridge*/Index.md": (
                "## At a glance",
                "## Why it fits",
                "## Where you fall short",
                "**Nice to have, and you lack:** work in health or social care",
                "|Application]]",
                "|Preparation]]",
            ),
            "Roles/Fennelbridge*/Application.md": ("## Documents",),
            "Roles/Fennelbridge*/Preparation.md": ("## What they want most", "64%"),
            "Runs/*.md": ("## Kept out by your rules", "is under your `salary_floor`", "## Turned down by the AI"),
            "About Robin/Evidence.md": ("64%",),
        }.items():
            for text in says:
                self.assertIn(text, self.note(pattern))
        for name in (
            names.SHORTLISTED,
            names.READY_TO_APPLY,
            names.TO_DRAFT,
            "At a glance",
            "Why it fits",
            "Where you fall short",
            "Kept out by your rules",
            "Turned down by the AI",
        ):
            self.assertIn(f"**{name}**", page)

    def test_nothing_it_leaves_waits_for_a_date_or_a_later_run(self) -> None:
        for path, content in contents(self.ran.folder).items():
            self.assertNotIn(b"{{", content, path)
        self.assertFalse((self.ran.folder / demo.HIDDEN).exists())
        self.assertFalse((self.ran.folder / "Status.md").exists())  # it says when the next run is due

    def test_it_opens_nothing_of_yours(self) -> None:
        opened = {p for _, _, paths in self.ran.did for p in paths if Path(p).is_relative_to(self.ran.home)}
        # As it starts, rolecrawl looks for Node where nvm puts it: the names in that folder, and no file.
        opened.discard(str(self.ran.home / ".nvm" / "versions" / "node"))
        self.assertEqual([p for p in sorted(opened) if not Path(p).is_relative_to(self.ran.folder)], [])

    def test_it_changes_nothing_outside_its_folder(self) -> None:
        now = contents(self.ran.home)
        self.assertEqual({k: v for k, v in now.items() if not k.startswith("rolecrawl-demo/")}, self.before)
        changed = [Path(p) for event, changes, paths in self.ran.did if changes and event == "open" for p in paths]
        self.assertTrue(changed)
        self.assertEqual([p for p in changed if not p.is_relative_to(self.ran.folder)], [])

    def test_it_reaches_no_network_and_starts_no_program(self) -> None:
        self.assertEqual([x for x in self.ran.did if x[0].startswith(("socket.", "urllib.", "subprocess."))], [])


class DemoFolder(unittest.TestCase):
    """The one folder it writes to."""

    def setUp(self) -> None:
        self.home = Path(tempfile.mkdtemp()) / "home"
        self.home.mkdir()
        self.addCleanup(shutil.rmtree, self.home.parent)

    def test_a_folder_that_is_there_already_is_left_as_it_is(self) -> None:
        (self.home / "rolecrawl-demo").mkdir()
        (self.home / "rolecrawl-demo" / "yours.md").write_text("yours", encoding="utf-8")
        ran = run_demo(self.home)
        self.assertEqual(ran.code, 1)
        self.assertIn(
            f"~{os.sep}rolecrawl-demo is there already. Choose another folder with --folder. If it is an earlier demo, "
            "you can delete it.",
            ran.said,
        )
        self.assertEqual(contents(self.home), {"rolecrawl-demo/yours.md": b"yours"})

    def test_one_with_the_demo_s_own_note_is_said_to_be_an_earlier_demo(self) -> None:
        self.assertEqual(run_demo(self.home).code, 0)
        note = self.home / "rolecrawl-demo" / demo.START
        note.write_text(note.read_text(encoding="utf-8") + "\nA line of mine.\n", encoding="utf-8")
        before = contents(self.home)
        ran = run_demo(self.home)
        self.assertEqual(ran.code, 1)
        self.assertIn(
            "is there already, from an earlier demo. Delete it, or choose another with --folder.",
            " ".join(ran.said.split()),
        )
        self.assertEqual(contents(self.home), before)
        note.write_text("Start here: my own list\n", encoding="utf-8")
        self.assertFalse(demo.earlier_demo(note.parent))

    @unittest.skipIf(sys.platform == "win32", "Windows takes any ~name for a folder beside your own")
    def test_the_home_of_someone_who_is_not_there_is_no_crash(self) -> None:
        ran = run_demo(self.home, "--folder", "~nobody-of-that-name/demo")
        self.assertEqual(ran.code, 1)
        self.assertIn("~nobody-of-that-name/demo cannot be made", ran.said)
        self.assertNotIn("Something went wrong", ran.said)
        self.assertEqual(contents(self.home), {})

    def test_a_folder_inside_rolecrawls_own_is_refused(self) -> None:
        for folder in (files.ROOT / "a new demo", files.SHIPPED, files.ROOT / "docs"):
            with self.subTest(folder):
                was_there = folder.exists()
                ran = run_demo(self.home, "--folder", str(folder))
                self.assertEqual(ran.code, 1)
                self.assertIn("is inside rolecrawl's own folder", " ".join(ran.said.split()))
                self.assertEqual(folder.exists(), was_there)

    def test_folder_names_another_one_in_a_folder_yet_to_be_made(self) -> None:
        ran = run_demo(self.home, "-F", str(self.home / "new" / "Try it"))
        self.assertEqual(ran.code, 0, ran.said)
        self.assertEqual([p.name for p in self.home.iterdir()], ["new"])
        self.assertTrue((self.home / "new" / "Try it" / "Tracker.base").is_file())
        self.assertIn(f"delete ~{os.sep}new{os.sep}Try it.", ran.printed)

    def test_a_folder_that_cannot_be_made_is_said_with_what_to_do(self) -> None:
        (self.home / "file").write_text("", encoding="utf-8")
        ran = run_demo(self.home, "--folder", str(self.home / "file" / "demo"))
        self.assertEqual(ran.code, 1)
        self.assertIn("cannot be made", ran.said)
        self.assertIn("Choose another folder with --folder.", ran.said)

    @posix_only("the container is Linux, and its paths are")
    def test_in_the_container_it_goes_in_a_folder_of_the_server_and_nowhere_else(self) -> None:
        with in_the_container("/documents"), mock.patch.object(sys, "argv", ["rolecrawl demo"]):
            self.assertEqual(demo.options().folder, "/documents/rolecrawl-demo")
            for folder in (str(self.home / "demo"), "/tmp/demo", "/opt/demo"):  # noqa: S108 - it is refused
                with self.subTest(folder), self.assertRaises(SystemExit) as stop:
                    demo.new_folder(folder)
                self.assertIn("would be lost with the container. Give a folder in /documents", str(stop.exception))
                self.assertFalse(Path(folder).exists())

    def last_words(self) -> str:
        """What the demo ends with in the container, which keep_apart hides from what comes after it."""
        steps = ("introduce", "set_up", "answered", "run_it", "report", "draft_one", "tidy")
        here: Any = systems.in_image  # the stand-in of in_the_container
        with (
            mock.patch.multiple(demo, **dict.fromkeys(steps, mock.DEFAULT)),
            mock.patch.object(demo, "options", return_value=mock.Mock(folder=str(self.home / "demo"))),
            mock.patch.object(demo, "keep_apart", side_effect=lambda _: here.configure_mock(return_value=False)),
            contextlib.redirect_stdout(io.StringIO()) as said,
        ):
            demo.main()
        shutil.rmtree(self.home / "demo")
        return " ".join(said.getvalue().split())

    @posix_only("the container is Linux, and its paths are")
    def test_in_the_container_it_ends_with_where_its_files_are_on_the_server(self) -> None:
        top = f"/{self.home.parts[1]}"
        shared = mock.patch.object(files, "shared_with_server", return_value=True)
        with in_the_container(), shared, mock.patch.dict(files.ON_SERVER, {top: "the data folder"}):
            self.assertIn(f"On the server, {top} is the data folder.", self.last_words())
        with in_the_container():  # started with docker run, and no folder given to it
            with mock.patch.object(sys, "argv", ["rolecrawl demo"]):
                self.assertEqual(demo.options().folder, demo.FOLDER)
            self.assertIn("These files go with this container, as it has no folder of yours.", self.last_words())

    def test_it_never_runs_once_your_own_folders_were_looked_up(self) -> None:
        with mock.patch.dict(os.environ), mock.patch.dict(sys.modules):
            sys.modules.pop("rolecrawl.common", None)  # as in a process that loaded scratch.py alone
            with self.assertRaises(RuntimeError):
                demo.keep_apart(self.home / "rolecrawl-demo")


class DemoAlone(unittest.TestCase):
    """It needs no setup, and is not held up by one that waits for init."""

    def test_no_key_is_loaded_and_nothing_pending_is_asked_for_it(self) -> None:
        with (
            mock.patch.dict(os.environ),
            mock.patch.object(sys, "argv", ["rolecrawl"]),
            mock.patch.object(cli, "load_env") as key,
            mock.patch.object(cli, "make_ready") as pending,
            mock.patch.object(demo, "main") as main,
        ):
            cli.main(["demo"])
        main.assert_called_once_with()
        key.assert_not_called()
        pending.assert_not_called()

    def test_every_other_command_is_made_ready_first(self) -> None:
        self.assertEqual(cli.ALONE, ("demo",))


class SavedAnswers(unittest.TestCase):
    """What the demo has in an AI's place, held to what the pipeline asks an AI for."""

    def setUp(self) -> None:
        self.adverts = saved("adverts.toml")["advert"]
        self.cfg = settings.load(tomllib.loads(demo.robins_settings(files.ROOT)))

    def fits(self, answer: Any, schema: dict[str, Any], where: str) -> None:
        """That an answer has every field the schema requires, no other, and only values it allows."""
        if schema.get("type") == "object":
            self.assertEqual(sorted(answer), sorted(schema["properties"]), where)
            for name, part in schema["properties"].items():
                self.fits(answer[name], part, f"{where}, {name}")
        elif schema.get("type") == "array":
            for one in answer:
                self.fits(one, schema["items"], where)
        else:
            kinds: dict[str, type] = {"string": str, "boolean": bool}
            self.assertIsInstance(answer, kinds[schema["type"]], where)
            self.assertIn(answer, schema.get("enum", [answer]), where)

    def test_each_advert_is_left_out_or_rated_and_each_kept_one_is_researched(self) -> None:
        for a in self.adverts:
            kept = a.get("verdict", {}).get("decision") == "include"
            with self.subTest(a["co"]):
                self.assertNotEqual("left_out" in a, "verdict" in a)
                self.assertEqual("research" in a, kept)

    def test_each_rating_and_its_research_has_the_shape_an_ai_is_asked_for(self) -> None:
        for a in self.adverts:
            if "verdict" in a:
                self.fits(a["verdict"], review.schema(places.country(self.cfg)), a["co"])
            if "research" in a:
                self.fits(a["research"], research.LIGHT_SCHEMA, a["co"])

    def test_the_letter_and_its_reading_have_the_shape_an_ai_is_asked_for(self) -> None:
        drafted = saved("letter.toml")
        self.fits(drafted["letter"], draft.LETTER_SCHEMA, "letter")
        self.fits(drafted["coverage"], draft.COVERAGE_SCHEMA, "coverage")

    def test_the_rules_leave_out_the_adverts_it_says_and_for_the_reason_it_gives(self) -> None:
        log: list[dict[str, Any]] = []
        passed, _ = gate.gate([dict(a) for a in self.adverts], self.cfg, set(), set(), log)
        self.assertEqual({x["co"] for x in passed}, {a["co"] for a in self.adverts if "verdict" in a})
        self.assertEqual(
            {x["co"]: x["rule"] for x in log},
            {a["co"]: a["left_out"]["rule"] for a in self.adverts if "left_out" in a},
        )

    def test_its_settings_are_ones_you_could_have(self) -> None:
        self.assertEqual(settings.problems(tomllib.loads(demo.robins_settings(files.ROOT))), [])

    def test_nothing_is_in_the_ais_place_once_it_ends_however_it_ends(self) -> None:
        for how in ("well", "failure", "Ctrl+C"):
            with self.subTest(how), tempfile.TemporaryDirectory() as home:
                ran = subprocess.run(
                    [sys.executable, "-c", ENDED, how, str(Path(home) / "demo")],
                    env=environment(Path(home)),
                    capture_output=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=120,
                    check=False,
                )
                self.assertEqual(ran.stderr.splitlines()[-2:], ["during: True", "after: None"], ran.stderr)

    def test_a_question_it_has_no_answer_for_stops_it(self) -> None:
        answer = demo.saved_answers(self.adverts, saved("letter.toml"))
        with self.assertRaises(StopIteration):
            answer(
                ai.Ask(
                    rules="", prompt="Company: Someone Else\n", model="", schema=review.schema(places.country(self.cfg))
                )
            )


class MadeUp(unittest.TestCase):
    """Nobody real is in it, and it does not get old."""

    def test_every_address_in_it_is_at_example_which_nobody_can_own(self) -> None:
        for path in sorted(SHIPPED.iterdir()):
            for host in every_link(path.read_text(encoding="utf-8")):
                with self.subTest(path.name, host=host):
                    self.assertTrue(host.endswith(".example"))

    def test_the_adverts_and_robins_years_keep_up_with_the_calendar(self) -> None:
        with mock.patch.object(demo, "date", wraps=date) as today:
            today.today.return_value = date(2032, 1, 3)
            adverts = tomllib.loads(demo.shipped("adverts.toml"))["advert"]
            evidence = demo.shipped("Evidence.md")
        self.assertEqual(adverts[0]["date"], "2032-01-01")
        self.assertIn("April 2028 to now", evidence)

    def test_the_letter_and_the_cv_are_on_the_name_robin_example(self) -> None:
        self.assertIn('applicant_name = "Robin Example"', demo.shipped("config.toml"))
        self.assertIn("<h1>Robin Example</h1>", demo.shipped("Master CV.html"))


class PrintedOrNot(unittest.TestCase):
    """PDFs where a browser can print them, and web pages where none can."""

    def cfg(self) -> dict[str, Any]:
        master = Path(tempfile.mkdtemp()) / "Master CV.html"
        self.addCleanup(shutil.rmtree, master.parent)
        master.write_text("<h1>Robin Example</h1>", encoding="utf-8")
        return {"master_cv_path": master}

    def test_a_browser_that_prints_gives_pdfs_and_leaves_no_trial_page(self) -> None:
        def printed(page: Path, _cfg: dict[str, Any]) -> Path:
            page.with_suffix(".pdf").write_bytes(b"%PDF")
            return page.with_suffix(".pdf")

        for pages, why in ((1, ""), (None, "the browser made a PDF whose pages cannot be counted")):
            with (
                self.subTest(pages=pages),
                mock.patch.object(render, "to_pdf", side_effect=printed) as to_pdf,
                mock.patch.object(pdf_pages, "pdf", return_value=(pages, None)),
            ):
                self.assertEqual(demo.why_no_pdf(self.cfg()), why)
                page = to_pdf.call_args.args[0]
                self.assertFalse(page.exists() or page.with_suffix(".pdf").exists())

    @unittest.skipIf(sys.platform == "win32", "the browser that stands in is a shell script")
    def test_a_pdf_nothing_can_count_leaves_web_pages_and_a_demo_that_ends_well(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home, browser = Path(tmp) / "home", Path(tmp) / "browser"
            home.mkdir()
            browser.write_text(BROKEN_BROWSER, encoding="utf-8")
            browser.chmod(0o755)
            ran = run_demo(home, CHROME_PATH=str(browser))
            self.assertEqual(ran.code, 0, ran.said)
            self.assertEqual(list(ran.folder.rglob("*.pdf")), [])
        self.assertIn("They are web pages for now: the browser made a PDF whose", ran.printed)

    def test_one_that_is_missing_or_cannot_print_gives_the_reason(self) -> None:
        with mock.patch.object(render, "to_pdf", side_effect=render.RenderError("no browser found")):
            self.assertEqual(demo.why_no_pdf(self.cfg()), "no browser found")


class HowToInstallIt(unittest.TestCase):
    """The command that keeps rolecrawl, where the demo ran from a copy that does not stay."""

    def command(self, prefix: str, installed_with: str, path: str = "") -> str:
        with (
            mock.patch.object(sys, "prefix", prefix),
            mock.patch.object(files, "installed_with", return_value=installed_with),
            mock.patch.dict(os.environ, {"PATH": path}),
        ):
            return demo.install_command()

    def setUp(self) -> None:
        self.uv = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.uv)
        (self.uv / "CACHEDIR.TAG").write_text("Signature: 8a477f597d28d172789f06886806bc55\n", encoding="utf-8")

    def test_a_copy_in_a_cache_names_the_tool_that_put_it_there(self) -> None:
        self.assertEqual(self.command(str(self.uv / "archive-v0" / "Xy12"), "pip"), "uv tool install rolecrawl")
        self.assertEqual(self.command("/home/a/.local/share/pipx/.cache/1a2b", "pipx"), "pipx install rolecrawl")

    def test_one_that_stays_needs_none(self) -> None:
        for prefix, installed_with in {
            "/home/a/.local/share/uv/tools/rolecrawl": "uv",
            "/home/a/.local/share/pipx/venvs/rolecrawl": "pipx",
            "/home/a/project/.venv": "pip",
            "/home/a/project-v2/.venv": "pip",
            "/usr": "git",
        }.items():
            with self.subTest(prefix):
                self.assertEqual(self.command(prefix, installed_with), "")

    def test_another_copy_on_path_counts_as_installed_and_the_one_running_does_not(self) -> None:
        own, other = self.uv / "archive-v0" / "Xy12", self.uv / "bin"
        for folder in (own / "bin", other):
            folder.mkdir(parents=True)
            program = folder / ("rolecrawl.exe" if sys.platform == "win32" else "rolecrawl")
            program.write_text("", encoding="utf-8")
            program.chmod(0o755)
        self.assertEqual(self.command(str(own), "pip", str(own / "bin")), "uv tool install rolecrawl")
        self.assertEqual(self.command(str(own), "pip", os.pathsep.join((str(own / "bin"), str(other)))), "")


if __name__ == "__main__":
    unittest.main()
