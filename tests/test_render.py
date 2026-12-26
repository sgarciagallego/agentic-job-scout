"""Tests for render.py: the HTML as it prints, and what happens with no browser."""

from __future__ import annotations

import contextlib
import http.server
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import files, pdf_pages, render, systems, typefaces

from .support import FOLDER_VARIABLES, LocalServer, browser_or_skip, on_system, posix_only

# The variables that point the search at a browser, cleared so a developer's own never reaches a test.
BROWSER_VARIABLES = ("CHROME_PATH", "PLAYWRIGHT_BROWSERS_PATH")


class Printing(unittest.TestCase):
    def test_placeholders_are_filled_and_escaped_in_the_printed_copy_only(self) -> None:
        page = '<head></head><p>password: <span class="todo">[password]</span></p>'
        out = render.filled(page, {"password": "a<b"})
        self.assertIn("password: a&lt;b</p>", out)
        self.assertNotIn("todo", out)

    def test_fonts_beside_the_master_cv_are_embedded_and_nothing_else_is(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            assets = Path(tmp) / "Profile"
            (assets / "fonts").mkdir(parents=True)
            (assets / "fonts" / "a.woff2").write_bytes(b"font")
            (assets / "notes.txt").write_text("private", encoding="utf-8")
            (Path(tmp) / "secret.png").write_bytes(b"outside")
            (assets / "scan.png").write_bytes(b"yours, and not in your CV")
            page = (
                '<style>@font-face { src: url("fonts/a.woff2") }</style><img src="../secret.png"><img src="notes.txt">'
            )
            out = render.embed(page + '<img src="scan.png">', assets, page)
        self.assertIn('url("data:font/woff2;base64,Zm9udA==")', out)
        self.assertIn('src="../secret.png"', out)  # outside the folder: left for the policy to refuse
        self.assertIn('src="scan.png"', out)  # your master CV never names it
        self.assertIn('src="notes.txt"', out)  # not a font or an image

    def test_a_font_that_ships_is_found_when_rolecrawl_is_reached_through_a_link(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            link = Path(tmp) / "lib64"
            try:
                link.symlink_to(files.SHIPPED, target_is_directory=True)
            except OSError as e:  # Windows without Developer Mode
                self.skipTest(f"no links here: {e}")
            with mock.patch.object(files, "SHIPPED", link):
                self.assertIsNotNone(render.beside(Path(tmp), typefaces.FONTS + "Newsreader-Regular.woff2"))
                self.assertIsNone(render.beside(Path(tmp), typefaces.FONTS + "../themes/base.css"))

    def test_secrets_come_from_the_private_file_and_none_is_fine(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            secret = Path(tmp) / "secrets.toml"
            secret.write_text('password = "hunter2"\n', encoding="utf-8")
            secret.chmod(0o600)
            self.assertEqual(render.secrets({"secrets_file": str(secret)}), {"password": "hunter2"})
        self.assertEqual(render.secrets({"secrets_file": ""}), {})

    def test_a_font_or_image_is_embedded_however_its_name_is_written(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("Brand Sans.woff2", "logo & mark.png", "100%25.png", "logo.svg", "Café.png"):
                (Path(tmp) / name).write_bytes(b"file")
            for named, kind in (
                ('<style>@font-face { src: url("Brand Sans.woff2") }</style>', "font/woff2"),
                ("<style>@font-face { src: url('./Brand Sans.woff2') }</style>", "font/woff2"),
                ("<style>@font-face { src: url(Brand%20Sans.woff2) }</style>", "font/woff2"),
                ('<img src="logo & mark.png">', "image/png"),
                ("<img src=logo%20%26%20mark.png>", "image/png"),
                ("<p style='background: url(\"logo & mark.png\")'>x</p>", "image/png"),
                ('<img src="100%25.png">', "image/png"),  # a name that has the sign in it
                ('<img src=" logo.svg ">', "image/svg+xml"),
                ('<img src="Café.png">', "image/png"),
                ('<img src="Caf%C3%A9.png">', "image/png"),
            ):
                master = f"<body><h1>Alex</h1>{named}</body>"
                printed = render.embed(render.safe_page(master, master=master), Path(tmp), master)
                with self.subTest(named):
                    self.assertIn(f"data:{kind};base64,ZmlsZQ==", printed)

    @posix_only("Windows has no file modes")
    def test_a_secrets_file_others_can_read_is_warned_about_once_without_its_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            secret = Path(tmp) / "secrets.toml"
            secret.write_text('password = "hunter2-fake"\n', encoding="utf-8")
            secret.chmod(0o644)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(render.secrets({"secrets_file": str(secret)}), {"password": "hunter2-fake"})
                render.secrets({"secrets_file": str(secret)})
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue().count(f"{secret} can be read by other users: run chmod 600 {secret}"), 1)
        self.assertNotIn("hunter2", err.getvalue())


def fake_browser(cmd: list[str], **_: object) -> subprocess.CompletedProcess[str]:
    """Write a PDF where the command asks for one, as the browser would."""
    out = next(arg.removeprefix("--print-to-pdf=") for arg in cmd if arg.startswith("--print-to-pdf="))
    Path(out).write_bytes(b"%PDF-1.4 printed")
    return subprocess.CompletedProcess(cmd, 0, "", "")


@contextlib.contextmanager
def searching(platform: str, home: Path, *present: Path, **variables: str) -> Iterator[None]:
    """A search for a browser as on `platform`, that finds only what a test makes.

    Home is `home`, nothing is on PATH, macOS's /Applications is under `home`, and of the variables the
    search reads only `variables` are set, so a browser installed on the machine running the tests is never
    found. Each of `present` is made first.
    """
    for path in present:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"browser")
    folders = {k: v for k, v in variables.items() if k in FOLDER_VARIABLES}
    others = {k: v for k, v in variables.items() if k not in FOLDER_VARIABLES}
    with (
        on_system(platform, **folders),
        mock.patch.dict(os.environ, others),
        mock.patch("shutil.which", return_value=None),
        mock.patch.object(Path, "home", return_value=home),
        mock.patch.object(render, "MAC_APPS", tuple(str(home / app.lstrip("/")) for app in render.MAC_APPS)),
    ):
        for name in (*BROWSER_VARIABLES, *render.WINDOWS_ROOTS):
            if name not in variables:
                os.environ.pop(name, None)
        yield


class FindingABrowser(unittest.TestCase):
    """Each system's browser is looked for where it is installed (render.MAC_APPS, WINDOWS_ROOTS)."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)

    def found(self, platform: str, *present: Path, **variables: str) -> str:
        with searching(platform, self.home, *present, **variables):
            return render.browser()

    def test_chrome_path_wins_on_every_system(self) -> None:
        given = self.home / "my browser" / "chrome"
        cache = self.home / ".cache" / "ms-playwright" / "chromium-1" / "chrome-linux64" / "chrome"
        for platform in ("linux", "darwin", "win32"):
            with self.subTest(platform):
                self.assertEqual(self.found(platform, given, cache, CHROME_PATH=str(given)), str(given))

    def test_a_chrome_path_that_is_no_file_stops_naming_it(self) -> None:
        with self.assertRaises(render.RenderError) as stop:
            self.found("linux", CHROME_PATH=str(self.home / "gone"))
        self.assertIn(f"CHROME_PATH is {self.home / 'gone'}, which is not a file", str(stop.exception))

    def test_on_linux_and_macos_a_browser_on_path_comes_before_any_installed_copy(self) -> None:
        on_path = {"google-chrome": "/usr/bin/google-chrome"}
        mac = self.home / "Applications" / "Google Chrome.app" / "Contents" / "MacOS" / "Google Chrome"
        for platform in ("linux", "darwin"):
            with (
                self.subTest(platform),
                searching(platform, self.home, mac),
                mock.patch("shutil.which", side_effect=on_path.get),
            ):
                self.assertEqual(render.browser(), "/usr/bin/google-chrome")

    def test_on_linux_playwrights_copy_is_found_under_the_cache_folder(self) -> None:
        old = self.home / ".cache" / "ms-playwright" / "chromium-1100" / "chrome-linux" / "chrome"
        new = self.home / ".cache" / "ms-playwright" / "chromium-1243" / "chrome-linux64" / "chrome"
        self.assertEqual(self.found("linux", old, new), str(new))  # the newest of those downloaded
        moved = self.home / "cache" / "ms-playwright" / "chromium-1243" / "chrome-linux64" / "chrome"
        self.assertEqual(self.found("linux", moved, XDG_CACHE_HOME=str(self.home / "cache")), str(moved))

    def test_on_macos_chrome_chromium_and_edge_in_applications_are_found_in_that_order(self) -> None:
        self.assertEqual(
            render.MAC_APPS,
            (
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "/Applications/Chromium.app/Contents/MacOS/Chromium",
                "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            ),
        )
        apps = [self.home / app.lstrip("/") for app in render.MAC_APPS]
        for n, app in enumerate(apps):
            with self.subTest(app.name):
                self.assertEqual(Path(self.found("darwin", *apps[n:])), app)
                app.unlink()

    def test_on_macos_playwrights_copy_is_found_in_library_caches(self) -> None:
        app = "Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
        cached = self.home / "Library" / "Caches" / "ms-playwright" / "chromium-1243" / "chrome-mac-arm64" / app
        self.assertEqual(self.found("darwin", cached), str(cached))
        cached.unlink()
        linux = self.home / ".cache" / "ms-playwright" / "chromium-1243" / "chrome-linux64" / "chrome"
        with self.assertRaises(render.RenderError):
            self.found("darwin", linux)  # Linux's copy is no use on a Mac

    def test_on_windows_each_install_folder_is_searched_chrome_first_and_path_is_not(self) -> None:
        roots = {name: self.home / name.replace("(", "").replace(")", "") for name in render.WINDOWS_ROOTS}
        chrome = roots["PROGRAMFILES"] / "Google" / "Chrome" / "Application" / "chrome.exe"
        chromium = roots["LOCALAPPDATA"] / "Chromium" / "Application" / "chrome.exe"
        edge = roots["PROGRAMFILES(X86)"] / "Microsoft" / "Edge" / "Application" / "msedge.exe"
        variables = {name: str(path) for name, path in roots.items()}
        with searching("win32", self.home, chrome, chromium, edge, **variables), mock.patch("shutil.which") as which:
            self.assertEqual(Path(render.browser()), chrome)
        which.assert_not_called()
        chrome.unlink()
        self.assertEqual(Path(self.found("win32", **variables)), chromium)
        chromium.unlink()
        self.assertEqual(Path(self.found("win32", **variables)), edge)

    def test_on_windows_playwrights_copy_is_found_in_local_app_data(self) -> None:
        local = self.home / "Local"
        cached = local / "ms-playwright" / "chromium-1243" / "chrome-win64" / "chrome.exe"
        self.assertEqual(Path(self.found("win32", cached, LOCALAPPDATA=str(local))), cached)

    def test_playwright_browsers_path_moves_playwrights_copy_on_every_system(self) -> None:
        shared = self.home / "browsers"
        for platform, inside in render.PLAYWRIGHT.items():
            with self.subTest(platform):
                cached = shared / inside.replace("*", "1243", 1).replace("*", "64")
                found = self.found(platform, cached, PLAYWRIGHT_BROWSERS_PATH=str(shared))
                self.assertEqual(Path(found), cached)

    def test_no_browser_names_this_systems_way_to_install_one(self) -> None:
        for platform, names in (
            ("linux", "no Chromium or Chrome found"),
            ("darwin", "no Chrome, Chromium or Edge found"),
            ("win32", "no Chrome, Chromium or Edge found"),
        ):
            unknown = mock.patch.object(systems, "linux", return_value={})  # Ubuntu, for one, has advice of its own
            with self.subTest(platform), unknown, self.assertRaises(render.RenderError) as stop:
                self.found(platform)
            self.assertIn(names, str(stop.exception))
            self.assertIn(systems.HINTS[platform]["browser"], str(stop.exception))


class PrintingAnywhere(unittest.TestCase):
    """os.geteuid exists only on Unix, so printing must not depend on it."""

    def print_page(self, container: bool = False) -> tuple[list[str], dict[str, str]]:
        """Print one page through a fake browser, in a container or not, and return its command and environment."""
        real_exists = Path.exists

        def exists(path: Path) -> bool:
            if path.as_posix() in ("/.dockerenv", "/run/.containerenv"):
                return container
            return real_exists(path)

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(render, "browser", return_value="chromium"),
            mock.patch.object(Path, "exists", exists),
            mock.patch("subprocess.run", side_effect=fake_browser) as run,
        ):
            page = Path(tmp) / "Alex Example - Acme.html"
            page.write_text("<p>Experience at Acme.</p>", encoding="utf-8")
            pdf = render.to_pdf(page, {"master_cv_path": None, "secrets_file": ""})
            self.assertEqual(pdf.read_bytes(), b"%PDF-1.4 printed")
        return list(run.call_args.args[0]), run.call_args.kwargs["env"]

    def assert_sandbox(self, cmd: list[str], env: dict[str, str], off: bool) -> None:
        """The container-only options and home are all there when `off`, and none of them otherwise."""
        for option in ("--no-sandbox", "--disable-dev-shm-usage", "--disable-crash-reporter"):
            (self.assertIn if off else self.assertNotIn)(option, cmd)
        self.assertEqual(any(a.startswith("--user-data-dir=") for a in cmd), off)
        self.assertEqual(env.get("HOME") != os.environ.get("HOME"), off)  # Windows sets no HOME of its own

    def test_a_system_without_geteuid_still_prints_a_pdf(self) -> None:
        geteuid = getattr(os, "geteuid", None)
        if geteuid is not None:
            del os.geteuid
            self.addCleanup(setattr, os, "geteuid", geteuid)
        self.assertFalse(hasattr(os, "geteuid"))
        self.assert_sandbox(*self.print_page(), off=False)
        self.assert_sandbox(*self.print_page(container=True), off=True)

    def test_running_as_root_still_turns_off_the_browser_sandbox(self) -> None:
        with mock.patch.object(os, "geteuid", return_value=0, create=True):
            self.assert_sandbox(*self.print_page(), off=True)

    def test_every_system_prints_the_cleaned_page_with_the_same_options_and_no_shell(self) -> None:
        commands = {}
        for platform in ("linux", "darwin", "win32"):
            with (
                self.subTest(platform),
                mock.patch.object(sys, "platform", platform),
                mock.patch.object(os, "geteuid", return_value=1000, create=True),  # not root, as on a desktop
            ):
                with mock.patch.object(render, "safe_page", wraps=render.safe_page) as cleaned:
                    cmd, _ = self.print_page()
                cleaned.assert_called_once()
                commands[platform] = [a for a in cmd if not a.startswith(("--print-to-pdf=", "file:"))]
                self.assertTrue(cmd[-1].startswith("file:"))
        self.assertEqual(commands["darwin"], commands["linux"])
        self.assertEqual(commands["win32"], commands["linux"])
        self.assertEqual(
            commands["linux"],
            [
                "chromium",
                "--headless",
                "--disable-gpu",
                "--no-pdf-header-footer",
                # No way to the network: no name is found, and the only proxy cannot exist, for this machine too.
                "--host-resolver-rules=MAP * ~NOTFOUND",
                "--proxy-server=http://rolecrawl.invalid:9",
                "--proxy-bypass-list=<-loopback>",
            ],
        )

    def test_a_container_turns_off_the_sandbox_and_a_desktop_keeps_it(self) -> None:
        with mock.patch.object(os, "geteuid", return_value=1000, create=True):
            self.assert_sandbox(*self.print_page(container=True), off=True)
            self.assert_sandbox(*self.print_page(), off=False)


HOSTILE = """<!doctype html><html><head><title>CV</title>
<base href="file:///">
<meta http-equiv="refresh" content="0; url=file:///etc/hostname">
<link rel="import" href="file:///etc/hostname">
<style>@import url("file:///etc/hostname"); body { background: url(file:///etc/hostname) }</style>
</head><body onload="document.body.innerText='SCRIPT RAN'">
<p>Experience at Acme.</p>
<script>document.write('SCRIPT RAN')</script>
<iframe src="file:///SECRET"></iframe><object data="file:///SECRET"></object><embed src="file:///SECRET">
<img src="file:///SECRET" onerror="document.write('SCRIPT RAN')">
<a href="javascript:alert(1)">link</a>
</body></html>"""


class UntrustedDrafts(unittest.TestCase):
    """A draft is shaped by advert text a stranger wrote, so it's printed as untrusted."""

    def test_anything_that_runs_code_or_reaches_outside_the_page_is_removed(self) -> None:
        out = render.safe_page(HOSTILE)
        for gone in (
            "<script",
            "<iframe",
            "<object",
            "<embed",
            "<base",
            'http-equiv="refresh',
            "onload",
            "onerror",
            "javascript:",
            "file:///",
            "@import",
            'rel="import"',
        ):
            with self.subTest(gone):
                self.assertNotIn(gone, out)
        self.assertIn("Content-Security-Policy", out)
        self.assertIn("<p>Experience at Acme.</p>", out)

    def test_the_rule_after_an_import_is_kept_whatever_its_address_holds(self) -> None:
        for given in (
            'url("https://fonts.googleapis.com/css2?family=Lora:wght@400;700&display=swap")',
            "url(https://fonts.example/css?family=Lora:wght@400;700)",
            "'https://fonts.example/a;b'",
            '"cv.css" print',
        ):
            with self.subTest(given):
                page = f"<html><head><style>@import {given}; body {{ color: red; }}</style></head><body></body></html>"
                self.assertIn("<style> body { color: red; }</style>", render.safe_page(page))

    def test_an_import_with_a_mistake_in_it_never_takes_the_rest_of_the_page(self) -> None:
        rule = "h1 { color: red; }"
        for css, kept in (
            (f"@import url('https://fonts.example/a.css;\n{rule}\np {{ margin: 0 }}", "p { margin: 0 }"),
            (f'@import "cv.css;\n{rule}\np {{ margin: 0 }}', "p { margin: 0 }"),
            (f"@import url(cv.css;\n{rule}\np {{ margin: 0 }}", "p { margin: 0 }"),
            (f"@import url(cv.css)\n{rule}\np {{ margin: 0 }}", "p { margin: 0 }"),
            (f"@import url(it's.css); {rule}", rule),
            (f"/* No @import here: it's slow. */\n{rule}", f"/* No @import here: it's slow. */\n{rule}"),
            (f'/* Was @import url("a.css) */ {rule}', f'/* Was @import url("a.css) */ {rule}'),
            (f"@import url(cv.css) /* it's old */; {rule}", rule),
            (f"@import /* it's old; */ 'cv.css'; {rule}", rule),
            ("@import 'cv.css", ""),
            ("@import url(cv.css", ""),
        ):
            for style in (css, css.replace("\n", "\r\n")):
                with self.subTest(style):
                    page = f"<html><head><style>{style}</style></head><body><h1>Alex</h1><p>its (own)</p></body></html>"
                    out = render.safe_page(page)
                    self.assertIn("</style></head><body><h1>Alex</h1><p>its (own)</p>", out)
                    self.assertIn(kept.replace("\n", "\r\n" if "\r" in style else "\n"), out)
                    self.assertNotIn("cv.css", out)

    def test_the_documents_server_sends_a_policy_that_runs_nothing_from_a_draft(self) -> None:
        conf = (files.ROOT / "deploy" / "documents.conf").read_text(encoding="utf-8")
        policy = re.search(r'location ~\* \\\.html\?\$ \{[^}]*Content-Security-Policy "([^"]+)" always;', conf)
        self.assertIsNotNone(policy, "documents.conf sends no Content-Security-Policy with the drafts' HTML")
        assert policy is not None
        for rule in ("default-src 'none'", "form-action 'none'", "base-uri 'none'", "font-src 'self'", "style-src"):
            with self.subTest(rule):
                self.assertIn(rule, policy.group(1))
        self.assertNotIn("script-src", policy.group(1))
        # nginx drops the server's headers in a location that adds its own, so this one must repeat them.
        self.assertIn('X-Robots-Tag "noindex, nofollow" always;', policy.group(0))

    @unittest.skipUnless(shutil.which("pdftotext"), "needs pdftotext")
    def test_a_hostile_draft_prints_without_running_or_reading_anything(self) -> None:
        try:
            render.browser()
        except render.RenderError:
            self.skipTest("needs Chromium or Chrome")
        import subprocess

        with tempfile.TemporaryDirectory() as tmp:
            secret = Path(tmp) / "SECRET"
            secret.write_text("PRIVATE-VALUE-1234", encoding="utf-8")
            page = Path(tmp) / "Alex Example - Acme.html"
            page.write_text(HOSTILE.replace("file:///SECRET", secret.as_uri()), encoding="utf-8")
            pdf = render.to_pdf(page, {"master_cv_path": None, "secrets_file": ""})
            text = subprocess.run(
                ["pdftotext", "-enc", "UTF-8", str(pdf), "-"],
                capture_output=True,
                text=True,
                check=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            ).stdout
        self.assertIn("Experience at Acme.", text)
        self.assertNotIn("PRIVATE-VALUE-1234", text)
        self.assertNotIn("SCRIPT RAN", text)


class NoWayOut(unittest.TestCase):
    """The second wall alone: a page nobody cleaned is printed, and tries to reach a server on this machine."""

    def test_a_page_that_goes_elsewhere_reaches_nothing(self) -> None:
        try:
            render.browser()
        except render.RenderError:
            self.skipTest("needs Chrome, Chromium or Edge")
        asked: list[str] = []

        class Server(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                asked.append(self.path)
                self.send_error(404)

            def log_message(self, format: str, *args: object) -> None:
                """Nothing on screen."""

        with LocalServer(("127.0.0.1", 0), Server) as server, tempfile.TemporaryDirectory() as tmp:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            page = Path(tmp) / "Alex Example - Acme.html"
            page.write_text("<p>Experience at Acme.</p>", encoding="utf-8")
            away = f'<meta http-equiv="refresh" content="0;url=http://127.0.0.1:{server.server_port}/">'
            with (
                mock.patch.object(render, "safe_page", return_value=f"<p>x</p>{away}"),
                contextlib.suppress(render.RenderError),  # the page it went to is an error, so there may be no PDF
            ):
                # Chromium 156 now and then never ends when a page goes elsewhere as it is printed: 6 times in 340
                # here, and never in 380 for a page that stays. safe_page takes the refresh out of a real draft.
                render.to_pdf(page, {"master_cv_path": None, "secrets_file": ""}, limit=30)
            server.shutdown()
        self.assertEqual(asked, [])


class NoPdf(unittest.TestCase):
    def stop(self, stderr: str) -> str:
        """What to_pdf says when the browser ends with no PDF, having said this."""
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(render, "browser", return_value="/usr/bin/chromium"),
            mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 1, "", stderr)),
            self.assertRaises(render.RenderError) as stop,
        ):
            page = Path(tmp) / "Alex Example - Acme.html"
            page.write_text("<p>Experience at Acme.</p>", encoding="utf-8")
            render.to_pdf(page, {"master_cv_path": None, "secrets_file": ""})
        return str(stop.exception)

    def test_the_message_says_to_try_again_and_ends_with_the_browser_s_last_words(self) -> None:
        self.assertEqual(
            self.stop("the first of many lines\n" + "x" * 187 + "\ngpu: no screen\n"),
            "the browser made no PDF of Alex Example - Acme.html. Try again. The last it said: "
            + "x" * 185
            + "\ngpu: no screen",
        )

    def test_a_browser_that_said_nothing_is_not_quoted(self) -> None:
        self.assertEqual(
            self.stop(" \n"), "the browser made no PDF of Alex Example - Acme.html. Try again. It did not say why."
        )


class PrintingForReal(unittest.TestCase):
    """The first real evidence on each system: the browser found prints a page, and its pages are counted."""

    def test_a_small_page_prints_to_a_pdf_whose_pages_are_counted_built_in(self) -> None:
        found = browser_or_skip(self)
        results: list[subprocess.CompletedProcess[str]] = []
        real = subprocess.run

        def run(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
            results.append(real(*args, **kwargs))
            return results[-1]

        with tempfile.TemporaryDirectory() as tmp, mock.patch("subprocess.run", side_effect=run):
            page = Path(tmp) / "Alex Example - Acme.html"
            page.write_text(
                "<!doctype html><html><head><title>CV</title></head><body><p>Experience at Acme.</p></body></html>",
                encoding="utf-8",
            )
            try:
                pdf = render.to_pdf(page, {"master_cv_path": None, "secrets_file": ""})
            except render.RenderError as e:
                code = results[-1].returncode if results else "none: it did not start"
                self.fail(f"{found} printed no PDF (exit code {code}): {e}")
            pages = pdf_pages.page_count(pdf)
            self.assertEqual(pages, 1, f"{found} printed a PDF of {pdf.stat().st_size} bytes")
            if shutil.which("pdfinfo"):
                info = real(
                    ["pdfinfo", str(pdf)],
                    capture_output=True,
                    check=True,
                    timeout=60,
                    encoding="utf-8",
                    errors="replace",
                )
                self.assertRegex(info.stdout, r"Pages:\s+1\b")
