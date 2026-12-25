<!-- Diátaxis: explanation -->
# 0002. How notes in the vault are written

## 🚦 Status

Accepted, 2026-12-21. Extended by [0023](0023-a-note-is-never-lost-to-a-cut-write.md), which covers a full disk and a stopped program, and by [0064](0064-a-stop-or-a-save-at-the-wrong-moment.md), which narrows the gap below.

## 🧩 Context

rolecrawl writes notes into a vault that the user may have open, on this machine or on another device through a sync tool. Two different things can go wrong:

- **A lost update.** A slow step writes back text that it read minutes earlier, and undoes a card the user moved or a line they typed in between. Deep research, `draft` and `restore` could all do this.
- **A torn read.** `Path.write_text` empties the file before it writes. So another program that reads at that moment could see an empty or a partial note.

A temporary file and a rename prevents a torn read, but not a lost update: the rename still replaces what the user saved. Syncthing writes that way: "all changes are made to a temporary copy which is then moved in place over the old version" ([Syncing](https://raw.githubusercontent.com/syncthing/docs/main/users/syncing.rst)).

Obsidian "automatically refreshes your vault to keep up with any external changes" ([How Obsidian stores data](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Files%20and%20folders/How%20Obsidian%20stores%20data.md)). No documentation was found for these questions:

- whether Obsidian takes a replaced note for an edit, or for a deletion and a new file
- whether an open editor keeps its cursor and its undo history
- how Obsidian or Self-hosted LiveSync reads a file that is still being written

## 🎯 Decision

We will keep writing notes in place, and prevent the lost updates:

- **Every change of status goes through `draft.set_status`,** with the status it expects in `only_from`. It reads the note again, and writes only if that status is still there. A test fails on any other way of setting a status.
- **A note read before a long wait is read again just before it is written.** So a move or an edit made during the wait is kept.
- **The gap inside `set_status` is accepted.** It lasts as long as one read and one write.

The rules are in the [vault writes checklist](../checklists/vault-writes.md).

We rejected:

- **A temporary file and a rename for notes.** A lost update is the likelier fault: a slow step holds old text for minutes. A torn read needs a read during one short write. The rename also brings unknowns of its own. Obsidian does not say what it does with an open note that is replaced. A sync tool may copy the temporary file to every device. The note's creation time, extended attributes or symbolic link can change. If a torn read is ever seen, a later note can look at this again with that evidence. The temporary file must then sit beside the note, because `os.replace` may fail across file systems.
- **A lock against Obsidian or a sync tool.** Neither takes one or respects one. rolecrawl's own processes do share one while they read and write a note (`common.note_lock`).

## 📈 Consequences

- A card the user moves stays moved, whatever rolecrawl was doing meanwhile.
- `./rolecrawl draft` and `./rolecrawl restore` can stop with "changed while" when the note changes as they start. The user runs the command again.
- Code that sets a status must name the status it expects.
- Deep research replaces sections of the `Company` and `Application` notes. It reads each note just before it writes, so an edit made while it runs is there. The text it replaces moves to "Earlier research" in the same note.
- A torn read remains possible in principle.
