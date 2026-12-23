<!-- Diátaxis: explanation -->
# 0038. Letters as connected prose

## 🚦 Status

Proposed, 2026-12-23. It changes part of [0034](0034-examples-and-tags-in-the-letter-prompt.md) (the four examples).

## 🧩 Context

A drafted letter could read as separate facts in a row. The prompt gave each fact "one or two sentences", the research handed over ready-made sentences, and a check on sentences over 30 words said "consider splitting".

Guidance on flow is about links, not length:

- "Cohesion, or local flow, means that the ideas are connected clearly at the sentence level" ([University of North Carolina](https://writingcenter.unc.edu/tips-and-tools/flow/)).
- "Put in the topic position the old information that links backward" ([Gopen and Swan](https://prod.lsa.umich.edu/content/dam/sweetland-assets/sweetland-documents/Graduates/DWG/The-Science-of-Scientific-Writing.pdf)). The topic position is the start of a sentence.
- "Vary sentence patterns and length" ([MIT](https://web.mit.edu/21w732/www/Handouts/guideline-tech-write.htm)). It is about technical writing, and does not speak of links between sentences.

## 🎯 Decision

- **Each sentence takes up something from the one before.** Only what the evidence connects is connected.
- **The opening is plain.** One sentence says who the person is and the role. Then a company fact leads to one piece of their own work, and what the two have in common.
- **The work shows the ability.** No beliefs about how work should be done, no promises, and no guesses at what the company needs. A small liking is welcome.
- **Four signs of AI writing are left out, with nothing put in their place.** A colleague is never named.
- **Gaps reach the letter as notes,** and sentence length is not checked.

**How it was tested.** Eight invented people in different fields, letters by Sonnet 5.6 on Claude Code, read blind by Opus. What would pass was written down before each round.

**A person's choice went against the scoring.** An earlier wording won 9 of 12 pairs with the blind reader, on every measure set. A person then read three of those pairs blind, and chose the old letter in two. One new letter sounded overconfident. It opened on the writer's outlook, where the old one said plainly who they were. So that wording was dropped, and the blind reader's preference counts as a weak guide.

**The wording written after that,** against the old one. The blind reader was given the person's choices as a guide to taste:

| Measure | Old | New |
|---|---|---|
| Statements the evidence does not hold, in 16 letters | 16 | 0 |
| Of those, invented causes or links | 10 | 0 |
| More full of itself, in 10 pairs (1 tie) | 9 | 0 |
| Would rather receive, in 10 pairs | 8 | 2 |
| Wants answered: yes, partly, no | 48, 0, 0 | 44, 3, 1 |

It missed the pass mark on preference. The reader said it joined the company fact to the work with a bare "and", and had lost the person's likings. **The wording here mends those two, and is not measured.** Four letters were written with it. A reading by hand found three small slips. One claimed a reaction to the company's news, one called student nurses new staff, and one added a "so".

We rejected:

- **A longer section on eight signs of AI writing.** Preferred in 10 of 16 pairs, but with five invented links against one. It asked the writer to join and rework. The short rule only removes, and had little to do: "rather than" stood in 2 of 16 old letters and none of the new. The signs come from [Wikipedia's list](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing), which is "descriptive", and [a study of how models write](https://arxiv.org/html/2410.16107v2).
- **A second call that edits the letter.** It lost 6 of 8 pairs, for about 11 seconds and 12,200 tokens each.

This was checked against the [prompts](../checklists/prompts.md), [CVs and cover letters](../checklists/applications.md), [code](../checklists/code.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Nothing is breaking, and there is no new setting, call or dependency.
- "I'd like to do more of" stood in 8 of the 16 measured openings. The mended wording asks for fresh words, and four letters are too few to show it works.
- The blind reader is not steady. It has given the old letters from 6 to 16 faults in different readings.
- The test used one model, one backend, English, and first drafts before any check. The last round gave nobody a writing guide.
- A copy of either prompt in `~/.config/rolecrawl/` keeps its wording ([Customising](../../customising.md#prompts)).
