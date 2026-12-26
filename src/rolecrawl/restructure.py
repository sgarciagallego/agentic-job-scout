"""Bring role folders from the older layout to the current one (see roles.py).

Offered by `./rolecrawl init`, which shows what will change and asks first. Until it's done,
every other command stops: a run would write new roles beside old ones the tracker can't read.

For each role folder still in the older layout:

- Index.md: `skills_fit` becomes `skills`, `remote` becomes `location` in words, `mission`
  gives way to `values` (empty until the role is rated), and `closes` is added. The body is
  rewritten into Summary, Fit, Before you apply and My notes. A section it doesn't
  recognise is yours, so it moves under My notes untouched.
- Ad.md: the location, pay and employment lines go (they're properties of Index), and the
  source line becomes properties. The advert text is kept word for word.
- Research.md becomes Company.md (the company) and Application.md (what the letter needs).
- Application Documents.md goes: Application.md lists the documents.

The whole Roles folder is copied to backups/restructure-roles-<date>/ in your data folder
(~/.local/share/rolecrawl) before anything changes, and no note is changed in place: each new
note is written, then the old one removed.
"""

from __future__ import annotations

import re
import shutil
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime
from functools import partial
from pathlib import Path

from . import binned, files, properties, roles, ui
from .saved_files import BACKUPS, note_lock
from .settings_file import Config, config
from .vault_files import CHANGE_TRIES, NoteChangedError, write_note
from .yaml_text import frontmatter

# Folders in the vault whose Markdown files are not notes of it: a copy in the bin stays as it went there.
NOT_NOTES = {".obsidian", ".trash", binned.NAME}
OLD_RESEARCH, OLD_DOCUMENTS = "Research", "Application Documents"
DEEP_START = "<!-- deep research -->"
OLD_PROPERTIES = re.compile(r"^(skills_fit|remote|mission):", re.M)
# Where each part of the older deep research goes in Application.md.
DEEP_TO_APPLICATION = {
    "Their words": roles.THEIR_WORDS,
    "Must-haves against the evidence": roles.MUST_HAVES,
    "Gaps for the letter": roles.LETTER_GAPS,
    "Who to address": roles.ADDRESS,
    "Tone": roles.ADDRESS,
    "Possible reasons to want this job": roles.REASONS,
    "How the letter could open": roles.OPENINGS,
    "Questions to ask them": roles.QUESTIONS,
}
# What the light research's points were called before they matched Company.md's sections.
OLD_LABELS = {
    "What they stand for": "Mission",
    "Values and culture": "Values",
    "What engineers say": "What employees say",
}
STAMP = re.compile(r"(?m)^Researched (\d{4}-\d{2}-\d{2}) by Claude.*\n?")


def old_layout(folder: Path, skip_cloud: bool = False) -> bool:
    """Whether a role folder still has an older note or older properties.

    The Index is read through files.read_note, so one only in the cloud is downloaded or stops, naming it. With
    `skip_cloud`, for the watcher's check every minute, one only in the cloud is left unread and counts once downloaded.
    """
    index = folder / f"{roles.INDEX}.md"
    if (folder / f"{OLD_RESEARCH}.md").exists() or (folder / f"{OLD_DOCUMENTS}.md").exists():
        return True
    if not index.exists() or (skip_cloud and files.in_cloud(index)):
        return False
    return bool(OLD_PROPERTIES.search(files.read_note(index).split("\n---", 1)[0]))


def pending(cfg: Config, skip_cloud: bool = False) -> list[Path]:
    """The role folders still in the older layout. `skip_cloud` is for the watcher, as in old_layout."""
    if not cfg["roles_dir"].is_dir():
        return []
    return [d for d in sorted(cfg["roles_dir"].iterdir()) if d.is_dir() and old_layout(d, skip_cloud)]


