<!-- Diátaxis: explanation -->
# 0018. Shorter file names in the tracker, and no title heading in its notes

## 🚦 Status

Accepted, 2026-12-22

## 🧩 Context

Three things in a tracker can say more than they need to:

- **A long name for the board's file,** such as `Job search tracker.base`.
- **A calibration note that repeats what belongs elsewhere.** The ratings come from the evidence and the settings, so those are where a user changes them.
- **A title at the top of each note,** which Obsidian already shows. Its inline title "acts as a heading within Obsidian but does not add a heading to your note" ([Settings](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/User%20interface/Settings.md)).

Practice on titles is divided. Obsidian's own Web Clipper writes no title heading, while Readwise's export writes one. WCAG asks for clear headings where there are any, but "does not require headings or labels" ([Understanding 2.4.6](https://www.w3.org/WAI/WCAG22/Understanding/headings-and-labels.html)).

An update must not rewrite a user's notes unasked.

## 🎯 Decision

We will shorten all three, and leave what a user already has until they say otherwise.

- **A new board is `Tracker.base`.** An earlier one keeps its name until the user renames it in Obsidian, which updates the links to it. `tracker.base_path` finds the board under either name, so there is never a second one.
- **`calibrate` prints its report and writes no note.** The date is in the report's first sentence. rolecrawl never touches a `Calibration.md` that is already there.
- **New notes have no title heading.** `init` offers to take the old ones out.
- **Prompts get the job title from `Index`,** because the other notes no longer hold it.

[Reference](../../reference.md#in-your-vault) lists the files, and [Operations](../../operations.md) says how to rename the board. The name of the folder does not matter: `tracker_folder` sets it.

We rejected:

- **Renaming the board for the user.** A rename from outside Obsidian does not update the links and embeds.
- **A setting for the name or for the headings.** Two names or two shapes would each need tests and docs.
- **New properties in place of the heading.** `Index` already has the company and the role.

## 📈 Consequences

- Nothing breaks on an update. An earlier board and earlier notes work as they are.
- With the inline title off, or outside Obsidian, a note shows no title.
- With several notes open, tabs called "Company" look alike, and the text no longer says whose they are.
- An advert whose first line is exactly the title rolecrawl would have written loses that line when the titles are taken out.
- Both board names need support until a major release.
- Someone who goes back to 5.0.x must give the board its earlier name first. Otherwise `tracker` writes a second one.
- What the board shows does not change.
