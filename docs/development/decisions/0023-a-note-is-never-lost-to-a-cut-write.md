<!-- Diátaxis: explanation -->
# 0023. A note is never lost to a write that is cut off

## 🚦 Status

Accepted, 2026-12-22. [0064](0064-a-stop-or-a-save-at-the-wrong-moment.md) narrows the last consequence below.

## 🧩 Context

rolecrawl writes notes in place ([decision 0002](0002-how-notes-in-the-vault-are-written.md)). Writing in place empties a file before it fills it. So a full disk, or a program stopped at that moment, can leave an empty note where the user's own words were. Decision 0002 weighs what another program may read in between, and neither of these.

A temporary file and a rename is the usual answer. What a rename does to a note is not all known:

- Obsidian "automatically refreshes your vault to keep up with any external changes" ([How Obsidian stores data](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Files%20and%20folders/How%20Obsidian%20stores%20data.md)). It does not say what happens to an open note that is replaced.
- Syncthing leaves out its own temporary files, by their names ([Syncing](https://raw.githubusercontent.com/syncthing/docs/main/users/syncing.rst)). Its page promises nothing for another program's.
- A replaced note is a new file. Its creation time is lost, and so is a link in its place.

## 🎯 Decision

We will keep writing in place, and save the text in the state folder first. Every write of a note goes through `common.write_note`, the steps of `init` included. Some of those change notes anywhere in the vault, to correct their links.

1. The note's new text, and the text it replaces, are saved in a file that only the user can read.
2. The note is written.
3. If that fails, the old text is put back.
4. The saved file is removed.

A program stopped between these steps leaves the saved file. `common.finish_writes` deals with it when the next command starts, or at the watcher's next look. It writes only where all three of these are true:

- the note is there
- it is empty, or holds only the start of either text
- it is in the vault that the settings name now, with no link leading out

In every other case nothing is written. If the note is not whole, the saved text moves to the backups folder, and a warning and an alert name both files.

The new text is what finishes a note, because each caller builds it from the note as it is. So it holds everything the user typed. It also finishes a new note, which has no old text.

How long ago the stop was does not count. A repair can be cut off too, and it gives the note a new time. What is left of a cut note stands in the saved text word for word, so finishing it loses nothing.

A note that is not there is never made. It may have been deleted since, and nothing tells that from a stop just before it was made.

We rejected:

- **A temporary file and a rename.** It protects the text as well, with the unknowns above.
- **A check for free space.** Space can go between the check and the write, and it does nothing for a stopped program.
- **Asking the user which text to keep.** The daily run and the watcher have nobody to ask.

## 📈 Consequences

- A full disk or a stopped program costs no text, and the user does nothing to get it back.
- Each note is written twice and flushed to the disk, which takes some milliseconds more.
- Lines that somebody deleted from the end of a note after the stop, and before the repair, come back once. The message says so.
- For that moment, the state folder holds a role's private text.
- A full state folder stops the writing of notes, even when the vault has room.
- Another program can still read half a note, and a sync tool can send it. It sends the whole note after the repair.
- A line typed between the last read and the write can still be lost.
