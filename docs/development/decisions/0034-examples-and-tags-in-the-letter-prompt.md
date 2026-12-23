<!-- Diátaxis: explanation -->
# 0034. Examples and tags in the letter prompt

## 🚦 Status

Accepted, 2026-12-23

## 🧩 Context

The project had no standard for how a prompt is written. Anthropic publishes a [prompting guide](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices.md), and a page for [Claude Sonnet 5.6](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6.md), the model the default alias gives on Claude Code. Set against them, the letter prompt had a role, numbered steps and its data in tags. It had no tags around its instructions, no examples, and several rules with no reason.

The Sonnet page also says to add its text "only where you see the behavior it describes". So the change needed a test, not only a guide.

## 🎯 Decision

**The letter prompt has tagged parts, four example openings and more reasons.** Every earlier rule stays, and the answer's fields keep their names. The examples are of invented people: two with long careers, one new to the field and one changing career. The prompt says that nothing in them may appear in a letter. The new tags join `BLOCKS` in `draft.py`, so an advert cannot open one. The prompt is about 330 words longer, most of it the examples.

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

The one shared run is "and I'd like to do", in both. The old prompt never saw the examples, so it is chance. The measure set beforehand was none at all, so by its letter the new prompt misses it.

**The long data stays where it is, for now.** A draft with 49 KB of evidence, a short CV and a short advert sent 23,631 tokens. That is over the guide's 20,000. With evidence of a few kilobytes it sends under 6,000. On Claude Code, the instructions are the system prompt, and the data comes above the request. On the API, `llm._system` puts the rules before the evidence. Swapping the two there would follow the guide, and both would still be cached together. It would also change the review, so it needs golden cases and a test with long evidence of its own.

This was checked against the [prompts](../checklists/prompts.md), [CVs and cover letters](../checklists/applications.md), [code](../checklists/code.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Nothing is breaking. No setting, schema or dependency changes.
- Seven pairs of ten can happen by chance, so the test shows letters no worse, and only suggests better. The judge often called the gap small. It preferred the old letter in both pairs for the person changing career.
- Most openings still start "I'm a" or "I" and name the role early. The examples loosened that only a little.
- The test used Claude Code, short evidence, English, no writing guides and no list of other openings. It counted no PDF pages. It says nothing about another model or the API.
- A copy of the prompt in `~/.config/rolecrawl/` works as before, without the examples. [Customising](../../customising.md#prompts) says how to add them.
