<!-- Diátaxis: explanation -->
# 0005. Bring the existing project up to its standards

## 🚦 Status

Accepted, 2026-12-21

## 🧩 Context

[Decision 0001](0001-a-tiered-workflow-for-every-change.md) gave every change a tier, checklists and checks. Those rules came after most of the code, so the project did not yet meet them. A rule that applies only to new work leaves the old gaps in place. Every later change then has to work around them.

Reading the whole project against its checklists and [Standards](../standards.md) finds such gaps. Most of the fixes are small and settle no design question. Many are Ask tier all the same, because they touch `llm.py`, a checklist or a check. Ask tier needs a design note, and one for each fix would say the same thing every time.

## 🎯 Decision

We will bring the whole project up to its rules before adding features.

This note is the design note for a fix that only makes the project meet a rule it already has:

- a stop that says what to do when a tool, a file, a folder or a setting is missing, not a crash report
- a clearer test name, or a test that compares a schema with its prompt
- personal details kept out of logs, alerts and the golden cases
- docs brought up to the [documentation standard](../documentation.md)

A fix that makes a design choice needs a note of its own.

We rejected:

- **New rules for new work only,** because the old gaps would stay.
- **One design note for each such fix,** because they would repeat each other.
- **Merging with a check switched off.** We turn a check on once the project passes it, as [Workflow](../workflow.md#keeping-the-standard) says.

## 📈 Consequences

- A failing check points at the change in front of it, not at an old gap.
- Some fixes change a message that a user sees, or stop a command that used to crash. Each gets its entry in the docs in the same pull request.
- A fix that touches `llm.py`, or the evidence behind the golden cases, needs a golden run.
- A gap found later is fixed under the ordinary workflow. This note does not stretch to cover it. [Decision 0015](0015-scheduled-audits.md) covers what an audit finds.
