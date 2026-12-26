<!-- Diátaxis: reference -->
[Guides](README.md) › [Look it up](README.md#look-it-up) · Go to the part you need

# Files and folders

Where rolecrawl keeps each thing, and what you may delete. In a file's name, `<date>` is a day such as `2026-01-31`, and `<time>` is a time such as `073015`.

| For | Go to |
|---|---|
| Your own files | [Where your files live](#where-your-files-live) · [Your settings](#your-settings) · [The key file](#the-key-file) |
| What rolecrawl keeps | [What is worth a backup](#what-is-worth-a-backup) · [History and logs](#history-and-logs) · [What you can delete](#what-you-can-delete) |
| Your vault | [In your vault](#in-your-vault) · [How files are named](#how-files-are-named) · [Outside these folders](#outside-these-folders) |
| One system or another | [Linux, macOS and Windows](#linux-macos-and-windows) · [Tested on](#tested-on) |
| For a spreadsheet or a script | [CSV export](#csv-export) |

<a id="where-your-files-live"></a>

## 📁 Where your files live

rolecrawl's own folder holds only the program, so you can update it or delete it and lose nothing. What is yours is in four folders:

| Folder on Linux and macOS | On Windows | What is in it | Back it up? |
|---|---|---|---|
| `~/.config/rolecrawl/` | `%APPDATA%\rolecrawl\` | [Your settings](#your-settings), the key of your AI assistant, and your copies of shipped files | Yes |
| `~/.local/share/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\data\` | [The AI's verdicts](#what-is-worth-a-backup), the job boards your runs found, and copies of notes | Yes |
| `~/.local/state/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\state\` | [The adverts already seen, and the logs](#history-and-logs) | Yes, or every advert is reviewed again |
| `~/.cache/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\cache\` | [Each run's adverts](#what-you-can-delete), and the PDFs of a preview | No |

This page names each one as on Linux and macOS. On Windows, read it as the folder beside it here.

### Move them, or share the computer

`XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_STATE_HOME` and `XDG_CACHE_HOME` move the matching folder on every system, as the [XDG specification](https://specifications.freedesktop.org/basedir/latest/) says. `ROLECRAWL_HOME` moves your settings alone.

On Linux and macOS, rolecrawl makes each folder readable by you alone. One that was there already keeps its permissions, which `chmod 700` on the folder and `chmod 600` on `config.toml` put right. On Windows, they take those of the folder they are in.

If your Windows profile follows you to another computer, so does `config.toml`. Check there that the folder `vault` names exists.

### If you edit a file

Save it as UTF-8. Line endings from Windows are read the same.

<a id="your-settings"></a>

## 🔧 Your settings

In `~/.config/rolecrawl/`:

| File | What it is |
|---|---|
| `config.toml` | [Your settings](configuration.md) |
| `config.toml.<date>-<time>.bak` | The settings from before `./rolecrawl init` changed them. A second copy in the same second ends in `-2.bak` |
| `env` | [The key](#the-key-file) of your AI, if it needs one |
| `prompts/`, `data/`, `templates/` | [Your own copies](customising.md) of shipped files, which rolecrawl uses in place of its own |

Two more go wherever `config.toml` says:

| Setting | Its file |
|---|---|
| `secrets_file` | Private values for your PDFs, such as `password = "..."`. You make it, so run `chmod 600` on it |
| `tracker_csv_file` | [Every role as CSV](#csv-export), written again after each run |

<a id="the-key-file"></a>

## 🔑 The key file

`~/.config/rolecrawl/env` holds the key of your AI, and every command reads it when it starts. `./rolecrawl init --only ai` writes it for you, or you can do it yourself:

```sh
# For ai_provider = "openai"
OPENAI_API_KEY=<your key>
```

| Rule | What it means |
|---|---|
| One `NAME=value` a line | Save the file as UTF-8. If a name is there twice, the later line counts |
| Only the key of an AI | rolecrawl skips any other name, with a warning |
| Your own variables win | One that you exported is never replaced by the file |
| Nobody else reads it | Run `chmod 600` on it. On Windows, never keep it in a shared or synced folder |
| After a change | The watcher reads it again within seconds, once no draft is being written |
| After moving your settings folder | Run `./rolecrawl schedule` again |

A key never chooses the AI: `ai_provider`, `research_provider` and `draft_provider` do. Claude Code and Codex are never given one, so they use the account you signed in with.

[How the key file is read](development/ai-calls.md#how-the-key-file-is-read) has the rest, such as quotes in a value.

<a id="what-is-worth-a-backup"></a>

## 💾 What is worth a backup

In `~/.local/share/rolecrawl/`:

| File | What it is |
|---|---|
| `companies.json` | [The job boards that your runs found](what-it-looks-for.md#a-company-or-a-careers-page), beside the list that rolecrawl ships |
| `reviews/<date>_reviewed.json` | What the AI said of each advert that day, and why. `./rolecrawl calibrate` reads them all |
| `reviews/<date>_reviewed.json.damaged` | One that could not be read. Delete it if you do not need it |
| `market_pay.json` | Published salary figures, fetched at most every 30 days |

In `backups/` is what your vault held before a big change. Delete a copy when you no longer need it.

| Folder in `backups/` | Copied before |
|---|---|
| `tracker-<date>-<time>/` | The tracker's views were written again |
| `change-notes-<date>-<time>/`, `remove-headings-<date>-<time>/` | Older notes were given clearer properties or lost their titles |
| `rename-statuses-<date>-<time>/` | Generate became To draft |
| `restructure-roles-<date>-<time>/`, `migrate-roles-<date>-<time>/` | Role notes took their present layout |
| `unfinished-notes/` | Not a copy: the full text of notes that were cut off as they were written, and changed since |

<a id="history-and-logs"></a>

## 📜 History and logs

In `~/.local/state/rolecrawl/`. Keep it on a local disk, as a network drive can let two programs write the same file at once.

### Logs

| File in `logs/` | What it is |
|---|---|
| `pipeline.log` | What each run did |
| `watch.log` | What the watcher did with your cards |
| `discover.log` | What each search for new companies did |
| `crash-<date>-<time>.log` | The details of a crash, for [a bug report](troubleshooting.md#read-a-crash-report) |
| `ai-error.log` | What the AI said the last time a call failed. It can quote what it was sent |
| `watch.alive` | When the watcher last read the board ([When the heartbeat is old](development/board-and-watcher.md#when-the-heartbeat-is-old)) |

### What rolecrawl remembers

None of these needs you. Never delete `state.lock` or `working/`, and the others only when you know what will be lost.

| File | What it is |
|---|---|
| `seen.json` | Every advert already reviewed. To have one reviewed again, [add it](add-an-advert.md#review-a-role-again) |
| `fingerprints.json` | What each reviewed advert said, to notice an edit |
| `rated.jsonl` | The finished reviews of a run that was stopped. The next run goes on from them |
| `cards.json` | The column that each role was last in, and what its notes held |
| `older-notes.json` | What the AI wrote for [an older role](older-roles.md) whose notes could not be changed yet |
| `watch.json` | The last run that the watcher started, and the work it has yet to finish |
| `usage.json` | What your AI cost each month, and this month's calls by day |
| `source_health.json` | Whether each job board and feed answered, with how many adverts, or why not |
| `board_only.json` | Companies seen only on job boards, and when |
| `direct_misses.json` | Companies whose own job board was not found. They are left for a week |
| `registry_status.json` | Job boards that the search for new companies has asked. One that gave no answer is left for a week |
| `discover_last.json` | When that search last ran, and what it found |
| `missing.json` | Roles missing from their job board once. The second time, they are Closed |
| `robots.json` | Each site's rules for programs, read again after a day. An older copy can serve for 30 days |
| `rests.json` | The sites that asked rolecrawl to wait, and until when |
| `feeds.json` | When the job feeds were last read. A run reads them at most every six hours |
| `bin.json` | When [the bin](undo.md#the-bin) was last emptied of what is old |
| `status.json` | What tells this computer's lines in `Status.md` from those of another one that writes there too |
| `notices.json` | The messages that you need to read only once, such as one about a mistake in a list |
| `cv.json` | Where the CV is that you gave `./rolecrawl init` |
| `init_answers.json` | Your answers in a setup that has not finished, without any key. It goes once your settings are written |
| `ai/codex/` | What Codex needs when rolecrawl starts it, such as links to your sign-in |
| `writing/` | A note's text while it is written, in case that is cut off |
| `state.lock` | An empty file, by which a run and the watcher take turns |
| `working/` | Which drafts, watcher and run are going on now |

[What each saved file holds](development/shared-files.md#what-each-saved-file-holds) goes into each one.

<a id="what-you-can-delete"></a>

## 🧹 What you can delete

Everything in `~/.cache/rolecrawl/`, as it is made again. Backup tools skip the folder by its `CACHEDIR.TAG`.

| File | What it is |
|---|---|
| `listings/<date>_listings.json` | Every advert that a run collected |
| `listings/<date>_discards.jsonl` | Every advert that your rules dropped. `rule` is the first one it broke, and `matched` the settings behind that |
| `preview/` | The PDFs that `./rolecrawl preview` made, with your contact details |
| `registry.json` | The list of companies to search, downloaded every week |

`listings/` empties itself: a day's files go after `keep_run_files_days`.

<a id="in-your-vault"></a>

## 📓 In your vault

In the folder that `tracker_folder` names:

| File or folder | What it is |
|---|---|
| `Tracker.base` | The board and its tables. In an older tracker it can be [`Job search tracker.base`](upgrading.md#rename-the-board) |
| `Status.md` | What needs you, then the runs, the watcher and the AI: what `./rolecrawl status` says |
| `Status values.md` | A note that makes Obsidian offer you every status. Its warning about a property's type is expected |
| `Roles/` | A folder for each role, with [its five notes](board-reference.md#role-notes), its CV and its letter |
| `Archive/` | The roles you moved to Not applying |
| `Runs/` | [A note for each run](board-reference.md#the-run-note) |
| `.bin/` | [The bin](undo.md#the-bin), where each folder has an `About this.txt` that says when it goes |

A role's folder can also have `Earlier documents/`, with the CV and letter from before a new draft for a role that you applied for. Nothing deletes those. A hidden `.applied` there keeps the documents of a role that you may have applied for [out of the bin](undo.md#what-is-deleted-and-what-never-is).

### In .obsidian

| File | What it is |
|---|---|
| `snippets/job-tracker.css` | The board's colours. Change them in [your own copy](customising.md#change-a-file-for-yourself), as an upgrade can replace this one |
| `types.json` | What Obsidian takes each property for. rolecrawl adds its own and keeps the rest |

If your sync tool leaves `.obsidian` out, [set the type of `status` on that device](vault-sync.md#a-device-that-gets-no-obsidian-folder) yourself.

### If you set documents_dir

The CVs and letters go to `<documents_dir>/<Company>, <Role> - <Location>/` in place of the role's folder. The bin for them is `<documents_dir>/.bin/`.

<a id="how-files-are-named"></a>

## 🔤 How files are named

| What | Its name |
|---|---|
| A role's folder | `<Company>, <Role> - <Location>`, up to 120 characters |
| Its CV | `<Your name> - <Company>.html`, with the PDF beside it |
| Its cover letter | `<Your name> - Cover letter (<Company>).html`, with the PDF beside it |
| A run's note | `<date>-<time>.md`, by when the run started, such as `2026-12-23-1830.md` |

A character that no file name can hold on Linux, macOS or Windows is left out, and so are Obsidian's `#`, `^`, `[` and `]`. So a company called `Acme / Labs` gives `<Your name> - Acme Labs.html`.

On Windows, a path of 260 characters or more stops the command with a message, unless long paths are on. [Every rule for a name](development/board-and-watcher.md#the-files-in-the-vault-and-how-they-are-named) is with the files' details.

<a id="outside-these-folders"></a>

## 🧭 Outside these folders

| File | What it is |
|---|---|
| `~/rolecrawl-demo/` | What `./rolecrawl demo` made, with nothing of yours. Delete it when you have seen it |
| `~/.config/systemd/user/rolecrawl*` | On Linux, the timer and the services that `./rolecrawl schedule` wrote |
| `~/.config/systemd/user/<unit>.<date>-<time>.bak` | One of those that you had edited, from before it was written again |
| `$XDG_RUNTIME_DIR/rolecrawl-told` | On Linux, an empty file that stops a second alert about the same run |
| `~/Library/LaunchAgents/rolecrawl.watch.plist` | On macOS, what starts the watcher when you log in |
| The task `rolecrawl\watch` | The same on Windows, in Task Scheduler |

`./rolecrawl schedule --off` takes away the one on macOS and on Windows. On Linux, [Uninstall](operations.md#uninstall) says how.

<a id="csv-export"></a>

## 📤 CSV export

`./rolecrawl export` writes every role, one a line, as [Looking back](look-back.md) shows. With `tracker_csv_file` set, each run writes that file too. rolecrawl never reads either back.

The columns, in order:

```text
company, role, advert, source, location, employment,
pay_min, pay_max, pay_basis, pay_advertised,
skills, values, confidence, years_asked, needs_check, research,
status, listing, found, posted, closes, applied, advert_changed,
follow_up, contact, referral, why_not, tags, motivation,
dealbreaker, website, archived, folder
```

[Role properties](board-reference.md#role-properties) says what most of them hold. A new one goes in before `archived`, so the columns before it stay where they are.

| Column | What it holds |
|---|---|
| `pay_min`, `pay_max` | A year's pay, in the currency of your settings |
| `why_not` | The same as `dealbreaker`, under its earlier name |
| `archived` | `true` for a role in `Archive/`, and `false` otherwise |
| `folder` | The name of the role's folder |

### How each value is written

| Value | In the file |
|---|---|
| A date, a number | As in the note: `2026-01-31`, `60000` |
| A box to tick | `true` or `false` |
| A list | Its items in one field, with `; ` between them |
| Text over several lines | Kept, inside quotes |
| Text that starts with `=`, `+`, `-` or `@` | With a `'` in front, so that a spreadsheet never runs it as a formula |

### The file itself

| Rule | What it means |
|---|---|
| Its name | It ends in `.csv`, and is never inside rolecrawl's own folder |
| A file that is there | It is replaced without a question |
| Who can read it | You alone, on Linux and macOS. On Windows, whoever can read its folder |
| Its format | [RFC 4180](https://www.rfc-editor.org/info/rfc4180/): commas, quotes where needed, and CRLF at the end of a line |
| Its text | UTF-8, with a byte order mark for Excel. On stdout there is no such mark |
| A role that cannot be read | It is left out, with a warning. The exit code is still 0 |
| No `Roles/` folder | Nothing is written, and the exit code is 1 |

The roles come in the order of their folders, those in `Archive/` last, and the cards that you add are not among them. [The CSV export](development/board-and-watcher.md#the-csv-export) has the rare cases, such as a symbolic link.

<a id="linux-macos-and-windows"></a>

## 🌍 Linux, macOS and Windows

<!-- Written from src/rolecrawl/systems.py by scripts/build_reference.py: change it there, then run that. -->

rolecrawl runs on Linux, macOS and Windows. Developing rolecrawl itself needs Linux or macOS. This table has everything that differs between the three.

| | Linux | macOS | Windows |
|---|---|---|---|
| Supported | Yes | Yes | Yes, to run it. Developing rolecrawl needs Linux or macOS |
| How to get it | A clone of the repository, or `pipx install rolecrawl` | A clone of the repository, or `pipx install rolecrawl` | `pipx install rolecrawl`, which gives `rolecrawl.exe` and is recommended; or a clone of the repository |
| How a command is typed from a clone, and how messages name it | `./rolecrawl <command>` | `./rolecrawl <command>` | `python rolecrawl <command>`, since Windows runs no shebang line |
| Your settings, the key file and your own copies | `~/.config/rolecrawl/` | `~/.config/rolecrawl/` | `%APPDATA%\rolecrawl\` |
| Data worth backing up | `~/.local/share/rolecrawl/` | `~/.local/share/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\data\` |
| History between runs, and the logs | `~/.local/state/rolecrawl/` | `~/.local/state/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\state\` |
| The cache | `~/.cache/rolecrawl/` | `~/.cache/rolecrawl/` | `%LOCALAPPDATA%\rolecrawl\cache\` |
| A `\` in `tracker_folder` | Part of a folder's name | Part of a folder's name | Between folders, as `/` is |
| `~name` in `tracker_csv_file`, for another user's folder | That user's folder | That user's folder | Refused, since Windows only guesses where it is |
| A warning when the key file can be read by other users | Yes | Yes | No: Windows keeps no such permission |
| Moving a file another program has open | Done at once | Done at once | Tried again for up to 2 seconds |
| A path of 260 characters or more | Written | Written | Stops the command, unless long paths are on |
| What `rolecrawl schedule` sets up | A systemd timer for the runs and a service for the watcher, or lines for `crontab -e` without systemd | A LaunchAgent that starts the watcher at login, and the watcher starts the runs | A Task Scheduler task that starts the watcher at logon, and the watcher starts the runs |
| Runs and the watcher while you are logged out | With `loginctl enable-linger`, run once; with cron, yes | No: a LaunchAgent runs only while you are logged in | No: the task runs only in your own session, while you are logged on |
| A run missed while the computer was off or asleep | Run at the next start or login; skipped with cron | Run on waking or at the next login, the same day only | Run on waking or at the next logon, the same day only |
| The watcher, when it stops | Started again after 30 seconds, if it stopped with an error; with cron, left stopped | Started again after 30 seconds, however it stopped | Started again every minute, up to 255 times, if Task Scheduler counts it as failed |
| Where the browser that prints PDFs is looked for | `CHROME_PATH`, then `PATH`, then Playwright's copy | `CHROME_PATH`, then `PATH`, then Chrome, Chromium or Edge in `/Applications`, then Playwright's copy | `CHROME_PATH`, then Chrome, Chromium or Edge where their installers put them, then Playwright's copy |
| The text `check` reads from a PDF | `pdftotext` (`poppler-utils`), else the HTML | `pdftotext` (`brew install poppler`), else the HTML | `pdftotext` (poppler from conda-forge or Scoop), else the HTML |
| How it is tested | In CI on every change, and by hand | In CI on every change | In CI on every change |
| How Claude Code (`claude`) is found | On `PATH`, and in the newest Node that nvm installed | On `PATH`, and in the newest Node that nvm installed | `claude.exe` on `PATH`. An npm install's `claude.cmd` stops with how to install `claude.exe` |
| Colour and bold text | At a terminal | At a terminal | At a console that takes escape codes |
| A role's folder still refused a move to Archive after 2 hours | Never: a refused move is reported as an error at once | Never: a refused move is reported as an error at once | One alert naming the folder, and it is still tried at every look |
| A note only in the cloud, such as an iCloud Drive or OneDrive placeholder | Read as any note | Left unread by the watcher until it is downloaded | Left unread by the watcher until it is downloaded |
| Desktop alerts | Through `notify-send`, where it is installed, with rolecrawl's mark | Through `osascript`, without the mark | None: alerts go to `notify_url` |

<a id="tested-on"></a>

## 🧪 Tested on

| System | Tested on every change | Tried by a person |
|---|---|---|
| Linux | Yes | Yes |
| macOS | Yes, when GitHub has a Mac free | Not yet |
| Windows | Yes | Not yet |

If you use rolecrawl on a Mac or a Windows computer, please [say what works and what fails](https://github.com/sgarciagallego/rolecrawl/issues). [What the tests prove](development/releases-and-ci.md#tested-on-macos-and-windows) lists what nobody has tried.

---

[All guides](README.md)
