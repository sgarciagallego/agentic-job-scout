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
- **The examples are three whole short letters,** as an opening alone cannot show the shape. The check on copied phrases covers them.

What 0038 says about tone stays.

**How it was tested.** Eight invented people in different fields, two letters each, by Sonnet 5.6 on Claude Code, read blind by Opus. What would pass was written down first. The wording was mended twice, and these letters came from the last mend:

| Measure | Old | New |
|---|---|---|
| Statements denied, not held, misleading | 0, 5, 0 | 0, 2, 0 |
| Of those, invented links | 3 | 1 |
| Sentences that let a reader assume a missing skill | 2 | 0 |
| Letters that say what the person lacks | 10 | 0 |
| Wants with work behind them left out, of 38 | 0 | 0 |
| Would interview: yes, maybe, no | 13, 2, 1 | 12, 4, 0 |
| The same, for the four people short of a top want | 6, 1, 1 | 4, 4, 0 |
| Average score for those four, of 100 | 66 | 70 |
| Called misleading once the gap was told | 0 | 0 |
| Letters over 330 words | 1 | 2 |

**The gain for people who lack something is not clear.** The electrician rose from maybe and no to two maybes, and the accountant scored higher. The person new to work fell from two yeses to two maybes. The reader often noticed the silence, and named it as a doubt.

A review then led to small changes in both prompts. **A separate small run** wrote new notes and one letter for each person, read beside the same old letters:

| Measure | Old, 16 letters | Final prompts, 8 letters |
|---|---|---|
| Statements denied, not held, misleading | 0, 7, 0 | 1, 1, 0 |
| Of those, invented links | 3 | 1 |
| Sentences that let a reader assume a missing skill | 2 | 0 |
| Letters that say what the person lacks | 10 | 0 |

**It missed its mark on truth.** Two faults in 8 letters is twice the rate of the run before, 2 in 16, though still below the old wording. One letter put a talk before the shift, where the evidence has it at the start. The other gave an invented reason for a design choice. The run is too small to tell a real loss from chance.

We rejected:

- **Going on naming a gap once, with what makes up for it.** The reader sometimes trusted it more, but also quoted it as the reason to say no.
- **Failing a draft that names a gap.** Code cannot judge every sentence, and a true letter must not be lost.

This was checked against the [prompts](../checklists/prompts.md), [CVs and cover letters](../checklists/applications.md), [code](../checklists/code.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Nothing is breaking, and there is no new setting, call or dependency.
- The letter prompt is about 450 words longer, or a fifth. Half of that is the whole letters, and half the new parts.
- A reason inferred from the evidence is still the weak part. The separate reading found it would fit another company in 3 of 6 new letters and 2 of 6 old ones. Such a draft is written again. Three letters for people who gave their own reason all used it, unembellished.
- Two of the 16 letters ran over 330 words, though each fitted its page. One announced its proof as "my closest work", which the prompt forbids.
- The check for what a letter says you lack reads English only, and only plain wording.
- The blind reader is not steady: it found 5 faults in the old letters in this reading, and 11 in the one before.
- The test used one model, one backend, English, and first drafts before any check. No person has read the new letters blind.
- A copy of a prompt in `~/.config/rolecrawl/` keeps its wording ([Customising](../../customising.md#prompts)).
