"""Bring an archived role back to the board, as Shortlisted."""

from __future__ import annotations

from pathlib import Path

from . import binned, cards, draft, files, names, roles, ui, yaml_text
from .settings_file import Config, config


def restore(cfg: Config, name: str) -> Path:
    """Bring an archived role back to the board, as Shortlisted. `name` is, or uniquely contains, its folder's name."""
    hits = [d for d in sorted(roles.archive_dir(cfg).glob("*")) if d.is_dir() and name.lower() in d.name.lower()]
    exact = [d for d in hits if d.name.lower() == name.lower()]
    if not (exact or len(hits) == 1):
        raise ui.no_match(name, hits, roles.archive_dir(cfg), "archived role")
    folder = (exact or hits)[0]
    target = Path(cfg["roles_dir"]) / folder.name
    if target.exists():
        raise SystemExit(
            f"Your tracker's Roles folder already has {folder.name}, so the archived one cannot be restored over it. "
            "Rename or remove one of the two folders, then restore again."
        )
    index = folder / f"{roles.INDEX}.md"
    text = files.note_text(index)
    was = yaml_text.frontmatter(text, "status")
    try:  # out of Archive, nothing else says that you may have applied for it
        binned.mark_restored(cfg, folder)
    except OSError as e:
        raise SystemExit(binned.not_marked(cfg, folder, e, "the role was not restored")) from e
    cards.restored(folder.name, text)
    # The status first: back on the board as Not applying, it would be archived again within seconds.
    if not draft.set_status(index, names.SHORTLISTED, only_from=was):
        raise SystemExit(f"{folder.name} changed while it was being restored. Run the command again.")
    try:
        roles.move(folder, target)
    except roles.BusyError:
        draft.set_status(index, was, only_from=names.SHORTLISTED)  # it stays archived, so it keeps the status it had
        raise SystemExit(
            f"{folder.name} could not be moved back: a file in it is open in another program. "
            f"Close it and run {files.program()} restore again."
        ) from None
    return target


def main() -> None:
    """./rolecrawl restore "<Company>": bring a role back from Archive/ to the board, as Shortlisted."""
    ap = ui.parser(
        f"Bring a role you moved to {names.NOT_APPLYING} back to the board, as {names.SHORTLISTED}.",
        [f'{files.program()} restore "Acme"'],
    )
    ap.add_argument("role", help="a company's name, or any unique part of the archived role's folder name")
    args = ap.parse_args()
    cfg = config()
    roles.stop_without_vault(cfg)
    target = restore(cfg, args.role)
    ui.ok(f"Restored {target.name}", f"it's back on the board under {names.SHORTLISTED}")
