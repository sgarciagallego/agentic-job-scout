<!-- Diátaxis: explanation -->
# 0044. Properties with clear names, and none that nobody uses

## 🚦 Status

Accepted, 2026-12-23. It changes part of [0039](0039-role-notes-that-follow-your-decision.md): notes that exist can be rewritten, by `init`. It also changes what [0009](0009-one-vocabulary.md) says a renamed property costs.

## 🧩 Context

Three of the properties in a role's notes need explaining, or have no use:

- **`why_not`** holds why you decided against a job. Nothing in the name says so, and it does not read as the pair of `motivation`, which holds why you want one.
- **`tags`** holds `job-role`, `job-company` or `job-application`. No command, view or search of rolecrawl's reads them. It finds a note by its file name and folder. In Obsidian they fill the list of tags with words you did not choose.
- **`depth`** in the `Company` note is `light` or `deep`. These are the code's words, and nothing reads them back.

"Every extra unit of information in an interface competes with the relevant units of information" ([Nielsen Norman Group](https://www.nngroup.com/articles/aesthetic-minimalist-design/)). A name should use the reader's words, by [the same group's second heuristic](https://www.nngroup.com/articles/ten-usability-heuristics/). For an interface that others use, [Semantic Versioning](https://semver.org/) asks for a minor release that deprecates before a major one that removes.

## 🎯 Decision

| Before | Now |
|---|---|
| `why_not`, "Why not" on the board | `dealbreaker`, "Dealbreaker" |
| rolecrawl's own `tags`, in every note it writes | None. A tag of yours stays, and `tags` with it |
| `depth` | The first sentence of the `Company` note: "Quick research" from a run or a card at To add, "Full research" from the research before a draft |

The `Ad` note, the run notes and `Status.md` lose their tag for the same reason. A card you add never had one.

**Both names are read, so nothing waits and nothing breaks.** `calibrate`, the CSV export and the watcher take a reason from `dealbreaker`, from `why_not`, or from both when they differ. A device with an older version, or an older board, can go on writing `why_not`. A major release may drop the earlier name.

**`./rolecrawl init` offers to change existing notes,** archived ones too. It asks once, and `--force` does it without asking. It uses what already takes titles out of notes ([0018](0018-tracker-file-names-and-no-title-headings.md)). Each note is copied first and changed under the lock, and one in use is left. When you agree to both, each note is written once.

- Only the lines of the three properties and that first sentence change. A reason keeps its quotes and its line breaks, as only its key is written again.
- A note with no property but the tag, as most `Application` notes are, loses the empty block and the blank line below it too.
- A note with both names gets one line with both reasons. When either cannot be read for certain, or has a comment, both stay.
- `Tracker.base` has `why_not` renamed in the same step, also when you changed the file. A filter or formula of yours that names it changes with it. A file that names both properties stays whole.

**The rewrite is no move of yours.** `cards.json` keeps a fingerprint of each `Index` note and the time it was saved ([0042](0042-a-card-moved-back-undoes-the-work.md)). A card moved back after an update, or after `init`, still has to count as yours.

- The fingerprint counts the reason under its earlier name, whichever the note has. It counts rolecrawl's own tag as if every note had it, before any of yours. So it is what the version before made of the note, and stays so when `init` changes the note, here or on another device. A tag of yours counts as before.
- A watcher that starts makes the fingerprint of an unchanged note again. A note whose tag you had taken out, or with a tag of yours before it, had another one until then.
- `init` changes the saved time. So it first keeps what the watcher's next look would have. That is a move it has not seen, by the note's old time, and the day of one to Applied ([0043](0043-the-watcher-dates-an-application.md)). Then it keeps the new time.
- When that cannot be saved, the note is left for the next `init`. With a new time and nothing kept, an old move would look like one made just now.

**The CSV export keeps its columns in their places.** `why_not` holds the same text as the new column, `dealbreaker`, which comes after `motivation`. `tags` holds the tags a note has, which are yours alone once `init` has changed the notes.

We rejected:

- **A major release with a step that every command waits for,** as the statuses had. A status decides what is done to a card, so two names for one are a risk. A reason is only read.
- **Changing each note when rolecrawl next writes it.** Most notes are never written again, so both names would stay in the vault for good.
- **Leaving existing notes alone,** as 0039 did. The board would then need two columns for one thing.
- **Taking the `why_not` column out of the export.** A script that reads it would stop, and only a major release may do that.
- **A column that shows whichever name a note has.** It would be a formula, and Obsidian edits a property in a table, never a formula. This column is where you type the reason.

This was checked against the [code](../checklists/code.md), [settings and migration](../checklists/settings.md), [vault writes](../checklists/vault-writes.md), [board, notes and alerts](../checklists/board.md), [terminal output](../checklists/terminal-output.md), [personal data](../checklists/personal-data.md), [contributing](../checklists/contributing.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- You have to do nothing. Until you say yes in `init`, the Dealbreaker column does not show the reasons in older notes. `init` says so before it writes the new views, and `./rolecrawl tracker` after. `calibrate` and the export have the reasons all the same.
- A search, template or other base file of your own that names `why_not` or a tag finds nothing in the changed notes. `init` says so before it asks.
- Each changed note is a new revision for a sync tool. On a device that is behind, `init` gives an old copy of a card a new time, and its fingerprint is the same. So the watcher takes it for a move of yours, and the CV and cover letter go to the bin. The how-to says to let the vault sync first.
- Going back to an older version, `calibrate` no longer counts the reasons under `dealbreaker`. The copies in `backups/` have the notes as they were.
- `why_not` stays in the code and in the export until a major release.
- A person who took the first sentence out of a `Company` note no longer sees how deep its research was.
