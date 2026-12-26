"""Bring the properties of existing notes to what new ones have (decision 0044).

Offered by `rolecrawl init`, and never needed: what a note has under the earlier name is read as before, and no
command waits for this. In each role's notes, archived ones too, and in the run notes:

- `why_not` is called `dealbreaker`. What you wrote there stays as you wrote it, on one line or on several;
- rolecrawl's own tag goes, and `tags` with it unless a tag of yours is there;
- `depth` goes from the Company note, whose first sentence says Quick research or Full research instead.

Every other byte stays, but for the empty block of a note with no property left and the blank line below it. A line in
a form that rolecrawl never wrote and cannot read for certain stays too.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from . import files, names, roles, ui, yaml_text
from .index_note import Role, both_reasons
from .settings_file import Config

# The tag rolecrawl gave each note, by the note's name. Any other tag is yours.
OWN_TAGS = {
    roles.INDEX: names.INDEX_TAG,
    roles.AD: "job-advert",
    roles.COMPANY: "job-company",
    roles.APPLICATION: "job-application",
}
RUN_TAG = "job-run"
# The properties at the top of a note. A few editors put a byte order mark before them, which stays
_PROPERTIES = re.compile(r"\A(\ufeff?---[ \t]*\r?\n)((?:(?!---[ \t]*(?:\r?\n|\Z))[^\n]*\n)*)(---[ \t]*(?:\r?\n|\Z))")
_ITEM = re.compile(r"""[^"'\[\]{}#]*|"[^"]*"|'[^']*'""")  # one item of a list on one line, whole with its quotes
_COMMENT = re.compile(r"(?:^|\s)#")  # it ends a bare value, and is words of yours


@dataclass
class Found:
    """The notes to change, by what changes in each. Then those that keep both names, and those only in the cloud, unread."""

    renamed: list[Path] = field(default_factory=list)
    tags: list[Path] = field(default_factory=list)
    depth: list[Path] = field(default_factory=list)
    both: list[Path] = field(default_factory=list)
    cloud: list[Path] = field(default_factory=list)

    @property
    def notes(self) -> list[Path]:
        """Every note to change, once."""
        return list(dict.fromkeys([*self.renamed, *self.tags, *self.depth]))


def find(cfg: Config, notes: Iterable[Path]) -> Found:
    """Which of `notes` (headings.notes) still have one of the three."""
    found = Found()
    for note in notes:
        if files.in_cloud(note):
            found.cloud.append(note)
            continue
        try:
            text = note.read_bytes().decode("utf-8")
        except (OSError, ValueError):  # gone since the folder was listed, or not text: nothing of ours to change
            continue
        for changed, there in (
            (renamed(text) if note.stem == roles.INDEX else text, found.renamed),
            (without_tag(text, tag_of(cfg, note)), found.tags),
            (without_depth(text) if note.stem == roles.COMPANY else text, found.depth),
        ):
            if changed != text:
                there.append(note)
        has_both = all(yaml_text.as_written(text, key) for key in (names.DEALBREAKER.key, names.WHY_NOT))
        if note.stem == roles.INDEX and note not in found.renamed and has_both:
            found.both.append(note)
    return found


def say_what_is_not_shown(cfg: Config, what_does: str) -> None:
    """Say how many notes have a reason under `why_not`, as the tracker's Dealbreaker column does not show it.

    `what_does` names what offers to change them, so a note that keeps both names is not counted. Nor is a role in
    Archive, which is in no view, and a note only in the cloud is not downloaded for this.
    """
    found = 0
    for index in roles.index_notes(cfg):
        try:
            text = "" if files.in_cloud(index) else files.note_text(index)
            if renamed(text) != text and Role(index, False, text).value(names.WHY_NOT):
                found += 1
        except (OSError, ValueError):  # moved since the folder was listed, or not text
            continue
    if found:
        ui.hint(
            f"{found} {'note has' if found == 1 else 'notes have'} a reason under {names.WHY_NOT}, which the "
            f"{names.DEALBREAKER.label} column does not show. {what_does} offers to change that."
        )


def tag_of(cfg: Config, note: Path) -> str:
    """The tag rolecrawl gave this note."""
    return RUN_TAG if note.parent == cfg["runs_dir"] else OWN_TAGS[note.stem]


def brought_up(cfg: Config, note: Path, text: str) -> str:
    """The note's text with all three changes made: one of the changes headings.apply() makes."""
    text = without_tag(text, tag_of(cfg, note))
    if note.stem == roles.INDEX:
        return renamed(text)
    return without_depth(text) if note.stem == roles.COMPANY else text


def renamed(text: str) -> str:
    """An Index note with `why_not` called `dealbreaker`, and every other line as it was.

    With both in it, as when an older version of the board wrote the first again, the reasons are joined on one line.
    Two that cannot be read for certain, or with a comment beside them, stay as they are: both are read.
    """
    if not (m := _PROPERTIES.match(text)):
        return text
    new, old = names.DEALBREAKER.key, names.WHY_NOT
    lines = re.findall(r"[^\n]*\n", m[2])
    is_old, is_new = _lines_of(lines, old), _lines_of(lines, new)
    if is_old and is_new:
        # An empty one goes, and so does an earlier one that says nothing more
        said_new, said_old = yaml_text.read(text, new), yaml_text.read(text, old)
        if yaml_text.is_empty(text, new):
            lines = [x for i, x in enumerate(lines) if i not in is_new]
        elif said_new is None or said_old is None or _has_comment(text, old):
            return text
        else:
            if (said := both_reasons(said_new, said_old)) != said_new:
                if _has_comment(text, new):
                    return text
                end = "\r\n" if lines[is_new[0]].endswith("\r\n") else "\n"
                lines[is_new[0]] = f"{new}: {json.dumps(said, ensure_ascii=False)}{end}"
                is_old += is_new[1:]
            lines = [x for i, x in enumerate(lines) if i not in is_old]
    head = re.sub(rf"(?m)^{old}(?=:(?:\s|$))", new, "".join(lines))
    return text[: m.start(2)] + head + text[m.end(2) :]


def without_tag(text: str, tag: str) -> str:
    """A note without rolecrawl's own tag. `tags` goes too when it holds no other, and so do properties with none left."""
    if not (m := _PROPERTIES.match(text)):
        return text
    lines = re.findall(r"[^\n]*\n", m[2])
    if not (at := _lines_of(lines, "tags")) or _goes_on(lines[at[-1] + 1 :]):
        return text
    first, under = lines[at[0]], [lines[i] for i in at[1:]]
    value = first.partition(":")[2].strip()
    ours = re.compile(rf"""\s*(["']?){re.escape(tag)}\1\s*""")
    if not value:
        kept = [x for x in under if not ((item := re.match(r"\s*-\s", x)) and ours.fullmatch(x[item.end() :]))]
        kept = [first, *kept] if "".join(kept).strip() else []
    elif under:
        return text
    elif value[0] == "[" and value[-1] == "]" and all(_ITEM.fullmatch(x.strip()) for x in value[1:-1].split(",")):
        items = value[1:-1].split(",")
        left = [x for x in items if x.strip() and not ours.fullmatch(x)]
        listed = ",".join(left).strip()
        kept = [first] if len(left) == len(items) else [first.replace(value, f"[{listed}]")] if left else []
    else:
        kept = [] if ours.fullmatch(value) else [first]
    return _with(m, "".join([*lines[: at[0]], *kept, *lines[at[-1] + 1 :]]), text[m.end() :])


def without_depth(text: str) -> str:
    """A Company note without `depth`, whose first sentence says how deep the research was instead."""
    m = _PROPERTIES.match(text)
    said = roles.DEPTH.search(m[2]) if m else None
    if not m or not said:
        return text
    below = text[m.end() :]
    first = re.search(r"(?m)^## ", below)
    top, sections = (below[: first.start()], below[first.start() :]) if first else (below, "")
    if said[2]:
        top = top.replace(roles.EARLIER_RESEARCHED, roles.BY_CLAUDE[said[2]], 1)
    return _with(m, m[2][: said.start()] + m[2][said.end() :], top + sections)


def _with(m: re.Match[str], properties: str, below: str) -> str:
    """A note with these properties. With none left their block goes, and one blank line after it."""
    if properties.strip():
        return m[1] + properties + m[3] + below
    return m[1].partition("---")[0] + re.sub(r"\A[ \t]*\r?\n", "", below)


def _lines_of(lines: list[str], key: str) -> list[int]:
    """Where a property is among the lines of a note's properties: its own line, and those below that belong to it."""
    start = next((i for i, line in enumerate(lines) if re.match(rf"{re.escape(key)}:(?:\s|$)", line)), None)
    if start is None:
        return []
    flat_list = not lines[start].partition(":")[2].strip()  # its items may start at the margin
    end = start + 1
    for i in range(start + 1, len(lines)):
        if re.match(r"[ \t]+\S|-\s" if flat_list else r"[ \t]+\S", lines[i]):
            end = i + 1
        elif lines[i].strip():
            break
    return list(range(start, end))


def _goes_on(below: list[str]) -> bool:
    """Whether what follows a property's lines is more of it, below a comment of yours that starts at the margin."""
    after = next((x for x in below if x.strip() and x[0] != "#"), "")
    return after.startswith((" ", "\t", "-"))


def _has_comment(text: str, key: str) -> bool:
    return any(_COMMENT.search(line) for line in yaml_text.as_written(text, key))
