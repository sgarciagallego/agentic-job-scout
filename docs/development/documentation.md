<!-- Diátaxis: reference -->
# Documentation

Read this before writing or changing anything a user or contributor reads: the README, a page in `docs/`, `CONTRIBUTING.md`, a command's `--help`, an error message. It sets the standard every page is held to and says what each change owes the docs. The [documentation checklist](checklists/documentation.md) is the same rules as a list to tick; the sources are in [Sources](sources.md).

## Four kinds of page

Pages follow [Diátaxis](https://diataxis.fr/_sources/index.rst.txt), which sorts documentation by what the reader needs at that moment:

| Kind | The reader wants | Diátaxis says | Pages here |
|---|---|---|---|
| Tutorial | To learn by doing, guided | "a practical activity, in which the student learns by doing something meaningful" | `tutorial.md`, which uses sample adverts and the fictional user in `tests/config.toml` |
| How-to guide | To get one thing done | "directions that guide the reader through a problem or towards a result" | The README's quick start and daily use, `operations.md`, `customising.md`, `deployment.md`, `vault-sync.md`, `alerts.md`, `applications.md`, `development/workflow.md` |
| Reference | To look something up | "technical descriptions of the machinery and how to operate it" | `reference.md`, `configuration.md`, `application-rules.md`, `development/` pages other than the workflow |
| Explanation | To understand why | "a discursive treatment of a subject, that permits reflection" | `how-it-works.md`, design notes in `development/decisions/` |

- **Each page in `docs/` says which kind it is,** in a comment on its first line: `<!-- Diátaxis: reference -->`. Readers never see it. A test checks every page has one, naming one of `tutorial`, `how-to`, `reference` or `explanation`.
- **Keep the kinds apart.** "Crossing or blurring the boundaries described in the map is at the heart of a vast number of problems in documentation" ([Diátaxis](https://diataxis.fr/_sources/start-here.rst.txt)). A how-to links to the reference for every option rather than listing them, and to the explanation for why.
- **The README is the front door,** so it holds a little of each kind. It says what rolecrawl does and why, and holds the quick start, daily use and links to the rest.

## What every change owes

This is part of the definition of done for Show and Ask changes ([Workflow](workflow.md#definitions-of-done)):

- **Everything new or changed that a user can meet has its reference entry,** in the page for its kind. That means each command, option, setting, status, role property, file location and error message. Commands, statuses, role properties and files go in [Reference](../reference.md), settings in [Configuration](../configuration.md), and errors in [Running and fixing it](../operations.md#fixing-it) or their area's page.
- **Every new task a user can do has a how-to,** step by step, in the page for its area. A task that is part of every day goes in the README's daily use too.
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
| Sentences of 25 words or fewer. A table cell, list item or line counts on its own, and a code span, link or quotation counts as one word | GOV.UK, use clear language: "Try to split up sentences that are over 25 words long". The test holds every page to 25, so a long sentence is split rather than argued over |
| No negative contractions: "cannot", "is not" or "never" instead of "can't", "isn't" or "don't", and no "should've", "could've", "would've" or "they've". Reword so it still reads naturally ("the pipeline never applies for you"), rather than expanding every "don't" to a stiff "do not". Positive contractions such as "it's" and "you'll" are fine. A quotation keeps its source's words | GOV.UK, use clear language, "Be careful with contractions": "Use contractions like 'you'll', but avoid negative contractions like 'can't' or 'don't'", because "Many users find negative contractions hard to read, or misread them as the opposite of what they say". Also the A to Z style guide, "Contractions". The owner chose to follow it |
| Sentence case for headings | GOV.UK, A to Z style guide, "Capitalisation": "Always use sentence case, even in page titles" |
| Numbered steps for a task, bullets for the rest | GOV.UK, A to Z style guide, "Bullet points and steps" |
| Code font for commands, file names, paths, settings and values | Google, [code in text](https://developers.google.com/style/code-in-text.md.txt) |
| A placeholder as `<name>` in angle brackets, the same way everywhere, explained where it's used | Google, [placeholders](https://developers.google.com/style/placeholders.md.txt), which prefers `UPPER_CASE` but allows another form if it is "internally consistent". The docs have always used `<date>` and `<Company>` |
| No em dashes. Use a colon, a comma, brackets or a new sentence | Project rule, set by the owner. GOV.UK only rules them out in ranges ("use 'to' in date ranges and not hyphens, en rules or em dashes") |
| Short sections, and tables where the content is a table | Project rule, AGENTS.md |

These rules cover the README, every page in `docs/`, `CONTRIBUTING.md`, `SECURITY.md`, `AGENTS.md`, the skills, the subagents and GitHub's templates. An accepted design note in `development/decisions/` keeps the wording it was accepted with, so the contraction and sentence tests skip it. Text the program shows a person follows the contraction rule too. That means messages, `--help`, log lines, alerts, notes it writes in the vault and the templates you fill in. The 25-word limit is a guide for messages, not a test. A message's length depends on the paths, names and errors filled into it, which a test cannot count.

## Accessibility

After [WCAG 2.2](https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json):

- **Link text says where it goes:** 'see [Configuration](../configuration.md)', never 'click here'. WCAG 2.4.4 Link Purpose; GOV.UK, [add links](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/add-links/): "make it descriptive and avoid generic text like 'click here' or 'more'".
- **Every image has alt text** that says what the image shows. WCAG 1.1.1 Non-text Content.
- **Headings go in order,** one `#` per page, then `##`, then `###`, with no level skipped, and each heading says what its section is about. WCAG 1.3.1 Info and Relationships, 2.4.6 Headings and Labels.
- **No meaning is carried by colour or an emoji alone.** WCAG 1.4.1 "Use of Color". An emoji in a heading is decoration; the words must make sense without it.

## The README and contributor pages

- **The README** says what the project does, why it's useful, how to get started, where to get help and who maintains it ([GitHub, about READMEs](https://docs.github.com/api/article/body?pathname=/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes)). With the pages it links to, it covers how to install, start and use rolecrawl. It also says how to use it securely (OpenSSF Best Practices `documentation_basics`, [criteria](https://raw.githubusercontent.com/coreinfrastructure/best-practices-badge/main/docs/criteria.md)).
- **Contributor pages** are GitHub's community health files ([GitHub](https://docs.github.com/api/article/body?pathname=/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file)): `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, the issue forms and the pull request template. The contributing guide follows the Good Docs Project's [contributing guide template](https://gitlab.com/tgdp/templates/-/raw/main/contributing-guide/guide_contributing-guide.md) where its sections apply. Those are welcome, ground rules, before you start, environment setup and contribution workflow.
- **A how-to** follows the Good Docs Project's [how-to template](https://gitlab.com/tgdp/templates/-/raw/main/how-to/guide_how-to.md): what it does, what you need before you begin, numbered steps, and where to read more.
- **OpenSSF Best Practices** asks that the contribution process and "the requirements for acceptable contributions" are written down (`contribution`, `contribution_requirements`), and that the test policy is (`test_policy`, `tests_documented_added`). [Workflow](workflow.md) and `CONTRIBUTING.md` are where they are.

## Command help

Each command's `--help` follows clig.dev's [help](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md) and documentation sections. It gives a one-line description, then examples first among the details. It shows the same commands and options as [Reference](../reference.md#commands), which is the web version. A test checks every command and option in `--help` appears in Reference, and every one Reference names exists.

## Checks

| Rule | Checked by |
|---|---|
| Every link reaches a file and a heading that exist | `tests/test_documentation.py`, `Links` |
| Every outside link still answers, and has not moved for good | The monthly links audit ([Scheduled audits](releases-and-ci.md#scheduled-audits)) |
| A quotation of 12 characters or more in the development pages and checklists is in the words of the next outside link on its line | The monthly links audit |
| British spelling, no em dashes, no negative contractions, and no sentence over 25 words, outside code and quotations | `tests/test_documentation.py`, `Writing` |
| No negative contractions in the package's messages and templates, and no message that types out `./rolecrawl` | `tests/test_documentation.py`, `Messages` |
| Each page in `docs/` declares its Diátaxis kind | `tests/test_documentation.py`, `Kinds` |
| Every command and option matches Reference | `tests/test_documentation.py`, `CommandsInReference` |
| Every setting matches Configuration | `tests/test_documentation.py`, `SettingsInConfiguration` |
| Every status and role property is in Reference | `tests/test_documentation.py`, `BoardInReference` |
| `AGENTS.md` is under 200 lines and 32 KiB, and every command and file it names exists | `tests/test_documentation.py`, `AgentInstructions` |
| Every example command in a `sh` block names a command and long options that exist | `tests/test_documentation.py`, `ExampleCommands` |
| Every `module.name` in code font in the threat model, Standards, `SECURITY.md` and the checklists exists in that module | `tests/test_documentation.py`, `NamesInTheRules` |
| Reference's section "Linux, macOS and Windows" is written from `systems.DIFFERENCES`, and each row says what the code does on each system. A change that makes a system behave differently adds its row, with a check in `CHECKS` | `tests/test_systems.py`, `DifferencesBetweenSystems`, and `tests/test_documentation.py` |
| A `feat` changes `docs/` or the README; a new command, setting or status appears in the docs in the same pull request | `scripts/check_change.py`, in CI |
| Clarity, order, and whether a newcomer can follow the tutorial and the quick start | A person: the owner, in the quarterly review that `scripts/audit.py` opens as an issue ([Scheduled audits](releases-and-ci.md#scheduled-audits)) |

The spelling test knows a list of common American spellings, not every word. A prose linter would check more; it is a new development tool, so it is proposed to the owner rather than added.
