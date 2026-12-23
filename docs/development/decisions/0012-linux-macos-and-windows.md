<!-- Diátaxis: explanation -->
# 0012. rolecrawl on Linux, macOS and Windows

## 🚦 Status

Accepted, 2026-12-21. Changed in part by [0032](0032-macos-tests-are-optional-for-merging.md), which lets a pull request merge without the tests on macOS.

## 🧩 Context

Folders, schedules, ways of printing a PDF, text encoding and file names differ between systems. Code that assumes Linux leaves people on macOS and Windows with only the container.

What limits the design:

- **The standard library only.** A PDF library or a notification library would be a dependency.
- **The project has no Mac or Windows machine to test on.** So CI is the proof. [Tested on](../../operations.md#tested-on) says what it cannot show.
- **A vault may be synced between systems.** So a note must have the same name and the same bytes on each.

Other tools split on where files belong on macOS ([Sources](../sources.md#linux-macos-and-windows)). Ruff and jj both moved theirs from `~/Library` to `~/.config`, and no tool was found that moved the other way. Syncthing describes one process that starts at login on every system, with no timer.

## 🎯 Decision

We will support Linux and macOS in full. Windows is for running rolecrawl, not for developing it.

- **Folders.** macOS keeps the XDG folders, as on Linux, so nobody's files move. Windows uses `%APPDATA%` for settings, which then follow a roaming profile, and `%LOCALAPPDATA%` for the rest. Data, state and cache each have their own folder there, because `common.SAVED_IN` sends files to different places. The XDG variables win on every system, so there is one rule for changing a folder.
- **Schedule.** Linux keeps its systemd timer. On macOS and Windows, the watcher starts at login and also starts the runs. A missed run is caught up on the same day only.
- **The key file.** Every command reads it, whatever started the command.
- **Text.** It is UTF-8 with LF everywhere.
- **Names from an advert** are made safe for all three systems.
- **PDFs.** Pages are counted without a PDF tool. The text comes from `pdftotext`, or from the HTML when that is missing, with a warning.
- **Alerts.** `notify_url` works everywhere. Linux and macOS also show them on the desktop.
- **Notes that are only in the cloud.** The watcher leaves them unread, as reading one may download it. `Status.md` says how many there are.
- **A role folder that Windows will not move.** The watcher keeps trying. After two hours it sends an alert that names the folder.
- **Differences.** Each one has a row in `systems.DIFFERENCES`, which writes the table in [Reference](../../reference.md#linux-macos-and-windows).

[Standards](../standards.md#linux-macos-and-windows) holds the rules for code.

We rejected:

- **Apple's folders in `~/Library`.** They would move the files of anyone who already uses macOS.
- **Everything under `%LOCALAPPDATA%`.** There would be one place to look, but settings would not follow a roaming profile.
- **A native timer as well as the watcher.** launchd would start a missed run when a Mac wakes, even the next day. Task Scheduler offers a similar start after a delay. But each system would need two generated files, and two schedulers would share one lock.
- **Catching up a run from the day before.** A later run reads every advert that the missed one would have.
- **A task that runs while logged out.** Without a stored password, Windows gives such a task no network.
- **Requiring poppler everywhere, or adding pypdf, pdfminer.six or PyMuPDF.** The first has no official Windows build, and the others are dependencies. Reading a PDF's text with the standard library would be a second PDF reader to maintain.
- **A Windows toast.** Microsoft asks for a Start menu shortcut with an app's ID, and no way was found without borrowing another app's.
- **A `rolecrawl.cmd` for a clone.** `python rolecrawl <command>` does the same with one file less.

Some details in the code rest on these facts:

- **launchd:** `load` and `unload` are its legacy commands, so the code uses `bootstrap` and `bootout`.
- **systemd:** units always go in `~/.config/systemd/user`. systemd may not see the `XDG_CONFIG_HOME` that a shell sets, so it might never read units written there.
- **PDFs:** Chromium puts at most 8 pages under each node of the page tree, and outlines have a `Count` too. Only the root's `Count` is the total, so the code never searches for one.
- **Windows:** most programs do not share the right to delete a file they have open, so a rename is tried again for a moment.
- **Encoding:** Ruff's rule misses many calls, so a test checks the rest.

## 📈 Consequences

- People on macOS and Windows can use rolecrawl without the container.
- Every change must pass on three systems. A contributor on Linux sees a Windows failure only in CI.
- Three back ends for the schedule need maintaining.
- What only a real machine can prove stays listed until somebody tries it.
- Someone who used an earlier clone on macOS runs `rolecrawl schedule` once, to replace the cron line. Nobody else has to do anything.
- [Decision 0016](0016-claude-code-is-never-given-an-api-key.md) limits where the key goes: Claude Code never gets it.