def pending_now() -> bool:
    """Whether any role needs converting, for the check before each command. False when there are no settings yet."""
    try:
        return bool(pending(config()))
    except files.InCloud:  # a note to check that the system will not download: the command stops, naming it
        raise
    except (OSError, SystemExit):  # a vault that cannot be read: the command's own check says so
        return False


def location_words(remote: str) -> str:
    """The older `remote` value as the words `location` now holds."""
    if remote in ("", "Unclear"):
        return "Remote, country not stated"
    return "Remote, worldwide" if remote == "Worldwide" else f"Remote, {remote}"


def new_properties(head: str) -> str:
    """Index's frontmatter with the renamed properties, every other line as it was."""
    out = []
    for line in head.splitlines():
        if line.startswith("skills_fit:"):
            out.append("skills:" + line[len("skills_fit:") :])
        elif line.startswith("remote:"):
            out.append(f'location: "{location_words(line[7:].strip().strip(chr(34)))}"')
        elif line.startswith("mission:"):
            out.append("values:")
        else:
            out.append(line)
        if line.startswith("posted:") and not re.search(r"^closes:", head, re.M):
            out.append("closes:")
    return "\n".join(out)


def as_bullets(text: str, label: str = "") -> list[str]:
    """Points separated by semicolons or lines, as list items, each with a bold label when one is given."""
    points = [re.sub(r"^- ", "", p.strip()).rstrip(".") for p in re.split(r";\s+|\n+", text or "") if p.strip()]
    return [f"- **{label}:** {p}." if label else f"- {p[0].upper()}{p[1:]}" for p in points]


def new_index(text: str, link_line: str) -> str:
    """An older Index.md in the current layout. A title already in the note is carried across as it is."""
    head, _, rest = text.partition("\n---\n")
    top, old = roles.sections(rest)
    skills = frontmatter(text, "skills_fit") or frontmatter(text, "skills")
    title = roles.first_title(top)
    kept_top = "\n".join(line for line in top.splitlines() if line.strip() and line != title)
    before = [
        line.replace("**Note:**", "**Terms:**")
        for line in old.get("Eligibility and pay", "").splitlines()
        if line.startswith("- ") and not line.startswith("- **Listed as:**")
    ]
    before += as_bullets(old.get("Listing age", ""), "Advert age")
    before += as_bullets(old.get("Advert edited", ""), "Advert edited")
    before += as_bullets(old.get("Check before applying", ""), "Check")
    before += [line for line in old.get(roles.BEFORE, "").splitlines() if line.strip()]
    known = {
        "Eligibility and pay", "What they do", "Why it fits", "Gaps and notes", "Listing age", "Advert edited",
        "Check before applying", "In this folder", roles.SUMMARY, roles.FIT, roles.GAPS, roles.BEFORE, roles.DETAILS,
        roles.MY_NOTES,
    }  # fmt: skip
    mine = [kept_top] if kept_top else []
    mine += [old[roles.MY_NOTES]] if old.get(roles.MY_NOTES) else []
    mine += [f"### {h}\n\n{b}" for h, b in old.items() if h not in known]
    why = old.get("Why it fits", "")
    gaps = as_bullets(old.get(roles.GAPS) or old.get("Gaps and notes", ""), "Gap")
    fit = old.get(roles.FIT) or "\n".join(
        [
            f"- **Skills ({skills}):** {why}" if why else f"- **Skills ({skills}):** not recorded.",
            "- **Values:** not rated.",
        ]
    )
    body = {
        roles.SUMMARY: old.get(roles.SUMMARY) or old.get("What they do") or "",
        roles.FIT: "\n".join([fit, *(g for g in gaps if g != "- **Gap:** None found.")]),
        roles.BEFORE: "\n".join(before),
        roles.DETAILS: old.get(roles.DETAILS, ""),
    }
    body = {h: text for h, text in body.items() if text.strip()} | {
        roles.MY_NOTES: "\n\n".join(mine) or roles.YOUR_NOTES
    }
    titled = [title, ""] if title else []
    return roles.with_sections("\n".join([new_properties(head), "---", "", *titled, link_line, ""]), body)


