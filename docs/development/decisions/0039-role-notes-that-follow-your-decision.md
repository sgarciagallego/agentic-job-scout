<!-- Diátaxis: explanation -->
# 0039. Role notes and a board that follow your decision

## 🚦 Status

Accepted, 2026-12-23. [0044](0044-properties-with-clear-names.md) changes part of it: `why_not` became `dealbreaker`, `depth` and the tags went, and `init` offers to change the notes that exist.

## 🧩 Context

You read a role's notes and card to decide, to write or to check. Much of what they showed did none of these. Some properties are seldom filled in, and "Needs a look" marked too many roles to tell any apart. A new `Application` note was a list of empty sections. Why you want the job, which a letter needs most, had no place of its own.

What others do:

- **A small core.** [Himalayas](https://himalayas.app/docs/job-application-tracker) keeps about eight fields, with one free field for contacts and reminders. Its cards show a date only when the advert has expired or soon will. [Huntr](https://help.huntr.co/en/articles/12640406-understanding-the-job-card) shows a deadline on a card that has one.
- **Against us.** [Teal](https://help.tealhq.com/en/articles/14435727-how-to-track-your-job-applications) keeps contacts and follow-up dates, and argues that following up brings more replies.
- **Less on show helps.** "Every extra unit of information in an interface competes with the relevant units of information" ([Nielsen Norman Group](https://www.nngroup.com/articles/aesthetic-minimalist-design/)). What is rarely used can wait on a second screen ([progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/)). What is rare but costly to miss cannot: the same group warns against looking only at the busiest 20% ([Pareto principle](https://www.nngroup.com/articles/pareto-principle/)).
- **A cue beats a blank.** "Recognition is easier than recall because it involves more cues" ([recognition and recall](https://www.nngroup.com/articles/recognition-and-recall/)).

What Obsidian allows:

- **One sentence fits a property.** "Text properties contain a single line of text" ([properties](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Editing%20and%20formatting/Properties.md)).
- **A value can depend on the status, a field cannot.** Formulas have `if()` and `html()` ([functions](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Bases/Functions.md)), but the fields are chosen for a whole view ([Kanban view](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Bases/Layouts/Kanban%20view.md)). In the code of Obsidian 1.15.1, an empty one keeps its label and shows a dash.
- **You type in the note, not on the card.** In that code a card's values are read-only, and a table's can be edited. Obsidian "works similarly on mobile as it does on desktop" ([mobile app](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Getting%20started/Mobile%20app.md)).
- **Empty columns stay.** With an order of its own, the board draws every column. A status left out of that order hides its cards.

## 🎯 Decision

**`motivation` holds one rough sentence on why you want the job.** It comes first with `status`, `why_not` and `applied`, the other properties you edit. A Shortlisted card without one shows "Add motivation". Up to three facts from the light research stand under Summary, to react to. They are never worded as reasons.

**A draft reads it inside `<my_notes>`, labelled.** The letter prompt already puts a reason given there first, so no prompt changes. An empty one never stops a draft: the Log and "Reasons to want this job" then say the reason was Claude's.

**The card shows the role, fit, location, pay and motivation.** A closed advert, a closing date or a changed advert comes after the pay when there is one: "£60k to £75k · Closes 14 Jan". Each table has at most seven columns.

**`Index` reads in the order you decide:** Summary, Fit with the gaps in it, Before you apply, Details, My notes. A section appears, in any of the notes, once it has content. "Before you apply" keeps its name and holds only what to check or do.

**New notes leave out seven properties.** You lose the reminder Teal argues for: a date or a name goes in My notes, and nothing shows it on the board.

| Property | Why |
|---|---|
| `needs_check` | It marked most roles. What to check is in "Before you apply" |
| `contact`, `referral`, `follow_up` | Seldom filled in. The Follow up view goes too |
| `years_asked`, `posted` | Nothing decided on them. Details has both |
| `research` | Nothing read it. The `Company` note says how deep its research is |

**Notes that exist are not rewritten,** and the CSV export keeps a column for each of these. So its columns are no longer only the keys in `PROPERTIES`, as [decision 0014](0014-tracker-interface-and-csv-export.md) had it. `./rolecrawl init` already offers to rewrite a board that differs, after a copy. It now tells a board you changed from one an earlier version wrote, and for yours it suggests no.

We rejected:

- **A score from 1 to 5,** as Teal and Himalayas have. A letter cannot use it.
- **Reasons to pick from.** A picked reason reads as yours and is not.
- **Fewer columns on the board.** Renaming or merging statuses would be breaking.
- **Adding the property to every note.** Each write is a new revision for a sync tool.

[Reference](../../reference.md#role-properties) has the properties, notes and card. This was checked against the [code](../checklists/code.md), [settings](../checklists/settings.md), [vault writes](../checklists/vault-writes.md), [board](../checklists/board.md), [applications](../checklists/applications.md), [personal data](../checklists/personal-data.md), [terminal output](../checklists/terminal-output.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Nothing is breaking. There is no new setting, command or call to Claude.
- Older notes keep every value and section. You add `motivation` to one yourself, in the note or in the Open roles table.
- A board you never rewrite still works, with two differences. It shows no motivation. Needs a look, Years asked and Posted are blank there for each new role, as new notes do not have them. What to check is in the note.
- `init` names the Follow up view when it offers the new board. It counts the roles with a follow-up date, a contact or a referral, and suggests no when there is one.
- A motivation wrapped over several lines is read whole. One in a form that cannot be read for certain is said in the Log, and never called empty.
- The CSV file gets a `motivation` column after the other properties. The earlier ones stay where they were.
- A card past Shortlisted with no motivation shows a dash there.
- The review is still asked for `needs_check`, which nothing reads now. Taking it out changes a prompt and a schema, which needs its own test.
