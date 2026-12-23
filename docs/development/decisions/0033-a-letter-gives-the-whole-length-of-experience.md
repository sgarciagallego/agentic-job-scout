<!-- Diátaxis: explanation -->
# 0033. A letter gives the whole length of experience

## 🚦 Status

Accepted, 2026-12-23. It changes part of [0021](0021-working-hours-and-language-in-the-prompts.md). Changed in part by [0038](0038-letters-as-connected-prose.md), which names the latest job in the opening only when the reason builds on it.

## 🧩 Context

A drafted letter can open with how long the last job lasted, and never say how long the person has worked. Someone with six years of experience then reads as someone with two.

Two parts of the prompts can lead there:

- Decision 0021 asks the opening for what someone does now, or has just finished. That suits a person on a course. For others it points at the latest job, and a job is easily told by its length.
- The writer is shown how the other letters open, and told not to open the same way. When they all give the total, leaving it out is one way to obey.

Neither is proven to be the cause. No check looks at it, since the claim check allows a plain count such as "2 years".

## 🎯 Decision

**The opening gives the total, and never the length of one job.** The letter prompt and the research that suggests openings both say so. The total is given once, when the evidence states it or its dates show it. The latest job is named for the work done there. Someone new to the field, on a course or changing career says what they do now or have just finished, with no count of years.

**A fact may be in every letter.** The sentence it stands in and the reason for wanting the job must be new.

**The claim check fails an opening that gives only the length of one job or stretch.** It passes when the letter gives a longer count of the writer's years anywhere, or when the evidence gives that count as years of experience. A doubtful sentence passes. [The claim check](../../application-rules.md#what-the-checks-test) has the rule.

We rejected:

- **Failing a letter by the total in the evidence.** We built and tried this. People state a total in many ways, so the check often found none and judged nothing. It could also take the wrong number: years in an earlier career, or a requirement copied from an advert. It then told the writer to claim it.
- **Working out the total from dates.** Gaps, overlaps and an earlier career all need a guess.
- **A warning instead of a failure.** A warning never sends the letter back to be written again.

This was checked against the [prompts](../checklists/prompts.md), [CVs and cover letters](../checklists/applications.md), [code](../checklists/code.md), [terminal output](../checklists/terminal-output.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Nothing is breaking. No setting, schema or dependency changes.
- Someone whose whole career is one job passes when their evidence gives its length as years of experience, or the letter says "two years of experience". Otherwise the letter can fail.
- The evidence is read only to pass a sentence. So a count it gives for one skill, such as "two years of experience with spreadsheets", also passes a job of that length.
- The check knows a few common sentence shapes, so it misses others.
- The check reads English phrases. A letter in another language passes.
- A letter that fails is written again, up to twice, which costs a call to Claude each time. A letter you edit is held to the check too.
- A copy of a prompt in `~/.config/rolecrawl/` keeps its own wording. [Customising](../../customising.md) says what such a copy lacks.
- Tests show what the prompts say and what the check fails. Only a person reading new drafts can tell whether the letters got better.
