<!-- Diátaxis: reference -->
# Checklist: documentation

Use this for every change a user or contributor can see. The reasons and sources for each item are in [Documentation](../documentation.md); the sources are also listed in [Sources](../sources.md).

<a id="what-the-change-owes"></a>

## 🧾 What the change owes

- [ ] **Everything new or changed that a user can meet has its reference entry.** That means each command, option, setting, status, role property and file location. Settings go in [Configuration](../../configuration.md), and the rest in [Reference](../../reference.md).
  Source: OpenSSF Best Practices `documentation_interface` ([criteria](https://raw.githubusercontent.com/coreinfrastructure/best-practices-badge/main/docs/criteria.md)); Diátaxis, reference "describes the machinery" ([Diátaxis](https://diataxis.fr/_sources/reference.rst.txt)).
- [ ] **Every new task a user can do has a how-to, with numbered steps.**
  Source: Diátaxis, how-to guides ([Diátaxis](https://diataxis.fr/_sources/how-to-guides.rst.txt)); GOV.UK, A to Z style guide, "Use numbered steps instead of bullet points to guide a user through a process".
- [ ] **The README and [Daily use](../../daily-use.md) are still true, and the README is under 1,000 words that a reader sees, without its code blocks.** A test counts them.
  Source: GitHub, about READMEs ([GitHub](https://docs.github.com/api/article/body?pathname=/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes)).
- [ ] **The docs change in the same pull request as the code.**
  Source: project rule, AGENTS.md's Always list.
- [ ] **A `feat` or `fix` summary is written for someone using the tool,** since it becomes the changelog line.
  Source: Keep a Changelog, "Changelogs are for humans, not machines" ([Keep a Changelog](https://raw.githubusercontent.com/olivierlacan/keep-a-changelog/main/source/en/1.1.0/index.html.haml)).

<a id="each-page"></a>

## 📄 Each page

- [ ] **Someone who has only the repository can follow it.** It says what is true now and why. It names no conversation, private plan, one-off event or one person's setup. A lesson from a failure is written as a general risk, and an example suits anyone who might use the tool.
  Source: project rule, [decision 0019](../decisions/0019-documentation-that-stands-on-its-own.md).
- [ ] **What is new is in the page and section where a reader would look for it,** after what they have to know first. It has no "New feature" section, and no note at the end.
  Source: Write the Docs, "Content should be ordered to cover prerequisite concepts first" ([Write the Docs](https://raw.githubusercontent.com/writethedocs/www/master/docs/guide/writing/docs-principles.rst)); project rule, [Where a change goes](../documentation.md#where-a-change-goes).
- [ ] **The author has read each changed page from top to bottom, and it reads as one piece.** Its introduction, lists, tables and examples take in what is new.
  Source: project rule, [Where a change goes](../documentation.md#where-a-change-goes).
- [ ] **It says how things are, not what changed.** "New", "now" and "currently" go out of date.
  Source: Google, "document the current version of a product or feature" ([Google](https://developers.google.com/style/timeless-documentation.md.txt)).
- [ ] **Each fact is stated once, on the page for its area, but for what a step needs.** Search for the subject: every other page that mentions it is still true, and links to it. A design note links to the rule and never holds it.
  Source: Write the Docs, "Eliminate content overlap between separate sources" ([Write the Docs](https://raw.githubusercontent.com/writethedocs/www/master/docs/guide/writing/docs-principles.rst)); project rule, [Workflow](../workflow.md#design-notes).
- [ ] **Someone can follow each task from the page it is on.** What it needs, where each file is and how to check it stand before the steps or in them. A step links away only when the reader has to go there.
  Source: Home Assistant, "Keep that context close to the instruction" ([Home Assistant](https://raw.githubusercontent.com/home-assistant/developers.home-assistant/master/docs/documenting/topic-based-authoring.md)); project rule, [Steps that stand on their own](../documentation.md#steps-that-stand-on-their-own).
- [ ] **A new page holds a subject that no present page can, or is of a different kind.**
  Source: project rule, [Where a change goes](../documentation.md#where-a-change-goes).
- [ ] **A new page in `docs/` starts with `<!-- Diátaxis: <kind> -->` and is one kind only:** tutorial, how-to, reference or explanation.
  Source: Diátaxis, "Crossing or blurring the boundaries described in the map is at the heart of a vast number of problems in documentation" ([Diátaxis](https://diataxis.fr/_sources/start-here.rst.txt)).
- [ ] **A new page for users has the frame of a guide, and is in [the contents](../../README.md).** Any other new page is linked from the page it belongs under. A test checks the guides.
  Source: project rule, [How the pages look](../documentation.md#how-the-pages-look); OpenSSF Best Practices `documentation_basics` ([criteria](https://raw.githubusercontent.com/coreinfrastructure/best-practices-badge/main/docs/criteria.md)).
- [ ] **Each number, and each claim about what rolecrawl does, was checked against the code or the settings.** The page it came from may be wrong. What is said of "the AI" is true of every AI, or the sentence says "some AIs".
  Source: project rule.
- [ ] **An install command names a package that exists.** Check the name at its source before you write it: the package index, or the system's own package list.
  Source: project rule.

<a id="words"></a>

## 📝 Words

- [ ] **Plain British English,** with a term explained the first time it's used.
  Source: GOV.UK, [use clear language](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/clear-language/) and the [A to Z style guide](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/style-guides/a-to-z-style-guide/) ("Use UK English spelling and grammar").
- [ ] **The active voice, "you" for the reader, and sentences of 25 words or fewer.** A test counts each table cell and list item as its own sentence.
  Source: GOV.UK, use clear language: "Try to split up sentences that are over 25 words long".
- [ ] **No negative contractions ("can't", "don't", "isn't"), and no "should've", "could've", "would've" or "they've".** Reword so it reads naturally ("never", "only", "cannot"); "it's" and "you'll" are fine. A test checks.
  Source: GOV.UK, [use clear language](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/clear-language/), "Be careful with contractions": "Use contractions like 'you'll', but avoid negative contractions like 'can't' or 'don't'"; A to Z style guide, "Contractions".
- [ ] **One emoji before each `##` heading, with an anchor above it, and none in other headings.** No existing anchor is removed. `AGENTS.md` and the design notes have no anchors.
  Source: project rule, [Documentation](../documentation.md#emojis-in-headings).
- [ ] **Someone with one question can find its answer without reading the rest.** The first sentence of the page, and of each part, gives it. A test counts the words of a guide.
  Source: project rule, [Pages that people can scan](../documentation.md#pages-that-people-can-scan).
- [ ] **Sentence case for headings; tables where the content is a table.**
  Source: GOV.UK, A to Z style guide, "Capitalisation"; project rule.
- [ ] **One name for each action and thing,** the same word the board, the command line, messages and the other pages use. An advert's address is its "link", as in "Advert link". A new action on both routes gets a row in `NAMES` in `names.py`, which writes [Names](../../commands.md#names) in the reference.
  Source: clig.dev, "Be consistent across subcommands. Use the same flag names for the same things" ([clig.dev](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md)); project rule, [Documentation](../documentation.md#names).
- [ ] **No em dashes.**
  Source: project rule, [Documentation](../documentation.md#style).
- [ ] **Commands, file names, paths, settings and values in code font; placeholders as `<name>`, explained where used.**
  Source: Google developer documentation style guide, [code in text](https://developers.google.com/style/code-in-text.md.txt) and [placeholders](https://developers.google.com/style/placeholders.md.txt).

<a id="accessibility"></a>

## 👀 Accessibility

- [ ] **Link text says where it goes.** Never "click here" or "more".
  Source: WCAG 2.2, 2.4.4 Link Purpose ([WCAG data](https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json)); GOV.UK, [add links](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/add-links/).
- [ ] **Every image has alt text, and the text around it says all that it shows.**
  Source: WCAG 2.2, 1.1.1 Non-text Content; project rule, [Pictures](../documentation.md#pictures).
- [ ] **Headings go in order with no level skipped, and say what their section is about.**
  Source: WCAG 2.2, 1.3.1 Info and Relationships and 2.4.6 Headings and Labels.
- [ ] **A folded part is long and rarely needed,** and holds no warning, step, cost or credit.
  Source: project rule, [Folded parts and callouts](../documentation.md#folded-parts-and-callouts).
- [ ] **No meaning is carried by colour or an emoji alone.**
  Source: WCAG 2.2, 1.4.1 "Use of Color".

<a id="agent-instructions"></a>

## 🤖 Agent instructions

- [ ] **`AGENTS.md` stays under 200 lines and holds only what every session needs;** detail for one area goes in its page under `docs/development/`. A test checks the length and that every command and file it names exists.
  Source: Claude Code, memory: "target under 200 lines per CLAUDE.md file. Longer files consume more context and reduce adherence" ([Claude Code](https://code.claude.com/docs/en/memory.md)); Codex reads at most 32 KiB of instructions by default ([Codex](https://learn.chatgpt.com/docs/agent-configuration/agents-md.md)).
- [ ] **Checklists, skills and subagent files state rules and steps, never a persona** ("You are a senior …").
  Source: OpenSSF, Security-Focused Guide for AI Code Assistant Instructions: "we are not currently recommending in the general case that the AI be told to respond from a particular viewpoint (e.g., a role or persona)" ([OpenSSF guide](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)).
- [ ] **A rule that must never be broken is a check (a test, a Ruff rule, a hook or CI), not only an instruction.**
  Source: Claude Code, best practices: "For a rule you don't want left to Claude's judgment, use a hook, a deny rule, or a managed setting" ([Claude Code](https://code.claude.com/docs/en/best-practices.md)).
