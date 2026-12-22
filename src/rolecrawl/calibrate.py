#!/usr/bin/env python3
"""Compare Claude's ratings with what you decided and what happened, so the rules can be tuned.

  ./rolecrawl calibrate          print the report and write Calibration.md in the vault

Run every day by run.py. It answers four questions:
1. Do you agree with the review? Of the roles it put in the tracker, how many did you move to
   Ready to apply or Applied, and how many to Not applying (and why, from `why_not`)?
2. Is the cut-off right? Borderline (Medium) roles that you added to the tracker yourself
   suggest the High-only rule is too strict.
3. Do higher ratings get more interviews? Applied roles that reached Interviewing or Offer,
   against Rejected, by skills fit. Roles still waiting are left out, not counted as failures.
4. What keeps ruling roles out? The gaps Claude names most often across every excluded
   advert: a list of things worth learning, or of rules worth checking.
5. Roles you added by hand (`./rolecrawl add`): how many, and which rules a run would have left
   them out by. A rule that keeps coming up there may be too strict for you. These roles are left
   out of questions 1, 2 and 4, so your own picks never count as the pipeline's or as Claude's.

Rates are only shown from 5 roles up: "2 of 3" is an anecdote, not a rate. Nothing here
changes a rule by itself; it tells you which rule to look at.
"""

from __future__ import annotations

import collections
import json
import re
import sys
from typing import Any

from . import files, names, roles, settings, ui
from .common import REVIEWS, Config, config, today
from .liveness import frontmatter
from .publish import BY_HAND
from .verify_claims import TOOLS

# data/gap-labels.toml: what else counts as a gap, as word lists, and tools counted as one.
_LABELS = files.reference("gap-labels")
GAP_LABELS = {label: settings.matcher(words) for label, words in _LABELS["gaps"].items()}
SAME_TOOL: dict[str, str] = _LABELS["same_tool"]

MIN = 5
CHOSE = (names.READY_TO_APPLY, names.APPLIED, names.INTERVIEWING, names.OFFER, names.REJECTED)
WON = (names.INTERVIEWING, names.OFFER)


def rate(part: int, whole: int) -> str:
    return f"{part} of {whole} ({part * 100 // whole}%)" if whole >= MIN else f"{part} of {whole} (too few to call)"


def report(cfg: Config) -> str:
    notes = []
    for p in roles.index_notes(cfg, archived=True):  # the roles you passed on are half of what this measures
        t = p.read_text(encoding="utf-8")
        notes.append(
            {k: frontmatter(t, k) for k in ("status", "skills", "confidence", "source", "why_not")}
            | {"name": roles.name_of(p)}
        )
    piped = [n for n in notes if n["source"] and n["source"] != BY_HAND]  # added by the pipeline, not by hand
    lines = [
        f"# Pipeline calibration, {today()}",
        "",
        "How Claude's ratings compare with your decisions. Rates appear from 5 roles up.",
        "",
    ]

    # 1. agreement
    decided = [n for n in piped if n["status"] != names.SHORTLISTED]
    agreed = [n for n in decided if n["status"] in CHOSE]
    lines += ["## Do you agree with the review?", ""]
    if decided:
        lines += [
            f"- Of {len(decided)} roles the pipeline added that you've decided on, you went ahead with {rate(len(agreed), len(decided))}."
        ]
        for conf in ("High", "Medium", "Low"):
            grp = [n for n in decided if n["confidence"] == conf]
            if grp:
                lines += [
                    f"  - Claude {conf.lower()} confidence: went ahead with {rate(sum(n in agreed for n in grp), len(grp))}."
                ]
        reasons = collections.Counter(
            n["why_not"].strip() for n in decided if n["status"] == names.NOT_APPLYING and n["why_not"].strip()
        )
        if reasons:
            lines += ["- Why you passed (`why_not`):"] + [f"  - {r} ({c})" for r, c in reasons.most_common(8)]
        elif any(n["status"] == names.NOT_APPLYING for n in decided):
            lines += ["- Add a short `why_not` to roles you pass on, and this will show what the review misses."]
    else:
        lines += [f"- Nothing to compare yet: no pipeline-added role has moved on from {names.SHORTLISTED}."]
    lines += [""]

    # 2. cut-off
    medium = [n for n in piped if n["skills"] == "Medium"]
    passed_on = [n for n in medium if n["status"] == names.NOT_APPLYING]
    lines += ["## Is letting Medium fits through right?", ""]
    if len(medium) >= 5 and len(passed_on) > len(medium) / 2:
        lines += [
            f"- You passed on {len(passed_on)} of {len(medium)} Medium-fit roles. If that keeps up, set `tracker_min_fit` back to High."
        ]
    else:
        lines += [
            (
                f"- {len(medium)} Medium-fit {'role' if len(medium) == 1 else 'roles'} added so far, "
                f"{len(passed_on)} passed on. Nothing to change yet."
            )
        ]
    lines += [""]

    # 3. outcomes
    lines += ["## Do higher ratings get more interviews?", ""]
    start = len(lines)
    for fit in ("High", "Medium", "Low"):
        done = [n for n in notes if n["skills"] == fit and n["status"] in (*WON, names.REJECTED)]
        waiting = [n for n in notes if n["skills"] == fit and n["status"] == names.APPLIED]
        if done or waiting:
            won = sum(n["status"] in WON for n in done)
            lines += [
                f"- {fit} fit: interviews from {rate(won, len(done)) if done else '0 decided'}; {len(waiting)} still waiting."
            ]
    if len(lines) == start:
        lines += [f"- No applications yet. This fills in once roles reach {names.APPLIED}."]
    lines += [""]

    # 4. blockers, and 5. your own picks, from the verdicts
    verdicts = [j for f in sorted(REVIEWS.glob("*_reviewed.json")) for j in json.loads(f.read_text(encoding="utf-8"))]
    lines += blockers([j for j in verdicts if not j.get("by_hand")])
    lines += added_by_hand(notes, [j for j in verdicts if j.get("by_hand")])
    return "\n".join(lines) + "\n"


