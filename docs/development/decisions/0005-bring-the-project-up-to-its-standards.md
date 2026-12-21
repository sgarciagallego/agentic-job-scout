<!-- Diátaxis: explanation -->
# 0005. Bring the existing project up to its standards

## Status

Accepted, 2026-12-21

## Context

[Decision 0001](0001-a-tiered-workflow-for-every-change.md) gave every change a tier, a checklist for each risk area and checks that enforce them. Those rules were written after most of rolecrawl, so the project they govern did not yet meet them. A new rule that only applies to new work leaves the old gaps in place, and every later change then has to work around them.

An audit on 21 December 2026 read the whole project against each checklist, each row of [Standards](../standards.md) and the [documentation standard](../documentation.md). It found 49 deviations. Among them: commands that ended in a crash report when a tool, a folder or a setting was missing; a status the user changed being written back by a slow step; lines of a cover letter reaching logs and alerts; the golden review cases reading the maintainer's own settings; error messages, files and environment variables with no entry in the docs; and tests named after a topic.

Most of the fixes are small and settle no design question. Under the workflow many of them are Ask tier all the same, because they touch `llm.py`, AGENTS.md, a checklist, the checks or the tests that check the checks. Ask tier needs a design note, and one note for each would say the same thing each time.

## Decision

We will fix every deviation the audit found before any new feature starts, in a short series of pull requests, each with its own issue and acceptance criteria. This note is the design note for those pull requests where the fix only makes the project meet a rule it already has:

- stops that say what to do when a tool, file, folder or setting is missing, in place of a crash report
- test names, and tests that compare each schema Claude answers in with its prompt
- personal details kept out of logs, alerts and the golden cases, and the golden cases' evidence made fictional
- the docs brought up to the documentation standard

A fix that makes a design choice gets a note of its own, and this one does not cover it: how notes in the vault are written (0002), how the command line follows clig.dev (0003), and how the builds' dependencies are pinned (0004).

We will turn each new check on only once the project passes it, as [Workflow](../workflow.md#keeping-the-standard) says, so nothing merges with a check switched off.

## Consequences

- New work starts from a project that meets its own rules, so a failing check points at the change in front of it and not at an old gap.
- The next releases carry many small `fix` entries with no new feature.
- Several fixes change a message a user sees, or stop a command that used to crash. Each one gets its entry in the docs in the same pull request.
- The audit was done by agents reading the code. It will have missed things. A deviation found later is fixed under the ordinary workflow, and this note is not stretched to cover it.
- Two changes need a golden run, because they touch `llm.py` and the evidence the golden cases are judged against.
