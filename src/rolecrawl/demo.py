#!/usr/bin/env python3
"""See what rolecrawl does: a made-up person and made-up adverts, taken through the whole pipeline.

Usage:
  ./rolecrawl demo
  ./rolecrawl demo --folder ~/Desktop/rolecrawl-demo

The rules, the notes, the board, the pages of the CV and the letter and their checks are the real ones. What an AI
would answer is saved in data/demo/, and llm.saved hands it over: nothing is downloaded, and no AI is asked.

It reads none of your settings, data or notes, and writes to one new folder. Every folder rolecrawl uses is set to
one inside it before the modules that look them up are loaded (`keep_apart`). So this module loads them only then.
The browser that prints may keep files of its own elsewhere, as at any print. --user-data-dir would name a folder for
them, but on a desktop it makes Chrome hang before it prints.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import tomllib
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager, suppress
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from . import ai, files, systems, ui

FOLDER = "~/rolecrawl-demo"
HIDDEN = ".rolecrawl"  # what rolecrawl keeps for itself: Obsidian shows no folder whose name starts with a dot
ABOUT = "About Robin"
START = "Start here.md"
COLUMN = 12  # where a step's text starts, after its number and name
RATED = 8  # where an advert's name starts after that, past its rating
DATED = re.compile(r"\{\{(year|day) ([+-]) (\d+)\}\}")  # {{year - 9}}, {{day - 2}}: counted from today


def shipped(name: str) -> str:
    """One of the demo's own files, with its dates counted from today, so that nothing in it gets old."""
    today = date.today()

    def counted(m: re.Match[str]) -> str:
        n = int(m[2] + m[3])
        return str(today.year + n) if m[1] == "year" else (today + timedelta(days=n)).isoformat()

    return DATED.sub(counted, (files.SHIPPED / "data" / "demo" / name).read_text(encoding="utf-8"))


def options() -> argparse.Namespace:
    """The folder to write to, from the command line."""
    folder = "/documents/rolecrawl-demo" if documents_stay() else FOLDER  # any other goes with the container
    other = "/documents/demo" if systems.in_image() else "~/Desktop/rolecrawl-demo"
    ap = ui.parser(
        "See what rolecrawl does: a made-up person and 8 made-up adverts, from the first rule to a finished CV and "
        "letter. It needs no setup, downloads nothing, asks no AI and reads none of your files.",
        [f"{files.program()} demo", f"{files.program()} demo --folder {other}"],
    )
    ap.add_argument("--folder", metavar="FOLDER", default=folder, help=f"a new folder to write to, instead of {folder}")
    return ap.parse_args()


def documents_stay() -> bool:
    """Whether this is a container with a folder of the server's at /documents, as compose.yaml gives it."""
    return systems.in_image() and files.shared_with_server(Path("/documents"))


def new_folder(typed: str) -> Path:
    """The demo's folder, made now. One that is there already may hold something of yours, so it stops instead."""
    another = "Choose another folder with --folder."
    shown = typed
    try:
        folder = Path(typed).expanduser().absolute()
        shown = ui.short(folder)
        if documents_stay() and not files.shared_with_server(folder):
            sys.exit(f"{shown} would be lost with the container. Give a folder in /documents, such as /documents/demo.")
        if files.own_folder(folder):
            sys.exit(f"{shown} is inside rolecrawl's own folder, which holds only its code. {another}")
        if earlier_demo(folder):
            sys.exit(f"{shown} is there already, from an earlier demo. Delete it, or choose another with --folder.")
        if os.path.lexists(folder):
            sys.exit(f"{shown} is there already. {another} If it is an earlier demo, you can delete it.")
        folder.mkdir(parents=True)
    except (OSError, RuntimeError, ValueError) as e:  # ~nobody and a loop of links are a RuntimeError
        why = (getattr(e, "strerror", None) or str(e)).rstrip(".")
        sys.exit(f"{shown} cannot be made: {why}. {another}")
    return folder


