"""Tests for files.py and relocate.py: where files live, and the files people edit."""

from __future__ import annotations

import ast
import contextlib
import errno
import importlib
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
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    add,
    calibrate,
    discover,
    draft,
    evidence_file,
    figures,
    files,
    init,
    master_cv,
    notify,
    places,
    roles,
    saved_files,
    ui,
)

from .support import (
    CFG,
    EXAMPLE,
    FOLDER_VARIABLES,
    TEST_CONFIG,
    TOP,
    held_files,
    listing,
    on_system,
    own_state_folder,
    posix_only,
    windows_only,
)

# What the writing step of deep research answers, as far as these tests need: every section it may write.
DEEP_ANSWER = "\n\n".join(f"## {h}\n\nSomething." for h in roles.PREPARED)


class WhereFilesLive(unittest.TestCase):
    """What runs save goes in the XDG Base Directory folders, never the project."""

    def test_xdg_variables_must_be_absolute(self) -> None:
        with mock.patch.dict(os.environ, {"XDG_STATE_HOME": "relative/state"}):
            self.assertEqual(files.xdg("XDG_STATE_HOME", "~/.local/state"), Path.home() / ".local/state")
        with mock.patch.dict(os.environ, {"XDG_STATE_HOME": str(TOP / "srv" / "state")}):
            self.assertEqual(files.xdg("XDG_STATE_HOME", "~/.local/state"), TOP / "srv" / "state")
        with mock.patch.dict(os.environ, {"XDG_STATE_HOME": ""}):
            self.assertEqual(files.xdg("XDG_STATE_HOME", "~/.local/state"), Path.home() / ".local/state")

    def test_each_file_goes_to_its_kind_of_folder(self) -> None:
        self.assertEqual(saved_files.saved("companies.json"), saved_files.DATA / "companies.json")
        self.assertEqual(saved_files.saved("seen.json"), saved_files.STATE / "seen.json")
        self.assertEqual(saved_files.saved("registry.json"), saved_files.CACHE / "registry.json")
        for folder in (saved_files.DATA, saved_files.STATE, saved_files.CACHE):
            self.assertFalse(folder.is_relative_to(saved_files.ROOT), folder)  # tests use a temporary folder

    def test_the_cache_alone_is_tagged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": tmp}):
            files.make_dir(Path(tmp) / files.APP / "listings")
            tag = (Path(tmp) / files.APP / "CACHEDIR.TAG").read_text(encoding="utf-8")
            self.assertTrue(tag.startswith("Signature: 8a477f597d28d172789f06886806bc55"))
            files.make_dir(Path(tmp) / "elsewhere" / "deeper")
            self.assertFalse((Path(tmp) / "elsewhere" / "CACHEDIR.TAG").exists())

    @posix_only("Windows has no file modes")
    def test_folders_are_made_readable_by_you_alone(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": tmp}):
            listings = files.make_dir(Path(tmp) / files.APP / "listings")
            self.assertEqual(listings.stat().st_mode & 0o777, 0o700)
            private = files.make_dir(Path(tmp) / "elsewhere" / "deeper")
            self.assertEqual(private.parent.stat().st_mode & 0o777, 0o700)

    def test_a_folder_that_another_makes_first_is_used(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wanted = Path(tmp) / "ai" / "codex"
            wanted.mkdir(parents=True)
            with mock.patch.object(Path, "exists", return_value=False):  # as it was a moment before
                self.assertEqual(files.make_dir(wanted), wanted)

    def test_old_folders_move_without_overwriting(self) -> None:
        from rolecrawl import relocate

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_state, old_runs = root / "state", root / "runs"
            data, state, cache = root / "data", root / "st", root / "cache"
            for path, text in [
                (old_state / "seen.json", "[1]"),
                (old_state / "companies.json", "[2]"),
                (old_state / "registry.json", "[3]"),
                (old_state / ".seen.json.tmp", "half"),
                (old_state / "backups" / "x.bak", "b"),
                (old_runs / "2026-12-18_reviewed.json", "[4]"),
                (old_runs / "2026-12-18_listings.json", "[5]"),
                (old_runs / "pipeline.log", "log"),
                (state / "fingerprints.json", "new"),
                (old_state / "fingerprints.json", "old"),
            ]:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
            with (
                mock.patch.object(relocate, "OLD_STATE", old_state),
                mock.patch.object(relocate, "OLD_RUNS", old_runs),
                mock.patch.object(relocate, "ROOT", root),
                mock.patch.object(relocate, "STATE", state),
                mock.patch.object(relocate, "REVIEWS", data / "reviews"),
                mock.patch.object(relocate, "LISTINGS", cache / "listings"),
                mock.patch.object(relocate, "LOGS", state / "logs"),
                mock.patch.object(relocate, "BACKUPS", data / "backups"),
                mock.patch.dict(saved_files.SAVED_IN, {"companies.json": data, "registry.json": cache}),
                mock.patch.object(saved_files, "STATE", state),
                mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(root / "xdg-cache")}),
            ):
                moved, clashes = relocate.move()
                self.assertEqual(len(moved), 7)
                self.assertEqual(clashes, [(old_state / "fingerprints.json", state / "fingerprints.json")])
                self.assertEqual((state / "fingerprints.json").read_text(encoding="utf-8"), "new")  # never overwritten
                self.assertEqual(
                    (old_state / "fingerprints.json").read_text(encoding="utf-8"), "old"
                )  # kept to sort out
                self.assertEqual((data / "companies.json").read_text(encoding="utf-8"), "[2]")
                self.assertEqual((cache / "registry.json").read_text(encoding="utf-8"), "[3]")
                self.assertEqual((data / "backups" / "x.bak").read_text(encoding="utf-8"), "b")
                self.assertEqual((data / "reviews" / "2026-12-18_reviewed.json").read_text(encoding="utf-8"), "[4]")
                self.assertTrue((cache / "listings" / "2026-12-18_listings.json").exists())
                self.assertTrue((state / "logs" / "pipeline.log").exists())
                self.assertFalse(old_runs.exists())  # emptied, so removed
                self.assertFalse((old_state / ".seen.json.tmp").exists())
                (old_state / "fingerprints.json").unlink()
                self.assertEqual(relocate.move(), ([], []))  # again: nothing left to do
                self.assertFalse(old_state.exists())

    def test_folders_from_before_the_rename_move_without_overwriting(self) -> None:
        from rolecrawl import relocate

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bases = {var: root / var.lower() for var, _ in files.XDG_BASES}
            with mock.patch.dict(os.environ, {k: str(v) for k, v in bases.items()}):
                config = bases["XDG_CONFIG_HOME"]
                data = bases["XDG_DATA_HOME"]
                (config / files.OLD_APP / "prompts").mkdir(parents=True)
                (config / files.OLD_APP / "config.toml").write_text("mine", encoding="utf-8")
                (config / files.OLD_APP / "prompts" / "review.md").write_text("my prompt", encoding="utf-8")
                (data / files.OLD_APP).mkdir(parents=True)
                (data / files.OLD_APP / "companies.json").write_text("old", encoding="utf-8")
                (data / files.OLD_APP / "seen.json").write_text("old seen", encoding="utf-8")
                (data / files.APP).mkdir(parents=True)
                (data / files.APP / "companies.json").write_text(
                    "new", encoding="utf-8"
                )  # already there: never written over
                self.assertTrue(relocate.pending())

                moved, clashes = relocate.rename()

                self.assertEqual(len(moved), 2)
                self.assertEqual((config / files.APP / "config.toml").read_text(encoding="utf-8"), "mine")
                self.assertEqual(
                    (config / files.APP / "prompts" / "review.md").read_text(encoding="utf-8"), "my prompt"
                )
                self.assertFalse((config / files.OLD_APP).exists())
                self.assertEqual((data / files.APP / "seen.json").read_text(encoding="utf-8"), "old seen")
                self.assertEqual((data / files.APP / "companies.json").read_text(encoding="utf-8"), "new")
                self.assertEqual(
                    clashes, [(data / files.OLD_APP / "companies.json", data / files.APP / "companies.json")]
                )
                self.assertTrue(relocate.pending())  # until the clash is sorted out

                (data / files.OLD_APP / "companies.json").unlink()
                relocate.rename()
                self.assertFalse((data / files.OLD_APP).exists())
                self.assertFalse(relocate.pending())

    def test_commands_stop_until_old_data_is_moved(self) -> None:
        import contextlib
        import io

        from rolecrawl import cli, relocate

        err = io.StringIO()
        with (
            mock.patch.object(relocate, "pending", return_value=True),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as stop,
        ):
            cli.main(["calibrate"])
        self.assertEqual(stop.exception.code, 1)
        self.assertIn(f"{files.program()} init", err.getvalue())


# Where each folder was before files.app_dir, on Linux and macOS: the XDG default, under rolecrawl.
BEFORE = {
    "config": ("XDG_CONFIG_HOME", Path.home() / ".config" / "rolecrawl"),
    "data": ("XDG_DATA_HOME", Path.home() / ".local" / "share" / "rolecrawl"),
    "state": ("XDG_STATE_HOME", Path.home() / ".local" / "state" / "rolecrawl"),
    "cache": ("XDG_CACHE_HOME", Path.home() / ".cache" / "rolecrawl"),
}

# What a child process prints: each folder the package works out as it is imported, for one environment.
FOLDERS_IN_A_CHILD = """
import importlib, json, os, sys
from rolecrawl import files, saved_files
sys.platform = sys.argv[1]  # after the imports, which may look at the real one
out = []
for env in json.loads(sys.argv[2]):
    for name in json.loads(sys.argv[3]):
        os.environ.pop(name, None)
    os.environ.update(env)
    importlib.reload(saved_files)
    out.append([str(p) for p in (files.user_dir(), saved_files.DATA, saved_files.STATE, saved_files.CACHE, saved_files.LOGS)])
print(json.dumps(out))
"""


