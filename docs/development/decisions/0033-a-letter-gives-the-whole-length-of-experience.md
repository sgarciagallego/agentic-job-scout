<!-- Diátaxis: explanation -->
# 0033. A letter gives the whole length of experience

## 🚦 Status

Accepted, 2026-12-23. It changes part of [0021](0021-working-hours-and-language-in-the-prompts.md).

## 🧩 Context

A drafted letter can open with how long the last job lasted, and never say how long the person has worked. Someone with six years of experience then reads as someone with two.

Two parts of the prompts can lead there:

- Decision 0021 asks the opening for what someone does now, or has just finished. That suits a person on a course. For others it points at the latest job, and a job is easily told by its length.
- The writer is shown how the other letters open, and told not to open the same way. When they all give the total, leaving it out is one way to obey.

Neither is proven to be the cause. No check looks at it, since the claim check allows a plain count such as "2 years".

## 🎯 Decision

**The opening gives the total, and never the length of one job.** The letter prompt and the research that suggests openings both say so. The total is given once, when the evidence states it or its dates show it. The latest job is named for the work done there. Someone new to the field, on a course or changing career says what they do now or have just finished, with no count of years.

**A fact may be in every letter.** The sentence it stands in and the reason for wanting the job must be new.

**The claim check fails a letter that gives only the length of one job or stretch.** It judges only when the evidence states one total plainly, and passes a doubtful case. [How the total is found](../../application-rules.md#how-the-total-is-found) has the rules.

We rejected:

- **Working out the total from dates.** Gaps, overlaps, part-time work and an earlier career all need a guess.
- **A setting for the total.** The `Evidence.md` template already has a line for it.
- **A warning instead of a failure.** A warning never sends the letter back to be written again.
- **Asking the separate reading of the letter.** It is never given the evidence, so it cannot know the total.

This was checked against the [prompts](../checklists/prompts.md), [CVs and cover letters](../checklists/applications.md), [code](../checklists/code.md), [terminal output](../checklists/terminal-output.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Nothing is breaking. No setting, schema or dependency changes.
- Someone whose evidence states no plain total gets the new prompts and no check.
- The check reads English phrases. A letter in another language passes.
- A letter that fails is written again, up to twice, which costs a call to Claude each time. A letter you edit is held to the check too.
- A copy of a prompt in `~/.config/rolecrawl/` keeps its own wording. [Customising](../../customising.md) says what such a copy lacks.
- Tests show what the prompts say and what the check fails. Only a person reading new drafts can tell whether the letters got better.
