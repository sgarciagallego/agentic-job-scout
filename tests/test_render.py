"""Tests for render.py: the HTML as it prints, and what happens with no browser."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import render


class Printing(unittest.TestCase):
    def test_placeholders_are_filled_and_escaped_in_the_printed_copy_only(self) -> None:
        page = '<head></head><p>password: <span class="todo">[password]</span></p>'
        out = render.filled(page, {"password": "a<b"})
        self.assertIn("password: a&lt;b</p>", out)
        self.assertNotIn("todo", out)

    def test_fonts_named_by_relative_path_are_copied_from_beside_the_master_cv_and_nothing_else(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            assets, site = Path(tmp) / "Profile", Path(tmp) / "site"
            (assets / "fonts").mkdir(parents=True)
            site.mkdir()
            (assets / "fonts" / "a.woff2").write_text("font")
            (Path(tmp) / "secret.txt").write_text("private")
            page = '<style>@font-face { src: url("fonts/a.woff2") }</style><img src="../secret.txt">'
            render.gather(page, assets, site)
            self.assertEqual(sorted(p.name for p in site.rglob("*") if p.is_file()), ["a.woff2"])

    def test_secrets_come_from_the_private_file_and_none_is_fine(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            secret = Path(tmp) / "secrets.toml"
            secret.write_text('password = "hunter2"\n')
            self.assertEqual(render.secrets({"secrets_file": str(secret)}), {"password": "hunter2"})
        self.assertEqual(render.secrets({"secrets_file": ""}), {})

    def test_no_browser_says_what_to_install(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch("shutil.which", return_value=None),
            mock.patch.object(Path, "home", return_value=Path(tmp)),
            self.assertRaises(render.RenderError) as stop,
        ):
            render.browser()
        self.assertIn("install the chromium package", str(stop.exception))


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

    @unittest.skipUnless(shutil.which("pdftotext"), "needs pdftotext")
    def test_a_hostile_draft_prints_without_running_or_reading_anything(self) -> None:
        try:
            render.browser()
        except render.RenderError:
            self.skipTest("needs Chromium or Chrome")
        import subprocess

        with tempfile.TemporaryDirectory() as tmp:
            secret = Path(tmp) / "SECRET"
            secret.write_text("PRIVATE-VALUE-1234")
            page = Path(tmp) / "Alex Example - Acme.html"
            page.write_text(HOSTILE.replace("file:///SECRET", secret.as_uri()))
            pdf = render.to_pdf(page, {"master_cv_path": None, "secrets_file": ""})
            text = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
        self.assertIn("Experience at Acme.", text)
        self.assertNotIn("PRIVATE-VALUE-1234", text)
        self.assertNotIn("SCRIPT RAN", text)
