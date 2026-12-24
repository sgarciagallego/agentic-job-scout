<!-- Diátaxis: how-to -->
# Running and fixing it

How to keep rolecrawl running on your own computer, look after its files, and fix what goes wrong. For a server, see [Running on a server](deployment.md).

The commands here are written for a clone, as `./rolecrawl`. If you installed it with pipx or uv, type `rolecrawl` instead. In a clone on Windows, type `python rolecrawl`, as its messages do.

Paths are written as they are on Linux and macOS. On Windows, each folder is the one in the second column of [Where your files live](reference.md#where-your-files-live): `~/.local/state/rolecrawl/` is `%LOCALAPPDATA%\rolecrawl\state\`, for example. A line marked "On Linux" uses systemd, and has no match on macOS or Windows. [Linux, macOS and Windows](reference.md#linux-macos-and-windows) lists every difference.

You will see some terms here again and again. The watcher is the part of rolecrawl that acts when you move a card on the board. A run is one pass that collects adverts, has Claude review them and adds the good ones. `config.toml` is your settings file.

<a id="install-on-macos"></a>

## 🍎 Install on macOS

1. Install [Homebrew](https://brew.sh), then Python and Git. The `python3` that comes with macOS may be older than 3.12, which rolecrawl needs:

   ```sh
   brew install python git
   ```

2. Install Claude Code with its installer, then run `claude` once and sign in ([Claude Code's setup](https://code.claude.com/docs/en/setup)):

   ```sh
   curl -fsSL https://claude.ai/install.sh | bash
   ```

3. Install a browser to print CVs and cover letters, and poppler if you want the checks to read the PDFs' text. Chrome is tried first; Chromium and Edge in `/Applications` work too:

   ```sh
   brew install --cask google-chrome
   brew install poppler
   ```

4. Get rolecrawl. Clone it, as in the README's [quick start](../README.md#quick-start), or install it with pipx:

   ```sh
   brew install pipx
   pipx ensurepath
   pipx install rolecrawl
   ```

   After `pipx ensurepath`, open a new terminal, so `rolecrawl` is found.
5. Run the setup, then carry on from step 3 of the quick start: `./rolecrawl init` in a clone, or `rolecrawl init` with pipx.

`./rolecrawl schedule` writes a LaunchAgent, which macOS lists under Login Items ([Schedule it on macOS](#schedule-it-on-macos)). Desktop alerts need nothing more.

<a id="install-on-windows"></a>

## 🪟 Install on Windows

rolecrawl runs on Windows, but developing it there is not supported. Install it with pipx, which gives you a `rolecrawl` command. Run these in PowerShell.

1. Install Python and Git. Then close PowerShell and open it again, so both are found:

   ```powershell
   winget install Python.Python.3.15 Git.Git
   ```

2. Install pipx ([pipx's own steps](https://pipx.pypa.io/stable/how-to/install-pipx.html)). Then close PowerShell and open it again:

   ```powershell
   py -m pip install --user pipx
   py -m pipx ensurepath
   ```

3. Install rolecrawl:

   ```powershell
   pipx install rolecrawl
   ```

4. Install Claude Code with its Windows installer, which gives `claude.exe`. Then run `claude` once and sign in ([Claude Code's setup](https://code.claude.com/docs/en/setup)):

   ```powershell
   irm https://claude.ai/install.ps1 | iex
   ```

   rolecrawl refuses an npm install's `claude.cmd`, because Windows would read its arguments by shell rules.
5. Install a browser to print CVs and cover letters. Chrome is tried first, then Chromium, then the Edge that comes with Windows:

   ```powershell
   winget install Google.Chrome
   ```

   poppler is optional: `scoop install poppler`, or `conda install -c conda-forge poppler`. Without it, the checks read the HTML, and whether a program could read your CV is not checked ([Where the text comes from](application-rules.md#where-the-text-comes-from)).
6. Run the setup, then carry on from step 3 of the README's [quick start](../README.md#quick-start), typing `rolecrawl` for `./rolecrawl`:

   ```powershell
   rolecrawl init
   ```

What to know:

| | On Windows |
|---|---|
| Your files | Settings in `%APPDATA%\rolecrawl\`, everything else in `%LOCALAPPDATA%\rolecrawl\` ([Where your files live](reference.md#where-your-files-live)) |
| Daily runs | `rolecrawl schedule` registers a Task Scheduler task ([Schedule it on Windows](#schedule-it-on-windows)) |
| Alerts | No desktop alerts: set `notify_url` ([Alerts](alerts.md)) |
| The key file | Keep it in your own `%APPDATA%\rolecrawl\` folder, never a shared or synced one. Windows has no `chmod 600` ([The key file](reference.md#the-key-file)) |
| From a clone instead | `git clone https://github.com/sgarciagallego/rolecrawl.git`, then `python rolecrawl <command>` in its folder. Its messages name commands the same way. If `python` is not found, or opens the Microsoft Store, type `py rolecrawl` instead. pipx is the recommended install |

<a id="tested-on"></a>

## 🧪 Tested on

Linux is tested in CI on every change, and by hand. macOS and Windows are tested in CI only. CI is the project's set of automatic checks. GitHub often has no Mac free, so a change may merge before its tests have run there. This is what CI proves, and what is still to be tried on a real machine. If you use rolecrawl on a Mac or a Windows machine, please [report](https://github.com/sgarciagallego/rolecrawl/issues) what works and what fails. When someone confirms an item on a real machine, it leaves the last column. It goes in the list under the table, with who tried it and when.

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
- **Disk:** each run's adverts (about 350 MB) and discards are deleted after `keep_run_files_days`. The AI's verdicts (`~/.local/share/rolecrawl/reviews/<date>_reviewed.json`) are kept, because calibration reads them all. What rolecrawl takes away waits in [the bin](applications.md#the-bin) for `keep_binned_days`, and is deleted after that.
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
| What it runs | `pythonw.exe -m rolecrawl watch --runs`, from the same Python folder as `rolecrawl`. The watcher opens no window. A program a run starts, such as Claude Code, may still show one briefly |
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

`./rolecrawl init` moves everything older versions kept elsewhere. It shows what it will do, and asks, before it moves anything:

| Older versions | What `./rolecrawl init` does |
|---|---|
| Settings in `config.json`, in the project folder | Moves them into `config.toml`, adds the comments, and keeps the old file as `config.json.<date>-<time>.bak` |
| Data in the project's `state/` and `runs/` folders | Moves each file to the folders in [Where your files live](reference.md#where-your-files-live). A file it would write over stays where it is, for you to sort out |
| Before version 3, folders named `agentic-job-scout`, such as `~/.config/agentic-job-scout/` | Renames them. Where a `rolecrawl` folder already exists, the files move across one by one. Any it already has stay in the old folder for you to sort out. It also replaces the old systemd timer, and keeps your schedule on if it was on. It keeps a copy of any unit file you had edited |
| Before version 4, `Research` and `Application Documents` notes, and the `skills_fit`, `remote` and `mission` properties | Converts each role to `Company` and `Application` notes, and `skills`, `location` and `values`, after copying the Roles folder to `backups/` in your data folder. Anything you wrote in an `Index` under "My notes" is kept. Roles reviewed before `values` existed keep it empty |
| Before version 5, the status Generate | Renames it To draft in each role's `Index` at Generate, and nothing else in the note. It writes the tracker's views again with the new column. It copies the Roles folder and the views to `backups/` in your data folder first. A card you move while it runs stays where you put it |
| Earlier drafts in `.earlier-drafts`, a hidden folder in a role's documents | Offers to move them to [the bin](applications.md#the-bin), where their 30 days start that day. Those of an archived role, or one you applied for, go to `Earlier documents` in its folder, which nothing deletes. So does any page or PDF that does not have [the name a draft gives](reference.md#in-your-vault). Until you agree they stay where they are, and no command waits for it |
| Role notes in the older one-file layout | Offers to move each into a folder of its own. To do it yourself, run `./rolecrawl migrate` to see what would move, then `./rolecrawl migrate --apply`. It copies the Roles folder to `backups/` in your data folder first |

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

1. If the vault syncs, wait until it has finished. On a device that is behind, a card can still be in the column it was in before. `init` gives that old copy a new time, so [the watcher takes it for your move](how-it-works.md#how-the-watcher-tells-that-you-moved-a-card-back). The role's CV and cover letter then go to the bin, for 30 days.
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
   | With uv | `uv tool install rolecrawl==4.3.3`. After that, `uv tool upgrade` stays at that version, so `uv tool install rolecrawl@latest` gets the newest again. If you use the API, end each of these with `--with 'anthropic>=2'` |
   | On a server, from a published image | Set `ROLECRAWL_IMAGE=ghcr.io/sgarciagallego/rolecrawl:4.3.3` in `.env`, with `-claude-code` on the end for a Claude subscription. Then `docker compose pull`. There are images for 4.3.0, and from 4.3.2 on |
   | On a server that builds its own image, as it must when `PUID` is not 1000 | `git -C src checkout v4.3.3`, then `docker compose build` |

   Going from 5.1.0 or later to an earlier version, first rename `Tracker.base` to `Job search tracker.base` in Obsidian. An earlier version knows only that name, so it would write the board again beside yours. Its runs also write `Calibration.md` again.

5. Write the older tracker views with `./rolecrawl tracker`. On a server, run `docker compose run --rm rolecrawl tracker`. If it stops and lists settings as "not a setting", delete those lines from `config.toml` and run it again. Versions up to 5.14.0 do not know `ai_provider`. If yours says `ai_provider = "anthropic"`, put `claude_backend = "api"` in its place, or the older version asks Claude Code.
6. Start the services with `./rolecrawl schedule`. On a server, run `docker compose up -d`.

An older version may know only `why_not`. Your reasons under `dealbreaker` stay in the notes, but its tracker and its `calibrate` leave them out.

To update again later, first run `git switch main` in a clone, or `git -C src switch main` on a server that builds. With a published image, set `ROLECRAWL_IMAGE` to the newer version. Then follow [Upgrade](#upgrade), or [Updating](deployment.md#updating) on a server, and run `init` again.

#### Put back the older Roles folder

Before `init` renames Generate, it copies the Roles folder to `backups/rename-statuses-<date>-<time>/` in your data folder. Putting that copy back loses every role and change since the update. Later runs skip those adverts as already seen.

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

1. Get the code, as in the README's [quick start](../README.md#quick-start), but skip running the setup.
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

`ai_provider` in `config.toml` says which AI does the work. `claude-code` is the default: Claude through Claude Code, on your Claude plan. `anthropic` is Claude through the Anthropic API, paid by use. To move to `anthropic`:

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

To use it for one step only, leave `ai_provider` as it is in step 3. Set `research_provider` for company research, or `draft_provider` for CVs and letters.

If you named a model, check that the AI you move to has it. Both of these are Claude, so any model you set stays as it is. An empty `review_model` follows the AI by itself.

An older file says `claude_backend = "api"` in place of `ai_provider = "anthropic"`. It means the same, and you never have to change it.

To go back, set `ai_provider = "claude-code"`. Run `claude` once and sign in, then run `./rolecrawl schedule`. The key can stay where it is, as rolecrawl never passes it to Claude Code. If `ANTHROPIC_BASE_URL` or `ANTHROPIC_CUSTOM_HEADERS` is set too, rolecrawl leaves those out as well. So remove the key if Claude Code should use that gateway. [The key file](reference.md#the-key-file) says what Claude Code then uses, and what this does not cover. `./rolecrawl init` reminds you that the key is set. [How Claude reviews](configuration.md#how-claude-reviews) has the settings, and [Spend](how-it-works.md#spend) how the budget works.

<a id="look-for-contract-part-time-or-internship-work"></a>

## 💼 Look for contract, part-time or internship work

rolecrawl looks for permanent work until you say otherwise.

1. In `config.toml`, list every kind you would take:

   ```toml
   employment_types = ["permanent", "contract"]
   ```

2. Run `./rolecrawl init`. It names each entry that still leaves out a kind you accept, such as `contract*` in `title_exclude`. It offers to take the entry out when it says nothing else. Without a yes, the entry stays and still drops adverts.
3. Run `./rolecrawl run`. Adverts a rule dropped before are read again if they are still open. One that Claude has already left out is reviewed again only if its text changes.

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

`locations_ok` is no way round this. It replaces the whole list of places instead of adding to it, and Claude is still told that you live in `country`.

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

`--text -` reads the text from stdin instead. At a terminal, it says what to paste and how to end it. To see what a run's rules make of an advert first, without asking Claude, add `--dry-run`. To add several, list their links, or put them in a file, one a line, and run `./rolecrawl add - < adverts.txt`.

Each advert you add costs one review and one light research by Claude. `max_reviews_per_run` and `max_research_per_run` cap runs only, so they never stop an add. `max_calls_per_day` still applies, and with an AI paid by use `monthly_budget` too. The command's options and outcomes are in [Reference](reference.md#adding-an-advert-by-hand), and what it does in [How it works](how-it-works.md#adverts-you-add-by-hand).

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

- **The role is added.** It appears under Shortlisted, or under To draft if you ticked the box. The card you made is set to Added, with a link to the role in `added`, and leaves the board. A minute later it goes to [the bin](applications.md#the-bin), and the Log in the role's `Application` note says where. If the tracker had the role already, the link points at that one. An archived role stays in `Archive/`, off the board: `./rolecrawl restore "<Company>"` brings it back.
- **It fails.** The card moves to **Add failed**, and `why_failed` says why. An alert says so too. Fix what it says, such as the link, or paste the advert's text into the body. Then move the card back to To add to try again, by dragging it or in [its properties](applications.md#move-a-card-without-dragging).

Some cards stay at Added in the tracker's `Roles/` folder, beside the role folders. An earlier version left every card there, and those are never moved. Nor is one that [you changed, or that is not certain to be done with](how-it-works.md#a-card-once-its-role-is-there). Delete them whenever you like. To find them, search the vault for `status: Added`.

When Claude is out of reach, or a check before work stops, the card stays in To add and is tried again later. [What the watcher does](reference.md#what-the-watcher-does) lists each case.

<a id="review-a-role-again"></a>

## 🔁 Review a role again

A run never reviews an advert twice, unless [the advert is edited](how-it-works.md#edited-adverts). To have one reviewed again, for example after changing your evidence, add it yourself:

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

<a id="read-a-crash-report"></a>

## 💥 Read a crash report

When a command stops with "That's a bug, not something you did", it has written a crash report. The message names the file, `~/.local/state/rolecrawl/logs/crash-<date>-<time>.log`.

1. Open the file. The first line is the command and the version. The rest is the traceback: the chain of calls that led to the fault, with the last line naming it.
2. Check it for anything personal, such as a file path with your name, and replace that with `<removed>`.
3. Report it with the bug report form, at the [issues page](https://github.com/sgarciagallego/rolecrawl/issues), pasting the file's contents.

To see the traceback on screen instead of in a file, run the command again with `ROLECRAWL_DEBUG=1` in front: `ROLECRAWL_DEBUG=1 ./rolecrawl run`.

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

   Keep or delete each one yourself. If you made an API key for rolecrawl, delete it in the Claude Console too.
5. If you're done with your data too, delete `~/.config/rolecrawl/`, `~/.local/share/rolecrawl/`, `~/.local/state/rolecrawl/` and `~/.cache/rolecrawl/`. On Windows, delete `%APPDATA%\rolecrawl\` and `%LOCALAPPDATA%\rolecrawl\`. Back them up first if you might come back.
6. In your vault, the tracker folder, its notes and `.obsidian/snippets/job-tracker.css` stay until you delete them. The role properties stay listed in Obsidian's property types, which does no harm.

<a id="fixing-it"></a>

## 🛟 Fixing it

Start with `./rolecrawl status`. It says what needs you and how to put it right.

Then search this page for a few words of the message you see. Where a message names a file, a number or a role, the table shows "…".

| Problem | What to check |
|---|---|
| On Windows, `python` opens the Microsoft Store, or says Python was not found | Windows has a `python` of its own that leads to the Store. Install Python as in [Install on Windows](#install-on-windows), and type `py` where this page says `python` |
| A run stops with "config.toml needs fixing" | Fix each setting it lists; [Configuration](configuration.md) says what each one takes. `./rolecrawl init` checks it again without running. A command's `--help` still works while the file has mistakes. Off a terminal, as in a log or the journal, it names only the settings, never your values. Run `./rolecrawl init` at a terminal to see what is wrong with each. A watcher that is running keeps the settings from before until then |
| "There's no command …", "Did you mean …?" | A mistyped command or option, or a word that other tools use. Do what the message says, or see `./rolecrawl --help` |
| "rolecrawl is not set up here yet", after "There's no command …" | The answer needs your settings, and there is no `config.toml` yet. Run `./rolecrawl init`, which makes one. If you have one, rolecrawl looks elsewhere: see [Where your files live](reference.md#where-your-files-live) |
| "… needs fixing first", after "There's no command …" | The answer needs your settings, and the file it names has a mistake. Run `./rolecrawl init`, which says what is wrong |
| "--apply and --dry-run ask for opposite things: use one" | `migrate` was given both. Use `--dry-run` to preview, or `--apply` to move the notes |
| Setup keeps asking the same question | It could not read all of the answer, and the line above the question says why, with an example. A salary is for a year, such as `60000`, `60k` or `3.5 LPA`, and the lowest figure of a range counts. A folder is a full path, or one already in your home folder, such as `Documents/Notes` |
| "Nothing was changed. Your answers are kept" | Setup ended before it wrote `config.toml`. You stopped it, or the message after this one says what did. Run the command it names: it goes on where it was, as it does after you close the terminal halfway. To start afresh, delete `init_answers.json` in your state folder first |
| "… roles need a place you could get to" | `config.toml` takes hybrid or on-site roles, and names no town for them. `init --defaults` asks nobody, so it stops. Add `commutable` as the message shows, or run `./rolecrawl init` at a terminal |
| "… is not an HTML file, which drafting needs", or "… is a folder, not Evidence.md itself" | Correct the setting in `config.toml`, then run `./rolecrawl init` again. `master_cv` is a file whose name ends in `.html`, and `evidence_file` a Markdown file |
| "… cannot be written to, so rolecrawl cannot save there" | One of rolecrawl's own folders belongs to another user, or is read-only. `ls -ld` on it shows its owner. An earlier command run with `sudo` can cause it. In a container, see [Folders](deployment.md#folders) |
| `./rolecrawl schedule --show` says the timer is installed but not started | Nothing runs until it is started. Run `./rolecrawl schedule` again, and read what systemd answers |
| `./rolecrawl schedule --show` says "systemd did not answer" | There is no login session to ask, as under `su` or in cron. Run it from a terminal you logged in to as yourself |
| `./rolecrawl schedule --show` says "Scheduled runs are paused" | The watcher that is running was started without `--runs`, so it acts on cards and starts no run. In a container, see [Pause the daily runs](deployment.md#pause-the-daily-runs). On macOS and Windows, stop the `rolecrawl watch` you started yourself, then run `./rolecrawl schedule` |
| `./rolecrawl schedule --show` says "Whether scheduled runs are on is not known" | The watcher has not recorded whether it starts the runs. One that an older version started never does. Restart the watcher with the command it gives, and ask again after a minute |
| `./rolecrawl schedule --show` says "The watcher is not answering" | In the last two minutes, the watcher has not read every card, or could not write down that it did. It may have stopped, a card's note cannot be read, or the disk is full. The vault can also be away, or impossible to read or write to. The end of `watch.log` says which. A full disk can keep that line out of the log, so look at the free space too |
| "Your crontab runs rolecrawl too, so each run would happen twice" | A cron line still runs rolecrawl as well as the schedule. Remove it with `crontab -e`: the systemd timer starts the runs now, or on macOS the LaunchAgent's watcher |
| "systemd refused part of the schedule", or "systemd did not turn off …" | systemd would not take a step of `./rolecrawl schedule`, so the runs or the watcher may not be as you asked. The reason is in systemd's own words, in the warnings or the brackets. "Failed to connect to … bus" means there is no login session to use: log in as yourself, without `sudo` or `su`. Then run the command again. `./rolecrawl init` says the same and carries on |
| "Task Scheduler did not register rolecrawl\watch" | Windows refused the task. The warning before it gives the reason from `schtasks`. Nothing was changed. Run `rolecrawl schedule` again from your own account, at a terminal you opened yourself |
| "Task Scheduler registered rolecrawl\watch but did not start it" | The watcher starts when you next log on, and until then nothing watches the board. The warning before it gives the reason. Run `rolecrawl schedule` again to start it now |
| "Task Scheduler did not delete rolecrawl\watch, so it still starts at logon" | `rolecrawl schedule --off` ended the watcher, and Windows refused to delete the task. Run the `schtasks /delete` command the message gives |
| "… pythonw.exe is missing, and the task needs it to run without a window" | The Python that runs rolecrawl has no `pythonw.exe` beside it. Install Python from python.org, which includes it, then run `rolecrawl schedule` again |
| "launchd did not stop the watcher …" | `./rolecrawl schedule --off` deleted the LaunchAgent's file, and macOS kept the watcher running. Run the `launchctl bootout` command the message gives, or log out |
| "launchd did not load …" | macOS refused the LaunchAgent. The warning before it gives launchctl's reason. Run `./rolecrawl schedule` at the Mac you are logged in at, never over SSH. If rolecrawl is turned off under System Settings, General, Login Items, turn it on first. `./rolecrawl init` says the same and carries on |
| "… can be read by other users: run chmod 600 …" | The key file or your `secrets_file` is readable by others on this machine. Run the `chmod` it gives. The command carries on meanwhile |
| "…/env: rolecrawl skipped line …, which sets a name it ignores" | That line of the key file names a variable rolecrawl never takes from it. Only `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` and `CLAUDE_CODE_OAUTH_TOKEN` are read. Export any other one in your shell instead ([The key file](reference.md#the-key-file)) |
| "…/env: rolecrawl skipped line …, which is not NAME=value" | That line of the key file has no `=`, or starts with something other than a name, such as `export`. Write it as `ANTHROPIC_API_KEY=<your key>`. The message gives the line's number, never its text |
| "…/env could not be read as UTF-8 text" | The key file is unreadable, or saved in another encoding. Save it again as UTF-8, readable by you (`chmod 600` on Linux and macOS) |
| "… characters long, over Windows' limit of 260" | On Windows, a role's folder or a document would have a path too long for Windows. Move the vault, or `documents_dir`, to a shorter path. Or turn on long paths: choose Disable path length limit in the Python installer. A run still writes the other roles, and tries this one again next time. A card goes to Add failed with "The role's folder would have a path too long for Windows", and the watcher's log gives the path |
| "rolecrawl cannot tell where to keep its files" | On Windows, `APPDATA` or `LOCALAPPDATA` is unset or relative, and so is your profile folder. Set the variable it names to a full path, such as `C:\Users\<you>\AppData\Local` ([Where your files live](reference.md#where-your-files-live)) |
| "…: not a setting" for a setting you never misspelt | A newer version wrote your `config.toml`. Update rolecrawl, or see [Go back to an older version](#go-back-to-an-older-version) |
| "Your settings are still in …/config.json" | An older version's settings. Run `./rolecrawl init` to move them |
| "Your settings or data are still in the project's state/ and runs/ folders", or "in the folders named agentic-job-scout" | Run `./rolecrawl init`. It shows where each file goes and asks first. See [Upgrading from an older version](#upgrading-from-an-older-version) |
| "Your role notes use an older layout" | Run `./rolecrawl init`. It backs up the Roles folder, then converts the notes |
| "role notes in … use the older one-file layout" | Run `./rolecrawl migrate` to see what would move, then `./rolecrawl migrate --apply` |
| "country … is unknown", or "currency … is unknown" | Use a name from the list the message gives, in `country` or `currency` in `config.toml`. To add a country, see [Reference lists](customising.md#reference-lists) |
| `./rolecrawl add` says "The link is not a web link" | Give the whole link, starting with `https://` or `http://` |
| `./rolecrawl add` says "to a site rolecrawl never reads" | LinkedIn, Indeed, Glassdoor and Levels.fyi ban automated reading. Save the advert's text to a file and add it with `--text` |
| `./rolecrawl add` says "The site's robots.txt turns rolecrawl away, or could not be read" | The site, or one its link redirects to, asks automated readers to stay away, answered with an error, or gave no answer. So rolecrawl left it alone. Try again later, or add the advert with `--text` |
| "The site could not be reached. Check your internet connection and the link" | No connection was made to the site, or to one its link redirects to. If the page opens in your browser, `./rolecrawl add` takes the advert's text with `--text`, and a card takes it below its properties. If it does not open there either, mend the link or the connection, then try again |
| `./rolecrawl add` says "The link is too long, so the page was not read" | The address has over 2,000 characters after the site's name, too many to compare with the site's robots.txt. Remove its tracking part (what follows the `?`), if the page opens without it. If not, add the advert with `--text` |
| `./rolecrawl add` says "The link leads to a private or local network address, so it was not read" | rolecrawl reads only public addresses, never one on your computer or home network. The link, or a page it redirects to, is on one. Check the link. If it is right, save the advert's text to a file and add it with `--text` |
| `./rolecrawl add` says "The page gave no answer, or an error" | Check the link in a browser. If it opens there, save its text and add it with `--text` |
| `./rolecrawl add` says "no advert on it matched the link" | The page has no job advert rolecrawl can read. Give the advert's own page, or add it with `--text` |
| `./rolecrawl add` says "The text given holds no words" | The text you gave is empty, or holds only spaces or marks such as `##` and `***`. Put the advert's title on the first line and its text below |
| `./rolecrawl add` says "Claude's review of the advert failed" | The review gave no answer this time. Run the same command again later. Nothing was remembered for that advert |
| `./rolecrawl add` says "Stopped: …" and lists links as `skipped` | Claude was out of reach: not signed in, a usage limit, out of credit, `monthly_budget` or the day's `max_calls_per_day` reached. Fix what the message names, then add the `failed` and `skipped` links again |
| `./rolecrawl add` says "… adverts could not be added" | Some links failed, and the lines above say why for each. The rest were added. Running the command again marks those as `already tracked` |
| `./rolecrawl add` says "a run would have left … out" | The role was added anyway, unless you used `--dry-run`. Each rule and threshold names the setting behind it, and the entry that matched. Change those if a run should keep roles like this one. "Closed to people where you live" names none, as no setting changes that. The `Index` note has the same under "Before you apply" |
| `./rolecrawl add` says "is already tracked" | The tracker has that role already, so nothing was written. An archived one comes back with `./rolecrawl restore "<Company>"` |
| `./rolecrawl add` stops with "give - once" | `-` reads the links from stdin, which can be read only once. Give `-` a single time |
| `./rolecrawl add` stops with "no links were given" | Everything read from stdin was blank lines or lines starting with `#`. Check the file you sent it |
| `./rolecrawl add` stops with "--text …: no file there, or it cannot be read" | Check the path given to `--text`, and that the file is yours to read |
| `./rolecrawl add` says "Your board has no To add column yet" | Your tracker's views are from an older version. Run `./rolecrawl tracker` to rewrite them, or accept the offer in `./rolecrawl init` |
| You added a card with the plus on To add and it never appears | The board needs this version's views. Run `./rolecrawl tracker`, then reopen the base |
| A card stays in To add | The watcher waits until a card has been unchanged for 30 seconds. Check it is running, as for a card in To draft below. If drafting or adding is waiting, an alert said why. Every 30 minutes the watcher asks Claude a short question, and the card is added once that is answered. For the day's limit of calls, that is after midnight |
| A card is in Add failed with "Paste the advert's link into Advert link" | Paste the advert's link into **Advert link**, then [move the card back](applications.md#move-a-card-without-dragging) to To add |
| A card is in Add failed, and `why_failed` asks for the advert's text | rolecrawl could not read the page. Paste the advert's text into the card's body, title first, then move the card back to To add |
| `./rolecrawl add`, or a card in Add failed, says "The tracker has a role with this company and title already" | You pasted text without giving the employer's name, so the advert is known by its link's host. If it is the role the message links to, there is nothing to do. If not, give the employer's name with `--company`, or as the card's title, and add it again |
| A card is in Add failed with "Something in rolecrawl went wrong", "A check stopped it" or, from before an update, "Something unexpected stopped it" | The watcher's log is `watch.log`, in the `logs` folder of [your state folder](reference.md#where-your-files-live). On Linux, `journalctl --user -u rolecrawl-watch.service -n 50` shows its end too. A card with the older words does not say what to do: move it back to To add. If it fails again, report it as a bug |
| A card is in Add failed with "The watcher stopped after Claude's review" | The watcher was stopped, or the computer turned off, while the card was being added. If the role is on your board, delete the card. If not, move it back to To add: Claude reviews it again |
| A card is in Add failed with another reason | `why_failed` gives the same reason `./rolecrawl add` would. Find it in the rows above, fix it, then move the card back to To add |
| "Adding is waiting" alert | Claude is out of reach, or a check before work stopped, such as role notes in an older layout or an unfilled `Evidence.md`. The alert gives the reason. Fix that, and cards in To add are added within 30 minutes |
| A card is in Add failed with "Another rolecrawl process held the shared files for too long" | The card met a busy lock three times in a row. Look for a run that has hung, with `pgrep -af rolecrawl` on Linux and macOS, or `Get-Process python*` in PowerShell on Windows, and stop it. Keep the state folder on a local disk, not a network drive. Then move the card back to To add |
| `./rolecrawl add`, or a card in Add failed, says "The tracker has a role with this link already, and the text you gave differs from its advert" | One page can list several adverts. If you gave another one, give its own link, and add it again. If it has none, put `#` and a word after the page's link, such as `https://example.com/careers#designer`. The same advert can also read differently on a web page, with other words round it. Then the role is there already. Delete the card, if you used one |
| A card is in Add failed with "An advert with this link was added before" | You deleted the role it became. If you want that role again, move the card to To add once more: Claude reviews the advert again. If a sync tool brought the card back, delete it |
| Cards set to Added are in `Roles/` | A card goes to [the bin](applications.md#the-bin) a minute after its role is added, while the watcher runs. Those that an earlier version left there stay, and so does [a card you changed](how-it-works.md#a-card-once-its-role-is-there). Delete them whenever you like |
| The Log says that your card "could not be moved to the bin yet" | The line says why. The disk is full, or the note is open in another program. With "documents_dir … is not there, or its drive is not", connect the drive, or make the folder again. The card stays at Added until then, and rolecrawl tries again every minute |
| "Your vault still uses a status this version renamed" | Your vault has not been moved to 5.0.0 yet: the tracker's views, or a role's `Index`, still name Generate, which 5.0.0 renamed To draft. Run `./rolecrawl init`: it backs up the Roles folder and the tracker's views, asks, then renames it. See [Upgrade](#upgrade) |
| `Status.md` says the watcher is waiting for `./rolecrawl init` | Role notes need converting, or a status needs renaming, before the watcher acts on a card. Run `./rolecrawl init`. The watcher carries on by itself within a minute |
| `./rolecrawl watch --once` stops with "Run … init to rename the Generate column to To draft" or "… to convert your role notes to the current layout" | `init` has work to do first. Run `./rolecrawl init`, then the watcher again |
| `./rolecrawl init` says it left a role as it is | You moved that card while `init` renamed the statuses, so it stays where you put it |
| `./rolecrawl init` says "A card reached an old status while this ran" | Another device set a card to Generate before it synced the new views of the board. The watcher renames it, or run `./rolecrawl init` again |
| A card shows under Generate, outside the board's columns, or the watcher's log says a role "was at Generate, from a device that has not synced the board since the update" | A device with the views from before 5.0.0 moved it. The board has no Generate column now, so the card sits apart under that name until the watcher renames it To draft, within seconds. Let that device sync |
| `./rolecrawl init` or `tracker` says a base file "is not used" | You have both `Tracker.base` and `Job search tracker.base`. The first is the tracker. Delete the other in Obsidian if you do not want it |
| `./rolecrawl init` says the tracker "cannot be read now, so it is left as it is" | The file moved or could not be opened while the question about its labels waited. Check that it is there, then run it again |
| `./rolecrawl init` says it left notes "as before" | They changed a moment ago, moved, or belong to a role being drafted. Or a run kept the shared files busy for a minute. Or `cards.json` in your state folder could not be saved, as on a full disk. So they are as they were. Run it again later |
| `./rolecrawl init` says `Tracker.base` "could not be changed, and still names why_not" | The reason follows it, such as a file you may not write or one that another program holds. Your notes have changed, and nothing is lost. Put that right, then run `./rolecrawl init` again |
| `./rolecrawl init` stops with "… of your notes … only in the cloud" | You said yes to changing older notes, and it changes them only once they are all downloaded. Keep the vault downloaded, then run it again, or say no to carry on without it |
| `./rolecrawl init` stops with "A folder for the copies could not be made", "could not be copied to the backups folder" or "could not be written" | The disk is full, over its quota or failing. No further note was changed. If it says the text could not be put back, copy the file it names over the note. Free some space, then run it again |
| The board is empty, or `./rolecrawl init` or `tracker` says it shows the roles in another folder | You renamed the tracker's folder, or one above it. See [Rename or move the tracker folder](#rename-or-move-the-tracker-folder) |
| `./rolecrawl init` says it no longer updates `Calibration.md` | Runs wrote it before 5.1.0. rolecrawl never touches yours: delete it when you like |
| `./rolecrawl init` says the tracker's file holds the views of an earlier version, or differs from this version's | An update changed them, or you did ([Get the newer tracker views](#get-the-newer-tracker-views)). A copy of the old views, CSS snippet and `types.json` is kept in `~/.local/share/rolecrawl/backups/` |
| `./rolecrawl init` says the tracker's file "changed during the question" | You or a sync tool edited it before you answered, so it was left as it is. Run `init` again |
| `./rolecrawl init` says `job-tracker.css` holds the colours of an earlier version | Say yes to write this version's. You are asked only when you have not changed that file |
| `./rolecrawl init` says `job-tracker.css` "could not be read or written" | The reason follows it, such as a full disk or a file you may not write. Put that right, then run `./rolecrawl init` again |
| `./rolecrawl tracker` or `init` says it left `job-tracker.css` as it is | You changed that file in the vault, or it cannot be read, so it stays. For this version's colours, delete it and run `./rolecrawl tracker` again |
| `./rolecrawl tracker` or `init` says "You had changed job-tracker.css in the vault" | It was replaced, and the message names the folder with a copy of yours. To keep such a change, make it in [your own copy of the template](customising.md#change-a-file-for-yourself) |
| `./rolecrawl tracker` stops with "types.json is damaged, so nothing was written" | The file that holds the type of each property in your vault cannot be read. Put back a copy of it: from `backups/` in `~/.local/share/rolecrawl/`, your sync tool's history or a backup. With no copy, delete it, and set the types of your own properties again in Obsidian. Then run it again |
| `./rolecrawl add` stops with "the text is over 50 MB" | The file given to `--text` is too big to be an advert. Save only the advert's own text |
| `./rolecrawl add` stops with "--text describes one advert", or "--text and --company describe one advert" | Give `--text` and `--company` with one link, typed on the command line rather than read with `-` |
| "Another part of rolecrawl … kept its shared files busy for 60 seconds" | If it keeps happening, look for a stuck `rolecrawl` process, and keep the state folder on a local disk ([Shared files and the lock](how-it-works.md#shared-files-and-the-lock)) |
| "… is already being drafted, by the watcher or another command" | A draft of that role is still going on this computer. Wait until its card leaves Drafting |
| "… is being researched again" | You [moved the card back](applications.md#moving-a-card-back) to To add. A draft now would use the old research, and research of your own would be replaced. Wait until the card has left Adding, or until the Log says how it ended, then run the command again. The watcher has to be running for it to end |
| "evidence_file in config.toml names …, and there's no file there" | Point `evidence_file` at your `Evidence.md`, or run `./rolecrawl init` to create one to fill in |
| `./rolecrawl calibrate` stops with "There's no tracker at …" | Check `vault` and `tracker_folder` in `config.toml`. If they're right, `./rolecrawl tracker` makes the tracker there |
| "… still has … of the template's placeholders in square brackets" | Replace the template's `[placeholders]` in `Evidence.md` with your own facts, as every advert is rated against this file. Or [start it from your CV](reference.md#commands) with `./rolecrawl init --from <your CV>` |
| "… cannot be read", "… is not JSON" or "… is not a list of adverts" | The file given to `./rolecrawl run --from` is missing, or holds something other than adverts rolecrawl saved. Give one of the `<date>_listings.json` files in the folder the message names. Nothing was changed |
| "No network after 10 minutes" | A scheduled run started while the computer was offline, and the network never came back. Nothing was changed, and the next run tries again |
| "No network: … gave no answer" | The computer was offline when you started the run, or started a preview. Check your connection, then run it again. Nothing was changed |
| "No advert came in: … gave no answer", or "Only … adverts came in: … gave no answer" | More than 80% of the job boards were silent, or no advert came in and some were. Check that other pages open. If they do, a firewall, a VPN or a DNS filter may block the job boards. A run changed nothing, and the next one reads the job feeds too if none was reached this time |
| "No advert came in, though every job board and feed answered" | None of your companies has an open advert today. Try again later, or run `./rolecrawl discover` to find more companies |
| "… no network connection to wait for" | An unattended run found no network connection at all, only loopback. That happens in a container with networking off, or a sandbox. Nothing was changed |
| No notification after a scheduled run, or nothing new on the board | A run that added no role sends nothing to `notify_url`. `./rolecrawl status` says when the last run was, why one stopped, and whether one was missed. The computer may have been off. The run happens when it wakes, on macOS and Windows the same day only. With cron it does not |
| "The run stopped" alert | The alert or `./rolecrawl status` says why. When neither does, the run was cut off: read the end of `pipeline.log` in the logs folder: `tail -50 ~/.local/state/rolecrawl/logs/pipeline.log` on Linux and macOS. "No network" or "gave no answer" means it changed nothing and tries again at the next run |
| "A note could not be finished" alert | rolecrawl was stopped while it wrote the note the alert names. The note was changed since, or is not there: moved, deleted or never made. Nothing was written over. Open the file in `~/.local/share/rolecrawl/backups/unfinished-notes/` that the alert names, copy what your note is missing, then delete that file |
| "… was being written when rolecrawl stopped, and cannot be finished yet" | The note cannot be read or written now, for the reason in brackets. Its text is safe. Put right what the reason names, such as the note's permissions, then run any command |
| "… has its full text now. If you deleted lines from its end since then, they are back" | A note that was cut off is whole again. Delete those lines again if you had. There is nothing else to do |
| "A run is already going on this computer, so this one stopped" | A scheduled run, or one in another terminal. `pipeline.log` shows how far it is. Run it again when it has ended |
| "A run started at … is still going, so no other run can start" | That run has gone on for more than 150 minutes. If `pipeline.log` still grows, wait. If not, end the process the message names: `kill` with its number on Linux and macOS, or Task Manager on Windows. In a container, restart the container |
| "… is not UTF-8 text, so links in it were left as they are" | `init` corrected the links in every other note. Save that note again as UTF-8, then correct its links to renamed role notes by hand |
| "The draft was cut off twice, so it is not tried again by itself" | Neither draft of that role came to its end. The watcher or the computer stopped, the vault went away, or a full disk or a sync tool refused the role's note. The end of `watch.log` says which. Mend that, then move the card to To draft |
| "Claude Code (the `claude` command) is missing where rolecrawl runs" | rolecrawl looked for `claude` on the `PATH` and in nvm's newest Node, and found neither. Install Claude Code, or set `ai_provider = "anthropic"` ([Switch to another AI](#switch-to-another-ai)). For a scheduled run, install it where that run's `PATH` reaches. `./rolecrawl init` looks for it the same way, and says the same |
| "Claude Code here is an npm install (claude.cmd)" | On Windows, rolecrawl refuses to start `claude.cmd` or `claude.bat`, because Windows would read its arguments by shell rules. Install Claude Code with its Windows installer, which gives `claude.exe`: `irm https://claude.ai/install.ps1 \| iex`. If you have both, put the folder with `claude.exe` first on your `PATH`. `rolecrawl init` checks for this too |
| "The Codex here is …, and rolecrawl needs … or later" | rolecrawl turns off every tool an AI's program has. It knows how to in that version and later ones, and starts none before it. Update the program, then try again. If it says that Codex "did not say which version it is", run `codex --version` to see why |
| "Codex no longer knows a switch that rolecrawl turns its tools off with" | A newer Codex changed the name of one of its tools. It was asked nothing, as an advert could then have used that tool. [Update rolecrawl](#upgrade). If that does not help, install the version of Codex that the message names |
| "Codex keeps your sign-in in the system keyring, where rolecrawl cannot use it" | Your own Codex is set to keep its sign-in there, and gives it to nothing that uses another settings folder. Add the line in the message to Codex's `config.toml`, then run `codex login` again. Your sign-in is then in a file, `auth.json`, that you alone can read. OpenAI says to treat it like a password |
| "This computer does not let rolecrawl link to your own Codex's sign-in" | Windows lets only some accounts make links. Sign in once more, for rolecrawl alone. In PowerShell, run `$env:CODEX_HOME = "<the folder in the message>"`, then `codex login`, and close that window |
| "Claude is signed out" | Run `claude` once in a terminal and sign in. With `anthropic`, check `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` in `~/.config/rolecrawl/env`, and your Console credit balance. Nothing was remembered as seen, so the next run covers the same adverts |
| "Claude cannot be reached from this computer" | Nothing answered at Claude's address. Check that the computer is online. A firewall, a proxy or a VPN can block it as well. Cards that wait go on by themselves, and the next run covers the same adverts |
| "The sign-in or key that is set up for Claude was refused" | Run `claude` once in a terminal, on the computer where rolecrawl runs. It says what refused it. It is often a sign-in that has run out at a cloud provider (AWS, Google Cloud or Microsoft Foundry) or at a company gateway. Renew it there, or ask the person who looks after it. With `anthropic`, look at your key in the Claude Console |
| "Claude Code could not renew its sign-in, as the disk with its settings folder is full" | Delete files you no longer need on that disk. The folder is `~/.claude`, unless you set `CLAUDE_CONFIG_DIR`. If the disk still has room, your own quota may be used up. Signing in again does not help, as the new sign-in could not be saved either. Cards that wait go on by themselves |
| "Claude does not accept your account for now" | Signing in again does not help: the account is on hold, or its organisation has turned this kind of access off. Run `claude` once in a terminal to see the whole message, or sign in there with another account. With `anthropic`, look at your organisation in the Claude Console |
| "Claude stopped the request, as the account is out of credit" | Add credit at the address the message gives. Cards that wait go on by themselves within 30 minutes, and the next run covers the same adverts |
| "Your Claude plan does not include this model without usage credits" | This does not reset. Turn usage credits on with `/usage-credits` in Claude Code. Or name another model in `config.toml`, as `review_model`, `draft_model` or `research_model`, then run `./rolecrawl schedule` again. A name that ends in `[1m]` asks for the long context, which some plans leave out |
| "Claude Code could not renew its sign-in, as another Claude Code was renewing it" | Two Claude Codes tried to renew it at the same moment. rolecrawl had already tried twice. Cards that wait go on by themselves. If it keeps happening, close the other Claude Code windows, or run `claude` once and sign in again |
| "Claude's usage limit is reached for now" | Your plan's session or weekly limit is used up. When Claude gave a time, the brackets say when it resets. There is nothing you need to do: cards that wait go on by themselves, and the next run after that covers the same adverts |
| "Claude stopped at a limit on spending" | A spend limit, your usage credits or your team's budget is used up. Raise it at the address the message gives. In an organisation, it is often an administrator who can. Some of these limits reset by themselves. Cards that wait then go on by themselves |
| "Claude's servers are taking fewer requests for now" | A short limit of Anthropic's own, which has nothing to do with your plan. Cards that wait go on by themselves. Start a run again in a few minutes, or leave it to the next one |
| "Claude, or a gateway on the way to it, takes no more requests for now" | Something between rolecrawl and Claude is limiting requests: Anthropic, or the provider, gateway or proxy your Claude Code goes through. Cards that wait go on by themselves. If it goes on, ask the person who looks after that gateway |
| "Claude has no model called …, or your account cannot use it" | The message names the setting that asks for it. Correct the name in `config.toml`, or remove the line to use rolecrawl's choice. When that choice is what your account cannot use, set the line to a model it can. [Settings](configuration.md) lists the names it takes |
| "The Claude Code here is too old for the model it was asked for" | Update Claude Code on the computer where rolecrawl runs, the way you installed it. Or name another model in `config.toml` |
| "The key in … has a space, a line break or another character that no key has" | The key was copied badly, often with a space or a quote at its end. Nothing was sent. Copy it again from the page you made it on. Give it a line of its own in [the key file](reference.md#the-key-file) |
| "The certificate of … could not be checked, so nothing was sent" | Python found no certificate it trusts for that address. The message says what to do on a Mac. On a company network, or behind an antivirus that reads what passes, ask for the certificate it uses and set `SSL_CERT_FILE` to it |
| "… answered with a redirect to …. rolecrawl did not follow it" | The AI's address sent rolecrawl to another one, where your key would have gone too. A sign-in page of a hotel or a company network does this. Sign in to that network, then run it again. If it goes on, update rolecrawl |
| '… does not take "max" for how much it thinks' | The model does not know that value of the effort setting. Give another in `review_effort`, `research_effort` or `draft_effort`, or remove the line to use the model's own |
| "… cannot search the web, so it researches nothing" | The model in `research_model` has no web search. With no `research_model`, it is the one in `review_model`. Set `research_model` to a model that can search. The message names one |
| "… did not take the list of sites that rolecrawl never reads, so it researches nothing" | The AI changed how it is told which sites to leave alone. rolecrawl researches with it no more, as it could read a site whose terms ban that. [Update rolecrawl](#upgrade), or name another AI in `research_provider` |
| "No company on OpenRouter runs … in the way rolecrawl asks" | rolecrawl asks only for companies that do not train on what you send, and that give the answer in the form it needs. None of them runs that model. Name another model, such as the one in the message |
| "… does not answer at …. Open its app", or "Start …" | The server with your own model is not running, or has another address. Start it as the message says. If it is on another computer or port, put its address in `ai_url`. In a container, `localhost` is the container itself |
| "… has too little room in … to read a whole question" | The model's context is smaller than a question of rolecrawl's, so a part would be left out. The message says how to make it larger. 32,768 tokens is enough for a review |
| "… does not know the kind of request that rolecrawl sends" | Something answered at that address, and it does not speak OpenAI's Responses protocol there. Look at the address in `ai_url`: it most often ends in `/v1`. If it is right, update the server |
| '"…" runs on the servers of Ollama, and not on this computer' | Ollama passes a model whose name ends in `cloud` on to its own servers. Nothing was sent. Name a model you have downloaded, as `ollama list` shows it |
| 'rolecrawl is set to use "anthropic", which needs a key, and ANTHROPIC_API_KEY is not set' | Neither that name nor `ANTHROPIC_AUTH_TOKEN` holds a key. Make one at the address the message gives. Put it in the key file, as [Switch to another AI](#switch-to-another-ai) shows, or export it. A scheduled run sees only the key file ([The key file](reference.md#the-key-file)) |
| 'rolecrawl is set to use "anthropic", which needs the anthropic package, and that is missing' | The Python that runs rolecrawl does not have the package. The message gives the command that adds it. In a clone, run rolecrawl with the virtual environment's Python from then on ([Switch to another AI](#switch-to-another-ai)) |
| "The anthropic package could not start" | Most often a proxy that the package cannot use is set in `HTTP_PROXY`, `HTTPS_PROXY` or `ALL_PROXY`. Correct that address, or unset it. The file that the message names has the package's own words, which can hold the proxy's password |
| 'review_model: "…" is a model of …, but ai_provider is "…"' | The model belongs to the AI you used before. Remove the line to use rolecrawl's choice for the new one, or name a model that it has. The message can name `research_model` or `draft_model` instead |
| 'claude_backend: not used, as ai_provider is "…"' | Your file has both settings, and they name different AIs. `ai_provider` counts. Remove the `claude_backend` line |
| "ai_url: no AI in use here takes an address" | An address was set for an AI that does not use one. rolecrawl stops, so that nothing goes to an AI you did not mean. Remove the line |
| "ai_url: it starts with http://, so your evidence would cross the internet unencrypted" | Change the address to one with `https://`. `http://` is only for a server on this computer or your own network |
| "… does no research on the web here. Name an AI that does in research_provider" | That AI cannot be kept off the sites rolecrawl never reads, or cannot search. Roles are added and drafted without research on the web. To have it, name another AI in `research_provider`. Everything else still goes to the AI in `ai_provider` |
| "You have an API key or token set, which Claude Code is not given. To use it with the Anthropic API, set ai_provider = "anthropic" in config.toml." | `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` is set, from the key file or your environment, and the AI is `claude-code`. rolecrawl never passes either to Claude Code. While either is set, it also leaves out `ANTHROPIC_BASE_URL` and `ANTHROPIC_CUSTOM_HEADERS`, so Claude Code stops going through that gateway. [The key file](reference.md#the-key-file) says what Claude Code then uses. To use an Anthropic API key, [switch to `anthropic`](#switch-to-another-ai). To use a gateway with Claude Code, remove the key or token. `./rolecrawl init` says it, and so does the "Claude is signed out" stop |
| "The research stopped, and no note was changed: …" | Claude was out of reach, or its answer was no use, for the reason given. Do what the reason says, or run the command again |
| "The disk is full, so this stopped" | The disk rolecrawl writes to has no room left, or you have used up your quota on it. Free some space, then run the command again. A run that nobody is watching sends this as an alert. A run that stops this way remembers what it reviewed, but for the roles it could not write. The next run reviews those again |
| "Stopped partway: 12 of 40 adverts were reviewed, and 2 roles added" | Claude went out of reach during the run, for the reason that follows. The roles found by then are in your tracker, and the adverts reviewed are not reviewed again. The next run reviews the rest |
| "None of the 40 adverts could be reviewed" | Every review failed, and the message says why and what to do. For the error behind it, open the day's `reviews/` file in the [data folder](reference.md#where-your-files-live). The next run covers the same adverts |
| "Stopped before any role was added" | Claude was out of reach: not signed in, a usage limit, out of credit, or `monthly_budget` or `max_calls_per_day` reached. The message says which. The next run covers the same adverts |
| "today's limit of 400 calls to the AI is reached" | The day's count of calls reached `max_calls_per_day`. Calls start again at midnight, local time. On an ordinary day, it points to a fault or a flood of cards. Look at the To add and To draft columns, and the logs. If your days are busier than that, raise `max_calls_per_day` in `config.toml`. The watcher starts drafting and adding again at its next look |
| "calls to the AI stopped: 3 calls could not be counted" | Another rolecrawl process held the shared files for minutes, so calls could not be counted against `max_calls_per_day`. Check for a run that has hung, and that the state folder is on a local disk. Then try again |
| "usage.json in the state folder cannot be read (…), so calls to the AI cannot be counted" | The file in your state folder is damaged. Move it aside, and a new one is started. The month's API total starts again from nothing |
| The log says "… never said what a question cost" | A question was sent, and the connection or the AI's server failed before its answer was whole. The AI may have billed it all the same. The month's total has the least it can have cost. For the true amount, look at the AI's own page of what you used |
| "… is not UTF-8 text, so it cannot be read" | Another program saved that note in another encoding, or the file is damaged. Open it in a text editor and save it again as UTF-8. Or put back an earlier copy, from your sync tool's history or a backup. Commands that read the note stop until then. The watcher sends an alert and handles every other card |
| "…_reviewed.json is damaged, so its verdicts are left out" | One day's file of Claude's verdicts could not be read. It was renamed to end in `.damaged`, and everything else carries on. You need to do nothing. Only the calibration report misses those verdicts |
| "Claude's answer did not have the form rolecrawl asked for" | The answer was empty, cut off, or had a part missing or wrong, and so was a second one. The message says what was wrong. An advert is reviewed again by the next run. For light research, the role is written without it. For a draft, move the card back to To draft to try again |
| "Claude declined to answer this one", "Claude stopped before it finished", "Claude took too long to answer", "Claude's servers had a fault" or "The connection to Claude was lost" | Only that one call failed, and the rest of the work went on. An advert is reviewed again by the next run, but for one that was [declined twice](how-it-works.md#when-a-review-fails). For a draft, move the card back to To draft to try again |
| "Claude reported an error that rolecrawl does not know" | What Claude said is in `ai-error.log`, in the [logs folder](reference.md#where-your-files-live). It holds the last such answer only. It can quote what Claude was sent, so read it before you show it to anyone. If it goes on, [report it](https://github.com/sgarciagallego/rolecrawl/issues) with the words that name the fault |
| "… was moved or archived while it was being researched", or "while it was drafted" | The role's folder left `Roles/` before the work ended, so its notes were left as they are. To finish it, restore the role with `./rolecrawl restore "<Company>"` and run the command again |
| "The drafts need fixing before they're sent", or an alert says "the draft did not pass its checks, or it stopped" | The role is in Draft failed. The end of its `Application` note's Log says which check failed; see the next rows |
| `watch.log` says "cannot write watch.alive, so the watcher seems not to answer" | The disk is full, or the logs folder cannot be written to. The line ends with the reason. The watcher keeps running, and writes the file again once it can. Free some space. You need not restart anything |
| `watch.log` says "cannot write Status.md; trying again within ten minutes" | The disk is full, another program holds the note, or it is not UTF-8 text. The line ends with the reason. The watcher goes on acting on cards, and the note says what it said before until it can be written. A vault that cannot be written to at all has the message in the next row |
| "Your vault is not …", "Your vault … cannot be read" or "… written to", or "The folder of your roles … is not …" | The message says what to check, and what came of the work under way. A command checks before it downloads, asks the AI or writes anything. The watcher says it once, acts on no card meanwhile, and goes on by itself when the vault is back. A run looks again after its downloads. When it stops there, the job feeds have been read, so a run in the next six hours leaves them out. The first one after that reads them again |
| `./rolecrawl init` asks "Make the tracker's folders there again, with no roles?" | rolecrawl has used your vault before, and now the vault or the folder of your roles is not there. Say no, and connect it first. Say yes only if you took the folders away yourself. With `--defaults` or `--force`, `init` stops instead |
| A card is in Add failed with "The vault went away three times in a row while this was added" | Its drive or its sync tool comes and goes. Mend that first, as each try can cost a review. Then move the card back to To add |
| Roles that a run added are not on the board, and the vault's drive or folder was away that day | An older version of rolecrawl made a new tracker folder in the vault's place, and wrote them there. If it was a drive, disconnect it and look in the folder it is mounted on. Move each role's folder into your vault's `Roles/`. Then delete the tracker folder left there, as it would pass for your vault. If you find none, `./rolecrawl add <link>` adds a role again. That day's file in `reviews/`, in your data folder, has the links |
| `watch.log` says "a look at the board failed; trying again" | The lines under it give the reason. It is logged once, however long it lasts. The watcher looks again every two seconds, and goes on by itself once a look works |
| `watch.log` says "cannot check the draft of … that you edited; trying again" | A file that the check needs has a mistake, which the line names. Mend it, and your draft is printed and checked at the next look. Until then its PDF is the one from before your edit |
| `./rolecrawl watch --once` stops with "The look at the board failed" | The lines above it give the reason. Mend that and run it again |
| You moved a card to To draft and nothing happened | `./rolecrawl status` says whether the watcher is at work, and why drafting waits. When it has stopped, `./rolecrawl schedule` starts it. If it is running, the end of `watch.log` says what it saw. A card is left alone for a few seconds after it changes, so a sync can finish |
| A card went back to To draft or To add by itself | Claude is out of reach for that work (not signed in, a usage limit, the month's budget, the day's limit of calls). The alert "Drafting is waiting", "Adding is waiting" or "Drafting and adding are waiting" says which. The card is handled again once that's fixed. A card in To add also goes back when the shared files stay busy, and is tried again at once. So does either card once the vault is back, when it went away during the work: `watch.log` says so |
| A card is in Draft failed | The end of the role's `Application` note's Log says which check failed. Edit the HTML and save it to have it checked again, or move the card to To draft for a new draft |
| "number … is in none of Evidence.md, the master CV or the advert" | The draft gives a number that your evidence does not. When drafting, that document is written again with this line, up to twice. If it still fails, remove the number. If it is true, add it to `Evidence.md` with its proof, written as the draft writes it. When your evidence has it in another form, such as "1,000" for "1.000", check the language too. A CV's numbers are read by the `lang` in your master CV's `<html>` tag, such as `lang="de"`, and a letter's by `locale` ([Numbers](application-rules.md#the-claim-check)). In a draft that is ready, this line is a warning about a short decimal such as "1,5" |
| "number … comes only from the advert, so it is the employer's, not yours" | The draft claims one of the advert's figures as yours, and your evidence never gives it. When drafting, that document is written again with this line, up to twice. If it still fails, remove the number or use a figure from `Evidence.md`. A sentence that only quotes the employer can be reworded without "I", "me" or "my". If the figure really is yours, add it to `Evidence.md` with its proof |
| "number … comes only from the advert: reread that this sentence quotes the employer" | A warning, and the draft still passes. Read the sentence: quoting the employer's own figure is fine. If it claims the number for you, rewrite it |
| "the opening says how long one job lasted, which can make a career look that short" | When drafting, the letter is written again with this line, up to twice. If it still fails, say what you did in that job instead of how long it lasted. Or give your total too, such as "six years of experience", if your evidence states it |
| "notify_url: nothing is sent to it, as …", or the same for `heartbeat_url` | The address cannot be opened. Runs go on, but that alert or heartbeat does not. Correct it in `config.toml`. The message never shows the address, as it can hold a secret |
| "watchlist: entry … is skipped, as its careers_url is on a site whose terms ban automated reading" | A warning: everything else goes on. Give the company's own careers page, or move the entry to `manual_check`. The run note lists it too |
| `title_exclude has "contract*", so contract work is still left out, though employment_types accepts it` | An entry of yours goes against your `employment_types`, and still applies. The message says what to do. `./rolecrawl init` offers to take out an entry that says nothing else. Change any other in `config.toml` |
| `employment has "permanent or contract", but employment_types leaves contract work out` | Add the kind to `employment_types` in `config.toml`, or change the words in `employment` |
| `employment has "permanent or contract", but employment_types is not set, so contract work is still left out` | Run `./rolecrawl init`, which asks for the kinds you would take. Until then Claude is given your words alone |
| `title_exclude and employment_types disagree about the employment you accept`, in a log | One of the three rows before this. Run `./rolecrawl init` at a terminal to see which |
| A draft is ready but warns `"Swift" is a tool your evidence never mentions, or an ordinary word here` | The sentence opens with a word that is also a tool's name. If you meant the word, there is nothing to do. If it claims the tool, rewrite it, or add the tool to `Evidence.md` with its proof |
| "goes against a limit in your evidence", with two quotations | The draft says more than your evidence allows. It has been written again with this line, up to twice. Reword the sentence in the HTML and save it. If the evidence is out of date, correct `Evidence.md` and move the card back to To draft ([The limits your evidence gives](application-rules.md#the-limits-your-evidence-gives)) |
| A draft is ready but warns "gives React 9 years, and your evidence seems to give it 4", or "gives it no such count", or "only a summary gives it that many" | Your career's total may stand beside one skill. If so, give the total as years in your field. If the years are true, there is nothing to do. To stop the warning, give the skill a line with its years in `Evidence.md`, such as `- React: nine years` |
| "uses words from the prompt's own examples" | The letter holds a run of words that `draft-letter.md` shows Claude as an example. It has been written again with this line, up to twice. Say it in your own words in the HTML and save it |
| "does not say where to see your work: add …" | Your master CV gives that address with a private value that opens it, such as a password, and the letter leaves out one or both. It has been written again with this line, up to twice. Add what the line names to the HTML and save it. If this letter needs neither, save the HTML as it is. A letter you save is not checked for this ([What only a new draft is checked for](application-rules.md#what-only-a-new-draft-is-checked-for)) |
| A role's Log says "Motivation could not be read" | Your sentence is there, in a form rolecrawl cannot read for certain. A quote may never close, or a further line may have no indent. The letter was written without it. Write it on one line, between double quotes, and draft again |
| "the reason for applying would fit another company" | The reason was not one you gave in `motivation`, and would suit any employer. The letter has been written again with this line, up to twice. Write one rough sentence of your own in `motivation`, then move the card back to To draft ([Say why you want the job](applications.md#say-why-you-want-the-job)) |
| A draft is ready but warns "the reason for applying is your own, and would fit another company too" | There is nothing you have to do. A detail about this company in `motivation` would make the reason stronger in a new draft ([A reason that would fit another company](applications.md#a-reason-that-would-fit-another-company)) |
| "Coverage check: the check never said whether it answers something they want most" | The separate reading of the letter twice gave no answer for one of the employer's top wants. The letter may be fine. Read it against that want. Then save its HTML, edited or not, to have it checked again without that reading |
| "Coverage check: nothing compared the letter with what they want most" | The separate reading of the letter gave no answer that could be used, for the reason that follows. The documents are kept. Read the letter against the employer's top wants yourself. Then move the card on, or to To draft for a new draft |
| A draft stopped with "no Chromium or Chrome found" or "no Chrome, Chromium or Edge found" | Install the browser the message names, with the command it gives. Or set `CHROME_PATH` to a browser you have ([Finding the browser](applications.md#finding-the-browser)). Then move the card back to To draft |
| "CHROME_PATH is …, which is not a file" | `CHROME_PATH` names a file that is not there. Point it at the browser's program, or unset it to let rolecrawl search ([Using a browser it cannot find](applications.md#using-a-browser-it-cannot-find)) |
| "[password] is a private value that none of your own files asks for, so it is not filled in" | The draft holds a name from `secrets_file` that you never asked for. When drafting, that document is written again with this line, up to twice. If you do want it in your applications, write `[password]` in your master CV or in a file `writing_guides` names. Then save the HTML again with the watcher running, which makes the PDF again. If not, take it out of the HTML ([What a draft may hold](applications.md#what-a-draft-may-hold)) |
| "the PDF says [password] where its value belongs" | The PDF was made before a file of yours asked for the value, or before `secrets_file` had it. Save the HTML again with the watcher running, which makes the PDF again. This check needs `pdftotext` |
| "[password] is inside a link or another attribute, where a private value is never filled in" | The draft put a placeholder in a link's address, where nobody reading the PDF would see it. When drafting, that document is written again with this line, up to twice. If it still fails, edit the HTML: take the placeholder out of the link and write it as text. If you want it in the link, put that link in your master CV ([What a draft may hold](applications.md#what-a-draft-may-hold)) |
| "3 pages, expected at most 2" | The CV or letter is longer than `cv_pages` or `letter_pages` allows. When drafting, it has been written again with this line, up to twice. Shorten the HTML and save it, or raise the setting |
| A draft is ready but warns that the CV "may leave out your right to work" | Look for it on the CV. If it is there in other words, there is nothing to do. To stop the warning, copy that line into `right_to_work` word for word. Or use one of [the terms the check knows](application-rules.md#what-the-checks-test) in both. If it is missing, add it to the contact details in your master CV, which each draft copies, and to this CV's HTML |
| A draft is ready but warns "the last page is only 14% full" | A few lines run on to a last page. Cut that much from the HTML and save it, or leave it: the draft passes |
| "cannot count the pages of the PDF: re-render it, or install poppler for pdfinfo" | rolecrawl could not read the PDF's page count. This happens with a PDF cut short, or one made by another program in a newer layout. A draft fails without being written again. Print it again from the HTML, or install poppler, whose `pdfinfo` counts what rolecrawl cannot |
| "pdftotext (poppler) is missing or failed, so doc_bans, the letter's logistics questions and right_to_work were checked against the HTML" | A warning. The checks read the HTML, so text a style hides counts, and a failure from it ends with "(in the HTML)". Whether a program could read the PDFs is not checked. Install poppler with the command the warning gives ([Where the text comes from](application-rules.md#where-the-text-comes-from)) |
| `./rolecrawl draft` or `./rolecrawl restore` stops with "changed while" | The role's `Index` note changed as the command started, perhaps from a sync or your own move. Check the card is where you want it, then run the command again |
| "The cover letter's prose check gave no answer in 60 seconds" | `./rolecrawl check`, or a draft, stopped the prose check because it hung. Check again. If it happens each time, the script the message names is at fault |
| `./rolecrawl check`, or a draft, stops saying it needs Node.js | The cover letter's prose check uses Node.js. Install it with the command the message gives for your system. A Node that nvm installed is found too. Then check again, or move the card back to To draft |
| "No role matches …", or "… matches 3 roles" | The name you gave matches no role folder, or more than one. Use more of the folder's name, or check the spelling |
| "There's no folder at …: check vault, tracker_folder and documents_dir" | `./rolecrawl check` found no folder for documents. Check those three settings in `config.toml` |
| "There's no command 'claims'. Did you mean check --claims?" | `./rolecrawl claims` was removed in 5.0.0. Run `./rolecrawl check --claims "<Company>"` instead, in scripts too. It prints the same and exits with the same code. See [Deprecated commands](reference.md#deprecated-commands) |
| "… could not be moved back: a file in it is open in another program" | On Windows, `./rolecrawl restore` waited two seconds, and another program still had a file in the role's folder open, such as a PDF viewer. The role stays in `Archive/` with its status unchanged. Close the file, then restore again |
| "… is open in another program, so the files stayed where they were. Close it first." | The file was still open in another program, such as a PDF viewer for a draft, after two seconds. So it could not go to [the bin](applications.md#the-bin). It is still in its place, and no new draft was saved. Close the file. If you moved the card back, or added it, that is enough, as rolecrawl tries again every minute. If you had it drafted again, move the card back to To draft or run `./rolecrawl draft` again. If `init` said it, run `init` again |
| "The disk is full, so the files stayed where they were. Free some space first." | There was no room to put something in the bin. It is where it was. Free some space. Then draft again, unless it was for a card you moved back or added: rolecrawl tries that again by itself |
| "… could not be moved: …" or "… could not be made: …", then "The files stayed where they were." | The system refused to put something in the bin, for the reason given. Check that you can write to the folder it names. Then draft again, unless it was for a card you moved back or added: rolecrawl tries that again by itself |
| "… is a link or a file, and rolecrawl needs a folder there" | Something else has the place of the bin, `.bin`, of a role's folder in it, or of `Earlier documents`. rolecrawl moves nothing through a link. Rename it. Then draft again, or move the card to To add again. If its documents were to go to the bin, rolecrawl tries that again by itself |
| "rolecrawl cannot write to …: …. It needs that folder, so it stopped before any work." | The role's documents, or the bin, could not be written to, for the reason given. rolecrawl tries this before it asks Claude, so it cost nothing and everything is where it was. Check the folder's permissions, and that a network drive is connected. Then draft again, or move the card to To add again |
| "… is in … now, and could not be moved back. Move it first." | A move to the bin stopped halfway, and one file is still there. Move it from the folder the message names to the role's folder. Then draft again, unless it was for a card you moved back or added: rolecrawl tries that again by itself |
| The log says "… could not be deleted from the bin today" | A file in the bin is open in another program, or its folder cannot be written to. It is tried again the next day |
| The log says "… is only in the cloud, so it stays in the bin until it is downloaded" | iCloud Drive or OneDrive removed that file's contents from this computer. Deleting it could download it first, so it waits. Delete the folder yourself if you want it gone |
| The log says "the bin was not emptied today" | What is past its date stays for now, for the reason given. `config.toml` has a mistake, or `bin.json` in your state folder could not be read or written. It is tried again the next day |
| Something is still in the bin after its date | It goes at the first look after that date, or the next day's when rolecrawl was off for a while. What you renamed or added stays: [What is deleted, and what never is](applications.md#what-is-deleted-and-what-never-is) |
| "….applied could not be written: …" | You applied for this role, or may have. `./rolecrawl draft` and `./rolecrawl restore` leave a small file first, so that [its documents never go to the bin](applications.md#what-is-deleted-and-what-never-is). Neither its documents' folder nor the one named would take it, so nothing was drafted or restored. Check that you can write to that folder and that the disk has space, then run the command again |
| The watcher's log says "cannot mark the documents of … as sent" | The same file could not be written, for the reason given. The watcher tries again every minute, also after you restart it, and each start says this once. Until then the role is not drafted again, so a card you move to To draft waits there |
| The watcher's log says "cannot fill in the day you applied for … yet" | The role's `Index` note could not be written, for the reason given, such as a full disk. Its text is as it was. The watcher tries again every minute, and still writes the day you moved the card |
| `init` says "Moved part of an earlier draft of …" | What may be yours is in `Earlier documents` now. The CV and the letter are where they were, for the reason given. Mend that, then run `init` again |
| A card stays in Not applying, and the watcher's log says "cannot archive … yet" | On Windows, another program has a file in the role's folder open, such as a PDF viewer or a sync tool. The watcher tries again at each look and archives the role once the file is closed. After 2 hours it sends one alert, below |
| The alert "A card cannot be archived" | On Windows, a role's folder has been refused a move to `Archive/` for 2 hours. A file in it is open in another program, or the folder is read-only. Close the file, or check the folder's permissions in its Properties, Security tab. Restarting the computer closes every file. The watcher keeps trying, and archives the role once Windows lets it |
| `Status.md` says "… only in the cloud, so the watcher skips them" | iCloud Drive or OneDrive removed those notes' contents from this computer to save space. The watcher leaves them unread, so a card you moved there is not acted on. Keep the vault downloaded, as [A vault in iCloud Drive or OneDrive](vault-sync.md#a-vault-in-icloud-drive-or-onedrive) says |
| "… is only in the cloud and could not be downloaded" | A command, or a card you add, met a note only in the cloud, and the system did not download it. Keep the vault downloaded, then run the command again |
| "… of your role notes … only in the cloud, so init stops before it backs up and changes them" | `init` has notes to convert or rename, and some role notes are only in the cloud. Keep the vault downloaded, then run `init` again. Nothing was changed |
| You moved a card back by mistake, and its CV and cover letter are gone | They are in the bin for 30 days. The end of its `Application` note's Log names the folder: [Putting something back](applications.md#putting-something-back). Then move the card to Ready to apply |
| You moved a card back to Shortlisted, and its CV and cover letter are still there | It happens after a minute, with the watcher running. After that, the end of its `Application` note's Log says why they stay. It says nothing when rolecrawl did not know where the card was before, as at the first look after an update. [When a card moves back and nothing goes](applications.md#when-a-card-moves-back-and-nothing-goes) has the way to have them taken away |
| The Log says "the card moved back to … during its draft, so this CV and cover letter stay" | You moved the card out of Drafting. The draft was paid for, so it was finished and kept. The line has the way to put it in the bin, unless you applied for the role: then it stays |
| The Log says "….html changed after you moved the card back" | You saved a page of the draft after you moved its card, so the draft stays, as you are at work on it. To have it taken away, move the card to Ready to apply, wait ten seconds, and move it back |
| The Log says "Its CV and cover letter are not in …, so none moved" | You moved the card back from Ready to apply, and the folder named has no draft. You may have moved the files, or `documents_dir` is out of reach, such as on a network drive. Nothing was taken away |
| The Log says "its CV and cover letter could not be moved to the bin yet" | A file is open in another program, the disk is full, or the bin's folder cannot be written to. The line says which. rolecrawl tries again every minute |
| The alert "A company was not researched again" | A card you moved to To add kept the research it had, for the reason given. The next rows have what to do about each. Then move the card to To add once more |
| … with "The advert may have closed" | Its page had no advert rolecrawl can read, or the site gave no answer and may only be down. Open the page. If the advert is there, try again later. If that does not help, set `source` to `pasted` in the role's `Ad` note. rolecrawl then goes by the text in that note, and does not open the page |
| … with another reason about the link or its page | rolecrawl cannot read that page, so the research from before stays. If the link is wrong, correct `advert` in the role's `Index` |
| … with "… is not UTF-8 text, so it cannot be read" | One of the role's notes is in another encoding. Save it again as UTF-8. Nothing was paid for |
| … with "rolecrawl was not certain that you moved it" | A sync tool or an old copy of the note may have moved the card. If it was you, move it again |
| … with "The role has no advert to read: its Index note has no link" | Paste the advert's link into `advert` in the role's `Index` |
| … with "The bin cannot be used" | The Log has the reason, which is one of those above for the bin. Nothing was paid for |
| … with "rolecrawl could not save that it asks Claude, so it did not" | It writes that down first, so that no call is paid for twice. The disk of your [state folder](reference.md#where-your-files-live) may be full, or the folder not writable. Nothing was paid for |
| … with "rolecrawl stopped while Claude was at work on it" | The watcher or the computer stopped during the call, which may have been paid for. So it is not repeated by itself |
| … with "A check stopped it" | A setting, a prompt or a file of yours has a mistake. The end of `watch.log` names it |
| … with "Claude's research failed", "Something in rolecrawl went wrong" or, from before an update, "Something unexpected stopped it" | The end of `watch.log` has the details. If it fails again, report it as a bug |
| A role's card stays in Adding, or in To draft soon after you moved it to To add | Its company is being researched again, which takes a few minutes. After 10 minutes of waiting for its notes, you get the alert below |
| The alert "New research is waiting", or the Log says "what came of it is not in its notes yet" | A role's notes cannot take its new research. One may be open in another program, or the disk full. The Log and `watch.log` say why. Mend that, and it goes on within a minute, with no second call to Claude |
| Obsidian does not offer every status when you type one | It offers those that a note in the vault has. Run `./rolecrawl init` and say yes to adding [`Status values.md`](reference.md#in-your-vault). `./rolecrawl tracker` writes it too, but also writes over views you changed, with no copy |
| "`Status values.md` could not be read or written" in `init` | The reason follows. The tracker's folder may not be writable, or `.obsidian/types.json` in your vault may have a mistake. Everything else in `init` went on. Mend that, then run `init` again |
| `Status values.md` shows a warning beside `status` | It holds a list where every other note has one word, which is what makes Obsidian offer them all. There is nothing to do in that note. On a device that does not sync `.obsidian`, [make `status` text](vault-sync.md#a-device-that-gets-no-obsidian-folder) |
| `status` shows as a list, a card has no column, or a table view says `Cannot find function "lower" on type List` | On that device Obsidian takes `status` for a list, as its `.obsidian` folder is not synced. A card you moved there still counts, as rolecrawl reads a list of one status. A card with two has no column, and rolecrawl leaves it alone. Open its `Index` and remove the status you do not mean. Then [make `status` text](vault-sync.md#a-device-that-gets-no-obsidian-folder) on that device. If Obsidian asks "Display as text?", choose **Update**. Another role saved as a list shows the error in a table view until its card next moves |
| `./rolecrawl tracker` says it left `Status values.md` as it is | A note of your own has that name. Rename yours, then run `./rolecrawl init`, which offers to write it |
| A card in Applied has no date | The watcher writes one a minute after you move the card there, and only when it knows the day. [When the date stays empty](applications.md#when-the-date-stays-empty) lists the cases. Type the date in `applied` yourself then |
| You moved a card to Not applying by mistake | `./rolecrawl restore "<Company>"` brings it back from `Archive/` |
| A role you expected never appeared | Look in the run note's "Check the rules" list. It has the roles with titles like yours that your rules dropped, and names each setting to change, with your entry that matched. It only counts those that are also closed to people where you live. A role dropped for its place is there only when rolecrawl does not know the place. "Adverts that were not reviewed", at the top of the run note, names those whose review failed. For any other role, search `~/.cache/rolecrawl/listings/<date>_discards.jsonl`, where `matched` has the setting behind the first rule it broke. For the AI's reason, search `~/.local/share/rolecrawl/reviews/<date>_reviewed.json` |
| A role's `Application` note lists none of its documents | The list is refreshed on every run and by `./rolecrawl check`. If you set `documents_dir`, check it points at the right folder. The role's documents folder must have the same name as its folder in the vault |
| A role was rejected but should be reviewed again | See [Review a role again](#review-a-role-again) |
| Pills show no colour in the tracker | Turn the `job-tracker` CSS snippet off and on in Obsidian's Appearance settings |
| The log says "Refused to connect to …: it resolves to an address that is not public" | rolecrawl reads only public addresses. That site, or a redirect from it, named an address on a private or local network, so nothing was fetched. A careers page on your own network cannot go on your watchlist |
| The log says "… asked for fewer requests, so it is left alone for now" | The site answered "too many requests" again after the wait it asked for, or named no time or a long one. A run leaves it until its end, and the watcher for an hour. Nothing to do: the next run reads it |
| The log says "Refused a redirect from … to …: its robots.txt does not allow it, or could not be read", or "A redirect from … leads to …, which could not be reached" | The first site sent rolecrawl to a second one that turns automated readers away, gave no answer or is not there. In a run, that job board counts as one that gave no answer, and none of its roles is marked closed |
| The log says "Refused a redirect from … to an address that is not http or https" | A site sent rolecrawl to an `ftp` address. Nothing was fetched from it. Other kinds, such as `file`, are refused without this line |
| The log says "Stopped reading …: its answer is over 50 MB" | The page was too large to be an advert or a job board, so it was treated as no answer |
| The log says "Stopped reading …: its answer took over 120 seconds" | That site sent its answer too slowly, so it counts as no answer. The next run asks again. If every site is slow, check your own connection: a job board of 5 MB needs about 0.35 Mbit/s |
| The log says "left out 1 advert from …" | An advert there has no title or no link, or a part of it is in a form rolecrawl cannot read. Its other adverts were read. Nothing to do, unless the same source is named every day: then [report it](https://github.com/sgarciagallego/rolecrawl/issues) with that line |
| The log says "could not read …: its answer was in a form rolecrawl does not know" | That job board or feed answered with something that is no list of adverts. It counts as one that gave no answer, and is tried again at the next run. If it lasts for days, [report it](https://github.com/sgarciagallego/rolecrawl/issues) with that line |
| The log says "could not write the role …" | The system refused that role's folder or one of its notes, for the reason given at the end. The other roles were written, and the next run tries this one again. Check that you can write to the tracker's folder |
| A source keeps returning nothing | The run note names it under "Sources". The company may have moved job board: see [Add a company or a careers page](#add-a-company-or-a-careers-page) |
| `./rolecrawl discover`, or `discover.log`, says that the registry "could not be downloaded with git", or needs git | Discovery downloads it about once a week. Install git if it names it, and check the internet connection. A run still collects from the companies you have, and discovery tries again on the next run |
| Setup says "There's no terminal to answer questions on" | Run `./rolecrawl init --defaults` to take every default, then edit `config.toml` |
| Setup ends with "Fix these first" | It lists what's missing. That can be a tool such as Claude Code or the `anthropic` package, or a folder or template it could not create. The lines above it say how to fix each one |
| Setup says "Those answers need changing first" | One of your answers breaks a setting's rules. The list says which; run `./rolecrawl init` again |
| Setup stops with "Left where it is", "Left where they are" or "Left as it is" | You said no to a move or a rename. Runs stop until it's done, so run `./rolecrawl init` again when you're ready |
| "… uses …, which are missing from [placeholders]", or "lists …, which the code never fills in" | A mistake in your copy of a prompt. See [Prompts](customising.md#prompts) |
| `./rolecrawl export` says "… is not a .csv file name" | Give `--output` a file name that ends in `.csv`, such as `~/Documents/roles.csv`. A link named `.csv` to another kind of file is refused too |
| `./rolecrawl export` says "… is inside rolecrawl's own folder, which holds only its code" | Give a path outside the clone or the installed package, such as `~/Documents/roles.csv`. A name typed with no folder, run in the clone, lands in the clone |
| `./rolecrawl export` says "The folder … does not exist" | Create the folder, or give a path in one that exists. The export never creates folders |
| `./rolecrawl export` says "… is a folder" | The path names a folder. Add a file name that ends in `.csv` |
| `./rolecrawl export` says "… is open in another program, such as a spreadsheet" | On Windows, a program such as Excel still had the file open after two seconds. Close it, then export again. The old file is left as it was |
| `./rolecrawl export` says "… could not be written: …" | The reason is the system's own, such as a full disk or a folder you cannot write to. Fix that, then export again. The old file is left as it was |
| `./rolecrawl export` says "No roles folder at …" | Your vault is there, and rolecrawl has not used it yet. Check `vault` and `tracker_folder` in `config.toml`. A first run makes the roles folder |
| `./rolecrawl export` warns "Left out …: its Index note could not be read" | That role's `Index` note is not UTF-8 text, or could not be opened. The other roles were exported. Open the note in Obsidian and save it again |
| "tracker_csv_file: give a full path" | A timed run starts in a folder you do not choose, so give the whole path, such as `~/Documents/roles.csv` |
| "tracker_csv_file: give a file name that ends in .csv" | Change the name in `config.toml` so it ends in `.csv` |
| "tracker_csv_file: this is inside rolecrawl's own folder" | Choose a path outside the clone or the installed package, such as `~/Documents/roles.csv` |
| A run's log, or `pipeline.log`, says "could not write the CSV copy to …" | The run finished, and only the copy was left as it was. The reason after the path is one of the `./rolecrawl export` messages above, or the system's own. Fix that, and the next run writes it |
| A run's log, or `pipeline.log`, says "left … out of the CSV copy" | That role's `Index` note is not UTF-8 text, or could not be opened. The other roles are in the copy. Open the note in Obsidian and save it again |
| "That's a bug, not something you did" | See [Read a crash report](#read-a-crash-report) |
