<!-- Diátaxis: explanation -->
# 0035. The review prompt keeps its form

## 🚦 Status

Accepted, 2026-12-23

## 🧩 Context

`prompts/review.md` decides which jobs a person sees. Its rules are one block of about 1,060 words, with no tags and no whole examples. Anthropic's [prompting guide](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices.md) asks for both. Its page for [Claude Sonnet 5.6](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6.md) says to run existing prompts first, and add text "only where you see the behavior it describes".

No fault had been seen. So a new form was written and tested against the present one.

## 🎯 Decision

**We will keep the review prompt as it is.** The new form was no worse, but showed no gain, and it sends more tokens with each advert. The [prompts checklist](../checklists/prompts.md#how-it-is-written) asks for a fault seen or a tested gain.

**What was tried.** The new form kept every rule, field and placeholder. It had tagged parts for the task, skills fit, eligibility, answer fields and examples, with a line or bullet for each condition. Two rules gained a reason. Three short examples, of invented people in other fields, showed a soft gap, a hard gap and a "Remote" with no country.

**The test.** The measures and right answers were written down first. The rule was that a tie means no change. Both prompts reviewed 21 adverts three times each: the nine golden cases with a recorded verdict, and twelve invented hard ones. The evidence was `tests/evidence.md`.

| Measure | Old | New |
|---|---|---|
| Right decision | 63 of 63 | 63 of 63 |
| Wrong excludes | 0 | 0 |
| Right skills fit, where one answer was set | 44 of 48 | 45 of 48 |
| Right `open_to_home` | 60 of 63 | 60 of 63 |
| Right `remote` | 48 of 48 | 48 of 48 |
| Missing or malformed fields | 0 | 0 |
| Adverts whose decision differed between runs | 0 | 0 |
| Adverts whose skills fit differed between runs | 3 | 0 |
| Tokens in, mean | 6,087 | 6,800 |
| Seconds, median | 6.6 | 6.5 |

- **The three `open_to_home` misses are a mistake in the answer set beforehand.** It said No for a golden advert listed as "EU". The advert's text names the UK, so Yes is right.
- **Every skills fit miss was High in place of Medium,** which changes no decision. The new prompt missed all three runs of an advert that asks for two soft skills, though its first example shows that very call.
- **More runs did not separate them.** Two adverts had differed most, so each prompt reviewed both five more times. Over all eight runs of each, the old prompt gave Medium in 8 of 16, and the new in 10 of 16.

## 📈 Consequences

- Nothing changes for anyone, and a copy of the prompt needs no edit.
- Both prompts were right on every decision, so these adverts cannot show that either is better. Only 33 of each prompt's 63 runs could end in a wrong exclude. None did, which still allows a rate of up to about 9%.
- The test used Sonnet 5.6 on Claude Code, short evidence, English and one invented person in web work who takes only remote jobs. It says nothing about another model, the API, another field, hybrid work or a filled `personal_values`.
- Whoever tries this again needs a misjudged advert first. Rating soft skills High is the one weakness seen, and neither the tags nor the example cured it.
