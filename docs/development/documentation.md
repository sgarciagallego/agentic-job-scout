<!-- Diátaxis: reference -->
# Documentation

Read this before writing or changing anything a user or contributor reads: the README, a page in `docs/`, `CONTRIBUTING.md`, a command's `--help`, an error message. It sets the standard every page is held to and says what each change owes the docs. The [documentation checklist](checklists/documentation.md) is the same rules as a list to tick; the sources are in [Sources](sources.md).

## Four kinds of page

Pages follow [Diátaxis](https://diataxis.fr/_sources/index.rst.txt), which sorts documentation by what the reader needs at that moment:

| Kind | The reader wants | Diátaxis says | Pages here |
|---|---|---|---|
| Tutorial | To learn by doing, guided | "a practical activity, in which the student learns by doing something meaningful" | The README's quick start |
| How-to guide | To get one thing done | "directions that guide the reader through a problem or towards a result" | `operations.md`, `customising.md`, `deployment.md`, `vault-sync.md`, `alerts.md`, `applications.md`, `development/workflow.md` |
| Reference | To look something up | "technical descriptions of the machinery and how to operate it" | `reference.md`, `configuration.md`, `development/` pages other than the workflow |
| Explanation | To understand why | "a discursive treatment of a subject, that permits reflection" | `how-it-works.md`, design notes in `development/decisions/` |

- **Each page in `docs/` says which kind it is,** in a comment on its first line: `<!-- Diátaxis: reference -->`. Readers don't see it; a test checks every page has one, naming one of `tutorial`, `how-to`, `reference` or `explanation`.
- **Keep the kinds apart.** "Crossing or blurring the boundaries described in the map is at the heart of a vast number of problems in documentation" ([Diátaxis](https://diataxis.fr/_sources/start-here.rst.txt)). A how-to links to the reference for every option rather than listing them, and to the explanation for why.
- **The README is the front door,** so it holds a little of each: what rolecrawl does and why, the quick start, daily use, and links to the rest.

## What every change owes

This is part of the definition of done for Show and Ask changes ([Workflow](workflow.md#definitions-of-done)):

- **Every new or changed command, option, setting, status, role property, file location and error message a user can meet has its reference entry,** in the page for its kind: commands, statuses, role properties and files in [Reference](../reference.md), settings in [Configuration](../configuration.md), error messages in [Running and fixing it](../operations.md#fixing-it) or the page for their area.
- **Every new task a user can do has a how-to,** step by step, in the page for its area, and in the README's daily use if it is part of every day.
- **The README's overview and daily use are still true.**
- **The pull request names the pages it changed, and the kind of any new page.**

Tests built from the code's own tables fail when they disagree with the docs (see [Checks](#checks)).

## Style

Write after the GOV.UK content design guidance and style guide, which set plain British English. Use the Google developer documentation style guide for technical conventions: code, commands and placeholders. Where they disagree, as on spelling, GOV.UK wins.

| Rule | Source |
|---|---|
| Plain English: short, common words, and a term explained the first time it's used | GOV.UK, [use clear language](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/clear-language/): "Plain English is mandatory for all of GOV.UK" |
| British spelling: `organise`, `colour`, `licence` (the noun) | GOV.UK, [A to Z style guide](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/style-guides/a-to-z-style-guide/): "Use UK English spelling and grammar" |
| The active voice, and "you" for the reader | GOV.UK, A to Z style guide, "Active voice" and "Addressing the user" |
| Sentences of 25 words or fewer where you can | GOV.UK, use clear language: "Try to split up sentences that are over 25 words long" |
| Sentence case for headings | GOV.UK, A to Z style guide, "Capitalisation": "Always use sentence case, even in page titles" |
| Numbered steps for a task, bullets for the rest | GOV.UK, A to Z style guide, "Bullet points and steps" |
| Code font for commands, file names, paths, settings and values | Google, [code in text](https://developers.google.com/style/code-in-text.md.txt) |
| A placeholder as `<name>` in angle brackets, the same way everywhere, explained where it's used | Google, [placeholders](https://developers.google.com/style/placeholders.md.txt), which prefers `UPPER_CASE` but allows another form if it is "internally consistent". The docs have always used `<date>` and `<Company>` |
| No em dashes. Use a colon, a comma, brackets or a new sentence | Project rule, set by the owner. GOV.UK only rules them out in ranges ("use 'to' in date ranges and not hyphens, en rules or em dashes") |
| Short sections, and tables where the content is a table | Project rule, AGENTS.md |

GOV.UK also advises against negative contractions such as "can't" and "don't", which the docs use throughout. Whether to follow it is with the owner; until they decide, keep the docs consistent with what is there.

## Accessibility

After [WCAG 2.2](https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json):

- **Link text says where it goes:** "see [Configuration](../configuration.md)", never "click here". WCAG 2.4.4 Link Purpose; GOV.UK, [add links](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/add-links/): "make it descriptive and avoid generic text like 'click here' or 'more'".
- **Every image has alt text** that says what the image shows. WCAG 1.1.1 Non-text Content.
- **Headings go in order,** one `#` per page, then `##`, then `###`, with no level skipped, and each heading says what its section is about. WCAG 1.3.1 Info and Relationships, 2.4.6 Headings and Labels.
- **No meaning is carried by colour or an emoji alone.** WCAG 1.4.1 "Use of Color". An emoji in a heading is decoration; the words must make sense without it.

## The README and contributor pages

- **The README** says what the project does, why it's useful, how to get started, where to get help and who maintains it ([GitHub, about READMEs](https://docs.github.com/api/article/body?pathname=/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes)). With the pages it links to, it covers how to install, start and use rolecrawl, and how to use it securely (OpenSSF Best Practices `documentation_basics`, [criteria](https://raw.githubusercontent.com/coreinfrastructure/best-practices-badge/main/docs/criteria.md)).
- **Contributor pages** are GitHub's community health files ([GitHub](https://docs.github.com/api/article/body?pathname=/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file)): `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, the issue forms and the pull request template. `CONTRIBUTING.md` follows the sections of the Good Docs Project's [contributing guide template](https://gitlab.com/tgdp/templates/-/raw/main/contributing-guide/guide_contributing-guide.md) where they apply: welcome, ground rules, before you start, environment setup, contribution workflow.
- **A how-to** follows the Good Docs Project's [how-to template](https://gitlab.com/tgdp/templates/-/raw/main/how-to/guide_how-to.md): what it does, what you need before you begin, numbered steps, and where to read more.
- **OpenSSF Best Practices** asks that the contribution process and "the requirements for acceptable contributions" are written down (`contribution`, `contribution_requirements`), and that the test policy is (`test_policy`, `tests_documented_added`). [Workflow](workflow.md) and `CONTRIBUTING.md` are where they are.

## Command help

Each command's `--help` follows clig.dev's [help](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md) and documentation sections: a one-line description, examples first among the details, and the same commands and options as [Reference](../reference.md#commands), which is the web version. A test checks every command and option in `--help` appears in Reference, and every one Reference names exists.

## Checks

| Rule | Checked by |
|---|---|
| Every link reaches a file and a heading that exist | `tests/test_documentation.py`, `Links` |
| British spelling, and no em dashes outside code | `tests/test_documentation.py`, `Writing` |
| Each page in `docs/` declares its Diátaxis kind | `tests/test_documentation.py`, `Kinds` |
| Every command and option matches Reference | `tests/test_documentation.py`, `CommandsInReference` |
| Every setting matches Configuration | `tests/test_documentation.py`, `SettingsInConfiguration` |
| Every status and role property is in Reference | `tests/test_documentation.py`, `BoardInReference` |
| `AGENTS.md` is under 200 lines, and every command and file it names exists | `tests/test_documentation.py`, `AgentInstructions` |
| A `feat` changes `docs/` or the README; a new command, setting or status appears in the docs in the same pull request | `scripts/check_change.py`, in CI |
| Clarity, order, and whether a newcomer can follow the quick start | A person: the owner, in the quarterly audit |

The spelling test knows a list of common American spellings, not every word. A prose linter would check more; it is a new development tool, so it is proposed to the owner rather than added.