def blockers(verdicts: list[dict[str, Any]]) -> list[str]:
    """The section on what keeps ruling roles out: the gaps Claude names most across the adverts it excluded.

    Roles you added by hand are left out by the caller, so your own picks never count as Claude's exclusions.
    """
    gaps: collections.Counter[str] = collections.Counter()
    excluded = 0
    for j in verdicts:
        v = j.get("verdict", {})
        if v.get("decision") != "exclude":
            continue
        excluded += 1
        g = v.get("gaps", "") + " " + v.get("reason", "")
        found = {tool for tool in TOOLS if re.search(r"(?<![\w.])" + re.escape(tool) + r"(?![\w])", g)}
        found -= {a for a in found for b in found if a != b and b.startswith(a + " ")}  # "React" inside "React Native"
        found = {SAME_TOOL.get(t, t) for t in found}
        found |= {label for label, pattern in GAP_LABELS.items() if pattern.search(g)}
        gaps.update(found)
    lines = [
        "## What keeps ruling roles out?",
        "",
        f"Across {excluded} adverts Claude excluded, these gaps came up most:",
        "",
    ]
    lines += [f"- {g}: {c}" for g, c in gaps.most_common(15)] or ["- No exclusions yet."]
    return [
        *lines,
        "",
        "A skill near the top that you'd like to learn is worth adding to `Profile/Evidence.md` once you have proof of it.",
        "",
    ]


def added_by_hand(notes: list[dict[str, str]], verdicts: list[dict[str, Any]]) -> list[str]:
    """The section on roles you added by hand: how many, and the rules a run would have left them out by."""
    yours = sum(n["source"] == BY_HAND for n in notes)
    rules = collections.Counter(rule for j in verdicts for rule in j.get("would_drop") or [])
    left_out = sum(bool(j.get("would_drop")) for j in verdicts)
    lines = ["## Roles you added by hand", ""]
    if not yours and not verdicts:
        return [*lines, "- None yet. Roles you add with the add command show here."]
    lines += [
        f"- {yours} {'role' if yours == 1 else 'roles'} in the tracker you added yourself.",
        f"- A run would have left out {left_out} of the {len(verdicts)} you added, for these reasons:",
    ]
    lines += [f"  - {rule}: {count}" for rule, count in rules.most_common(10)] or ["  - None."]
    return [*lines, "", "A rule that keeps coming up here may be too strict for you: check its setting."]


def own_sections(old: str, report: str) -> str:
    """The `## ` sections of the old note that the report doesn't write, such as your own TODO list."""
    ours = set(re.findall(r"(?m)^## .*$", report))
    kept = [s for s in re.split(r"(?m)^(?=## )", old) if s.startswith("## ") and s.splitlines()[0] not in ours]
    return "".join("\n" + s.rstrip() + "\n" for s in kept)


def write(cfg: Config) -> str:
    path = cfg["tracker_dir"] / "Calibration.md"
    if not path.parent.is_dir():  # made by the first run; making it here could put it in the wrong vault
        sys.exit(
            f"There's no tracker at {ui.short(path.parent)}. Check vault and tracker_folder in config.toml, "
            f"or run {files.program()} tracker to make it."
        )
    text = report(cfg)
    text += own_sections(path.read_text(encoding="utf-8"), text) if path.exists() else ""
    files.write_text(path, text)
    return text


def main() -> None:
    ui.parser(
        "Compare Claude's ratings with what you decided about each role, and write Calibration.md.",
        [f"{files.program()} calibrate"],
    ).parse_args()
    print(write(config()))


if __name__ == "__main__":
    main()
