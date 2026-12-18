#!/usr/bin/env python3
"""Bring role notes into the standard property set and order (publish.PROPERTIES).

Usage, from the project folder:
  python3 scripts/standardise_notes.py [--overrides FILE] [--dry-run]

For each note in the Roles folder it:
- keeps every standard property it already has, in the standard order;
- turns the old free-text properties into the standard ones: `location` into `remote`,
  `pay` and `pay_estimate` into `pay_min`, `pay_max`, `pay_basis` and `pay_advertised`;
- moves the old explanations (location, employment, estimate_basis) into an
  "Eligibility and pay" section at the top of the body, so nothing is lost;
- renames the note when its company name changes, and updates [[links]] to it in the vault.

The overrides file is JSON keyed by the current note name, with any property to set by
hand, such as {"phantom, Senior Software Engineer, Frontend": {"company": "Phantom"}}.
It stops without writing anything if a note has a property it doesn't recognise.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # scripts/ sits one level down

from common import config
from gate import gbp_range
from pay import ADVERTISED, COMPANY, MARKET, REPORTED, UNKNOWN
from publish import PROPERTIES, frontmatter_block

OLD = {"location", "pay", "pay_estimate", "estimate_basis"}


def parse(text: str) -> tuple[dict, str]:
    """A note's frontmatter as Python values, and its body."""
    head, _, body = text.removeprefix("---\n").partition("\n---\n")
    props: dict = {}
    key = None
    for line in head.splitlines():
        if line.startswith("  - ") and key:
            props[key].append(line[4:].strip())
            continue
        key, _, raw = line.partition(":")
        raw = raw.strip()
        if raw == "":
            props[key] = [] if key == "tags" else None
        elif raw.startswith('"'):
            props[key] = json.loads(raw)
        elif raw in ("true", "false"):
            props[key] = raw == "true"
        elif raw.isdigit():
            props[key] = int(raw)
        else:
            props[key] = raw
    return props, body.lstrip("\n")


def remote_from(location: str) -> str:
    """The remote value an old free-text location most plainly says."""
    s = location.lower()
    if re.search(r"\b(uk|united kingdom|england|london)\b", s):
        return "UK"
    if re.search(r"europe|emea", s):
        return "Europe"
    if re.search(r"worldwide|anywhere|global", s) or s.strip() in ("remote", ""):
        return "Worldwide"
    return "Unclear"


def basis_from(text: str, estimate: str) -> str:
    """The pay_basis value an old estimate_basis sentence describes."""
    if not re.search(r"£|\$|€|\d", estimate):
        return UNKNOWN
    if "Stated in the advert" in text:
        return ADVERTISED
    if "ITJobsWatch" in text:
        return MARKET
    if re.search(r"Levels\.fyi|Glassdoor|Payscale|report", text, re.I):
        return REPORTED
    if re.search(r"advert", text, re.I):
        return COMPANY
    return UNKNOWN


def standardise(props: dict, body: str, rates: dict[str, float]) -> tuple[dict, str]:
    """The note's standard properties and body."""
    new = {k: props[k] for k in PROPERTIES if k in props}
    location, employment = props.get("location") or "", props.get("employment") or ""
    estimate, basis_text = props.get("pay_estimate") or "", props.get("estimate_basis") or ""
    if "remote" not in new:
        new["remote"] = remote_from(location)
    if employment not in ("Permanent full-time", "Not stated"):
        new["employment"] = "Not stated"
    if "pay_basis" not in new:
        low, high = gbp_range({"pay": estimate, "text": ""}, rates)
        advertised = props.get("pay") or ""
        new |= dict(
            pay_min=low,
            pay_max=high,
            pay_basis=basis_from(basis_text, estimate) if high else UNKNOWN,
            pay_advertised="" if advertised.lower().startswith(("not shown", "unknown")) else advertised,
        )
    defaults = {"needs_check": False, "research": False, "referral": False, "contact": "", "why_not": ""}
    if new.get("status") in ("Shortlisted", "Ready to apply"):
        defaults["listing"] = "Open"  # the closed-role check changes it when the advert goes
    for k, v in defaults.items():
        if new.get(k) is None:
            new[k] = v
    new.setdefault("tags", ["job-role"])
    if "## Eligibility and pay" not in body and (location or employment or basis_text):
        section = ["## Eligibility and pay", ""]
        section += [f"- **Location:** {location}"] if location else []
        section += [f"- **Employment:** {employment}"] if employment else []
        section += [f"- **Pay:** {estimate}. {basis_text}".replace(". .", ".")] if basis_text else []
        lines = body.splitlines()
        at = next((i + 1 for i, ln in enumerate(lines) if ln.startswith("# ")), 0)
        body = "\n".join([*lines[:at], "", *section, *lines[at:]]).replace("\n\n\n", "\n\n")
    return new, body


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--overrides", type=Path, help="JSON of properties to set by hand, keyed by note name")
    ap.add_argument("--dry-run", action="store_true", help="print what would change, write nothing")
    args = ap.parse_args()
    cfg = config()
    overrides = json.loads(args.overrides.read_text()) if args.overrides else {}
    roles: Path = cfg["roles_dir"]
    vault = Path(cfg["vault"])
    rates = {k: v for k, v in cfg.get("fx_to_gbp", {}).items() if not k.startswith("_")}

    plans = []
    for path in sorted(roles.glob("*.md")):
        props, body = parse(path.read_text())
        if not props.get("company") or not props.get("role"):
            print(f"skipped {path.name}: no company or role")
            continue
        unknown = set(props) - set(PROPERTIES) - OLD
        if unknown:
            sys.exit(f"{path.name}: unrecognised properties {sorted(unknown)}; nothing written")
        new, body = standardise(props, body, rates)
        new |= overrides.get(path.stem, {})
        if new.get("company") != props.get("company"):
            body = body.replace(f"# {props.get('company')}: ", f"# {new['company']}: ", 1)
        name = re.sub(r'[\\/:*?"<>|#^\[\]]', "", f"{new['company']}, {new['role']}").strip()[:120]
        target = roles / f"{name}.md"
        # Sync tools such as Obsidian LiveSync match paths without regard to case, so a
        # rename that only changes case collides with the old file and leaves a conflict.
        if target != path and target.name.lower() == path.name.lower():
            print(f"kept the name {path.stem}: the new name differs only in case")
            target = path
        plans.append((path, target, "\n".join(frontmatter_block(new)) + body))

    # Only touch notes that change: every write is a new revision for sync tools such as
    # Obsidian LiveSync, and rewriting unchanged files can leave them with conflicts.
    plans = [(old, new, text) for old, new, text in plans if old != new or old.read_text() != text]
    if not plans:
        print("every note is already standard")
    for old, new_path, text in plans:
        if old != new_path and new_path.exists():
            sys.exit(f"{new_path.name} already exists; nothing written")
        print(f"{old.stem}" + (f"  ->  {new_path.stem}" if old != new_path else ""))
        if args.dry_run:
            continue
        old.write_text(text)
        if old != new_path:
            old.rename(new_path)
            for note in vault.rglob("*.md"):
                t = note.read_text()
                if f"[[{old.stem}" in t:
                    note.write_text(t.replace(f"[[{old.stem}", f"[[{new_path.stem}"))
                    print(f"    updated links in {note.relative_to(vault)}")


if __name__ == "__main__":
    main()
