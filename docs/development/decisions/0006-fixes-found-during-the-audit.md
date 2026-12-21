<!-- Diátaxis: explanation -->
# 0006. Fixes found while bringing the project up to its standards

## Status

Accepted, 2026-12-21

## Context

[Decision 0005](0005-bring-the-project-up-to-its-standards.md) fixed what the audit of 21 December 2026 found. Doing that work turned up more, which 0005 says it does not cover. Most are small fixes the ordinary workflow handles as Show changes. Three need a decision, because each touches a path the workflow treats as Ask.

**The workflow check reads an old copy of `main`.** "What the change owes" takes the base commit from the pull request's last push. A design note accepted on `main` after that push is not seen, and running the check again does not help. Pull request 37 failed this way until `main` was merged into its branch.

**The review prompt can be closed by the advert.** Research now wraps advert text in a block the advert cannot close ([OWASP LLM01](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM01_PromptInjection.md)). The review, in `review.py`, still builds its block the old way. The review and research prompts also ask for British English whatever the `locale` setting says, which fixes one person's choice in a shipped prompt.

**Messages in the code break two rules the docs now keep.** About 70 message strings use negative contractions, which the [documentation standard](../documentation.md) rules out, following GOV.UK. Several messages tell the user to type `./rolecrawl`, which is wrong for a copy installed with pipx; `cli.py` already knows the right name. Some of these strings are in `llm.py`.

## Decision

We will make "What the change owes" judge a pull request against the base branch as it is when the check runs: the workflow checks out the base branch by name, and the script reads accepted design notes from that commit. The script that judges still comes from the base branch.

We will build the review's advert block with the same function research uses, so advert text cannot close or reopen it, and tell Claude the block is data. We will fill the language the prompts ask for from the `locale` setting. Both changes get a golden run before they merge, and no expected verdict is edited to make one pass.

We will reword the messages a user reads so that none uses a negative contraction, keeping their plain tone, and name the program through the function `cli.py` uses, so a pipx install is told to type `rolecrawl`. Prompts are instructions to Claude, not messages to a user, and stay as they are. A test will keep the messages to both rules. The strings in `llm.py` get a golden run.

Reading the API key file outside systemd is left to the cross-platform work, which already plans it.

## Consequences

- A pull request that cites a note accepted a minute ago passes without a merge or a rebase.
- A hostile advert has one less way to steer the review. The review's wording changes slightly, so the golden cases are the evidence that verdicts hold.
- A user whose `locale` is not British English gets reviews and research in their own spelling.
- Messages read the same way as the docs, and the test stops new ones drifting.
- Every message changes on the held command-line branch too, so that branch will need these changes carried across when it is rebased.
