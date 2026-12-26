<!-- Diátaxis: reference -->
# Files that a run and the watcher share

For contributors: how a run and the watcher save the same files without losing anything. [How it works](../how-it-works.md) is the short version, for users.

<a id="shared-files-and-the-lock"></a>

## 🔐 Shared files and the lock

A run and the watcher are separate programs, and both save some of the same files. They take turns through one lock on `state.lock`, in your state folder. The lock binds rolecrawl's own programs only. Obsidian and your sync tool neither take a lock on a note nor respect one. So [the watcher's own rules](board-and-watcher.md#the-watcher) do that work. It waits until a note is still, and changes a status only if it is the one it expected.

- A program holds the lock only while it reads and writes those files, which takes milliseconds. It never holds it while it waits for a website or for the AI.
- Each change is made to the file as it is at that moment, never to a copy read earlier. So a run that reviews for ten minutes keeps what the watcher saved meanwhile.
- A program that finds the lock taken tries again for up to a minute. Then that step stops with a message to try again in a minute. Nothing is half written.
- Three saves only save time, or a request: robots.txt, salary figures and the sites that asked for a rest. When the lock stays busy, the work carries on without that copy.
- A change to a role's notes, a run note or `watch.json` waits ten seconds at most, then goes ahead without the lock. So a run that hangs never stops a card or a finished draft.
- An answer from the AI is kept even when the lock stays busy while its cost is recorded. The log says how much `usage.json` is missing.
- A call to the AI goes ahead when the lock stays busy while it is counted, and is added to the next count. After three such calls, calls stop until one is counted.
- If a program crashes or is stopped while it holds the lock, your computer releases it, and the next one carries on. On Windows that can take a moment: it ["depends upon available system resources"](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-lockfileex).
- rolecrawl never deletes `state.lock`, and neither should you while it runs. Two programs could then each lock a different file, and both would write.
- Threads inside one program take turns too, so drafts the watcher writes at the same time never clash.

The lock covers these:

| What | Where |
|---|---|
| The adverts already seen, their fingerprints, each site's robots.txt, the month's API use and the day's count of calls | `seen.json`, `fingerprints.json`, `robots.json`, `usage.json` in your state folder |
| The sites that asked to be left alone, and until when | `rests.json` in your state folder |
| The last look at the bin | `bin.json` in your state folder |
| Which messages and mistakes you have been told of | `notices.json` in your state folder |
| What is known of each card | `cards.json` in your state folder |
| What the watcher has done and has yet to do. `init` adds the cards whose old status it renames | `watch.json` in your state folder |
| The job boards your runs found, and published salary figures | `companies.json`, `market_pay.json` in your data folder |
| The AI's verdicts for the day | `reviews/<date>_reviewed.json` in your data folder |
| The status note | `Status.md` beside the tracker |
| A new role's notes, with the check that it is not already tracked | The role's folder in `Roles/` |
| Each later change to a role's `Index`, `Company`, `Application` or `Preparation` note | The same folder |
| Giving an older role the format of today, all of its notes at once | The same folder, and `older-notes.json` in your state folder |
| The run note | `Runs/` |
| Giving older notes the clearer properties or taking their titles out, one note at a time | `Roles/`, `Archive/` and `Runs/` |

The lock works between programs on one computer. Keep the state folder on a local disk: over a network file system, the lock may fail to keep them apart. On NFS, for example, Linux [turns this lock into a byte-range lock on the whole file](https://man7.org/linux/man-pages/man2/flock.2.html). A mount option can keep such locks local to one computer, and another computer then never sees them.

### A draft that is cut off

- **Ctrl+C on `./rolecrawl draft`** puts the card back where it was. A card that was in Drafting already goes to To draft.
- **A draft that is killed,** or lost when the computer stops, leaves its card in Drafting. The watcher moves it into To draft, and drafts it again. That happens once, as each draft is paid for. Cut off a second time in a row, the card goes to Draft failed, with an alert. With no watcher running, that waits until one starts. Or run `./rolecrawl draft` again.
- **A draft whose vault goes away** leaves its card in Drafting too, as no note can be written. It says so, and it counts as one that was cut off once the vault is back. So does a draft that fails while a full disk or a sync tool refuses its card's note.
- **A draft still going** is left alone. A second draft of the same role on that computer stops with a message.
- **A draft on another computer** that shares the vault is left alone too, except when the watcher starts. It then takes every card in Drafting for its own.

To tell these apart, each draft and the watcher lock a small file in `working/`, in your state folder. The system releases the lock however the program ends.

### A write that is cut off

A note is emptied before it is filled, so a full disk or a stopped program could leave it empty. rolecrawl saves the text in your state folder first, in `writing/`, readable only by you. The saved text is removed once the note is whole.

- **A write that fails** leaves the note as it was.
- **Several notes that belong together** are saved in one file first, as when an older role gets the format of today. If one cannot be written, the ones before it get their old text back. If the program is stopped, the next command writes the rest. A note that you save in that moment keeps your text, and the others go back.
- **A note that was cut off** is finished when the next command starts, or at the watcher's next look. That takes a few seconds when the watcher starts again by itself.
- **A note you save while rolecrawl changes it** keeps your text. rolecrawl looks at the note once more just before it writes. If it changed, rolecrawl reads it again and works from that.
- **A note you changed after a write was cut off** is left as it is. When it is one of several that belong together, the others still get their new text. So is one that is no longer in the vault your settings name. One that is not there, because it was moved, deleted or never made, is not made again. A warning and an alert name the note, and the file in your backups folder that has its full text.
- **Lines you deleted from the end of a cut note** come back once, as nothing tells them from lines the stop cut off. The message says so.
- **A note that is only in the cloud** waits until it is downloaded. A vault on a drive that is not connected waits too.

When the disk is still full, rolecrawl tries again a minute later at the earliest. The board's files and `.obsidian/types.json` are written the same way. So is each note `./rolecrawl init` changes, such as one whose links it corrects. [Decision 0023](decisions/0023-a-note-is-never-lost-to-a-cut-write.md) says why it works this way.

Notes are written with LF line endings on every system, Windows included. Obsidian's editor joins lines with LF when it saves. So opening a note there makes no new revision for your sync tool over line endings alone.

On Windows, an `APPDATA` or `LOCALAPPDATA` that is unset or relative is read as `AppData\Roaming` or `AppData\Local` in your profile folder. The folders are Microsoft's [known folders](https://learn.microsoft.com/en-us/windows/win32/shell/knownfolderid): the settings in the roaming one, and the rest in the one that stays on the machine.

<a id="what-each-saved-file-holds"></a>

## 🧾 What each saved file holds

[Files and folders](../files.md) is the short list, for users.

Most files that are damaged stop what needs them, and the message says what to do. One in another form than rolecrawl's, such as `null`, is damaged too. `robots.json`, `rests.json`, `market_pay.json` and `registry.json` never stop anything. They hold only what a site said, so a damaged one counts as empty and is started again. A new file needs its name in `OURS` in `saved_files.py`, or `status` does not look at it.

### Worth backing up: `~/.local/share/rolecrawl/`

| File | What it is |
|---|---|
| `companies.json` | The job boards your runs found, added to the shipped list |
| `reviews/<date>_reviewed.json` | The AI's verdict on every advert it reviewed that day, or the error of a review that failed. Kept, because calibration reads them all. The verdict on a role you added yourself also has `by_hand`, and `would_drop` with the reasons a run would have left it out. A run's own verdict on the same advert is kept beside it. `by` says which AI and model gave the verdict. An entry from before that was kept has none |
| `reviews/<date>_reviewed.json.damaged` | A reviews file that could not be read, set aside as it was. The calibration report leaves its verdicts out. Delete it if you do not need them |
| `market_pay.json` | Published salary figures, fetched at most once every 30 days |
| `backups/migrate-roles-<date>-<time>/` | A copy of the Roles folder taken by `./rolecrawl migrate --apply` |
| `backups/restructure-roles-<date>-<time>/` | A copy of the Roles folder taken by `./rolecrawl init` before it converted role notes to the Company and Application layout |
| `backups/rename-statuses-<date>-<time>/` | A copy of the Roles folder, the tracker's base file, CSS snippet and `types.json`, taken by `./rolecrawl init` before it renamed Generate to To draft |
| `backups/tracker-<date>-<time>/` | A copy of the tracker's base file, CSS snippet and `types.json`, taken by `./rolecrawl init` before it rewrote views that were out of date. It has the base file alone when only its folder, a label or a column's name changed |
| `backups/change-notes-<date>-<time>/` | A copy of each note `./rolecrawl init` gave the clearer properties or took the title out of, made before it changed the note. An older copy is in `remove-headings-<date>-<time>` |
| `backups/unfinished-notes/` | The full text of each note that was cut off while it was written, and that you had changed or moved since. Each file is named after the role, the note and the time. Delete one once you have what you need from it |

### History between runs: `~/.local/state/rolecrawl/`

| File | What it is |
|---|---|
| `seen.json` | Every advert already reviewed. To have one reviewed again, [add it](../add-an-advert.md#review-a-role-again). An address after `declined: ` is an advert that the AI has declined ([When a review fails](pipeline.md#when-a-review-fails)) |
| `fingerprints.json` | A code made from each reviewed advert's title, location, pay and text, to spot edits. It says whether they are a job feed's words or the employer's ([Edited adverts](pipeline.md#edited-adverts)) |
| `rated.jsonl` | The AI's verdicts in a run that has not ended, one on each line, under a code made from the whole question ([Money and limits](ai-calls.md)). Only you can read it. A run that ends removes the ones it used, unless a role could not be written. The rest go after 14 days |
| `older-notes.json` | The AI's answer for each older role that could not be moved yet, under a code made from what it was sent. It goes once the role is moved |
| `source_health.json` | Whether each job board and feed answered, how many adverts it gave, and in `why` the reason for one that was not read (`web.Refusal`). `until` is the time when its site may be asked again, if the site asked for one |
| `board_only.json` | Companies seen only on job boards, with the days each was seen |
| `direct_misses.json` | Companies with no job board of their own found, left for a week before looking again. One is not written down while a site that may hold it is left alone |
| `registry_status.json` | What each job board said to discovery: `ok`, `busy` for one whose platform refused, and `down` for one with no answer, skipped for a week |
| `discover_last.json` | When discovery last ran, and how many job boards it checked and kept |
| `missing.json` | Tracked roles missing from their job board, counted until a second miss marks them Closed |
| `robots.json` | Each site's robots.txt, read again after a day. A copy stays for 30 days, for when the site cannot give a new one |
| `rests.json` | Until when each site that asked for fewer requests is left alone, by a run, the watcher and an add ([decision 0077](decisions/0077-a-rest-that-both-programs-keep.md)). It is written when a site refuses, and read without the lock before each request. Without it, a program knows only what a site told it itself |
| `bin.json` | The day [the bin](../undo.md#the-bin) was last looked at |
| `cards.json` | For each role on the board, its last known status, when its note was saved with it, and its advert's link. A role with no link has its company and job title here instead. Also, fingerprints of the note's text and of the research rolecrawl wrote. They tell the watcher [that you moved a card back](board-and-watcher.md#how-the-watcher-tells-that-you-moved-a-card-back). For a card you moved to Applied, the day is here too, until the note has it. So is whether the card ever left that column, or a later one, with no date. While a company is researched again, the AI's answer and the advert's text are here too, until the notes have them. All this goes within a day once the role's folder is gone from `Roles/` and `Archive/`. What still waits for its notes stays for up to 30 days, as you may only have renamed the folder. It never goes to a role with another advert. Without this file, rolecrawl cannot tell which research it wrote, so none of that goes to the bin |
| `feeds.json` | When a run last read the job feeds, so that runs read them at most every six hours. A run that could reach none of them does not count |
| `usage.json` | Spend and tokens by month, for an AI paid by use. For every AI, the count of calls for each day of this month, for `max_calls_per_day` |
| `watch.json` | The last daily run `./rolecrawl watch --runs` started, whether it is still going, and the day one was last started again. The run days and times it goes by are here too, and since when. Also, the roles whose draft was cut off once, and those whose `.applied` could not be written yet. Also, for each card renamed from an old status name, the status it was last at after its draft. For each card in Adding whose review is paid for, or whose note could not be written, the status it is to be given. For each card whose note still goes to the bin, its role, a fingerprint of its text and since when. For each link added from the board, the role it became, so that [a card that comes back](board-and-watcher.md#a-card-once-its-role-is-there) is not paid for again |
| `status.json` | When the watcher of this computer last wrote in `Status.md`, and a random code for this computer. They tell it from another one that shares the vault ([decision 0081](decisions/0081-whose-stop-it-is.md)). Also, when the watcher last wrote there that it cannot start, and for what |
| `writing/` | The text of a note while it is being written, for a moment. A file stays there only when a write was cut off, and the next command puts that note right ([A write that is cut off](#a-write-that-is-cut-off)) |
| `init_answers.json` | Your answers so far in a setup that has not finished, your name and your CV's path included. It never holds a key. Only you can read it. The next `./rolecrawl init` goes on from them, and removes the file once your settings are written |
| `cv.json` | Where the CV you gave last is, so `./rolecrawl init` can name it. It holds the path alone. Only you can read it |
| `notices.json` | Which messages meant to be read once have been shown, so that they do not come back. In `lists`, each mistake in a list of your own that stopped a run or the watcher here. A number beside it counts the starts whose alert reached nobody. Both go once the list is right, so a later mistake is told again |
| `ai/codex/` | The folder that Codex uses in place of `~/.codex` when rolecrawl starts it. It holds links to your own Codex's sign-in (`auth.json`, `auth.lock`), its list of models and an identifier it makes for itself. Anything else that Codex leaves there is deleted after each call. You can delete the folder while nothing runs, unless you signed in there for rolecrawl alone |
| `state.lock` | An empty file that a run, the watcher and other commands lock in turn while they save shared files. Never delete it, even while nothing runs |
| `working/` | A small file for each role drafted on this computer. There is one each for the watcher, the run and the alert about a mistaken list too. Each is locked while that work goes on, so a draft that was cut off is known from one still going. The names are codes, and the files hold no text of yours. Never delete one while rolecrawl runs |
| `logs/pipeline.log` | What each run did, with timestamps, however it was started |
| `logs/watch.log` | What the watcher did with your cards, with timestamps. On Linux the journal has the same log lines, and warnings about the key file too. On macOS the LaunchAgent adds anything else the watcher prints |
| `logs/discover.log` | What each discovery sweep did. When a run starts the sweep, everything it prints goes here, results and messages alike, whether or not the run has `-q` |
| `logs/watch.alive` | The time the watcher last read the board, every 30 seconds or so, and whether it starts the runs (`runs=yes` or `runs=no`). When it could read every card, `looked=` says when that was, for the next watcher. [When the heartbeat is old](board-and-watcher.md#when-the-heartbeat-is-old) says what reads it |
| `logs/crash-<date>-<time>.log` | The details of a crash, for a bug report: the command, the version and the traceback |
| `logs/ai-error.log` | What the AI said the last time a call failed, with the time and the AI's name. No message, note or alert repeats it, as it can quote what the AI was sent |

Keep this folder on a local disk. On a network file system such as NFS, the lock on `state.lock` may fail to keep two processes apart ([Shared files and the lock](#shared-files-and-the-lock)).

<a id="beside-a-sync-tool"></a>

## 🔄 Beside a sync tool

rolecrawl is written to sit beside a sync tool. It waits until a note has been still for three seconds, and writes each new note once. It changes one property at a time, and never touches what you type in `motivation` or under "My notes" in a role's `Index`. Researching a role again does replace the text of its `Company` and `Preparation` notes. What may be yours there is folded under "Earlier research" in the same note, so keep your own remarks in My notes.
