<!-- Diátaxis: explanation -->
# 0006. Fixes found while bringing the project up to its standards

## 🚦 Status

Accepted, 2026-12-21

## 🧩 Context

Four faults need a decision, because each one touches a path that the workflow treats as Ask.

- **The workflow check judged a pull request against an old copy of its base branch.** It took the base commit from the last push. So it never saw a design note accepted after that push, and running the check again did not help.
- **An advert could close its own block in the review prompt.** Text after that point would read as instructions ([OWASP LLM01](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM01_PromptInjection.md)). The research prompts already used a block that an advert cannot close.
- **The prompts asked for British English,** whatever the `locale` setting said.
- **Messages broke the wording rules that the docs keep.** Some used negative contractions. Some told a user who installed with pipx to type `./rolecrawl`.

## 🎯 Decision

We will make four changes:

- **"What the change owes" judges against the base branch as it is when the check runs.** The script that judges still comes from the base branch.
- **One function builds every block of advert text,** so an advert can neither close nor reopen it. The prompt tells Claude that the block is data.
- **The language a prompt asks for comes from `locale`.** A shipped prompt must hold nobody's personal choice.
- **Messages follow the [documentation standard](../documentation.md),** and name the program as the user started it. A test checks both.

We rejected:

- **The same wording rules for prompts.** A prompt is an instruction to Claude, not a message to a user.
- **Editing an expected verdict so that a golden run passes.** The golden cases are the evidence that verdicts hold.

## 📈 Consequences

- A pull request that cites a newly accepted note passes when the check runs again, with no merge or rebase.
- A hostile advert has one way less to steer the review.
- A user whose `locale` is not British English gets reviews and research in their own spelling.
- A change to the review prompt or to `llm.py` needs a golden run before it merges.
- The test stops new messages from drifting away from the docs.
