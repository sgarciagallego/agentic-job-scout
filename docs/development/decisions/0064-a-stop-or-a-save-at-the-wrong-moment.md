<!-- Diátaxis: explanation -->
# 0064. A stop or a save at the wrong moment costs nothing

## 🚦 Status

Accepted, 2026-12-25. It narrows the gap that [0002](0002-how-notes-in-the-vault-are-written.md) and [0023](0023-a-note-is-never-lost-to-a-cut-write.md) had accepted.

## 🧩 Context

rolecrawl was run with a stand-in for the AI. It was stopped at each of its file changes, by a kill, by Ctrl+C and by errors from the disk. It was also run while something else typed in the notes, moved cards and renamed roles. Two losses showed that no test had looked for.

- **Reviews were paid for twice.** A run remembers an advert once its role is on the board. When it was stopped before that, the next run asked the AI about every advert again.
- **A line typed at the wrong moment was lost.** Decision 0002 accepts a gap that lasts "as long as one read and one write". That was before 0023, which saves a copy of the text in between and flushes it to the disk. The gap grew to some milliseconds, and an editor that saves by itself can fall in it.

HTTP has the same problem when two people change one page. Its answer is to send the change with a mark of the version it was made from. The server refuses the change when the page is another version by then, "to prevent accidental overwrites" ([RFC 9110, If-Match](https://www.rfc-editor.org/rfc/rfc9110.txt)).

## 🎯 Decision

**We will compare a note with what was read, just before it is written.** `common.change_note` reads the note, works out the new text and writes it only if the note is still the same. If it is not, it starts again from what is there, up to five times. After that the note is left as it is, with an error. Every change to a role's notes goes through it. The steps of `init` make the same comparison.

**We will save each review as it comes in,** in `rated.jsonl` in the state folder. Each is kept under a code made from the whole question: the rules, the evidence, the advert, the AI, the model and the effort. So a review is used again only where the AI would be asked the very same thing. A run that ends removes the reviews it used, and any other goes after 14 days.

We rejected:

- **Remembering an advert as soon as it is reviewed.** A run stopped after that would never add its role to the board.
- **Finding a review by the advert's link.** The advert, the evidence or the rules may have changed since.
- **A lock that Obsidian respects.** There is none, as 0002 says.

This is an Ask change: it changes a convention and two of the AI's modules. It was checked against the checklists for [code](../checklists/code.md), [prompts](../checklists/prompts.md), [personal data](../checklists/personal-data.md) and [vault writes](../checklists/vault-writes.md).

## 📈 Consequences

- After a stop, only the reviews under way are asked for again, and company research for roles not on the board yet.
- A function given to `change_note` can run more than once, so it only computes a text. What else it does, such as telling `cards.py` of a new status, has to be taken back when nothing is written.
- A save after the last look can still be lost. That gap is one comparison long.
- The state folder holds what the AI said of an advert for up to 14 days after a stop. Only the user can read it.
- A user has nothing to do.
