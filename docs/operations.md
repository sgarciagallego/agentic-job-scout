<!-- Diátaxis: how-to -->
[Guides](README.md) › [Keep it running](README.md#keep-it-running) · Go to the part you need

# Running rolecrawl

How to keep rolecrawl running on your own computer, and look after its files. When something goes wrong, see [Fixing problems](troubleshooting.md). For a server, see [Running on a server](deployment.md).

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.
> In a clone on Windows, type `python rolecrawl`, as its messages do.

Paths are written as they are on Linux and macOS. On Windows, each folder is the one in the second column of [Where your files live](reference.md#where-your-files-live): `~/.local/state/rolecrawl/` is `%LOCALAPPDATA%\rolecrawl\state\`, for example. A line marked "On Linux" uses systemd, and has no match on macOS or Windows. [Linux, macOS and Windows](reference.md#linux-macos-and-windows) lists every difference.

You will see some terms here again and again. The watcher is the part of rolecrawl that acts when you move a card on the board. A run is one pass that collects adverts, has the AI review them and adds the good ones. `config.toml` is your settings file.

| To | Go to |
|---|---|
| Keep it running | [Running it](#running-it) · [Schedule it on macOS](#schedule-it-on-macos) · [Schedule it on Windows](#schedule-it-on-windows) · [Use rolecrawl in a script](#use-rolecrawl-in-a-script) · [Tested on](#tested-on) |
| Look after it | [Upgrade](#upgrade) · [Back up and restore](#back-up-and-restore) · [Uninstall](#uninstall) |
| Change what it does | [Switch to another AI](#switch-to-another-ai) · [Look for contract, part-time or internship work](#look-for-contract-part-time-or-internship-work) · [Look in a second country](#look-in-a-second-country) · [Add a company or a careers page](#add-a-company-or-a-careers-page) |
| Add or look again at a role | [Add an advert from the command line](#add-an-advert-from-the-command-line) · [Add an advert from the board](#add-an-advert-from-the-board) · [Review a role again](#review-a-role-again) · [Export your roles to a spreadsheet](#export-your-roles-to-a-spreadsheet) · [Calibration](#calibration) |

<a id="install-on-macos"></a>
<a id="install-on-windows"></a>

To install it on Linux, macOS or Windows, see [Installing rolecrawl](install.md).

<a id="tested-on"></a>

## 🧪 Tested on

Linux is tested in CI on every change, and by hand. macOS and Windows are tested in CI only. CI is the project's set of automatic checks. GitHub often has no Mac free, so a change may merge before its tests have run there. This is what CI proves, and what is still to be tried on a real machine. If you use rolecrawl on a Mac or a Windows machine, please [report](https://github.com/sgarciagallego/rolecrawl/issues) what works and what fails. When someone confirms an item on a real machine, it leaves the last column. It goes in the list under the table, with who tried it and when.

<details>
<summary>What CI proves on macOS and Windows, part by part</summary>

What CI runs for real on macOS and Windows:

- the whole test suite, on GitHub's macOS and Windows runners, on Python 3.12 and 3.15. On 3.12, any text read or written without naming UTF-8 fails
- the built package, installed on Windows and run as `rolecrawl.exe --help`, with its prompts, templates, lists and settings files read from it
- one page printed to PDF by the runner's own browser, and its pages counted, on both
- two processes sharing the lock, a file held open while it is moved, and a file made for every name Windows reserves, on both
- the LaunchAgent's file, checked with Apple's `plutil -lint`, on macOS
- the Windows task as `schedule` writes it, registered with `schtasks`, read back and deleted, on Windows. CI's account is an administrator, and the task is registered turned off, so it never starts there
- Windows' own long-paths setting, read from the registry, and its console asked whether it takes colour, on Windows. CI's output is no console, so no colour was seen

The rest of the tests fake what each system's own programs would answer.

| Part | Tested in CI | Not yet tried on a real Mac or Windows machine |
|---|---|---|
| Installing | The package on Windows, from its wheel. How a clone names its command on each system, faked | `pipx install rolecrawl` on a Mac or Windows machine. `python rolecrawl <command>` from a clone on a real Windows machine. Where only the `py` launcher is on `PATH`, a message's `python rolecrawl` would not run as printed |
| Folders, encoding, line endings | Where each kind of file goes, and UTF-8 with LF line endings, on each runner | |
| File names and long paths | Names Windows reserves, made as real files | A deep vault with Windows' long paths off |
| Files another program holds | Two processes, and a file held open, on each runner | Obsidian, OneDrive or antivirus really holding a file. A role's folder really held for two hours, and the alert that follows |
| Finding a browser and printing | One page printed and counted with the runner's browser | A browser installed for one user only. Whether the Windows task sees a `CHROME_PATH` set with `setx`. Edge printing a CV that matches the Linux PDF. Chrome on a Mac printing without a keychain prompt |
| Claude Code | That `claude.exe` is found, and `claude.cmd` refused, with the program faked | A real draft through `claude.exe` on Windows. Whether an npm install there gives `claude.cmd` |
| The key file and logs | Reading the key file, and writing `watch.log` and `pipeline.log`, in the suite on each runner | The watcher's log when Task Scheduler starts it under `pythonw.exe` |
| Scheduling on macOS | The LaunchAgent's file, accepted by `plutil -lint`, and the `launchctl` calls, faked | The LaunchAgent starting at login and starting again after a crash. A run starting after the Mac wakes. The Login Items notice. `launchctl bootstrap` straight after `bootout` |
| Scheduling on Windows | The task's file accepted by `schtasks` and deleted again, as an administrator. Its other `schtasks` calls, faked | Registering the task from a standard account. The task starting at logon, running past 72 hours and starting again after a crash. No console window showing, for the watcher or for a program a run starts |
| Desktop alerts on macOS | That `osascript` is called with the right arguments, faked | The banner showing, under which app's name, and whether macOS asks permission first |
| The terminal | That Windows' console is asked for colour, for real, though CI has no console to show it | Colour in the classic Windows console and in Windows Terminal. Line editing at `init`'s questions on a Mac, where Python may use libedit |
| Notes only in the cloud | That a note marked as a placeholder is left unread, faked | That the watcher leaves a real iCloud Drive or OneDrive placeholder in the cloud, and the marks a real one carries |
| The container | | Docker Desktop on a Mac or Windows machine |

</details>

Tried on a real Mac or Windows machine: nothing yet.

<a id="running-it"></a>

## 🏃 Running it

- **On a server:** to run it on a machine that is always on, in a container, see [Running on a server](deployment.md).
- **Schedule:** on Linux, `./rolecrawl schedule` writes one timer from `run_days` and `run_times` (`Persistent=true`), and one service that watches the board. On macOS and Windows it works differently: see [Schedule it on macOS](#schedule-it-on-macos) and [Schedule it on Windows](#schedule-it-on-windows). On every system, the schedule names the folder that rolecrawl is in. After moving that folder, run `./rolecrawl schedule` again, or runs and the watcher can no longer start. With cron, put the lines it prints in place of your old ones. A copy that will not last is not scheduled: one started with `uvx` or `pipx run`, or a clone in the system's folder for temporary files. The command says how to keep rolecrawl first. Each run first looks for new companies when `discover_every_days` says it's due. Then it collects.
- **The watcher:** on Linux, `rolecrawl-watch.service` runs while you're logged in, and starts again if it stops with an error. To keep it running when you're logged out, run `loginctl enable-linger` once.
- **Node:** a scheduled run and the watcher start with a bare `PATH`. So they add the newest Node that nvm installed, from `NVM_DIR` or else `~/.nvm`. That is for a Claude Code installed with npm, and for the cover letter's prose check. Node installed another way is found on the `PATH` as usual. On Windows, nvm's folder is not searched.
- **Off or asleep at those times:** on Linux, the run starts as soon as the computer wakes or you log in. On macOS and Windows, it runs on waking only if that is the same day. It first waits up to 10 minutes for the network, and logs that it's waiting.
- **Waiting for the network:** only a run nobody is watching waits, such as one the timer, cron or the watcher starts. A run you start at a terminal, a `--dry-run` or a `--no-review` run tries once and stops at once if it's offline. So does a run on a machine with no network connection at all, such as a sandbox.
- **Network problems:** if the run collects nothing, or more than 80% of sources give no answer, it stops and changes nothing.
- **Failures:** a run you start at a terminal says there why it stopped, and nowhere else. Any other run says why in `./rolecrawl status`, in `Status.md` beside the tracker, and in a desktop alert on Linux and macOS. It also tells `notify_url` and `heartbeat_url` if you set them ([Alerts](reference.md#alerts)). On Linux, a crash also triggers `rolecrawl-failed.service`. Its alert says so when the run could not start, as when rolecrawl is no longer in the folder the schedule names.
- **Logs:** `pipeline.log`, `watch.log` and `discover.log` in `~/.local/state/rolecrawl/logs/`, with timestamps. Nothing deletes old lines, so they grow until you empty them. A scheduled run and a run the watcher starts keep both stdout and stderr there, so the log has every line. Each run writes `pipeline.log`, however it was started. The watcher writes `watch.log`. On Linux the journal has the same log lines, and warnings about the key file too. A review that failed, or a role research left out, points you to that day's verdicts file for the reason.
- **Disk:** each run's adverts (about 350 MB) and discards are deleted after `keep_run_files_days`. The AI's verdicts (`~/.local/share/rolecrawl/reviews/<date>_reviewed.json`) are kept, because calibration reads them all. What rolecrawl takes away waits in [the bin](undo.md#the-bin) for `keep_binned_days`, and is deleted after that.
- **Where your files live:** your settings in `~/.config/rolecrawl/`, and what's worth backing up in `~/.local/share/rolecrawl/`. History between runs is in `~/.local/state/rolecrawl/`, and adverts a run can fetch again in `~/.cache/rolecrawl/`. None of it is in the project, so updating or deleting the code leaves it alone. [Reference](reference.md#where-your-files-live) has every file.

On every system:

```sh
./rolecrawl status                                   # whether it all works, and what needs you
./rolecrawl schedule --show                          # when it runs
./rolecrawl schedule --off                           # stop the scheduled runs and the watcher (without systemd, remove the cron lines)
```

On Linux and macOS:

```sh
tail -50 ~/.local/state/rolecrawl/logs/pipeline.log  # what the last run did
tail -50 ~/.local/state/rolecrawl/logs/watch.log     # what the watcher did
```

On Windows, read the logs in PowerShell with `Get-Content -Tail 50 $env:LOCALAPPDATA\rolecrawl\state\logs\pipeline.log`, and the same for `watch.log`.

On Linux:

```sh
systemctl --user list-timers 'rolecrawl*'            # when it runs next
systemctl --user start rolecrawl.service             # run now in the background
journalctl --user -u rolecrawl-watch.service -n 50   # what the watcher did with your cards
```

<a id="schedule-it-on-macos"></a>

## ⏰ Schedule it on macOS

On macOS there is no systemd timer. The watcher starts each run itself at `run_times`, as it does in the container. `./rolecrawl schedule` writes one LaunchAgent that keeps the watcher going while you are logged in. The project's automatic checks test it, but it has never run on a real Mac ([Tested on](#tested-on)).

1. Set `run_days` and `run_times` in `config.toml`.
2. Run the schedule:

   ```sh
   ./rolecrawl schedule
   ```

   It writes `~/Library/LaunchAgents/rolecrawl.watch.plist` and loads it. On macOS 13 or later, macOS tells you a background item was added. It is listed under System Settings, General, Login Items.
3. Check it:

   ```sh
   ./rolecrawl schedule --show
   ```

   It says when the next run is, and whether the watcher answered in the last two minutes.

What to know:

| | On macOS |
|---|---|
| When it runs | While you are logged in. The LaunchAgent starts the watcher at login |
| If the watcher stops | launchd starts it again, at most once every 30 seconds, however it stopped. A run it started carries on meanwhile |
| Turning it on after a time in `run_times` | That day's run starts at once, unless the watcher already started it |
| A run missed while the Mac was asleep | Run on waking, the same day only. A Mac asleep until the next day skips it |
| Logs | `~/.local/state/rolecrawl/logs/watch.log` for the watcher, and `pipeline.log` for each run |
| Where it looks for programs | In `/opt/homebrew/bin`, `/usr/local/bin`, `~/.local/bin`, `/usr/bin`, `/bin`, `/usr/sbin` and `/sbin`, in that order. It also looks for `claude` and `node` in the newest Node that nvm installed. It does not read your shell's `PATH`, so `claude`, `node` and `pdftotext` have to be in one of these |
| An older cron line | `schedule` warns when your crontab runs rolecrawl too, as each run would then happen twice. Remove the line with `crontab -e`: rolecrawl never edits your crontab |
| After updating | Run `./rolecrawl schedule` again, so the watcher starts again on the new code. A change to `config.toml` needs nothing |

To stop it, run `./rolecrawl schedule --off`. It unloads the LaunchAgent and deletes its file, and nothing else. To remove it by hand instead:

```sh
launchctl bootout gui/$(id -u)/rolecrawl.watch
rm ~/Library/LaunchAgents/rolecrawl.watch.plist
```

<a id="schedule-it-on-windows"></a>

## ⏰ Schedule it on Windows

On Windows the watcher starts each run itself at `run_times`, as on macOS. `rolecrawl schedule` registers one task in Task Scheduler that starts the watcher when you log on. The project's automatic checks test the task it writes, but it has never been registered on a real Windows machine ([Tested on](#tested-on)).

1. Set `run_days` and `run_times` in `config.toml`.
2. Run the schedule:

   ```sh
   rolecrawl schedule
   ```

   It registers the task `rolecrawl\watch` and starts it. It stores no password, and the task never runs with administrator rights. Whether a standard account can register it is yet to be tried.
3. Check it:

   ```sh
   rolecrawl schedule --show
   ```

   It says when the next run is, and whether the watcher answered in the last two minutes.

What to know:

| | On Windows |
|---|---|
| When it runs | While you are logged on. The task starts at your logon, in your own session |
| What it runs | `pythonw.exe -m rolecrawl watch --runs`, from the same Python folder as `rolecrawl`. The watcher opens no window. A program a run starts, such as Claude Code or Codex, may still show one briefly |
| How long it runs | Until you log off. The task has no time limit: Task Scheduler's default would stop it after 72 hours |
| If the watcher stops | Task Scheduler starts it again every minute, up to 255 times, when it counts the task as failed. Microsoft does not say whether an error exit counts, so check `rolecrawl schedule --show` |
| If it is started twice | Task Scheduler ignores the second start while the watcher runs, so there is never a second watcher from the task |
| On battery | It keeps running |
| Turning it on after a time in `run_times` | That day's run starts at once, unless the watcher already started it |
| A run missed while the computer was asleep | Run on waking, the same day only. A computer asleep until the next day skips it |
| Logs | `%LOCALAPPDATA%\rolecrawl\state\logs\watch.log` for the watcher, and `pipeline.log` for each run |
| After updating | Run `rolecrawl schedule` again. It ends the watcher, registers the task again and starts it on the new code. A change to `config.toml` needs nothing |

To stop it, run `rolecrawl schedule --off`. It ends the watcher and deletes the task, and nothing else. To remove it by hand instead:

```sh
schtasks /end /tn rolecrawl\watch
schtasks /delete /tn rolecrawl\watch /f
```

<a id="use-rolecrawl-in-a-script"></a>

## 📜 Use rolecrawl in a script

A command's result goes to stdout, and every message goes to stderr. That covers progress, questions, warnings and errors. [Output and exit codes](reference.md#output-and-exit-codes) lists each command's result.

| To | Do |
|---|---|
| Keep only the result | `./rolecrawl calibrate > report.md`, or pipe it: `./rolecrawl discover --dry-run \| cut -f2` |
| Keep every line, messages too | Add `2>&1`, as the cron line does: `./rolecrawl run >> run.log 2>&1` |
| Hide progress, keeping warnings and errors | Add `--quiet` |
| Never wait for an answer | Add `--no-input`. `init` takes every default, and a command that needs an answer stops and says which option gives it |
| Set up from a script, moving older notes too | `./rolecrawl init --defaults --force` |
| Tell success from failure | Read the exit code: 0 for done, 1 for a stop with a message, 2 for a mistake on the command line |

<a id="upgrade"></a>

## 🔄 Upgrade

Read the [release notes](../CHANGELOG.md) first. A new major version (5.0.0 after 4.x) has a breaking change, and its notes say what you must run.

1. Get the new version. In a clone:

   ```sh
   git pull
   ```

   If it stops with "Need to specify how to reconcile divergent branches", the history on GitHub was rewritten, as it was on 24 December 2026. With no changes of your own in the clone, put it on the new history:

   ```sh
   git fetch origin
   git reset --keep origin/main
   ```

   With pipx:

   ```sh
   pipx upgrade rolecrawl
   ```

   With uv, run `uv tool upgrade rolecrawl`.

2. Run the setup again. It is safe to run any number of times:

   ```sh
   ./rolecrawl init
   ```

   It keeps your settings and asks only about settings that are new. After a breaking change it shows what it will move or convert, backs it up and asks first. Until then, other commands stop and say so.

3. Pick up any change to the services:

   ```sh
   ./rolecrawl schedule
   ```

On a server, follow [Updating](deployment.md#updating) instead.

### Upgrading from an older version

`./rolecrawl init` moves everything older versions kept elsewhere. It shows what it will do, and asks, before it moves anything.

<details>
<summary>What it moves, by the version it came from</summary>

| Older versions | What `./rolecrawl init` does |
|---|---|
| Settings in `config.json`, in the project folder | Moves them into `config.toml`, adds the comments, and keeps the old file as `config.json.<date>-<time>.bak` |
| Data in the project's `state/` and `runs/` folders | Moves each file to the folders in [Where your files live](reference.md#where-your-files-live). A file it would write over stays where it is, for you to sort out |
| Before version 3, folders named `agentic-job-scout`, such as `~/.config/agentic-job-scout/` | Renames them. Where a `rolecrawl` folder already exists, the files move across one by one. Any it already has stay in the old folder for you to sort out. It also replaces the old systemd timer, and keeps your schedule on if it was on. It keeps a copy of any unit file you had edited |
| Before version 4, `Research` and `Application Documents` notes, and the `skills_fit`, `remote` and `mission` properties | Converts each role to `Company` and `Application` notes, and `skills`, `location` and `values`, after copying the Roles folder to `backups/` in your data folder. Anything you wrote in an `Index` under "My notes" is kept. Roles reviewed before `values` existed keep it empty |
| Before version 5, the status Generate | Renames it To draft in each role's `Index` at Generate, and nothing else in the note. It writes the tracker's views again with the new column. It copies the Roles folder and the views to `backups/` in your data folder first. A card you move while it runs stays where you put it |
| Earlier drafts in `.earlier-drafts`, a hidden folder in a role's documents | Offers to move them to [the bin](undo.md#the-bin), where their 30 days start that day. Those of an archived role, or one you applied for, go to `Earlier documents` in its folder, which nothing deletes. So does any page or PDF that does not have [the name a draft gives](reference.md#in-your-vault). Until you agree they stay where they are, and no command waits for it |
| Role notes in the older one-file layout | Offers to move each into a folder of its own, after copying the Roles folder to `backups/` in your data folder |

</details>

To move role notes in the older one-file layout yourself, run `./rolecrawl migrate` to see what would move, then `./rolecrawl migrate --apply`.

`init` never moves your own copies of shipped files. If you have a copy of the prompt `research-deep.md`, it is no longer read, and `init` says so. [The deep research prompts](customising.md#the-deep-research-prompts) says how to keep your changes.

If you already run 5.0.0 or later, skip to [Rename the board](#rename-the-board).

Version 5.0.0 sends every message to stderr, keeping only each command's result on stdout. Nothing moves, so `init` has nothing to do for it. A script that read rolecrawl's messages from stdout should add `2>&1`. The scheduled run, the watcher and the container already keep both streams.

Version 5.0.0 also stops passing `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` to Claude Code. If you use Claude Code on an API key, with no Claude login, runs that worked now stop with "Claude is signed out". To keep using the key, follow [Switch to another AI](#switch-to-another-ai). It installs the `anthropic` package, runs commands with that Python, sets `ai_provider = "anthropic"` and runs `./rolecrawl schedule`. To use your plan instead, run `claude` once and sign in. [The key file](reference.md#the-key-file) has the details.

Version 5.0.0 also removes `./rolecrawl claims`, deprecated since 4.4.0. Type `./rolecrawl check --claims "<Company>"` instead, in scripts too. It prints the same and exits with the same code.

Version 5.0.0 also renames the board's Generate column to To draft ([decision 0009](development/decisions/0009-one-vocabulary.md)). To upgrade:

1. Before you update, stop the services with `./rolecrawl schedule --off`. A 4.x watcher still running could set a card back to Generate.
2. Update, then run `./rolecrawl init`. It lists each card at Generate and the tracker's views, backs them up, and asks. Then it renames each card to To draft.
3. Run `./rolecrawl schedule`, so the services start again on the new version.

Until then, every command but `init` and `status` stops and says so. The step is done once the tracker's views name To draft. Without views, it is done once no note is at Generate. `init` still runs `migrate` and `tracker` as its own steps. The watcher waits instead of stopping, so its service never restarts it in a loop. It acts on no card, says why in its log and `Status.md`, and looks again every minute. Once `init` has run, it drafts each card at To draft, once.

After that, another device may set a card to Generate before it has synced the new views of the board. Nothing stops. The watcher renames the card To draft, logs one line naming it, and drafts it once. If that device writes Generate again after the draft, the card goes back to where it was. If that device also changed the board's views, every command stops again until `./rolecrawl init` writes them again.

Until a move is done, every other command stops. That's deliberate: a run from empty folders would review every advert again.

### Rename the board

From 5.1.0, a new tracker is `Tracker.base`. A tracker made before keeps the name it has, and works as before. rolecrawl finds it under either name, and never makes another.

You can rename it, and only you can: rolecrawl never renames this file. Do it in Obsidian, which updates the links to it, and the places where a note shows the board inside itself (`![[Job search tracker.base]]`). A rename in your file manager would leave those broken.

1. In Obsidian's file explorer, right-click `Job search tracker`, choose **Rename**, and type `Tracker`. Obsidian may ask whether to update links, depending on [a setting of its own](https://obsidian.md/help/links). Say yes.
2. If the vault syncs, wait until the server or your other devices have the change.

While the board has its earlier name, `./rolecrawl init` prints one line saying so. It worked when that line is gone.

`Calibration.md` is no longer written. Delete yours once you have kept anything you added to it. `./rolecrawl calibrate` prints the same report.

### Rename or move the tracker folder

Obsidian updates links when you rename a folder, but not the folder the board reads, nor the one in `config.toml`. So the board goes empty, and runs stop, until you change both.

1. Stop the runs and the watcher, so nothing is written to the old place: `./rolecrawl schedule --off`, or `docker compose stop` on a server.
2. Rename or move the folder in Obsidian, and wait for any sync to finish.
3. Set `vault` and `tracker_folder` in `config.toml` to match.
4. Run `./rolecrawl init`, and say yes when it offers to point the board at the new folder. It keeps a copy of the board, and any view you changed. `./rolecrawl tracker` does it too, but writes every view again.
5. Start them again with `./rolecrawl schedule`, or `docker compose up -d`.

<a id="get-the-newer-tracker-views"></a>

### Get the newer tracker views

An update can change what the board and the tables show. Yours stay as they are until you say yes.

1. Run `./rolecrawl init`. On a server, run `docker compose run --rm rolecrawl init`.
2. If you changed views written before 5.2.0, `init` first asks "Change the labels?". Say yes to keep your changes and get the newer labels. It then goes on to the next question.
3. Answer "Rewrite the tracker views?". The lines above it say which views you have, and what goes:

   | Your views | Suggested answer | If you say yes |
   |---|---|---|
   | From an earlier version, with no change of yours | Yes | You get this version's views |
   | The same, and a role has a follow-up date, a contact or a referral | No. It says how many roles have one | You get this version's views, and lose the Follow up view |
   | Changed by you | No | You get this version's views, and lose your changes |

4. Close the tracker in Obsidian and open it again.

This version has no Follow up view, so the question becomes "Rewrite the tracker views, without the Follow up view?". No table shows Follow up on, Contact, Referral, To check, Employment, Years asked, Posted or Found any more. What your notes hold there stays in them. If you follow up from that view, say no and keep the views you have.

It worked when the Open roles view has a **Status (edit)** column. Either way, a copy of the old views is kept first in `backups/tracker-<date>-<time>/` in your data folder. `--defaults` never rewrites them.

To keep the views you changed and only add the new field, choose `motivation` in the view's **Properties** menu in Obsidian. Use `init` rather than `./rolecrawl tracker` here: `tracker` writes over the views without asking or keeping a copy.

`init` may also ask "Add that note?". That is [`Status values.md`](reference.md#in-your-vault), a note beside the board. With it, Obsidian offers every status when you type one in a note's properties. On a device that does not sync `.obsidian`, [make `status` text there first](vault-sync.md#a-device-that-gets-no-obsidian-folder). Say no, and nothing else changes.

### Take the titles out of older notes

From 5.1.0, rolecrawl's notes have no title heading, such as "# Acme: Software Engineer". Older notes keep theirs unless you take them out. Nothing needs it done.

1. If the vault syncs, wait until it has finished.
2. Run `./rolecrawl init`. On a server, run `docker compose run --rm rolecrawl init`. You can leave the watcher running.
3. Say yes to "Take those titles out?". It first says how many notes would change, and how many start with another heading, which stays. If you say no, nothing changes, and the next `init` asks again while a title is left.

It worked when `init` says "Changed" and the number of notes.

It covers `Roles/`, `Archive/` and `Runs/`. In each note it removes the title and one blank line after it. Every other byte stays, My notes and the Log included. Each note is copied to `backups/change-notes-<date>-<time>/` in your data folder first. Each change is a new revision for a sync tool. `--defaults` and `--force` never do it.

| Note | What happens |
|---|---|
| The first line is exactly the title rolecrawl gave that note | It goes. An advert whose own first line is the same words is taken for that title too |
| A title you changed, or one from an older layout | It stays |
| A role whose company, title or folder you renamed | The titles made from the old name stay |
| A note that changed a moment ago, or whose role is being drafted | It is left for the next `init` |
| A card you add | Never touched |
| `Status.md` | It is not part of this. It loses its title the next time rolecrawl writes it |

<a id="give-older-notes-the-clearer-properties"></a>

### Give older notes the clearer properties

Three properties that older notes have were hard to understand, or of no use. New notes have none of them. Older ones keep theirs unless you change them, and nothing needs it done.

| In an older note | After the change |
|---|---|
| `why_not` in `Index`, and the board's Why not column | `dealbreaker`, and Dealbreaker. What you wrote there stays as you wrote it |
| rolecrawl's own tag, such as `job-role` | It goes. `tags` goes too, unless it has a tag of yours |
| `depth` in `Company` | It goes. The note's first sentence says "Quick research" or "Full research" instead |

1. If the vault syncs, wait until it has finished. On a device that is behind, a card can still be in the column it was in before. `init` gives that old copy a new time, so [the watcher takes it for your move](development/board-and-watcher.md#how-the-watcher-tells-that-you-moved-a-card-back). The role's CV and cover letter then go to the bin, for 30 days.
2. Run `./rolecrawl init`. On a server, run `docker compose run --rm rolecrawl init`. You can leave the watcher running.
3. Say yes to "Change them now?". It first says how many notes each change is for. If you say no, nothing changes, and the next `init` asks again.
4. If a search, a template or another base file of your own names `why_not` or one of the tags, change it there too.

It worked when `init` says "Changed" and the number of notes. Close the tracker in Obsidian and open it again to see the new column.

It covers `Roles/`, `Archive/`, `Runs/` and the tracker. Each file is copied to `backups/` in your data folder first. Every other line stays, except in a note with no property but the tag, as most `Application` notes are. That one loses its two `---` lines and the blank line below them too. From a script, `./rolecrawl init --defaults --force` does it without asking.

| Case | What happens |
|---|---|
| You say no, or have not run `init` | A reason in `why_not` still counts in `calibrate` and is in the CSV export. The tracker's Dealbreaker column does not show it. `init` says how many notes that is before it asks about the tracker's views, and `./rolecrawl tracker` says so too |
| A note has both names, as when another device still has the tracker's older views | The two reasons go on one line in `dealbreaker`, with `; ` between them |
| One of the two cannot be read for certain, or has a comment beside it | Both stay, and both are read. When it has other changes to offer, `init` says how many notes that is |
| You changed `Tracker.base` | `why_not` becomes `dealbreaker` wherever the file names it, so a filter or a formula of yours goes on working. The label "Why not" becomes Dealbreaker, and one of your own stays. A file that names both properties stays whole |
| `tags` has a comment at the start of a line, with more of the list below it | That note keeps its tags, rolecrawl's too |
| A note that changed a moment ago, or whose role is being drafted | It is left for the next `init` |
| A card you moved while the watcher was off | `init` keeps when you moved it. So the watcher still undoes the work or fills in `applied`, as it would have without `init` |
| What rolecrawl knows of a card cannot be saved, as on a full disk | Its `Index` note is left for the next `init`. Changed now, it would look like a card you had just moved |
| A card you add, or a note of your own in a role's folder | Never touched |
| `Status.md` | It is not part of this. It loses its tag the next time rolecrawl writes it |

### Go back to an older version

An older version stops on a setting it has never heard of, so it needs the older `config.toml` too. Whenever `init` changes `config.toml`, it first keeps a copy in the same folder, named `config.toml.<date>-<time>.bak`. On macOS and Windows, 5.0.0 is the oldest version to go back to.

1. Stop the services with `./rolecrawl schedule --off`. On a server, run `docker compose stop`.
2. Keep a copy of your current `config.toml`. Then replace it with the `.bak` file from just before you updated. If there is none, leave it as it is: step 5 finds what to delete.
3. Going from 5.0.0 to 4.x, change your notes too, as 4.x never drafts a card at To draft. Do one of these:

   - **Keep your roles as they are.** Move each card at To draft to another column. After step 6, set it to Generate.
   - **Put back the notes from before the update.** Follow [Put back the older Roles folder](#put-back-the-older-roles-folder), then carry on here.

   Versions before 4.4.0 cannot add an advert from the board. Cards at To add stay in the Roles folder, untouched, until you update again.

4. Get the older version, with `4.3.3` here as the example:

   | Installed | Run |
   |---|---|
   | In a clone | `git checkout v4.3.3` |
   | With pipx | `pipx install --force rolecrawl==4.3.3`. PyPI has 4.3.1 and later |
   | With uv | `uv tool install rolecrawl==4.3.3`. After that, `uv tool upgrade` stays at that version, so `uv tool install rolecrawl@latest` gets the newest again. If your AI is `anthropic`, end each of these with `--with 'anthropic>=2'` |
   | On a server, from a published image | Set `ROLECRAWL_IMAGE=ghcr.io/sgarciagallego/rolecrawl:4.3.3` in `.env`, with `-claude-code` on the end for a Claude plan. Then `docker compose pull`. There are images for 4.3.0, and from 4.3.2 on |
   | On a server that builds its own image, as it must when `PUID` is not 1000 | `git -C src checkout v4.3.3`, then `docker compose build` |

   Going from 5.1.0 or later to an earlier version, first rename `Tracker.base` to `Job search tracker.base` in Obsidian. An earlier version knows only that name, so it would write the board again beside yours. Its runs also write `Calibration.md` again.

5. Write the older tracker views with `./rolecrawl tracker`. On a server, run `docker compose run --rm rolecrawl tracker`. If it stops and lists settings as "not a setting", delete those lines from `config.toml` and run it again. Versions up to 5.14.0 do not know `ai_provider`. If yours says `ai_provider = "anthropic"`, put `claude_backend = "api"` in its place, or the older version asks Claude Code.
6. Start the services with `./rolecrawl schedule`. On a server, run `docker compose up -d`.

An older version may know only `why_not`. Your reasons under `dealbreaker` stay in the notes, but its tracker and its `calibrate` leave them out.

To update again later, first run `git switch main` in a clone, or `git -C src switch main` on a server that builds. With a published image, set `ROLECRAWL_IMAGE` to the newer version. Then follow [Upgrade](#upgrade), or [Updating](deployment.md#updating) on a server, and run `init` again.

#### Put back the older Roles folder

Before `init` renames Generate, it copies the Roles folder to `backups/rename-statuses-<date>-<time>/` in your data folder.

> [!WARNING]
> Putting that copy back loses every role and change since the update. Later runs skip those adverts as already seen.

1. Move the current Roles folder out of the vault, and keep it. Unless you set `documents_dir`, it also holds your drafts, so those made since the update go with it.
2. Copy the Roles folder from the backup into its place.
3. Look for cards at Generate. The older watcher drafts each one again when it starts, so move any you do not want drafted.
4. Look for roles you archived since the update. Each is still in Archive and is now in Roles as well, so delete the copy you do not want.

<a id="back-up-and-restore"></a>

## 💾 Back up and restore

Your vault is backed up by however you sync or back it up already. The rest is in three folders, plus any files your settings name outside the vault.

To back up:

1. Copy these folders somewhere safe:

   - `~/.config/rolecrawl/`: your settings, the API key file and your own copies of shipped files
   - `~/.local/share/rolecrawl/`: the job boards your runs found, and the AI's verdicts
   - `~/.local/state/rolecrawl/`: the adverts already seen. Without it, the next run reviews every advert again

2. Copy the files your settings name, unless they're in your vault: `evidence_file`, `master_cv`, `writing_guides` and `secrets_file`, and the `documents_dir` folder if you set one. By default the first two are in `~/Career/`.
3. Leave out `~/.cache/rolecrawl/`. A run fetches it again.

To restore, on the same computer or a new one:

1. [Install rolecrawl](install.md), but skip running the setup.
2. Stop any schedule: `./rolecrawl schedule --off`.
3. Copy the three folders back to the same places, and the files your settings name.
4. Check the setup, and fix anything it lists:

   ```sh
   ./rolecrawl init
   ```

5. Start the schedule again: `./rolecrawl schedule`.

The paths in `config.toml`, such as `vault` and `evidence_file`, must exist on the new computer. If they differ there, change them in `config.toml` before step 4.

<a id="switch-claude-backend"></a>
<a id="switch-to-another-ai"></a>

## 🤖 Switch to another AI

`ai_provider` in `config.toml` says which AI does the work. [Choosing an AI](choosing-an-ai.md) compares them. To move to another:

1. Get it ready, as [its section](choosing-an-ai.md#the-ais-one-by-one) says. That is a program to sign in to, a key, or a model on your own computer.
2. Name it. This asks which AI to use, and for its key, and tries the key at once:

   ```sh
   ./rolecrawl init --only ai
   ```

3. If your runs are scheduled, start them again with `./rolecrawl schedule`.

To use another AI for one step only, leave `ai_provider` as it is. Set `research_provider` for company research, or `draft_provider` for CVs and letters.

If you named a model in `review_model`, `draft_model` or `research_model`, check that the AI you move to has it. Left empty, each follows the AI by itself.

To go back, do the same with the AI you had. A key can stay where it is: only `ai_provider` chooses the AI. [How the AI reviews](configuration.md#how-the-ai-reviews) has the settings, and [What it costs](how-it-works.md#spend) how the budget works.

### Use Claude with a key

`anthropic` is Claude paid by use, and `claude-code` is Claude on a plan. The first needs one more package than any other AI:

1. Add the `anthropic` package. In a clone:

   ```sh
   python3 -m venv .venv && .venv/bin/pip install -e '.[api]'
   ```

   On Windows, use pipx or uv, as below.

   With pipx:

   ```sh
   pipx inject rolecrawl 'anthropic>=2'
   ```

   With uv:

   ```sh
   uv tool install rolecrawl --with 'anthropic>=2'
   ```

2. Make an API key in [the Claude Console](https://platform.claude.com/keys/api-keys). Save it in the key file, which every command and the scheduled runs read ([The key file](reference.md#the-key-file)):

   ```sh
   echo 'ANTHROPIC_API_KEY=<your key>' > ~/.config/rolecrawl/env
   chmod 600 ~/.config/rolecrawl/env
   ```

   On Windows, write it in PowerShell instead. The file must be named `env`, with no `.txt` on the end:

   ```powershell
   Set-Content -Encoding utf8 "$env:APPDATA\rolecrawl\env" 'ANTHROPIC_API_KEY=<your key>'
   ```

3. In `config.toml`, set `ai_provider = "anthropic"`, and set `monthly_budget` to the most you'll spend in a month, in US dollars. If the file has a `claude_backend` line, remove it. `./rolecrawl init --only ai` does both steps for you, apart from the limit.
4. Check the setup. In a clone, run commands with the virtual environment's Python from now on:

   ```sh
   .venv/bin/python rolecrawl init
   ```

   With pipx or uv, `rolecrawl init` as before.

5. Update the services, so the scheduled runs use the API too: `./rolecrawl schedule` (in a clone, `.venv/bin/python rolecrawl schedule`).

Between these two, any model you named stays as it is, as both are Claude.

An older file says `claude_backend = "api"` in place of `ai_provider = "anthropic"`. It means the same, and you never have to change it.

To go back to your plan, set `ai_provider = "claude-code"`. Run `claude` once and sign in, then run `./rolecrawl schedule`. The key can stay where it is, as rolecrawl never passes it to Claude Code. If `ANTHROPIC_BASE_URL` or `ANTHROPIC_CUSTOM_HEADERS` is set too, rolecrawl leaves those out as well. So remove the key if Claude Code should use that gateway. [The key file](reference.md#the-key-file) says what Claude Code then uses, and what this does not cover. `./rolecrawl init` reminds you that the key is set.

<a id="calibration"></a>

## 📊 Calibration

`./rolecrawl calibrate` prints a report that compares the AI's ratings with what you did. It writes nothing to the vault:

- **Agreement:** how many pipeline-added roles you went ahead with, by the AI's confidence, and your reasons for passing (`dealbreaker`). A role in To draft, Drafting or Draft failed counts as one you went ahead with, as you asked for its draft.
- **Cut-off:** if you pass on most Medium-fit roles, set `tracker_min_fit` to High.
- **Outcomes:** interviews by skills fit, once you have five decided applications in a band. Roles still waiting are left out of the count.
- **Blockers:** the gaps that rule out the most adverts, such as a tool, seniority or a discipline in your `outside_field`. These are worth learning, or worth checking the rules against.
- **Roles you added by hand:** how many, and how many of them a run would have left out, counted by reason. A rule that keeps coming up there may be too strict for you.

Rates are only shown from five roles up. It never changes a rule by itself, and it keeps no settings or notes of its own. What you change is where the ratings come from, and the report ends by naming it:

- the skills ratings: your `Evidence.md`
- the values ratings: `personal_values` in `config.toml`
- which fits reach the board: `tracker_min_fit` in `config.toml`

<a id="look-for-contract-part-time-or-internship-work"></a>

## 💼 Look for contract, part-time or internship work

rolecrawl looks for permanent work until you say otherwise.

1. In `config.toml`, list every kind you would take:

   ```toml
   employment_types = ["permanent", "contract"]
   ```

2. Run `./rolecrawl init`. It names each entry that still leaves out a kind you accept, such as `contract*` in `title_exclude`. It offers to take the entry out when it says nothing else. Without a yes, the entry stays and still drops adverts.
3. Run `./rolecrawl run`. Adverts a rule dropped before are read again if they are still open. One that the AI has already left out is reviewed again only if its text changes.

A day rate is shown as advertised, on the board and in the role's note. The note adds the most it can come to in a year. There is no market estimate beside it.

<a id="look-in-a-second-country"></a>

## 🌍 Look in a second country

`country` takes one country: where you live. What you can add depends on the work:

| Work | What to do |
|---|---|
| Hybrid or on-site, across a border you can travel | Add the town to `commutable`, such as `["Dublin", "Newry"]`, and the kind of work to `work_setup`. The town may be in another country |
| Remote, open to several countries | Nothing. A role open to your country is kept wherever the employer is |
| Remote, but only for people living in the second country | Not possible. Most are dropped, as `country` says you do not live there. An advert from another country in your own region can go on to the review with that doubt |
| A move to the second country | Set `country` to it. Adverts are then judged as if you live there already, and those open only to your present country are dropped |

`locations_ok` is no way round this. It replaces the whole list of places instead of adding to it, and the AI is still told that you live in `country`.

Whether you may work in the second country is for you to check. Put it in `right_to_work` if your CV should say so.

<a id="add-a-company-or-a-careers-page"></a>

## 🏢 Add a company or a careers page

A company on Ashby, Greenhouse, Lever, Workable, Recruitee, Personio, Teamtailor, Breezy, HiBob or Workday can be read as a job board. SmartRecruiters and Pinpoint job boards are skipped while their robots.txt turns automated readers away. Any other careers page can go on your watchlist.

To add a job board:

1. Open the company's careers page and find the slug in its address. [Company lists](configuration.md#company-lists) says which part it is for each platform.
2. Open `~/.local/share/rolecrawl/companies.json`, and create it with `[]` in it if it does not exist yet.
3. Add an entry such as `{"ats": "ashby", "slug": "example"}` inside the brackets, with a comma between entries.

The next run reads the new job board in full.

To add a careers page to your watchlist:

1. Add it to `watchlist` in `config.toml`:

   ```toml
   watchlist = [
     { name = "Example Ltd", careers_url = "https://example.com/careers" },
   ]
   ```

2. Check the setting: `./rolecrawl init` lists any mistake.

A watchlist page on a supported platform is read as that job board. Any other page is read for schema.org `JobPosting` markup. A page with neither can go in `manual_check` instead, which the run note links every day ([Extra sources](configuration.md#extra-sources)).

<a id="add-an-advert-from-the-command-line"></a>

## ➕ Add an advert from the command line

Use this for an advert the runs never found, such as a friend's link or a company's own page. The advert is reviewed, priced and researched like any other, then added under Shortlisted. To do the same from Obsidian, see [Add an advert from the board](#add-an-advert-from-the-board).

You need the advert's link. rolecrawl reads only links to public `http` and `https` addresses, and follows each site's robots.txt.

1. Add it:

   ```sh
   ./rolecrawl add https://jobs.ashbyhq.com/example/1234
   ```

   To have it drafted straight away, add `--draft`. With `./rolecrawl watch` running, the watcher then drafts it.
2. Read the line it prints. `added` gives the path of the role's `Index` note. `already tracked` means the tracker has the role already, and gives where.
3. Open the role on the board. If a run would have left it out, "Before you apply" says why, with your entry that matched and the setting behind each rule and threshold. A rule with no setting to change says so in words.

Some sites need the advert's text from you:

- LinkedIn, Indeed, Glassdoor and Levels.fyi, which rolecrawl never reads
- SmartRecruiters and Pinpoint, while their robots.txt turns automated readers away
- any other page rolecrawl says it could not read

For these, save the advert's text to a file, with its title on the first line. Leave out anything about yourself, as deep research sends the text to a step that can read the web. Then:

```sh
./rolecrawl add --text advert.txt --company "Example Ltd" https://www.linkedin.com/jobs/view/1234
```

`--text -` reads the text from stdin instead. At a terminal, it says what to paste and how to end it. To see what a run's rules make of an advert first, without asking the AI, add `--dry-run`. To add several, list their links, or put them in a file, one a line, and run `./rolecrawl add - < adverts.txt`.

Each advert you add costs one review and one light research by the AI. `max_reviews_per_run` and `max_research_per_run` cap runs only, so they never stop an add. `max_calls_per_day` still applies, and with an AI paid by use `monthly_budget` too. The command's options and outcomes are in [Reference](reference.md#adding-an-advert-by-hand), and what it does in [The board and the watcher](development/board-and-watcher.md#adverts-you-add-by-hand).

<a id="add-an-advert-from-the-board"></a>

## ➕ Add an advert from the board

This does what `./rolecrawl add` does, from the board in Obsidian. It needs `./rolecrawl watch` running, which `./rolecrawl schedule` starts. It is tested in Obsidian on a desktop. The mobile app is untested.

You need the board's To add column. If your board has none, run `./rolecrawl tracker` once to rewrite the tracker's views. `./rolecrawl init` also offers to rewrite views that are out of date. If yours has labels from before 5.2.0, it offers to change only those, and keeps your own views. Until the column is there, `./rolecrawl add` works, and adding from the board does not.

1. Open the tracker's **Pipeline** view, and click the plus at the top of the **To add** column. Obsidian makes a new card, called "Untitled", and opens it.
2. Type the company's name as the title, such as `Acme`. A title is a file name, so never type the link there.
3. Paste the advert's link into **Advert link** (`advert`). It is required, even when you paste the text.
4. To have the CV and cover letter drafted once the advert is added, tick **Draft when added** (`draft_when_added`). It does what `--draft` does on the command line.
5. If rolecrawl cannot read the page, for example on LinkedIn, paste the advert's text into the card's body, below the properties. Put its title on the first line, where one copied as a heading loses its `#` marks. Leave out anything about yourself, such as a message that greets you by name. Deep research sends the text to a step that can read the web.
6. Close the card and leave it. The watcher waits until the card has been unchanged for 30 seconds, so you can finish typing.

Then the card moves to **Adding**, and the advert is read, reviewed, priced and researched, which takes a few minutes. Cards are added one at a time. Then one of two things happens:

- **The role is added.** It appears under Shortlisted, or under To draft if you ticked the box. The card you made is set to Added, with a link to the role in `added`, and leaves the board. A minute later it goes to [the bin](undo.md#the-bin), and the Log in the role's `Application` note says where. If the tracker had the role already, the link points at that one. An archived role stays in `Archive/`, off the board: `./rolecrawl restore "<Company>"` brings it back.
- **It fails.** The card moves to **Add failed**, and `why_failed` says why. An alert says so too. Fix what it says, such as the link, or paste the advert's text into the body. Then move the card back to To add to try again, by dragging it or in [its properties](daily-use.md#move-a-card-without-dragging).

Some cards stay at Added in the tracker's `Roles/` folder, beside the role folders. An earlier version left every card there, and those are never moved. Nor is one that [you changed, or that is not certain to be done with](development/board-and-watcher.md#a-card-once-its-role-is-there). Delete them whenever you like. To find them, search the vault for `status: Added`.

When the AI is out of reach, or a check before work stops, the card stays in To add and is tried again later. [What the watcher does](reference.md#what-the-watcher-does) lists each case.

<a id="review-a-role-again"></a>

## 🔁 Review a role again

A run never reviews an advert twice, unless [the advert is edited](development/pipeline.md#edited-adverts). To have one reviewed again, for example after changing your evidence, add it yourself:

```sh
./rolecrawl add <link>
```

If rolecrawl cannot read the page, as with a closed advert or a post on Hacker News, [give it the advert's text](#add-an-advert-from-the-command-line) with `--text`. The advert is reviewed afresh and goes on the board, whatever the new review says. "Before you apply" in its `Index` note says why a run would leave it out, if it would. To drop it after all, move its card to Not applying.

The run note links each advert under "Borderline". For any other, find the link in `~/.local/share/rolecrawl/reviews/<date>_reviewed.json`, beside the reason for each verdict. For several, put the links in a file, one a line, and run `./rolecrawl add - < adverts.txt`.

A role already in the tracker is not reviewed again. If its ratings are wrong, change `skills` or `values` in its `Index` note. A role in `Archive/` comes back with `./rolecrawl restore "<Company>"`.

<a id="export-your-roles-to-a-spreadsheet"></a>

## 📤 Export your roles to a spreadsheet

`./rolecrawl export` writes every role, archived ones included, as a CSV file. It only reads the vault, so nothing on the board changes. The file is a copy: a card you move afterwards is not in it until you export again.

1. Write the file somewhere outside rolecrawl's own folder, which it refuses. The vault is allowed, as it holds all of this already. But Obsidian [does not list CSV among the files it opens](https://obsidian.md/help/file-formats), and your sync tool would copy the file to every device:

   ```sh
   ./rolecrawl export --output ~/Documents/roles.csv
   ```

   Export again whenever you like. A file whose roles have not changed is left as it is.
2. Open it:
   - **Excel:** open the file. It starts with a byte order mark, so Excel reads it as UTF-8. Where your regional settings separate lists with `;`, use Data, From Text/CSV instead, and choose Comma.
   - **LibreOffice Calc:** open the file. In the Text Import window, choose "Unicode (UTF-8)" as the character set and the comma as the separator.
   - **Google Sheets:** choose File, Import, Upload, then pick the file. Leave the separator to be detected automatically.

To keep a copy up to date without typing it, set `tracker_csv_file` in `config.toml` to a full path:

```toml
tracker_csv_file = "~/Documents/roles.csv"
```

Each run then rewrites the file once it has written the run note, even a run that adds no role. It is as fresh as the last run. A card you move, or a role that `add` or the watcher adds, shows after the next run. A preview with `--dry-run` or `--no-review` leaves it alone. If the file cannot be written, the run carries on, and its log says why. That is the screen for a run you start, and `pipeline.log` for a timed run.

To send it to another program instead, leave out `--output`. The CSV goes to stdout, with no byte order mark:

```sh
./rolecrawl export | head
```

The file holds every role's company, title, link, pay, ratings, status, dates, and what you typed in `motivation`, `dealbreaker`, `contact` and `referral`. It holds no text from inside a note, and none of your evidence, CV, drafts or settings. On Linux and macOS it is readable only by you. On Windows it takes its folder's permissions. Keep it out of a folder others can read. A value that starts like a formula has a `'` in front, so a spreadsheet never runs it. [CSV export](reference.md#csv-export) gives every column.

<a id="uninstall"></a>

## 👋 Uninstall

1. Stop the scheduled runs and the watcher. On macOS this also deletes the LaunchAgent, and on Windows the task:

   ```sh
   ./rolecrawl schedule --off
   ```

2. On Linux, remove the service files and tell systemd. On macOS and Windows, step 1 removed everything. To remove the LaunchAgent or the task by hand instead, see the end of [Schedule it on macOS](#schedule-it-on-macos) or [Schedule it on Windows](#schedule-it-on-windows):

   ```sh
   rm ~/.config/systemd/user/rolecrawl.timer ~/.config/systemd/user/rolecrawl*.service
   systemctl --user daemon-reload
   ```

   If you ran `loginctl enable-linger` for rolecrawl alone, undo it with `loginctl disable-linger`. If you added cron lines, take them out with `crontab -e`.

3. Remove the code. In a clone, delete its folder. With pipx, run `pipx uninstall rolecrawl`. With uv, run `uv tool uninstall rolecrawl`.
4. Before you delete your settings, note the files they point to. rolecrawl never deletes these, and `config.toml` is the only list of them:

   | Setting | What is there |
   |---|---|
   | `evidence_file` | Your evidence |
   | `master_cv` | Your master CV, with its `fonts/` folder beside it if you made one |
   | `writing_guides` | Your voice profile and writing samples |
   | `secrets_file` | Private values for your PDFs |
   | `documents_dir` | Your drafted CVs and cover letters, with earlier ones in its hidden folder `.bin`. When it is empty, they are in the tracker folder |
   | `tracker_csv_file` | The spreadsheet copy of your roles |

   Keep or delete each one yourself. If you made a key for rolecrawl, delete it on the site of your AI's maker too.
5. If you're done with your data too, delete `~/.config/rolecrawl/`, `~/.local/share/rolecrawl/`, `~/.local/state/rolecrawl/` and `~/.cache/rolecrawl/`. On Windows, delete `%APPDATA%\rolecrawl\` and `%LOCALAPPDATA%\rolecrawl\`. Back them up first if you might come back.
6. In your vault, the tracker folder, its notes and `.obsidian/snippets/job-tracker.css` stay until you delete them. The role properties stay listed in Obsidian's property types, which does no harm.

<a id="fixing-it"></a>
<a id="read-a-crash-report"></a>

What to do when something goes wrong, and how to read a crash report, is in [Fixing problems](troubleshooting.md).

---

**Next:** [Fixing problems](troubleshooting.md) · [All guides](README.md)
