<!-- Diátaxis: explanation -->
# 0038. Letters as connected prose

## 🚦 Status

Accepted, 2026-12-23. It changes part of [0034](0034-examples-and-tags-in-the-letter-prompt.md) (the four examples). Changed in part by [0040](0040-letters-that-make-the-case.md): the shape of the letter, and gaps, which it no longer names.

## 🧩 Context

A drafted letter could read as separate facts in a row. The prompt gave each fact "one or two sentences", the research handed over ready-made sentences, and a check on sentences over 30 words said "consider splitting".

Guidance on flow is about links, not length:

- "Cohesion, or local flow, means that the ideas are connected clearly at the sentence level" ([University of North Carolina](https://writingcenter.unc.edu/tips-and-tools/flow/)).
- "Put in the topic position the old information that links backward" ([Gopen and Swan](https://prod.lsa.umich.edu/content/dam/sweetland-assets/sweetland-documents/Graduates/DWG/The-Science-of-Scientific-Writing.pdf)). The topic position is the start of a sentence.
- "Vary sentence patterns and length" ([MIT](https://web.mit.edu/21w732/www/Handouts/guideline-tech-write.htm)). It is about technical writing, and does not speak of links between sentences.

## 🎯 Decision

- **Each sentence takes up something from the one before.** Only what the evidence connects is connected.
- **The opening is plain.** One sentence says who the person is and the role. Then a company fact leads to one piece of their own work, and what the two have in common.
- **The work shows the ability.** No promises, and no guesses at what the company needs. A small liking is welcome, and so is one belief of the person's own about the people their work is for.
- **Four signs of AI writing are left out, with nothing put in their place.** A colleague is named only when the person asks for it in My notes.
- **Gaps reach the letter as notes,** and sentence length is not checked.

**How it was tested.** Eight invented people in different fields, letters by Sonnet 5.6 on Claude Code, read blind by Opus. What would pass was written down before each round.

**A blind reading by a person went against the scoring.** An earlier wording won 9 of 12 pairs with Opus, but the old letter was chosen in two of three. One new letter sounded overconfident. It opened on the writer's outlook, where the old one said plainly who they were. So the opening was rewritten, and Opus's preference counts as a weak guide. In a later blind reading, the new letters were chosen in two of three. Two changes came after it. One allows a person's own belief about the people their work is for. The other gave the examples different ways to name the role.

**The final wording,** in 16 letters from each version, two for each person:

| Measure | Old | New |
|---|---|---|
| Statements denied, not held, misleading | 0, 14, 1 | 0, 7, 1 |
| Of those, invented causes or links | 8 | 4 |
| Wants answered, of 48 | 48 | 48 |
| Letters over 330 words | 0 | 1 |
| Openings with "and I'm applying" | 9 | 11 |

In the same reading, the wording just before it had 4 statements not held and 2 links. So the last change to the examples may have cost a little. But "and I'm applying" stood in all 16 of its openings, which is why the examples changed.

Opus also compared that wording with the old one in ten pairs, a weak guide. They were both letters of the five people whose letters the person had not read at the start. It would rather receive the new in 6 and the old in 4. The old sounded more full of itself in 7, and the new in 1.

We rejected:

- **A longer section on eight signs of AI writing.** Preferred in 10 of 16 pairs, but with five invented links against one. It asked the writer to join and rework. The short rule only removes, and had little to do: "rather than" stood in 2 of 16 old letters and none of the new. The signs come from [Wikipedia's list](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing), which is "descriptive", and [a study of how models write](https://arxiv.org/html/2410.16107v2).
- **A second call that edits the letter.** It lost 6 of 8 pairs, for about 11 seconds and 12,200 tokens each.

This was checked against the [prompts](../checklists/prompts.md), [CVs and cover letters](../checklists/applications.md), [code](../checklists/code.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Nothing is breaking, and there is no new setting, call or dependency.
- Letters still open alike. "I'm applying to be your" stood in 11 of the 16, though the four examples now name the role in four ways. In use the writer also sees how the person's other letters open, which this test left out.
- A letter that opens with the same whole sentence as another of the person's fails a check, even when the sentence is plain and true. The writer is then asked to say it another way.
- Some slips came back. One letter named a colleague, and two claimed a reaction to the company's news. One gave a liking as the reason for a piece of work.
- A letter's request is about 1,100 tokens longer, and its answer about 540.
- The blind reader is not steady. It gave the same 16 old letters from 15 to 18 faults in three readings.
- The test used one model, one backend, English, and first drafts before any check. The last round gave nobody a writing guide.
- A copy of either prompt in `~/.config/rolecrawl/` keeps its wording ([Customising](../../customising.md#prompts)).
