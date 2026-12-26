"""Starting an AI's own program: found by its full path, in an empty folder, with the question on stdin.

Every AI reached through a program goes through `run`, and nothing else in rolecrawl starts one (a test checks).
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

from . import files, saved_files, scratch, systems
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


# What a program needs of your environment to start, to find your sign-in and to get out through a proxy. The rest
# stays out of it: a key, an address or a setting of yours could change who is asked, who pays or what it may do.
NEEDED = (
    *("HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR"),
    *("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"),
    *("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "all_proxy", "no_proxy"),
    *("SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS"),  # an organisation's own certificates
    *("SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "TEMP", "TMP"),  # and these on Windows
    *("USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES"),
)


def bare_env(**more: str) -> dict[str, str]:
    """An environment made from nothing: what every program needs (NEEDED), and `more`."""
    kept = {name: os.environ[name] for name in NEEDED if name in os.environ}
    return kept | {"PATH": ENV["PATH"], "TERM": "dumb", "ROLECRAWL_HEADLESS": "1"} | more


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
    """The stop for a program that is not here, with what to install. In the container, what the image lacks."""
    if systems.in_image():
        name = provider.program_name
        instead = (
            "Set CLAUDE_CODE=1 in .env, then run docker compose build and docker compose up -d. Or use the published "
            "image whose tag ends in -claude-code, or an AI with a key"
            if provider.name == "claude-code"
            else "On a server, choose Claude Code or an AI with a key"
        )
        return Failed(Fault.MISSING, f"{name} is not in this image. {instead}.")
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


def own_folder(provider: Provider) -> Path:
    """Where the folder is that the program keeps between calls, which is rolecrawl's alone. It may not be there yet."""
    return saved_files.STATE / "ai" / provider.name


def home(provider: Provider) -> Path:
    """That folder, made if it is not there."""
    return files.make_dir(own_folder(provider))


def run(
    provider: Provider, command: list[str], stdin: str, *, here: Path | None = None, env: dict[str, str], timeout: float
) -> Done:
    """What the program printed. `command` starts with its full path, never a bare name.

    It starts in `here`, or in a new, empty folder readable by you alone in the system's temporary folder. So no instructions,
    hooks or memory of the folder rolecrawl started in, or of any folder above it, reach the AI. Every AI's key is
    taken out of `env`, whatever set it: a program is used with the sign-in of its own.
    """
    if switched_off():
        raise Failed(Fault.OFF)
    withheld = all_keys()
    with contextlib.nullcontext(here) if here else scratch.folder(scratch.AI) as cwd:
        try:
            return finished(
                command,
                input=stdin,
                timeout=timeout,
                env={name: value for name, value in env.items() if name not in withheld},
                cwd=cwd,
            )
        except subprocess.TimeoutExpired:
            # Its own message holds the whole command, rules included, which must never reach a note or an alert.
            raise Failed(Fault.SLOW) from None
        except FileNotFoundError:  # removed between finding it and starting it
            raise missing(provider) from None


def numbers(version: str) -> tuple[int, ...]:
    """The first version number in a text, to compare: "codex-cli 0.180.0" gives (0, 180, 0). None gives ()."""
    found = re.search(r"\d+(?:\.\d+)+", version)
    return tuple(int(n) for n in found[0].split(".")) if found else ()


VERSION_WAIT = 30.0  # seconds: a program that has just been updated can be slow to start
_new_enough = set[tuple[str, int]]()  # each program that passed, and when its file last changed


def version(provider: Provider) -> str:
    """What the program answers to --version, which asks no AI."""
    return run(provider, [find(provider), "--version"], "", env=bare_env(), timeout=VERSION_WAIT).stdout.strip()


def check_version(provider: Provider) -> None:
    """Stop at a program older than the row's `lowest`: nobody has seen that its tools can be turned off."""
    path = Path(find(provider))
    this = (str(path), path.stat().st_mtime_ns)
    if this in _new_enough:
        return
    here = numbers(version(provider))
    if here < numbers(provider.lowest):
        name = provider.program_name
        which = f"The {name} here is {'.'.join(map(str, here))}" if here else f"{name} did not say which version it is"
        raise Failed(
            Fault.MISSING,
            f"{which}, and rolecrawl needs {provider.lowest} or later, where it knows how to turn every tool off. "
            f"Update {name}, then try again.",
        )
    _new_enough.add(this)


def changed(provider: Provider) -> Failed:
    """The stop for a program that no longer knows a switch of its ban. It is not started without it."""
    name = provider.program_name
    return Failed(
        Fault.BLOCKED,
        f"{name} no longer knows a switch that rolecrawl turns its tools off with, so it was asked nothing. "
        f"Update rolecrawl, or go back to {name} {provider.tested}.",
    )


QUIET = 60.0  # seconds without a call, after which the next one goes alone
_first = threading.Lock()
_ended: dict[str, float] = {}  # when the last call to each AI ended


@contextlib.contextmanager
def first_alone(provider: Provider) -> Iterator[None]:
    """Let the first call after a quiet time end before another starts.

    A program renews a sign-in that is about to end, with a token that works once. rolecrawl starts three calls at the
    same moment, and all three would send that token. The company can take the second use for a theft, and sign you out.
    """
    try:
        with _first:
            alone = time.monotonic() - _ended.get(provider.name, float("-inf")) > QUIET
            if alone:
                yield
        if not alone:
            yield
    finally:
        _ended[provider.name] = time.monotonic()


def sweep(folder: Path, kept: frozenset[str]) -> None:
    """Delete what a program left in its own folder, but for the names in `kept`: it can hold your evidence."""
    with contextlib.suppress(OSError):  # it runs after a call that may have failed, whose reason matters more
        for left in folder.iterdir():
            if left.name in kept:
                continue
            if left.is_dir() and not left.is_symlink():
                shutil.rmtree(left, ignore_errors=True)
            else:
                left.unlink(missing_ok=True)
