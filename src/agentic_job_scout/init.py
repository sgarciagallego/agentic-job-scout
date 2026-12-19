#!/usr/bin/env python3
"""Set up agentic-job-scout in a few minutes: ./scout init

Asks a few plain questions (press Enter to take the default in brackets), then:

1. checks what's installed (Python, Claude Code or the API key, and the optional tools);
2. writes ~/.config/agentic-job-scout/config.toml with your answers, a comment on every setting;
3. creates your folders and an Evidence.md to fill in, if you don't have one;
4. optionally schedules the runs (see schedule.py).

Run it again at any time to check the setup. On an existing config.toml it checks every
setting and asks for anything missing, changing only those lines, so your own comments stay.
A config.json from an older version is moved into config.toml, and kept as a backup. It
never overwrites an Evidence.md.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from . import common, files, places, relocate, roles, schedule, settings
from .common import LEGACY_CONFIG, ROOT

SCHEMA = (files.SHIPPED / "config.schema.json").as_uri()  # for editors: see docs/customising.md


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


def check_own_files() -> list[str]:
    """List your own copies of shipped files, and any mistakes in your prompts. Returns the problems."""
    mine = files.overrides()
    if not mine:
        return []
    print(f"\nYour own copies, in {files.user_dir()} (see docs/customising.md):")
    problems = []
    for rel in mine:
        found = files.prompt_problems(Path(rel).stem) if rel.startswith("prompts/") else []
        print(f"  {'ok ' if not found else '-- '} {rel}" + "".join(f": {f}" for f in found))
        problems += found
    return problems


def days_answer(answer: str) -> str | list[str]:
    """'daily', 'weekdays', or 'Mon, Thu' as a list of days."""
    a = answer.strip().lower()
    if a in ("daily", "every day", ""):
        return "daily"
    if a == "weekdays":
        return "weekdays"
    return [d.strip()[:3].title() for d in answer.split(",") if d.strip()]


def build_config(example: dict[str, Any], answers: dict[str, str], own: dict[str, Any] | None = None) -> dict[str, Any]:
    """config.example.toml with the answers filled in, and the answers in your own words."""
    c = dict(example) | (own or {})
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


# The questions only you can answer, as (setting, question). Empty answers are fine: each one
# just leaves that part out of your letters.
OWN_WORDS = [
    ("elevator_pitch", "Who you are in two or three sentences, as you'd say it to someone you've just met"),
    ("personal_values", "What matters to you in work (several with commas)"),
    ("personal_interests", "Interests outside work you'd happily talk about (several with commas)"),
    (
        "right_to_work",
        "Your right to work, as your CV should say it, such as 'British citizen with the right to work in the UK'",
    ),
]


def in_your_own_words(d: bool, only: set[str] | None = None) -> dict[str, Any]:
    """Ask the questions only you can answer, as settings; `only` limits them to those settings."""
    print(
        "\nIn your own words. These make your cover letters sound like you, and let Claude find what you\n"
        "share with a company. Write them as you'd say them; Enter skips any of them.\n"
    )
    out: dict[str, Any] = {}
    for setting, question in OWN_WORDS:
        if only is None or setting in only:
            answer = ask(question, "", d)
            out[setting] = (
                [x.strip() for x in answer.split(",") if x.strip()] if setting.startswith("personal_") else answer
            )
    return out


WORK_SETUPS = ("remote", "hybrid", "on-site")


def work_setup_answer(answer: str) -> list[str]:
    """'1, 2', 'remote hybrid' or 'on-site' as the work_setup list, in a fixed order; [] if none is recognised."""
    picked = set()
    for word in answer.lower().replace(",", " ").split():
        way = WORK_SETUPS[int(word) - 1] if word in ("1", "2", "3") else word
        picked.add({"onsite": "on-site", "office": "on-site"}.get(way, way))
    return [w for w in WORK_SETUPS if w in picked]


def where_you_work(d: bool, only: set[str] | None = None, setup: list[str] | None = None) -> dict[str, Any]:
    """Ask how and where you'd work; `only` limits it to those settings, `setup` is your work_setup so far."""
    print("\nHow and where you'd work\n")
    out: dict[str, Any] = {}
    if only is None or "home" in only:
        out["home"] = ask("Where you live, as a town or area (Enter to skip)", "", d)
    setup = setup or ["remote"]
    if only is None or "work_setup" in only:
        print("  1 remote    2 hybrid    3 on-site")
        while not (setup := work_setup_answer(ask("Which would you take? Pick one or more, such as 1, 2", "1", d))):
            print("  Pick at least one of 1, 2 and 3.")
        out["work_setup"] = setup
    if {"hybrid", "on-site"} & set(setup) and (only is None or {"commutable", "work_setup"} & only):
        home = out.get("home", "")
        while not (near := ask_list("Places you could reach for office days (several with commas)", home, d)):
            print("  Hybrid and on-site roles need at least one place.")
        out["commutable"] = near
    if "hybrid" in setup and (only is None or {"office_days_max", "work_setup"} & only):
        while (days := ask("For hybrid roles, the most office days a week you'd do (1 to 5)", "2", d)) not in tuple(
            "12345"
        ):
            print("  A number from 1 to 5.")
        out["office_days_max"] = int(days)
    return out