def earlier_demo(folder: Path) -> bool:
    """Whether a folder is certainly an earlier demo: it has the note to start from, which opens by saying so."""
    with suppress(OSError):
        found = (folder / START).read_text(encoding="utf-8", errors="replace")
        return found.split("\n")[0] == shipped(START).split("\n")[0]
    return False


def keep_apart(folder: Path) -> None:
    """Point every folder and file rolecrawl uses into the demo's own, for this process and what it starts."""
    if f"{__package__}.saved_files" in sys.modules:  # it looked them up when it was loaded: these would be yours
        raise RuntimeError("the demo was started after rolecrawl's own folders were looked up")
    hidden = folder / HIDDEN
    os.environ |= {variable: str(hidden / kind) for kind, (variable, _) in files.KINDS.items()}
    os.environ |= {
        "ROLECRAWL_HOME": str(hidden / "config" / files.APP),
        "ROLECRAWL_CONFIG": str(folder / ABOUT / "config.toml"),
        "ROLECRAWL_NO_ALERTS": "1",
    }
    files.make_dir(hidden / "tmp")
    tempfile.tempdir = str(hidden / "tmp")  # the page being printed goes in it too


def saved_answers(adverts: list[dict[str, Any]], drafted: dict[str, Any]) -> Callable[[ai.Ask], str]:
    """What stands in for the AI (llm.saved): each answer from data/demo/, by the form it was asked for in."""

    def fields(wanted: Mapping[str, Any], prompt: str) -> Any:
        if "body_html" in wanted:
            return {"body_html": shipped("cv.html")}
        if "paragraphs" in wanted:
            return drafted["letter"]
        if "items" in wanted:
            return drafted["coverage"]
        advert = next(a for a in adverts if f"Company: {a['co']}\n" in prompt)
        return advert["research" if "hires_from" in wanted else "verdict"]

    def answer(question: ai.Ask) -> str:
        if question.schema is None:
            return shipped("research-web.md" if question.searches else "research-writing.md")
        return json.dumps(fields(question.schema["properties"], question.prompt))

    return answer


@contextmanager
def answered(adverts: list[dict[str, Any]]) -> Iterator[None]:
    """The saved answers in the AI's place while the demo runs, and never after it, however it ends."""
    from . import llm

    llm.saved = saved_answers(adverts, tomllib.loads(shipped("letter.toml")))
    try:
        yield
    finally:
        llm.saved = None


def told(step: str, text: str, hang: int = 0) -> None:
    """One line of the report, wrapped beside its step: "2. Filter   3 left out". Its later lines go in by `hang`."""
    line = ui.fill(text, f"{step:<{COLUMN}}", " " * (COLUMN + hang))
    ui.out(ui.paint(step, ui.BOLD) + line[len(step) :])


def main() -> None:
    args = options()
    folder = new_folder(args.folder)
    where = where_it_is(folder)
    keep_apart(folder)
    adverts = tomllib.loads(shipped("adverts.toml"))["advert"]
    with ui.result():
        introduce(folder, adverts)
        cfg = set_up(folder)
        with answered(adverts):
            run_it(cfg, adverts)
            report(cfg, adverts)
            draft_one(cfg)
        tidy(folder)
        say_what_next(folder, where)


def where_it_is(folder: Path) -> str:
    """In a container, where the demo is on the server, or that it goes with the container. "" on your own computer.

    Asked before keep_apart, which moves the state folder that a container is known by.
    """
    if systems.in_image() and not files.shared_with_server(folder):
        return (
            "These files go with this container, as it has no folder of yours. To keep them, start it with one, as in "
            "docker run -v <folder>:/documents."
        )
    return files.on_server(folder)


def introduce(folder: Path, adverts: list[dict[str, Any]]) -> None:
    """Who and what this is about, and what it does not do, before anything happens."""
    ui.heading("rolecrawl demo")
    ui.say(
        f"Robin Example is a learning designer in Cork, looking for a new job. Robin is made up, and so are the "
        f"{len(adverts)} adverts below. Given your details, rolecrawl does this every day with real ones."
    )
    ui.say()
    ui.say(
        "Nothing is downloaded and no AI is asked: what one would answer was saved beforehand. rolecrawl writes only "
        f"to {ui.short(folder)}."
    )
    ui.say()


