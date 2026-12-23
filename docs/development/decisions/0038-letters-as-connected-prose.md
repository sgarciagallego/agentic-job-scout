<!-- Diátaxis: explanation -->
# 0038. Letters as connected prose

## 🚦 Status

Accepted, 2026-12-23. It changes part of [0033](0033-a-letter-gives-the-whole-length-of-experience.md) (when the latest job is named) and [0034](0034-examples-and-tags-in-the-letter-prompt.md) (the four examples).

## 🧩 Context

A drafted letter could read as separate facts in a row, its opening above all. Three things pushed it there. The prompt packed experience, latest job, role, company fact and reason into one paragraph, and gave each fact "one or two sentences". The research handed over openings and gap sentences in the same shape. And a check on sentences over 30 words said "consider splitting".

Guidance on flow is about links, not length:

- "Cohesion, or local flow, means that the ideas are connected clearly at the sentence level" ([University of North Carolina](https://writingcenter.unc.edu/tips-and-tools/flow/)).
- "Put in the topic position the old information that links backward" ([Gopen and Swan](https://prod.lsa.umich.edu/content/dam/sweetland-assets/sweetland-documents/Graduates/DWG/The-Science-of-Scientific-Writing.pdf)). The topic position is the start of a sentence.
- "Vary sentence patterns and length" ([MIT](https://web.mit.edu/21w732/www/Handouts/guideline-tech-write.htm)). It is about technical writing, and does not speak of links between sentences.

## 🎯 Decision

**Both prompts ask for connected prose.** Each sentence starts from something just said. The opening makes one point and holds fewer facts. Gaps reach the letter as notes, not sentences. Two facts are joined as cause and effect only when the evidence does so. All four examples are reworded to match.

**Sentence length is not checked.** In the test below, the warning would have come up for 7 of the 12 letters the reader preferred, and 8 of the 12 others. So it told nothing apart.

**The test.** What would pass was written down first. Six invented people, one new to work, each had two letters from each version, by Sonnet 5.6 on Claude Code. Opus read each pair blind and whole. The wording was changed four times before this result.

| Measure, in 12 pairs | Old | New |
|---|---|---|
| Each sentence leads to the next | 2 | 10 |
| Sounds more like a person | 4 | 8 |
| Would rather receive | 3 | 9 |
| Statements the evidence denies, or does not hold | 0, 6 | 0, 4 |
| Of those, invented causes or links | 2 | 1 |
| How alike openings are (0 to 1, lower is better) | 0.185 | 0.140 |
| Longest letter, in words | 306 | 319 |

**One fault is left.** Ten of the 12 new openings say "I imagine", to guess what the employer's news means for them. The reader saw one person's letters at a time, so never met the habit. A wording without guesses was preferred in 4 of 6 pairs, with as many statements at fault as the old. It missed one limit set beforehand, by one want answered only partly, so it is not taken here.

**Signs of AI writing were tried in two ways, and neither is taken.** The signs came from [Wikipedia's list](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing), which is "descriptive", and [a study of how models write](https://arxiv.org/html/2410.16107v2). Two of the people were given writing guides of their own for this.

| Tried | Preferred | Statements at fault | Why not |
|---|---|---|---|
| A section on eight signs in the letter prompt | 10 of 16 | 8, against 5 without | Five invented links, against one |
| That, then a second call that edits the letter | 12 of 16, against the section alone | 6, against 8 | It kept all five links |
| The edit alone, with the signs in its own prompt | 2 of 8 | 1, against 2 | It cut the joins that led from one sentence to the next |

The edit took about 11 seconds, 10,400 tokens in and 1,800 out for each letter. Neither way kept a guide's voice better or worse in four sets, which is too few to tell.

This was checked against the [prompts](../checklists/prompts.md), [CVs and cover letters](../checklists/applications.md), [code](../checklists/code.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Nothing is breaking, and there is no new setting, call or dependency.
- A letter's request is about 1,000 tokens longer, and took about 4 seconds more.
- The blind reader is not steady. The same letters gave a different count of faults in another reading, so small differences can be chance.
- The test used one model, one backend, English, and evidence of about 10 KB. It read first drafts, before any check.
- A copy of either prompt in `~/.config/rolecrawl/` keeps its wording ([Customising](../../customising.md#prompts)).
