#!/usr/bin/env python3
"""Move role notes from one file each into one folder each.

Usage, from the project folder:
  ./rolecrawl migrate           show what would change, and change nothing
  ./rolecrawl migrate --apply   do it, after backing up

For each "<Company>, <Role>.md" in the Roles folder it makes "Roles/<Company>, <Role> - <Location>/":

- Index.md: the note's properties and body, minus the two sections that move out;
- Ad.md: the advert, from the documents folder's "Job advert.md", or else from a saved run;
- Research.md: the note's "Company research" section, then the documents folder's
  "Company research.md" (the deep research) if there is one;
- Application Documents.md: links to the files in the role's documents folder.

It also renames the role's documents folder to match, moves "Job advert.md" and "Company
research.md" out of it (they now live in the vault) into the backup, rewrites [[links]] to
the old notes anywhere in the vault, and renames the role in the saved fingerprints.

Before changing anything it copies the Roles folder and the moved files to
backups/migrate-roles-<date>/ in your data folder (~/.local/share/rolecrawl). Notes already in folders are left alone.
"""

from __future__ import annotations

import copy
import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from . import changes, files, restructure, roles, ui
from .common import BACKUPS, LISTINGS, REVIEWS, Config, config, load_state, note_lock, write_note
from .liveness import frontmatter

MOVED_OUT = ("Company research", "Documents")  # sections that become their own notes
# This command writes the four notes as they were before Company and Application: restructure.py
# brings them up to date straight after, so there is one place that knows the current layout.
RESEARCH, DOCUMENTS = restructure.OLD_RESEARCH, restructure.OLD_DOCUMENTS
DEEP_START = restructure.DEEP_START


def research_note(light: list[str] | None = None, deep: str | None = None) -> str:
    """The older Research.md: the light research, then the deep research if there is any."""
    lines = ["---", "tags:", "  - job-research", "---", ""]
    if light:
        lines += light
    if deep:
        lines += [deep.strip(), ""]
    return "\n".join(lines)


def sections(body: str) -> tuple[str, dict[str, str]]:
    """A note body split into what stays and the "## " sections that move out, by heading."""
    parts = re.split(r"(?m)^(?=## )", body)
    keep, out = [], {}
    for part in parts:
        heading = part.splitlines()[0][3:].strip() if part.startswith("## ") else ""
        if heading in MOVED_OUT:
            out[heading] = part.split("\n", 1)[1].strip() if "\n" in part else ""
        else:
            keep.append(part)
    return "".join(keep).rstrip() + "\n", out


def saved_listing(url: str) -> dict[str, Any] | None:
    """The listing for an advert URL from any saved run, newest first."""
    for f in sorted(REVIEWS.glob("*_reviewed.json"), reverse=True) + sorted(
        LISTINGS.glob("*_listings.json"), reverse=True
    ):
        try:
            listings: list[dict[str, Any]] = json.loads(f.read_text(encoding="utf-8"))
            for j in listings:
                if j.get("url") == url and j.get("text"):
                    return j
        except ValueError:
            continue
    return None


def ad_from_file(text: str, url: str) -> str:
    """Ad.md from an older "Job advert.md" (its own title dropped), ending with the source link."""
    body = re.sub(r"\A# .*\n+", "", text.strip() + "\n").strip()
    # An advert with nothing but its title leaves no blank lines where its text would be.
    body = "\n\n---\n\n".join(p for p in (body, f"Source: [{url}]({url})" if url else "") if p)
    return "---\ntags:\n  - job-advert\n---\n" + (f"\n{body}\n" if body else "")