class StandardFolders(unittest.TestCase):
    """files.app_dir: the XDG layout on Linux and macOS, Windows' known folders there (decision 0012)."""

    def test_on_linux_and_macos_every_folder_is_where_it_was_with_or_without_each_variable(self) -> None:
        for platform in ("linux", "darwin"):
            for kind, (variable, before) in BEFORE.items():
                with self.subTest(platform, kind=kind), on_system(platform):
                    self.assertEqual(files.app_dir(kind), before)
                with (
                    self.subTest(platform, kind=kind, variable="absolute"),
                    on_system(platform, **{variable: str(TOP / "srv" / "x")}),
                ):
                    self.assertEqual(files.app_dir(kind), TOP / "srv" / "x" / "rolecrawl")
                with self.subTest(platform, kind=kind, variable="relative"), on_system(platform, **{variable: "x"}):
                    self.assertEqual(files.app_dir(kind), before)  # a relative path is ignored, as the spec says
                with self.subTest(platform, kind=kind, variable="empty"), on_system(platform, **{variable: ""}):
                    self.assertEqual(files.app_dir(kind), before)
            with self.subTest(platform, variable="ROLECRAWL_HOME"), on_system(platform, ROLECRAWL_HOME="~/mine"):
                self.assertEqual(files.user_dir(), Path.home() / "mine")
                self.assertEqual(files.app_dir("config"), BEFORE["config"][1])  # it moves your settings alone
            with self.subTest(platform, variable="APPDATA"), on_system(platform, APPDATA="/a", LOCALAPPDATA="/l"):
                self.assertEqual([files.app_dir(k) for k in BEFORE], [b for _, b in BEFORE.values()])

    def test_every_folder_the_package_keeps_is_where_it_was_on_linux_and_macos(self) -> None:
        # In a child process, so saved_files' folders are worked out on import, as they are for a command.
        envs: list[dict[str, str]] = [{}, {"ROLECRAWL_HOME": str(TOP / "r")}, {"APPDATA": "/a", "LOCALAPPDATA": "/l"}]
        envs += [{variable: value} for variable, _ in BEFORE.values() for value in (str(TOP / "srv" / "x"), "x", "")]
        for platform in ("linux", "darwin"):
            with self.subTest(platform):
                done = subprocess.run(
                    [
                        sys.executable,
                        "-c",
                        FOLDERS_IN_A_CHILD,
                        platform,
                        json.dumps(envs),
                        json.dumps(FOLDER_VARIABLES),
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=os.environ | {"PYTHONPATH": str(files.SHIPPED.parent)},
                    check=True,
                    timeout=60,
                )
                for env, (config, data, state, cache, logs) in zip(envs, json.loads(done.stdout), strict=True):
                    old = {
                        kind: str(Path(env[v]) / "rolecrawl" if Path(env.get(v, "")).is_absolute() else before)
                        for kind, (v, before) in BEFORE.items()
                    }
                    with self.subTest(platform, env=env):
                        self.assertEqual(config, env.get("ROLECRAWL_HOME") or old["config"])
                        self.assertEqual([data, state, cache], [old["data"], old["state"], old["cache"]])
                        self.assertEqual(logs, str(Path(old["state"]) / "logs"))

    def test_on_windows_settings_roam_and_the_rest_stay_on_the_machine(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            roaming, local = Path(tmp) / "Roaming", Path(tmp) / "Local"
            with on_system("win32", APPDATA=str(roaming), LOCALAPPDATA=str(local)):
                self.assertEqual(files.app_dir("config"), roaming / "rolecrawl")
                self.assertEqual(files.user_dir(), roaming / "rolecrawl")
                for kind in ("data", "state", "cache"):
                    self.assertEqual(files.app_dir(kind), local / "rolecrawl" / kind)

    def test_the_xdg_variables_and_rolecrawl_home_win_on_windows_too(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for kind, (variable, _) in BEFORE.items():
                mine = Path(tmp) / kind
                with self.subTest(kind), on_system("win32", APPDATA=tmp, LOCALAPPDATA=tmp, **{variable: str(mine)}):
                    self.assertEqual(files.app_dir(kind), mine / "rolecrawl")
            with on_system("win32", APPDATA=tmp, ROLECRAWL_HOME=str(Path(tmp) / "home")):
                self.assertEqual(files.user_dir(), Path(tmp) / "home")
            with on_system("win32", APPDATA=tmp, XDG_CONFIG_HOME="relative"):
                self.assertEqual(files.user_dir(), Path(tmp) / "rolecrawl")  # a relative one is ignored there too

    def test_on_windows_a_missing_or_relative_appdata_falls_back_to_the_profile_never_the_current_folder(self) -> None:
        roaming, local = Path.home() / "AppData" / "Roaming", Path.home() / "AppData" / "Local"
        for given in ({}, {"APPDATA": "", "LOCALAPPDATA": ""}, {"APPDATA": "AppData", "LOCALAPPDATA": "here"}):
            with self.subTest(given), on_system("win32", **given):
                self.assertEqual(files.app_dir("config"), roaming / "rolecrawl")
                self.assertEqual(files.app_dir("cache"), local / "rolecrawl" / "cache")
                for kind in BEFORE:
                    self.assertTrue(files.app_dir(kind).is_absolute(), kind)

    def test_on_windows_without_appdata_or_a_profile_the_command_stops_and_says_what_to_set(self) -> None:
        for home in (mock.Mock(side_effect=RuntimeError("Could not determine home directory")), lambda: Path("me")):
            with on_system("win32"), mock.patch.object(Path, "home", home):
                for kind, variable, xdg in (
                    ("config", "APPDATA", "XDG_CONFIG_HOME"),
                    ("data", "LOCALAPPDATA", "XDG_DATA_HOME"),
                ):
                    with self.subTest(kind), self.assertRaises(SystemExit) as stop:
                        files.app_dir(kind)
                    self.assertIn(f"Set {variable}, or {xdg}, to a full path", str(stop.exception))

    def test_an_unknown_kind_of_folder_is_a_mistake_in_the_code(self) -> None:
        with self.assertRaises(KeyError):
            files.app_dir("logs")

    def test_the_cache_is_tagged_only_in_the_cache_folder_on_every_system(self) -> None:
        for platform in ("linux", "darwin", "win32"):
            with tempfile.TemporaryDirectory() as tmp, self.subTest(platform):
                root = Path(tmp)
                env = {"APPDATA": str(root / "Roaming"), "LOCALAPPDATA": str(root / "Local")}
                if platform != "win32":
                    env |= {v: str(root / v.lower()) for v, _ in files.XDG_BASES}
                with on_system(platform, **env):
                    for kind in ("config", "data", "state"):
                        files.make_dir(files.app_dir(kind) / "inside")
                        self.assertFalse((files.app_dir(kind) / "CACHEDIR.TAG").exists(), kind)
                    files.make_dir(files.app_dir("cache") / "listings")
                    tags = sorted(p.relative_to(root) for p in root.rglob("CACHEDIR.TAG"))
                    self.assertEqual(tags, [(files.app_dir("cache") / "CACHEDIR.TAG").relative_to(root)])

    def test_no_caller_adds_rolecrawl_to_a_folder_app_dir_gives(self) -> None:
        # files.xdg stays for the old XDG places only: folders from before the rename, and the old logs.
        for path in sorted(files.SHIPPED.glob("*.py")):
            text = path.read_text(encoding="utf-8")
            with self.subTest(path.name):
                self.assertNotRegex(text, r"app_dir\([^)]*\)\s*/\s*(files\.)?APP\b")
                if path.name not in ("files.py", "relocate.py", "schedule.py"):
                    self.assertNotIn("xdg(", text)
        self.assertEqual(saved_files.DATA, files.app_dir("data"))
        self.assertEqual((saved_files.STATE, saved_files.CACHE), (files.app_dir("state"), files.app_dir("cache")))


class LongPaths(unittest.TestCase):
    """files.too_long: on Windows with long paths off, a path of 260 characters stops."""

    @staticmethod
    def registry(value: object) -> mock.Mock:
        """A stand-in for winreg whose LongPathsEnabled is `value`, or missing when `value` is an OSError."""
        fake = mock.Mock(HKEY_LOCAL_MACHINE="HKLM")
        fake.OpenKey.return_value.__enter__ = mock.Mock(return_value="key")
        fake.OpenKey.return_value.__exit__ = mock.Mock(return_value=False)
        if isinstance(value, OSError):
            fake.QueryValueEx.side_effect = value
        else:
            fake.QueryValueEx.return_value = (value, 4)
        return fake

    def test_a_path_of_260_characters_stops_on_windows_while_long_paths_are_off(self) -> None:
        long, short = Path("C:/" + "a" * 257), Path("C:/" + "a" * 256)
        for off in (0, OSError("no such value")):
            with (
                self.subTest(off),
                mock.patch.object(sys, "platform", "win32"),
                mock.patch.dict(sys.modules, {"winreg": self.registry(off)}),
            ):
                stop = files.too_long(long)
                self.assertEqual(
                    stop,
                    f"{long} is 260 characters long, over Windows' limit of 260. Move the vault to a shorter path, "
                    "or turn on long paths: in the Python installer, choose Disable path length limit.",
                )
                self.assertIsNone(files.too_long(short))  # 259 characters and the end of the string fit
                self.assertIn("Move documents_dir to a shorter path", files.too_long(long, "documents_dir") or "")

    @windows_only("the registry is Windows' own")
    def test_the_real_registry_is_read_without_an_error(self) -> None:
        winreg = importlib.import_module("winreg")
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, files.LONG_PATHS_KEY) as key:
                on = winreg.QueryValueEx(key, "LongPathsEnabled")[0] == 1
        except OSError:
            on = False
        self.assertIs(files.long_paths(), on)

    def test_the_registry_is_read_where_microsoft_says(self) -> None:
        fake = self.registry(0)
        with mock.patch.object(sys, "platform", "win32"), mock.patch.dict(sys.modules, {"winreg": fake}):
            files.too_long(Path("C:/" + "a" * 300))
        fake.OpenKey.assert_called_once_with("HKLM", r"SYSTEM\CurrentControlSet\Control\FileSystem")
        fake.QueryValueEx.assert_called_once_with("key", "LongPathsEnabled")

    def test_with_long_paths_on_or_off_windows_nothing_is_too_long(self) -> None:
        long = Path("/" + "a" * 400)
        with mock.patch.object(sys, "platform", "win32"), mock.patch.dict(sys.modules, {"winreg": self.registry(1)}):
            self.assertIsNone(files.too_long(long))
        for platform in ("linux", "darwin"):
            with self.subTest(platform), mock.patch.object(sys, "platform", platform):
                self.assertIsNone(files.too_long(long))

    def test_a_role_too_long_for_windows_stops_before_its_folder_is_made(self) -> None:
        from rolecrawl import publish

        job = listing(co="A" * 60, title="B" * 60, verdict={"include": True, "rating": 4, "gaps": []}, pay_info={})
        with mock.patch.object(files, "too_long", return_value="too long") as check, self.assertRaises(SystemExit):
            publish.write_note(job, CFG)
        self.assertTrue(all(p.parent.parent == CFG["roles_dir"] for (p, *_), _ in check.call_args_list))
        self.assertFalse(any(CFG["roles_dir"].glob("A*")))

    def test_a_draft_too_long_for_windows_stops_before_any_research(self) -> None:
        from rolecrawl import draft

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "Acme, Engineer - Remote"
            folder.mkdir()
            files.write_text(folder / "Index.md", "---\ncompany: Acme\n---\n")
            for apps_dir, move in ((None, "the vault"), (Path(tmp) / "docs", "documents_dir")):
                cfg = CFG | {"roles_dir": Path(tmp), "apps_dir": apps_dir}
                with (
                    self.subTest(move),
                    mock.patch.object(draft, "preflight"),
                    mock.patch.object(files, "too_long", return_value="too long") as check,
                    mock.patch("rolecrawl.research.deep") as research,
                    self.assertRaises(SystemExit),
                ):
                    draft.draft(cfg, folder)
                research.assert_not_called()
                self.assertEqual({m for (_, m), _ in check.call_args_list}, {move})
                self.assertEqual(check.call_args.args[0].suffix, ".html")  # the letter, and the CV after it

    def test_a_draft_stops_when_only_putting_the_earlier_draft_in_the_bin_would_be_too_long(self) -> None:
        from rolecrawl import draft

        def deeper(path: Path, _move: str) -> str | None:
            return "too long" if ".bin" in path.parts else None

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "Acme, Engineer - Remote"
            folder.mkdir()
            files.write_text(folder / "Index.md", "---\ncompany: Acme\n---\n")
            with (
                mock.patch.object(draft, "preflight"),
                mock.patch.object(files, "too_long", side_effect=deeper),
                mock.patch("rolecrawl.research.deep") as research,
                self.assertRaises(files.PathTooLong),
            ):
                draft.draft(CFG | {"roles_dir": Path(tmp), "apps_dir": None}, folder)
            research.assert_not_called()

    def test_windows_counts_a_character_outside_the_basic_plane_as_two(self) -> None:
        emoji = Path("C:/" + "a" * 255 + "\U0001f680")  # 259 code points, 260 UTF-16 units
        with mock.patch.object(sys, "platform", "win32"), mock.patch.dict(sys.modules, {"winreg": self.registry(0)}):
            self.assertIn("is 260 characters long", files.too_long(emoji) or "")

    def test_a_run_writes_the_other_roles_and_tries_one_too_long_for_windows_again(self) -> None:
        from rolecrawl import run

        jobs = [listing(url=f"https://example.com/{n}", verdict={"decision": "include"}) for n in range(3)]
        written = Path("Index.md")

        def publish(job: dict[str, object], _cfg: object) -> Path:
            if job is jobs[1]:
                raise files.PathTooLong("too long")
            return written

        errors: list[dict[str, object]] = []
        with mock.patch.object(run, "publish", side_effect=publish), self.assertLogs("rolecrawl", "ERROR") as logs:
            self.assertEqual(run.publish_each(jobs, errors, CFG), [written, written])
        self.assertEqual(errors, [jobs[1]])
        self.assertEqual(run.decision(jobs[1]), "error")  # so remember_reviewed leaves it to be tried again
        self.assertIn("too long", logs.output[0])

    def test_a_run_writes_the_other_roles_when_the_system_refuses_one_and_stops_when_the_disk_is_full(self) -> None:
        from rolecrawl import run

        jobs = [listing(url=f"https://example.com/{n}", verdict={"decision": "include"}) for n in range(3)]
        written = Path("Index.md")
        for code, stops in ((errno.ENAMETOOLONG, False), (errno.EACCES, False), (errno.ENOSPC, True)):
            errors: list[dict[str, object]] = []
            refused = OSError(code, os.strerror(code), "/vault/Acme")
            with self.subTest(code), mock.patch.object(run, "publish", side_effect=[written, refused, written]):
                if stops:
                    with self.assertRaises(OSError):
                        run.publish_each(jobs, errors, CFG)
                    continue
                with self.assertLogs("rolecrawl", "ERROR") as logs:
                    self.assertEqual(run.publish_each(jobs, errors, CFG), [written, written])
                self.assertEqual(errors, [jobs[1]])
                self.assertIn(f"{jobs[1]['co']}, {jobs[1]['title']}: {os.strerror(code)}", logs.output[0])

    def test_a_card_too_long_for_windows_fails_at_once_with_the_reason(self) -> None:
        from rolecrawl import watch

        card = watch.Card("https://example.com/1", text="", company="", draft_when_added=False)
        path = r"C:\Users\Sam\Vault\Roles\Acme, Engineer\Application.md"
        stop = files.PathTooLong(f"{path} is 270 characters long")
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "Acme.md"
            stub.write_text("---\nstatus: Adding\n---\n", encoding="utf-8")
            with mock.patch("rolecrawl.add.add_advert", side_effect=stop), self.assertLogs("watch", "ERROR") as logs:
                self.assertEqual(watch.add_card(CFG, stub, card).ended, watch.ADD_FAILED)
            text = stub.read_text(encoding="utf-8")
        self.assertIn(path, "\n".join(logs.output))
        self.assertIn('status: "Add failed"', text)
        self.assertIn(f'why_failed: "{watch.TOO_LONG}"', text)


class EditableFiles(unittest.TestCase):
    """The prompts, reference lists and templates people edit, and config.toml."""

    def test_the_files_made_from_settings_are_up_to_date(self) -> None:
        import importlib.util

        spec = importlib.util.spec_from_file_location("build", files.ROOT / "scripts" / "build_reference.py")
        assert spec and spec.loader
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        hint = "run python3 scripts/build_reference.py"
        self.assertEqual(EXAMPLE.read_text(encoding="utf-8"), build.example_text(), hint)
        self.assertEqual((files.SHIPPED / "config.schema.json").read_text(encoding="utf-8"), build.schema_text(), hint)

    def test_config_toml_round_trips(self) -> None:
        from rolecrawl import settings

        good = files.read_toml(TEST_CONFIG)
        self.assertEqual(tomllib.loads(settings.to_toml(good)), good)
        tricky = good | {
            "doc_bans": [{"pattern": "\\[password\\]", "message": 'has "quotes"'}],
            "fx_to_usd": {"GBP": 1.3},
        }
        self.assertEqual(tomllib.loads(settings.to_toml(tricky)), tricky)

    def test_reference_lists_are_consistent(self) -> None:
        for name, c in places.COUNTRIES.items():
            with self.subTest(name):
                self.assertIn(c["currency"], places.CURRENCIES)
                self.assertIn(c["region"], places.REGIONS)
                self.assertTrue(c["places"])
        for code, pattern in places.SYMBOL_PATTERNS.items():
            re.compile(pattern)
            self.assertGreater(places.CURRENCIES[code]["usd"], 0)
        tools = files.reference("tools")["tools"]
        self.assertEqual(len(tools), len(set(tools)), "a tool is listed twice")
        self.assertTrue(calibrate.GAP_LABELS)

    def test_every_prompt_is_filled_in_completely(self) -> None:
        from rolecrawl import research, review

        with mock.patch("rolecrawl.llm.verdict", return_value={}) as verdict:
            review.review_one(listing(), CFG, "evidence")
        with (
            mock.patch.object(research, "config", return_value=CFG),
            mock.patch("rolecrawl.llm.research", return_value="") as asked,
            mock.patch("rolecrawl.llm.writing", return_value=DEEP_ANSWER) as wrote,
        ):
            research.ask("advert", "research", research.WEB_PROMPT)
            research.write_up(CFG, "Acme", "https://example.com/1", "advert", "evidence", {})
        sent = [verdict.call_args.args[0], asked.call_args.args[0], wrote.call_args.args[0]]
        for system in sent:
            self.assertNotIn("{{", system)
            self.assertNotIn("+++", system)  # the front matter isn't sent
        self.assertIn("Alex", sent[0])
        self.assertNotIn("Alex", sent[1])  # the web step of deep research is never told who you are
        self.assertIn("Alex", sent[2])

    def test_the_code_fills_every_placeholder_each_shipped_prompt_uses(self) -> None:
        from rolecrawl import reformat, research, review

        from . import test_draft

        supplied: dict[str, set[str]] = {}
        real = files.prompt

        def recorded(name: str, /, **values: str) -> str:
            supplied.setdefault(name, set()).update(values)
            return real(name, **values)

        with mock.patch.object(files, "prompt", side_effect=recorded):
            with mock.patch("rolecrawl.llm.verdict", return_value={}):
                review.review_one(listing(), CFG, "evidence")
                reformat.ask(CFG, reformat.Old.read(CFG["roles_dir"] / "Acme, Engineer - UK"))
            with (
                mock.patch.object(research, "config", return_value=CFG),
                mock.patch("rolecrawl.llm.research", return_value=""),
                mock.patch("rolecrawl.llm.writing", return_value=DEEP_ANSWER),
            ):
                research.ask("advert", "research", research.WEB_PROMPT)
                research.write_up(CFG, "Acme", "https://example.com/1", "advert", "evidence", {})
            whole = test_draft.WholeDraft("test_a_passing_draft_is_saved_recorded_and_moved_to_ready")
            whole.setUp()
            try:
                whole.run_draft([([], [])])
            finally:
                whole.doCleanups()
        shipped = sorted(p.stem for p in (files.SHIPPED / "prompts").glob("*.md"))
        self.assertEqual(sorted(supplied), shipped)  # the code sends every shipped prompt
        for name in shipped:
            with self.subTest(name):
                meta, body = files.prompt_file(name, shipped=True)
                declared = set(meta.get("placeholders", {}))
                self.assertLessEqual(set(files.PLACEHOLDER.findall(body)), declared)  # each one used is listed
                self.assertLessEqual(declared, supplied[name])  # and the code fills each one listed

    def test_an_unchanged_copy_of_every_shipped_prompt_has_no_problems(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"ROLECRAWL_HOME": tmp}):
            (Path(tmp) / "prompts").mkdir()
            for shipped in sorted((files.SHIPPED / "prompts").glob("*.md")):
                (Path(tmp) / "prompts" / shipped.name).write_text(shipped.read_text(encoding="utf-8"), encoding="utf-8")
                with self.subTest(shipped.stem):
                    self.assertEqual(files.prompt_problems(shipped.stem), [])

    def test_a_prompt_typo_stops_with_a_clear_message(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"ROLECRAWL_HOME": tmp}):
            (Path(tmp) / "prompts").mkdir()
            mine = Path(tmp) / "prompts" / "research.md"
            mine.write_text('+++\n[placeholders]\nname = "your name"\n+++\nHello {{nmae}}.\n', encoding="utf-8")
            with self.assertRaises(SystemExit) as stop:
                files.prompt("research", name="Alex")
            self.assertIn("nmae", str(stop.exception))
            mine.write_text('+++\n[placeholders]\nname = "your name"\n+++\nHello {{ name }}.\n', encoding="utf-8")
            self.assertEqual(files.prompt("research", name="Alex"), "Hello Alex.\n")  # your copy wins
            self.assertEqual(files.overrides(), ["prompts/research.md"])
            self.assertEqual(files.prompt_problems("research"), [])
            mine.write_text(
                '+++\n[placeholders]\nname = "x"\nhobby = "y"\n+++\n{{name}} {{hobby}} {{nmae}}\n', encoding="utf-8"
            )
            found = files.prompt_problems("research")
            self.assertEqual(len(found), 2, found)  # {{nmae}} isn't listed, and nothing fills hobby

    def test_init_changes_only_the_lines_it_must(self) -> None:
        text = '# my note\nmaster_cv = "/old"\n\n# Your pitch.\n# elevator_pitch = ""\n'
        out = files.set_toml(text, {"master_cv": "/new", "elevator_pitch": "I build.", "right_to_work": "Irish"})
        assert out is not None
        self.assertIn("# my note", out)
        self.assertEqual(
            tomllib.loads(out), {"master_cv": "/new", "elevator_pitch": "I build.", "right_to_work": "Irish"}
        )

    def test_a_long_answer_fills_in_the_commented_out_setting_not_a_second_one(self) -> None:
        many = [f"a fairly long interest, number {n}" for n in range(6)]
        self.assertIn("\n", files.toml_value(many))  # long enough to be written over several lines
        text = '# Interests.\n# personal_interests = []\n\n# Values.\n# personal_values = [\n#   "x",\n# ]\nlocale = "en-GB"\n'
        out = files.set_toml(text, {"personal_interests": many, "personal_values": many})
        assert out is not None
        self.assertEqual(tomllib.loads(out), {"personal_interests": many, "personal_values": many, "locale": "en-GB"})
        self.assertNotIn("Added by", out)  # nothing appended at the end
        self.assertLess(out.index("personal_interests ="), out.index("# Values."))  # where it was commented out
        self.assertNotIn("# personal_", out)

    def test_a_setting_over_several_lines_is_replaced_where_it_is(self) -> None:
        text = '# Mine.\ntitle_exclude = [\n  "intern",\n  "lead",\n]\nlocale = "en-GB"\n'
        out = files.set_toml(text, {"title_exclude": ["x"]})
        assert out is not None
        self.assertEqual(tomllib.loads(out), {"title_exclude": ["x"], "locale": "en-GB"})
        self.assertTrue(out.startswith("# Mine.\ntitle_exclude = "))
        self.assertIsNone(files.set_toml('title_exclude = [\n  "intern",\n', {"title_exclude": ["x"]}))  # never closed

    def test_an_old_config_json_moves_to_config_toml(self) -> None:
        from rolecrawl import init

        good = files.read_toml(TEST_CONFIG) | {"_about": "a note", "documents_dir": ""}
        with tempfile.TemporaryDirectory() as tmp:
            old, new = Path(tmp) / "config.json", Path(tmp) / "home" / "config.toml"
            old.write_text(json.dumps(good | {"master_cv": ""}), encoding="utf-8")
            with (
                mock.patch.object(init, "LEGACY_CONFIG", old),
                mock.patch("rolecrawl.settings_file.config_path", return_value=new),
                mock.patch.dict(os.environ, {}, clear=False),
                mock.patch("builtins.print"),
            ):
                os.environ.pop("ROLECRAWL_CONFIG", None)
                _, existed, _ = init.your_settings(True)
            self.assertTrue(existed)
            self.assertFalse(old.exists())
            self.assertEqual(len(list(Path(tmp).glob("config.json.*.bak"))), 1)
            moved = files.read_toml(new)
            self.assertNotIn("_about", moved)
            self.assertEqual(moved["applicant_name"], good["applicant_name"])


