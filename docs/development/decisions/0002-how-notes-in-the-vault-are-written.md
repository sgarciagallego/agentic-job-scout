<!-- Diátaxis: explanation -->
# 0002. How notes in the vault are written

## Status

Accepted, 2026-12-21

## Context

rolecrawl writes notes into the user's Obsidian vault while the user may have the same note open, on this machine or on another device through a sync tool. A baseline audit on 2026-12-21 found five ways this goes wrong or could:

- **Deep research reverts a card.** `research.deep` read a role's `Index` note, waited up to 15 minutes for Claude, then wrote back the text it had read with `research: true` added. A card moved, or a line typed, during the wait was undone (finding 22).
- **`./rolecrawl draft` set Drafting from any status** with no `only_from`, so it could overwrite a move the user had just made (finding 23).
- **`./rolecrawl restore` wrote the status itself**, bypassing `draft.set_status` (finding 24).
- **`draft.set_status` takes no lock** between reading the note and writing it (finding 34). Neither Obsidian nor a sync tool takes or respects a lock on a note, so none is available to take. The gap between the read and the write is the time `set_field` takes, well under a millisecond.
- **Notes are written in place with `Path.write_text`**, while rolecrawl's own state files are written to a temporary file and renamed into place (`common.save_state`). An in-place write truncates the file first, so a reader that looks mid-write could see an empty or partial note (finding 33).

The first three are lost updates over a window of seconds to minutes. The fourth is the same kind over a window too short to matter in practice. The fifth is a different risk: a torn read. A temporary file and a rename fixes a torn read but not a lost update, since the rename still replaces whatever the user saved in between.

### What the tools do

- **Obsidian** "automatically refreshes your vault to keep up with any external changes" ([How Obsidian stores data](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Files%20and%20folders/How%20Obsidian%20stores%20data.md)). Its help does not say how it treats a file replaced by a rename rather than modified in place, or what happens to an open editor when that happens. A reply on the Obsidian forum says "We do not support/ignore complitely hidden files" ([forum thread on links to dot files](https://forum.obsidian.md/t/links-to-files-starting-with-dot-break/43105)), but the page does not show whether its author speaks for Obsidian, and the help pages do not say that a file or folder starting with a dot is left out of the vault.
- **Syncthing** writes received files the same way `save_state` does: "Syncthing never writes directly to a destination file. Instead all changes are made to a temporary copy which is then moved in place over the old version", named `.syncthing.original-filename.ext.tmp` ([Syncing](https://raw.githubusercontent.com/syncthing/docs/main/users/syncing.rst)). Its watcher waits: "The watcher does not immediately schedule a scan when a change is detected", collecting changes for 10 seconds, and a full scan runs hourly. A change on two devices at once leaves a `.sync-conflict-` copy, which then syncs everywhere.
- **Self-hosted LiveSync** syncs ordinary notes separately from hidden files. Hidden File Sync is optional, scans on an interval (`syncInternalFilesInterval`), and "An empty target list includes every otherwise eligible hidden file" ([Hidden File Sync](https://raw.githubusercontent.com/vrtmrz/obsidian-livesync/main/docs/tips/hidden-file-sync.md)). Its settings note that "An edit made outside the normal file-event path which preserves its exact modification time and size" can go unnoticed at start-up, and conflicts are merged automatically "only when the available revision history supplies a safe shared base" ([Settings](https://raw.githubusercontent.com/vrtmrz/obsidian-livesync/main/docs/settings.md)).
- **Python's `os.replace`** is atomic on POSIX when it succeeds, but "The operation may fail if *src* and *dst* are on different filesystems" ([os](https://raw.githubusercontent.com/python/cpython/main/Doc/library/os.rst)). The temporary file must therefore sit on the vault's own file system, which in practice means inside the vault, beside the note.

### What could not be established

- Whether Obsidian, on Linux, macOS or Windows, treats a note replaced by a rename as an edit or as a delete and a new file, and whether an open editor keeps its cursor and undo history either way.
- Whether Obsidian or LiveSync has ever read a rolecrawl note mid-write. No such report exists in this project, and neither tool's documentation says how it reads a file that is still being written.
- Whether a dot-named temporary file beside a note would be picked up by LiveSync's Hidden File Sync or a Syncthing full scan in the few milliseconds it exists. Both scan on an interval, so it is unlikely but possible, and a file caught that way would sync to every device as a stray.
- What a rename does to other things a note carries: its creation time (Obsidian's `file.ctime`), extended attributes, or a symbolic link in place of the note. A rename gives the note a new file, so these can change. The tracker does not use `file.ctime` today, but a user's own Bases view might.

## Decision

The evidence does not clearly favour changing how notes are written. A rename fixes a torn read that nobody has seen, does nothing for the lost updates that have been seen, and brings its own unknowns: how Obsidian treats a replaced open note, a temporary file a sync tool may copy, and a changed creation time. We will keep writing notes in place, and fix the lost updates instead:

- **Every status change goes through `draft.set_status`, and `only_from` is now required.** It reads the note again and writes only if the status is still the one the work expected. `./rolecrawl draft` passes the status it just read; `roles.restore` does the same and stops with a message if it changed. A test reads every module and fails if anything else calls `set_field` on `status`, or calls `set_status` without `only_from`.
- **Deep research reads the `Index` note again when Claude answers,** and adds `research: true` to that fresh text, so a move or an edit made during the wait is kept.
- **The window inside `set_status` is accepted.** It lasts as long as `set_field` takes. No lock exists that Obsidian or a sync tool would honour, so a shorter window is the only fix, and this one is already as short as a read and a write allow.
- **`write_text` stays for notes.** If a torn read is ever seen, a later note can revisit this with that evidence. It should then put the temporary file beside the note with a dot name, test what Obsidian does with an open note, and say what it does to `file.ctime`.

This was checked against the [vault writes](../checklists/vault-writes.md) and [documentation](../checklists/documentation.md) checklists. The vault writes checklist gains one item: a note read before a long wait is read again just before the write.

## Consequences

- A card the user moves is no longer moved back by deep research, `./rolecrawl draft` or `./rolecrawl restore`.
- `./rolecrawl draft` and `./rolecrawl restore` can now stop with "changed while" if the note changes in the instant they start. The user runs the command again. [Running and fixing it](../../operations.md#fixing-it) says so.
- Code that sets a status must name the status it expects. That is a little more to write, and the test makes it impossible to forget.
- Deep research still rewrites the whole `Company` note, as [How it works](../../how-it-works.md#company-research) says it does. An edit the user makes to that note during the 15 minutes is replaced, as before.
- A torn read remains possible in principle. Nothing a user does changes, and this is not a breaking change.
