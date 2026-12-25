<!-- Diátaxis: reference -->
# Files that a run and the watcher share

For contributors: how a run and the watcher save the same files without losing anything. [How it works](../how-it-works.md) is the short version, for users.

<a id="shared-files-and-the-lock"></a>

## 🔐 Shared files and the lock

A run and the watcher are separate programs, and both save some of the same files. They take turns through one lock on `state.lock`, in your state folder. The lock binds rolecrawl's own programs only. Obsidian and your sync tool neither take a lock on a note nor respect one. So [the watcher's own rules](board-and-watcher.md#the-watcher) do that work. It waits until a note is still, and changes a status only if it is the one it expected.

- A program holds the lock only while it reads and writes those files, which takes milliseconds. It never holds it while it waits for a website or for the AI.
- Each change is made to the file as it is at that moment, never to a copy read earlier. So a run that reviews for ten minutes keeps what the watcher saved meanwhile.
- A program that finds the lock taken tries again for up to a minute. Then that step stops with a message to try again in a minute. Nothing is half written.
- Two saves only keep a copy to save time: robots.txt and salary figures. When the lock stays busy, the work carries on without that copy.
- A change to a role's notes or a run note waits ten seconds at most, then goes ahead without the lock. So a run that hangs never stops a card or a finished draft.
- An answer from the AI is kept even when the lock stays busy while its cost is recorded. The log says how much `usage.json` is missing.
- A call to the AI goes ahead when the lock stays busy while it is counted, and is added to the next count. After three such calls, calls stop until one is counted.
- If a program crashes or is stopped while it holds the lock, your computer releases it, and the next one carries on. On Windows that can take a moment: it ["depends upon available system resources"](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-lockfileex).
- rolecrawl never deletes `state.lock`, and neither should you while it runs. Two programs could then each lock a different file, and both would write.
- Threads inside one program take turns too, so drafts the watcher writes at the same time never clash.

The lock covers these:

| What | Where |
|---|---|
| The adverts already seen, their fingerprints, each site's robots.txt, the month's API use and the day's count of calls | `seen.json`, `fingerprints.json`, `robots.json`, `usage.json` in your state folder |
| The last look at the bin | `bin.json` in your state folder |
| What is known of each card | `cards.json` in your state folder |
| The job boards your runs found, and published salary figures | `companies.json`, `market_pay.json` in your data folder |
| The AI's verdicts for the day | `reviews/<date>_reviewed.json` in your data folder |
| The status note | `Status.md` beside the tracker |
| A new role's notes, with the check that it is not already tracked | The role's folder in `Roles/` |
| Each later change to a role's `Index`, `Application` or `Company` note | The same folder |
| The run note | `Runs/` |
| Giving older notes the clearer properties or taking their titles out, one note at a time | `Roles/`, `Archive/` and `Runs/` |

The lock works between programs on one computer. Keep the state folder on a local disk: over a network file system, the lock may fail to keep them apart. On NFS, for example, Linux [turns this lock into a byte-range lock on the whole file](https://man7.org/linux/man-pages/man2/flock.2.html). A mount option can keep such locks local to one computer, and another computer then never sees them.

### A draft that is cut off

- **Ctrl+C on `./rolecrawl draft`** puts the card back where it was. A card that was in Drafting already goes to To draft.
- **A draft that is killed,** or lost when the computer stops, leaves its card in Drafting. The watcher moves it to To draft, and drafts it again. That happens once, as each draft is paid for. Cut off a second time in a row, the card goes to Draft failed, with an alert. With no watcher running, that waits until one starts. Or run `./rolecrawl draft` again.
- **A draft whose vault goes away** leaves its card in Drafting too, as no note can be written. It says so, and it counts as one that was cut off once the vault is back. So does a draft that fails while a full disk or a sync tool refuses its card's note.
- **A draft still going** is left alone. A second draft of the same role on that computer stops with a message.
- **A draft on another computer** that shares the vault is left alone too, except when the watcher starts. It then takes every card in Drafting for its own.

To tell these apart, each draft and the watcher lock a small file in `working/`, in your state folder. The system releases the lock however the program ends.

### A write that is cut off

A note is emptied before it is filled, so a full disk or a stopped program could leave it empty. rolecrawl saves the text in your state folder first, in `writing/`, readable only by you. The saved text is removed once the note is whole.

- **A write that fails** leaves the note as it was.
- **A note that was cut off** is finished when the next command starts, or at the watcher's next look. That takes a few seconds when the watcher starts again by itself.
- **A note you changed in the meantime** is left as it is. So is one that is no longer in the vault your settings name. One that is not there, because it was moved, deleted or never made, is not made again. A warning and an alert name the note, and the file in your backups folder that has its full text.
- **Lines you deleted from the end of a cut note** come back once, as nothing tells them from lines the stop cut off. The message says so.
- **A note that is only in the cloud** waits until it is downloaded. A vault on a drive that is not connected waits too.

When the disk is still full, rolecrawl tries again a minute later at the earliest. The board's files and `.obsidian/types.json` are written the same way. So is each note `./rolecrawl init` changes, such as one whose links it corrects. [Decision 0023](decisions/0023-a-note-is-never-lost-to-a-cut-write.md) says why it works this way.

Notes are written with LF line endings on every system, Windows included. Obsidian's editor joins lines with LF when it saves. So opening a note there makes no new revision for your sync tool over line endings alone.
