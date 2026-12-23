<!-- Diátaxis: explanation -->
# 0041. What rolecrawl takes away waits in a bin for 30 days

## 🚦 Status

Accepted, 2026-12-23. It changes one rule of the [checklist for vault writes](../checklists/vault-writes.md#moving-and-deleting), that nothing is ever deleted.

## 🧩 Context

A new draft of a CV and cover letter replaces the one before it. The old one moved to `.earlier-drafts`, a hidden folder in the role's documents, and stayed there for good. Nothing said that it was there. Copies of a person's CV and letters piled up, with their name, address and history in them.

Taking work away should be easy to undo, and should not keep personal data for ever. Other programs do both with a bin that empties itself.

## 🎯 Decision

**One folder, `.bin`, in the documents folder.** That is `documents_dir`, or the tracker's folder when it is not set. Obsidian does the same with a file you delete: "Files are moved to the `.trash` folder in your vault" ([Obsidian, Settings](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/User%20interface/Settings.md)). Inside are a folder for each role, and one in it for each time something was taken away, named by when and what.

**It stays 30 days, then goes.** "Files you move to the Trash are deleted forever after 30 days" ([Google Drive](https://support.google.com/drive/answer/2375102)), and macOS offers "Remove items from the Trash after 30 days" ([Apple](https://support.apple.com/guide/mac-help/mchlp1093/mac)). `keep_binned_days` changes that, and 0 keeps everything, as a bin on a computer can be told to. The ICO says "You must not keep personal data for longer than you need it" ([storage limitation](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/data-protection-principles/a-guide-to-the-data-protection-principles/storage-limitation/)). That binds organisations, so here it is good practice and no duty.

**The rest follows the [FreeDesktop.org Trash specification](https://specifications.freedesktop.org/trash/1.0/), which Linux desktops share:**

| It says | So here |
|---|---|
| An implementation "MUST create the corresponding file in $trash/info first" | `About this.txt` is written before any file moves, so a stop leaves nothing unexplained |
| "each subsequent trashing must not overwrite a previous copy" | A second folder in the same second gets " 2" |
| It "MUST check that this directory is not a symbolic link" | A link in place of the bin, or of a folder in it, is never followed |
| Automatic cleaning "should be somehow known to the user" | `About this.txt` and the role's Log give the date it goes |

**It deletes only what it is sure it made.** Once a day, the watcher or a run looks for folders whose name begins with a date that has passed. `About this.txt` must be in the folder, and must name that folder. Only the files it lists are deleted. So a folder someone made, renamed or moved stays, and so does a file they added. The specification warns that people "sometimes store important documents in the Trash can, and lose them when it gets cleaned!"

**A clock that is wrong for a moment deletes nothing.** Something goes only when it was already past its date at the look before, on an earlier day. The day of the last look is kept in `bin.json`. A clock can also be behind the files' own times, or behind the last look. Nobody can then say when 30 days are over, so what is binned at that moment stays until someone deletes it.

**Some things never go in the bin:** a document of a role you applied for, "My notes", Motivation and archived roles. When such a role is drafted again, its documents move to `Earlier documents` in its documents folder. You can see that folder, and nothing deletes it. rolecrawl knows that you applied from the date in `applied`, or because the watcher saw the card in Applied or a later column. It keeps the names of those roles in `bin.json`, as a card that moves back to To draft no longer says so. A PDF with no HTML page beside it may be your own, and stays where it is.

**Putting something back has no command.** Its files keep their names, so you move them back as you would any file. Being able to undo matters more than how ([Nielsen Norman Group](https://www.nngroup.com/articles/user-control-and-freedom/)).

**`./rolecrawl init` moves what is in `.earlier-drafts`,** after asking. Its 30 days start that day, so nothing vanishes with an update. What was left by an archived role, or by one you applied for, goes to `Earlier documents`. No other command waits for it.

We rejected:

- **The system's own bin.** Each system has another one, a server has none, and it can be on another disk. Nothing would say what the files are.
- **A file's own time as its age.** A sync tool or a copy changes it.
- **Deleting an old draft at once.** You may have edited it by hand.

This was checked against the [settings](../checklists/settings.md), [vault writes](../checklists/vault-writes.md), [personal data](../checklists/personal-data.md), [CVs and cover letters](../checklists/applications.md), [code](../checklists/code.md), [terminal output](../checklists/terminal-output.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Old drafts no longer pile up, and each says what it is. Nobody has to do anything, so it is not a breaking change ([Versions](../releases-and-ci.md#versions)).
- An earlier draft goes to the bin as the new one starts. If Claude is out of reach then, the role has no draft in its folder until the new one is written.
- A clock that is a month or more ahead, on two different days, still empties the bin early.
- A folder that also holds a file rolecrawl did not list, such as macOS's `.DS_Store`, stays with that file in it.
- After `documents_dir` changes, the bin in the old place is no longer emptied.
- To a sync tool, a deletion is a change like any other. One that leaves out hidden folders keeps the bin on one computer.
