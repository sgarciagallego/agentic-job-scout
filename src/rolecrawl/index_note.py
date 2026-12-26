"""The properties of a role's Index note: which there are, in order, and how each is written and read."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import names, yaml_text
from .yaml_text import frontmatter

# Every role note's properties, in this order: the ones you edit first, then what the role is, then the rest
# (decision 0039). Notes from the older one-file layout are moved into folders by ./rolecrawl migrate, which
# keeps their properties as they are.
PROPERTIES = [
    "status", names.MOTIVATION.key, names.DEALBREAKER.key, "applied",  # yours to edit
    "company", "role", "location", "advert", names.WEBSITE.key,   # the role
    "pay_min", "pay_max", "pay_advertised", "pay_basis",         # pay, a year, in your currency
    "skills", "values", "confidence", "employment",              # fit and terms
    "closes", "listing", "advert_changed", "found", "source",    # the advert
]  # fmt: skip
# Properties a note gets only once there is something to say: changes.mark_tracked adds this one.
WHEN_KNOWN = {"advert_changed"}
DATES = {"found", "closes", "applied", "advert_changed"}


def frontmatter_block(props: dict[str, Any]) -> list[str]:
    """YAML frontmatter lines for a role note, every property in PROPERTIES order.

    Text is JSON-quoted, numbers and booleans bare, dates bare (YYYY-MM-DD), and a
    missing value is left empty so the property still shows in Obsidian, unless it is in WHEN_KNOWN.
    """
    lines = ["---"]
    for k in PROPERTIES:
        v = props.get(k)
        if v is None and k in WHEN_KNOWN:
            continue
        if v is None or (v == "" and k in DATES):
            lines.append(f"{k}:")
        elif isinstance(v, bool):
            lines.append(f"{k}: {str(v).lower()}")
        elif isinstance(v, int) or k in DATES:
            lines.append(f"{k}: {v}")
        else:
            # Templater reads a note's whole text, properties too: "<%" is broken up wherever it came from
            lines.append(f"{k}: {json.dumps(str(v).replace('<%', '<\\%'), ensure_ascii=False)}")
    return [*lines, "---", ""]


@dataclass(frozen=True)
class Role:
    """One tracked role, as its Index note held it when read: a snapshot, never written back."""

    index: Path  # the role's Index.md
    archived: bool  # whether its folder is in Archive/
    text: str  # the Index note's text

    @property
    def name(self) -> str:
        """The role's name: its folder's."""
        return self.index.parent.name

    def get(self, key: str) -> str:
        """One property as the pipeline reads it (yaml_text.frontmatter): the text after `key: `.

        One optional double quote is dropped at each end. Single quotes and JSON escapes are kept as written.
        A `status` that Obsidian saved as a list of one is read from the line below, as that status.
        """
        return frontmatter(self.text, key)

    def value(self, key: str) -> str:
        """One property as a person reads it in Obsidian, for the CSV export (files.md, CSV export).

        As yaml_text.read gives it, on one line however it was written. What that cannot read for certain is
        what the pipeline reads (Role.get), or every line of it as it was typed when there are several.
        """
        said = yaml_text.read(self.text, key)
        if said is not None:
            return said
        lines = yaml_text.as_written(self.text, key)
        return " ".join(lines) if len(lines) > 1 else self.get(key) or "".join(lines)

    @property
    def dealbreaker(self) -> str:
        """Why you decided against the role, under the property's name or its earlier one, or both when they differ."""
        return both_reasons(self.value(names.DEALBREAKER.key), self.value(names.WHY_NOT))


def both_reasons(said: str, earlier: str) -> str:
    """Two reasons on one line, or the first alone when it already says the second."""
    return said if not earlier or f"; {earlier}; " in f"; {said}; " else "; ".join(filter(None, (said, earlier)))
