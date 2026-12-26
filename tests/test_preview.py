"""Tests for preview.py: your CV and a sample letter are shown as they will look, and nothing of yours is changed."""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import sys
import tempfile
import time
import unittest
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    cli,
    files,
    fonts,
    look,
    names,
    pdf_pages,
    pdf_properties,
    preview,
    read_back,
    render,
    settings,
    settings_file,
    theme,
    ui,
)

from .support import TEST_CONFIG, browser_or_skip, in_the_container, posix_only

HEAD = '<!doctype html>\n<html lang="en">\n<head>\n<title>CV</title>\n{}</head>\n<body>\n<h1>Alex Example</h1>\n'
CONTACT = '<p class="contact"><a href="mailto:alex@example.org">alex@example.org</a></p>\n'
BODY = "<h2>Summary</h2>\n<p>Engineer. The password is [password].</p>\n<h2>Work</h2>\n<p>Some.</p>\n</body>\n</html>\n"
PLAIN, OWN = HEAD.format("") + CONTACT + BODY, HEAD.format("<style>h1 { color: teal }</style>\n") + CONTACT + BODY
PDF = Path(__file__).parent / "pdfs" / "chromium-last-page-nearly-empty.pdf"


class PreviewCase(unittest.TestCase):
    """A home with a config.toml and a master CV, and a print that is stood in for."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.profile, self.saved = self.home / "Profile", self.home / "cache" / "preview"
        (self.profile / "fonts").mkdir(parents=True)
        self.config, self.master = self.home / "config.toml", self.profile / "Master CV.html"
        self.master.write_text(PLAIN, encoding="utf-8")
        self.printed: list[tuple[str, str]] = []  # the name of each page that was printed, and its text
        stand_ins: tuple[tuple[Any, str, Any], ...] = (
            (settings_file, "config_path", lambda: self.config),
            (preview, "FOLDER", self.saved),
            (render, "to_pdf", self.fake_print),
            (look, "fit", lambda page, _, cfg: self.fake_print(page, cfg)),
            (read_back, "faults", lambda *_: []),
        )
        for where, name, value in stand_ins:
            patch = mock.patch.object(where, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.settings()

    def settings(self, **given: Any) -> None:
        """config.toml as the tests have it, with these settings of its own."""
        raw = {k: v for k, v in files.read_toml(TEST_CONFIG).items() if k not in settings.LOOK}
        raw |= {"master_cv": str(self.master), "secrets_file": str(self.home / "secrets.toml")} | given
        (self.home / "secrets.toml").write_text('password = "hunter2"\n', encoding="utf-8")
        files.write_text(self.config, settings.to_toml(raw))

    def fake_print(self, page: Path, cfg: dict[str, Any]) -> Path:
        text = page.read_text(encoding="utf-8")
        self.printed.append((page.name, render.safe_page(text, render.fillable(cfg), render.yours(cfg))))
        return Path(shutil.copyfile(PDF, page.with_suffix(".pdf")))

    def run_it(self, *args: str) -> tuple[int, str]:
        """The exit code of `preview` with these options, and what it printed."""
        out = io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["rolecrawl preview", *args]),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(out),
            mock.patch.object(fonts, "printed", return_value=["PublicSans-Regular", "PublicSans-Bold"]),
        ):
            try:
                preview.main()
            except SystemExit as e:
                if isinstance(e.code, str):
                    return 1, f"{out.getvalue()}{e.code}"
                return int(e.code or 0), out.getvalue()
        return 0, out.getvalue()

    def files_of_yours(self) -> dict[Path, bytes]:
        return {p: p.read_bytes() for p in self.home.rglob("*") if p.is_file() and self.saved not in p.parents}


class WhatIsPrinted(PreviewCase):
    def test_your_whole_cv_and_a_letter_below_your_own_name_are_printed(self) -> None:
        code, said = self.run_it()
        self.assertEqual(code, 0, said)
        self.assertEqual([name for name, _ in self.printed], ["Master CV.html", "letter.html"])
        cv, letter = (text for _, text in self.printed)
        self.assertIn("Engineer. The password is", cv)
        self.assertIn("alex@example.org", letter)
        self.assertIn("This is a sample", letter)
        self.assertIn(theme.MARK.format("clear"), cv)
        self.assertIn("Your CV: 2 pages, A4, in Public Sans", said)
        self.assertEqual(sorted(p.name for p in self.saved.iterdir()), ["cv.pdf", "letter.pdf"])

    @posix_only("the container is Linux, and its paths are")
    def test_in_the_container_it_says_where_the_pdfs_are_on_the_server(self) -> None:
        self.assertNotIn("On the server", self.run_it()[1])
        top = f"/{self.home.parts[1]}"
        self.enterContext(mock.patch.object(files, "shared_with_server", return_value=True))
        with in_the_container(), mock.patch.dict(files.ON_SERVER, {top: "the data folder"}):
            self.assertIn(f"On the server, {top} is the data folder.", self.run_it()[1])

    def test_nothing_of_yours_is_changed_and_no_private_value_reaches_the_cache(self) -> None:
        before = self.files_of_yours()
        for args in ((), ("--all",), ("--theme", "classic")):
            self.run_it(*args)
        self.assertEqual(self.files_of_yours(), before)
        self.assertNotIn("hunter2", "".join(text for _, text in self.printed))
        self.assertIn("[password]", self.printed[0][1])

    def test_an_invented_person_stands_in_until_there_is_a_cv_of_yours(self) -> None:
        template = (files.SHIPPED / "templates" / "master-cv.html").read_text(encoding="utf-8")
        for why, change in (
            ("Master CV.html is still the template", lambda: self.master.write_text(template, encoding="utf-8")),
            ("Master CV.html, and there is no such file", self.master.unlink),
            ("master_cv is not set in config.toml", lambda: self.settings(master_cv="")),
            ("There is no config.toml yet", self.config.unlink),
        ):
            with self.subTest(why):
                self.printed.clear()
                change()
                code, said = self.run_it()
                self.assertEqual(code, 0, said)
                self.assertIn(f"{why}, so this is an invented person's CV.", " ".join(said.split()))
                self.assertNotIn("Your CV:", said)
                for _, text in self.printed:
                    self.assertIn("Noor Haddad-Lane", text)
                    self.assertTrue(pdf_properties.follows(text), "what it comes with is marked as accessible")
                    self.assertNotIn("Alex", text)
        self.assertIn("init sets up your own.", said)

    def test_the_invented_persons_cv_has_your_logo_and_your_fonts(self) -> None:
        (self.profile / "logo.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
        (self.profile / "fonts" / "Lora-Regular.woff2").write_bytes(b"wOF2 and the rest")
        self.master.unlink()
        self.settings(logo="logo.svg", heading_font="Lora")
        code, said = self.run_it()
        self.assertEqual(code, 0, said)
        for _, text in self.printed:
            self.assertIn('<img class="logo" src="logo.svg"', text)
            self.assertIn('src: url("fonts/Lora-Regular.woff2")', text)

    def test_what_a_draft_would_stop_for_is_said_and_the_exit_code_is_1(self) -> None:
        self.settings(logo="logo.svg")
        code, said = self.run_it()
        self.assertEqual((code, self.printed), (1, []))
        self.assertIn("Put it there, or take the line out of config.toml.", said)
        self.settings(cv_pages=2)
        side = OWN.replace("<body>", "<body><aside>").replace("<h2>Work", "</aside><h2>Work")
        self.master.write_text(side, encoding="utf-8")
        with mock.patch.object(pdf_pages, "page_count", side_effect=lambda pdf: 2 if "alone" in pdf.stem else 3):
            code, said = self.run_it()
        self.assertEqual(code, 1, said)
        self.assertIn("opens a box", said)
        self.assertTrue((self.saved / "cv.pdf").is_file(), "it is still shown")

    def test_what_a_program_would_read_wrong_in_the_letter_alone_is_said_of_the_letter(self) -> None:
        with mock.patch.object(
            read_back, "faults", lambda page, _: ["it reads wrong."] if "This is a sample" in page else []
        ):
            _, said = self.run_it()
        self.assertIn("! Sample letter: it reads wrong.", said)

    def test_a_warning_for_both_is_said_once(self) -> None:
        self.settings(heading_font="Lora")
        self.assertEqual(self.run_it()[1].count("heading_font is Lora, and it was printed in Public Sans"), 1)


class Themes(PreviewCase):
    def test_a_theme_is_tried_without_saving_it(self) -> None:
        code, said = self.run_it("--theme", "banner")
        self.assertEqual(code, 0, said)
        for _, text in self.printed:
            self.assertIn(theme.MARK.format("banner"), text)
        self.assertIn('config.toml:\n  theme = "banner"\n', said)
        self.assertNotIn("theme =", self.config.read_text(encoding="utf-8").replace("# theme =", ""))

    def test_every_theme_is_shown_side_by_side(self) -> None:
        self.settings(accent="#224466")
        code, said = self.run_it("--all")
        self.assertEqual(code, 0, said)
        self.assertEqual(sorted(p.name for p in self.saved.iterdir()), [f"cv-{n}.pdf" for n in sorted(theme.THEMES)])
        for name, (_, text) in zip(theme.THEMES, self.printed, strict=True):
            self.assertIn(theme.MARK.format(name), text)
            self.assertIn("--accent: #224466;", text)

    def test_one_theme_and_all_of_them_cannot_be_asked_for_together(self) -> None:
        code, said = self.run_it("--all", "--theme", "clear")
        self.assertEqual((code, self.printed), (2, []))
        self.assertIn("--all shows every theme, so leave out --theme.", said)

    def test_styles_of_your_own_are_left_out_to_show_a_theme_and_it_says_so(self) -> None:
        self.master.write_text(OWN, encoding="utf-8")
        code, said = self.run_it("--theme", "classic")
        self.assertEqual(code, 0, said)
        self.assertNotIn("color: teal", self.printed[0][1])
        self.assertIn(theme.MARK.format("classic"), self.printed[0][1])
        self.assertIn("Master CV.html has styles of its own, which win over any theme.", said)
        self.printed.clear()
        _, said = self.run_it()
        self.assertIn("color: teal", self.printed[0][1])
        self.assertIn("The look comes from the styles in Master CV.html.", said)

    def test_styles_of_your_own_are_left_out_of_every_theme_too(self) -> None:
        self.master.write_text(OWN, encoding="utf-8")
        _, said = self.run_it("--all")
        self.assertEqual(len(self.printed), len(theme.THEMES), said)
        for name, (_, text) in zip(theme.THEMES, self.printed, strict=True):
            self.assertNotIn("color: teal", text)
            self.assertIn(theme.MARK.format(name), text)
        self.assertIn("Master CV.html has styles of its own, which win over any theme.", said)


class Notes(PreviewCase):
    def test_what_you_may_not_expect_is_said_and_is_no_warning(self) -> None:
        self.settings(accent="#E4572E")
        out = self.run_it()[1]
        self.assertIn("headings are in #D3451B, the same colour made darker", " ".join(out.split()))
        self.assertNotIn(" ! ", out)

    def test_a_photo_is_warned_about_as_a_draft_would_and_once(self) -> None:
        shutil.copyfile(files.SHIPPED / "images" / "icon.svg", self.profile / "me.svg")
        self.settings(photo="me.svg", country="Canada")
        out = " ".join(self.run_it()[1].split())
        self.assertEqual(out.count("! photo is set, and country is Canada. Think twice about one there."), 1, out)

    def test_paper_that_is_not_usual_where_you_live_is_named_for_styles_of_your_own(self) -> None:
        for country, master, named in (("United States", OWN, True), ("United States", PLAIN, False), ("", OWN, False)):
            with self.subTest(country=country, own=master == OWN):
                self.master.write_text(master, encoding="utf-8")
                self.settings(country=country)
                out = " ".join(self.run_it()[1].split())
                self.assertEqual("Your CV is on A4, and paper in United States is US Letter." in out, named, out)

    def test_the_paper_you_set_is_never_called_the_paper_of_your_country(self) -> None:
        self.master.write_text(OWN, encoding="utf-8")
        for country, paper, named in (("United Kingdom", "letter", True), ("United States", "A4", False)):
            with self.subTest(country=country, paper=paper):
                self.settings(country=country, paper=paper)
                code, said = self.run_it()
                self.assertEqual(code, 0, said)
                out = " ".join(said.split())
                self.assertNotIn("paper in ", out)
                self.assertEqual("Your CV is on A4, and your paper setting is US Letter." in out, named, out)

    def test_a_variable_font_of_yours_is_named_and_a_static_one_is_not(self) -> None:
        for weights, named in (((100, 900), True), ((), False)):
            with self.subTest(weights=weights):
                face = mock.Mock(weights=weights)
                lora = theme.Font("body_font", "Lora", "Lora", (face,), yours=True)
                with mock.patch.object(theme.Look, "fonts", (lora, lora)):
                    said = preview.notes(preview.chosen()[0], PDF)
                self.assertEqual([n.startswith("Lora is a variable font") for n in said], [True] * named)


class Watching(PreviewCase):
    def watch(self, *changes: Any) -> tuple[int, str]:
        """What `preview --watch` says when these changes are saved one after the other, and then Ctrl+C is pressed."""
        left: Iterator[Any] = iter(changes)

        def wait(_: float) -> None:
            if (change := next(left, None)) is None:
                raise KeyboardInterrupt
            change()

        with mock.patch.object(time, "sleep", wait):
            return self.run_it("--watch")

    def test_each_change_you_save_is_printed_and_a_mistake_only_waits_for_the_next(self) -> None:
        code, said = self.watch(
            lambda: self.settings(accent="teal"),
            lambda: self.settings(accent="#224466"),
            lambda: self.master.write_text(PLAIN.replace("Engineer", "Head of Engineering"), encoding="utf-8"),
            lambda: (self.profile / "fonts" / "Lora-Regular.woff2").write_bytes(b"wOF2 and the rest"),
        )
        self.assertEqual(code, 0, said)
        self.assertIn("accent: 'teal' should be", said)
        self.assertEqual(said.count("Your CV: "), 4)
        self.assertEqual(said.count("Waiting for you to save a change."), 5)
        self.assertIn("--accent: #224466;", self.printed[2][1])
        self.assertIn("Head of Engineering", self.printed[4][1])

    def test_a_new_logo_or_photo_is_printed_too(self) -> None:
        shutil.copyfile(files.SHIPPED / "images" / "icon.svg", self.profile / "me.svg")
        for name in ("logo", "photo"):
            with self.subTest(name):
                self.printed.clear()
                self.settings(**{name: "me.svg"})
                _, said = self.watch(lambda: (self.profile / "me.svg").write_text("<svg/>\n", encoding="utf-8"))
                self.assertEqual(said.count("Waiting for you to save a change."), 2, said)
                self.assertEqual(len(self.printed), 4, said)
                shutil.copyfile(files.SHIPPED / "images" / "icon.svg", self.profile / "me.svg")

    def test_a_look_at_files_that_are_as_they_were_prints_nothing(self) -> None:
        _, said = self.watch(lambda: None, lambda: None)
        self.assertEqual(len(self.printed), 2, said)


class Opening(PreviewCase):
    def opened(self, *args: str, someone: bool = True, platform: str = "linux", **env: str) -> list[str]:
        """The programs that were started to show the PDFs."""
        started: list[str] = []
        with (
            mock.patch.object(preview, "_start", lambda command: started.append(" ".join(map(str, command)))),
            mock.patch.object(ui, "interactive", return_value=someone),
            mock.patch.object(shutil, "which", return_value="/usr/bin/xdg-open"),
            mock.patch.object(sys, "platform", platform),
            mock.patch.object(os, "startfile", lambda pdf: started.append(f"start {pdf}"), create=True),
            mock.patch.dict(os.environ, {"DISPLAY": "", "WAYLAND_DISPLAY": "", "SSH_CONNECTION": ""} | env),
        ):
            self.run_it(*args)
        return started

    def test_the_pdfs_open_when_someone_is_at_a_screen_and_only_then(self) -> None:
        cv, letter = self.saved / "cv.pdf", self.saved / "letter.pdf"
        self.assertEqual(self.opened(DISPLAY=":0"), [f"xdg-open {cv}", f"xdg-open {letter}"])
        self.assertEqual(self.opened(platform="darwin"), [f"open {cv}", f"open {letter}"])
        self.assertEqual(self.opened(platform="win32"), [f"start {cv}", f"start {letter}"])
        self.assertEqual(self.opened(), [], "no screen, as over SSH or in a container")
        for platform in ("darwin", "win32"):
            self.assertEqual(self.opened(platform=platform, SSH_CONNECTION="a 1 b 22"), [], platform)
        self.assertEqual(self.opened(WAYLAND_DISPLAY="wayland-0"), [f"xdg-open {cv}", f"xdg-open {letter}"])
        self.assertEqual(
            self.opened(WAYLAND_DISPLAY="wayland-0", SSH_CONNECTION="a 1 b 22"), [], "the other computer's"
        )
        passed_on = self.opened(DISPLAY="localhost:10.0", SSH_CONNECTION="a 1 b 22")
        self.assertEqual(passed_on, [f"xdg-open {cv}", f"xdg-open {letter}"], "a screen that SSH passes on is yours")
        self.assertEqual(self.opened("--no-open", DISPLAY=":0"), [])
        self.assertEqual(self.opened(someone=False, DISPLAY=":0"), [], "a script")

    def test_a_computer_with_no_program_for_pdfs_still_has_their_paths(self) -> None:
        with (
            mock.patch.object(ui, "interactive", return_value=True),
            mock.patch.object(sys, "platform", "win32"),
            mock.patch.object(os, "startfile", side_effect=OSError("no application is associated"), create=True),
            mock.patch.dict(os.environ, {"SSH_CONNECTION": ""}),
        ):
            code, said = self.run_it()
        self.assertEqual(code, 0, said)
        self.assertIn("letter.pdf", said)

    def test_a_pdf_that_a_program_holds_is_named(self) -> None:
        with mock.patch.object(files, "replace", side_effect=PermissionError):
            code, said = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn("cv.pdf is open in another program. Close it there, and try again.", said)
        self.assertEqual(list(self.saved.iterdir()), [])


class TheCommand(unittest.TestCase):
    def test_it_starts_whatever_state_the_vault_is_in(self) -> None:
        with (
            mock.patch.object(cli, "make_ready") as ready,
            mock.patch.object(preview, "main") as started,
            mock.patch.object(sys, "argv", ["rolecrawl"]),
            mock.patch.dict(os.environ),
        ):
            cli.run("preview", "preview", "main", [])
        ready.assert_not_called()
        started.assert_called_once_with()

    def test_the_sample_cv_takes_the_look_that_is_set(self) -> None:
        sample = preview.SAMPLE_CV.read_text(encoding="utf-8")
        self.assertEqual(theme.without_styles(sample), sample)
        self.assertNotIn(names.NOT_ON_BOARD, sample)
        self.assertIn(preview.SAMPLE_PERSON["applicant_name"], sample)


class PrintedForReal(unittest.TestCase):
    def test_the_sample_cv_takes_one_page_in_each_theme_on_both_papers(self) -> None:
        browser_or_skip(self)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(preview, "FOLDER", Path(tmp) / "preview"):
            with mock.patch.object(settings_file, "config_path", return_value=Path(tmp) / "config.toml"):
                cfg, why = preview.chosen()
            self.assertTrue(why)
            for paper, name in (("A4", "clear"), ("letter", "classic"), ("letter", "banner")):
                with self.subTest(theme=name, paper=paper):
                    now = cfg | {"theme": name, "paper": paper, "look_set": ("theme", "paper")}
                    with contextlib.redirect_stdout(io.StringIO()) as out:
                        pdfs, good = preview.show(now, why)
                    self.assertTrue(good)
                    font = "Newsreader" if name == "classic" else "Public Sans"
                    wanted = f"1 page, {preview.PAPERS[paper][0]}, in {font}"
                    self.assertEqual([preview.about(pdf) for pdf in pdfs], [wanted, wanted])
                    self.assertNotIn(" ! ", out.getvalue())