def plan(cfg: Config) -> list[dict[str, Any]]:
    """What would move where, one entry per flat role note."""
    out: list[dict[str, Any]] = []
    taken: set[str] = set()  # names already planned, lower case: file systems may ignore case
    for old in roles.flat_notes(cfg):
        text = old.read_text(encoding="utf-8")
        company, title = frontmatter(text, "company") or old.stem.split(",")[0], frontmatter(text, "role")
        name = roles.folder_name(company, title or old.stem, roles.where_label(frontmatter(text, "remote")) or "Remote")
        docs_old = cfg["apps_dir"] / old.stem if cfg["apps_dir"] else None
        docs_new = cfg["apps_dir"] / name if cfg["apps_dir"] else None
        docs_old = docs_old if docs_old and docs_old.is_dir() else None
        # Two old notes can come out with the same folder name ("Acme, Engineer" and "Acme, Engineer (UK)"),
        # so a clash is found here, before anything moves, rather than halfway through.
        if name.lower() in taken:
            why = "another note above moves there"
        elif (cfg["roles_dir"] / name).exists():
            why = "already there"
        elif docs_new and docs_new.exists() and docs_old != docs_new:
            why = "its documents folder name is taken"
        else:
            why = ""
        taken.add(name.lower())
        out.append(
            {
                "old": old,
                "name": name,
                "company": company,
                "title": title,
                "docs_old": docs_old,
                "docs_new": docs_new,
                "skip": why,
            }
        )
    return out


def relink(vault: Path, cfg: Config, renames: dict[str, str], apply: bool) -> int:
    """Point [[Old name]] and [[Old name|label]] links at the new Index notes. Returns notes changed."""
    if not renames:
        return 0
    # [[Name]], [[Name|label]], [[Name#Heading]] and ![[Name#Heading]] (the ! stays where it is).
    pattern = re.compile(r"\[\[(" + "|".join(map(re.escape, renames)) + r")(#[^\]|]*)?(\|[^\]]*)?\]\]")
    changed = 0
    for note in vault.rglob("*.md"):
        if restructure.NOT_NOTES & set(note.parts):
            continue
        with note_lock():
            if (t := restructure.text_to_relink(note)) is None:
                continue
            new = pattern.sub(
                lambda m: (
                    f"[[{cfg['roles_folder']}/{renames[m.group(1)]}/{roles.INDEX}"
                    f"{m.group(2) or ''}{m.group(3) or '|' + m.group(1)}]]"
                ),
                t,
            )
            if new != t:
                changed += 1
                if apply:
                    write_note(note, new)
    return changed


def main() -> None:
    ap = ui.parser(__doc__.split("\n\n")[0], [f"{files.program()} migrate", f"{files.program()} migrate --apply"])
    ap.add_argument("--apply", action="store_true", help="make the changes (without it, only show them)")
    ap.add_argument("--dry-run", action="store_true", help="only show the changes, as it does without --apply")
    args = ap.parse_args()
    if args.apply and args.dry_run:
        ap.error("--apply and --dry-run ask for opposite things: use one")
    cfg = config()
    roles.stop_without_vault(cfg, preview=not args.apply)  # it would say that every role has its own folder
    moves = plan(cfg)
    if not moves:
        ui.ok("Nothing to move", f"every role in {ui.short(cfg['roles_dir'])} already has its own folder")
        return
    with ui.result():  # the plan is what's asked for: stdout
        preview(cfg, moves)
    if not args.apply:
        ui.hint("Nothing changed. Run again with --apply to do it.")
        return

    files.make_dir(BACKUPS)
    backup = BACKUPS / f"migrate-roles-{datetime.now():%Y-%m-%d-%H%M%S}"
    shutil.copytree(cfg["roles_dir"], backup / "Roles")
    ui.ok(f"Backed up the Roles folder to {ui.short(backup)}")
    fps = load_state("fingerprints.json", {})
    loaded = copy.deepcopy(fps)
    # Before any note moves: one that has moved is planned no more, so a later run would not come back for its links.
    renames = {m["old"].stem: m["name"] for m in moves if not m["skip"]}
    ui.ok(f"Updated links in {relink(Path(cfg['vault']), cfg, renames, apply=True)} notes")
    done: dict[str, str] = {}  # old note name: new folder name, for each note moved so far
    try:
        for m in moves:
            if not m["skip"]:
                move(cfg, m, backup, fps, done)
    finally:
        # Even if a note fails partway, the ones already moved (their old files deleted) get their
        # fingerprints updated, or a re-run, which no longer sees them, could never fix them.
        changes.save(fps, loaded)  # only the renamed entries, merged with what a run stored meanwhile
    ui.say(f"Done. Run {files.program()} init to bring the notes up to the current layout.")


