"""Tests for render.py: the HTML as it prints, and what happens with no browser."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import render


class Printing(unittest.TestCase):
    def test_placeholders_are_filled_and_escaped_in_the_printed_copy_only(self) -> None:
        page = '<head></head><p>password: <span class="todo">[password]</span></p>'
        out = render.filled(page, {"password": "a<b"}, None)
        self.assertIn("password: a&lt;b</p>", out)
        self.assertNotIn("todo", out)

    def test_relative_fonts_are_found_beside_the_master_cv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = render.filled("<head><style>src: url(fonts/a.woff2)</style></head>", {}, Path(tmp))
            self.assertIn(f'<base href="{Path(tmp).resolve().as_uri()}/">', out)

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
