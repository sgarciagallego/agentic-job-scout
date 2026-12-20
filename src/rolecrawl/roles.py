"""Where each role's notes live in the vault, and the notes that sit beside its Index.

Every role gets a folder in the tracker's Roles/ folder, named "<Company>, <Role> - <Location>":

  Index.md                     the tracker's note: properties, fit, pay and what to check
  Ad.md                        the advert, word for word, ending with a link to the source
  Research.md                  mission, values, culture, benefits and what employees say
  Application Documents.md     links to the tailored CV, cover letter and other files on this computer

The tracker reads only Index.md. The tailored documents themselves live outside the vault, in
`documents_dir`, in a folder with the same name as the role's.
"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import quote

from .common import Config, Job, today

INDEX, AD, RESEARCH, DOCUMENTS = "Index", "Ad", "Research", "Application Documents"
UNSAFE = re.compile(r'[\\/:*?"<>|#^\[\]]')  # characters Obsidian or the file system can't use in a name


def where_label(remote: str | None) -> str:
    """The location part of a folder name, from the review's remote value."""
    return "Remote" if not remote or remote == "Unclear" else remote


def folder_name(company: str, title: str, where: str) -> str:
    """'Company, Role - Location', without characters a file name can't hold.

    The location is left off when the title already names it, so "Frontend Engineer (UK)"
    doesn't become "Frontend Engineer (UK) - UK".
    """
    name = f"{company}, {title}"
    if where and not re.search(rf"(?<!\w){re.escape(where)}(?!\w)", title, re.I):
        name += f" - {where}"
    # Removing a character can leave two spaces ("Next.js / TypeScript"), so close those up. Cut first,
    # then trim: a cut can leave a trailing space or dot, which Windows and some sync tools reject.
    return re.sub(r"\s{2,}", " ", UNSAFE.sub("", name))[:120].strip().rstrip(". ")


def index_notes(cfg: Config) -> list[Path]:
    """Every role's Index.md, sorted by folder name."""
    return sorted(cfg["roles_dir"].glob(f"*/{INDEX}.md"))


def flat_notes(cfg: Config) -> list[Path]:
    """Role notes still in the older one-file layout, which the pipeline no longer reads.

    Only notes with company and role properties count, so a folder note or README in Roles/
    doesn't stop every run or get migrated as a role.
    """
    if not cfg["roles_dir"].is_dir():
        return []
    return [p for p in sorted(cfg["roles_dir"].glob("*.md")) if is_role_note(p.read_text())]


def is_role_note(text: str) -> bool:
    """Whether a note's frontmatter has the company and role properties every role note has."""
    if not text.startswith("---\n"):
        return False
    head = text.split("\n---", 1)[0]
    return bool(re.search(r"^company:", head, re.M) and re.search(r"^role:", head, re.M))


def name_of(index: Path) -> str:
    """A role's name: its folder's."""
    return index.parent.name


def link(cfg: Config, name: str, note: str = INDEX, label: str | None = None) -> str:
    """A wiki link to one of a role's notes by its full vault path, so 20 notes called Index can't clash."""
    return f"[[{cfg['roles_folder']}/{name}/{note}|{label or name}]]"


def file_url(p: Path) -> str:
    """A file:// link to a file on this computer, safe as a Markdown link target."""
    return "<file://" + quote(str(p)) + ">"


def ad_note(job: Job, company: str) -> str:
    """Ad.md: the advert as the board gave it, then where it came from."""
    head = ["---", "tags:", "  - job-advert", "---", "", f"# {company}: {job['title']}", ""]
    facts = [f"- **Location:** {job['loc'] or 'not given'}"]
    if job.get("pay"):
        facts.append(f"- **Pay:** {job['pay']}")
    if job.get("employment"):
        facts.append(f"- **Employment:** {job['employment']}")
    body = (job.get("text") or "").strip() or "The board gave no advert text: open the link below to read it."
    return (
        "\n".join(
            [
                *head,
                *facts,
                "",
                "---",
                "",
                body,
                "",
                "---",
                "",
                f"Source: [{job['src']}]({job['url']}), copied {today()}.",
            ]
        )
        + "\n"
    )


def research_note(name: str, light: list[str] | None = None, deep: str | None = None) -> str:
    """Research.md: the light research from the daily run, and the deep research once it's done."""
    lines = ["---", "tags:", "  - job-research", "---", "", f"# {name}: company research", ""]
    if light:
        lines += light
    if deep:
        lines += [deep.strip(), ""]
    if not light and not deep:
        lines += ['Not researched yet. Run `./rolecrawl research "' + name + '"` before you apply.', ""]
    return "\n".join(lines)


DEEP_START = "<!-- deep research -->"


def with_deep(existing: str, deep_md: str) -> str:
    """Research.md with its deep section replaced (or added), keeping the light research above it."""
    keep = existing.split(DEEP_START, 1)[0]
    keep = re.sub(r"^Not researched yet\..*\n?", "", keep, flags=re.M).rstrip()
    return f"{keep}\n\n{DEEP_START}\n\n{deep_md.strip()}\n"


def documents_folder(cfg: Config, name: str) -> Path | None:
    """The folder for this role's tailored documents, or None when documents_dir isn't set."""
    return cfg["apps_dir"] / name if cfg.get("apps_dir") else None


def documents_note(cfg: Config, name: str) -> str:
    """Application Documents.md: a link to every file in the role's documents folder."""
    lines = ["---", "tags:", "  - job-documents", "---", "", f"# {name}: application documents", ""]
    folder = documents_folder(cfg, name)
    if folder is None:
        return "\n".join(
            [*lines, "No documents folder is set. Set `documents_dir` in config.toml to keep tailored CVs here.", ""]
        )
    files = sorted(p for p in folder.glob("*") if p.is_file() and not p.name.startswith(".")) if folder.is_dir() else []
    lines += [f"Folder: [{folder}]({file_url(folder)})", ""]
    if files:
        lines += [f"- [{p.name}]({file_url(p)})" for p in files]
    else:
        lines.append("Nothing yet. Files you save in the folder above are listed here after the next run.")
    lines += ["", "Written by the pipeline: edits here are replaced. Put notes in Index instead.", ""]
    return "\n".join(lines)


def refresh_documents(cfg: Config) -> int:
    """Rewrite each role's Application Documents.md whose file list changed. Returns how many changed.

    Notes that are already right are left alone: every write is a new revision for sync tools
    such as Obsidian LiveSync.
    """
    changed = 0
    for index in index_notes(cfg):
        p = index.parent / f"{DOCUMENTS}.md"
        text = documents_note(cfg, name_of(index))
        if not p.exists() or p.read_text() != text:
            p.write_text(text)
            changed += 1
    return changed
