<!-- Diátaxis: explanation -->
# 0034. Examples and tags in the letter prompt

## 🚦 Status

Accepted, 2026-12-23. Changed in part by [0038](0038-letters-as-connected-prose.md), which rewords the four examples, and by [0040](0040-letters-that-make-the-case.md), which replaces them with three short letters.

## 🧩 Context

Letters for one person can open with almost the same sentence. It happens most easily when several are drafted at the same time, because none is told how the others open.

The project also had no standard for how a prompt is written. Anthropic publishes a [prompting guide](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices.md), and a page for [Claude Sonnet 5.6](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6.md), the model the default alias gives on Claude Code. Set against them, the letter prompt had a role, numbered steps and its data in tags. It had no tags around its instructions, no examples, and several rules with no reason.

The guide offers varied examples as a way to steer tone and structure. Whether they help here needed a test.

## 🎯 Decision

**The letter prompt has tagged parts, four example openings and more reasons.** Every earlier rule stays, and the answer's fields keep their names. The examples are of invented people: two with long careers, one new to the field and one changing career. The prompt says that nothing in them may appear in a letter, and that part 2 of the letter's structure sets what an opening says. The new tags join `BLOCKS` in `draft.py`, so an advert cannot open one. The prompt is about 330 words longer, most of it the examples.

**The [prompts checklist](../checklists/prompts.md#how-it-is-written) says how a prompt is written.** A prompt that works is changed only for a fault seen or a test that shows a gain. The other prompts stay as they are.

**The test.** The measures were written down first. Each prompt drafted the same ten letters on Sonnet 5.6 through Claude Code: five invented adverts, four invented people, two runs each, first drafts only. Opus then judged each pair blind, in shuffled order.

| Measure | Old | New |
|---|---|---|
| Failed checks, in ten letters | 0 | 0 |
| Experience given rightly | 10 of 10 | 10 of 10 |
| Words, middle (range) | 226 (182 to 255) | 226 (213 to 263) |
| How alike openings for different jobs are (0 to 1, lower is better) | 0.167 | 0.149 |
| Runs of five words shared with the examples | 1 | 1 |
| Names or facts from the examples | 0 | 0 |
| Pairs the judge preferred overall | 3 | 7 |

**The result is no clear difference in ten pairs.** Seven of ten can happen by chance, and the judge often called the gap small. The new prompt also missed one measure: nothing shared with the examples. Both prompts had the same shared run, "and I'd like to do". The old one never saw the examples, so it is chance.

**A retest of the career changer.** The judge preferred the old letter in both of her pairs. The example then gained a reason for the change, and the lead-in to the examples lost a clause that competed with part 2. Two new letters with that wording, the one that ships, met the two old ones. Each won once, and the judge called both openings a tie. No check failed. The other people were not tested again.

**The long data stays where it is, for now.** A draft with 49 KB of evidence, a short CV and a short advert sent 23,631 tokens. That is over the guide's 20,000. With one to three kilobytes of evidence, the ten new drafts sent 5,496 to 6,291. On Claude Code, the instructions are the system prompt, and the data comes above the request. On the API, `llm._system` puts the rules before the evidence. Swapping the two there would follow the guide, and both would still be cached together. It would also change the review, so it needs golden cases and a test with long evidence of its own.

This was checked against the [prompts](../checklists/prompts.md), [CVs and cover letters](../checklists/applications.md), [code](../checklists/code.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Nothing is breaking. No setting, schema or dependency changes.
- The test does not show that letters now open less alike. Most openings still start "I'm a" or "I" and name the role early.
- The test used Claude Code, short evidence, English, no writing guides and no list of other openings. It counted no PDF pages. It says nothing about another model or the API.
- A copy of the prompt in `~/.config/rolecrawl/` works as before, without the examples. [Customising](../../customising.md#prompts) says how to add them.
