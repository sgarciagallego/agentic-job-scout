<!-- Diátaxis: explanation -->
# 0043. The watcher dates an application

## 🚦 Status

Accepted, 2026-12-23. It uses the record of each card that [0042](0042-a-card-moved-back-undoes-the-work.md) keeps.

## 🧩 Context

After applying, a person had to move the card to Applied and then type the date in `applied`. The second step is easy to forget, and the Applied view is sorted by that date.

The date also protects the documents that were sent. rolecrawl takes a role as applied for by its column, by `.applied` beside its documents, or by this date ([0041](0041-a-bin-that-empties-after-30-days.md)). The column changes and the hidden file may stay on one device. Only the date goes wherever the note goes.

The watcher reads a status and never a move. Since 0042 it keeps the last status known of each card, so it can tell that a card has just come to Applied.

## 🎯 Decision

**The watcher writes the day of the move in an empty `applied`,** once a minute has passed. The minute is there for a slip, as it is for Not applying. It counts from when the note last changed, and from when the watcher first saw the move. A sync tool can bring a move late, with the copy that takes it back a moment behind. A drag and an edit of `status` count alike.

**Only a move that it knows of counts.** A card with no known earlier status keeps its empty date, and so does one that was in Applied before. Today's date would be wrong there, and a wrong date is worse than none, as nothing shows that it is wrong. For the same reason these get none:

- a card that goes straight to Interviewing, Offer or Rejected, or comes to Applied from there
- one that has left any of these columns with no date, however long ago
- a role restored from `Archive/`, when nothing is known of its card
- an old copy of the note that a sync tool brings late

The second of these is kept in `cards.json` with the rest of 0042's record. So it outlasts a redraft, `Archive/`, a restore and a new name for the role's folder. A stay of less than a minute is a slip, and does not count. A new role starts with none of it, also when an archived one has the same name. If that cannot be saved, the new role may get no date.

For a role that `cards.json` says nothing of, `.applied` decides. That is the mark beside the documents that [0041](0041-a-bin-that-empties-after-30-days.md) brought. It is there after a slip too, so then the date stays empty.

When `cards.json` cannot be saved, what it says of a card is out of date, and no date is written from it. The watcher then only remembers whether the card may have left Applied with no date. If so, it is never dated, also once the file can be saved again.

**It never changes what is there.** The note is read again just before it is written. A date or a comment that the person typed in `applied` stays. A date they clear afterwards stays cleared. When the card moves back, the date stays, as the documents may have been sent. Cleared after that, it leaves the role as if it was never applied for, so a later move is dated.

**The day is the one on which the note was saved with the card in Applied.** With the watcher running, that is the day of the move. For a move made while it was off, there were two choices:

| The day | For | Against |
|---|---|---|
| The watcher notices | It needs no trust in a file's time | It is wrong whenever the watcher was off past midnight |
| **The note was last saved** | It is the day of the move when nothing else in the note has changed. Syncthing and LiveSync keep the time, as 0042 found | A tool that sets a new time gives the day the note arrived |

When something else has changed, the last save may be days after the move. rolecrawl makes such saves itself, when an advert changes. So the date stays empty then, unless the watcher saw the move happen, by the same test as in 0042. A date or a time in a property of the person's own counts as such a change. 0042 leaves it out of what it compares, as a plugin may write one at each save, so nobody can tell when it was written. A note's time ahead of the clock counts as today. A day kept while the computer's own clock was far ahead is dropped. The day is that of the watcher's own time zone, as every date rolecrawl writes is.

**It is written bare, as `applied: 2026-12-23`.** Obsidian says "Date properties are stored in the following format", and shows that form ([Properties](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Editing%20and%20formatting/Properties.md)). `found` and `closes` are written the same way. So the board's sort, the CSV export and every check read it as they read those.

We rejected:

- **A part of 0042 in place of a note of its own.** That note is accepted, and is about taking work away. A different decision needs its own note ([Design notes](../workflow.md#design-notes)).
- **A date for every card in Applied that has none.** It would be the day of the update for all of them.
- **A setting, a reminder, or dates for the other columns.** The Applied view and the bin need this one date and no other.

[After you apply](../../applications.md#after-you-apply) has the rules for a user. This was checked against the [code](../checklists/code.md), [vault writes](../checklists/vault-writes.md), [board, notes and alerts](../checklists/board.md), [applications](../checklists/applications.md), [settings](../checklists/settings.md), [personal data](../checklists/personal-data.md), [terminal output](../checklists/terminal-output.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Moving the card is the only step left, and more roles have a date that protects what was sent.
- The note gets one more write, a minute after the move. It is one more revision for a sync tool.
- `cards.json` holds the day until the note has it, so a watcher that stops within the minute still writes the right one.
- A card that left Applied undated where no watcher saw it is not known as one, as on a device that was offline. Nor is one that left before 0041 brought its mark, or whose mark is gone when `cards.json` says nothing of it. The same goes when the watcher stops before that file can be saved again. Moved to Applied again, such a card gets the day of that move.
- With the watcher off, a date that the person takes out of a property of their own after the move does not show. The date in `applied` is then the day of that last save.
- The date goes into the note before `cards.json` says so, as a full disk may take neither. A stop between the two writes nothing twice.
- A card moved to Applied some days after the application gets the day of the move. The person can change it.
- Roles that were in Applied before this version keep their empty dates until someone types them.
- It is not a breaking change: nobody has to do anything.
