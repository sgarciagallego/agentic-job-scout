<!-- Diátaxis: reference -->
# Checklist: vault writes and sync safety

Use this for any change that writes, moves or deletes a note or file in the user's vault. That covers role notes, the board's files, and the status and run notes. The vault is often synced to other devices while the user edits it, so a careless write shows up everywhere. The sources are listed in [Sources](../sources.md).

<a id="writing-a-note"></a>

## 📝 Writing a note

- [ ] **A role's notes are written whole only when they are created.** After that, change `Index` with `set_field`, change the others through `layout.py` (`with_log_line`, `record`, `renewed`), and write through `vault_files.change_note`. Two things write a whole note again. One is deep research, for `Company` and `Preparation`. What it replaces and may be the user's is kept under "Earlier research" (`layout.renewed`). The other is `reformat.py`, for an older role that the user asked `init` to move, with copies in the bin first. Research done again after a card was moved back (`undo.py`) takes text out of both notes, and first puts copies of them in the bin.
  Source: project rule, AGENTS.md's Gotchas: the user may be editing the same note on another device.
- [ ] **A new note is written once, with everything it needs.** It is never written and then updated seconds later. Research runs before a role's notes are saved for this reason.
  Source: project rule, [The pipeline](../pipeline.md#company-research). Two writes to one note within seconds can leave a sync tool with a conflict.
- [ ] **A note read before a long wait (the AI, the network) is read again just before it is written.** Only the fields the work owns are changed in that fresh text. A change to many notes at once does the same for each one.
  Source: project rule, [decision 0002](../decisions/0002-how-notes-in-the-vault-are-written.md). Research can take 25 minutes. Writing back a note read before it would undo a card moved meanwhile.
- [ ] **A note that may be open is changed through `vault_files.change_note`.** It reads the note, works out the new text and looks again just before it writes. A save by the user in between is read and kept.
  Source: project rule, the docstring of `change_note`. Those steps take milliseconds, and an editor that saves by itself can fall in them.
- [ ] **Notes that make sense only together are written with `vault_files.write_together`.** All of them have their new text or none does, whatever stops it. Hold `saved_files.locked()` from reading them to the end of it.
  Source: project rule, the docstring of `write_together`.
- [ ] **A new heading, row or limit of words goes in `layout.py`,** and every note has it, also with nothing in it. A test holds the notes of the fictional roles to all three.
  Source: project rule, [decision 0067](../decisions/0067-one-format-for-every-note.md).
- [ ] **A note is written only when its text has changed** (`change_note` and `research.write_if_changed` see to it).
  Source: project rule, the docstring of `write_if_changed`: every write is a new revision for a sync tool.
- [ ] **What the user typed is never lost.** A draft writes new files and its own `Application` and `Preparation` notes, and never rewrites an `Index` body. "My notes" in `Index` is the user's: nothing writes below that heading. Where research replaces text, it keeps the old text.
  Source: project rule, [The board and the watcher](../board-and-watcher.md#the-watcher).
- [ ] **Every file in the vault is written with `vault_files.write_note`,** which saves its text in the state folder first. So a full disk or a stopped program loses nothing. The steps of `init` go through it too. A test in `tests/test_files.py` fails on any other write that is not in its list. That holds places outside the vault, and the bin, whose copies are no live notes.
  Source: project rule, [decision 0023](../decisions/0023-a-note-is-never-lost-to-a-cut-write.md).
- [ ] **The text given to `write_note` is built from the note as it is now,** with every line the user typed. A note that was cut off is finished with that text, however much later.
  Source: project rule, [decision 0023](../decisions/0023-a-note-is-never-lost-to-a-cut-write.md).
- [ ] **A note is written in place,** and never through a temporary file and a rename. A rename stops a reader seeing half a note, but still loses an edit saved in between. It gives the note a new file too, so its creation time, extended attributes or a link in its place can change. A view of the user's may sort by creation time. A reader could still, in principle, see half a note.
  Source: project rule, [decision 0002](../decisions/0002-how-notes-in-the-vault-are-written.md). Obsidian's help does not say how it treats a note replaced by a rename. Nor does it say that a name starting with a dot is left out of the vault.
- [ ] **A change to writing by rename first shows what Obsidian does with a note that is open,** and with its creation time. The temporary file goes beside the note, under a name that starts with a dot. A rename from another file system can fail.
  Source: Python, "The operation may fail if *src* and *dst* are on different filesystems" ([os](https://raw.githubusercontent.com/python/cpython/main/Doc/library/os.rst)).
- [ ] **Line endings are LF on every system,** which `files.write_text` sees to. Otherwise a note synced between Windows and Linux would change in its line endings alone, one more revision.
  Source: project rule, the docstring of `files.write_text`.
- [ ] **A file or folder name built from an advert or a setting goes through `files.safe_name`,** so every system can hold it.
  Source: project rule, [Files and folders](../../files.md#in-your-vault).
- [ ] **Every path of a set is checked with `files.stop_if_too_long` before the first is written,** so Windows never leaves half a role.
  Source: project rule, because Windows refuses a path over 260 characters while long paths are off.
- [ ] **Before any read of a note on the watcher's path, `files.placeholder` or `files.in_cloud` is asked.** That covers its start and each look at the board. Reading a note that is only in the cloud would download it behind the user's back. Adding a card and drafting one may download what they need, as the user asked for them.
  Source: project rule, [Syncing your vault](../../vault-sync.md#a-vault-in-icloud-drive-or-onedrive).
- [ ] **A new kind of note has no title heading, and no code depends on one.** Obsidian shows the file's name as the title. Notes are split at their `##` headings (`roles.sections`). A title made up while converting an older note is left out too.
  Source: project rule, [The board and the watcher](../board-and-watcher.md#role-folders).
- [ ] **A change to a note's template applies to new notes only.** An existing `Application` note keeps everything above its first `##` heading. Otherwise the first run after an update would rewrite every role, unasked.
  Source: project rule, the docstring of `roles.application_note`.
- [ ] **A new property with a type has a specific key,** such as `draft_when_added`. Obsidian keeps one type for a key across the whole vault, and the user may have a `draft` of their own.
  Source: project rule, [decision 0009](../decisions/0009-one-vocabulary.md).
- [ ] **The board's file is found with `tracker.base_path`,** whatever reads, writes, backs up or prints its name. It may still have an earlier name.
  Source: project rule, [Rename the board](../../upgrading.md#rename-the-board).
- [ ] **A change puts no interface for other destinations between the pipeline and the notes.** The vault is read back and acted on, which no copy such as a CSV can be.
  Source: project rule, [decision 0014](../decisions/0014-tracker-interface-and-csv-export.md).

<a id="changing-a-status"></a>

## 🚦 Changing a status

- [ ] **A status changes only through `draft.set_status(..., only_from=...)`,** which reads the note again and changes it only if it still has the status the work started from. A card the user moved meanwhile stays where they put it. `only_from` is required, and a test in `tests/test_draft.py` fails if anything else calls `set_field` on `status`.
  Source: project rule, AGENTS.md's Gotchas and [The board and the watcher](../board-and-watcher.md#the-watcher).
- [ ] **A status and the properties that go with it are written in one write,** through the `fields` of `draft.set_status`. That is one revision for a sync tool. Their text is fixed words, with no quotation mark, backslash or line break.
  Source: project rule, the docstring of `draft.set_status`.
- [ ] **A write of an `Index` note's status that is not the user's is told to `cards.told`,** as `draft.set_status` and `publish.write_note` do. Otherwise the watcher takes it for a move of the user's.
  Source: project rule, [decision 0042](../decisions/0042-a-card-moved-back-undoes-the-work.md).
- [ ] **A step of `init` that changes `Index` notes on the board does it through `headings.apply`.** That keeps a move the watcher has not seen, with its time, and then the time of the step's own write.
  Source: project rule, [decision 0044](../decisions/0044-properties-with-clear-names.md).
- [ ] **In `draft.set_status`, nothing slow comes between reading the note and writing it,** and both stay inside `saved_files.note_lock`. That lock holds off rolecrawl's own programs only. No lock exists that Obsidian or a sync tool would respect. So a move made after the last look, just before the write, can still be lost.
  Source: project rule, [decision 0002](../decisions/0002-how-notes-in-the-vault-are-written.md).
- [ ] **A note changed in the last three seconds is left for the next look** (`SETTLE` in `watch.py`), so a sync tool has finished writing it.
  Source: project rule, [The board and the watcher](../board-and-watcher.md#the-watcher).

<a id="moving-and-deleting"></a>

## 🚚 Moving and deleting

- [ ] **Nothing in the vault is deleted, except from the bin.** A role the user passes on is moved to `Archive/`, in the same layout, and can be restored. Anything else that rolecrawl takes away goes to [the bin](../../undo.md#the-bin) with `binned.put`, and a line in the role's Log says so. A note that keeps some of its text stays, and a copy goes (`copies=True`).
  Source: project rule; [Syncing your vault](../../vault-sync.md) warns that "deletions sync too". A note deleted here while it is edited elsewhere can come back as a conflict.
- [ ] **What never goes in the bin:** a document of a role the user applied for (`binned.was_sent`), "My notes", `motivation` and an archived role. Nor does a file with a name no draft gives (`binned.drafts_among`).
  Where one of these cannot be read, the answer is that it stays. The mark that says a role may have been applied for stands beside its documents or its notes (`binned.mark`), so it moves with them. Write it before a card leaves Applied, or a role leaves `Archive/`.
  Source: project rule, [decision 0041](../decisions/0041-a-bin-that-empties-after-30-days.md).
- [ ] **A card the user added goes in the bin only when it is certain to be spent** (`spent.take`). It was written down before it said Added, says what it said when it was taken, and its role is there. The role has all that the user put in it (`spent._role_has_all`). The text is the advert in the `Ad` note to the letter, and no property of their own has a value. What cannot be moved yet is tried again. A card that comes back is never added, and paid for, again (`add.added_before`).
  Source: project rule, [decision 0048](../decisions/0048-a-spent-card-goes-to-the-bin.md).
- [ ] **A change that takes work away because a status changed asks `cards.moved_back` first.** When it is not certain that the user moved the card, nothing is taken. Text in a note goes only when `cards.is_ours` knows it as rolecrawl's own.
  Source: project rule, [decision 0042](../decisions/0042-a-card-moved-back-undoes-the-work.md).
- [ ] **A search through every note of the tracker folder leaves out what is in the bin** (`binned.NAME`). The bin has copies of notes, and nothing may take one for a live note.
  Source: project rule, [decision 0042](../decisions/0042-a-card-moved-back-undoes-the-work.md).
- [ ] **What replaces a file is ready before that file moves.** A draft holds both documents that the AI wrote, and only then calls `binned.put`. So work that stops leaves the user what they had. Whether the files can be moved is tried before the AI is paid (`draft.stop_if_stuck`).
  Source: project rule, [decision 0041](../decisions/0041-a-bin-that-empties-after-30-days.md).
- [ ] **When a change to `binned.empty` cannot tell whose a file is, the file stays.** It deletes each file by a name rolecrawl wrote down, never a folder with all it holds, and never through a link. A new case gets its own test in `tests/test_binned.py`.
  Source: project rule, [decision 0041](../decisions/0041-a-bin-that-empties-after-30-days.md). The Trash specification warns that people "sometimes store important documents in the Trash can, and lose them when it gets cleaned!" ([FreeDesktop.org](https://specifications.freedesktop.org/trash/1.0/)).
- [ ] **A change moves no note where setting a property would do.** To a sync tool, a move is a delete and a new file.
  Source: project rule, [decision 0008](../decisions/0008-add-an-advert-by-hand.md).
- [ ] **A file or folder a person may have open is renamed with `files.replace`,** which waits for Windows to let go of it.
  Source: project rule, the docstring of `files.replace`.
- [ ] **Files are looked for by name with `files.named`,** never with a pattern made from a raw name. A `[` in a company's name would be read as a pattern.
  Source: project rule, the docstring of `files.named`.
- [ ] **rolecrawl never renames the board's file.** The user renames it in Obsidian, which updates their links to it.
  Source: project rule, [Rename the board](../../upgrading.md#rename-the-board).
- [ ] **A change that moves many notes at once (a layout change) is a breaking change.** It is done by `./rolecrawl init` after a backup, with the user asked first (see the [settings checklist](settings.md#a-breaking-change)). A change that moves nothing, is optional and that no command waits for is not one, such as taking the titles out of older notes. Nor is giving older roles the format of today, as both layouts are read ([decision 0067](../decisions/0067-one-format-for-every-note.md)). Nor is renaming a property while its earlier name is still read ([decision 0044](../decisions/0044-properties-with-clear-names.md)).
  Source: project rule, AGENTS.md's Ask first list.

<a id="testing-it"></a>

## 🧪 Testing it

- [ ] **Tests write to the tests' temporary folder only,** through `CFG`, never to a real vault.
  Source: project rule, AGENTS.md's Gotchas.
- [ ] **A test shows that a run after an update writes no note whose content is unchanged.**
  Source: project rule, [Writing a note](#writing-a-note).
- [ ] **A command that only reports writes no note,** and a test shows it. `calibrate` prints its report, and an older calibration note stays as it is.
  Source: project rule, [decision 0018](../decisions/0018-tracker-file-names-and-no-title-headings.md).
- [ ] **Code that reads several properties of every role goes through `publish.tracked_roles`,** not a loop of its own.
  Source: project rule, [decision 0014](../decisions/0014-tracker-interface-and-csv-export.md).