def new_ad(text: str, index: str) -> str:
    """An older Ad.md as the advert alone, with its link, source and copy date as properties. A title already there stays."""
    body = text.partition("\n---\n")[2] if text.startswith("---\n") else text
    title = roles.first_title(body)
    body = roles.without_title(body, title).strip()
    copied = re.search(r"copied (\d{4}-\d{2}-\d{2})", body)
    body = re.sub(r"\n+---\n+Source: .*\Z", "", body).strip()  # the source line, now properties
    facts, rule, advert = body.partition("\n---\n")
    if rule and all(line.startswith("- **") for line in facts.splitlines() if line.strip()):
        body = advert.strip()  # the location, pay and employment lines, now properties of Index
    head = [
        "---",
        f'advert: "{frontmatter(index, "advert")}"',
        f'source: "{frontmatter(index, "source")}"',
        f"copied: {copied.group(1) if copied else ''}".rstrip(),
        "---",
        "",
        *([title, ""] if title else []),
    ]
    return "\n".join([*head, body, ""])


def split_research(text: str) -> tuple[dict[str, str], dict[str, str], str, str]:
    """An older Research.md as (Company sections, Application sections, depth, date researched)."""
    body = text.partition("\n---\n")[2] if text.startswith("---\n") else text
    stamp = STAMP.search(body)
    body = STAMP.sub("", body).replace(
        "Check anything you'll rely on, and confirm the reasons to want the job before they're used.", ""
    )
    light_md, _, deep_md = body.partition(DEEP_START)
    if not deep_md and "## In depth" in light_md:
        light_md, _, deep_md = light_md.partition("## In depth")
    company: dict[str, str] = {}
    overview = roles.sections(light_md)[1].get("Overview", "")
    points, _, listed = overview.partition("Sources:")
    earlier = []
    # Each point runs from its bold label to the next one, so a point that is itself a list stays whole.
    for m in re.finditer(r"(?ms)^- \*\*(.+?):\*\* (.*?)(?=^- \*\*.+?:\*\* |\Z)", points):
        heading, found = OLD_LABELS.get(m.group(1), m.group(1)), m.group(2).strip()
        if heading not in roles.COMPANY_SECTIONS:
            earlier.append(f"### {m.group(1)}\n\n{found}")
        elif found != roles.NOT_FOUND:
            company[heading] = f"{company[heading]}\n\n{found}" if heading in company else found
    sources = [line for line in listed.splitlines() if line.startswith("- ")]
    application: dict[str, str] = {}
    parts = re.split(r"(?m)^### +(.+?) *$", deep_md.replace("## In depth", ""))
    for heading, raw in zip(parts[1::2], parts[2::2], strict=True):
        part = raw.strip()
        if heading == "Sources":
            sources += [line for line in part.splitlines() if line.strip()]
        elif heading in DEEP_TO_APPLICATION:
            to = DEEP_TO_APPLICATION[heading]
            application[to] = f"{application[to]}\n\n{part}" if to in application else part
        else:  # "The company", and anything the older prompt wasn't asked for
            earlier.append(f"### {heading}\n\n{part}")
    if sources:
        company["Sources"] = "\n".join(dict.fromkeys(sources))
    if earlier:
        company[roles.EARLIER] = "\n\n".join(earlier)
    depth = "deep" if deep_md.strip() else ("light" if company else "")
    return company, application, depth, stamp.group(1) if stamp else ""