def preview(cfg: Config, moves: list[dict[str, Any]]) -> None:
    """Show each move and skip, and how many notes link to the roles that would move."""
    for m in moves:
        if m["skip"]:
            ui.warn(m["old"].stem, f"skipped: {m['skip']}")
        else:
            folder = ui.short(f"Roles/{m['name']}/")
            ui.item(f"{m['old'].stem}  {ui.symbol('→', '->')}  {folder}")
        if m["docs_old"] and m["docs_old"] != m["docs_new"] and not m["skip"]:
            ui.hint(f"documents folder renamed to {m['name']}")
    if skipped := [m for m in moves if m["skip"]]:
        ui.say()
        ui.warn(f"{len(skipped)} skipped", "rename those notes in Obsidian so their names differ, then run this again")
    renames = {m["old"].stem: m["name"] for m in moves if not m["skip"]}
    links = relink(Path(cfg["vault"]), cfg, renames, apply=False)
    ui.say()
    ui.say(f"{len(renames)} roles to move; links to them in {links} notes to update.")


def move(cfg: Config, m: dict[str, Any], backup: Path, fps: dict[str, Any], done: dict[str, str]) -> None:
    """Move one note into its folder as Index, Ad and Research, and note it in `done` and the fingerprints."""
    old: Path = m["old"]
    text = old.read_text(encoding="utf-8")
    head, sep, body = text.partition("\n---\n")
    keep, out = sections(body)
    folder = cfg["roles_dir"] / m["name"]
    folder.mkdir()
    url = frontmatter(text, "advert")

    docs = m["docs_old"]
    ad_file = docs / "Job advert.md" if docs else None
    deep_file = docs / "Company research.md" if docs else None
    write_note(folder / f"{roles.AD}.md", advert(ad_file, url))
    light = ["## Overview", "", out["Company research"], ""] if out.get("Company research") else None
    write_note(folder / f"{RESEARCH}.md", research_note(light, deep_research(deep_file)))
    # A note with no body keeps one blank line after its properties, not two.
    kept = keep.rstrip() + "\n\n" if keep.strip() else "\n"
    write_note(folder / f"{roles.INDEX}.md", head + sep + kept + "\n".join(footer(cfg, m["name"])))

    if docs:
        moved = backup / "Documents" / docs.name
        for f in (ad_file, deep_file):
            if f and f.exists():
                moved.mkdir(parents=True, exist_ok=True)
                shutil.move(str(f), moved / f.name)
        if m["docs_new"] != docs:
            docs.rename(m["docs_new"])
    old.unlink()
    done[old.stem] = m["name"]
    if f"tracked:{old.stem}" in fps:
        fps[f"tracked:{m['name']}"] = fps.pop(f"tracked:{old.stem}")
    ui.ok(f"Moved {m['name']}")


def advert(ad_file: Path | None, url: str) -> str:
    """Ad.md: from the documents folder's "Job advert.md", or else a saved run, or else a link to the advert."""
    if ad_file and ad_file.exists():
        return ad_from_file(ad_file.read_text(encoding="utf-8"), url)
    if job := saved_listing(url):
        return roles.ad_note(job)
    return f"---\ntags:\n  - job-advert\n---\n\nNo copy of the advert was saved. Source: [{url}]({url})\n"


def deep_research(deep_file: Path | None) -> str | None:
    """The documents folder's "Company research.md" as Research.md's "In depth" section, or None."""
    if not (deep_file and deep_file.exists()):
        return None
    deep_md = re.sub(r"(?m)^# .*\n", "", deep_file.read_text(encoding="utf-8"), count=1).strip()
    return f"{DEEP_START}\n\n## In depth\n\n" + re.sub(r"(?m)^## ", "### ", deep_md)


def footer(cfg: Config, name: str) -> list[str]:
    """The lines that end Index.md, linking the role's other notes."""
    return [
        "## In this folder",
        "",
        f"- {roles.link(cfg, name, roles.AD, 'The advert, word for word')}",
        f"- {roles.link(cfg, name, RESEARCH, 'Company research')}",
        f"- {roles.link(cfg, name, DOCUMENTS, 'Application documents')}",
        "",
    ]


if __name__ == "__main__":
    main()
