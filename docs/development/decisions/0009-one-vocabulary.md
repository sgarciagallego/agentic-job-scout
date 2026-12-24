<!-- Diátaxis: explanation -->
# 0009. One vocabulary across the board, the command line and the docs

## 🚦 Status

Accepted, 2026-12-21. [0044](0044-properties-with-clear-names.md) changes part of it: a property is renamed in a minor release while its earlier name is still read.

## 🧩 Context

The board, the command line and the docs can use different words for one action, or one word, such as "board", for two things. A user who learns one then cannot find the other.

Job trackers, command-line tools, project boards and writing guides give some clear answers ([Sources](../sources.md#naming)):

- **`add` puts a thing into a collection.** That is the common word on the command line.
- **A status says where a thing is.** "A status represents the state of an issue at a specific point in your workflow", says Atlassian. GOV.UK warns that a verb there reads as a button.
- **"Applied", "Offer" and "Rejected" are standard** in job trackers. The name of the first column is not.
- **No tracker was found with a column for work that the tool itself is doing.** Nor does any name a column as an instruction to the tool.

A rename has a cost, which depends on where the name is stored. [Versions](../releases-and-ci.md#versions) gives it for each kind.

## 🎯 Decision

We will give each concept one name, and the common one where the evidence gives it.

| Action | Names |
|---|---|
| Adding an advert | `add`, To add, Adding, Add failed, Added |
| Drafting | `draft`, To draft, Drafting, Draft failed, `--draft`, `draft_when_added` |

- **`names.py` holds each name once.** It writes the [Names](../../reference.md#names) section of Reference. The board's file, the help and the messages are built from it or tested against it.
- **"The board" is the kanban,** and a "job board" is a site with adverts.
- **`claims` becomes `check --claims`,** because `check` already does the rest of that work.
- **Three labels say what they show:** "Closes" is the closing date, "Advert link" the address, and "Advert" whether it is open or closed.

We rejected:

- **Assess for adding,** as a column or a command. It would be a third verb beside "add" and "review", and `add` is the standard on the command line.
- **"Add" as a column,** because it is a verb as a status.
- **"Saved" as a column.** Beside Shortlisted, it would read as two words for one state.
- **Shortlist for Shortlisted.** It is a noun or a verb, and the other states are adjectives or participles.
- **`--then-draft`.** It is plainer than `--draft`, but longer, and does not match the command.
- **`draft` as the property's key.** A user may have a property of that name already, with another type.

[Names](../../reference.md#names) in Reference lists every name, the smaller ones too.

Some names stay on purpose, because a new one would break notes or scripts for a word that is already clear. They are the `listing` and `closes` keys, the `Ad` note, the `tracker` command and `migrate --apply`. So are `schedule`, Not applying, the `tracker_*` settings and the Pipeline view.

## 📈 Consequences

- A user who learns one route finds the other, because both use the same words.
- Renaming a status or a property needs a major release and a step in `init`. A command needs a deprecated alias first.
- A changed label reaches a user when they run `rolecrawl tracker` or accept the offer in `init`.
- `--draft` can be misread as "add it as a draft". The help and the label "Draft when added" say what it does.
- "Adding" and "Drafting" go against advice to avoid "-ing" forms in a status. They are kept because they match each other.