def _words(answer: str) -> list[str]:
    return [x.strip() for x in answer.split(",") if x.strip()]


def _claims(answer: str) -> list[dict[str, Any]]:
    """Tools you've only tried, as claim rules: the letter's gap paragraph may still name them."""
    return [
        {"pattern": rf"\b{re.escape(t)}\b", "message": f"claims {t}, which you've only tried", "skip_if_gap": True}
        for t in _words(answer)
    ]


def _bans(answer: str) -> list[dict[str, Any]]:
    return [{"pattern": re.escape(w), "message": f"contains {w}"} for w in _words(answer)]


def _watchlist(answer: str) -> list[dict[str, str]]:
    """'Acme https://acme.com/careers, https://jobs.example.org' as watchlist entries; a missing name comes from the address."""
    out = []
    for item in _words(answer):
        url = next((w for w in item.split() if w.startswith("http")), "")
        if not url:
            print(f"  skipped {item!r}: it needs a careers page starting with http")
            continue
        name = item.replace(url, "").strip() or urlparse(url).hostname.removeprefix("www.").split(".")[0].title()  # type: ignore[union-attr]
        out.append({"name": name, "careers_url": url})
    return out


# The rest of what only you can answer, as (setting, heading, question, how to read the answer).
# Lists of rules and companies are added to what's there; the rest replace it.
YOUR_RULES: list[tuple[str, str, str, Any]] = [
    ("off_stack_must_haves", "Your skills", "Skills you don't have, so an advert requiring one is a hard gap", _words),
    ("adjacent_stack", "Your skills", "Tools close to yours you'd pick up quickly, so they're only a soft gap", _words),
    (
        "outside_field",
        "Your skills",
        "Disciplines that aren't yours, such as native mobile or data engineering",
        _words,
    ),
    ("never", "Roles to leave out", "Kinds of role to always leave out, such as gambling or defence", _words),
    ("employment", "Roles to leave out", "What employment you'd take, in words", str.strip),
    ("title_exclude", "Roles to leave out", "Words that rule a job title out, such as intern or lead", _words),
    ("claim_rules", "Your CV and letters", "Tools you've only tried, which they must never claim", _claims),
    ("doc_bans", "Your CV and letters", "Words or punctuation they must never contain", _bans),
    ("locale", "Your CV and letters", "Spelling for your letters, such as en-GB or en-US", str.strip),
    (
        "watchlist",
        "Companies to watch",
        "Companies to check every run, as a name and careers page, such as Acme https://acme.com/careers",
        _watchlist,
    ),
]
ADDED = {"claim_rules", "doc_bans", "watchlist"}


