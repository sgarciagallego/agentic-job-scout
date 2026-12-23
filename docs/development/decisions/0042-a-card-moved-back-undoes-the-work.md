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

It waits a minute, as Not applying does, so a slip can be dragged back. **When the watcher is not certain, nothing is taken away,** and the role's Log says why.

**It counts as your move only when all of this holds.** `cards.json` keeps, for each role, the last status known, when the note was saved, and a fingerprint of its other text.

- That last status is known. After an update nothing is, so the first look only takes notes.
- rolecrawl did not write the status. `draft.set_status` is the one way it does, and it records each one there.
- The note was saved after the last time known. Sync tools keep that time ([Syncthing](https://raw.githubusercontent.com/syncthing/docs/main/users/syncing.rst), [LiveSync Bridge](https://github.com/vrtmrz/livesync-bridge/blob/main/PeerStorage.ts)), so an old copy that arrives late is older.
- Nothing else in the note changed with it. A drag changes the status alone. A copy edited on a device that was behind brings other changes too. Quotes do not count, as Obsidian rewrites them.

**Documents need one thing more: the watcher was looking.** It had read the note within two minutes before the move, and saw the move within two minutes. Otherwise the card may have been in Applied meanwhile. Research is never sent to anyone, so a move made while the watcher was off still does it again.

**What an employer may have stays,** by the test of 0041, wherever the card went in between.

**A card that moves while something happens to it:**

| When | Then |
|---|---|
| Within the minute | Only where it ends counts |
| During its draft | The draft finishes and stays, as it is paid for |
| While its company is researched again | The new research is saved, and the card stays where you put it |
| After you change a page of the draft | The draft stays, as you are at work on it |

A page you edited before the move goes to the bin with your edit in it, whether or not its PDF was printed again. A new draft does the same.

**A role at To add is not a card you add.** One is an `Index` in its folder, the other a note beside the folders. The role goes to Adding while it is researched. It takes its turn with the cards you add, and the day's limit and the wait for Claude hold for both. When the watcher is not certain about a role at To add, it puts the card back where it was.

**The new research is ready before the old goes.** Claude's answer is saved in `cards.json` as it arrives. A stop after that carries on from it, and a stop during the call ends the try. So neither is paid for twice. An advert that has closed or cannot be read stops it before Claude is asked. An advert you pasted is taken from the `Ad` note. When you may have applied for the role, `Ad` keeps the advert as it was then.

**The ratings, the pay and the summary in `Index` stay.** You may have corrected them, and nothing shows whose words they are. The review decided whether to shortlist the role, and you have decided that since. When the new research rates the company's values differently, or finds the role closed to your country, the Log says so.

**Only text that rolecrawl knows it wrote is taken away.** You may have typed in a section of the research. So `cards.json` keeps a fingerprint of each section as it was written. One that has changed since stays in its note, under "Earlier research", where no draft reads it. So does research from before this version.

**In the bin, `Research` holds copies of the whole notes as they were,** under their own names, so putting one back is moving a file. No command reads a note there. In `Application`, the prepared sections go, so the next draft researches the role in depth again. "Used in the letter" moves under "Earlier research" with its letter, and the links under Documents go.

**`Status values.md` makes Obsidian offer every column.** Obsidian has no list of options for a property. It offers the values the vault already has, which its help does not say. We tested it on 1.16.2, in a vault of its own. One note with all of them as a list is enough, but Obsidian then takes `status` for a list everywhere. So `types.json` says it is text. The note is beside the board, outside `Roles/`, so no view and no command counts it. `./rolecrawl tracker` writes it.

We rejected:

- **Acting on the status alone,** as the watcher does for To draft. Every role in Shortlisted would look moved back.
- **A record in the note itself.** It is one more property to sync, and an old copy would bring an old record.
- **File events,** which say that a note changed and never who did it.
- **Rating the role again.** It costs a second call, and could take away what you corrected.
- **A plugin for the list of statuses.** The note does it without one.

This was checked against the [code](../checklists/code.md), [vault writes](../checklists/vault-writes.md), [board, notes and alerts](../checklists/board.md), [applications](../checklists/applications.md), [personal data](../checklists/personal-data.md), [fetching](../checklists/fetching.md), [settings](../checklists/settings.md), [terminal output](../checklists/terminal-output.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- A card that is moved back starts again as it was before the work, and the bin has the work for 30 days.
- The watcher sometimes keeps what you wanted gone. Moving the card forward and back once more, while it runs, takes it away.
- Two cases can still fool it, and then only the bin helps. A device that was offline may have taken the card to Applied and back. When it syncs within two minutes of the last move, the watcher sees that move alone. And an old copy that another device saves again, with the same words and a new time, looks like your move.
- `./rolecrawl watch --once` undoes nothing, as it never waits the minute.
- A plugin that writes to `Index` on every save makes the watcher uncertain, when it changes the text or one of rolecrawl's own properties.
- Research done again costs one call to Claude, and the next draft pays for the research in depth again.
- The company facts in the `Index` summary can be older than the `Company` note.
- `Status values.md` shows Obsidian's warning about a property's type, as it holds a list where every other note has text.