class ReadingToml(unittest.TestCase):
    def mistake(self, text: str) -> str:
        """What is said of a mistake in config.toml, after the file's name."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text(text, encoding="utf-8")
            with self.assertRaises(SystemExit) as stop:
                files.read_toml(path)
            said = str(stop.exception.code)
            self.assertTrue(said.startswith(f"{ui.short(path)} has a mistake "), said)
        return said.removeprefix(f"{ui.short(path)} has a mistake ")

    def test_a_mistake_in_toml_is_named_with_its_line_and_how_to_mend_it_and_never_quoted(self) -> None:
        not_a_value = (
            "the value is missing or miswritten. Text goes in straight quotes, and yes or no is true or false."
        )
        no_quote = "a text has no closing quote."
        backslash = "a text in double quotes has a backslash. Put that text in single quotes instead."
        more = "there is more after the value. A number has no commas or spaces in it, as in 60000."
        for text, says in (
            ('a = 1\nname = "Zoe\n', f"on line 2: {no_quote}"),
            ('a = 1\nname = "Zoe', f"on line 2: {no_quote}"),  # with no line break at its end
            ("a = 1\nname = 'Zoe'\ntown = 'York\nb = 'x'\n", f"on line 3: {no_quote}"),
            ("a = 1\ntown = 'York\nb = 2\nc = 3", f"in the setting that starts on line 2: {no_quote}"),
            ("remote = Yes\n", f"on line 1: {not_a_value}"),
            ("salary_floor =\n", f"on line 1: {not_a_value}"),
            ("salary_floor = 60,000\n", f"on line 1: {more}"),
            ('vault = "C:\\Users\\Zoe"\n', f"on line 1: {backslash}"),
            ('outside_field = ["qa \\d"]\n', f"on line 1: {backslash}"),
            ("salary_floor 60000\n", "on line 1: there is no equals sign after the setting's name."),
            ("a = 1\n= 60000\n", "on line 2: the line does not start with a setting's name."),
            ("[my_table\n", "on line 1: a name in square brackets has no closing bracket."),
            ('name = "Zoe\x01"\n', "on line 1. Check the quotes, commas and brackets there."),
        ):
            with self.subTest(text):
                self.assertEqual(self.mistake(text), says)

    def test_a_list_left_open_is_blamed_where_it_starts_and_not_the_right_setting_after_it(self) -> None:
        lacks = "a closing bracket, a comma or a quote."
        for text, says in (
            ('towns = ["Leeds" "York"]\n', f"on line 1: the list there lacks {lacks}"),
            ("towns = [Leeds, York]\n", f"on line 1: the list there lacks {lacks}"),
            ('a = 1\ntowns = ["Leeds",', f"on line 2: the list there lacks {lacks}"),
            (
                'a = 1\n\n# Towns\ntowns = [\n  "Leeds",\n  "York",\n\nremote = true\n',
                f"in the list that starts on line 4: it lacks {lacks} That was noticed on line 8.",
            ),
            (
                'towns = ["Leeds",\n  "York"\nremote = true\n',
                f"in the list that starts on line 1: it lacks {lacks} That was noticed on line 3.",
            ),
            (
                'towns = [\n  "Leeds"\n  "York",\n]\n',
                f"in the list that starts on line 1: it lacks {lacks} That was noticed on line 3.",
            ),
        ):
            with self.subTest(text):
                self.assertEqual(self.mistake(text), says)

    def test_a_setting_that_is_there_twice_is_said_so_whatever_its_shape(self) -> None:
        for text, where in (
            ("a = 1\na = 2\n", "on line 2"),
            ('towns = ["Leeds"]\ntowns = [\n  "York",\n]\nb = 2\n', "on lines 2 to 4"),
            ("[pay]\na = 1\n[pay]\nb = 1\n", "on line 3"),
            ("a = { b = 1, b = 2 }\n", "on line 1"),
            ("a = { b = 1 }\n[a.c]\nd = 1\n", "on line 2"),
            ("[a.b]\nc = 1\n[a]\nb.d = 2\n", "on line 4"),
        ):
            with self.subTest(text):
                self.assertEqual(self.mistake(text), f"{where}: a setting is there twice. Keep one of them.")

    def test_a_text_of_tomllibs_that_is_new_here_is_never_passed_on(self) -> None:
        new = tomllib.TOMLDecodeError("Zoe earns 60000 (at line 2, column 5)")
        with mock.patch.object(tomllib, "loads", side_effect=[new, {}]):
            self.assertEqual(self.mistake("a = 1\nb = 2\n"), "on line 2. Check the quotes, commas and brackets there.")

    def test_a_mistake_at_the_top_of_a_prompt_is_named_by_its_line_in_the_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "review.md"
            for front, says in (
                ("# mine\nowner = Yes", "has a mistake on line 3: the value is missing or miswritten."),
                ('# mine\nowner = "me', "has a mistake on line 3: a text has no closing quote."),
                ('a = 1\ntowns = [\n"x",\nb = 2', "has a mistake in the list that starts on line 3: it lacks"),
            ):
                path.write_text(f"+++\n{front}\n+++\nHello\n", encoding="utf-8")
                with (
                    self.subTest(front),
                    mock.patch.object(files, "find", return_value=path),
                    self.assertRaises(SystemExit) as stop,
                ):
                    files.prompt_file("review")
                self.assertIn(says, str(stop.exception.code))

    def test_a_file_that_is_not_utf_8_stops_naming_the_file(self) -> None:
        import tempfile
        from pathlib import Path

        from rolecrawl import files

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_bytes('name = "Zo\u00eb"\n'.encode("latin-1"))
            with self.assertRaises(SystemExit) as stop:
                files.read_toml(path)
        self.assertIsInstance(stop.exception.code, str)  # a message for you, not the crash report
        self.assertIn("UTF-8", str(stop.exception.code))


class YourOwnList(unittest.TestCase):
    """Your copy of a list in data/ is read as a command starts, so a part it lacks is told before any work is done."""

    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.folder / "data").mkdir()

    def copy(self, name: str, text: str) -> str:
        """Your copy of a list with this in it, and nothing else: its path as a message names it."""
        for old in (self.folder / "data").iterdir():
            old.unlink()
        path = self.folder / f"data/{name}.toml"
        files.write_text(path, text)
        return ui.short(path)

    def test_init_stops_naming_your_copy_and_each_part_that_it_lacks(self) -> None:
        for name, text, lacks in (
            ("gap-labels", '[gaps]\nseniority = ["senior*"]\n', "no [same_tool]"),
            ("hosts", "default_gap = 1\n[feeds]\n", "no line for max_gap and no [gaps]"),
            ("market-pay", 'country = "GB"\ncurrency = "GBP"\nmin_salaries = 9\n', "no [[pages]]"),
            ("places", "anywhere = []\n[currencies]\n[countries]\n", "no [regions]"),
            ("tools", 'also_words = ["Swift"]\n', "no line for tools"),
        ):
            with self.subTest(name):
                mine = self.copy(name, text)
                done = subprocess.run(
                    [sys.executable, "-m", "rolecrawl", "init", "--help"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                    env=os.environ | {"ROLECRAWL_HOME": str(self.folder), "PYTHONPATH": str(files.SHIPPED.parent)},
                )
                self.assertEqual(done.returncode, 1)
                self.assertIn(f"{mine} has {lacks}. Write", done.stderr)
                self.assertNotIn("a bug", done.stderr)

    def test_a_part_in_another_form_is_named_with_the_form_it_needs(self) -> None:
        pay = 'country = "GB"\ncurrency = "GBP"\nmin_salaries = 9\n'
        with mock.patch.object(files, "user_dir", return_value=self.folder):
            for name, text, says in (
                ("gap-labels", 'gaps = ["senior*"]\n[same_tool]\n', "gaps as a list in place of [gaps]"),
                ("gap-labels", "gaps = []\n[same_tool]\n", "gaps as a list in place of [gaps]"),
                ("market-pay", f'{pay}[pages]\npage = "nurse"\n', "[pages] in place of [[pages]]"),
                (
                    "market-pay",
                    pay.replace('"GB"', '["GB"]') + "pages = []\n",
                    "country as a list in place of country as one value",
                ),
                (
                    "places",
                    'languages = ["en-ZA"]\nanywhere = []\n[regions]\n[currencies]\n[countries]\n',
                    "languages as a list in place of [languages]",
                ),
                ("tools", 'tools = "Rust"\n', "tools as one value in place of tools as a list"),
            ):
                mine = self.copy(name, text)
                with self.subTest(text), self.assertRaises(SystemExit) as stop:
                    files.reference(name)
                self.assertEqual(
                    stop.exception.code,
                    f"{mine} has {says}. Write it as in {ui.short(files.SHIPPED / 'data' / name)}.toml, or delete "
                    "your copy to use that file instead.",
                )

    def test_an_entry_in_another_form_or_without_a_line_that_each_needs_is_named(self) -> None:
        kenya = files.read_toml(files.SHIPPED / "data/places.toml")["countries"]["Ireland"] | {"places": ["Kenya"]}
        needed = "anywhere = []\n[regions]\n"
        with mock.patch.object(files, "user_dir", return_value=self.folder):
            for name, text, says in (
                (
                    "gap-labels",
                    "[gaps]\nsalary = 5\n[same_tool]\n",
                    "gaps.salary as one value in place of gaps.salary as a list",
                ),
                ("gap-labels", '[gaps]\n"low pay" = 5\n[same_tool]\n', 'gaps."low pay" as one value in place of'),
                (
                    "places",
                    f'{needed}[currencies]\n[countries]\nKenya = "KE"\n',
                    "countries.Kenya as one value in place of [countries.Kenya]",
                ),
                *(
                    (
                        "places",
                        f"{needed}[currencies]\n[countries.Kenya]\n"
                        + "".join(f"{k} = {files.toml_value(v)}\n" for k, v in kenya.items() if k != lacks),
                        f"no line for {lacks} in [countries.Kenya]",
                    )
                    for lacks in files.IN_EACH["countries"]
                ),
                (
                    "places",
                    f"{needed}[countries]\n[currencies.KES]\nusd = 0.01\n",
                    "no line for pattern and symbol in [currencies.KES]",
                ),
                (
                    "places",
                    f"{needed}[countries]\n[currencies.KES]\npattern = 'KSh'\nsymbol = 5\nusd = '0.01'\n",
                    "symbol that is no text and usd that is no number in [currencies.KES]",
                ),
                *(
                    (
                        "places",
                        f"{needed}[currencies]\n[countries.Kenya]\n"
                        + "".join(f"{k} = {files.toml_value(v)}\n" for k, v in (kenya | {"places": odd}).items()),
                        "places that is no list of texts in [countries.Kenya]",
                    )
                    for odd in ("Kenya", 5, [5])
                ),
            ):
                mine = self.copy(name, text)
                with self.subTest(says), self.assertRaises(SystemExit) as stop:
                    files.reference(name)
                self.assertIn(f"{mine} has {says}", str(stop.exception.code))
            self.copy("gap-labels", '[gaps]\nsalary = []\n"low pay" = "low pay"\n[same_tool]\n')
            self.assertEqual(files.reference("gap-labels")["gaps"], {"salary": [], "low pay": "low pay"})
            self.copy("hosts", 'default_gap = 1\nmax_gap = 9\n[gaps]\n"acme.example" = "2"\n[feeds]\n')
            self.assertEqual(files.reference("hosts")["gaps"], {"acme.example": "2"})  # read as a number, as before

    def test_a_currency_that_no_figure_can_be_looked_for_with_is_named(self) -> None:
        """By the same verdict as figures.py gives, where it would stop every command as a fault in rolecrawl."""
        no_code, no_pattern = "code that is not letters alone", "pattern that is no regular expression"
        for code, pattern, wrong in (
            ("KES", "KSh", ""),
            ("KES", r"KSh\(|(?<![A-Za-z])K\$", ""),
            ("KES", "KSh(", no_pattern),
            ("KES", "KSh)|(", no_pattern),
            ("KES", "[]", no_pattern),
            ("KES", "(?i)ksh", no_pattern),  # right by itself, and wrong inside another
            ("KES", "(?P<sign>KSh)", no_pattern),
            ("KES", "KSh{99999999999}", no_pattern),
            ("K$", "KSh", no_code),
            ("2KE", "KSh", no_code),
        ):
            currency = f"[currencies.{files.toml_key(code)}]"
            text = f"{currency}\npattern = {files.toml_value(pattern)}\nsymbol = 'KSh'\nusd = 0.01\n"
            with self.subTest(code=code, pattern=pattern):
                with mock.patch.object(files, "user_dir", return_value=self.folder):
                    mine = self.copy("places", f"anywhere = []\n[regions]\n[countries]\n{text}")
                    (said,) = files.list_problems("places") or [""]
                self.assertIn(f"{mine} has a {wrong} in {currency}. Write it as in " if wrong else "", said)
                self.assertEqual(bool(said), bool(wrong))
                if not wrong:
                    figures._pattern({code: pattern})
                elif pattern != "KSh)|(":  # which goes in, and changes what the rest of it finds
                    self.assertRaises((re.error, OverflowError), figures._pattern, {code: pattern})

    def test_a_number_that_is_none_and_an_entry_that_lacks_a_line_are_named(self) -> None:
        hosts, pay_of = (
            (files.SHIPPED / f"data/{name}.toml").read_text(encoding="utf-8") for name in ("hosts", "market-pay")
        )
        for name, text, old, new, wrong in (
            ("hosts", hosts, "default_gap = 0.25", 'default_gap = "a quarter"', "default_gap that is no number"),
            ("hosts", hosts, "max_gap = 10", "max_gap = -1", "max_gap that is no number"),
            ("hosts", hosts, "discover_gap = 1.0", "discover_gap = inf", "discover_gap that is no number"),
            ("hosts", hosts, "min_hours = 6", 'min_hours = "six"', "feeds.min_hours that is no number"),
            ("hosts", hosts, '"api.lever.co" = 1.0', '"api.lever.co" = "x"', 'gaps."api.lever.co" that is no number'),
            (
                "hosts",
                hosts,
                'path = "/api/remote-jobs"',
                "",
                "no right line for path in an entry of [[documented_apis]]",
            ),
            ("market-pay", pay_of, "min_salaries = 20", 'min_salaries = "x"', "min_salaries that is no number"),
            ("market-pay", pay_of, 'page = "react developer"', "", "no right line for page in an entry of [[pages]]"),
            (
                "market-pay",
                pay_of,
                'titles = ["full stack"]',
                "titles = 3",
                "no right line for titles in an entry of [[pages]]",
            ),
            (
                "hosts",
                hosts,
                "default_gap = 0.25",
                'default_gap = "0.5"',
                "",
            ),  # a text that holds one is read, as before
            ("market-pay", pay_of, "min_salaries = 20", 'min_salaries = "5"', ""),
            ("hosts", hosts, 'terms = "https://himalayas.app/api"', "", ""),  # it is there for people alone
        ):
            self.assertIn(old, text)
            with self.subTest(new or old), mock.patch.object(files, "user_dir", return_value=self.folder):
                mine = self.copy(name, text.replace(old, new, 1))
                (said,) = files.list_problems(name) or [""]
                self.assertTrue(said.startswith(f"{mine} has {wrong}. Write it as in ") if wrong else not said, said)

    def test_a_language_that_no_date_can_be_written_in_is_named(self) -> None:
        """By the same verdict as places.long_date gives, where it would stop a letter that is paid for."""
        months = [f"month {n}" for n in range(1, 13)]
        welsh = {"form": "{day} {month} {year}", "months": months}
        right, stops, odd = "a date", "a stop", "no date, and no stop"
        for name, entry, gives in (
            ("cy", welsh, right),
            ("cy-GB", {"form": "{month} {day}"}, right),  # with the months of cy
            ("CY-gb", {"form": "{month} {day}"}, right),
            ("br", {"form": "{day} {month}"}, stops),
            ("br-FR", {"form": "{month} {day}"}, stops),
            ("br", {"months": months}, stops),
            ("br", welsh | {"months": months[:11]}, stops),
            ("br", welsh | {"form": "{day} {mois}"}, stops),
            ("br", welsh | {"form": "{day} {month"}, stops),
            ("br", welsh | {"months": "month by month"}, odd),
            ("br", welsh | {"months": [*months[:11], 12]}, odd),
        ):
            dates: dict[str, dict[str, Any]] = {"cy": welsh} | {name: entry}
            lines = [(f"dates.{code}", said) for code, said in dates.items()]
            text = "".join(
                f"[{at}]\n" + "".join(f"{k} = {files.toml_value(v)}\n" for k, v in said.items()) for at, said in lines
            )
            with self.subTest(name=name, entry=entry):
                with mock.patch.object(files, "user_dir", return_value=self.folder):
                    mine = self.copy("places", f"anywhere = []\n[regions]\n[currencies]\n[countries]\n{text}")
                    (said_of,) = files.list_problems("places") or [""]
                wrong = f"{mine} has a form or months that give no date in [dates.{name}]. Write it as in "
                self.assertTrue(said_of.startswith(wrong) if gives != right else not said_of, said_of)
                with mock.patch.object(places, "DATES", dates):
                    if gives == stops:
                        self.assertRaises((LookupError, ValueError), places.long_date, date(2026, 12, 26), name)
                    elif gives == right:
                        self.assertIn("month 12", places.long_date(date(2026, 12, 26), name))

    def test_the_lists_are_those_that_the_code_reads(self) -> None:
        code = "\n".join(path.read_text(encoding="utf-8") for path in files.SHIPPED.glob("*.py"))
        self.assertEqual(set(re.findall(r'files\.reference\("([^"]+)"\)', code)), set(files.LISTS))
        for name in files.LISTS:
            self.assertTrue((files.SHIPPED / f"data/{name}.toml").is_file(), name)

    def test_every_part_and_line_that_is_needed_is_in_the_list_that_ships(self) -> None:
        for name, parts in files.NEEDED.items():
            shipped = files.read_toml(files.SHIPPED / f"data/{name}.toml")
            with self.subTest(name):
                self.assertLessEqual(set(parts), shipped.keys())
            for part in files.IN_EACH.keys() & shipped.keys():
                for entry in shipped[part].values() if isinstance(shipped[part], dict) else shipped[part]:
                    self.assertLessEqual(set(files.IN_EACH[part]), entry.keys())

    def test_a_part_with_nothing_in_it_is_enough_and_an_older_copy_is_still_read(self) -> None:
        with mock.patch.object(files, "user_dir", return_value=self.folder):
            self.copy("gap-labels", "[gaps]\n[same_tool]\n")
            self.assertEqual(files.reference("gap-labels"), {"gaps": {}, "same_tool": {}})
            self.copy("tools", "tools = []\n")  # from before also_words
            self.assertEqual(files.reference("tools"), {"tools": []})
            self.copy("models", "[models]\n")  # from when only Claude had prices
            self.assertEqual(files.reference("models"), {"models": {}})

    def test_a_command_can_go_on_without_a_list_that_has_a_mistake_and_keeps_your_other_ones(self) -> None:
        shipped = files.reference("tools")
        with mock.patch.object(files, "user_dir", return_value=self.folder), mock.patch.dict(files.left_out):
            mine = self.copy("tools", 'tools = "Rust"\n')
            files.write_text(self.folder / "data/gap-labels.toml", "[gaps]\n[same_tool]\n")
            files.leave_out_mistaken_lists()
            self.assertEqual(files.reference("tools"), shipped)
            self.assertEqual(files.reference("gap-labels"), {"gaps": {}, "same_tool": {}})
            (said,) = files.list_problems("tools")  # it is still named
            self.assertTrue(said.startswith(f"{mine} has tools as one value"), said)

    def test_a_list_that_your_account_cannot_read_is_named_too(self) -> None:
        with mock.patch.object(files, "user_dir", return_value=self.folder), mock.patch.dict(files.left_out):
            mine = self.copy("tools", "tools = []\n")
            with mock.patch.object(files, "read_text", side_effect=PermissionError(13, "Permission denied")):
                files.leave_out_mistaken_lists()
            self.assertEqual(files.left_out, {"tools": f"{mine} cannot be read: Permission denied"})

    def test_the_shipped_file_is_used_only_when_you_have_no_copy_and_never_when_yours_cannot_be_reached(self) -> None:
        shipped = files.SHIPPED / "data/tools.toml"
        with mock.patch.object(files, "user_dir", return_value=self.folder):
            self.assertEqual(files.find("data/tools.toml"), shipped)  # no such file
            (self.folder / "templates").write_text("a file", encoding="utf-8")
            self.assertEqual(
                files.find("templates/look.css"), files.SHIPPED / "templates/look.css"
            )  # nor such a folder
            for away in (
                OSError(5, "Input/output error"),
                OSError(116, "Stale file handle"),
                TimeoutError(110, "Timed out"),
            ):
                with self.subTest(away), mock.patch.object(Path, "stat", side_effect=away):
                    said = f"data cannot be opened: {away.strerror}. Check the drive or the link that it is on."
                    with self.assertRaisesRegex(SystemExit, re.escape(said)):
                        files.find("data/tools.toml")

    def test_a_folder_that_your_account_cannot_open_is_named_once_and_none_of_its_lists(self) -> None:
        self.copy("tools", "tools = []\n")
        said = f"{ui.short(self.folder / 'data')} cannot be opened: Permission denied. Give your account access to that"
        with (
            mock.patch.object(files, "user_dir", return_value=self.folder),
            mock.patch.dict(files.left_out),
            mock.patch.object(files, "_lent", set()),
            mock.patch.object(Path, "stat", side_effect=PermissionError(13, "Permission denied")),
        ):
            with self.assertRaises(SystemExit) as stop:  # and the shipped list is never used without a word
                files.reference("tools")
            self.assertEqual(str(stop.exception), f"{said} folder.")
            files.leave_out_mistaken_lists()
            self.assertEqual(files.left_out.keys(), set(files.LISTS))
            for name in ("places", "tools"):
                files.reference(name)
            self.assertEqual(files.put_back_lists(), {"places": f"{said} folder."})

    def test_a_list_is_left_out_by_the_name_it_is_opened_with_and_not_by_that_in_its_folder(self) -> None:
        def on_macos_or_windows(relative: str) -> Path:
            """files.find where Tools.toml is opened as tools.toml too."""
            mine = self.folder / relative
            return next((p for p in mine.parent.glob("*") if p.name.lower() == mine.name), files.SHIPPED / relative)

        with mock.patch.object(files, "user_dir", return_value=self.folder), mock.patch.dict(files.left_out):
            self.copy("Tools", 'tools = "Rust"\n')
            with mock.patch.object(files, "find", on_macos_or_windows):
                files.leave_out_mistaken_lists()
                self.assertEqual(files.reference("tools"), files.read_toml(files.SHIPPED / "data/tools.toml"))
            self.assertEqual(list(files.left_out), ["tools"])


class ByteOrderMark(unittest.TestCase):
    """Windows PowerShell 5 and older Notepads begin a UTF-8 file with a mark that nobody can see."""

    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def marked(self, name: str, text: str) -> Path:
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(f"\ufeff{text}".encode())
        return path

    def test_a_file_you_edit_is_read_as_it_is_without_the_mark(self) -> None:
        self.assertEqual(files.read_toml(self.marked("config.toml", "salary_floor = 1\n")), {"salary_floor": 1})
        evidence = self.marked("Evidence.md", "# Evidence\n")
        self.assertEqual(evidence_file.read_evidence(evidence), "# Evidence\n")
        guide, cv = self.marked("voice.md", "Plain words."), self.marked("cv.html", "<html>")
        self.assertIn(">\nPlain words.\n<", draft.guides({"writing_guides": [str(guide)]}))
        self.assertEqual(master_cv.master_html({"master_cv_path": str(cv)}), "<html>")
        self.assertEqual(add.pasted(str(self.marked("advert.txt", "Data engineer\n"))), "Data engineer\n")

    def test_your_own_copy_of_a_prompt_or_a_list_is_read(self) -> None:
        shipped = (files.SHIPPED / "prompts/review.md").read_text(encoding="utf-8")
        self.marked("prompts/review.md", shipped)
        self.marked("data/models.toml", "a = 1\n")
        self.marked("companies.json", "[]")
        with (
            mock.patch.object(files, "user_dir", return_value=self.folder),
            mock.patch.object(saved_files, "saved", return_value=self.folder / "companies.json"),
        ):
            self.assertEqual(files.prompt_file("review"), files.prompt_file("review", shipped=True))
            self.assertEqual(files.reference("models"), {"a": 1})
            self.assertEqual(saved_files.load_state("companies.json", None), [])

    def test_setup_changes_such_a_file_and_never_sets_a_setting_twice(self) -> None:
        path = self.marked("config.toml", "salary_floor = 1\n")
        with contextlib.redirect_stdout(io.StringIO()):
            init.update(path, {}, {"salary_floor": 2})
        self.assertEqual(path.read_text(encoding="utf-8"), "salary_floor = 2\n")
        path = self.marked("config.toml", "#:schema old.json\nsalary_floor = 1\n")
        with contextlib.redirect_stdout(io.StringIO()):
            init.point_schema(path)
        self.assertEqual(path.read_text(encoding="utf-8"), f"#:schema {init.SCHEMA}\nsalary_floor = 1\n")


class InTheContainer(unittest.TestCase):
    """What is the server's there, and what goes with the container."""

    MOUNTED = (
        "700 650 0:61 / / rw - overlay overlay rw\n"
        "701 700 0:62 / /proc rw - proc proc rw\n"
        "702 700 0:61 /srv/data /data rw - overlay overlay rw\n"  # on the image's own disk, which ismount misses
        "703 700 8:1 /home/jo/My\\040vault /vault/My\\040vault rw - ext4 /dev/sda1 rw\n"
    )

    @posix_only("the container is Linux, and its paths are")
    def test_only_what_is_in_a_folder_of_the_server_stays(self) -> None:
        with mock.patch.object(Path, "read_text", return_value=self.MOUNTED):
            stays = {p: files.shared_with_server(Path(p)) for p in ("/data", "/data/a/b", "/vault/My vault/Work")}
            goes = {
                p: files.shared_with_server(Path(p)) for p in ("/", "/vault", "/home/rolecrawl", "/proc/1", "/database")
            }
        self.assertEqual(set(stays.values()), {True}, stays)
        self.assertEqual(set(goes.values()), {False}, goes)

    def test_without_linux_s_list_the_folders_are_those_of_compose_yaml(self) -> None:
        with mock.patch.object(Path, "read_text", side_effect=FileNotFoundError):
            self.assertEqual(files.mounts(), set(files.ON_SERVER))
        text = (files.ROOT / "deploy" / "compose.yaml").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"(?m)^ +- .+:(/\w+)(?: #.*)?$", text)), set(files.ON_SERVER))


