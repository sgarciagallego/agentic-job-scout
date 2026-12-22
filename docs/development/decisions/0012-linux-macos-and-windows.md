<!-- Diátaxis: explanation -->
# 0012. rolecrawl on Linux, macOS and Windows

## Status

Accepted, 2026-12-21

## Context

### The request and what is settled

rolecrawl has only ever run on Linux: Fedora on a desktop, and Debian in the container. The README says so ("rolecrawl runs on Linux. macOS and Windows are not supported yet"), CONTRIBUTING.md says so, and `pyproject.toml` has one operating system classifier, `Operating System :: POSIX :: Linux`. This note is the design for making it install and run on macOS and Windows as well. The owner has settled these points already:

- Linux and macOS are fully supported. Windows is **run-only**: it installs, runs and is tested in CI, but the contributor tooling (the bash hooks, pre-commit calling `python3`, the systemd memory cap) stays on Linux and macOS. The README's prerequisites and CONTRIBUTING.md say so.
- Standard library only. A dependency is Ask tier, and none is expected.
- A format, layout or convention follows established practice, with its sources.
- Breaking changes are gathered into one major release, 5.0.0. It already holds the branch `refactor/cli-follows-clig` (decision 0003, which is on that branch and not yet on `main`; messages to stderr), the rename of the Generate column to To draft (decision 0009), and the removal of the deprecated `claims` command (decision 0009).
- Every change goes through the [workflow](../workflow.md). This note is the design note for the Ask-tier parts.

Nobody working on the project has a Mac or a Windows machine to hand, so CI is the only proof available. Section 13 says what CI can and cannot prove.

### What the code does today

Every row was read on `main` at commit `56d8516` (2026-12-21). An audit on the same day listed most of these; the ones that have changed since are marked.

| Area | Where | What it does today | On macOS or Windows |
|---|---|---|---|
| Folders | `files.xdg`, `files.XDG_BASES`, `files.user_dir`, `common.DATA`, `STATE`, `CACHE`, `LOGS` | XDG variables when absolute, else `~/.config`, `~/.local/share`, `~/.local/state`, `~/.cache`, each with `rolecrawl/` | macOS gets the same paths. Windows gets `C:\Users\<you>\.config\rolecrawl` and so on, which no Windows tool uses |
| Folder modes | `files.make_dir` | `mkdir(mode=0o700)` | Windows ignores the mode ("you can only set the file's read-only flag", Python's `os.chmod`) |
| Schedule | `schedule.main`, `schedule.install` | Writes `rolecrawl.service`, `rolecrawl-failed.service`, `rolecrawl-watch.service` and a generated `rolecrawl.timer` (`timer_text`: `OnCalendar`, `Persistent=true`, `RandomizedDelaySec=10min`) to `USER_UNITS`, then `systemctl --user enable`. Without `systemctl` it prints a cron line (`cron_line`) | macOS prints a cron line; Windows prints a cron line it cannot use. Nothing exists for launchd or Task Scheduler |
| Where units go | `schedule.USER_UNITS` | `Path.home() / ".config" / "systemd" / "user"` | On Linux this ignores `XDG_CONFIG_HOME`, which systemd honours ("`$XDG_CONFIG_HOME/systemd/user` or `$HOME/.config/systemd/user`") in its own environment. Left as it is (section 2) |
| Python for the units | `schedule.python_for`, `schedule.generated` | `ROOT / ".venv" / "bin" / "python"` on the `api` backend, else `sys.executable` | A Windows virtual environment has `Scripts\python.exe`, not `bin/python` |
| Portable runs | `watch.Watcher.due`, `Watcher.daily_run`, `watch.main` | `rolecrawl watch --runs` starts the run at `run_times` itself, as a child process with output appended to `LOGS/pipeline.log`. A slot missed while it was not running "is caught up once, the same day only". The container's `CMD` is `["watch", "--runs"]` | Already portable: no systemd, no shell |
| The key file | `systemd/rolecrawl.service`, `systemd/rolecrawl-watch.service` | `EnvironmentFile=-%h/.config/rolecrawl/env`. **Still true:** no Python reads it. `llm.client` reads only `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` from the environment, and reference.md says "A command you type at a terminal sees only what your shell exports" | No systemd, so the key is never loaded |
| Logs | `common.setup_logging`, the units | Logging goes to stderr. The run's unit appends stdout and stderr to `LOGS/pipeline.log`; the watcher's goes to the journal. `watch.Watcher.daily_run` opens `pipeline.log` itself for the run it starts | Without systemd or a shell redirect, a run started by something else keeps no log |
| Crash reports | `cli.crash_report` | Writes `LOGS/crash-<date>-<time>.log` itself | Portable |
| Encoding | 131 calls in `src/rolecrawl/`: 77 `read_text`, 40 `write_text`, 5 `Path.open` and 9 `subprocess` calls with `text=True` pass no `encoding=` (counted with an AST walk; 2 pass one). Tests and scripts have 366 more | Linux and macOS use UTF-8 locales | On Windows with Python 3.12 to 3.14 these use the ANSI code page, so a note with "é" or "–" is written in one encoding and may be read in another |
| Newlines | Every `write_text` | Python's text mode writes `\n` as the platform's newline | On Windows, every note, settings file and JSON file would be written with CRLF |
| Line endings in git | `.editorconfig` | `end_of_line = lf`. There is no `.gitattributes` | Git for Windows defaults to `core.autocrlf=true`, so a checkout on Windows has CRLF files |
| `os.geteuid` | `render.to_pdf` | `if os.geteuid() == 0 or Path("/.dockerenv").exists() ...` | **Still there.** `os.geteuid` is "Unix, not WASI", so printing a PDF raises `AttributeError` on Windows |
| `rm -rf` | `discover.registry` | **Gone:** it now clones into `tempfile.TemporaryDirectory` | Portable |
| Browser | `render.BROWSERS`, `render.browser` | `shutil.which` on `chromium`, `chromium-browser`, `google-chrome`, `google-chrome-stable`, `chrome`, then `~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome` | None of these names is on `PATH` on macOS or Windows, and Playwright's cache is elsewhere there |
| File URL | `render.to_pdf` | `page.as_uri()` | Already portable |
| PDF pages and text | `check_docs.pdf` | `pdfinfo` for "Pages:", `pdftotext path -` for the text, both `text=True` without an encoding. `check_docs.check` compares pages with `cv_pages` and `letter_pages`, and runs `doc_bans` and `own_rules` on the text | poppler has no official Windows build |
| Desktop alerts | `notify.send`, `publish.notify` | `notify-send` when `shutil.which` finds it, in two places | Nothing on macOS or Windows; `notify_url` works everywhere |
| Claude Code | `llm._claude_code` | `subprocess.run(["claude", "-p", ...])` by bare name, `text=True`; `llm.ENV` adds nvm's newest `bin` | On Windows, `CreateProcess` appends only `.exe` ("If the file name does not contain an extension, .exe is appended"), so an npm install's `claude.cmd` is not found |
| Other programs | `discover.registry` (`git`), `check_docs.prose_check` (`node`), `init.check_tools` | Found by bare name | `git.exe` and `node.exe` are found; the install hints name `dnf` and `apt` only |
| Document names | `draft.draft`, `draft.set_aside`, `draft.edited`, `check_docs.check`, `verify_claims.check_folder` | `f"{name} - Cover letter ({company}).html"` and `f"{name} - {company}.html"`, built from `applicant_name` and the company with nothing removed; `glob` patterns built from `applicant_name` without `glob.escape` | A "/" in a company breaks drafting everywhere; ":", "?" or "*" break it on Windows; a "[" in a name breaks the glob everywhere |
| Role folder names | `roles.UNSAFE`, `roles.folder_name` | Removes `\/:*?"<>|#^[]`, closes double spaces, cuts to 120 characters, strips trailing dots and spaces | Control characters and reserved names (CON, NUL, COM1) are not handled |
| Renames | `common.save_state` (`tmp.replace(p)`), `roles.archive`, `roles.restore` (`folder.rename`), `draft.set_aside` (`shutil.move`) | No retry | A rename fails on Windows while another program has the file open (section 8) |
| A busy archive | `watch.Watcher.card` and `Watcher.look` | An exception from `roles.archive` is caught by `look`, which logs it and sends "rolecrawl cannot read the properties of ... Index.md" | The wrong message for a folder another program holds |
| The lock | `common._os_lock`, `common._lock_file`, `common.locked` | `fcntl.flock` on POSIX, `msvcrt.locking(fd, LK_NBLCK, 1)` on Windows. `tests/test_common.py` tests the Windows path with a fake `msvcrt` | Never run against the real `msvcrt` |
| Prompts | `ui.paint(prompt=True)`, `ui._prompt` | Wraps escape codes in `\001` and `\002` whenever styling is on, though `ui.py` imports `readline` in a `try` and sets it to `None` when it is missing | On Windows there is no `readline` ("availability:: Unix"), so the markers print as stray characters |
| Colour | `ui.styled`, `ui.paint` | ANSI codes when the stream is a terminal | The classic Windows console shows raw escape codes unless virtual-terminal processing is turned on |
| Symbols | `ui.symbol` | Falls back to words when the stream's encoding cannot show ✓ | Already handles a code page; other non-ASCII text (a company's name) can still raise `UnicodeEncodeError` on a redirected stream |
| Shown paths | `ui.short` | Replaces the home folder with `~`, using `os.sep` | Already portable |
| Launcher | `./rolecrawl`, `[project.scripts]`, `files.program`, `files.command` | A `#!/usr/bin/env python3` launcher in a clone; a `rolecrawl` entry point when installed; other commands started as `sys.executable -m rolecrawl` | The shebang means nothing on Windows; pipx makes `rolecrawl.exe` |
| Tests | `tests/__init__.py`, `tests/support.py` | Set `ROLECRAWL_CONFIG`, `ROLECRAWL_HOME` and `XDG_DATA_HOME`, `XDG_STATE_HOME`, `XDG_CACHE_HOME` to a temporary folder | Isolation holds on any system only while the XDG variables are honoured there |
| POSIX-only tests | `tests/test_files.py` (modes `0o700`), `tests/test_llm.py` and `tests/test_agent_setup.py` (run the bash hooks, `chmod`), `tests/test_check_change.py` (runs a step with bash), `tests/test_schedule.py` (systemd), `tests/test_render.py` (skips without `pdftotext`) | | Fail or need marking on Windows |
| CI | `.github/workflows/ci.yml` | Every job `runs-on: ubuntu-latest`; tests on 3.12 to 3.15 under `coverage`, installed from `requirements/test.txt` with hashes for Linux | Nothing runs on macOS or Windows |
| Watcher reads | `watch.Watcher.look`, `Watcher.card`, `Watcher.stub_cards` | Every `POLL` (2) seconds: `stat` each `Index.md`, and `read_text` it when older than `SETTLE` (3) seconds | A cloud placeholder is opened, which may download it |