def robins_settings(folder: Path) -> str:
    """The text of Robin's config.toml, with the demo's own folder as the vault."""
    places = {
        "vault": str(folder),
        "tracker_folder": "",
        "evidence_file": str(folder / ABOUT / "Evidence.md"),
        "master_cv": str(folder / ABOUT / "Master CV.html"),
    }
    lines = "\n".join(f"{name} = {files.toml_string(value)}" for name, value in places.items())
    return f"{shipped('config.toml')}\n# Where the demo keeps its files\n{lines}\n"


def set_up(folder: Path) -> dict[str, Any]:
    """Robin's settings, evidence and master CV, the board, and the note to start from. Returns the settings."""
    from . import saved_files, settings_file, tracker, vault_files

    about = folder / ABOUT
    about.mkdir()
    files.make_dir(saved_files.LOGS)
    logging.basicConfig(  # to the file alone: what a run logs is for later, and the report says it here
        filename=saved_files.LOGS / "pipeline.log", encoding="utf-8", level=logging.INFO
    )
    vault_files.write_note(about / "config.toml", robins_settings(folder))
    for name in ("Evidence.md", "Master CV.html"):
        vault_files.write_note(about / name, shipped(name))
    vault_files.write_note(folder / START, shipped(START))
    cfg = settings_file.config()
    tracker.write(cfg)
    snippet = tracker.CSS.removesuffix(".css")
    vault_files.write_note(folder / ".obsidian" / "appearance.json", json.dumps({"enabledCssSnippets": [snippet]}))
    return cfg


def run_it(cfg: dict[str, Any], adverts: list[dict[str, Any]]) -> None:
    """A whole run over the adverts, as `rolecrawl run --from` does it, with the saved answers in the AI's place."""
    from . import run, saved_files

    listings = files.make_dir(saved_files.CACHE) / "adverts.json"
    files.write_text(listings, json.dumps([{k: a[k] for k in run.ADVERT_FIELDS} for a in adverts], ensure_ascii=False))
    run.run(
        argparse.Namespace(
            source=str(listings), dry_run=False, no_review=False, limit=None, discover=False, no_discover=True
        )
    )
    (cfg["tracker_dir"] / "Status.md").unlink()  # it says when the next run is due, and here nothing runs


def report(cfg: dict[str, Any], adverts: list[dict[str, Any]]) -> None:
    """What the run did, read from what it saved: the adverts read, left out, rated and put on the board."""
    from . import publish, saved_files

    by_link = {a["url"]: a for a in adverts}
    dropped = [
        json.loads(x)
        for f in saved_files.LISTINGS.glob("*_discards.jsonl")
        for x in f.read_text(encoding="utf-8").splitlines()
    ]
    rated = [job for f in saved_files.REVIEWS.glob("*_reviewed.json") for job in saved_files.read_reviews(f)]
    on_board = {role.value("advert") for role in publish.tracked_roles(cfg)}
    told("1. Read", f"{len(adverts)} adverts from {len({a['src'] for a in adverts})} job boards")
    told("2. Filter", f"{len(dropped)} break a rule Robin set, so no AI reads them")
    for line in dropped:
        told("", f"{line['co']}: {by_link[line['url']]['left_out']['why']}")
    told("3. Rate", f"{len(rated)} rated by an AI against what Robin has done")
    for job in sorted(rated, key=lambda j: publish.RATINGS.index(j["verdict"]["skills_fit"])):
        left = "" if job["url"] in on_board else ". Left off the board."
        told("", f"{job['verdict']['skills_fit']:<{RATED}}{job['co']}: {job['title']}{left}", RATED)
        told("", f"{'':<{RATED}}{job['verdict']['reason']}", RATED)
    told("4. Track", f"{len(on_board)} on the board in Obsidian, each with notes on the job and the employer")