class HeldFiles(unittest.TestCase):
    """A rename another program's open file refuses for a moment is tried again (decision 0012)."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src, self.dst = Path(tmp.name) / "new", Path(tmp.name) / "old"
        self.src.write_text("new", encoding="utf-8")
        self.dst.write_text("old", encoding="utf-8")

    def test_a_rename_refused_for_a_moment_is_tried_again_and_succeeds(self) -> None:
        with held_files(2) as clock:
            files.replace(self.src, self.dst)
        self.assertEqual(self.dst.read_text(encoding="utf-8"), "new")
        self.assertFalse(self.src.exists())
        self.assertEqual(clock.slept, [files.REPLACE_POLL] * 2)

    def test_a_rename_refused_for_good_raises_the_error_once_the_wait_is_over(self) -> None:
        with held_files(None) as clock, self.assertRaises(PermissionError) as stop:
            files.replace(self.src, self.dst)
        self.assertEqual(stop.exception.filename, str(self.src))
        self.assertEqual(stop.exception.errno, 13)
        self.assertGreaterEqual(clock.now, files.REPLACE_WAIT)
        self.assertLess(clock.now, files.REPLACE_WAIT + files.REPLACE_POLL)
        self.assertEqual(
            (self.src.read_text(encoding="utf-8"), self.dst.read_text(encoding="utf-8")), ("new", "old")
        )  # nothing half moved

    def test_off_windows_a_refused_rename_is_a_real_error_raised_at_once(self) -> None:
        with held_files(None, windows=False) as clock, self.assertRaises(PermissionError):
            files.replace(self.src, self.dst)
        self.assertEqual(clock.slept, [])

    def test_any_other_error_is_raised_at_once_without_waiting(self) -> None:
        with held_files(0) as clock, self.assertRaises(FileNotFoundError):
            files.replace(self.src.with_name("missing"), self.dst)
        self.assertEqual(clock.slept, [])

    def test_saved_state_is_written_through_the_retrying_rename(self) -> None:
        own_state_folder(self)
        with held_files(1) as clock:
            saved_files.save_state("calibration.json", {"a": 1})
        self.assertEqual(saved_files.load_state("calibration.json", None), {"a": 1})
        self.assertEqual(clock.slept, [files.REPLACE_POLL])

    @windows_only("only Windows refuses a held file")
    def test_a_file_another_process_holds_open_is_replaced_once_it_lets_go(self) -> None:
        hold = "import sys, time\nf = open(sys.argv[1], encoding='utf-8')\nprint('held', flush=True)\ntime.sleep(0.5)\nf.close()\n"
        child = subprocess.Popen(
            [sys.executable, "-c", hold, str(self.dst)],
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert child.stdout is not None
        self.addCleanup(child.stdout.close)
        self.addCleanup(child.wait)
        self.assertEqual(child.stdout.readline().strip(), "held")
        files.replace(self.src, self.dst)
        self.assertEqual(self.dst.read_text(encoding="utf-8"), "new")


def old_folder_name_rule(text: str) -> str:
    """How roles.folder_name made a name safe before files.safe_name, kept to check names already made."""
    return re.sub(r"\s{2,}", " ", re.sub(r'[\\/:*?"<>|#^\[\]]', "", text))[:120].strip().rstrip(". ")


class SafeNames(unittest.TestCase):
    """One rule for every file or folder name built from a company, a title or your name."""

    def test_every_character_a_system_or_obsidian_refuses_is_removed(self) -> None:
        spaces = "\t\n\v\f\r"  # these become a space instead, so the words either side stay apart
        for char in [chr(c) for c in range(32) if chr(c) not in spaces] + list('<>:"/\\|?*#^[]'):
            with self.subTest(repr(char)):
                self.assertEqual(files.safe_name(f"Acme{char}Labs"), "AcmeLabs")
        for char in spaces:
            with self.subTest(repr(char)):
                self.assertEqual(files.safe_name(f"Senior{char}Engineer"), "Senior Engineer")
                self.assertEqual(files.safe_name(f"Senior {char} Engineer"), "Senior Engineer")

    def test_two_percent_signs_which_obsidian_reads_as_a_comment_are_removed_and_one_is_kept(self) -> None:
        self.assertEqual(files.safe_name("Acme %%Labs%%, 100% Remote"), "Acme Labs, 100% Remote")
        self.assertEqual(files.safe_name("Acme%%%Labs"), "AcmeLabs")
        self.assertEqual(files.safe_name("Acme %#% Labs"), "Acme Labs")  # never two signs left by what was between

    def test_spaces_left_behind_are_closed_up_and_the_end_is_trimmed(self) -> None:
        self.assertEqual(files.safe_name("Next.js / TypeScript"), "Next.js TypeScript")
        self.assertEqual(files.safe_name("Acme Ltd. "), "Acme Ltd")
        long = files.safe_name("Engineer" + " x" * 60 + " .tail")
        self.assertLessEqual(len(long), 120)
        self.assertEqual(long, long.rstrip(". "))
        self.assertEqual(files.safe_name("a" * 50, limit=10), "a" * 10)

    def test_a_reserved_device_name_gets_an_underscore_in_any_case_and_with_any_extension(self) -> None:
        for reserved in sorted(files.RESERVED):
            for name, safe in (
                (reserved, f"{reserved}_"),
                (reserved.lower(), f"{reserved.lower()}_"),
                (f"{reserved}.txt", f"{reserved}_.txt"),
                (f"{reserved}.tar.gz", f"{reserved}_.tar.gz"),
                (f"{reserved} .md", f"{reserved} _.md"),
            ):
                with self.subTest(name):
                    self.assertEqual(files.safe_name(name), safe)

    def test_a_name_that_only_starts_like_a_device_is_left_alone(self) -> None:
        for name in ("CONSOLE", "Nullable.md", "COM10", "LPT", "Aux Labs", "Con Edison, Engineer - UK"):
            with self.subTest(name):
                self.assertEqual(files.safe_name(name), name)

    def test_the_start_of_a_name_is_looked_for_as_safe_name_writes_it(self) -> None:
        for name in ("Alex Example", "Aux. Smith", "Con.Lee", "Con", "Jo [Jones]", "Alex Jr."):
            with self.subTest(name):
                built = files.safe_name(f"{name} - Acme", suffix=".html")
                self.assertTrue(built.startswith(files.name_part(name) + " - "), built)

    def test_a_suffix_is_kept_whole_and_a_dot_before_it_stays(self) -> None:
        self.assertEqual(files.safe_name("Alex - Acme Inc.", suffix=".html"), "Alex - Acme Inc..html")
        self.assertEqual(files.safe_name("Alex - Con", suffix=".html"), "Alex - Con.html")
        self.assertEqual(files.safe_name("nul", suffix=".html"), "nul_.html")
        cut = files.safe_name("a" * 300, limit=200, suffix=".html")
        self.assertEqual((len(cut), cut[-5:]), (200, ".html"))
        self.assertEqual(files.safe_name("Alex - Acme / Labs", suffix=".html"), "Alex - Acme Labs.html")

    def test_a_name_with_nothing_safe_left_becomes_the_fallback(self) -> None:
        self.assertEqual(files.safe_name("///"), "Untitled")
        self.assertEqual(files.safe_name(" . ", empty="Role"), "Role")

    def test_a_name_that_was_safe_before_keeps_the_name_it_had(self) -> None:
        for name in (
            "Acme, Frontend Engineer - Remote",
            "Wansom AI, Senior Full-Stack Engineer (Next.js / TypeScript) - Worldwide",
            "Café Ünïcode, Ingénieur — Paris",
            "Acme: Labs, Engineer [Platform] #2",
            "Acme, Engineer" + " x" * 60 + " .tail",
            "  Lead   Engineer  ",
            "Alex Example",
        ):
            with self.subTest(name):
                self.assertEqual(files.safe_name(name), old_folder_name_rule(name))

    def test_a_name_of_over_255_bytes_is_cut_and_any_other_keeps_the_name_it_had(self) -> None:
        for name in ("漢" * 85, "é" * 119 + "x", "a" * 120, "漢" * 60 + "é" * 37):  # 255, 239, 120 and 254 bytes
            with self.subTest(name):
                self.assertEqual(files.safe_name(name), name)
        for name in ("漢" * 86, "漢" * 120, "👩\u200d💻" * 40, "x" + "漢" * 119):
            with self.subTest(name):
                made = files.safe_name(name)
                self.assertLessEqual(len(made.encode()), 240)
                self.assertGreater(len(made.encode()), 230)
                self.assertTrue(name.startswith(made))
        letter = files.safe_name("漢" * 200, 250, suffix=".html")
        self.assertTrue(letter.endswith("漢.html"))
        self.assertLessEqual(len(letter.encode()), 240)

    def test_characters_no_one_can_see_are_left_out_and_words_and_emoji_that_need_them_stay(self) -> None:
        for char in "\u061c\u200b\u200c\u200d\u200e\u200f\u202a\u202e\u2060\u2066\u2069\ufeff":
            with self.subTest(repr(char)):
                self.assertEqual(files.safe_name(f"{char}Ac{char}me{char}"), "Acme")
                self.assertEqual(files.name_part(f"{char}Ac{char}me{char}"), "Acme")
        self.assertEqual(files.safe_name("Acme %\u200b% Labs"), "Acme Labs")  # never joined into Obsidian's "%%"
        for kept in (
            "👩\u200d💻 Labs",
            "می\u200cخواهم",
            "क्\u200dष",
            "שלום Labs",
            "شركة",
            "Acme `Labs`",
            "❤️ Labs",
            "Café",
        ):
            with self.subTest(kept):
                self.assertEqual(files.safe_name(kept), kept)

    def test_every_safe_name_can_be_created_as_a_real_file(self) -> None:
        # On Windows (a job in ci.yml) this proves each name is one it accepts.
        names = [*sorted(files.RESERVED), *(f"{r.lower()}.txt" for r in sorted(files.RESERVED))]
        names += ["漢" * 120, "Acme \ud83d Labs"]
        names += [f"Acme{chr(c)}Labs" for c in range(32)] + [f"Acme{c}Labs." for c in '<>:"/\\|?*#^[]']
        with tempfile.TemporaryDirectory() as tmp:
            for name in names:
                with self.subTest(repr(name)):
                    path = Path(tmp) / files.safe_name(name)
                    path.write_text("x", encoding="utf-8")
                    self.assertEqual(path.parent, Path(tmp))
                    self.assertEqual(path.read_text(encoding="utf-8"), "x")
                    path.unlink()

    def test_a_role_folder_from_an_advert_with_control_characters_is_one_safe_name(self) -> None:
        self.assertEqual(roles.folder_name("Acme\tLtd", "Engineer\n", "UK"), "Acme Ltd, Engineer - UK")
        self.assertEqual(roles.folder_name("Acme\x00\x1b", "Engineer", "UK"), "Acme, Engineer - UK")
        self.assertEqual(roles.folder_name("CON", "Engineer", "UK"), "CON, Engineer - UK")


class NamedFiles(unittest.TestCase):
    """Files found by a name from outside text, as written, never as a pattern."""

    def test_brackets_in_a_name_match_only_brackets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("Jo [Jones] - Acme.html", "Jo J - Acme.html", "Jo Jones - Acme.html"):
                (folder / name).write_text("x", encoding="utf-8")
            found = [p.name for p in files.named(folder, "Jo [Jones]", " - *.html")]
        matches = ("Jo Jones - Acme.html", "Jo [Jones] - Acme.html")
        self.assertEqual(found, [p.name for p in sorted(map(Path, matches))])  # in the order paths sort on this system

    def test_a_name_that_holds_a_slash_never_looks_outside_its_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "Role"
            folder.mkdir()
            (Path(tmp) / "x - Acme.html").write_text("outside", encoding="utf-8")
            (folder / "x - Acme.html").write_text("inside", encoding="utf-8")
            self.assertEqual(files.named(folder, "../x", " - *.html"), [])
            self.assertEqual(files.named(folder, "/x", " - *.html"), [folder / "x - Acme.html"])


# The folders whose Python must name an encoding on every text read and write (decision 0012).
CHECKED = ("src/rolecrawl", "scripts", "tests")
RUNS = {"run", "Popen", "check_output", "call", "check_call"}
# Other calls that open a text stream, each needing an encoding: (function name, position of its mode or None).
STREAMS = {"FileHandler": None, "TextIOWrapper": None, "NamedTemporaryFile": 0, "TemporaryFile": 0}


def _keyword(call: ast.Call, name: str) -> ast.expr | None:
    return next((k.value for k in call.keywords if k.arg == name), None)


WRITES = {
    "write_text",
    "write_bytes",
    "write_private",
    "add_private",
    "write_whole",
    "put_back",
    "copy",
    "copy2",
    "copyfile",
    "copytree",
    "keep_copy",
    "fdopen",
}


def file_writes(source: str) -> list[tuple[str, int]]:
    """Each call in `source` that writes a file: the function it is in, "" at the top, and its line."""
    found = []

    def visit(node: ast.AST, where: str) -> None:
        for child in ast.iter_child_nodes(node):
            inside = child.name if isinstance(child, ast.FunctionDef) and not where else where
            if isinstance(child, ast.Call) and _writes(child):
                found.append((where, child.lineno))
            visit(child, inside)

    visit(ast.parse(source), "")
    return found


def _writes(call: ast.Call) -> bool:
    name = getattr(call.func, "attr", getattr(call.func, "id", ""))
    owner = getattr(call.func, "value", None)
    if name in ("copy", "copytree") and not (owner is not None and _is_named(owner, "shutil")):
        return False  # a dict's own copy
    if name != "open":
        return name in WRITES
    if owner is not None and _is_named(owner, "os"):
        return not any(_is(a, None) for a in call.args)
    mode = _keyword(call, "mode") or next(iter(call.args[1 if owner is None else 0 :]), None)
    return isinstance(mode, ast.Constant) and bool(set(str(mode.value)) & set("wax+")) and len(str(mode.value)) < 4


def _is(value: ast.expr | None, wanted: object) -> bool:
    return isinstance(value, ast.Constant) and value.value == wanted


def _text_mode(call: ast.Call, at: int, default: str = "r") -> bool:
    """Whether a call opens in text mode: its mode, at position `at` or by name, has no "b"."""
    mode = _keyword(call, "mode") or (call.args[at] if len(call.args) > at else None)
    if mode is None:
        return "b" not in default
    return not isinstance(mode, ast.Constant) or "b" not in str(mode.value)


def _kind(call: ast.Call) -> str | None:
    """The kind of text I/O a call is, or None for any other call."""
    f = call.func
    name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
    owner = f.value if isinstance(f, ast.Attribute) else None
    if name in ("read_text", "write_text"):  # a bare write_text() is files.py calling its own
        return name if owner is not None and not _is_files(owner) else None
    if name == "open" and owner is None:
        return "open" if _text_mode(call, 1) else None
    if name == "open":  # Path.open; os.open, an archive and a urllib opener (OPENER, NO_REDIRECT_OPENER) open no text
        opener = isinstance(owner, ast.Name) and (owner.id in ("os", "archive") or owner.id.endswith("OPENER"))
        return ".open" if not opener and _text_mode(call, 0) else None
    if name in RUNS and (owner is None or (isinstance(owner, ast.Name) and owner.id in ("subprocess", "sp"))):
        text = _keyword(call, "text") or _keyword(call, "universal_newlines") or _keyword(call, "encoding")
        return "subprocess" if text is not None and not _is(text, False) else None
    if name == "popen" and owner is not None and _is_named(owner, "os"):
        return "os.popen"  # it takes no encoding, so is always reported: use subprocess.run
    if name in STREAMS:
        at = STREAMS[name]
        return name if at is None or _text_mode(call, at, default="w+b") else None
    return None


def _is_named(node: ast.expr, name: str) -> bool:
    return isinstance(node, ast.Name) and node.id == name


def _is_files(node: ast.expr) -> bool:
    return _is_named(node, "files")


def unnamed_encodings(source: str) -> list[tuple[int, str]]:
    """The line and kind of each text read, write or text-mode subprocess call in `source` that names no
    encoding, or one other than UTF-8. Text-mode subprocess calls must also say errors="replace"."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or not (kind := _kind(node)):
            continue
        if any(k.arg is None for k in node.keywords):
            continue  # **options: what it passes cannot be read here
        encoding = _keyword(node, "encoding")  # a test may name another on purpose, in a variable or a stream
        named = encoding is not None and (
            not isinstance(encoding, ast.Constant)
            or _is(encoding, "utf-8")
            or (_is(encoding, "utf-8-sig") and not _writes(node))  # UTF-8, without the mark an editor may put first
            or kind in STREAMS
        )
        if not named or (kind == "subprocess" and not _is(_keyword(node, "errors"), "replace")):
            found.append((node.lineno, kind))
    return found


