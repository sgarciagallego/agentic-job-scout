<!-- Diátaxis: explanation -->
# 0013. A role that only says "Remote" stays eligible

## 🚦 Status

Accepted, 2026-12-22

## 🧩 Context

An advert may give "Remote" as its only location, and name no country. The review then marks `open_to_home` as "Not stated".

The prompt said that a role marked No is not eligible. It never said what "Not stated" means for eligibility. So Claude had to assume an answer, and it sometimes left such a role out. A golden case failed that way in some runs and passed in others.

The rest of the pipeline is clear. The gate never drops a role for missing information. `settle_location` keeps a role that is Not stated, and marks it for the user to check. Only the prompt was silent.

## 🎯 Decision

We will add one sentence to `prompts/review.md`, after the one about No:

```text
A role that is Not stated is still eligible on location: never exclude it for that alone, because it is kept and marked for them to check.
```

"For that alone" keeps every other rule. A hybrid role must still be within `office_days_max`, and a role that fails on skills still fails. [How it works](../../how-it-works.md) describes eligibility, and a test pins the sentence.

Claude's reasons showed the cause: the skills fit was right, and the exclusion came from the location. So two changes to the skills rules were tried first, and both failed:

- **Leaving soft skills out of the count of gaps.** That let in a role which should be left out.
- **Keeping a soft skill soft where the evidence lists it as a gap.** The case still failed.

We also rejected:

- **Turning an exclude back into an include in `settle_location`.** The code cannot tell why Claude excluded a role. It might have failed on skills or on the user's `never` list.
- **Recording the case as an exclude.** That would hide the fault, and every user would lose such roles.
- **Changing the evidence for the golden cases.** It was not needed once the cause was found.
- **Stating the exception in the eligibility rule itself.** It would be clearer there, but the wording that was measured already holds the meaning. A new wording needs new runs.

This was checked against the [prompts](../checklists/prompts.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- A remote role that does not say where it hires reaches the tracker with "Needs a look", when its skills fit.
- A role that is No is still left out.
- Someone with their own copy of `review.md` must add the sentence. [Customising](../../customising.md) covers copies of prompts.
- Ten golden runs in a row passed. That still allows a failure rate of about one in four, at 95% confidence. It says nothing about another model or the `api` backend.
