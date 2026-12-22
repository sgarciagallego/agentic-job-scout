"""Tests for render.py: the HTML as it prints, and what happens with no browser."""

from __future__ import annotations

import contextlib
import io
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import files, render

from .support import posix_only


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
            page = (
                '<style>@font-face { src: url("fonts/a.woff2") }</style><img src="../secret.png"><img src="notes.txt">'
            )
            out = render.embed(page, assets)
        self.assertIn('url("data:font/woff2;base64,Zm9udA==")', out)
        self.assertIn('src="../secret.png"', out)  # outside the folder: left for the policy to refuse
        self.assertIn('src="notes.txt"', out)  # not a font or an image

    def test_secrets_come_from_the_private_file_and_none_is_fine(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            secret = Path(tmp) / "secrets.toml"
            secret.write_text('password = "hunter2"\n', encoding="utf-8")
            secret.chmod(0o600)
            self.assertEqual(render.secrets({"secrets_file": str(secret)}), {"password": "hunter2"})
        self.assertEqual(render.secrets({"secrets_file": ""}), {})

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

    def test_no_browser_says_what_to_install(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch("shutil.which", return_value=None),
            mock.patch.object(Path, "home", return_value=Path(tmp)),
            self.assertRaises(render.RenderError) as stop,
        ):
            render.browser()
        self.assertIn("install the chromium package", str(stop.exception))


def fake_browser(cmd: list[str], **_: object) -> subprocess.CompletedProcess[str]:
    """Write a PDF where the command asks for one, as the browser would."""
    out = next(arg.removeprefix("--print-to-pdf=") for arg in cmd if arg.startswith("--print-to-pdf="))
    Path(out).write_bytes(b"%PDF-1.4 printed")
    return subprocess.CompletedProcess(cmd, 0, "", "")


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
