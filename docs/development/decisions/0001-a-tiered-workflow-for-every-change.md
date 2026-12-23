<!-- Diátaxis: explanation -->
# 0001. A tiered workflow for every change

## 🚦 Status

Accepted, 2026-12-21

## 🧩 Context

AI agents write almost all of rolecrawl, and one person maintains it. So no change gets a second person's review. An agent follows a written instruction most of the time, not every time. Claude Code's own guidance says that a rule that must hold belongs in a hook or a check ([best practices](https://code.claude.com/docs/en/best-practices.md)).

Established practice offers three pieces. [Ship / Show / Ask](https://martinfowler.com/articles/ship-show-ask.html) scales the review of a change to its risk. The [Scrum Guide](https://scrumguides.org/scrum-guide.html) makes "done" a written list. [Nygard's decision records](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions) keep the reason for a decision beside the code.

## 🎯 Decision

We will sort every change into Ship, Show or Ask by the paths it touches and its commit type. Each tier has a definition of done. `scripts/check_change.py` works the tier out, and CI runs it on every pull request. [Workflow](../workflow.md) holds the tiers and what each one owes.

We will keep one checklist for each risk area in `docs/development/checklists/`. Each item is a rule with its source, and thin Agent Skills point at the checklists. Two Claude Code subagents give a second reading in a separate context: a read-only reviewer and a sandboxed verifier.

We rejected two things:

- **"Review" as what enforces a rule, wherever a check can do it.** In practice the reviewer was the agent that made the change. Tests, a hook and Ruff's limits do that work now.
- **A persona for the reviewing agents.** OpenSSF's guide for AI code assistant instructions advises against it ([OpenSSF](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)).

## 📈 Consequences

- A contributor or an agent can tell what a change owes from AGENTS.md and one command. CI says the same.
- A Show or an Ask change needs an issue first. An Ask change also needs a design note that the maintainer accepts before any code. That is slower for a small feature that happens to touch two modules.
- Changes to the checks themselves are Ask tier, and the base branch's copy of the script judges them. So nobody can loosen a check quietly.
- A check that fails on the project as it is stays off until the project passes it.
- The reviewer is still an agent, so the maintainer reads every Ask change.