class Encoding(unittest.TestCase):
    """Every text file is read and written as UTF-8 with LF line endings, on every system (decision 0012)."""

    def test_a_file_is_written_as_utf8_with_lf_where_the_system_would_use_another_encoding_and_crlf(self) -> None:
        import importlib
        import io
        import locale

        pyio = importlib.import_module("_pyio")  # the pure-Python io, which reads os.linesep as Windows' io would

        # Windows before Python 3.15, as far as text mode goes: CRLF, and the ANSI code page by default.
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(io, "open", pyio.open),
            mock.patch.object(os, "linesep", "\r\n"),
            mock.patch.object(locale, "getencoding", return_value="cp1252"),
        ):
            note = Path(tmp) / "Index.md"
            files.write_text(note, "---\ncompany: Café – Zoë\n---\n")
            self.assertEqual(note.read_bytes(), "---\ncompany: Café – Zoë\n---\n".encode())

    def test_a_note_saved_with_crlf_and_the_same_text_is_left_alone(self) -> None:
        from rolecrawl import research

        with tempfile.TemporaryDirectory() as tmp:
            note = Path(tmp) / "Company.md"
            note.write_bytes("# Café\r\n\r\nSomething.\r\n".encode())
            os.utime(note, (1_000_000, 1_000_000))
            research.write_if_changed(note, "# Café\n\nSomething.\n")
            self.assertEqual(note.read_bytes(), "# Café\r\n\r\nSomething.\r\n".encode())  # no sync revision
            self.assertEqual(note.stat().st_mtime, 1_000_000)

    def test_a_saved_file_is_byte_for_byte_what_it_was(self) -> None:
        state = own_state_folder(self)
        saved_files.save_state("seen.json", {"Zoë": ["Café – Acme"]})
        self.assertEqual(
            (state / "seen.json").read_bytes(), b'{\n "Zo\xc3\xab": [\n  "Caf\xc3\xa9 \xe2\x80\x93 Acme"\n ]\n}'
        )

    def test_nothing_in_the_package_writes_text_but_files_write_text(self) -> None:
        found = []
        for path in sorted((saved_files.ROOT / "src" / "rolecrawl").rglob("*.py")):
            if path.name == "files.py":
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if not isinstance(node, ast.Call) or not isinstance(f := node.func, ast.Attribute):
                    continue
                if f.attr == "write_text" and not _is_files(f.value):
                    found.append(f"{path.relative_to(saved_files.ROOT)}:{node.lineno}")
        self.assertEqual(found, [], "write these with files.write_text, which writes UTF-8 with LF everywhere")

    def test_nothing_writes_in_the_vault_but_the_module_for_it(self) -> None:
        """Every other write of a file is in a function listed here, with where it writes: a new one fails this test."""
        elsewhere = {
            "cli.crash_report": "the logs",
            "ai_codex.ask": "the call's own temporary folder",
            "cli.replace_missing": "nowhere: the null device",
            "ui.let_go": "nowhere: the null device",
            "saved_files._lock_file": "the state folder",
            "vault_files.write_note": "the one way into the vault",
            "vault_files._undone": "a note write_note could not write",
            "unfinished_notes._finish": "a note write_note left cut short",
            "unfinished_notes._finish_together": "the notes write_together left cut short",
            "vault_files.write_together": "a role's notes, all or none, with their text saved first as write_note does",
            "unfinished_notes._keep": "the backups folder",
            "binned._fill": "the bin: copies of notes, and what is said there about the files, which are no notes of the vault",
            "binned._move": "the bin, for a file from another disk",
            "binned.mark": "a hidden text file beside a role's documents, which counts even when it is empty",
            "check_look.as_drafted": "a temporary folder",
            "check_docs.prose_check": "a temporary folder",
            "demo.run_it": "the demo's own cache folder",
            "demo.why_no_pdf": "the demo's own cache folder",
            "doctor.pdf_printer": "a temporary folder",
            "draft.draft": "a new CV and letter",
            "export.write": "the CSV file you name",
            "look.fit": "a new CV or letter, set tighter",
            "llm.keep": "the logs",
            "pdf_properties.finish": "a temporary folder, before the PDF is copied from it",
            "preview.in_theme": "a temporary folder",
            "preview.letter": "a temporary folder",
            "preview.save": "the cache folder",
            "render.to_pdf": "a temporary folder, then the PDF",
            "run.discover": "the logs",
            "run.collect_listings": "the cache folder",
            "saved_files.save_state": "the state, data and cache folders",
            "run.save_verdicts": "the data folder",
            "review.end": "the state folder",
            "review.add": "the state folder",
            "work_marks.start_work": "the state folder",
            "work_marks.work_on": "the state folder",
            "work_marks.hung_run": "the state folder",
            "run.whole_run": "the cache folder",
            "scratch._lock": "a temporary folder",
            "schedule": "the folders of systemd, launchd and Task Scheduler",
            "watch.beat": "the logs",
            "watch.daily_run": "the logs",
            "headings.rewrite": "the backups folder",
            "init.backup": "a copy of config.toml",
            "init.your_settings": "a copy of config.json, from an older version",
            "init.save": "config.toml",
            "init.rewrite": "config.toml",
            "init.copy_templates": "a new Evidence.md and master CV",
            "init.offer_labels": "the backups folder",
            "init.rename_column": "the backups folder",
            "init.offer_board_folder": "the backups folder",
            "init.offer_tracker_views": "the backups folder",
            "migrate.main": "the backups folder",
            "rename.backup": "the backups folder",
            "tracker.copy_css": "the backups folder",
            "restructure.apply": "the backups folder",
        }
        found: list[str] = []
        used: set[str] = set()
        for path in sorted((saved_files.ROOT / "src" / "rolecrawl").glob("*.py")):
            if path.name == "files.py":
                continue
            for where, line in file_writes(path.read_text(encoding="utf-8")):
                here = {path.stem, f"{path.stem}.{where}"} & elsewhere.keys()
                used |= here
                if not here:
                    found.append(f"{path.name}:{line} in {where}")
        self.assertEqual(
            found, [], "write a file in the vault with vault_files.write_note, or say here where this goes"
        )
        self.assertEqual(elsewhere.keys() - used, set(), "these write no file now")

    def test_a_write_of_a_file_is_found_however_it_is_spelled(self) -> None:
        ways = [
            *(
                "files.write_text(p, t)",
                "p.write_text(t)",
                "p.write_bytes(b)",
                "files.put_back(p, b)",
                "files.write_whole(p, t)",
            ),
            *("files.write_private(p, t)", "p.open('w')", "p.open(mode='ab')", "open(p, 'r+')", "os.open(p, how)"),
            *("shutil.copy2(a, b)", "shutil.copyfile(a, b)", "os.fdopen(fd, 'wb')"),
        ]
        for way in ways:
            with self.subTest(way):
                self.assertEqual(file_writes(f"def f():\n    {way}\n"), [("f", 2)])
        for fine in (
            "p.open()",
            "p.open('rb')",
            "open(p)",
            "p.read_text()",
            "webbrowser.open(url)",
            "OPENER.open(r, 5)",
        ):
            with self.subTest(fine):
                self.assertEqual(file_writes(f"def f():\n    {fine}\n"), [])

    def test_every_text_read_and_write_names_utf8(self) -> None:
        found = []
        for top in CHECKED:
            for path in sorted((saved_files.ROOT / top).rglob("*.py")):
                where = path.relative_to(saved_files.ROOT).as_posix()
                found += [
                    f"{where}:{line} ({kind})" for line, kind in unnamed_encodings(path.read_text(encoding="utf-8"))
                ]
        self.assertEqual(found, [], 'name encoding="utf-8" (and errors="replace" on subprocess calls)')

    def test_a_call_without_an_encoding_is_found(self) -> None:
        bad = (
            "p.read_text()\n"
            "p.write_text(text)\n"
            "open(p)\n"
            "open(p, 'a')\n"
            "p.open('w')\n"
            "subprocess.run(cmd, text=True)\n"
            "subprocess.run(cmd, text=True, encoding='utf-8')\n"  # no errors="replace"
            "p.read_text(encoding='latin-1')\n"
            "p.open(mode)\n"
            "run(cmd, text=True)\n"
            "subprocess.run(cmd, encoding='utf-8')\n"  # text mode by its encoding, with no errors="replace"
            "logging.FileHandler(log)\n"
            "io.TextIOWrapper(raw)\n"
            "tempfile.NamedTemporaryFile('w')\n"
            "os.popen(cmd)\n"
            "p.write_text(text, encoding='utf-8-sig')\n"  # rolecrawl writes no byte order mark
            "p.open('w', encoding='utf-8-sig')\n"
        )
        self.assertEqual([line for line, _ in unnamed_encodings(bad)], list(range(1, 18)))
        good = (
            "p.read_text(encoding='utf-8')\n"
            "p.read_text(encoding='utf-8-sig')\n"
            "p.open(encoding='utf-8-sig')\n"
            "files.write_text(p, text)\n"
            "open(p, 'rb')\n"
            "p.open('ab')\n"
            "OPENER.open(request, timeout=10)\n"
            "os.open(p, os.O_RDWR)\n"
            "archive.open(name)\n"  # a part of a zip file, as bytes
            "subprocess.run(cmd, capture_output=True)\n"
            "subprocess.run(cmd, text=True, encoding='utf-8', errors='replace')\n"
            "logging.FileHandler(log, encoding='utf-8')\n"
            "io.TextIOWrapper(raw, encoding='ascii')\n"  # a stream may name another on purpose
            "tempfile.NamedTemporaryFile()\n"  # binary by default
        )
        self.assertEqual(unnamed_encodings(good), [])


