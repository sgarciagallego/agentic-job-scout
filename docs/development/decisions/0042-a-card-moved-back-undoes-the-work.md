<!-- Diátaxis: explanation -->
# 0042. A card moved back undoes the work

## 🚦 Status

Accepted, 2026-12-23. It builds on the bin of [0041](0041-a-bin-that-empties-after-30-days.md).

## 🧩 Context

Moving a card forward makes things: research at To add, a CV and cover letter at To draft. Moving it back left them all in place, so a bad letter stayed beside the role, and a person had to find and delete it. Nothing did poor research again.

Being able to undo what a drag did is a basic of good interfaces ([Nielsen Norman Group](https://www.nngroup.com/articles/user-control-and-freedom/)). But this undo takes work away because one property changed. A sync tool, an old copy of a note or rolecrawl itself can change that property too.

## 🎯 Decision

| Move | What happens |
|---|---|
| Ready to apply or Draft failed, to Shortlisted | The CV and cover letter go to the bin |
| Shortlisted, to To add | The advert is read again, the company is researched again, and the old research goes to the bin. The card returns to Shortlisted |
| Ready to apply or Draft failed, to To add | Both |

It waits a minute, as Not applying does, so a slip can be dragged back. What an employer may have stays, by the test of 0041.

**When the watcher is not certain that you moved the card, nothing is taken away.** `cards.json` keeps what is known of each card, and [The board and the watcher](../board-and-watcher.md#how-the-watcher-tells-that-you-moved-a-card-back) has the conditions. They rest on two facts:

- A drag changes the status and nothing else. We tested it on Obsidian 1.16.2.
- Sync tools keep the time a note was saved. Syncthing lists it among what is "*always* synchronized" ([Syncthing](https://raw.githubusercontent.com/syncthing/docs/main/users/faq-parts/general.rst)). LiveSync Bridge gives each file it writes the time it came with ([its code](https://raw.githubusercontent.com/vrtmrz/livesync-bridge/main/PeerStorage.ts)).

Documents need one thing more: the watcher was looking, in the two minutes before it saw the move. Otherwise the card may have been in Applied meanwhile. Research is never sent to anyone, so there the move counts whenever it was made.

**The new research is ready before the old goes, and is paid for once.** All that can stop the work is tried before Claude is asked. What comes of asking is kept until the notes have it. A stop during the call ends the try, as it may be paid for.

**Only text that rolecrawl knows it wrote is taken away.** `cards.json` keeps a fingerprint of each section as it was written. One that has changed since moves to "Earlier research" in its note. The ratings, the pay and the summary in `Index` stay, as you may have corrected them.

**A role at To add is not a card you add.** One is an `Index` in its folder, the other a note beside the folders. They take turns, and the day's limit and the wait for Claude hold for both.

**`Status values.md` makes Obsidian offer every column.** Obsidian has no list of options for a property. It offers the values the vault already has, which its help does not say. One note with all of them as a list is enough. Obsidian would then take `status` for a list everywhere, so `types.json` says it is text.

We rejected:

- **Acting on the status alone,** as the watcher does for To draft. Every role in Shortlisted would look moved back.
- **A record in the note itself.** It is one more property to sync, and an old copy would bring an old record.
- **File events,** which say that a note changed and never who did it.
- **Rating the role again.** It costs a second call, and could take away what you corrected.
- **A plugin for the list of statuses.** The note does it without one.

This was checked against the [code](../checklists/code.md), [vault writes](../checklists/vault-writes.md), [board, notes and alerts](../checklists/board.md), [applications](../checklists/applications.md), [personal data](../checklists/personal-data.md), [fetching](../checklists/fetching.md), [settings](../checklists/settings.md), [terminal output](../checklists/terminal-output.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- The watcher sometimes keeps what you wanted gone. Moving the card forward and back once more, while it runs, takes it away.
- [Two cases can still pass for your move](../board-and-watcher.md#how-the-watcher-tells-that-you-moved-a-card-back), and then only the bin helps.
- `./rolecrawl watch --once` undoes nothing, as it never waits the minute.
- A plugin that writes to `Index` on every save makes the watcher uncertain. One that writes only a date or a time, in a property of its own, does not.
- Research done again costs one call to Claude, and the next draft pays for the research in depth again.
- The company facts in the `Index` summary can be older than the `Company` note.
- `Status values.md` shows Obsidian's warning about a property's type, as it holds a list where every other note has text.
