<!-- Diátaxis: reference -->
# Checklist: contributing and checks

Use this for a change to what a contributor or an agent has to follow. That covers `AGENTS.md`, `CONTRIBUTING.md`, the workflow, the checklists and the map of areas. It also covers `scripts/`, the skills, subagents and hooks, the forms and the editor's settings. The sources are listed in [Sources](../sources.md#working-practice).

<a id="the-pull-request"></a>

## 📦 The pull request

- [ ] **It is one change that stands on its own,** and its body says what changes and why to someone who finds it years later.
  Source: Google, small changes: "the right size for a CL is **one self-contained change**" ([Google](https://raw.githubusercontent.com/google/eng-practices/master/review/developer/small-cls.md)); "A CL description is a public record of change" ([Google](https://raw.githubusercontent.com/google/eng-practices/master/review/developer/cl-descriptions.md)).

<a id="what-it-asks-of-people"></a>

## 🤝 What it asks of people

- [ ] **Someone with a fresh clone can do every step,** with only the tools [CONTRIBUTING.md](../../../CONTRIBUTING.md#before-you-start) lists. What CI checks, they can run themselves first.
  Source: Open Source Guides: "ensure that your tests can easily be run locally by contributors" ([GitHub](https://raw.githubusercontent.com/github/opensource.guide/main/_articles/best-practices.md)).
- [ ] **A check's message names the file and says what to do,** so nobody has to read the script.
  Source: Nielsen, 9: "precisely indicate the problem, and constructively suggest a solution" ([Nielsen Norman Group](https://www.nngroup.com/articles/ten-usability-heuristics/)).
- [ ] **A rule is written once, on the page for its area, and other places link to it.** It has a source, or says that it is the project's own.
  Source: project rule, [Workflow](../workflow.md#design-notes); Open Source Guides: "Having everything written down, however, helps depersonalize situations when you do need to enforce your rules" ([GitHub](https://raw.githubusercontent.com/github/opensource.guide/main/_articles/best-practices.md)).
- [ ] **It asks for no more than the risk needs.** A small fix still owes four checklists or fewer. Merge two that are always read together.
  Source: project rule, [decision 0030](../decisions/0030-a-standard-for-every-file.md).

<a id="a-rule-or-a-check"></a>

## 📏 A rule or a check

- [ ] **A new kind of file, tool or technology has its recognised standard in the map first** ([When no standard fits](../workflow.md#when-no-standard-fits)).
  Source: project rule, [decision 0030](../decisions/0030-a-standard-for-every-file.md).
- [ ] **A new check follows [Keeping the standard](../workflow.md#keeping-the-standard).** The project passes it first, and it gives no false findings. A test shows it failing on a bad sample.
  Source: that section.
- [ ] **A skill or subagent has only portable fields, and a skill points at its checklist** without repeating a rule. A test checks the fields.
  Source: the [Agent Skills specification](https://agentskills.io/specification.md); project rule, [Checklists](../workflow.md#checklists).
