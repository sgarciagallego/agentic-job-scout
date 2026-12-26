#!/usr/bin/env python3
"""See your CV and a sample letter in the look that your settings give them, before any draft is made.

It asks no AI, uses no network, and changes nothing of yours. The PDFs go in the cache folder, in place of the last
ones. Until your master CV is filled in, an invented person's CV is printed.

A value from secrets_file is never filled in here, as the cache is no place for one: the PDF shows its name, such as
[password].
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

from . import (
    check_look,
    draft,
    files,
    fonts,
    look,
    master_cv,
    pdf_pages,
    places,
    read_back,
    render,
    saved_files,
    scratch,
    settings,
    settings_file,
    theme,
    ui,
)
from .settings_file import Config

FOLDER = saved_files.CACHE / "preview"
SAMPLE_CV = files.SHIPPED / "templates" / "sample-cv.html"
SAMPLE_LETTER = files.SHIPPED / "data" / "sample-letter.toml"
SAMPLE_PERSON = {"applicant_name": "Noor Haddad-Lane", "first_name": "Noor"}
MEDIA_BOX = re.compile(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]")
PAPERS = {"A4": ("A4", 595, 842), "letter": ("US Letter", 612, 792)}  # as `paper` has it: its name, and its points
WATCH = 1.0  # seconds between two looks at your files with --watch


class Shown(NamedTuple):
    """One PDF of a preview: what it is, where it is saved, and what is in it."""

    what: str
    pdf: Path
    about: str


# ---------- what to print ----------


def chosen() -> tuple[Config, str]:
    """The settings to print with, and why the CV is an invented person's: "" when it is yours."""
    path = settings_file.config_path()
    if path.is_file():
        cfg = settings.load(files.read_toml(path), str(path))
    else:
        needed = {name: "" for name, s in settings.SETTINGS.items() if s.default is settings.REQUIRED}
        cfg = settings.resolve(settings.with_defaults(needed)) | {"look_set": ()}
    cfg["secrets_file"] = ""
    mine = cfg["master_cv_path"]
    if not path.is_file():
        why = "There is no config.toml yet"
    elif not mine:
        why = "master_cv is not set in config.toml"
    elif not mine.is_file():
        why = f"master_cv names {ui.short(mine)}, and there is no such file"
    elif draft.UNFILLED in master_cv.master_html(cfg):
        why = f"{ui.short(mine)} is still the template"
    else:
        return cfg, ""
    folder = mine.parent if mine else path.parent  # where a logo, a photo or a font is looked for
    return {**cfg, **SAMPLE_PERSON, "cv_folder": folder, "master_cv_path": SAMPLE_CV}, why


def in_theme(cfg: Config, name: str, work: Path) -> Config:
    """The settings with another theme. Styles of your own would win over it, so they are left out of a copy."""
    cfg = {**cfg, "theme": name, "look_set": tuple(dict.fromkeys((*theme.is_set(cfg), "theme")))}
    master = master_cv.master_html(cfg)
    if theme.applies(cfg, master):
        return cfg
    bare = files.make_dir(work / "bare") / Path(cfg["master_cv_path"]).name
    files.write_text(bare, theme.without_styles(master))
    return {**cfg, "cv_folder": master_cv.cv_folder(cfg), "master_cv_path": bare}


# ---------- what was printed ----------


def paper(pdf: Path) -> str:
    """The paper of a PDF, as `paper` names it, or "" when it is neither of the two."""
    m = MEDIA_BOX.search(pdf.read_bytes())
    size = (float(m[1]), float(m[2])) if m else (0.0, 0.0)
    return next((p for p, (_, w, h) in PAPERS.items() if abs(size[0] - w) < 2 and abs(size[1] - h) < 2), "")


def about(pdf: Path) -> str:
    """A PDF in a few words: its pages, its paper and its fonts, as far as each can be read."""
    pages, on = pdf_pages.page_count(pdf), paper(pdf)
    named = list(dict.fromkeys(fonts.shown(name) for name in fonts.printed(pdf)))
    said = (
        f"{pages} page{'s' * (pages != 1)}" if pages else "",
        PAPERS[on][0] if on else "",
        f"in {ui.joined(named)}" if named else "",
    )
    return ", ".join(filter(None, said))