def convert(folder: Path, cfg: Config) -> None:
    """Bring one role folder to the current layout: new notes written, then the older ones removed."""
    name = folder.name
    index_path = folder / f"{roles.INDEX}.md"
    index = index_path.read_text(encoding="utf-8")
    links = " · ".join(
        f"[[{cfg['roles_folder']}/{name}/{note}|{label}]]"
        for note, label in ((roles.AD, "Advert"), (roles.COMPANY, "Company"), (roles.APPLICATION, "Application"))
    )
    research = folder / f"{OLD_RESEARCH}.md"
    company, application, depth, when = (
        split_research(research.read_text(encoding="utf-8")) if research.exists() else ({}, {}, "", "")
    )
    company_path = folder / f"{roles.COMPANY}.md"
    if not company_path.exists():
        earlier = company.pop(roles.EARLIER, "")
        note = roles.company_note(company, depth, when)
        if depth:  # a note this old is from when Claude was the only AI
            note = note.replace(roles.RESEARCHED[depth], roles.BY_CLAUDE[depth], 1)
        if earlier:
            note += f"\n## {roles.EARLIER}\n\n{roles.with_earlier(earlier)}\n"
        write_note(company_path, note)
    application_path = folder / f"{roles.APPLICATION}.md"
    if not application_path.exists():
        write_note(
            application_path,
            roles.log_line(roles.application_note(cfg, name, application), "moved to the current note layout."),
        )
    ad = folder / f"{roles.AD}.md"
    if ad.exists() and not ad.read_text(encoding="utf-8").startswith("---\nadvert:"):
        write_note(ad, new_ad(ad.read_text(encoding="utf-8"), index))
    if OLD_PROPERTIES.search(index.split("\n---", 1)[0]) or "## In this folder" in index:
        write_note(index_path, properties.brought_up(cfg, index_path, new_index(index, links)))
    for old in (research, folder / f"{OLD_DOCUMENTS}.md"):
        old.unlink(missing_ok=True)


def relinked(note: Path, change: Callable[[str], str], write: bool = True) -> bool:
    """Change the links in any note of yours, and say whether it has any to change. One you save meanwhile is read again."""
    with note_lock():
        for _ in range(CHANGE_TRIES):
            if (text := text_to_relink(note)) is None or (new := change(text)) == text:
                return False
            if not write:
                return True
            with suppress(NoteChangedError):
                write_note(note, new, text.encode("utf-8"))
                return True
    ui.warn(f"{ui.short(note)} kept changing, so links in it were left as they are")
    return False


def text_to_relink(note: Path) -> str | None:
    """The text of any note of yours, with its own line endings, or None with a warning when it is not UTF-8."""
    try:
        return note.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        ui.warn(f"{ui.short(note)} is not UTF-8 text, so links in it were left as they are")
        return None


def relink(cfg: Config) -> int:
    """Point links to a role's Research or Application Documents note at Company or Application. Returns notes changed."""
    pattern = re.compile(
        r"(\[\["
        + re.escape(cfg["roles_folder"])
        + r"/[^\]|#]*?/)("
        + OLD_RESEARCH
        + "|"
        + OLD_DOCUMENTS
        + r")(?=[|#\]])"
    )

    def new_name(m: re.Match[str]) -> str:
        return str(m.group(1)) + (roles.COMPANY if m.group(2) == OLD_RESEARCH else roles.APPLICATION)

    changed = 0
    for note in Path(cfg["vault"]).rglob("*.md"):
        if NOT_NOTES & set(note.parts):
            continue
        changed += relinked(note, partial(pattern.sub, new_name))
    return changed


def apply(cfg: Config) -> tuple[Path | None, int, int]:
    """Back up the Roles folder, then convert every older role folder. Returns (backup, roles converted, notes relinked).

    With nothing to convert it does nothing, and there is no backup.
    """
    todo = pending(cfg)
    if not todo:
        return None, 0, 0
    files.make_dir(BACKUPS)
    backup = BACKUPS / f"restructure-roles-{datetime.now():%Y-%m-%d-%H%M%S}"
    shutil.copytree(cfg["roles_dir"], backup / "Roles")
    relinked = relink(cfg)  # first: once no folder is left to convert, a later init would not come back for the links
    for folder in todo:
        convert(folder, cfg)
    return backup, len(todo), relinked