def draft_one(cfg: dict[str, Any]) -> None:
    """The CV and the letter for the first role, drafted as when its card is moved into To draft."""
    from . import check_docs, draft, names, research

    check_docs.PLUGINS = Path(cfg["vault"]) / HIDDEN  # an extra check may be in your own Claude Code folder: not read
    drafted = tomllib.loads(shipped("letter.toml"))
    folder = research.find_role(cfg, drafted["company"])
    told(
        "5. Draft",
        f"Robin picks {drafted['company']}, and writes one line on why. An AI writes the CV and the letter from what "
        "Robin has done, and rolecrawl checks every number in them against it.",
    )
    index = folder / "Index.md"
    why = {names.MOTIVATION.key: drafted["motivation"]}
    draft.set_status(index, names.TO_DRAFT, only_from=names.SHORTLISTED, fields=why)
    no_pdf = why_no_pdf(cfg)
    draft.set_status(index, names.DRAFTING, only_from=names.TO_DRAFT)
    out = draft.generate(cfg, folder, printed=not no_pdf)
    if not out.ok:
        raise RuntimeError(f"the demo's own draft failed its checks: {'; '.join(out.bad)}")
    told("", f"In {ui.short(folder)}:")
    for page in out.files:
        if page.suffix == (".html" if no_pdf else ".pdf"):
            told("", page.name)
    if no_pdf:
        told("", f"They are web pages for now: {no_pdf}.")


def why_no_pdf(cfg: dict[str, Any]) -> str:
    """What stops the CV and the letter from being printed, or "" when a page prints: Robin's master CV is tried."""
    from . import pdf_pages, render, saved_files

    tried = files.make_dir(saved_files.CACHE) / "print.html"
    files.write_text(tried, cfg["master_cv_path"].read_text(encoding="utf-8"))
    try:
        pages, _ = pdf_pages.pdf(str(render.to_pdf(tried, cfg)))
    except (render.RenderError, OSError) as e:
        return str(e)
    finally:
        tried.unlink()
        tried.with_suffix(".pdf").unlink(missing_ok=True)
    return "" if pages else "the browser made a PDF whose pages cannot be counted"


def install_command() -> str:
    """What installs rolecrawl to stay, or "" where it stays already: installed, or a clone.

    uvx and `pipx run` start it from an environment in their caches. uv keeps those in archive-v0 or the like, in a
    folder marked as a cache. pipx keeps them anywhere but in venvs, which has what it installs.
    """
    own = Path(sys.prefix).resolve()
    if files.installed_with() == "pipx" and own.parent.name != "venvs":
        tool = "pipx"
    elif re.fullmatch(r"\w+-v\d+", own.parent.name) and (own.parent.parent / "CACHEDIR.TAG").is_file():
        tool = "uv tool"
    else:
        return ""
    path = os.environ.get("PATH", "").split(os.pathsep)
    others = [p for p in path if p and not Path(p).resolve().is_relative_to(own)]
    return "" if files.program_path(files.APP, os.pathsep.join(others)) else f"{tool} install {files.APP}"


def tidy(folder: Path) -> None:
    """Take away what rolecrawl and the browser kept for a next time, which never comes. A stop leaves it, to look at."""
    logging.shutdown()  # Windows deletes no file that is open, and the log is
    logging.root.handlers.clear()
    shutil.rmtree(folder / HIDDEN, ignore_errors=True)


def say_what_next(folder: Path, where: str) -> None:
    """What rolecrawl leaves to you, how to see the board, how to start for real and how to remove the demo."""
    ui.say()
    ui.say("rolecrawl never applies for you. You read the CV and the letter, change them, and send them yourself.")
    ui.say()
    ui.say(
        f"See the board in Obsidian (free, from obsidian.md): choose Open folder as vault, pick {ui.short(folder)}, "
        "and open Start here, which shows you round. Without Obsidian, every note is a text file in that folder."
    )
    if where:
        ui.say(where)
    ui.say()
    ui.say(
        "Set it up with your own CV and rules. Your ratings will depend on what you have done, and on the AI you "
        "choose:"
    )
    for line in (install_command(), f"{files.program()} init"):
        if line:
            ui.say(ui.command(line), "  ")
    ui.say()
    ui.say(f"To remove the demo, delete {ui.short(folder)}.")


if __name__ == "__main__":
    main()
