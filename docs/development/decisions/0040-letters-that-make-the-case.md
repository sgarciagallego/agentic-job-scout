<!-- Diátaxis: explanation -->
# 0040. Letters that make the case

## 🚦 Status

Accepted, 2026-12-23. It changes part of [0038](0038-letters-as-connected-prose.md) (the opening, and gaps in the letter) and of [0034](0034-examples-and-tags-in-the-letter-prompt.md) (the examples).

## 🧩 Context

A letter answered what the advert wants in turn, so the strongest work got no more room than the third. It gave the reason for applying half a sentence, and seldom said what the work had to do with the job. It also had to say which of the top three wants the person lacked. In a test, 10 of 16 letters did, 16 times in all.

People who advise on letters say otherwise:

- "Start with the punch line", which is why the job excites you and "what you bring to the table" ([Jodi Glickman, in Harvard Business Review](https://economics.virginia.edu/node/1791)).
- "Focus on what you can do, not what you can't" ([Prospects](https://www.prospects.ac.uk/careers-advice/cvs-and-cover-letters/cover-letters/)).
- Do not do "the work of throwing out your own application for the hiring manager" ([Lily Zhang, in The Muse](https://www.themuse.com/advice/dear-job-seekers-stop-apologizing-for-the-experience-you-dont-have)).

Against that, [Adam Grant](https://adamgrant.substack.com/p/in-a-job-interview-this-is-how-to) tells of an applicant who opened with what she lacked, and got the job. It is one story.

## 🎯 Decision

- **The letter makes one case.** The opening gives who, the role and the strongest proof. That proof is then told fully, beside the fact in the advert it meets. A shorter second proof follows, then why this company, and a wish to talk.
- **It never says what the person lacks, and never hints that they have it.** The nearest real work is given as exactly what it was. With nothing near, the want is left out. The [three exceptions](../../application-rules.md#what-the-letter-says-about-gaps) are an advert that asks, a legal requirement, and the person's own request.
- **The person is told instead.** "Gaps for the letter" keeps its name, so older notes still work. It now holds an honest answer to have ready.
- **Two warnings, and no new call.** Code warns when a letter says what the person lacks in a few plain ways. It does not judge whether the advert or the person asked for that, since a warning is easy to pass over. The separate reading warns, and no longer fails the draft, when a want rated Gap is left out.
- **It always says where to see work that a private value opens.** The master CV may give an address with a value such as `[password]` beside it. Code sends back a letter without both. Only a name in `secrets_file` that says it opens something counts, so a home street is never pushed into a letter. An edit is not held to it.
- **The examples are three whole short letters,** as an opening alone cannot show the shape. The check on copied phrases covers them.

What 0038 says about tone stays.

**How it was tested.** Eight invented people in different fields, letters by Sonnet 5.6 on Claude Code, read blind by Opus. What would pass was written down before each run. These are two letters for each person with the wording the maintainer accepted, read beside the same number from the old:

| Measure | Old | New |
|---|---|---|
| Statements denied, not held, misleading | 0, 9, 0 | 0, 3, 0 |
| Of those, invented links | 4 | 3 |
| Sentences that let a reader assume a missing skill | 2 | 0 |
| Letters that say what the person lacks | 10 | 0 |
| Wants with work behind them left out, of 38 | 0 | 0 |
| Letters over 330 words | 1 | 0 |

An invented link is a reason or a result that the evidence does not give. One was "because I want everyone on a shift to know what comes next".

An earlier wording was also read as a hiring manager would, 16 letters from each version:

| Measure | Old | Earlier wording |
|---|---|---|
| Would interview: yes, maybe, no | 13, 2, 1 | 12, 4, 0 |
| The same, for the four people short of a top want | 6, 1, 1 | 4, 4, 0 |
| Average score for those four, of 100 | 66 | 70 |
| Called misleading once the gap was told | 0 | 0 |

**It missed these marks,** in the order of the runs:

| Letters | Mark | Result |
|---|---|---|
| The first 16, after which the wording was mended | No more faults than the old, which had 11. At most 1 letter over 330 words | 12 faults, and 2 letters over |
| The 16 the hiring manager read | No worse answers for those four people. At most 1 letter over 330 words | 6, 1, 1 became 4, 4, 0, and 2 letters over |
| 8, after the first review | At most 1 fault | 2 |
| Those 8 and 8 more | At most 2 invented links | 3 |
| The 16 with the accepted wording | At most 2 invented links | 3 |
| The hiring manager's 16, and the last 16 | No stock phrase in more than half | "applying to be your" in 12, then in 11. The old had it in 11 |

The change that gave the accepted wording was made to lower the invented links, and showed no gain. The real gap may be smaller too. A closer check by hand found three more faults in the new letters, and the old had no such second check. The maintainer read letters with this wording, and accepted it knowing it had missed on links.

**The gain for people who lack something is not clear.** The electrician and the accountant did better. The person new to work fell from two yeses to two maybes. The reader often named the silence as a doubt.

**The rule about the address came later,** and was tried in six more letters. Each gave the address and its word where it had to, at once or when told the reason. That includes a letter from an older copy of the prompt, and one whose notes asked for no links.

**A second review asked for no counts of sentences in the prompt.** Each part was then described beside the others, such as "shorter than the lead proof", and eight more letters were written. They had 1 statement not held, no invented link, no assumed skill and no lack, and none was over 330 words. The reader did pass a sentence it had marked before, the one quoted above. But the lead proof was the longest paragraph in 4 of the 8, where the mark was 6. So the counts are back, and the checklist allows them for one part of a letter. They do no better at this: the lead proof was the longest in 9 of the 16 letters above.

We rejected:

- **Going on naming a gap once, with what makes up for it.** The reader sometimes trusted it more, but also quoted it as the reason to say no.
- **Failing a draft that names a gap.** Code cannot judge every sentence, and a true letter must not be lost.
- **Holding a letter to every address in the master CV.** Most CVs give several, and which one suits the job is a choice.

This was checked against the [prompts](../checklists/prompts.md), [CVs and cover letters](../checklists/applications.md), [code](../checklists/code.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Nothing is breaking, and there is no new setting, call or dependency.
- The letter prompt is about 540 words longer, or a quarter. The whole letters are the largest part.
- **An invented reason is still the weak part.** The separate reading that each draft already has is the place to catch the next one. It compares the letter with the evidence, but only for limits given there. Asking it for reasons too would need no new call.
- The same reading found the reason for applying would fit another company in 3 of 6 new letters and 2 of 6 old ones. Such a draft is written again, unless the reason is [the person's own](../../application-rules.md#a-reason-that-would-fit-another-company). Three letters for people who gave their own reason all used it, unembellished. Both came from the earlier wording.
- **Claude uses some of an example's words unprompted.** "Be glad to talk about" stood in 31 of 174 letters written before any example closed one. Once an example held it, the check refused each such letter. The [prompts checklist](../checklists/prompts.md#how-it-is-written) says how an example closes.
- A person who wants a letter without the address has to edit it, as "My notes" does not lift the rule.
- The check for what a letter says you lack reads English only, and only plain wording.
- The blind reader is not steady: it found from 5 to 11 faults in the same 16 old letters, in six readings.
- The test used one model, one backend, English, and first drafts before any check. It has no blind comparison by a person. The examples were reworded in the second review, and no letter was written with them and the counts together.
- A copy of a prompt in `~/.config/rolecrawl/` keeps its wording ([Customising](../../customising.md#prompts)).
