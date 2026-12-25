<!-- Diátaxis: explanation -->
# 0068. A new draft is asked again for a tool's years

## 🚦 Status

Accepted, 2026-12-25. It changes part of [0036](0036-drafts-keep-to-the-limits-in-the-evidence.md), where years beside a skill were only a warning.

## 🧩 Context

An AI often opens a CV or a letter with the years of a whole career joined to a list of tools. An example is "six years' experience in React and Vue", for someone who has used React for four. Both drafting prompts say not to, and drafts still do it.

Under decision 0036 that was a warning in the Log. The card was in Ready to apply all the same, so the sentence could go out with the CV.

Such a warning can be wrong, because code reads the evidence and people write their years in many ways. So it cannot fail a draft.

## 🎯 Decision

**We will ask the AI once more, before anything is saved.** The check of years reads each letter and CV as the AI gives it. When a sentence would get the warning, the AI is given its own answer back and told to change only that sentence.

**The second answer is kept only when it is better.** It has to make a page, be whole and have fewer such sentences. Otherwise the first is kept, and the Log has its warning as before. The AI is told to leave a count that the evidence does give, so a true one stays.

We rejected:

- **Correcting the sentence in code.** It was built and reviewed three times. It needs to know the career's total, and whether each tool was used at work. Evidence files say both in too many ways. Each rule that made one sentence true made another false, as with a tool learnt on a course.
- **Sending a saved page back for its years.** It has passed the checks by then. A stop, a full disk or a failed check in that try could lose a finished draft.
- **A change to the prompts.** They hold the rule already. A new wording needs a test with each AI.

This was checked against the [CVs and cover letters](../checklists/applications.md), [code](../checklists/code.md), [prompts](../checklists/prompts.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Fewer CVs and letters give a tool the years of a career. The rest still have the warning.
- A draft with such a sentence takes one more call for that document each time it is written. So a draft makes at most 20 calls, and it was 14. Near `max_calls_per_day` or a plan's limit, that call can be the one that puts the rest of the draft off.
- The check reads English only, so a draft in another language is never asked for again.
- Nothing is breaking. There is no new setting, prompt or schema.
