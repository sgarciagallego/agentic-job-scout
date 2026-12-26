#!/usr/bin/env python3
"""Compare the AI's ratings with what you decided and what happened, so the rules can be tuned.

  ./rolecrawl calibrate          print the report

It writes nothing: what you change is Evidence.md and config.toml (decision 0018). It answers:
1. Do you agree with the review? Of the roles it put in the tracker, how many did you go ahead
   with, and how many did you move to Not applying (and why, from `dealbreaker`)? A role in
   To draft, Drafting or Draft failed counts as one you went ahead with, as you asked for its draft.
2. Is the cut-off right? If you pass on most of the Medium roles a run added, `tracker_min_fit`
   may be too low.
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
import re
import sys
from pathlib import Path
from typing import Any

from . import files, names, roles, settings, ui
from .publish import BY_HAND, tracked_roles
from .saved_files import REVIEWS, read_reviews, today
from .settings_file import Config, config, config_path
from .verify_claims import TOOLS, as_written

# data/gap-labels.toml: what else counts as a gap in any field, as word lists, and tools counted as one.
# What counts in yours alone comes from your outside_field.
_LABELS = files.reference("gap-labels")
GAP_LABELS = {label: settings.matcher(words) for label, words in _LABELS["gaps"].items()}
SAME_TOOL: dict[str, str] = _LABELS["same_tool"]

EARLIER_NOTE = "Calibration.md"  # what runs wrote beside the board before 5.1.0: never read, changed or deleted now
MIN = 5
# Asking for a draft is a choice too, whatever became of the draft.
DRAFTS = (names.TO_DRAFT, names.DRAFTING, names.DRAFT_FAILED, names.READY_TO_APPLY)
CHOSE = (*DRAFTS, names.APPLIED, names.INTERVIEWING, names.OFFER, names.REJECTED)
WON = (names.INTERVIEWING, names.OFFER)


def rate(part: int, whole: int) -> str:
    return f"{part} of {whole} ({part * 100 // whole}%)" if whole >= MIN else f"{part} of {whole} (too few to call)"


def report(cfg: Config) -> str:
    notes = []
    for r in tracked_roles(cfg):  # archived ones too: the roles you passed on are half of what this measures
        read = {k: r.get(k) for k in ("status", "skills", "confidence", "source")}
        notes.append(read | {"name": r.name, "dealbreaker": r.dealbreaker})
    piped = [n for n in notes if n["source"] and n["source"] != BY_HAND]  # added by the pipeline, not by hand
    lines = [
        f"How the AI's ratings compare with your decisions, on {today()}. Rates appear from 5 roles up.",
        "",
    ]

    # 1. agreement
    # To add and Adding: a role you moved back to have it researched again, so it is Shortlisted again soon
    decided = [n for n in piped if n["status"] not in (names.SHORTLISTED, names.TO_ADD, names.ADDING)]
    agreed = [n for n in decided if n["status"] in CHOSE]
    lines += ["## Do you agree with the review?", ""]
    if decided:
        added = f"the {len(decided)} role{'' if len(decided) == 1 else 's'} a run added that you have decided on"
        lines += [f"- Of {added}, you went ahead with {rate(len(agreed), len(decided))}."]
        for conf in ("High", "Medium", "Low"):
            grp = [n for n in decided if n["confidence"] == conf]
            if grp:
                lines += [
                    f"  - {conf} confidence from the AI: went ahead with {rate(sum(n in agreed for n in grp), len(grp))}."
                ]
        reasons = collections.Counter(
            n["dealbreaker"].strip() for n in decided if n["status"] == names.NOT_APPLYING and n["dealbreaker"].strip()
        )
        if reasons:
            lines += ["- Why you passed (`dealbreaker`):"] + [f"  - {r} ({c})" for r, c in reasons.most_common(8)]
        elif any(n["status"] == names.NOT_APPLYING for n in decided):
            lines += ["- Add a short `dealbreaker` to roles you pass on, and this will show what the review misses."]
    else:
        lines += [f"- Nothing to compare yet: no pipeline-added role has moved on from {names.SHORTLISTED}."]
    lines += [""]

    # 2. cut-off
    medium = [n for n in piped if n["skills"] == "Medium"]
    passed_on = [n for n in medium if n["status"] == names.NOT_APPLYING]
    lines += ["## Is letting Medium fits through right?", ""]
    if len(medium) >= 5 and len(passed_on) > len(medium) / 2:
        lines += [
            f"- You passed on {len(passed_on)} of {len(medium)} Medium-fit roles. If that keeps up, set `tracker_min_fit` to High."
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
    verdicts = [j for f in sorted(REVIEWS.glob("*_reviewed.json")) for j in read_reviews(f)]
    lines += blockers([j for j in verdicts if not j.get("by_hand")], cfg["outside_field"])
    lines += added_by_hand(notes, [j for j in verdicts if j.get("by_hand")])
    lines += ["", *where_to_change_it(cfg)]
    return "\n".join(lines)


def blockers(verdicts: list[dict[str, Any]], outside_field: list[str]) -> list[str]:
    """The section on what keeps ruling roles out: the gaps Claude names most across the adverts it excluded.

    Roles you added by hand are left out by the caller, so your own picks never count as Claude's exclusions.
    """
    excluded, gaps = named_gaps(verdicts, outside_field)
    lines = [
        "## What keeps ruling roles out?",
        "",
        f"Across {excluded} adverts the AI excluded, these gaps came up most:",
        "",
    ]
    lines += [f"- {g}: {c}" for g, c in gaps.most_common(15)] or ["- No exclusions yet."]
    return [
        *lines,
        "",
        "A skill near the top that you'd like to learn is worth adding to `Evidence.md` once you have proof of it.",
        "",
    ]


def named_gaps(verdicts: list[dict[str, Any]], outside_field: list[str]) -> tuple[int, collections.Counter[str]]:
    """How many adverts were excluded, and how many of them each gap was named for.

    A gap is a tool in tools.toml, a label in gap-labels.toml or a discipline in your `outside_field`.
    """
    labels = {d: settings.matcher([d]) for d in outside_field if d.strip()} | GAP_LABELS
    gaps: collections.Counter[str] = collections.Counter()
    excluded = 0
    for j in verdicts:
        v = j.get("verdict", {})
        if v.get("decision") != "exclude":
            continue
        excluded += 1
        g = v.get("gaps", "") + " " + v.get("reason", "")
        found = {tool for tool in TOOLS if re.search(rf"(?<![\w.]){as_written(tool)}(?!\w)", g)}
        found -= {a for a in found for b in found if a != b and b.startswith(a + " ")}  # "React" inside "React Native"
        found = {SAME_TOOL.get(t, t) for t in found}
        found |= {label for label, pattern in labels.items() if pattern.search(g)}
        gaps.update(found)
    return excluded, gaps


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


def where_to_change_it(cfg: Config) -> list[str]:
    """The closing section: the evidence and the settings the ratings above come from, by where you edit each."""
    settings_file = ui.short(config_path())
    return [
        "## Where to change it",
        "",
        f"- **Skills ratings:** `{ui.short(Path(cfg['evidence_file']))}`. The AI judges every advert against it.",
        f"- **Values ratings:** `personal_values` in `{settings_file}`.",
        f"- **Which fits reach the board:** `tracker_min_fit` in `{settings_file}`.",
        "",
    ]


def main() -> None:
    ui.parser(
        "Compare the AI's ratings with your decisions about each role, and say where to change what it rates by.",
        [f"{files.program()} calibrate"],
    ).parse_args()
    cfg = config()
    roles.stop_without_vault(cfg, preview=True)
    folder: Path = cfg["tracker_dir"]
    if not folder.is_dir():  # a report on no roles would hide that the settings name the wrong folder
        sys.exit(
            f"There's no tracker at {ui.short(folder)}. Check vault and tracker_folder in config.toml, "
            f"or run {files.program()} tracker to make it."
        )
    ui.out(report(cfg).rstrip("\n"))  # the result: stdout


if __name__ == "__main__":
    main()
