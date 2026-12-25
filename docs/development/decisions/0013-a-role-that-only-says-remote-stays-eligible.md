<!-- Diátaxis: explanation -->
# 0013. A role that only says "Remote" stays eligible

## 🚦 Status

Accepted, 2026-12-22

## 🧩 Context

An advert may give "Remote" as its only location, and name no country. The review then marks `open_to_home` as "Not stated".

The prompt says that a role marked No is not eligible. If it never says what "Not stated" means for eligibility, Claude has to assume an answer. The same advert is then kept in one run and left out in the next.

The rest of the pipeline is clear. The gate never drops a role for missing information. `settle_location` keeps a role that is Not stated, and marks it for the user to check. Only the prompt needs to say it.

## 🎯 Decision

We will add one sentence to `prompts/review.md`, after the one about No:

```text
A role that is Not stated is still eligible on location: never exclude it for that alone, because it is kept and marked for them to check.
```

"For that alone" keeps every other rule. A hybrid role must still be within `office_days_max`, and a role that fails on skills still fails. [The pipeline](../pipeline.md#eligibility) describes eligibility, and a test pins the sentence.

The cause is the location, not the skills fit. So two changes to the skills rules do not help:

- **Leaving soft skills out of the count of gaps.** That lets in a role which should be left out.
- **Keeping a soft skill soft where the evidence lists it as a gap.** The role is still left out.

We also rejected:

- **Turning an exclude back into an include in `settle_location`.** The code cannot tell why Claude excluded a role. It might have failed on skills or on the user's `never` list.
- **Expecting such a role to be left out, in the golden case.** That would hide the fault, and every user would lose such roles.
- **Changing the evidence for the golden cases.** It is not needed: the cause is the wording of the prompt.
- **Stating the exception in the eligibility rule itself.** It would be clearer there, but the sentence as it stands already holds the meaning. A new wording needs new golden runs.

This was checked against the [prompts](../checklists/prompts.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- A remote role that does not say where it hires reaches the tracker with "Needs a look", when its skills fit.
- A role that is No is still left out.
- Someone with their own copy of `review.md` must add the sentence. [Customising](../../customising.md) covers copies of prompts.
- A golden run shows only that the sentence works on the model and backend it uses. One pass is weak evidence: a case that fails one time in four would pass ten runs in a row about 6% of the time.