def your_rules(d: bool, start: dict[str, Any], only: set[str] | None = None) -> dict[str, Any]:
    """Ask the rest of what only you can answer; `start` gives the defaults shown. Enter keeps them."""
    out: dict[str, Any] = {}
    heading = ""
    for setting, group, question, read in YOUR_RULES:
        if only is not None and setting not in only:
            continue
        if group != heading:
            heading = group
            print(f"\n{group}\n")
        current = start.get(setting, settings.SETTINGS[setting].default)
        if setting in ADDED:
            out[setting] = list(current) + read(ask(question + " (several with commas; Enter for none)", "", d))
        elif isinstance(current, list):
            out[setting] = read(ask(question + " (several with commas)", ", ".join(current), d))
        else:
            out[setting] = read(ask(question, str(current), d))
    return out


def new_config(d: bool) -> dict[str, Any]:
    """Ask the setup questions and return the new config."""
    print("About you\n")
    name = ask("Your full name, as on your CV", "Alex Example", d)
    print(f"  Countries: {', '.join(places.COUNTRIES)}")
    country = places.find_country(ask("The country you live in", "United Kingdom", d))
    if not country:
        sys.exit("That country isn't in the list yet: add it to data/places.toml (see docs/customising.md).")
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
    own = where_you_work(d)
    own |= in_your_own_words(d)
    example = files.read_toml(files.SHIPPED / "config.example.toml")
    own |= your_rules(d, example | {"locale": home["locale"]})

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
        own,
    )


def backup(path: Path) -> None:
    """Copy a file aside before changing it. The time as well as the date: a second save the same day keeps the first."""
    if path.exists():
        kept = path.with_name(f"{path.name}.{datetime.now():%Y-%m-%d-%H%M%S}.bak")
        shutil.copy(path, kept)
        print(f"  kept the old one as {kept.name}")


