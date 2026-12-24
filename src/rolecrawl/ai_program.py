"""Starting an AI's own program: found by its full path, in an empty folder, with the question on stdin.

Every AI reached through a program goes through `run`, and nothing else in rolecrawl starts one (a test checks).
"""

from __future__ import annotations

import contextlib
import os
import re
import subprocess
import sys
from pathlib import Path

from . import files, scratch
from .ai import Failed, Fault, Provider, all_keys

Done = subprocess.CompletedProcess[str]  # what a program printed, and its exit code
SECONDS_TO_END = 5  # how long a program has to end once it is asked to


def nvm_dir() -> Path:
    """Where nvm keeps its Nodes: NVM_DIR, nvm's own setting, or else its default, ~/.nvm."""
    return Path(os.environ.get("NVM_DIR") or Path.home() / ".nvm")


def newest_node(nvm: Path) -> list[str]:
    """The bin folder of the newest Node that nvm installed in `nvm`, or nothing if it installed none.

    Newest by version number, not by name: v9 sorts after v22 as text.
    """

    def version(path: Path) -> tuple[int, ...]:
        return tuple(int(n) for n in re.findall(r"\d+", path.parent.name))

    return [str(p) for p in sorted((nvm / "versions/node").glob("*/bin"), key=version)][-1:]


def node_dirs() -> list[str]:
    """nvm's newest Node bin folder, off Windows only: nvm for Windows keeps a different layout."""
    return [] if sys.platform == "win32" else newest_node(nvm_dir())


# A scheduled run and the watcher start with a bare PATH. Add the newest Node from nvm, if that's where it
# is: an npm install of an AI's program puts it in that folder, and the prose check runs `node` from it.
_node = node_dirs()
# ROLECRAWL_HEADLESS marks every program this starts, so the project's own Claude Code hooks
# (.claude/hooks/) do nothing inside it. Without it, a headless run in this folder fires the Stop
# hook, which runs the tests, which can start more headless runs, without end.
ENV = dict(
    os.environ,
    PATH=os.pathsep.join([*_node, os.environ.get("PATH", "/usr/bin:/bin")]),
    ROLECRAWL_HEADLESS="1",
)


def environment(credentials: bool = True) -> dict[str, str]:
    """ENV with the keys and tokens as they are now: the watcher reads your key file again when you change it.

    Without `credentials` it has none of them, for a program that is no AI.
    """
    rest = {name: value for name, value in ENV.items() if name not in {*files.ENV_NAMES, *all_keys()}}
    now = {name: os.environ[name] for name in files.ENV_NAMES if name in os.environ}
    return rest | now if credentials else rest


def find(provider: Provider) -> str:
    """The full path of the AI's program, searched for on ENV's PATH, or a stop that says what to install.

    On Windows an npm install gives only a .cmd file, which Windows runs through cmd.exe and its shell rules,
    with no escaping from Python: an argument can hold quotes and braces. So that stops too.
    One in the folder you started in is passed over (files.program_path).
    """
    if found := files.program_path(provider.program, ENV["PATH"]):
        return found
    raise missing(provider)


def missing(provider: Provider) -> Failed:
    """The stop for a program that is not here, with what to install."""
    if only := files.cmd_only(provider.program, ENV["PATH"]):
        return Failed(Fault.MISSING, f"{provider.program_name} here is an npm install. {only}{provider.on_windows}")
    return Failed(
        Fault.MISSING,
        f"{provider.program_name} (the `{provider.program}` command) is missing where rolecrawl runs. {provider.install}",
    )


def switched_off() -> bool:
    """Whether no AI may be reached from here: ROLECRAWL_NO_AI is set, as the tests and scripts/sandboxed.sh set it."""
    return bool(os.environ.get("ROLECRAWL_NO_AI"))


def finished(command: list[str], *, input: str, timeout: float, env: dict[str, str], cwd: str | Path) -> Done:
    """What a program printed, once it has ended. It is subprocess.run, but for a program that takes too long.

    That one is asked to end, and killed only when it does not. Killed at once, a launcher such as npm's could not pass
    it on, and the program that it started would go on using your plan. The same goes for one that Ctrl+C stopped.
    """
    with subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",  # Windows' own code page would garble the answer
        errors="replace",
        env=env,
        cwd=cwd,
    ) as process:
        try:
            out, err = process.communicate(input, timeout=timeout)
        except BaseException:
            process.terminate()
            try:
                with contextlib.suppress(subprocess.TimeoutExpired):
                    process.communicate(timeout=SECONDS_TO_END)  # reads on, as a full pipe would hold it up
            finally:
                process.kill()  # does nothing to one that has ended
            raise
    return Done(command, process.returncode, out, err)


def run(provider: Provider, command: list[str], stdin: str, *, env: dict[str, str], timeout: float) -> Done:
    """What the program printed. `command` starts with its full path, never a bare name.

    It starts in a new, empty folder readable by you alone, in the system's temporary folder. So no instructions,
    hooks or memory of the folder rolecrawl started in, or of any folder above it, reach the AI. Every AI's key is
    taken out of `env`, whatever set it: a program is used with the sign-in of its own.
    """
    if switched_off():
        raise Failed(Fault.OFF)
    withheld = all_keys()
    with scratch.folder(scratch.AI) as here:
        try:
            return finished(
                command,
                input=stdin,
                timeout=timeout,
                env={name: value for name, value in env.items() if name not in withheld},
                cwd=here,
            )
        except subprocess.TimeoutExpired:
            # Its own message holds the whole command, rules included, which must never reach a note or an alert.
            raise Failed(Fault.SLOW) from None
        except FileNotFoundError:  # removed between finding it and starting it
            raise missing(provider) from None