def notes(cfg: Config, pdf: Path) -> list[str]:
    """What the look does that you may not expect. None of it is wrong, so a draft says none of it."""
    given, set_look, out = theme.is_set(cfg), theme.Look(cfg), []
    themed = theme.applies(cfg, master_cv.master_html(cfg))
    if themed and "accent" in given and set_look.accent_text != set_look.accent:
        out.append(
            f"accent {set_look.accent} is too pale to read as text on white: its contrast is "
            f"{theme.contrast(set_look.accent, '#FFFFFF'):.1f} to 1, and text needs {theme.LEAST}. So headings are in "
            f"{set_look.accent_text}, the same colour made darker."
        )
    for font in {f.name: f for f in set_look.fonts}.values():
        if font.yours and all(face.weights for face in font.faces):
            out.append(
                f"{font.name} is a variable font, which prints less cleanly. If its download has a static folder, "
                "put the files from there in your fonts folder too."
            )
    country, on, wanted = str(cfg.get("country") or ""), paper(pdf), places.paper(cfg)
    chosen = str(cfg.get("paper") or "auto") != "auto"
    if country and on and not themed and on != wanted:
        said = "your paper setting" if chosen else f"paper in {country}"
        out.append(
            f"Your CV is on {PAPERS[on][0]}, and {said} is {PAPERS[wanted][0]}. To change it, write "
            f"@page {{ size: {wanted}; }} in the styles of {Path(cfg['master_cv_path']).name}."
        )
    return out


# ---------- one preview ----------


def save(pdf: Path, name: str) -> Path:
    """A printed PDF put in the preview folder, whole at once, as a viewer may be showing the last one."""
    to = files.make_dir(FOLDER) / name
    part = to.with_name(f".{name}.part")
    shutil.copyfile(pdf, part)
    try:
        files.replace(part, to)
    except PermissionError:  # Windows keeps a file that a program has open
        part.unlink(missing_ok=True)
        raise render.RenderError(f"{ui.short(to)} is open in another program. Close it there, and try again.") from None
    return to


def cv(cfg: Config, work: Path, what: str, name: str) -> tuple[Shown, str, list[str]]:
    """Your whole master CV as a draft would print it, why no draft could be made from it, and its warnings."""
    head, body = draft.master_parts(cfg)
    files.make_dir(work)
    printed, stop, warnings = check_look.as_drafted(cfg, head, body, work)
    return Shown(what, save(printed, name), about(printed)), stop, warnings


def letter(cfg: Config, work: Path) -> tuple[Shown, list[str]]:
    """The sample letter below your own name and contact details, and what does not print well in it."""
    given, page = files.read_toml(SAMPLE_LETTER), work / "letter.html"
    files.write_text(page, draft.letter_html(cfg, given["company"], given, given["role"]))
    look.fit(page, cfg["letter_pages"], cfg)
    text, pdf = page.read_text(encoding="utf-8"), page.with_suffix(".pdf")
    warnings = [*check_look.looks(text, pdf, cfg), *read_back.faults(text, pdf), *check_look.no_way_to_reply(text, cfg)]
    return Shown("Sample letter", save(pdf, "letter.pdf"), about(pdf)), warnings


def show(cfg: Config, why: str, name: str = "", every: bool = False) -> tuple[list[Path], bool]:
    """Print a preview and say what is in it. Returns its PDFs, and whether a draft could be made from this CV."""
    if faults := theme.faults(cfg, master_cv.master_html(cfg)):
        raise render.RenderError(" ".join(faults))
    who = Path(cfg["master_cv_path"]).name
    wanted = list(theme.THEMES) if every else [name] if name else []
    own = bool(wanted) and not why and theme.has_own_styles(cfg)
    said: dict[str, None] = {}
    stops: dict[str, None] = {}
    with scratch.folder(scratch.PRINT) as work:
        shown = []
        for one in wanted or [""]:
            now = in_theme(cfg, one, files.make_dir(work / one)) if one else cfg
            label = f"{'CV' if why else 'Your CV'}{f' in {one}' if one else ''}"
            printed, stop, warnings = cv(now, work / (one or "cv"), label, f"cv-{one}.pdf" if one else "cv.pdf")
            shown.append(printed)
            stops |= dict.fromkeys([stop] if stop else [])
            said |= dict.fromkeys(warnings)
            told = notes(now, printed.pdf)
        if not every:
            printed, warnings = letter(now, work)
            shown.append(printed)
            new = [w for w in warnings if w not in said and f"{who}: {w}" not in said]
            said |= dict.fromkeys(w if w.startswith(("Cover letter: ", who)) else f"Sample letter: {w}" for w in new)
    with ui.result():
        if why:
            ui.say(f"{why}, so this is an invented person's CV.")
        for one_pdf in shown:
            ui.ok(f"{one_pdf.what}: {one_pdf.about}")
            ui.out(f"    {ui.path(one_pdf.pdf)}")
        if where := files.on_server(shown[0].pdf):
            ui.say(where)
        for stop in stops:
            ui.fail(stop)
        for warning in said:
            ui.warn(warning)
        for note in told:
            ui.item(note)
        ui.say()
        for line in after(cfg, why, name, every, own):
            ui.say(line.strip(), line[: -len(line.lstrip())])
    return [one_pdf.pdf for one_pdf in shown], not stops


