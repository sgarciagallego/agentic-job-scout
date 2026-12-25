<!-- Diátaxis: explanation -->
# 0048. A spent card goes to the bin

## 🚦 Status

Accepted, 2026-12-24. It changes part of [0008](0008-add-an-advert-by-hand.md), where the spent card stays at Added. It uses the bin of [0041](0041-a-bin-that-empties-after-30-days.md).

## 🧩 Context

A card you add becomes a role: a folder in `Roles/`, with the advert in its `Ad` note. The card itself stayed beside that folder, at Added. So the file list showed two entries with one name, and nothing said which to use. The person had to find and delete each card.

Decision 0008 rejected deleting the card. rolecrawl deleted nothing in the vault then, and had nowhere to put a note that was done with. Since 0041 it has a bin.

Established tools take the first item away once the second is safe:

- **An imported file.** Paperless-ngx says to think of its import folder "as a temporary location, as files will be re-created inside Paperless-ngx and removed from the consumption folder" ([Paperless-ngx](https://raw.githubusercontent.com/paperless-ngx/paperless-ngx/main/docs/usage.md)).
- **A draft that was sent.** The JMAP standard for mail has a step for this. It sends the message, "and if successful", it "moves it from the drafts folder" to the sent folder ([RFC 8621, 7.5.1](https://www.rfc-editor.org/rfc/rfc8621.txt)).
- **A note merged into another.** Obsidian's own "adds a note to another and removes the first one" ([Note composer](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Plugins/Note%20composer.md)).

## 🎯 Decision

**We will move the card to the bin, under its role's name, a minute after it reaches Added.** It goes through `binned.put`, and the role's Log says where it is. This holds for a role the tracker had already too. The minute lets a sync tool carry the card's last change before the note goes.

**Only a card that is certain to be spent goes.** The watcher writes each one down in `watch.json` before the card says Added. It goes only while the note is at Added under the same name, and says to the letter what it said when it was taken. Its role has to be there too. The role has to have all that the person put in the card. So the text is the advert in the `Ad` note to the letter, and no property of their own has a value. Anything else stays: a card in Add failed, and one you moved, renamed or typed in. So do the cards that earlier versions left at Added, as nothing wrote those down.

**What cannot be moved yet stays at Added,** and is tried again every minute, after a restart too. That is so when `documents_dir` is not there, the disk is full or another program holds the note. The entry in `watch.json` goes last, once the Log has its line. So a stop at any point goes on from where it was.

**A card that comes back is never paid for twice.** A sync tool can bring back a note that was deleted, under its own name or as a copy in conflict. So `watch.json` also keeps the link of each card that was added, with its role. A card at To add with such a link goes to Added at once, and Claude is not asked. When that role is gone, only the person can know what they want. The card goes to Add failed and says so, and moving it to To add once more adds it.

**Another advert at the same link is not that role.** One careers page can list several. So a card with other text, for a link the tracker has, goes to Add failed. rolecrawl cannot tell another advert from the same one with other words round it. The reason says what to do for each.

The rules are in [The board and the watcher](../board-and-watcher.md#a-card-once-its-role-is-there).

We rejected:

- **Moving the card into the role's folder.** It would be listed as one of the role's documents.
- **Taking every card at Added,** old ones too. The pages promised that those stay, and nothing tells one the person kept on purpose.
- **A mark in the card itself.** An old copy that comes back would not have it.
- **Moving it at once.** Two changes to a note within seconds can leave a sync tool with a conflict.

This was checked against the [code](../checklists/code.md), [vault writes](../checklists/vault-writes.md), [board, notes and alerts](../checklists/board.md), [personal data](../checklists/personal-data.md), [contributing](../checklists/contributing.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- `Roles/` has one entry for each role that was added by hand. Nobody has to do anything, so it is not a breaking change.
- A card takes with it only what its role has: the link and the advert. The card is deleted after `keep_binned_days`.
- Some cards stay that a person would call spent. A template or a plugin can fill a property in each new note. An address in `<…>` keeps the card too, as cleaning an advert takes it for a tag.
- Text pasted for a role that a run found can differ from the job board's by a few words. That card goes to Add failed too, and the person deletes it.
- `./rolecrawl watch --once` never waits the minute. The next watcher moves the card.
- A card stays when the disk is full and the watcher then stops, before `watch.json` had it. So it does when that file is lost.
- When the same card, unchanged, comes back within a day, it stays at Added. A sync tool and rolecrawl never pass it back and forth.
- A folder that is the place of a drive, with the drive away, can look like an empty `documents_dir`. It counts as away only while a card on the board is in a column that a draft leads to. Otherwise the card goes into that folder, and the drive hides it later. Its advert is in the `Ad` note.