def save(path: Path, cfg: dict[str, Any]) -> None:
    """Write the whole config.toml, a comment above every setting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(settings.to_toml(cfg, SCHEMA))


def update(path: Path, cfg: dict[str, Any], changes: dict[str, Any]) -> None:
    """Change only these settings in config.toml, keeping every other line and comment."""
    backup(path)
    text = files.set_toml(path.read_text(), changes)
    if text is None:  # a changed setting spans several lines: write the file afresh
        print("  rewrote config.toml in full; any comments of your own are in the backup")
        save(path, cfg)
    else:
        path.write_text(text)


def existing_config(raw: dict[str, Any], d: bool) -> tuple[dict[str, Any], dict[str, Any], bool]:
    """A config checked and completed: (the config, the settings changed, whether to rewrite it whole)."""
    changes: dict[str, Any] = {}
    whole = False
    if settings.OLD & set(raw):
        new, notes = settings.upgrade(raw)
        print("It uses some old setting names. Updating it would:")
        print("\n".join(f"  - {n}" for n in notes))
        print(
            "Your filters work exactly as before. Job sites are now asked for search_terms, set to the searches\n"
            "the code made before; Workday sites are searched with the first four of those instead of single words."
        )
        if not yes("Update it?", d, default=True):
            sys.exit("Left as it is. The pipeline needs the new names, so run ./scout init again when you're ready.")
        raw, whole = new, True
    current = raw.get("master_cv") or ""
    master = str(Path(current).expanduser()) if current else ""
    if not master or not Path(master).is_file():
        if master:
            # Kept unless you type a new path: the file may only be missing for now (a drive not mounted, a sync).
            print(f"Your master CV isn't at {master} right now.")
        answer = ask("Your master CV (the full one tailored CVs start from); Enter to keep this", current, d)
        if answer != current:
            changes["master_cv"] = answer
    if missing := {"home", "work_setup"} - set(raw):
        changes |= where_you_work(d, missing)
    elif {"hybrid", "on-site"} & set(raw["work_setup"]) and (missing := {"commutable", "office_days_max"} - set(raw)):
        changes |= where_you_work(d, missing, raw["work_setup"])
    if missing := {setting for setting, _ in OWN_WORDS if setting not in raw}:
        changes |= in_your_own_words(d, missing)
    if missing := {setting for setting, *_ in YOUR_RULES if setting not in raw}:
        home = places.COUNTRIES.get(raw.get("country") or "United Kingdom", {})
        changes |= your_rules(d, {"locale": home.get("locale", "en-GB")}, missing)
    if "documents_dir" not in raw:
        answer = ask("Where to save tailored CVs and cover letters, one folder per role; type none to skip", "none", d)
        changes["documents_dir"] = "" if answer.lower() == "none" else answer
    return raw | changes, changes, whole


def point_schema(path: Path) -> None:
    """Point config.toml's #:schema line at this version's schema, which moves with the code."""
    first, sep, rest = path.read_text().partition("\n")
    if first.startswith("#:schema ") and first != f"#:schema {SCHEMA}":
        path.write_text(f"#:schema {SCHEMA}{sep}{rest}")
        print("  pointed the editor's schema line at this version")


def settings_file(d: bool) -> tuple[dict[str, Any], bool]:
    """Your checked settings, written to config.toml when anything changed, and whether they existed before."""
    path = common.config_path()  # JOB_SCOUT_CONFIG if set, as every other command reads
    legacy = not path.exists() and LEGACY_CONFIG.exists() and "JOB_SCOUT_CONFIG" not in os.environ
    if not path.exists() and not legacy:
        raw = new_config(d)
        if problems := settings.problems(raw):
            sys.exit("Those answers don't work yet:\n" + "\n".join(f"  - {p}" for p in problems))
        save(path, raw)
        print(f"\nWrote {path}.")
        return raw, False
    if legacy:
        print(f"Your settings are in {LEGACY_CONFIG}, from an older version. They move to {path},")
        print("with a comment on every setting; config.json is kept as a backup.\n")
        try:
            raw = json.loads(LEGACY_CONFIG.read_text())
        except ValueError as e:
            sys.exit(f"{LEGACY_CONFIG} isn't valid JSON: {e}. Fix it, then run ./scout init again.")
        raw = {k: v for k, v in raw.items() if not k.startswith("_")}  # its notes are comments in config.toml now
    else:
        print(f"{path} already exists, so it's checked rather than replaced.\n")
        point_schema(path)
        raw = files.read_toml(path)
    raw, changes, whole = existing_config(raw, d)
    if problems := settings.problems(raw):
        print("\nYour settings need fixing:")
        print("\n".join(f"  - {p}" for p in problems))
        print("Every setting is described in docs/configuration.md.")
        if (legacy or changes or whole) and yes("Save the changes made so far anyway?", d, default=True):
            write(path, raw, changes, legacy or whole)
        sys.exit(1)
    if legacy or changes or whole:
        write(path, raw, changes, legacy or whole)
        print(f"Updated {path}.")
    else:
        print("Every setting checks out.")
    if legacy:
        moved = LEGACY_CONFIG.with_name(f"config.json.{datetime.now():%Y-%m-%d-%H%M%S}.bak")
        LEGACY_CONFIG.rename(moved)
        print(f"  {LEGACY_CONFIG.name} is now {moved.name}")
    return raw, True


def write(path: Path, raw: dict[str, Any], changes: dict[str, Any], whole: bool) -> None:
    if whole:
        backup(path)
        save(path, raw)
    else:
        update(path, raw, changes)


def move_saved_files(d: bool) -> None:
    """Offer to move what an older version saved in the project's state/ and runs/ to the XDG folders."""
    todo = relocate.plan()
    if not todo:
        return
    print(
        f"\nOlder versions saved your data in the project, in {relocate.OLD_STATE.name}/ and {relocate.OLD_RUNS.name}/."
    )
    print("It now lives outside the code, so updating or deleting the project can't lose it:")
    print("\n".join(relocate.summary(todo)))
    if not yes("Move it now?", d, default=True):
        sys.exit("Left where it is. Runs stop until it's moved, so run ./scout init again when you're ready.")
    moved, clashes = relocate.move()
    print(f"  moved {len(moved)} files")
    for old, new in clashes:
        print(f"  left {old.relative_to(ROOT)}: {new} already exists. Keep whichever you want, and delete the other.")
    if clashes:
        sys.exit("Runs stop until those are sorted out. Then run ./scout init again.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--defaults", action="store_true", help="take every default without asking (no schedule)")
    args = ap.parse_args()
    d = args.defaults

    print("agentic-job-scout setup. Press Enter to take the default in brackets.\n")
    raw, existed = settings_file(d)
    cfg = settings.load(raw)
    move_saved_files(d)
    if flat := roles.flat_notes(cfg):
        print(f"\n{len(flat)} role notes use the older one-file layout, which runs no longer read.")
        print("They need moving into one folder per role (backed up first). Until then, runs stop.")
        migrate, env = files.scout("migrate", "--apply")
        if not d and yes("Move them now?", d, default=True):
            # check=False: a failed move is reported here, and setup carries on to the tool checks.
            if subprocess.run(migrate, env=env, check=False).returncode:
                print("The move stopped: see the messages above. Preview it with: ./scout migrate")
        else:
            print("Preview it with: ./scout migrate   then add --apply")

    print("\nChecking tools:")
    problems = check_tools(cfg["claude_backend"])
    problems += check_own_files()

    print("\nFolders:")
    for folder in (common.DATA, common.REVIEWS, common.STATE, common.LOGS, common.LISTINGS):
        files.make_dir(folder)
    print(f"  ok  {common.DATA}  (your boards and Claude's verdicts: back this up)")
    print(f"  ok  {common.STATE}  (seen adverts, fingerprints, logs)")
    print(f"  ok  {common.CACHE}  (listings a run can fetch again)")
    evidence = Path(cfg["evidence_file"])
    folders = [evidence.parent, cfg["roles_dir"], cfg["runs_dir"]]
    if cfg["apps_dir"]:
        folders.append(cfg["apps_dir"])
    for folder in folders:
        folder.mkdir(parents=True, exist_ok=True)
        print(f"  ok  {folder}")
    if not evidence.exists():
        shutil.copy(files.find("templates/Evidence.md"), evidence)
        print(f"  new {evidence}: fill this in before the first run")
    if not existed:  # the tracker views; on an existing setup, ./scout tracker rewrites them when you ask
        tracker, env = files.scout("tracker")
        r = subprocess.run(tracker, env=env, check=False, capture_output=True, text=True)
        print("  ok  tracker views" if r.returncode == 0 else f"  --  tracker views: {r.stderr.strip()[-200:]}")

    if yes(f"\nRun it on a schedule ({schedule.describe(cfg)})?", d):
        if shutil.which("systemctl"):
            schedule.install(cfg, schedule.python_for(cfg))
        else:
            print("No systemd here. Add these lines with `crontab -e`:\n")
            print("\n".join(schedule.cron_line(cfg, schedule.python_for(cfg))))

    print("\nNext:")
    print(f"  1. Fill in {evidence}: Claude judges every advert against it.")
    print(f"  2. Read {common.config_path()} once: each setting has a comment, and docs/configuration.md says more.")
    print("  3. Try it: ./scout run --no-discover --limit 10   (reviews 10 adverts and writes their notes)")
    if problems:
        print("\nFix first: " + ", ".join(problems) + ".")
        sys.exit(1)


if __name__ == "__main__":
    main()
