#!/usr/bin/env python3
"""Set up agentic-job-scout in a few minutes: ./scout init

Asks a few plain questions (press Enter to take the default in brackets), then:

1. checks what's installed (Python, Claude Code or the API key, and the optional tools);
2. writes config.json from config.example.json with your answers;
3. creates your folders and an Evidence.md to fill in, if you don't have one;
4. optionally schedules the runs (see schedule.py).

Run it again at any time to check the setup. On an existing config.json it checks every
setting, offers to update old setting names (keeping a backup), and asks for your master
CV and documents folder if they aren't set. It never overwrites an Evidence.md.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from . import common, places, roles, schedule, settings
from .common import ROOT, SCOUT


def ask(question: str, default: str, use_defaults: bool) -> str:
    if use_defaults:
        return default
    answer = input(f"{question} [{default}]: ").strip()
    return answer or default


def ask_list(question: str, default: str, use_defaults: bool) -> list[str]:
    """A comma-separated answer as a list: 'a, b ,c' gives ['a', 'b', 'c']."""
    return [x.strip() for x in ask(question, default, use_defaults).split(",") if x.strip()]


def yes(question: str, use_defaults: bool, default: bool = False) -> bool:
    if use_defaults:
        return default
    answer = input(f"{question} [{'Y/n' if default else 'y/N'}]: ").strip().lower()
    return default if not answer else answer.startswith("y")


def check_tools(backend: str) -> list[str]:
    """Problems that stop the pipeline, printing a line for each tool checked."""
    problems = []

    def line(ok: bool, text: str, fix: str = "") -> None:
        print(f"  {'ok ' if ok else '-- '} {text}" + (f": {fix}" if not ok and fix else ""))

    py_ok = sys.version_info >= (3, 12)
    line(py_ok, f"Python {sys.version.split()[0]}", "Python 3.12 or later is needed")
    if not py_ok:
        problems.append("Python 3.12 or later")
    if backend == "claude-code":
        ok = shutil.which("claude") is not None
        line(ok, "Claude Code (claude)", "install it from https://claude.com/claude-code and log in once")
        if not ok:
            problems.append("Claude Code")
    else:
        try:
            import anthropic  # noqa: F401

            sdk = True
        except ImportError:
            sdk = False
        line(
            sdk,
            "anthropic SDK",
            "python3 -m venv .venv && .venv/bin/pip install -e '.[api]', then run .venv/bin/python scout init",
        )
        key = bool(os.environ.get("ANTHROPIC_API_KEY"))
        line(key, "ANTHROPIC_API_KEY", "put ANTHROPIC_API_KEY=... in ~/.config/agentic-job-scout/env (chmod 600)")
        if not sdk:
            problems.append("the anthropic SDK")
    for tool, why in [
        ("pdfinfo", "page counts in ./scout check (poppler-utils)"),
        ("notify-send", "desktop alerts (libnotify)"),
        ("node", "the cover letter prose check"),
        ("systemctl", "scheduled runs (cron works too: see ./scout schedule)"),
    ]:
        line(shutil.which(tool) is not None, f"{tool} (optional)", f"needed only for {why}")
    return problems


def days_answer(answer: str) -> str | list[str]:
    """'daily', 'weekdays', or 'Mon, Thu' as a list of days."""
    a = answer.strip().lower()
    if a in ("daily", "every day", ""):
        return "daily"
    if a == "weekdays":
        return "weekdays"
    return [d.strip()[:3].title() for d in answer.split(",") if d.strip()]


def build_config(example: dict[str, Any], answers: dict[str, str]) -> dict[str, Any]:
    """config.example.json with the answers filled in."""
    c = dict(example)
    career = answers["career_dir"].rstrip("/")
    titles = [t.strip() for t in answers["titles"].split(",") if t.strip()]
    c.update(
        applicant_name=answers["name"],
        first_name=answers["name"].split()[0],
        candidate=answers["candidate"],
        field=answers["field"],
        country=answers["country"],
        currency=answers["currency"],
        salary_floor=int(answers["floor"]),
        job_titles=titles,
        search_terms=titles,
        strengths=[s.strip() for s in answers["strengths"].split(",") if s.strip()],
        evidence_file=f"{career}/Evidence.md",
        master_cv=answers["master_cv"],
        documents_dir=answers["documents_dir"],
        vault=answers["notes_dir"],
        tracker_folder=answers["tracker_folder"],
        run_days=days_answer(answers["days"]),
        run_times=[t.strip() for t in answers["times"].split(",") if t.strip()],
        claude_backend=answers["backend"],
    )
    return c


def new_config(d: bool) -> dict[str, Any]:
    """Ask the setup questions and return the new config."""
    print("About you\n")
    name = ask("Your full name, as on your CV", "Alex Example", d)
    print(f"  Countries: {', '.join(places.COUNTRIES)}")
    country = places.find_country(ask("The country you live in", "United Kingdom", d))
    if not country:
        sys.exit("That country isn't in the list yet: add it to COUNTRIES in places.py, or pick the nearest.")
    home = places.COUNTRIES[country]
    currency = ask(f"Currency for pay ({', '.join(places.CURRENCIES)})", home["currency"], d).upper()
    if currency not in places.CURRENCIES:
        sys.exit(f"Use one of {', '.join(places.CURRENCIES)}.")
    floor = ask(f"Lowest yearly salary you'd take, in {currency} (0 for no limit)", "0", d).replace(",", "")
    if not floor.isdigit():
        sys.exit("The salary must be a whole number, such as 60000.")

    print("\nWhat you're looking for (separate several with commas)\n")
    titles = ask("Job titles you want", "software engineer, software developer", d)
    field = ask("Your field, in a few words", "software engineering", d)
    strengths = ask(
        "What you're best at, with proof (3 to 6 things)", "building and testing web applications, TypeScript", d
    )
    first_title = titles.split(",")[0].strip()
    candidate = ask("You in one line, for Claude", f"a {first_title} in {home['short']}", d)

    print("\nWhere things go\n")
    notes = ask("Folder for the tracker notes (an Obsidian vault, or any folder)", "~/Notes", d)
    tracker = ask("The tracker's folder inside it", "Job Scout", d)
    career = ask("Folder for your Evidence.md (your skills, with proof)", "~/Career", d)
    master = ask("Your master CV (the full one tailored CVs start from); Enter if you have none", "", d)
    documents = ask(
        "Where to save tailored CVs and cover letters, one folder per role; type none to skip",
        f"{career.rstrip('/')}/Applications",
        d,
    )

    print("\nWhen it runs\n")
    days = ask("Which days: daily, weekdays, or days such as Mon, Thu", "daily", d)
    times = ask("What times, 24-hour (several with commas)", "07:00", d)
    backend = ask("Claude via your Claude Code login or an API key? (claude-code/api)", "claude-code", d)

    example = json.loads((ROOT / "config.example.json").read_text())
    return build_config(
        example,
        {
            "name": name,
            "country": country,
            # Empty means "the country's own", so changing country later changes the currency with it.
            "currency": "" if currency == home["currency"] else currency,
            "floor": floor,
            "titles": titles,
            "field": field,
            "strengths": strengths,
            "candidate": candidate,
            "notes_dir": notes,
            "tracker_folder": tracker,
            "career_dir": career,
            "master_cv": master,
            "documents_dir": "" if documents.lower() == "none" else documents,
            "days": days,
            "times": times,
            "backend": backend,
        },
    )


def save(path: Path, cfg: dict[str, Any], backup: bool) -> None:
    if backup and path.exists():
        # The time as well as the date: a second save the same day must not replace the first backup.
        kept = path.with_name(f"{path.name}.{datetime.now():%Y-%m-%d-%H%M%S}.bak")
        shutil.copy(path, kept)
        print(f"  kept the old one as {kept.name}")
    path.write_text(json.dumps(settings.order(cfg), indent=2, ensure_ascii=False) + "\n")


def existing_config(path: Path, d: bool) -> dict[str, Any]:
    """The current config.json: updated from old setting names, with the paths asked for if missing."""
    print("config.json already exists, so it's checked rather than replaced.\n")
    try:
        raw: dict[str, Any] = json.loads(path.read_text())
    except ValueError as e:
        sys.exit(f"config.json isn't valid JSON: {e}. Look for a missing comma or quote near there.")
    changed = False
    if settings.OLD & set(raw):
        new, notes = settings.upgrade(raw)
        print("It uses some old setting names. Updating it would:")
        print("\n".join(f"  - {n}" for n in notes))
        print(
            "Your filters work exactly as before. Job sites are now asked for search_terms, set to the searches\n"
            "the code made before; Workday sites are searched with the first four of those instead of single words."
        )
        if not yes("Update config.json?", d, default=True):
            sys.exit("Left as it is. The pipeline needs the new names, so run ./scout init again when you're ready.")
        raw, changed = new, True
    current = raw.get("master_cv") or ""
    master = str(Path(current).expanduser()) if current else ""
    if not master or not Path(master).is_file():
        if master:
            # Kept unless you type a new path: the file may only be missing for now (a drive not mounted, a sync).
            print(f"Your master CV isn't at {master} right now.")
        answer = ask("Your master CV (the full one tailored CVs start from); Enter to keep this", current, d)
        if answer != current:
            raw["master_cv"], changed = answer, True
    if "documents_dir" not in raw:
        answer = ask("Where to save tailored CVs and cover letters, one folder per role; type none to skip", "none", d)
        raw["documents_dir"], changed = ("" if answer.lower() == "none" else answer), True
    problems = settings.problems(raw)
    if problems:
        print("\nconfig.json needs fixing:")
        print("\n".join(f"  - {p}" for p in problems))
        print("Every setting is described in docs/configuration.md.")
        if changed and yes("Save the changes made so far anyway?", d, default=True):
            save(path, raw, backup=True)
        sys.exit(1)
    if changed:
        save(path, raw, backup=True)
        print("Updated config.json.")
    else:
        print("Every setting checks out.")
    return raw


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--defaults", action="store_true", help="take every default without asking (no schedule)")
    args = ap.parse_args()
    d = args.defaults
    os.chdir(ROOT)

    print("agentic-job-scout setup. Press Enter to take the default in brackets.\n")
    config_path = common.config_path()  # JOB_SCOUT_CONFIG if set, as every other command reads
    existed = config_path.exists()
    if existed:
        raw = existing_config(config_path, d)
    else:
        raw = new_config(d)
        problems = settings.problems(raw)
        if problems:
            sys.exit("Those answers don't work yet:\n" + "\n".join(f"  - {p}" for p in problems))
        save(config_path, raw, backup=False)
        print("\nWrote config.json.")
    cfg = settings.load(raw)
    if flat := roles.flat_notes(cfg):
        print(f"\n{len(flat)} role notes use the older one-file layout, which runs no longer read.")
        print("They need moving into one folder per role (backed up first). Until then, runs stop.")
        migrate = [sys.executable, str(SCOUT), "migrate"]
        if not d and yes("Move them now?", d, default=True):
            # check=False: a failed move is reported here, and setup carries on to the tool checks.
            if subprocess.run([*migrate, "--apply"], check=False).returncode:
                print("The move stopped: see the messages above. Preview it with: ./scout migrate")
        else:
            print("Preview it with: ./scout migrate   then add --apply")

    print("\nChecking tools:")
    problems = check_tools(cfg["claude_backend"])

    print("\nFolders:")
    for name in ("runs", "state"):
        (ROOT / name).mkdir(exist_ok=True)
    evidence = Path(cfg["evidence_file"])
    folders = [evidence.parent, cfg["roles_dir"], cfg["runs_dir"]]
    if cfg["apps_dir"]:
        folders.append(cfg["apps_dir"])
    for folder in folders:
        folder.mkdir(parents=True, exist_ok=True)
        print(f"  ok  {folder}")
    if not evidence.exists():
        shutil.copy(ROOT / "examples" / "Evidence.md", evidence)
        print(f"  new {evidence}: fill this in before the first run")
    if not existed:  # the tracker views; on an existing setup, ./scout tracker rewrites them when you ask
        r = subprocess.run([sys.executable, str(SCOUT), "tracker"], check=False, capture_output=True, text=True)
        print("  ok  tracker views" if r.returncode == 0 else f"  --  tracker views: {r.stderr.strip()[-200:]}")

    if yes(f"\nRun it on a schedule ({schedule.describe(cfg)})?", d):
        if shutil.which("systemctl"):
            schedule.install(cfg, schedule.python_for(cfg))
        else:
            print("No systemd here. Add these lines with `crontab -e`:\n")
            print("\n".join(schedule.cron_line(cfg, schedule.python_for(cfg))))

    print("\nNext:")
    print(f"  1. Fill in {evidence}: Claude judges every advert against it.")
    print("  2. Read config.json once: docs/configuration.md explains each setting in plain words.")
    print("  3. Try it: ./scout run --no-discover --limit 10   (reviews 10 adverts and writes their notes)")
    if problems:
        print("\nFix first: " + ", ".join(problems) + ".")
        sys.exit(1)


if __name__ == "__main__":
    main()
