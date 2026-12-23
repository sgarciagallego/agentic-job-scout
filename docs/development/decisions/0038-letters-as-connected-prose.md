<!-- Diátaxis: explanation -->
# 0038. Letters as connected prose

## 🚦 Status

Accepted, 2026-12-23. It changes part of [0034](0034-examples-and-tags-in-the-letter-prompt.md) (the four examples).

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
- **Four signs of AI writing are left out, with nothing put in their place.** A colleague is never named.
- **Gaps reach the letter as notes,** and sentence length is not checked.

**How it was tested.** Eight invented people in different fields, letters by Sonnet 5.6 on Claude Code, read blind by Opus. What would pass was written down before each round.

**A blind reading by a person went against the scoring.** An earlier wording won 9 of 12 pairs with Opus, but the old letter was chosen in two of three. One new letter sounded overconfident. It opened on the writer's outlook, where the old one said plainly who they were. So the opening was rewritten, and Opus's preference counts as a weak guide. In a later blind reading, the new letters were chosen in most pairs. That wording was then loosened, to allow a person's own belief about the people their work is for.

**The final wording,** against the old one:

| Measure | Old | New |
|---|---|---|
| Statements denied, not held, misleading, in 16 letters | 0, 17, 1 | 0, 8, 0 |
| Of those, invented causes or links | 11 | 5 |
| Wants answered, of 48 | 48 | 48 |
| Letters over 330 words | 0 | 1 |
| Would rather receive, in 10 pairs | 4 | 6 |
| More full of itself, in 10 pairs (2 ties) | 7 | 1 |

The slips left are of kinds the old letters have too. One recurs: both letters for one person gave a liking as the reason for a piece of work, which the prompt forbids.

We rejected:

- **A longer section on eight signs of AI writing.** Preferred in 10 of 16 pairs, but with five invented links against one. It asked the writer to join and rework. The short rule only removes, and had little to do: "rather than" stood in 2 of 16 old letters and none of the new. The signs come from [Wikipedia's list](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing), which is "descriptive", and [a study of how models write](https://arxiv.org/html/2410.16107v2).
- **A second call that edits the letter.** It lost 6 of 8 pairs, for about 11 seconds and 12,200 tokens each.

This was checked against the [prompts](../checklists/prompts.md), [CVs and cover letters](../checklists/applications.md), [code](../checklists/code.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Nothing is breaking, and there is no new setting, call or dependency.
- "And I'm applying" stood in all 16 new openings, against 9 of the old. That is the plain first sentence the prompt asks for. In use the writer also sees how the person's other letters open, which this test left out.
- A letter's request is about 1,100 tokens longer, and its answer about 540.
- The blind reader is not steady. It gave the same 16 old letters 16 faults in one reading and 18 in another.
- The test used one model, one backend, English, and first drafts before any check. The last round gave nobody a writing guide.
- A copy of either prompt in `~/.config/rolecrawl/` keeps its wording ([Customising](../../customising.md#prompts)).
