<!-- Diátaxis: explanation -->
# 0013. A role that only says "Remote" stays eligible

## Status

Accepted, 2026-12-22

The owner accepted it under the delegation of 2026-12-22, "you don't have to wait for my go-ahead on anything as long as you don't deviate from the deliverables we have set out for", having held pull request 111 until this case was steady.

## Context

[Decision 0011](0011-claude-code-carries-only-what-rolecrawl-sends.md) stops Claude Code adding the user's own context to rolecrawl's `claude -p` calls. Its pull request is #111. With it, one golden review case stopped passing every time.

The case is the advert from "burnt", titled "High-Functioning Psychopath (Front End)". Its record in `tests/golden.json` says `expect_review: include`. Its only location is the word "Remote", and the advert names no country.

### What was seen

All runs are `ROLECRAWL_REVIEW=1 python3 -m unittest`, on the owner's plan, on 2026-12-21 and 2026-12-22.

| Code | Runs | Every case passed | burnt excluded | plentific included |
|---|---|---|---|---|
| `main`, without #111 | at least 6 | all | 0 | 0 |
| #111's final commit | 6 | 3 | 3 | 0 |
| Candidate A (`7328b06`) | 15 | 0 | 5 | 15 |
| Candidate C (`79e61a4`) | 3, then stopped | 0 | 3 | 0 |
| This fix (`9c32925`), ten in a row | 10 | 10 | 0 | 0 |

### The first reading, and why it was wrong

The case's note reads "Ruling 18 Dec: an unevidenced soft skill (security-minded) is a soft gap, not Low". So the first reading blamed the skills fit. Two candidates followed from it, and both failed.

- **Candidate A** took soft skills out of the count of "four or more must-haves are gaps of any kind". It broke plentific, which must be excluded, in all fifteen runs. One captured reason: "the gaps (one year short on experience, tooling and practices) are soft, and the role is remote and open to the UK." Plentific's exclusion rests on that count, so the count stays.
- **Candidate C** changed one clause, so a soft skill stays soft where the evidence lists it as a gap. Burnt failed in each of its first three runs.

C's failing runs gave their reasons, and those showed the real cause. One read: "Medium: Skills fit is Medium, but the advert says only "Remote" without naming countries, so UK eligibility is not confirmed and the role is excluded on eligibility." The skills fit was Medium all along. The exclusion came from eligibility.

### The cause

The prompt's eligibility rule says the role is eligible only if "It is {{where}}". For a remote role, `review.where_they_work` fills that with "remote and open to someone living in" the country. On `open_to_home`, the prompt says "Not stated when nothing says either way, including when the only location is the word "Remote"". It also says "A role that is No is not eligible". It never says a Not stated role stays eligible.

So a silent advert meets "open to someone living in" the country only if Claude assumes it. Without the extra context, Claude sometimes declined to assume it.

The code shows the intent. `settle_location` in `review.py` excludes a role that is No. A role that is Not stated "is kept but marked to check, with the question to ask". `docs/how-it-works.md` says the same. The gate's rule matches too: missing information is never a reason to drop.

## Decision

We add one sentence to `src/rolecrawl/prompts/review.md`, after "A role that is No is not eligible.". No field name, setting, code or golden record changes.

Before:

```text
stated, not No. A role that is No is not eligible.
```

After:

```text
stated, not No. A role that is No is not eligible. A role that is Not stated is still eligible on location: never
exclude it for that alone, because it is kept and marked for them to check.
```

`RemoteNotStatedRule` in `tests/test_review.py` pins the sentence in the shipped prompt, and checks `settle_location` keeps such a role. `docs/how-it-works.md` says the prompt tells Claude this. `docs/customising.md` names the sentence for someone with their own copy.

It was checked against the [prompts](../checklists/prompts.md) and [documentation](../checklists/documentation.md) checklists.

### Checked against the rest of the prompt and the code

- **The "{{where}}" bullet.** The new sentence is an exception to it, stated beside `open_to_home`. "For that alone" keeps every other part of the bullet. A hybrid role still needs to be within `office_days_max`, and a hybrid or on-site role is still ineligible when `work_setup` leaves that out.
- **A hybrid or on-site role with no place stated.** Its `open_to_home` is Not stated, so it is kept and marked to check, as a remote one is. That matches the gate, which never drops for missing information.
- **The gate's doubt.** "Doubt about the location" and the employer's place are already "signs, not rules" that leave a silent advert Not stated. The new sentence then keeps it, and `settle_location` adds the question to check. The doubt still reaches the user.
- **`settle_location`.** It already marks Not stated to check. The prompt now says the same.

One clarity change was considered and left out. The eligibility bullet could read "It is {{where}}, or the advert does not say (open_to_home Not stated)". It would state the exception where the rule is. But it changes the prompt's wording after the measured commit, so it would need ten more runs. The sentence as measured already holds the meaning.

### What else was considered

- **Changing `settle_location` to put a Not stated role back to include.** The code cannot tell why Claude excluded. A role excluded for skills, the `never` list or its employment terms can also be Not stated. Turning every such exclude into an include would let through roles that fail for other reasons. The decision has to be right in the answer itself.
- **Changing the golden record to exclude.** The advert fits on skills, and the pipeline means to keep a silent advert. Recording exclude would hide a real bug: any user would lose such roles.
- **Changing `tests/evidence.md`.** Candidate D proposed deleting its security line. It was not needed once the cause was found, and it was never measured.

## Consequences

- A remote role whose advert does not say where it hires reaches the tracker with "Needs a look", when its skills fit. Before, Claude sometimes left it out. This is what `docs/how-it-works.md` already described.
- Roles that are No are still left out, by Claude and by `settle_location`.
- A user's own copy of `review.md` in `~/.config/rolecrawl/prompts/` lacks the sentence. `docs/customising.md` says where to add it.
- Drafting and the gate are unchanged.

### What the measurement shows

Ten consecutive golden runs passed on `9c32925`, every case each time.

- At the rate #111 showed for burnt, about one failure in two, ten passes in a row would happen about once in a thousand tries. So the fix removes that rate.
- Plentific and the other excludes held ten times.

What it does not show:

- That burnt never fails. Ten passes still allow a failure rate of about one in four, at 95% confidence.
- That the rule holds on another model or on the `api` backend.

The later commits on the branch add a test and docs, and leave the prompt as measured.
