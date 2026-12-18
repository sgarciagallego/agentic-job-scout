#!/usr/bin/env python3
"""Set up agentic-job-scout in a few minutes: ./init.py

Asks six questions (press Enter to take the default in brackets), then:

1. checks what's installed (Python, Claude Code or the API key, and the optional tools);
2. writes config.json from config.example.json with your answers;
3. creates your folders and an Evidence.md to fill in, if you don't have one;
4. optionally installs the daily systemd timers.

It never overwrites an existing config.json, Evidence.md or systemd unit. Run it again at
any time to check the setup.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
UNITS = HERE / "systemd"
USER_UNITS = Path.home() / ".config" / "systemd" / "user"
DEFAULT_REPO = "%h/Projects/agentic-job-scout"  # the path the unit files are written for


def ask(question: str, default: str, use_defaults: bool) -> str:
    if use_defaults:
        return default
    answer = input(f"{question} [{default}]: ").strip()
    return answer or default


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
            "python3 -m venv .venv && .venv/bin/pip install -e '.[api]', then run init.py with .venv/bin/python",
        )
        key = bool(os.environ.get("ANTHROPIC_API_KEY"))
        line(key, "ANTHROPIC_API_KEY", "put ANTHROPIC_API_KEY=... in ~/.config/agentic-job-scout/env (chmod 600)")
        if not sdk:
            problems.append("the anthropic SDK")
    for tool, why in [
        ("pdfinfo", "page counts in check_docs.py (poppler-utils)"),
        ("notify-send", "desktop alerts (libnotify)"),
        ("node", "the cover letter prose check"),
        ("systemctl", "the daily timers"),
    ]:
        line(shutil.which(tool) is not None, f"{tool} (optional)", f"needed only for {why}")
    return problems


def build_config(example: dict, answers: dict[str, str]) -> dict:
    """config.example.json with the answers filled in."""
    c = dict(example)
    career = answers["career_dir"]
    c.update(
        applicant_name=answers["name"],
        first_name=answers["name"].split()[0],
        candidate=answers["candidate"],
        salary_floor_gbp=int(answers["floor"]),
        career_dir=career,
        evidence_file=f"{career.rstrip('/')}/Profile/Evidence.md",
        vault=answers["notes_dir"],
        claude_backend=answers["backend"],
    )
    return c


def render_unit(text: str, repo: Path, python: str) -> str:
    """A unit file pointed at this copy of the repo and the right Python."""
    home = str(Path.home())
    where = str(repo).replace(home, "%h", 1) if str(repo).startswith(home) else str(repo)
    return text.replace(DEFAULT_REPO, where).replace("/usr/bin/python3", python)


def install_units(python: str) -> None:
    USER_UNITS.mkdir(parents=True, exist_ok=True)
    for unit in sorted(UNITS.glob("agentic-job-scout*")):
        target = USER_UNITS / unit.name
        if target.exists() or target.is_symlink():
            print(f"  kept {target} (already there)")
            continue
        target.write_text(render_unit(unit.read_text(), HERE, python))
        print(f"  wrote {target}")
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
    subprocess.run(
        ["systemctl", "--user", "enable", "--now", "agentic-job-scout.timer", "agentic-job-scout-discover.timer"],
        check=False,
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--defaults", action="store_true", help="take every default without asking (no timers)")
    args = ap.parse_args()
    d = args.defaults
    os.chdir(HERE)

    print("agentic-job-scout setup. Press Enter to take the default in brackets.\n")
    config_path = HERE / "config.json"
    existed = config_path.exists()
    if existed:
        print("config.json already exists, so it's kept as it is.")
        cfg = json.loads(config_path.read_text())
        backend = cfg.get("claude_backend", "claude-code")
    else:
        answers = {
            "name": ask("1/6 Your full name, as on your CV", "Alex Example", d),
            "candidate": ask("2/6 You in a few words, for Claude", "a UK frontend engineer", d),
            "floor": ask("3/6 Lowest salary you'd take, in GBP", "60000", d),
            "career_dir": ask("4/6 Folder for your evidence and applications", "~/Career", d),
            "notes_dir": ask("5/6 Folder for the tracker notes (an Obsidian vault, or any folder)", "~/Notes", d),
            "backend": ask("6/6 Claude via your Claude Code login or an API key? (claude-code/api)", "claude-code", d),
        }
        if answers["backend"] not in ("claude-code", "api"):
            sys.exit('The last answer must be "claude-code" or "api".')
        if not answers["floor"].isdigit():
            sys.exit("The salary must be a whole number, such as 60000.")
        example = json.loads((HERE / "config.example.json").read_text())
        cfg = build_config(example, answers)
        config_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
        print("\nWrote config.json.")
        backend = answers["backend"]

    print("\nChecking tools:")
    problems = check_tools(backend)

    print("\nFolders:")
    for name in ("runs", "state"):
        (HERE / name).mkdir(exist_ok=True)
    career = Path(os.path.expanduser(cfg["career_dir"]))
    evidence = Path(os.path.expanduser(cfg["evidence_file"]))
    notes = Path(os.path.expanduser(cfg["vault"]))
    for folder in (
        career / cfg.get("applications_folder", "Applications"),
        evidence.parent,
        notes / cfg["roles_folder"],
        notes / cfg["runs_folder"],
    ):
        folder.mkdir(parents=True, exist_ok=True)
        print(f"  ok  {folder}")
    if not evidence.exists():
        shutil.copy(HERE / "examples" / "Evidence.md", evidence)
        print(f"  new {evidence}: fill this in before the first run")
    if not existed:  # the tracker views; on an existing setup, ./tracker.py rewrites them when you ask
        r = subprocess.run([sys.executable, str(HERE / "tracker.py")], check=False, capture_output=True, text=True)
        print("  ok  tracker views" if r.returncode == 0 else f"  --  tracker views: {r.stderr.strip()[-200:]}")

    if shutil.which("systemctl") and yes("\nRun it every morning with systemd timers (6am discovery, 7am run)?", d):
        venv = HERE / ".venv" / "bin" / "python"
        install_units(str(venv) if backend == "api" and venv.exists() else "/usr/bin/python3")

    print("\nNext:")
    print(f"  1. Fill in {evidence}: Claude judges every advert against it.")
    print('  2. Put your strengths in config.json under "strengths" (docs/configuration.md lists every setting).')
    print("  3. Try it: ./run.py --limit 10   (reviews 10 adverts and writes their notes)")
    if problems:
        print("\nFix first: " + ", ".join(problems) + ".")
        sys.exit(1)


if __name__ == "__main__":
    main()