class PagesNamed(unittest.TestCase):
    """A page in docs/ that the package names is there, and holds what it is named for."""

    # A page by its path or its web address, and one that code gives to files.page() or joins to ui.PAGES
    NAMED = re.compile(r"""(?:\bdocs/|\bpage\(f?["']|PAGES\}|PAGES \+ ")([\w/-]+\.md)(?:#([\w-]+))?""")

    def test_every_page_the_package_names_exists_with_the_section_it_links(self) -> None:
        from .test_documentation import anchors

        named = set()
        for path in files.SHIPPED.rglob("*"):
            if path.suffix in (".py", ".md", ".toml", ".json", ".service"):
                text = re.sub(r"https://code\.claude\.com/\S+", "", path.read_text(encoding="utf-8"))  # not our docs/
                named |= {(path.name, page, section) for page, section in self.NAMED.findall(text)}
        self.assertLessEqual({("ui.py", "troubleshooting.md", ""), ("cli.py", "deployment.md", "folders")}, named)
        for where, page, section in sorted(named):
            with self.subTest(where, page=page, section=section):
                doc = saved_files.ROOT / "docs" / page
                self.assertTrue(doc.is_file())
                if section:
                    self.assertIn(section, anchors(doc.read_text(encoding="utf-8")))

    def test_the_page_named_for_the_alert_recipes_has_them(self) -> None:
        named = re.search(r"docs/([\w-]+\.md) has the recipes", notify.__doc__ or "")
        assert named is not None
        self.assertIn("https://ntfy.sh/", (saved_files.ROOT / "docs" / named[1]).read_text(encoding="utf-8"))


