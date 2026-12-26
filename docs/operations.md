<!-- Diátaxis: how-to -->
[Guides](README.md) › [Keep it running](README.md#keep-it-running) · 6 minutes to read

# Running rolecrawl

One command makes rolecrawl look for jobs every day by itself, on your own computer. This page has that command, and how to see that it works, stop it, back it up and remove it. For a machine that is always on, see [Running on a server](deployment.md).

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.
> In a clone on Windows, type `python rolecrawl`.

<a id="running-it"></a>
<a id="schedule-it"></a>

## 📅 Schedule it

1. Set the days and the times in `config.toml`, as `run_days` and `run_times`. They start as every day at 07:00.
2. Start it:

   ```sh
   ./rolecrawl schedule
   ```

3. Check it with `./rolecrawl schedule --show`, which gives the next run.

That starts the daily run and the watcher, which acts when you move a card. If the computer is off or asleep at the time, the run starts once it wakes. On macOS and Windows, that is on the same day only.

Run the command again after an update, when you have moved rolecrawl's folder and, on Linux, when you change the times.

### On Linux

systemd starts each run, up to 10 minutes after the time you set, and keeps the watcher going while you are logged in. To have both go on after you log out, run `loginctl enable-linger` once.

```sh
systemctl --user start rolecrawl.service             # run now, in the background
systemctl --user list-timers 'rolecrawl*'            # when it runs next
journalctl --user -u rolecrawl-watch.service -n 50   # what the watcher did with your cards
```

Without systemd, the command prints lines for you to add with `crontab -e`. They keep their own times, whatever `run_times` says.

<a id="schedule-it-on-macos"></a>

### On macOS

It runs while you are logged in. When you schedule it, macOS says that a background item was added, and lists it under System Settings, General, Login Items. If one of today's times has passed, that run starts at once.

It has not been tried on a real Mac yet, only by [the project's own tests](files.md#tested-on).

<details>
<summary>Why does a scheduled run not find a program that my terminal finds?</summary>

It never reads your shell's `PATH`. It looks in `/opt/homebrew/bin`, `/usr/local/bin`, `~/.local/bin`, `/usr/bin`, `/bin`, `/usr/sbin` and `/sbin`, in that order. For `claude` and `node`, it also looks in the newest Node that nvm installed.

</details>

<a id="schedule-it-on-windows"></a>

### On Windows

It runs while you are logged on, on battery too. A task in Task Scheduler starts it at logon, with no password stored and no administrator rights. If one of today's times has passed, that run starts at once.

No window opens, though a program that a run starts, such as Claude Code, may show one for a moment. Windows may not start the watcher again after an error, so look at `rolecrawl schedule --show` now and then.

It has not been tried on a real Windows machine yet, only by [the project's own tests](files.md#tested-on).

<a id="see-that-it-runs"></a>

## 💓 See that it runs

`./rolecrawl status` says what needs you, when the last and the next run are, and whether the watcher is at work. To find out whether the next run can work, use `./rolecrawl doctor`.

When a scheduled run stops early, Linux and macOS show a notification. Your phone does too, once you have set up [alerts](alerts.md). A run that you start yourself says so in the terminal alone.

A run that was killed, or could not start, sends nothing to your phone. A [heartbeat](alerts.md#if-the-computer-itself-is-off) covers those.

The logs have the rest: `pipeline.log` for runs, and `watch.log` for your cards ([how to read them](troubleshooting.md#read-the-end-of-a-log)). Nothing deletes old lines, so empty the files when they get large.

<a id="stop-it"></a>

## ✋ Stop it

```sh
./rolecrawl schedule --off
```

This stops the daily run and the watcher, and `./rolecrawl schedule` starts them again. If cron starts your runs, take its lines out with `crontab -e`.

<a id="rename-or-move-the-tracker-folder"></a>

## 📁 Rename or move the tracker folder

Obsidian does not tell rolecrawl of the new place, so the board goes empty and the runs stop until you do.

1. Stop it with `./rolecrawl schedule --off`. On a server, run `docker compose stop`.
2. Rename or move the folder in Obsidian, and wait until the vault has synced.
3. Set `vault` and `tracker_folder` in `config.toml` to match.
4. Run `./rolecrawl init`, and say yes when it offers to point the board at the new folder. Views that you changed stay.
5. Start it with `./rolecrawl schedule`, or `docker compose up -d`.

<a id="back-up-and-restore"></a>

## 💾 Back up and restore

Your vault has the board and the notes, so back it up as you do already. Then copy these to a safe place:

| Copy | It has |
|---|---|
| `~/.config/rolecrawl/` | Your settings, your key and your own copies of prompts |
| `~/.local/share/rolecrawl/` | The job boards that your runs found, and what your AI assistant said of each advert |
| `~/.local/state/rolecrawl/` | The adverts already seen. Without it, the next run rates every advert again |
| `~/Career/` | Your evidence and your master CV, unless you keep them elsewhere |

On Windows, the first is `%APPDATA%\rolecrawl\`, the next two are in `%LOCALAPPDATA%\rolecrawl\`, and `Career` is in your home folder. Copy what `evidence_file`, `master_cv`, `writing_guides`, `secrets_file` and `documents_dir` name too, when it is elsewhere.

### Restore

On this computer or another:

1. [Install rolecrawl](install.md), without setting it up.
2. On a computer where it already runs, stop it with `./rolecrawl schedule --off`.
3. Copy everything back to the same places. On another computer that shares the vault, leave out `status.json`, which tells the two apart.
4. If your vault or your files are elsewhere now, correct their paths in `config.toml`.
5. Run `./rolecrawl init`, and then `./rolecrawl schedule`.

<a id="uninstall"></a>

## 👋 Uninstall

1. Stop it with `./rolecrawl schedule --off`. On macOS and Windows, this also takes the schedule off the system.
2. On Linux, delete its service files:

   ```sh
   rm ~/.config/systemd/user/rolecrawl.timer ~/.config/systemd/user/rolecrawl*.service
   systemctl --user daemon-reload
   ```

3. Remove the program with `uv tool uninstall rolecrawl` or `pipx uninstall rolecrawl`. For a clone, delete its folder.
4. Keep or delete your own files, which `config.toml` names: `evidence_file`, `master_cv`, `writing_guides`, `secrets_file`, `documents_dir` and `tracker_csv_file`. rolecrawl never deletes them.
5. If you are done with your data too, delete [rolecrawl's own folders](#rolecrawls-own-folders).
6. Copy the CVs and letters you want to keep out of the tracker's folder. They are there unless you set `documents_dir`.
7. Then, if you no longer want your notes, delete that folder in your vault, and `.obsidian/snippets/job-tracker.css`.

If you made a key for rolecrawl, delete it on the site of the AI's maker. If you turned on `loginctl enable-linger` for rolecrawl alone, turn it off with `loginctl disable-linger`.

### rolecrawl's own folders

- **On Linux and macOS:** `~/.config/rolecrawl/`, `~/.local/share/rolecrawl/`, `~/.local/state/rolecrawl/` and `~/.cache/rolecrawl/`.
- **On Windows:** `%APPDATA%\rolecrawl\` and `%LOCALAPPDATA%\rolecrawl\`.

[Back them up](#back-up-and-restore) first if you might come back. Without them, a new start asks you everything again, and rates every advert again.

### When rolecrawl is gone but its schedule is not

On macOS:

```sh
launchctl bootout gui/$(id -u)/rolecrawl.watch
rm ~/Library/LaunchAgents/rolecrawl.watch.plist
```

On Windows:

```sh
schtasks /end /tn rolecrawl\watch
schtasks /delete /tn rolecrawl\watch /f
```

<a id="on-another-page"></a>

## 🔎 On another page

| About | Go to |
|---|---|
| <a id="upgrade"></a><a id="upgrading-from-an-older-version"></a><a id="go-back-to-an-older-version"></a><a id="put-back-the-older-roles-folder"></a><a id="rename-the-board"></a><a id="get-the-newer-tracker-views"></a><a id="take-the-titles-out-of-older-notes"></a><a id="give-older-notes-the-clearer-properties"></a>A newer or an older version | [Upgrading](upgrading.md) |
| <a id="switch-to-another-ai"></a><a id="switch-claude-backend"></a><a id="use-claude-with-a-key"></a>Another AI, or Claude with a key | [Switch to another AI](choosing-an-ai.md#switch-to-another-ai) · [Use Claude with a key](ais.md#use-claude-with-a-key) |
| <a id="look-for-contract-part-time-or-internship-work"></a><a id="look-in-a-second-country"></a><a id="add-a-company-or-a-careers-page"></a>Other work, another country or a company | [What it looks for](what-it-looks-for.md) |
| <a id="add-an-advert-from-the-board"></a><a id="add-an-advert-from-the-command-line"></a><a id="review-a-role-again"></a>An advert you found | [Adding an advert](add-an-advert.md) |
| <a id="export-your-roles-to-a-spreadsheet"></a><a id="calibration"></a>A spreadsheet, or how the ratings did | [Looking back](look-back.md) |
| <a id="use-rolecrawl-in-a-script"></a><a id="tested-on"></a>Scripts, and what is tested | [In a script](commands.md#in-a-script), [Tested on](files.md#tested-on) |
| <a id="install-on-macos"></a><a id="install-on-windows"></a>Installing it | [Installing rolecrawl](install.md) |
| <a id="fixing-it"></a><a id="read-a-crash-report"></a>Something that went wrong | [Fixing problems](troubleshooting.md) |

---

[All guides](README.md)
