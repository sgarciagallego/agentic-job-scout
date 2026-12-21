<!-- Diátaxis: reference -->
# Checklist: vault writes and sync safety

Use this for any change that writes, moves or deletes a note or file in the user's vault. That covers role notes, the board's files, and the status and run notes. The vault is often synced to other devices while the user edits it, so a careless write shows up everywhere. The sources are listed in [Sources](../sources.md).

## Writing a note

- [ ] **A role's notes are written whole only when they are created.** After that, change `Index` with `set_field`, change `Application` through `roles.application_note(existing=...)`, and write through `research.write_if_changed`.
  Source: project rule, AGENTS.md's Gotchas: the user may be editing the same note on another device.
- [ ] **A new note is written once, with everything it needs.** It is never written and then updated seconds later. Research runs before a role's notes are saved for this reason.
  Source: project incident, [How it works](../../how-it-works.md#company-research): "a second write seconds later can leave Obsidian LiveSync with a conflict".
- [ ] **A note read before a long wait (Claude, the network) is read again just before it is written,** and only the fields the work owns are changed in that fresh text.
  Source: project incident, finding 22 of the 2026-12-21 audit: deep research waited up to 15 minutes and wrote back the `Index` it had read, undoing a card the user moved. [Decision 0002](../decisions/0002-how-notes-in-the-vault-are-written.md).
- [ ] **A note is written only when its text has changed** (`research.write_if_changed`).
  Source: project rule, the docstring of `write_if_changed`: every write is a new revision for a sync tool.
- [ ] **What the user typed is never rewritten.** A draft writes new files and its own `Application` note, and never rewrites an `Index` body.
  Source: project rule, [How it works](../../how-it-works.md#the-watcher).

## Changing a status

- [ ] **A status changes only through `draft.set_status(..., only_from=...)`,** which reads the note again and changes it only if it still has the status the work started from. A card the user moved meanwhile stays where they put it. `only_from` is required, and a test in `tests/test_draft.py` fails if anything else calls `set_field` on `status`.
  Source: project rule, AGENTS.md's Gotchas and [How it works](../../how-it-works.md#the-watcher).
- [ ] **A note changed in the last three seconds is left for the next look** (`SETTLE` in `watch.py`), so a sync tool has finished writing it.
  Source: project rule, [How it works](../../how-it-works.md#the-watcher).

## Moving and deleting

- [ ] **Nothing in the vault is deleted.** A role the user passes on is moved to `Archive/`, in the same layout, and can be restored.
  Source: project rule; [Syncing a LiveSync vault](../../vault-sync.md) warns that "deletions sync too".
- [ ] **A change that moves many notes at once (a layout change) is a breaking change.** It is done by `./rolecrawl init` after a backup, with the user asked first (see the [settings checklist](settings.md#a-breaking-change)).
  Source: project rule, AGENTS.md's Ask first list.

## Testing it

- [ ] **Tests write to the tests' temporary folder only,** through `CFG`, never to a real vault.
  Source: project rule, AGENTS.md's Gotchas.