def bare_starts(source: str) -> list[int]:
    """The line of each list or tuple in `source` handed to subprocess that starts with a program's bare name."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and isinstance(f := node.func, ast.Attribute) and f.attr in RUNS and node.args:
            cmd = node.args[0]
            first = cmd.elts[0] if isinstance(cmd, ast.List | ast.Tuple) and cmd.elts else cmd
            if _is_named(f.value, "subprocess") and isinstance(first, ast.Constant):
                found.append(node.lineno)
    return found


class Programs(unittest.TestCase):
    """An outside program is started by the full path files.program_path finds on PATH."""

    def test_one_in_the_folder_you_started_in_is_passed_over_for_the_one_on_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            on_path = str(Path(tmp, "git.exe"))

            def which(name: str, **_: object) -> str | None:  # as Windows does: here first, then PATH
                return {"git.exe": "git.exe", on_path: on_path}.get(name)

            with (
                mock.patch.object(sys, "platform", "win32"),
                mock.patch.object(shutil, "which", side_effect=which),
                mock.patch.dict(os.environ, {"PATH": os.pathsep.join([".", tmp])}),
            ):
                self.assertEqual(files.program_path("git"), on_path)
                self.assertEqual(files.program_path("git", tmp), on_path)
                self.assertIsNone(files.program_path("git", "."))

    def test_one_that_is_only_a_cmd_file_is_refused_with_its_name(self) -> None:
        only = {"git.cmd": r"C:\tools\git.cmd"}
        with (
            mock.patch.object(sys, "platform", "win32"),
            mock.patch.object(shutil, "which", side_effect=lambda name, **_: only.get(name)),
        ):
            self.assertIsNone(files.program_path("git"))
            self.assertIn("Only git.cmd is here", files.cmd_only("git"))
            self.assertEqual(files.cmd_only("node"), "")
            with self.assertRaises(SystemExit) as stop:
                discover.registry()
            self.assertIn("needs git.exe", str(stop.exception.code))

    def test_nothing_in_the_package_starts_a_program_by_its_bare_name(self) -> None:
        found = []
        for path in sorted((saved_files.ROOT / "src" / "rolecrawl").rglob("*.py")):
            found += [f"{path.name}:{line}" for line in bare_starts(path.read_text(encoding="utf-8"))]
        self.assertEqual(found, [], "find it with files.program_path first")
        self.assertEqual(
            bare_starts("subprocess.run(['git', *args])\nsubprocess.run([git])\nsubprocess.run('ls')"), [1, 3]
        )


class Arguments(unittest.TestCase):
    """A name that a stranger can have written, as one argument of a command to paste."""

    NAMES = ("Jura, It's an Engineer", "Jura $(id) `id`", 'Yahoo! "now" \\', "Jura \u201d; id; \u201c", "It\u2019s $x")

    @unittest.skipIf(sys.platform == "win32", "needs sh")
    def test_a_shell_reads_the_name_and_runs_nothing_in_it(self) -> None:
        for name in self.NAMES:
            with self.subTest(name):
                shown = f"printf %s {files.argument(name)}"
                ran = subprocess.run(["sh", "-c", shown], capture_output=True, check=True)
                self.assertEqual(ran.stdout.decode("utf-8"), name)

    def test_powershell_finds_no_end_of_the_quotation_in_it(self) -> None:
        with mock.patch.object(sys, "platform", "win32"):
            for name in self.NAMES:
                with self.subTest(name):
                    shown = files.argument(name)
                    if shown[0] == '"':  # nothing in it is read again, nor ends it
                        self.assertNotRegex(shown[1:-1], '[$`"\u201c-\u201e]')
                    else:  # each single quotation mark, a curly one too, is there twice, which stands for one
                        self.assertNotRegex(re.sub("(['\u2018-\u201b])\\1", "", shown[1:-1]), "['\u2018-\u201b]")


# A fake key and token: no test may hold real ones. They must never appear in a warning.
FAKE_KEY = "fake-key-1111-never-shown"
FAKE_SIGN_IN = "fake-sign-in-2222-never-shown"
PASTED = "QWxhZGRpbjpvcGVuIHNlc2FtZQ0fakeOnly"  # a fake bearer value with only letters and digits


class KeyFile(unittest.TestCase):
    """files.load_env: the env file's format, its three names, and the environment winning (decision 0012)."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "env"
        clean = {k: v for k, v in os.environ.items() if k not in files.ENV_NAMES}  # your own key plays no part
        patch = mock.patch.dict(os.environ, clean, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def load(self, text: str, mode: int = 0o600) -> list[str]:
        files.write_text(self.file, text)
        self.file.chmod(mode)
        return files.load_env(self.file)

    def test_the_three_names_are_taken_with_comments_blank_lines_and_one_pair_of_quotes_left_out(self) -> None:
        warnings = self.load(
            "# for the api backend\n"
            "\n"
            f"  ANTHROPIC_API_KEY = '{FAKE_KEY}'  \n"
            "ANTHROPIC_AUTH_TOKEN=\"a 'b' c\"\n"
            f"CLAUDE_CODE_OAUTH_TOKEN={FAKE_SIGN_IN}\n"
        )
        self.assertEqual(warnings, [])
        self.assertEqual(os.environ["ANTHROPIC_API_KEY"], FAKE_KEY)
        self.assertEqual(os.environ["ANTHROPIC_AUTH_TOKEN"], "a 'b' c")
        self.assertEqual(os.environ["CLAUDE_CODE_OAUTH_TOKEN"], FAKE_SIGN_IN)

    def test_a_variable_already_set_wins_over_the_file(self) -> None:
        os.environ["ANTHROPIC_API_KEY"] = "exported"
        self.load(f"ANTHROPIC_API_KEY={FAKE_KEY}\n")
        self.assertEqual(os.environ["ANTHROPIC_API_KEY"], "exported")

    def test_a_line_with_a_nul_is_skipped_as_no_variable_can_hold_one(self) -> None:
        (warning,) = self.load(f"ANTHROPIC_AUTH_TOKEN=a\0b\nANTHROPIC_API_KEY={FAKE_KEY}\n")
        self.assertIn("line 1", warning)
        self.assertEqual(os.environ["ANTHROPIC_API_KEY"], FAKE_KEY)
        self.assertNotIn("ANTHROPIC_AUTH_TOKEN", os.environ)

    def test_a_later_line_wins_over_an_earlier_one(self) -> None:
        self.load(f"ANTHROPIC_API_KEY=first\nANTHROPIC_API_KEY={FAKE_KEY}\n")
        self.assertEqual(os.environ["ANTHROPIC_API_KEY"], FAKE_KEY)

    def test_any_other_name_is_ignored_and_pointed_to_by_line_number_once(self) -> None:
        before = os.environ.get("PATH")
        warnings = self.load(f"PATH={FAKE_KEY}\nhttps_proxy={FAKE_KEY}\nPATH={FAKE_KEY}\n")
        self.assertEqual(os.environ.get("PATH"), before)
        self.assertFalse("https_proxy" in os.environ)
        self.assertEqual(
            warnings,
            [
                (
                    f"{self.file}: rolecrawl skipped lines 1, 2, 3, each of which sets a name it ignores. "
                    f"It takes only {', '.join(files.ENV_NAMES)}"
                )
            ],
        )

    def test_a_token_pasted_alone_on_its_line_is_never_shown_though_it_looks_like_a_name(self) -> None:
        warnings = self.load(f"{PASTED}==\n")  # base64 with = padding reads as NAME= to the parser
        self.assertEqual(len(warnings), 1)
        self.assertNotIn(PASTED, warnings[0])
        self.assertFalse(PASTED in os.environ)

    def test_a_file_saved_with_a_byte_order_mark_is_read(self) -> None:
        self.file.write_bytes(b"\xef\xbb\xbfANTHROPIC_API_KEY=" + FAKE_KEY.encode() + b"\r\n")
        self.file.chmod(0o600)
        self.assertEqual(files.load_env(self.file), [])
        self.assertEqual(os.environ["ANTHROPIC_API_KEY"], FAKE_KEY)

    def test_a_file_that_is_not_utf8_is_named_and_none_of_its_bytes_shown(self) -> None:
        self.file.write_bytes(b"ANTHROPIC_API_KEY=" + FAKE_KEY.encode() + b"\xff\n")
        self.file.chmod(0o600)
        warnings = files.load_env(self.file)
        self.assertFalse("ANTHROPIC_API_KEY" in os.environ)
        self.assertEqual(len(warnings), 1)
        self.assertIn(str(self.file), warnings[0])
        self.assertNotIn(FAKE_KEY, warnings[0])
        self.assertNotIn("xff", warnings[0])

    def test_the_file_is_read_as_data_and_never_by_a_shell(self) -> None:
        planted = self.file.with_name("planted")
        self.load(f"ANTHROPIC_API_KEY=$(touch {planted})\n")
        self.assertEqual(os.environ["ANTHROPIC_API_KEY"], f"$(touch {planted})")
        self.assertFalse(planted.exists())

    def test_no_file_changes_nothing_and_says_nothing(self) -> None:
        self.assertEqual(files.load_env(self.file), [])
        self.assertFalse("ANTHROPIC_API_KEY" in os.environ)

    def test_the_key_file_is_env_in_your_own_folder(self) -> None:
        with mock.patch.dict(os.environ, {"ROLECRAWL_HOME": str(self.file.parent)}):
            self.assertEqual(files.env_file(), self.file)


class PrivateFiles(unittest.TestCase):
    """A file that holds a key or a password warns once when other users can read it."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "env"
        files.write_text(self.file, f"ANTHROPIC_API_KEY={FAKE_KEY}\n")
        clean = {k: v for k, v in os.environ.items() if k not in files.ENV_NAMES}
        patch = mock.patch.dict(os.environ, clean, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    @posix_only("Windows has no file modes")
    def test_a_key_file_others_can_read_is_warned_about_once_and_still_read(self) -> None:
        self.file.chmod(0o644)
        warnings = files.load_env(self.file)
        self.assertEqual(warnings, [f"{self.file} can be read by other users: run chmod 600 {self.file}"])
        self.assertEqual(os.environ["ANTHROPIC_API_KEY"], FAKE_KEY)
        self.assertEqual(files.load_env(self.file), [])  # once in a process

    @posix_only("Windows has no file modes")
    def test_a_file_only_you_can_read_gives_no_warning(self) -> None:
        self.file.chmod(0o600)
        self.assertIsNone(files.shared_warning(self.file))

    def test_on_windows_no_mode_is_checked(self) -> None:
        self.file.chmod(0o644)
        with mock.patch.object(sys, "platform", "win32"):
            self.assertIsNone(files.shared_warning(self.file))


class OnTheDisk(unittest.TestCase):
    """What a writer promises to have on the disk is there when it returns, so a power cut then loses nothing."""

    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.folder / "note.md"
        self.flushed: list[dict[str, bytes]] = []
        self.enterContext(mock.patch.object(os, "fsync", side_effect=self.flush))

    def flush(self, _open_file: int) -> None:
        """Keep what each file holds at the moment the system is asked to write one to the disk."""
        self.flushed.append({p.name: p.read_bytes() for p in self.folder.iterdir()})

    def test_every_writer_that_promises_it_asks_for_it_once_the_whole_text_is_in_the_file(self) -> None:
        old, new, both = b"the old text\n", b"the new text\n", b"the old text\nthe new text\n"
        text = new.decode()
        key = f"{files.ENV_NAMES[0]}={FAKE_KEY}"
        cases: dict[str, tuple[bytes | None, Callable[[], object], dict[str, bytes]]] = {
            "write_text": (old, lambda: files.write_text(self.file, text, flush=True), {"note.md": new}),
            "write_private": (None, lambda: files.write_private(self.file, text), {"note.md": new}),
            "add_private": (old, lambda: files.add_private(self.file, text), {"note.md": both}),
            "put_back": (b"the o", lambda: files.put_back(self.file, old), {"note.md": old}),
            # Before the rename: after a power cut the old text is there, or the new one, and never an empty file.
            "write_whole": (old, lambda: files.write_whole(self.file, text), {"note.md": old, ".note.md.tmp": new}),
            "save_key": (old, lambda: files.save_key(*key.split("=")), {"note.md": old + f"{key}\n".encode()}),
        }
        for name, (before, write, on_the_disk) in cases.items():
            with self.subTest(name), mock.patch.object(files, "env_file", return_value=self.file):
                self.file.unlink(missing_ok=True)
                if before is not None:
                    self.file.write_bytes(before)
                self.flushed.clear()
                write()
                self.assertEqual(self.flushed, [on_the_disk])


class CloudPlaceholders(unittest.TestCase):
    """files.placeholder: a note only in the cloud, told from its stat alone (decision 0012)."""

    @staticmethod
    def stat(flags: int = 0, attributes: int = 0) -> Any:
        return mock.Mock(st_flags=flags, st_file_attributes=attributes)

    def test_a_dataless_file_on_macos_is_a_placeholder_and_no_other_flag_makes_one(self) -> None:
        with mock.patch.object(sys, "platform", "darwin"):
            self.assertTrue(files.placeholder(self.stat(flags=files.DATALESS | 0x20)))
            self.assertFalse(files.placeholder(self.stat(flags=0x20, attributes=files.OFFLINE)))

    def test_on_windows_a_file_to_recall_or_offline_is_a_placeholder(self) -> None:
        with mock.patch.object(sys, "platform", "win32"):
            for attributes in (files.RECALL_ON_DATA_ACCESS, files.OFFLINE, files.RECALL_ON_DATA_ACCESS | 0x20):
                self.assertTrue(files.placeholder(self.stat(attributes=attributes)), attributes)
            self.assertFalse(files.placeholder(self.stat(flags=files.DATALESS, attributes=0x20)))

    def test_on_linux_nothing_is_a_placeholder(self) -> None:
        with mock.patch.object(sys, "platform", "linux"):
            self.assertFalse(files.placeholder(self.stat(files.DATALESS, files.RECALL_ON_DATA_ACCESS | files.OFFLINE)))

    def test_a_real_stat_without_either_field_is_never_a_placeholder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            note = Path(tmp) / "Index.md"
            files.write_text(note, "---\nstatus: To draft\n---\n")
            for platform in ("linux", "darwin", "win32"):
                with mock.patch.object(sys, "platform", platform):
                    self.assertFalse(files.in_cloud(note), platform)
            self.assertFalse(files.in_cloud(Path(tmp) / "gone.md"))

    def test_a_note_the_system_will_not_download_stops_naming_it_and_how_to_keep_it(self) -> None:
        from .support import only_in_cloud

        with tempfile.TemporaryDirectory() as tmp:
            note = Path(tmp) / "Index.md"
            files.write_text(note, "---\nstatus: To draft\n---\n")
            with only_in_cloud({note}), self.assertRaises(files.InCloud) as stop:
                files.read_note(note)
            self.assertIn(str(note), str(stop.exception.code))
            self.assertIn(files.IN_THE_CLOUD, str(stop.exception.code))
            self.assertEqual(files.read_note(note), "---\nstatus: To draft\n---\n")  # once it is downloaded

    def test_any_other_read_error_is_raised_as_it_came(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(FileNotFoundError):
            files.read_note(Path(tmp) / "gone.md")