### Practice elsewhere

Every source was fetched on 2026-12-21 and is in [Sources](../sources.md#linux-macos-and-windows). Words in quotation marks are the sources' own.

**Where files live.**

- The XDG Base Directory specification: "If `$XDG_CONFIG_HOME` is either not set or empty, a default equal to `$HOME`/.config should be used", and the same for `.local/share`, `.local/state` and `.cache`. State is for "actions history (logs, history, recently used files, …)". "If an implementation encounters a relative path in any of these variables it should consider the path invalid and ignore it."
- Apple's File System Programming Guide: Application Support "Contains all app-specific data and support files"; Caches "Contains cached data that can be regenerated as needed"; Logs "Contains log files for the console and specific system services"; Preferences: "You should never create files in this directory yourself." It says nothing about command-line tools.
- Microsoft's known folders: `FOLDERID_RoamingAppData` is `%APPDATA%`, "a common repository for application-specific data"; `FOLDERID_LocalAppData` is `%LOCALAPPDATA%`, "a data repository for local (nonroaming) applications". For packaged apps: "Use the local app data store for data that it does not make sense to roam and for large data sets", and "The temporary app data store works like a cache." No Microsoft page found addresses unpackaged command-line tools directly.
- platformdirs, the reference implementation in Python. macOS: `user_data_dir` and `user_config_dir` are `~/Library/Application Support/<app>`, the cache `~/Library/Caches`, logs `~/Library/Logs`, and "XDG environment variables (e.g. ``$XDG_DATA_HOME``) are supported and take precedence over macOS defaults" (added in 4.6.0: "Honor XDG environment variables on macOS"). Windows: data, config and state in `%LOCALAPPDATA%\<author>\<app>` (or `%APPDATA%` with `roaming=True`), the cache in `...\Cache`, logs in `...\Logs`. Its XDG support is a "mixin for Unix and macOS", so on Windows it ignores the XDG variables.
- Command-line tools on macOS split two ways:

| Tool | macOS default | Source |
|---|---|---|
| Ruff | `~/.config`, **moved from Library in 0.5.0** | "Follow the XDG specification to discover user-level configurations on macOS (same as on other Unix platforms)"; the pull request: "Many other tools do this ... I also polled Twitter and it won in a landslide" |
| jujutsu (jj) | `~/.config`, **moved from Library**: deprecated in 0.29.0, no longer read in 0.36.0 | "On macOS, config.toml files in `~/Library/Application Support/jj` are deprecated"; the pull request: "I do _not_ believe that it is correct in any way to place configuration in `~/Library/Application Support`, ever, and certainly not for CLI applications" |
| uv | `~/.config` | "`~/.config/uv/uv.toml` on macOS and Linux, or `%APPDATA%\uv\uv.toml` on Windows" |
| GitHub CLI | `~/.config` | "Config path precedence: GH_CONFIG_DIR, XDG_CONFIG_HOME, AppData (windows only), HOME" |
| Neovim, Helix, fish, Alacritty, Starship, git | `~/.config` | Helix: "Linux and Mac: `~/.config/helix/config.toml`"; Neovim's table splits only "Unix" and "Windows" |
| Go's `os.UserConfigDir` | Library | "On Darwin, it returns $HOME/Library/Application Support." |
| Rust's `dirs` | Library | "`config_dir` ... `Some($HOME/Library/Application Support)`"; its maintainer: "The `dirs` crates are intended to follow platform rules, not invent their own conventions" |
| lazygit, k9s, Nushell | Library | lazygit: "MacOS: `~/Library/Application\ Support/lazygit/config.yml`" |
| pip | Library only if that folder already exists, else `~/.config` | "`$HOME/Library/Application Support/pip/pip.conf`, if ... `$HOME/Library/Application Support/pip` exists" |

  Both recorded moves by command-line tools (Ruff, jj) went from Library to `~/.config`, and both read the old place with a warning for a while. None was found going the other way. The Library side is mostly tools that take their language's standard function unchanged.

**Scheduling and keeping a process alive.**

- systemd: `Persistent=true` means "the service unit is triggered immediately if it would have been triggered at least once during the time when the timer was inactive"; "the user service manager is generally started on first login only"; with lingering "a user manager is spawned for the user at boot and kept around after logouts". `Restart=on-failure` restarts on "a non-zero exit code".
- launchd (`launchd.plist(5)`): `StartCalendarInterval`: "Unlike cron which skips job invocations when the computer is asleep, launchd will start the job the next time the computer wakes up. If multiple intervals transpire before the computer is woken, those events will be coalesced into one event". `KeepAlive` "implicitly implies RunAtLoad"; `ThrottleInterval`: "by default, jobs will not be spawned more than once every 10 seconds"; `StandardOutPath`, `StandardErrorPath`, `EnvironmentVariables` ("Values other than strings will be ignored"), `WorkingDirectory`. Agents live in "~/Library/LaunchAgents Per-user agents provided by the user". Apple: a user agent "executes only while that user is logged in", and "Agents installed for the current user must be owned by that user. All daemons and agents must not be group writable or world writable." `launchctl`: `bootstrap` and `bootout` with `gui/<uid>`; `load` and `unload` are "LEGACY SUBCOMMANDS". On macOS 13 and later, background items are listed under "System Settings > General > Login Items", and the user is told when one is added (Apple's deployment guide; the notification's wording, "Background Items Added", is from MacRumors only).
- Task Scheduler: `schtasks /create` has `/sc onlogon` ("runs whenever a user (any user) logs on"), `/it` (only while that user is logged on), `/rp` for a stored password, and `/xml <xmlfile>` ("Creates a task specified in the XML file"). "By default, a task will be stopped 72 hours after it starts to run ... A value of PT0S will enable the task to run indefinitely." `RestartOnFailure`: "the Task Scheduler will attempt to restart the task if the task fails for any reason". Logon types: S4U has "no access to either the network or encrypted files"; `InteractiveToken`: "The task will be run only in an existing interactive session". `StartWhenAvailable` starts a missed task after "a delay. The default delay is 10 minutes", and "applies only to time-based tasks with an end boundary or time-based tasks that are set to repeat infinitely". Python: "a windowed version that avoids creating a console window. These are ``pyw``, ``pythonw``".
- Syncthing, a long-running cross-platform program, ships no installer for its service. Its autostart page describes, per system, how to start the one process at login: Task Scheduler or the Startup folder on Windows ("Set "Begin the task:" to "At log on"", "Uncheck "Stop task if it runs longer than:""), a LaunchAgent plist copied to `~/Library/LaunchAgents` on macOS, and a systemd user service on Linux.
- Tools that generate native units from one definition: Homebrew's `brew services` ("Manage background services with macOS' `launchctl`(1) daemon manager or Linux's `systemctl`(1) service manager"), `pm2 startup` (systemd, launchd and others, no Windows), and Go's kardianos/service ("Windows XP+, Linux/(systemd | Upstart | SysV), and OSX/Launchd").

**Printing a PDF.** Chrome: "To use Headless mode, pass the `--headless` command-line flag"; "Optionally, you can add the `--no-pdf-header-footer` flag". Install paths, from Playwright's registry and Google's chrome-launcher: macOS `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome` and `/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge`; Windows `Google\Chrome\Application\chrome.exe` and `Microsoft\Edge\Application\msedge.exe` under `%LOCALAPPDATA%`, `%PROGRAMFILES%` or `%PROGRAMFILES(X86)%`. Chromium's per-user Windows install goes to `%LOCALAPPDATA%\Chromium\Application`. chrome-launcher honours `CHROME_PATH`. **Microsoft documents neither `--print-to-pdf` nor `--no-pdf-header-footer` for Edge**: they are Chromium's, and Microsoft's own pages mention headless only for WebDriver. Playwright caches browsers in "`%USERPROFILE%\AppData\Local\ms-playwright` on Windows", "`~/Library/Caches/ms-playwright` on macOS", "`~/.cache/ms-playwright` on Linux", with executables at `chrome-win64\chrome.exe` and `chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing`.

**Counting pages and reading text without poppler.**

- ISO 32000-1: the page tree's `Count` is "The number of leaf nodes (page objects) that are descendants of this node"; from PDF 1.5 objects may sit in compressed object streams and cross-reference streams, which a scan of raw bytes cannot read.
- Skia, which prints for Chromium (`SkPDF::MakeDocument` in Chromium's `metafile_utils.cc`), writes `%PDF-1.4`, a classic `xref` table, no object streams, and a page tree of at most 8 children per node with `Count` on each. So only the root `/Pages` holds the total, and outlines carry a `Count` too.
- **A test on this machine** with Playwright's Chromium (Skia/PDF m153) printing 12 pages: `%PDF-1.4`, no `/ObjStm`, no cross-reference stream, a classic `xref` table, `Count` values 8, 4 and 12, and the root `/Pages` (found from the trailer's `/Root` and the catalogue's `/Pages`) holding 12, the same as `pdfinfo`.
- Text: Skia writes Type0 fonts with `Identity-H` and a `ToUnicode` CMap, Flate-compressed. ISO 32000-1 says text in such a font can only be turned back into characters through "an optional ToUnicode entry". A standard-library extractor would need `zlib`, a CMap parser and a content-stream parser: possible, but a second PDF reader to maintain.
- poppler: Homebrew has a bottled `poppler` formula. Its upstream offers source tarballs only and lists Windows "non official CI". Windows builds come from conda-forge, the `oschwartz10612/poppler-windows` releases ("This repository does not build Poppler"), Scoop's main bucket (which repackages those), Chocolatey (community) and MSYS2.
- Libraries, each a dependency: pypdf (BSD-3-Clause, pure Python), pdfminer.six (MIT), PyMuPDF (AGPL 3.0 or commercial).

**Desktop notifications.** `notify-send` "send[s] desktop notifications to the user via a notification daemon". AppleScript's `display notification` shows a banner, and "the script or Script Editor ... is added to the list of notifying apps"; Apple says nothing about `osascript` or a permission prompt. On Windows, "For a desktop app to display a toast, the app must have a shortcut on the Start screen. The shortcut must have an AppUserModelID", and the parameterless `CreateToastNotifier` "throws an exception ... if the caller doesn't have a valid AppUserModelID". BurntToast is a PowerShell module installed with `Install-Module`. No route was found that shows a toast from plain Windows PowerShell without borrowing another app's ID.

**Windows pitfalls.**

- Encoding: PEP 686 makes UTF-8 mode the default "from Python 3.15", and "this change mostly affects Windows users". Before that, "The default encoding is platform dependent", which "causes bugs because the locale encoding is not UTF-8 for most Windows users". `-X warn_default_encoding` or `PYTHONWARNDEFAULTENCODING` "emit an EncodingWarning when the default encoding is used". `subprocess` text mode uses "the defaults for io.TextIOWrapper".
- Ruff's `PLW1514` "Checks for uses of `open` and related calls without an explicit `encoding` argument when targeting Python versions before 3.15". It is a preview rule, its fix "is always unsafe", and it does not cover `subprocess`. **Tested here with Ruff 0.17.7:** it found 26 of the 131 calls in `src/rolecrawl/`. It flags `p.read_text()` on a parameter typed `Path` and `Path("y").read_text()`, but not `(ROOT / "z").read_text()`, nor any call whose receiver it cannot type. `python3 -X warn_default_encoding -W error::EncodingWarning` raised on both `Path.read_text()` and `subprocess.run(..., text=True)`.
- File names: reserved characters `< > : " / \ | ? *`, characters 1 to 31, the names "CON, PRN, AUX, NUL, COM1 ... COM9, COM¹, COM², COM³, LPT1 ... LPT9, LPT¹, LPT², and LPT³", also "followed immediately by an extension", and "Do not end a file or directory name with a space or a period". "The maximum length for a path is MAX_PATH, which is defined as 260 characters." Lifting it needs the `LongPathsEnabled` registry value and a manifest; `python.exe` is "marked as long-path aware", and the python.org installer offers "Disable path length limit".
- Renames: CPython issue 90161: "you get PermissionErrors like: '[WinError 5] Access is denied' for os.replace ... The only way I could get this to work was to add retries with delay." A Python core developer there: "Most Windows programs, including Python, do not share delete access on open files"; another: "I suspect anti-virus software." pip wraps it the same way: `replace = retry(stop_after_delay=1, wait=0.25)(os.replace)`.
- Console: escape sequences are interpreted "if the ENABLE_VIRTUAL_TERMINAL_PROCESSING flag is set on the screen buffer handle using the SetConsoleMode function"; read the mode with `GetConsoleMode` first. CPython's own REPL turns the flag on through `ctypes` (`Lib/_pyrepl/windows_console.py`). That Windows Terminal turns it on by itself comes only from a user's post, not from Microsoft.
- Output: "On Windows, UTF-8 is used for the console device. Non-character devices such as disk files and pipes use the system locale encoding". Text streams have `reconfigure(errors=...)`.
- Programs: "To search for an unqualified name on PATH, use shutil.which"; `shutil.which` uses `PATHEXT` on Windows. "On Windows, batch files (*.bat or *.cmd) may be launched by the operating system in a system shell regardless of the arguments passed to this library. This could result in arguments being parsed according to shell rules, but without any escaping added by Python." Claude Code's native Windows installer (`irm https://claude.ai/install.ps1 | iex`) installs `claude.exe`; an npm install makes a shim.
- Python on Windows: "The recommended command for launching Python is ``python``"; a Store alias can answer `python` instead ("opens the Store app when I type it in my terminal").

**Cloud-synced folders.**

- macOS: `stat.SF_DATALESS` (Python 3.13 and later; `0x40000000` in `sys/stat.h`), read from `os.stat().st_flags`. `chflags(2)`: "The file is a dataless placeholder. The system will attempt to materialize it when accessed according to the dataless file materialization policy of the accessing thread or process", and `getiopolicy_np(3)` gives "the system default policy (IOPOL_MATERIALIZE_DATALESS_FILES_OFF)". So whether reading one downloads it **could not be settled from the documents**. iCloud Drive's Optimise Mac Storage keeps "older documents ... in iCloud when space is needed"; the user can "choose Keep Downloaded".
- Windows: `FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS` (`0x00400000`): "not fully present locally ... Reading the file ... will cause at least some of the file/directory content to be fetched from a remote store"; `FILE_ATTRIBUTE_OFFLINE` (`0x00001000`). Python exposes `os.stat().st_file_attributes`, but its `stat` module has no constant for RECALL_ON_DATA_ACCESS. Cloud Files: placeholders "automatically hydrate into full files under normal use conditions", and for a file "not opened at the user's specific instruction, a toast notification is shown".

**Obsidian and line endings.** Obsidian's help says nothing. Its editor, CodeMirror 6: "By default, any of "\n", "\r\n" and "\r" is treated as a separator when splitting lines, and lines are joined with "\n"". Forum reports agree: a note viewed in Obsidian on Windows "is re-saved with new line endings", and a moderator answered "I don't consider this a bug". Git: "`text eol=lf` Git will always convert line endings to `LF` on checkout. You should use this for files that must keep LF endings, even on Windows"; Git for Windows' installer defaults to "Checkout Windows-style, commit Unix-style line endings".

**Environment files.** python-dotenv does "**Not override** existing environment variables (`override=False`)" by default.

**CI.** "Use of the standard GitHub-hosted runners is free and unlimited on public repositories." `macos-latest` is macOS 26 on arm64 (3 CPUs, 7 GB); `windows-latest` is Windows Server 2025 on x64; both images carry Python 3.11 to 3.15. On Windows, Python 3.13 moved `monotonic()` and `time()` from "a resolution of 15.6 milliseconds" to 1 microsecond, so timing flakiness shows on 3.12 only. FAT32 keeps "2-second resolution" for modification times, HFS+ 1 second, APFS and NTFS far finer. `NamedTemporaryFile` cannot be opened again by name on Windows unless *delete* is false or *delete_on_close* is false. `fcntl`, `pwd`, `signal.SIGALRM` and `os.geteuid` are Unix only.

## Decision

We will make rolecrawl install and run on Linux, macOS and Windows, in the steps in section 15, with these rules. It was checked against the settings, vault writes, applications, terminal output, dependencies and releases, personal data and documentation checklists. Where a choice is the owner's, the section says so, gives a recommendation, and lists it again under [Choices for the owner](#choices-for-the-owner).

### 1. What "supported" means

| | Linux | macOS | Windows |
|---|---|---|---|
| Install | Clone and `./rolecrawl`, or `pipx install rolecrawl` | The same | `pipx install rolecrawl`, which gives `rolecrawl.exe`. From a clone, `python rolecrawl <command>` |
| Every command: `init`, `run`, `add`, `draft`, `check`, `research`, `watch`, `schedule`, `collect`, `discover`, `tracker`, `restore`, `calibrate`, `migrate` | Yes | Yes | Yes |
| Daily runs | systemd user timer, as today; cron line where systemd is missing | The watcher starts them (`watch --runs`), started at login by a LaunchAgent | The watcher starts them, started at login by a Task Scheduler task |
| Board watcher kept running | systemd user service | LaunchAgent, restarted if it stops | Task Scheduler task at logon, restarted if it stops |
| Runs while you are logged out | With `loginctl enable-linger` | No: LaunchAgents run only while you are logged in | No: the task runs in your session |
| PDFs | Chromium or Chrome | Chrome, Chromium or Edge | Chrome, Edge or Chromium |
| Page count in `check` | Built in | Built in | Built in |
| Text checks on PDFs (`doc_bans`, logistics questions, right to work) | poppler (`pdftotext`), or the HTML when it is missing (owner's choice 4) | The same; `brew install poppler` | The same; poppler from conda-forge or Scoop is optional |
| Desktop alerts | `notify-send` | `osascript` | Not offered: use `notify_url` (owner's choice 5) |
| Alerts by `notify_url`, `heartbeat_url` | Yes | Yes | Yes |
| Prose check (`prose_check`) | Node.js | Node.js | Node.js |
| The container | Yes | The same Linux image under Docker Desktop: expected to work, not tried | The same, not tried |
| Developing rolecrawl: pre-commit, the bash hooks, `systemd-run` | Yes | Yes, without `systemd-run` | No |
| How it is tested | CI and daily use | CI only | CI only |

Run-only on Windows means: every command a user runs works and is tested in CI on Windows; the scheduling, the watcher and alerts by `notify_url` work; developing rolecrawl itself is not supported there.

### 2. Folders

**Decision.** Linux and macOS use the XDG layout they use today. Windows uses Microsoft's known folders:

| Kind | Linux and macOS | Windows | Variable that moves it, on every system |
|---|---|---|---|
| Settings, the key file, your own copies | `~/.config/rolecrawl/` | `%APPDATA%\rolecrawl\` | `ROLECRAWL_HOME`, then `XDG_CONFIG_HOME` |
| Data | `~/.local/share/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\data\` | `XDG_DATA_HOME` |
| State and logs | `~/.local/state/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\state\` | `XDG_STATE_HOME` |
| Cache | `~/.cache/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\cache\` | `XDG_CACHE_HOME` |

**Why macOS keeps the XDG layout.** The owner leaned this way, and the evidence supports it for a command-line tool: the two recorded moves by command-line tools (Ruff, jj) both went from Library to `~/.config`, uv, gh, git, Neovim and Helix use `~/.config` on macOS, and platformdirs itself now lets XDG variables win there. Apple's guide is written for apps and never mentions command-line tools. Against it: Go, Rust's `dirs`, platformdirs' own defaults, lazygit and k9s use Library. The decisive point for this project is that nothing moves: a Mac user who ran an earlier clone already has the XDG folders, and the same paths keep working. This is owner's choice 1, with this as the recommendation.

**Why Windows splits roaming and local.** Settings are small and personal, so they go where Windows keeps "a common repository for application-specific data" (`%APPDATA%`), as uv and gh do. Data, state and the cache can be large or tied to the machine, so they go in `%LOCALAPPDATA%`, which Microsoft describes as "local (nonroaming)". The three kinds get their own subfolders because `common.SAVED_IN` sends files of different kinds to different folders, and `files.make_dir` writes `CACHEDIR.TAG` only in the cache. This is owner's choice 2.

**How the system is told apart.** `sys.platform == "win32"`, in one place: a new `files.app_dir(kind)`, for `kind` one of `"config"`, `"data"`, `"state"` and `"cache"`, returns rolecrawl's own folder of that kind, the `rolecrawl` part included:

1. When the kind's XDG variable holds an absolute path, on any system: that path `/ "rolecrawl"`.
2. Else on Windows: `%APPDATA%\rolecrawl` for config, and `%LOCALAPPDATA%\rolecrawl\<kind>` for the others. When `APPDATA` or `LOCALAPPDATA` is unset, `Path.home() / "AppData" / "Roaming"` or `"Local"` stands in.
3. Else the XDG default `/ "rolecrawl"`, as today.

`files.user_dir` (after `ROLECRAWL_HOME`), `common.DATA`, `STATE` and `CACHE`, and `files.make_dir`'s test for the cache folder (today `xdg("XDG_CACHE_HOME", "~/.cache") / APP`) use it, and stop adding `/ files.APP` themselves. So `CACHEDIR.TAG` lands in the cache folder alone on every system, never in the data folder. `files.xdg` and `files.XDG_BASES` stay for what looks at the old XDG places by design: `relocate.renamed` (folders from before the rename, which only ever existed there) and `schedule.OLD_LOGS`.

**Why the XDG variables win on Windows too.** platformdirs ignores them there, but gh reads `XDG_CONFIG_HOME` before `AppData` on Windows, and `tests/__init__.py` isolates every test by setting them. If Windows ignored them, the tests on Windows would write into the runner's real profile. This keeps one override rule on every system.

**Existing users.** Nothing moves on Linux or macOS. Nobody has run rolecrawl on Windows, so nothing moves there either. `init` needs no step.

**Also decided.** `schedule.USER_UNITS` stays `~/.config/systemd/user`. systemd reads `XDG_CONFIG_HOME` from its own environment, which may differ from the shell's, so following the shell's value could write units where systemd never looks. `files.make_dir` keeps `mode=0o700`; on Windows the folders inherit the profile's permissions. `docs/development/standards.md`'s row "Where files live" becomes: "The XDG Base Directory specification on Linux and macOS; Microsoft's known folders (`%APPDATA%` for settings, `%LOCALAPPDATA%` for the rest) on Windows; the XDG variables win on every system", enforced by `common.py`, `files.py` and the tests that check each kind of file goes to its own folder, which gain a Windows case. `docs/reference.md` "Where your files live" gains the Windows column.

### 3. Scheduling and the watcher

**Linux keeps what it has.** The systemd timer, the watcher service and the cron fallback stay exactly as they are. `Persistent=true` catches up runs missed while the machine was off, lingering lets runs happen while logged out, and existing users' units keep working. There is no reason to change them.

**macOS and Windows: the watcher is the scheduler.** `rolecrawl watch --runs` already starts the daily run at `run_times`, and the container already relies on it. On macOS and Windows, `rolecrawl schedule` installs one thing: something that starts `watch --runs` at login and restarts it if it stops. This is the shape Syncthing documents. The alternative, a native timer plus a watcher on each system, would mean two generated files per system, two sets of missed-run rules to explain, and a timer whose runs and the watcher's both touch the state lock. Since a LaunchAgent and an interactive task both run only while you are logged in, a native timer would buy nothing the watcher cannot do. This is owner's choice 3.

| | Linux | macOS | Windows |
|---|---|---|---|
| What `schedule` writes | `~/.config/systemd/user/rolecrawl.timer` and three `.service` files, as today | `~/Library/LaunchAgents/rolecrawl.watch.plist`, written with `plistlib`, mode 0644 | A task named `rolecrawl\watch`, registered with `schtasks /create /xml <file> /tn rolecrawl\watch /f` from XML written to a temporary folder |
| What it runs | `python -m rolecrawl run` (timer) and `python -m rolecrawl watch`, with the Python `schedule.python_for` picks, as today | `ProgramArguments`: the Python `schedule.python_for` picks, then `-m rolecrawl watch --runs`; `EnvironmentVariables`: `PYTHONPATH` (the folder holding the package) and a `PATH` of absolute folders, `/opt/homebrew/bin`, `/usr/local/bin` and the home folder's `.local/bin` written out in full (launchd expands no `~`), before `/usr/bin:/bin:/usr/sbin:/sbin` | `pythonw.exe` in the same folder as the Python `schedule.python_for` picks, arguments `-m rolecrawl watch --runs`, `WorkingDirectory` the folder holding the package |
| Started | At login (`default.target`), and the timer at `run_times` | `RunAtLoad` and `KeepAlive`, so at login and whenever it stops | `LogonTrigger` for your own user, `InteractiveToken`, so no password is stored |
| Restarted | `Restart=on-failure`, `RestartSec=30` | `KeepAlive` true, `ThrottleInterval` 30 | `RestartOnFailure` every minute, `ExecutionTimeLimit` `PT0S` (the default would stop it after 72 hours), `MultipleInstancesPolicy` `IgnoreNew`, `DisallowStartIfOnBatteries` and `StopIfGoingOnBatteries` false |
| Turned on now | `systemctl --user enable --now` | `launchctl bootout gui/<uid>/rolecrawl.watch` (a failure ignored), then `launchctl bootstrap gui/<uid> <plist>` | `schtasks /run /tn rolecrawl\watch` |
| `schedule --off` | `systemctl --user disable --now` | `launchctl bootout`, then delete the plist | `schtasks /end`, then `schtasks /delete /tn rolecrawl\watch /f` |
| `schedule --show` | Next run from systemd, as today | When it runs, in words (`schedule.describe`), the next run worked out by Python from `run_days` and `run_times`, and whether the watcher is alive | The same as macOS |
| A missed run | Caught up at the next boot or login (`Persistent=true`) | The watcher catches up the last slot once, the same day only (`Watcher.due`). A Mac that slept through 07:00 runs on waking; one that slept until the next day skips it | The same as macOS |
| Logs | `pipeline.log` from the unit; the watcher's in the journal | `LOGS/watch.log` (the plist's `StandardOutPath` and `StandardErrorPath`) and `LOGS/pipeline.log` | `LOGS/watch.log` and `LOGS/pipeline.log`, written by Python (section 4) |
| To remove it by hand | `systemctl --user disable --now rolecrawl.timer rolecrawl-watch.service`, delete the files | `launchctl bootout gui/$(id -u)/rolecrawl.watch`, delete the plist | `schtasks /delete /tn rolecrawl\watch /f` |

Details for the builder:

- **The label** `rolecrawl.watch`, after the systemd unit's `rolecrawl-watch`. A reverse-domain label would name a domain the project does not own.
- **Is it installed, and is the watcher alive?** Installed: on macOS the plist exists and `launchctl print gui/<uid>/rolecrawl.watch` exits 0; on Windows `schtasks /query /tn rolecrawl\watch` exits 0. `schedule.is_on()` returns that per system, and `init.offer_schedule` and `--show` use it. Alive: `LOGS/watch.alive` changed in the last two minutes. `watch.main` writes it (`watch.beat`) at most every 30 seconds, and only after a look in which every card was read, so a card the watcher cannot read also shows the watcher as not answering. `--show` then says "The watcher is not answering: see <LOGS>/watch.log", which names both causes. `schtasks` and `launchctl` answer in words that change with the system's language, so only their exit codes are read, and any output with `errors="replace"`.
- **Next run** is worked out by a new `schedule.next_slot(cfg, now)` from `run_days` and `run_times`, shared by `--show` on macOS and Windows and by `Watcher.due`, so the two cannot disagree.
- **A cron line from before.** On macOS, `schedule` reads `crontab -l` and, if a line runs `rolecrawl`, warns that both would run and says how to remove it. It never edits the crontab.
- **Code layout.** `schedule.py` keeps the systemd code and gains `launchd_install`, `launchd_off`, `task_install` and `task_off`, picked by `sys.platform` in `schedule.main`. `schedule.python_for` looks for `.venv/Scripts/python.exe` on Windows and `.venv/bin/python` elsewhere.
- **`init`'s offer.** `init.offer_schedule`, which today tests `shutil.which("systemctl")` and `schedule.is_on()`, asks the same question on every system and calls `schedule.install_for_system(cfg)`, which picks systemd, launchd or Task Scheduler. `init.carry_on_old_schedule` only retires systemd units from before the rename, and stays Linux only.
- **`pythonw.exe` has no console.** Under it `sys.stdout` and `sys.stderr` are `None`. At the start of `cli.main`, each that is `None` is replaced with a text stream on `os.devnull` (UTF-8), so `print`, `ui` and `logging` never meet `None`; the watcher's lines reach `watch.log` through its file handler (section 4).

### 4. The API key file and the log file

**The key file.** `files.load_env()` reads `user_dir() / "env"` once, at the start of `cli.main`, before any command. The format is systemd's `EnvironmentFile` subset that existing files use: one `NAME=value` per line, blank lines and lines starting with `#` ignored, one pair of matching single or double quotes around a value removed. Only `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` and `CLAUDE_CODE_OAUTH_TOKEN` are taken; any other name is ignored and named once in a warning, so the file cannot quietly change `PATH` or a proxy. A variable already in the environment wins, as python-dotenv does by default, so a key you export, or the one systemd loaded, is never replaced. The systemd units keep their `EnvironmentFile=` line, which `schedule.render_unit` now writes from `files.user_dir() / "env"` instead of the fixed `%h/.config/rolecrawl/env`, so the unit and the command read the same file even when `ROLECRAWL_HOME` or `XDG_CONFIG_HOME` moves it. `init.check_tools`' hint for a missing key names the file from `files.user_dir()`, not `~/.config/rolecrawl/env`.

**Its permissions.** On Linux and macOS, when the file or the `secrets_file` (read by `render.secrets`) can be read by the group or others (`st_mode & 0o077`), the command warns once: "<file> can be read by other users: run chmod 600 <file>". On Windows the mode means nothing ("you can only set the file's read-only flag"), so nothing is checked. The docs tell a Windows user: keep the file in your own `%APPDATA%\rolecrawl\` folder, never in a shared or synced folder; by default only your account and administrators can open files in your profile. That last clause is Windows' default access for a user profile and **was not verified against a Microsoft page in this session**: the builder checks it and cites it, or drops the clause.

**`secrets_file`** stays as it is: a separate TOML file of values for PDFs, anywhere the user chooses. It gains the same permission warning, and nothing else.

**The log file.** `common.setup_logging(log=None)` gains an optional file. `run` passes `LOGS / "pipeline.log"` and `watch` passes `LOGS / "watch.log"`. A `logging.FileHandler` (UTF-8, appending) is added unless stderr already goes to that same file, which `os.path.samestat(os.fstat(sys.stderr.fileno()), os.stat(log))` tells when the log exists and stderr has a file descriptor (it has none on `os.devnull`'s replacement under `pythonw`, which counts as not the same). So a systemd unit or cron line that appends to `pipeline.log`, a launchd agent writing to `watch.log`, and a run the watcher starts with its output in `pipeline.log` (`Watcher.daily_run`) never get every line twice, and a Windows task, which has no redirection, still gets a log. In a terminal the file is written too, so `pipeline.log` holds every run however it started. The journal keeps the Linux watcher's lines as today, and `watch.log` holds them as well.

**Threat model.** `docs/development/threat-model.md`'s row for the key gains: every command now loads the key file, so the key reaches every command and, through `llm.ENV`, every `claude -p`, as it already did for the systemd services.

### 5. Encoding and line endings

**Every text read and write names UTF-8.** `read_text(encoding="utf-8")`, `open(..., encoding="utf-8")`, and for `subprocess` `encoding="utf-8", errors="replace"` on programs that speak UTF-8 (`claude`, `git`, `node`, `pdftotext` with `-enc UTF-8`), with `errors="replace"` everywhere, so an unexpected byte never stops a run. This covers `src/`, `scripts/` and `tests/`: a test that writes a fixture in the ANSI code page and the code reading it as UTF-8 would fail on Windows only.

**Two checks enforce it, because one is not enough.**

1. Ruff's `PLW1514`, turned on with `lint.preview = true` and `lint.explicit-preview-rules = true` in `pyproject.toml`, and `"PLW1514"` added to `select`. With `explicit-preview-rules`, no other preview rule comes on: tried here over the whole repository, the only new findings were 36, all `PLW1514`: 26 in `src/rolecrawl/` and 10 in `scripts/` and `tests/`.
2. `PYTHONWARNDEFAULTENCODING=1` and `PYTHONWARNINGS=error::EncodingWarning` on the Windows and macOS test jobs (section 11), which catch at run time what Ruff cannot type and every `subprocess` call. On Python 3.15, UTF-8 is the default and the warning cannot fire, so the 3.12 jobs carry the weight.

**Notes and files are written with LF on every system.** A new `files.write_text(path, text)` writes UTF-8 with `newline="\n"`. Every write in `src/rolecrawl/` goes through it, and a test in `tests/test_files.py` fails on any `.write_text(` in `src/rolecrawl/` outside `files.py`. Reading needs nothing: Python's text mode reads `\r\n` as `\n` on every system. Obsidian's editor joins lines with `\n` and re-saves a CRLF note with LF, so writing LF means a note synced between a Windows and a Linux machine never changes only in its line endings, which would be one more sync revision.

**`.gitattributes`:**

```gitattributes
* text=auto eol=lf
*.png binary
*.jpg binary
*.pdf binary
*.woff2 binary
```

GitHub: `text eol=lf` makes "Git ... always convert line endings to `LF` on checkout ... even on Windows", and the file "overrides the `core.autocrlf` setting for all repository contributors". So the Windows CI checkout matches Linux, and a test that compares a generated file (`config.example.toml`) with the checked-in one does not fail on line endings. `.editorconfig` already says `lf`.

### 6. External programs

Each program is found with `shutil.which`, which uses `PATHEXT` on Windows, and started by the full path it returns, never by bare name.

| Program | Linux | macOS | Windows | Missing |
|---|---|---|---|---|
| `claude` | `shutil.which("claude", path=llm.ENV["PATH"])`, so nvm's folder that `llm.ENV` adds is searched, as the bare name is today | The same; the home folder's `.local/bin` is in the scheduled `PATH` (section 3) | `shutil.which("claude", path=llm.ENV["PATH"])`. If it resolves to a `.cmd` or `.bat` (an npm install), stop: Windows runs those through `cmd.exe`, which parses arguments "according to shell rules, but without any escaping added by Python", and the `--json-schema` argument holds quotes and braces | "Claude Code (the `claude` command) is missing where rolecrawl runs", as now. On Windows with only `claude.cmd`: "Install Claude Code with its Windows installer, which gives claude.exe: irm https://claude.ai/install.ps1 \| iex" |
| Browser | `CHROME_PATH` if set, then `render.BROWSERS` by name, then `~/.cache/ms-playwright` (or `XDG_CACHE_HOME`'s) `chromium-*/chrome-linux*/chrome` | `CHROME_PATH`, the names on `PATH`, then `/Applications/Google Chrome.app/...`, `/Applications/Chromium.app/Contents/MacOS/Chromium`, `/Applications/Microsoft Edge.app/...`, then `~/Library/Caches/ms-playwright/chromium-*/chrome-mac*/...` | `CHROME_PATH`, then `Google\Chrome\Application\chrome.exe`, `Chromium\Application\chrome.exe`, `Microsoft\Edge\Application\msedge.exe` under `LOCALAPPDATA`, `PROGRAMFILES`, `PROGRAMFILES(X86)`, then `%LOCALAPPDATA%\ms-playwright\chromium-*\chrome-win*\chrome.exe` | "no Chrome, Chromium or Edge found to make PDFs", with the system's install hint. `PLAYWRIGHT_BROWSERS_PATH` is honoured when set |
| Page count | Built in (below) | Built in | Built in | Never missing |
| Text of a PDF | `pdftotext -enc UTF-8` when found | The same (`brew install poppler`) | The same (conda-forge or Scoop) | Owner's choice 4 |
| `notify-send` | `which` | Not used | Not used | Nothing, as today |
| `osascript` | | Always present | | |
| `node` | `shutil.which("node", path=llm.ENV["PATH"])`, which holds nvm's newest (`llm.newest_node`) | The same | `which("node")` only: nvm for Windows keeps a different layout | "needs Node.js", with the system's hint |
| `git` | `which` | `which` (Xcode's command-line tools) | `which` (Git for Windows) | As today, with the system's hint |
| `systemctl`, `launchctl`, `schtasks` | `which("systemctl")` | Always present | Always present | Linux without systemd: the cron line, as today |

`CHROME_PATH` is chrome-launcher's variable, so a user who set it for another tool is already served; it is a new environment variable for reference.md's table, not a setting. Install hints become one table, `init.HINTS`, keyed by system: `dnf`/`apt` on Linux, `brew` on macOS, `winget` or the vendor's page on Windows. Every message that names one reads from it, so `check_docs.pdf`, `check_docs.prose_check` and `discover.registry` stop naming `dnf` on a Mac. Edge prints through Chromium's flags, which Microsoft does not document: the docs say so, and Chrome comes first in the search on every system.

**Pages, built in.** `check_docs.page_count(path)` reads the PDF's bytes, finds the last `startxref`, reads the classic `xref` table and `trailer`, follows `/Root` to the catalogue and its `/Pages` to the root page-tree node, and returns its `/Count`. It returns `None` for a PDF with object streams or a cross-reference stream (`/ObjStm`, `/Type /XRef`), which Chromium's Skia output does not use today. On `None`, it uses `pdfinfo` when found, and otherwise reports "cannot count the pages of <file>" as a failure, never a wrong number. A test prints nothing: it reads a small PDF made by Chromium and committed to `tests/`, and one with object streams, made by hand. A second test, skipped without Chromium and `pdfinfo`, prints a page and compares the two counts.

### 7. File names and paths

**One rule for every name built from outside text,** in `files.safe_name(text, limit=120)`:

1. Remove characters 0 to 31, `< > : " / \ | ? *`, and Obsidian's `# ^ [ ]` (today's `roles.UNSAFE`).
2. Close up runs of spaces, then cut to `limit` characters, then strip trailing dots and spaces (a cut can leave one).
3. If what is left before the first dot is a reserved name (`CON`, `PRN`, `AUX`, `NUL`, `COM0` to `COM9`, `LPT0` to `LPT9`, and the `¹ ² ³` forms), in any case, append `_`.
4. If nothing is left, use a fixed fallback the caller gives (`"Untitled"`).

The same rule on every system, so a vault that syncs to Windows never holds a name Windows cannot open. `roles.folder_name` calls it. `draft.draft` uses it for `applicant_name` and the company in both document names, and `draft.set_aside`, `draft.edited`, `check_docs.check` and `verify_claims.check_folder` build their patterns from the same safe name, through `glob.escape`. A company of `Acme: Labs` now gives `... - Acme Labs.html` on every system. Existing documents are still found: `check_docs.check`, `draft.set_aside` and `draft.edited` match `"<name> - *"`, not the company, and when `safe_name(applicant_name)` differs from `applicant_name` they look for both forms.

**Path length on Windows.** Before writing a role's folder or a document, `files.too_long(path)` checks, on Windows only, whether the whole path reaches 260 characters while `LongPathsEnabled` is off (read from the registry with `winreg`, standard library). If so the command stops: "<path> is <n> characters long, over Windows' limit of 260. Move the vault to a shorter path, or turn on long paths: in the Python installer, choose Disable path length limit." No name is shortened silently.

**Absolute paths and URLs.** `Path.is_absolute()` for every absolute-path test, as `files.xdg` already does; `Path.as_uri()` for every `file:` URL, as `render.to_pdf` and `init.SCHEMA` already do. One string test for a leading `/` remains: `settings.upgrade`'s `mcv.startswith(("/", "~"))` for an old `master_cv`, which becomes `Path(mcv).expanduser().is_absolute()`; the other matches are URL paths in `collect.py`. `tracker_folder` and `roles_folder` are vault paths, which Obsidian writes with `/` on every system: `settings.resolve` and `settings.upgrade` turn any `\` in them into `/` before stripping `/`, so a Windows user's `Jobs\Tracker` gives the board's filter `Jobs/Tracker/Roles`. `career_dir` (`init.build_config`, `settings.upgrade`) is a file-system path, so it is left alone: stripping `\` would turn `C:\` into `C:`, which Windows reads as relative.

### 8. Renames, replaces and the lock on Windows

**Retries.** `files.replace(src, dst)` retries `os.replace` on `PermissionError` every 0.25 seconds for up to 2 seconds, as pip does for the same reason, then raises. `common.save_state`, `roles.archive`, `roles.restore` and `draft.set_aside` use it (for a folder, `os.replace` on a directory does what `Path.rename` does; `set_aside` moves within one role's folder, so a rename is enough). A PDF open in a viewer while it is set aside is the likeliest case on Windows. On Linux and macOS the first try succeeds and nothing changes.

**When a folder stays busy.** `roles.archive` raises a new `roles.BusyError` naming the folder. `watch.Watcher.card` catches it, leaves the card in Not applying, logs once per folder "cannot archive <name> yet: a file in it is open in another program; trying again", and tries again at each look. It never sends the "cannot read the properties" alert, which is for a note it cannot read. `rolecrawl restore` stops with "<name> could not be moved back: a file in it is open in another program. Close it and run restore again." Nothing is half moved: `os.replace` of a folder either happens or does not.

**The lock on a real Windows.** A new test, `StateLock.test_a_second_process_waits_and_gives_up_while_the_lock_is_held`, holds `common.locked()` and starts `sys.executable -c` in a child that tries `locked()` with `LOCK_WAIT` patched to one second, and checks the child exits with `StateBusyError`. A second test checks the child gets the lock once the parent lets go. They run on all three systems in CI, so the `msvcrt` path meets the real module on the Windows runner. The faked-module test stays, since it runs everywhere.

### 9. Cloud placeholders

**Decision: the watcher skips a placeholder and says so.** Polling every two seconds is exactly the "not opened at the user's specific instruction" reading that OneDrive warns about, and whether macOS downloads a dataless file on reading depends on a policy the documents leave open. Before any read of a note on the watcher's path, `files.placeholder(stat)` is called: in `roles.stubs` (which reads every `Roles/*.md` on each look), `Watcher.recover` (which reads every `Index.md` at start), `Watcher.card` and `Watcher.stub_cards`. It is true when `st_flags & 0x40000000` (macOS, `SF_DATALESS`) or `st_file_attributes & (0x00400000 | 0x00001000)` (Windows, RECALL_ON_DATA_ACCESS or OFFLINE). A skipped note does not make the look unclean, so `watch.beat` still writes. It is logged once, and `Status.md` gains one line through `publish.write_watcher_status`: "<n> notes are only in the cloud, so the watcher skips them. Keep the vault downloaded: Keep Downloaded in Finder, or Always keep on this device in OneDrive." The docs' vault page says the same before anything goes wrong. A run reads every note (`publish.known_roles`), which downloads them; that is a person's explicit action and stays.

That `os.stat` does not itself download a placeholder is assumed here and **could not be verified**; it is in section 13's list.

### 10. Terminal

- **Colour on Windows.** On the first styled write, `ui` turns on `ENABLE_VIRTUAL_TERMINAL_PROCESSING` for stdout and stderr through `ctypes` (`GetStdHandle`, `GetConsoleMode`, `SetConsoleMode`), the way CPython's own REPL does. If that fails, styling is off for that stream. Only `ui.py` does it, under `sys.platform == "win32"`.
- **Prompt markers.** `ui.paint(prompt=True)` adds `\001` and `\002` only when `readline` was imported. On macOS Python may use libedit; whether libedit honours the markers was not checked, and is in section 13.
- **Non-ASCII output.** At the start of `cli.main`, after any `None` stream is replaced (section 3, `pythonw.exe`), `sys.stdout` and `sys.stderr` are reconfigured with `errors="replace"` when their encoding is not UTF-8, so a company's name with "é" printed to a redirected stream on Windows shows a `?` instead of stopping the command. `ui.symbol` keeps its word fallback.
- **The held clig.dev branch.** `refactor/cli-follows-clig` rewrites `ui.py` (192 lines changed), `cli.py` and nine other modules, and is 42 commits behind `main`. These terminal fixes are small and in the functions it changes (`paint`, `_prompt`, `cli.main`). **They land on `main` first,** as an ordinary fix (F); the branch is rebased onto `main` once, at the start of 5.0.0 (section 16). If 5.0.0 comes before H (owner's choice 8, recommended), the conflict is those functions; if after P, the branch must also be rebased over the new code in `schedule.py`, `init.py` and `cli.py` from H, K, L and M.

### 11. Tests and CI

**The matrix.**

| Job | Systems | Pythons | How |
|---|---|---|---|
| Lint and types | ubuntu-latest | 3.15 | As today |
| Tests | ubuntu-latest | 3.12, 3.13, 3.14, 3.15 | As today, under `coverage` with the floor |
| Tests on other systems (new) | macos-latest, windows-latest | 3.12 and 3.15 | `python -m unittest`, nothing installed, with `PYTHONWARNDEFAULTENCODING=1` and `PYTHONWARNINGS=error::EncodingWarning` |
| Install the wheel | ubuntu-latest | 3.12 | As today. A Windows run of it is pull request I2, below |
| Hashed requirements, commit messages | ubuntu-latest | | As today |

Four new test jobs, in a job of their own placed after the existing `test` job, with `os` and `python` in its matrix. `tests/test_packaging.py` reads the first `python: [...]` in `ci.yml`, which stays the Linux job's. The oldest and newest Python on each system: 3.12 is where encoding faults show on Windows and where the 15.6-millisecond clock still applies; 3.15 is the newest. The middle versions behave like their neighbours on these points and are already tested on Linux. The new jobs install nothing, so `requirements/test.txt` and `scripts/lock_requirements.py`, which lock Linux wheels only, do not change; coverage stays a Linux measure. **A Windows wheel job is its own pull request (I2).** `requirements/build.txt` is locked for "Python 3.12 on Linux amd64", `build` needs `colorama` on Windows (`os_name == "nt"`), `scripts/lock_requirements.py --check` tests manylinux tags only, and the job's script is a bash heredoc where Windows runs PowerShell. I2 adds Windows tags to `lock_requirements.py`, regenerates `build.txt`, and gives the step `shell: bash`. **The classifier check** for operating systems comes with P, which adds the classifiers: `tests/test_packaging.py` then checks there is one `Operating System` classifier for each system in any `runs-on` of `ci.yml`.

**Tests that become system-neutral:** paths written with `/` compared as strings (build them with `Path`), `~/` expectations (`ui.short` uses `os.sep`), anything that runs `systemctl` (split by system, with `subprocess.run` mocked), `render.browser` (each system's search, with `sys.platform` and the folders patched), and `files.app_dir` (each system's branch, with `sys.platform` and the variables patched, so the Windows branch is tested on Linux too).

**Tests that are legitimately POSIX-only,** marked with one decorator in `tests/support.py`, `posix_only = unittest.skipIf(sys.platform == "win32", "Linux and macOS only (decision 0012): <why>")`, the reason saying what is POSIX about it:

- folder modes `0o700` (`tests/test_files.py`): "Windows has no file modes"
- the bash hooks and the agents' setup (`tests/test_llm.py`'s hook test, `tests/test_agent_setup.py`, the bash step in `tests/test_check_change.py`): "contributor tooling"
- the key file's permission warning: "Windows has no file modes"

A Windows-only test is marked the other way and runs on the Windows jobs: the real `ctypes` console call, `winreg`'s long-path read, and the task XML registered with `schtasks /create` and deleted again (on the runner only, never on a person's machine: it is skipped unless `CI` is set). A macOS-only test checks `plutil -lint` accepts the plist.

**What runs the Windows-only code paths for real:** the two-process lock test, `files.replace` against a file held open by another `open()` in a child process, `files.safe_name`'s output created as a real file for each reserved name, `files.app_dir` with the real `APPDATA`, `render.browser` finding a Chrome on the Windows runner if its image has one, and `check_docs.page_count` on the committed PDF.

**Flakiness to expect on the first runs:** any test that compares modification times in the same second, or sleeps less than 16 milliseconds, on Windows 3.12; `NamedTemporaryFile` opened twice (`delete_on_close=False`, 3.12 and later); a file left open when a temporary folder is removed (`PermissionError` on Windows); `signal.SIGALRM` or `fcntl` in a test. The CI pull request fixes each as found and adds nothing to an ignore list: "A check is turned on only once the project passes it".

### 12. Contributor tooling

These stay Linux and macOS only: `.pre-commit-config.yaml` (its hooks call `python3`), `.claude/hooks/check-before-stop.sh` and `.claude/hooks/*.py` as run through `bash`, `scripts/sandboxed.sh`, and AGENTS.md's capped test command (`systemd-run`, Linux only; on macOS run `python3 -m unittest` without it). Nothing in them changes.

**README, Prerequisites,** replacing "rolecrawl runs on Linux. macOS and Windows are not supported yet.":

> rolecrawl runs on Linux, macOS and Windows. Linux is where it is used every day. macOS and Windows are tested by the project's automatic checks on every change, but nobody working on rolecrawl uses them day to day yet, so please [report](https://github.com/sgarciagallego/rolecrawl/issues) anything that fails. On Windows, install it with `pipx install rolecrawl`. Developing rolecrawl itself needs Linux or macOS (see CONTRIBUTING.md, linked from the README).

The table below it gains a macOS column (`brew install python git chromium poppler`) and a Windows column (`winget install Python.Python.3.13 Git.Git Google.Chrome`), and its last row says "Run every day and act on the board: systemd on Linux, a login item on macOS, Task Scheduler on Windows; `./rolecrawl schedule` sets it up". The builder checks each package name against its source before writing it.

**CONTRIBUTING.md, Before you start,** replacing "Linux, which is the only platform rolecrawl supports today":

> - Linux or macOS. rolecrawl runs on Windows too, but its commit hooks and the agents' hooks are bash scripts that call `python3`, and the capped test command uses systemd, so developing it is supported on Linux and macOS only. On Windows, WSL gives you a Linux system; it should work, but nobody has tried it.

### 13. What only a person on the system can prove

| Part | CI proves | Needs a person |
|---|---|---|
| Folders per system | Yes: `files.app_dir` on each runner | |
| Encoding, newlines, `.gitattributes` | Yes: warnings as errors on Windows 3.12, LF in written files | |
| File names, reserved names, long paths | Yes for names. Long paths: only with the runner's own registry setting | A user with long paths off and a deep vault |
| Lock, replace retries | Yes: two real processes on each runner | Obsidian, OneDrive or antivirus actually holding a file |
| Finding Chrome or Edge | Partly, if the runner images carry them (their lists were not checked in this session); otherwise mocked | A browser installed per user, in `%LOCALAPPDATA%` |
| Printing a PDF with Chrome on macOS and Windows | Yes where the runner has a browser: K adds a test that prints one page and counts it, skipped when `render.browser` finds none | Edge printing a CV that matches the Linux PDF |
| Page count | Yes, on a committed Chromium PDF | |
| Claude Code by `claude.exe` | Only that the path is found (mocked) | A real draft on Windows |
| launchd agent | That the plist is valid (`plutil -lint`) | That it starts at login, restarts, and that the watcher's run fires after the Mac wakes; the Login Items notice |
| Task Scheduler task | That `schtasks` accepts the XML and deletes it | That it starts at logon, keeps running past 72 hours, restarts after a crash, shows no window |
| Desktop alert on macOS | That `osascript` is called with the right arguments (mocked) | That the banner appears, and under which app's name |
| Colour on the Windows console | That `SetConsoleMode` is called | That colour shows in the classic console and Windows Terminal |
| Prompt markers with libedit | No | Line editing at `init`'s prompts on a Mac |
| Cloud placeholders | That a stat with the flag set is skipped (mocked) | That `os.stat` leaves an iCloud or OneDrive placeholder in the cloud, and the flags seen on a real one |

**How the docs say it.** The README's sentence in section 12, and in `docs/operations.md` a short section "Tested on" with this table cut to two columns, "Tested in CI" and "Not yet tried on a real Mac or Windows machine", so a user knows what to report. When someone confirms a row, it moves.

### 14. Breaking or not

[Releases and CI](../releases-and-ci.md#versions): "A major version means you have to do something". Measured against that:

| Change | Breaking? | Why | Ships |
|---|---|---|---|
| Folders on Windows | No | Nobody has data there; Linux and macOS unchanged | Minor |
| Key file read by every command | No | Additive; the environment still wins | Minor |
| Log files written by Python | No | Same file, same lines, no duplicates | Minor |
| UTF-8 and LF everywhere | No on Linux and macOS | They already were | Minor (refactor) |
| Safe document names | No | Only names that failed, or that Windows cannot hold, change; existing documents are still found | Patch |
| `roles.BusyError` and retries | No | | Patch |
| `schedule` on macOS and Windows | No | It printed a cron line on a system that was not supported | Minor |
| Desktop alerts on macOS | No | | Minor |
| Placeholder skipping | No | | Minor |
| Terminal fixes | No | | Patch |
| Classifiers, README, CONTRIBUTING | No | | With the last pull request |

**Nothing in this workstream has to wait for 5.0.0.** All of it can ship in minor and patch releases, in the order of section 15. Only owner's choice 1 taken the other way (Library on macOS) would be breaking, and it would then need an `init` step in 5.0.0.

### 15. The pull requests

Each merges on its own and leaves `main` working. Tiers are from `scripts/check_change.py` as it is today; a change may be treated as a higher tier, never lower. Every Ask change links this note once accepted. Only J touches `llm.py`, so only J needs a golden run; C leaves `llm.py` to J for that reason.

**Safe on Linux today, before any new runner:**

| | Title | Tier | Why that tier | Acceptance criteria |
|---|---|---|---|---|
| A | `fix(render): print PDFs on a system without os.geteuid` | Show | A fix in one module | - [ ] `render.to_pdf` tests `hasattr(os, "geteuid")` before calling it<br>- [ ] A test removes `os.geteuid` and prints through a mocked browser |
| B | `chore: keep LF line endings in every checkout` | Ship | `chore`, no Python | - [ ] `.gitattributes` as in section 5<br>- [ ] `git add --renormalize .` changes nothing |
| C | `refactor: read and write every text file as UTF-8 with LF line endings` | Ask | Changes `[tool.ruff]` in `pyproject.toml` | - [ ] `PLW1514` on, as in section 5, with no other preview rule<br>- [ ] Every call in `src/` (except `llm.py`), `scripts/` and `tests/` names `encoding="utf-8"`<br>- [ ] `files.write_text` writes LF, and a test forbids `.write_text(` elsewhere in `src/rolecrawl/`<br>- [ ] `python3 -X warn_default_encoding -W error::EncodingWarning -m unittest` passes on Linux, apart from `llm.py`'s call, listed in the body for J |
| D | `fix(draft): make every file name built from outside text safe on every system` | Show | A fix across modules | - [ ] `files.safe_name` as in section 7, tested for each rule and each reserved name<br>- [ ] `roles.folder_name` and both document names use it<br>- [ ] Every glob built from a name uses `glob.escape`<br>- [ ] A company with `/` and one with `[` both draft (mocked Claude) and pass `check`<br>- [ ] A test creates a real file from `safe_name`'s output for each reserved name and character, which runs on Windows from I onwards<br>- [ ] `settings.upgrade`'s `master_cv` test and the `\` handling in section 7 |
| E | `feat(cli): read the API key file and keep log files without systemd` | Ask | A `feat` across modules | - [ ] `files.load_env` reads the format in section 4; three names only; the environment wins; others named once<br>- [ ] Permission warning on Linux and macOS for the key file and `secrets_file`<br>- [ ] `run` and `watch` write `pipeline.log` and `watch.log`, never twice when stderr is that file<br>- [ ] `cli.main` replaces a `None` stdout or stderr with `os.devnull`, tested with both set to `None`<br>- [ ] `schedule.render_unit` writes `EnvironmentFile=` from `files.user_dir()`<br>- [ ] reference.md's `env` row and the paragraph on loading it by hand are rewritten; the threat model's row too<br>- [ ] Personal data checklist gone through |
| F | `fix(ui): show colour, prompts and names correctly on the Windows console` | Show | A fix in `ui.py` and `cli.py` | - [ ] Markers only with `readline`<br>- [ ] VT mode through `ctypes` on Windows, tested with a fake `kernel32`<br>- [ ] `errors="replace"` on a non-UTF-8 stream, tested with a `cp1252` stream |
| G | `fix(roles): wait for a file another program holds before moving a role` | Show | A fix across modules | - [ ] `files.replace` retries as in section 8, tested with a fake that fails twice<br>- [ ] `common.save_state`, `roles.archive`, `roles.restore` and `draft.set_aside` use it; `BusyError` is handled as section 8 says, with no "cannot read the properties" alert<br>- [ ] The two-process lock tests in section 8, passing on Linux<br>- [ ] A test that holds a file open in a child process and replaces it, marked Windows only, so it runs from I onwards<br>- [ ] Vault writes checklist gone through |
| H | `feat(files): keep rolecrawl's files in Windows' standard folders` | Ask | Changes `docs/development/standards.md` | - [ ] `files.app_dir` as in section 2, each system's branch tested on Linux, including that `CACHEDIR.TAG` is written only in the cache folder<br>- [ ] No caller adds `/ files.APP` to it<br>- [ ] standards.md and reference.md updated |

**Then CI on the new systems:**

| | Title | Tier | Why | Acceptance criteria |
|---|---|---|---|---|
| I | `ci: run the tests on macOS and Windows` | Ask | Touches `.github/` | - [ ] The matrix in section 11, green<br>- [ ] `posix_only` with a reason on every POSIX-only test, and no other skip added<br>- [ ] The tests from D and G (reserved names, the two-process lock, the held file) pass on all three<br>- [ ] `tests/test_packaging.py`'s Python check still reads the Linux job's matrix |
| I2 | `ci: install the wheel on Windows` | Ask | Touches `.github/`, `requirements/` and `scripts/` | - [ ] `lock_requirements.py --check` covers `win_amd64`<br>- [ ] `requirements/build.txt` regenerated, with `colorama` for Windows<br>- [ ] The wheel job runs on ubuntu-latest and windows-latest, its script with `shell: bash`<br>- [ ] `rolecrawl --help` runs from `rolecrawl.exe` |

**Then the pieces for each system:**

| | Title | Tier | Why | Acceptance criteria |
|---|---|---|---|---|
| J | `feat(llm): find Claude Code on Windows and read its answers as UTF-8` | Ask | Touches `llm.py`; **golden run** | - [ ] Started by the full path from `shutil.which("claude", path=llm.ENV["PATH"])`, tested with Claude Code only in an nvm folder<br>- [ ] A `.cmd` or `.bat` stops with the message in section 6<br>- [ ] `encoding="utf-8", errors="replace"` on the call<br>- [ ] nvm's folder only off Windows<br>- [ ] Golden run on the branch's last commit |
| K | `feat(render): find a browser and count pages on macOS and Windows` | Ask | A `feat` across modules | - [ ] `render.browser` searches as in section 6, each system tested<br>- [ ] `check_docs.page_count` as in section 6, with the committed PDFs<br>- [ ] Text as the owner chose in choice 4<br>- [ ] `init.HINTS` used by every install message, and `init.check_tools` lists only the programs that system uses<br>- [ ] The one-page print test in section 13<br>- [ ] Applications checklist gone through |
| L | `feat(schedule): run and watch the board on macOS` | Ask | A convention (this note) | - [ ] Plist and `launchctl` calls as in section 3, tested with `subprocess.run` mocked<br>- [ ] `--show` and `--off` as in section 3<br>- [ ] The cron warning<br>- [ ] With `sys.platform` patched to `darwin`, `init.offer_schedule` calls the launchd install, and `schedule.is_on` reads `launchctl`'s exit code |
| M | `feat(schedule): run and watch the board on Windows` | Ask | A convention (this note) | - [ ] Task XML as in section 3, tested by parsing it<br>- [ ] `ExecutionTimeLimit` `PT0S`, `InteractiveToken`, `pythonw.exe`<br>- [ ] `--show` and `--off`; registering and deleting on the CI runner only<br>- [ ] With `sys.platform` patched to `win32`, `init.offer_schedule` calls the task install |
| N | `feat(notify): desktop alerts on macOS` | Ask | A `feat` across `notify.py` and `publish.py` | - [ ] One `notify.desktop(title, message, urgent)`; `publish.notify` uses it<br>- [ ] `osascript -e 'on run argv' -e 'display notification (item 2 of argv) with title (item 1 of argv)' -e 'end run' <title> <message>`, so no text is ever part of the script<br>- [ ] Windows as owner's choice 5 |
| O | `feat(watch): leave notes that are only in the cloud until they are downloaded` | Ask | A `feat` across `watch.py`, `files.py` and `publish.py` | - [ ] `files.placeholder` as in section 9<br>- [ ] Skipped, logged once, and the `Status.md` line<br>- [ ] The vault page says how to keep a vault downloaded<br>- [ ] Vault writes checklist gone through |
| P | `docs: say what runs on Linux, macOS and Windows` | Ask | Changes `CONTRIBUTING.md` and `pyproject.toml`'s classifiers | - [ ] Section 12's wording in the README and CONTRIBUTING.md<br>- [ ] `Operating System :: MacOS` and `Operating System :: Microsoft :: Windows` added, and the classifier check in section 11<br>- [ ] operations.md's "Tested on" section<br>- [ ] Documentation checklist gone through |

P comes last, so the README never says more than CI has shown. I2 and J to O can go in any order after I. Where 5.0.0 falls in this order is owner's choice 8.

### 16. The 5.0.0 release

This workstream adds nothing to 5.0.0 unless the owner takes choice 1 the other way. The recommended place for the release is after A to G and before H (choice 8). It holds three things, done in this order:

1. **Rebase `refactor/cli-follows-clig` onto `main` and merge it** (decision 0003). It is the largest and touches `ui.py`, `cli.py`, `init.py`, `schedule.py` and `run.py`, so it goes first, onto a `main` that already has F, and every later change is written against its rules for stdout and stderr. Its tests run on all three systems from I onwards.
2. **Remove `claims`:** `verify_claims.main`, its entry in `COMMANDS` in `cli.py`, `cli.deprecation`'s use for it, and its rows in reference.md. `rolecrawl check --claims` stays.
3. **Rename Generate to To draft** (decision 0009): `names.GENERATE` becomes `"To draft"`; `tracker.py` writes the new column; `init` gains a step.

**What `init` does for an existing user in 5.0.0,** following AGENTS.md's rule for a breaking change:

- **It asks first.** It lists what it will change: the role notes whose `status` is Generate, and the tracker's base file.
- **It never writes over a file and keeps the original.** It copies `Roles/` and the base file to `backups/rename-statuses-<date>-<time>/` in the data folder before changing anything, as `restructure` does today.
- **It changes only what it lists:** `status: Generate` becomes `status: To draft` through `draft.set_status(..., only_from="Generate")`, one note at a time, so a card moved meanwhile is left alone, and the base file is rewritten by `tracker.py`.
- **Other commands stop until it is done:** a new `pending` check beside `restructure.pending_now`, called from `cli.run`, stops every command but `init` while any `Index.md` has `status: Generate`, saying "Run rolecrawl init to rename the Generate column to To draft (it backs up first and asks)."
- **The watcher waits instead of stopping.** An exit with status 1 would have systemd (`Restart=on-failure`), launchd (`KeepAlive`) and Task Scheduler (`RestartOnFailure`) start it again every 30 to 60 seconds. So `watch` alone, when the check is pending, logs the message once, writes it to `Status.md`, and looks again every minute without acting on any card, carrying on by itself once `init` has run. The same applies to `restructure.pending_now`, which has the same effect today.
- The `BREAKING CHANGE:` footer says: run `rolecrawl init`, then `rolecrawl schedule` to restart the watcher on the new code.

### Choices for the owner

Each has a recommendation. Answer by number.

**Decided by the owner on 2026-12-21: (a) for every one.** On choice 3, Linux keeps its systemd timer. The owner also decided two things the list below does not hold:

- **A card held for good on Windows.** A role folder that stays held, or that Windows refuses for a lasting reason, must not wait for ever with one log line. After a time limit the watcher sends an alert that names the folder. It is built with the Windows pieces, after pull request I.
- **One place for the differences between systems.** `docs/reference.md` gains a section, "Linux, macOS and Windows", with one table of everything that differs: installing, folders, scheduling, browsers, PDF text, alerts, what runs while logged out, and what is tested. It starts with the first pull request that makes a system behave differently (H), and every later pull request that adds or changes a difference updates it in the same change. That is what [documentation.md](../documentation.md#what-every-change-owes) already asks of every change. A test keeps the table in step with the code, as the names table is kept. Until pull request P, the section says that macOS and Windows are not supported yet.

1. **Folders on macOS.** (a) The XDG layout, as on Linux: nothing moves for anyone, and it matches Ruff, jj, uv, gh and git. (b) `~/Library/Application Support`, `Caches` and `Logs`: Apple's guide, Go and Rust's defaults; breaking for any Mac user of an earlier clone, so an `init` move in 5.0.0. **Recommended: (a).**
2. **Settings on Windows.** (a) `%APPDATA%\rolecrawl` for settings, `%LOCALAPPDATA%\rolecrawl\{data,state,cache}` for the rest: settings roam with a roaming profile, as uv's do. (b) Everything under `%LOCALAPPDATA%\rolecrawl`: one place to find, as Neovim does, but nothing roams. **Recommended: (a);** a roaming settings file names a vault path, which may not exist on the next machine, which is the one cost.
3. **Scheduling on macOS and Windows.** (a) The watcher is the scheduler, started at login. One file per system, one missed-run rule; a run missed overnight is skipped. (b) A native timer (launchd `StartCalendarInterval`, a daily Task Scheduler trigger) plus the watcher: a Mac asleep at 07:00 runs on waking, even the next day, but two generated files per system and two schedulers on one lock. **Recommended: (a).** A follow-on choice: keep Linux on systemd's timer (recommended), or move Linux to (a) too for one design, which would change existing users' units.
4. **PDF text where poppler is missing.** (a) Count pages built in everywhere; take the text from `pdftotext` when it is installed, otherwise from the HTML the PDF was printed from, with one warning that the check read the HTML. The cost: the HTML holds the placeholders `secrets_file` fills only in the PDF, and text a style hides. (b) Require poppler for `check` and drafting on every system: Homebrew on macOS, conda-forge or Scoop on Windows, where it is unofficial. (c) A dependency such as pypdf: Ask tier, against the standard-library rule. **Recommended: (a).**
5. **Desktop alerts on Windows.** (a) Not offered; the docs point Windows users to `notify_url` (ntfy and Home Assistant recipes exist in deployment.md). (b) A toast through PowerShell, which Microsoft says needs a Start-menu shortcut with an AppUserModelID: rolecrawl would have to create one, or borrow another app's ID. **Recommended: (a).**
6. **A missed run on macOS and Windows.** (a) Keep `Watcher.due`'s rule: caught up once, the same day only, as the container does today. (b) Catch up the last slot of the past 24 hours, closer to systemd's `Persistent=true`. **Recommended: (a),** since a run catches up every advert it missed anyway; (b) is a one-line change if the owner prefers it.
7. **The launcher from a clone on Windows.** (a) Document `python rolecrawl <command>` and recommend pipx; `files.program()` returns `python rolecrawl` for a clone on Windows. (b) Ship a `rolecrawl.cmd` beside the launcher: one more file, and a `.cmd`. **Recommended: (a).**
8. **When 5.0.0 happens.** (a) After A to G and before H: the held clig.dev branch is rebased over small fixes only, and the new back ends in `schedule.py`, `init.py` and `cli.py` (H, K, L, M) are written once, to its rules for stdout and stderr. macOS and Windows wait for 5.0.0. (b) After P: macOS and Windows sooner, but the branch, already 42 commits behind, is rebased over four more changes to the modules it rewrites. **Recommended: (a).**

### Where the evidence differs from what was assumed

- **Ruff's `PLW1514` does not enforce explicit encodings on its own.** It is a preview rule, it found 26 of 131 calls in `src/rolecrawl/` here, and it ignores `subprocess`. Section 5 pairs it with `EncodingWarning` as an error in CI.
- **Python 3.15 hides encoding faults.** UTF-8 is its default, so CI must run Windows on 3.12 to catch them.
- **The Windows clock is only coarse on 3.12.** 3.13 moved `monotonic()` and `time()` to 1 microsecond.
- **Task Scheduler stops a task after 72 hours by default,** which would kill the watcher every three days unless `ExecutionTimeLimit` is `PT0S`.
- **`StartWhenAvailable` applies only to tasks with an end boundary or an endless repeat,** so a plain daily trigger would not catch up as assumed: one more reason for choice 3 (a).
- **Edge's `--print-to-pdf` is not documented by Microsoft;** it is Chromium's.
- **Reading a dataless file on macOS may not download it,** depending on the process's policy; the documents leave it open.
- **`rm -rf` in `discover.py` is already gone,** and `render.to_pdf` already uses `as_uri()`.

## Consequences

**Easier.** People on macOS and Windows can use rolecrawl, and the container stops being the only route off Linux. The key file and the log no longer depend on systemd, so a command typed at a terminal on Linux sees the key too. UTF-8 and LF on every system make notes identical wherever they were written. Every name from an advert is safe on every system, which also fixes drafting for a company with "/" on Linux. The lock is proved against the real `msvcrt`.

**Harder.** CI runs four more test jobs and one more wheel job. Two of them are on macOS, which is free for this public repository but the slowest runner. Every change must now keep three systems green, and a contributor on Linux cannot run the Windows tests locally: a Windows failure is seen only in CI. `schedule.py` grows two more back ends to maintain. The launchd and Task Scheduler parts, desktop alerts on macOS, Edge printing and the placeholder handling are proved only as far as section 13 says, until someone runs them on a real machine. More is said in docs: each install hint, folder and scheduler three times.

**What a user must do.** Nothing on Linux. A Mac user from an earlier clone runs `rolecrawl schedule` once to replace the cron line with the login item. A Windows user installs with pipx and runs `rolecrawl init`. None of it is breaking; nothing here needs 5.0.0.

**What the docs gain.** The README's prerequisites and quick start for each system; CONTRIBUTING.md's sentence; reference.md's folders for Windows, the `env` file's new meaning, `CHROME_PATH`, `watch.log`, and the new messages; operations.md's "Tested on" and how to remove the login item or task by hand; the vault page on cloud placeholders; alerts.md on macOS alerts and Windows; standards.md's row for where files live; the threat model's row for the key.