def after(cfg: Config, why: str, name: str, every: bool, own: bool) -> list[str]:
    """What to do next: how to keep a theme that was tried, or how to change what is there."""
    config, who = ui.short(settings_file.config_path()), Path(cfg["master_cv_path"]).name
    if not settings_file.config_path().is_file():
        return [f"{files.program()} init sets up your own."]
    if every or name:
        lines = [f"To use {'one' if every else 'it'}, put this line in {config}:", f'  theme = "{name or "classic"}"']
        if own:
            lines.insert(
                0,
                f"{who} has styles of its own, which win over any theme. They were left out here, to show you the "
                f"theme. To use one, delete the <style> block too. {theme.css_guide()}",
            )
        return lines
    if not why and theme.has_own_styles(cfg):
        return [f"The look comes from the styles in {who}. {theme.css_guide()}"]
    return [f"To change the look, set a theme, your colour or your font in {config}. {theme.guide('pick-a-theme')}"]


# ---------- shown on the screen ----------


def open_in_viewer(pdfs: Iterable[Path]) -> None:
    """Open the PDFs as a double click would, when there is a screen. Their paths are printed whatever happens."""
    here = not os.environ.get("SSH_CONNECTION")  # Windows and macOS name no screen, so this is all there is to go by
    if sys.platform not in ("win32", "darwin"):  # over SSH, only DISPLAY can be a screen that SSH itself passes on
        here = bool(os.environ.get("DISPLAY") or (here and os.environ.get("WAYLAND_DISPLAY")))
    for pdf in pdfs if here else ():
        with contextlib.suppress(OSError):  # no program for PDFs: Windows says so with an error
            if sys.platform == "win32":
                os.startfile(pdf)  # noqa: S606 - a PDF that this command has just made
            elif sys.platform == "darwin":
                _start(["open", str(pdf)])
            elif shutil.which("xdg-open"):
                _start(["xdg-open", str(pdf)])


def _start(command: Sequence[str]) -> None:
    """Start a program and leave it running, without what it prints."""
    subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def looked_at(cfg: Config | None) -> dict[Path, tuple[int, int]]:
    """When each file that shapes the preview was last changed, and its size."""
    paths = [settings_file.config_path()]
    if cfg:
        folder = master_cv.cv_folder(cfg)
        named = [folder / at for name in ("logo", "photo") if (at := theme.image(cfg, name))]
        inside = sorted((folder / "fonts").iterdir()) if (folder / "fonts").is_dir() else []
        paths += [Path(cfg["master_cv_path"]), Path(cfg["master_cv"] or cfg["master_cv_path"]), *named, *inside]
    out = {}
    for path in paths:
        try:
            now = path.stat()
        except OSError:  # not there, or gone while an editor saves it
            out[path] = (0, 0)
        else:
            out[path] = (now.st_mtime_ns, now.st_size)
    return out


def main() -> None:
    me = files.program()
    ap = ui.parser(
        "See your CV and a sample letter in the look that is set, before any draft. No AI and no network.",
        [f"{me} preview", f"{me} preview --all", f"{me} preview --theme banner", f"{me} preview --watch"],
    )
    ap.add_argument("--theme", choices=tuple(theme.THEMES), help="show this theme, whatever config.toml says")
    ap.add_argument("--all", action="store_true", help="show your CV in every theme, without the letter")
    ap.add_argument("--watch", action="store_true", help="print again each time you save a change, until Ctrl+C")
    ap.add_argument("--no-open", action="store_true", help="only print the paths, and open nothing")
    args = ap.parse_args()
    if args.all and args.theme:
        ap.error("--all shows every theme, so leave out --theme")
    opens = ui.interactive() and not args.no_open
    cfg: Config | None = None
    while True:
        before = looked_at(cfg)
        good = False
        try:
            cfg, why = chosen()
            before = looked_at(cfg)
            pdfs, good = show(cfg, why, args.theme or "", args.all)
        except (draft.DraftError, render.RenderError, SystemExit) as e:
            if not args.watch:
                raise SystemExit(draft.said(e)) from None
            ui.fail(draft.said(e))
        else:
            if opens:
                open_in_viewer(pdfs)
                opens = False  # a viewer shows the new print by itself
        if not args.watch:
            sys.exit(0 if good else 1)
        ui.say()
        ui.say("Waiting for you to save a change. Ctrl+C ends it.")
        try:
            while looked_at(cfg) == before:
                time.sleep(WATCH)
        except KeyboardInterrupt:
            with ui.writing():
                print(file=sys.stderr)
            return
        ui.say()


if __name__ == "__main__":
    main()
