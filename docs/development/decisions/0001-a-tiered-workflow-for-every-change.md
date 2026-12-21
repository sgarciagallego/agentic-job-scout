<!-- Diátaxis: explanation -->
# 0001. A tiered workflow for every change

## Status

Accepted, 2026-12-21

## Context

rolecrawl is open source and almost all of it is written by AI agents. AGENTS.md and the pages under `docs/development/` hold its rules, but most were enforced by "Review", which in practice meant whichever agent made the change. An instruction is followed most of the time, not every time: Claude Code's own guidance says a rule that must not be broken belongs in a hook or a check ([best practices](https://code.claude.com/docs/en/best-practices.md)). The project has one maintainer, so no change gets a second person's review before it merges.

Established practice offers three pieces. [Ship / Show / Ask](https://martinfowler.com/articles/ship-show-ask.html) scales the review a change gets to its risk. The [Scrum Guide](https://scrumguides.org/scrum-guide.html) makes "done" a written list rather than a feeling. [Nygard's decision records](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions) keep the reason for a significant decision beside the code. OpenSSF's guide for AI code assistant instructions advises against telling an agent to act as a persona ([OpenSSF](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)).

## Decision

We will sort every change into Ship, Show or Ask by the paths it touches and its commit type, as `scripts/check_change.py` does and [Workflow](../workflow.md) describes, with a definition of done for each tier. CI runs the script on every pull request.

We will keep one checklist per risk area in `docs/development/checklists/`, each item a rule with its source, and point thin Agent Skills at them. Two Claude Code subagents, a read-only reviewer and a sandboxed verifier, give a second reading in a separate context. Neither has a persona.

We will replace "Review" as the enforcer wherever a check can do the job: tests that compare the code's own tables with the docs, a spelling and dash check, a length check on AGENTS.md, a hook that refuses hand edits to generated files, and Ruff limits on complexity.

## Consequences

- A contributor or agent can tell from AGENTS.md and one command what a change owes, and CI says so too.
- Show and Ask changes need an issue first, and Ask changes a design note the owner accepts before any code. That is slower for small features that happen to touch two modules.
- Changes to the checks themselves (`scripts/`, everything in `.github/`, the hooks, the tests that check the checks, and the tool settings and coverage floor in `pyproject.toml`) are Ask tier, and CI judges each pull request with the base branch's copy of the script, so they can't be loosened quietly.
- The checks find gaps the docs have today. Each is listed as an issue and fixed before the next workstream starts; a check that fails on the current project stays off until it passes.
- The reviewer is still an agent. The owner reads every Ask change.
