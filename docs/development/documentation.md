<!-- Diátaxis: reference -->
# Documentation

Read this before writing or changing anything a user or contributor reads: the README, a page in `docs/`, `CONTRIBUTING.md`, a command's `--help`, an error message. It sets the standard every page is held to and says what each change owes the docs. The [documentation checklist](checklists/documentation.md) is the same rules as a list to tick; the sources are in [Sources](sources.md).

<a id="four-kinds-of-page"></a>

## 🧭 Four kinds of page

Pages follow [Diátaxis](https://diataxis.fr/_sources/index.rst.txt), which sorts documentation by what the reader needs at that moment:

| Kind | The reader wants | Diátaxis says | Pages here |
|---|---|---|---|
| Tutorial | To learn by doing, guided | "a practical activity, in which the student learns by doing something meaningful" | `tutorial.md`, which goes through the demo, with its made-up person and adverts |
| How-to guide | To get one thing done | "directions that guide the reader through a problem or towards a result" | The README's quick start, `install.md`, `evidence-and-master-cv.md`, `choosing-an-ai.md`, `daily-use.md`, `applications.md`, `add-an-advert.md`, `undo.md`, `look-back.md`, `your-cv.md`, `your-own-css.md`, `what-it-looks-for.md`, `operations.md`, `upgrading.md`, `customising.md`, `deployment.md`, `server-extras.md`, `vault-sync.md`, `livesync.md`, `livesync-move.md`, `development/workflow.md` |
| Reference | To look something up | "technical descriptions of the machinery and how to operate it" | `README.md` in `docs/`, `your-files.md`, `known-limits.md`, `troubleshooting.md`, `alerts.md`, `reference.md`, `commands.md`, `board-reference.md`, `files.md`, `ais.md`, `configuration.md`, `application-rules.md`, `checks.md`, `privacy.md`, `data-sources.md`, `development/` pages other than the workflow |
| Explanation | To understand why | "a discursive treatment of a subject, that permits reflection" | `how-it-works.md`, design notes in `development/decisions/` |

- **Each page in `docs/` says which kind it is,** in a comment on its first line: `<!-- Diátaxis: reference -->`. Readers never see it. A test checks every page has one, naming one of `tutorial`, `how-to`, `reference` or `explanation`.
- **Keep the kinds apart.** "Crossing or blurring the boundaries described in the map is at the heart of a vast number of problems in documentation" ([Diátaxis](https://diataxis.fr/_sources/start-here.rst.txt)). A how-to links to the reference for every option rather than listing them, and to the explanation for why.
- **The README is the front door,** so it holds a little of each kind. It says what rolecrawl does, whom it suits, what it costs and what leaves the computer. Then come the quick start and links to the rest. It stays under 1,000 words that a reader sees, without its code blocks. A test counts them. [How the pages look](#how-the-pages-look) gives its order.

<a id="what-every-change-owes"></a>

## 🧾 What every change owes

This is part of the definition of done for Show and Ask changes ([Workflow](workflow.md#definitions-of-done)):

- **Everything new or changed that a user can meet has its reference entry,** in the page for its kind. That means each command, option, setting, status, role property and file location. Settings go in [Configuration](../configuration.md), and the rest in [Reference](../reference.md).
- **An error message says by itself what to do.** It gets an entry in [Fixing problems](../troubleshooting.md) only when a person needs more than it can hold, such as steps to find the cause. A page that repeats a message hides the entries that help.
- **A message or `--help` that sends the reader to a page uses `files.page()` or the page's web address.** An installed copy has no `docs/`. A test checks.
- **Every new task a user can do has a how-to,** step by step, in the page for its area. A task that is part of every day goes in [Daily use](../daily-use.md) too.
- **The README and [Daily use](../daily-use.md) are still true.**
- **The pull request names the pages it changed, and the kind of any new page.**

[Where a change goes](#where-a-change-goes) says how to fit it into those pages. Tests built from the code's own tables fail when they disagree with the docs (see [Checks](#checks)).

<a id="where-a-change-goes"></a>

## 📍 Where a change goes

A new feature becomes part of the pages that exist, so that a reader meets it where they look for it. This holds for the pages for users and for developers alike.

1. **Find the page and section where a reader would look for it.** Add a page only for a subject that no present page can hold, or for a different [kind](#four-kinds-of-page).
2. **Put it where the page's order needs it,** after what a reader has to know first. Write the Docs: "Content should be ordered to cover prerequisite concepts first" ([documentation principles](https://raw.githubusercontent.com/writethedocs/www/master/docs/guide/writing/docs-principles.rst)).
3. **Rework the text around it, so the page still reads as one piece.** Change an introduction, list, table or example that is no longer complete. Never add a "New feature" section, or a note at the end.
4. **Say what is true, not what changed.** Google: "Words like *now*, *new*, and *currently* can render such documentation inaccurate, outdated, or unmeaningful" ([timeless documentation](https://developers.google.com/style/timeless-documentation.md.txt)). The changelog and the design notes hold the history.
5. **State each fact once, but for what a step needs.** Other pages that mention the subject link to it, and are corrected where they are no longer true. Write the Docs: "Eliminate content overlap between separate sources" ([documentation principles](https://raw.githubusercontent.com/writethedocs/www/master/docs/guide/writing/docs-principles.rst)). [Steps that stand on their own](#steps-that-stand-on-their-own) says what may be repeated.
6. **Read each changed page from top to bottom,** as someone new to it. Mend what repeats, what comes too early and what no longer follows.

Steps 1, 3 and 6 are project rules. No test can judge them, so the reviewer reads the changed pages whole.

<a id="style"></a>

## 📝 Style

Write after the GOV.UK content design guidance and style guide, which set plain British English. Use the Google developer documentation style guide for technical conventions: code, commands and placeholders. Where they disagree, as on spelling, GOV.UK wins.

| Rule | Source |
|---|---|
| Plain English: short, common words, and a term explained the first time it's used | GOV.UK, [use clear language](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/clear-language/): "Plain English is mandatory for all of GOV.UK" |
| British spelling: `organise`, `colour`, `licence` (the noun) | GOV.UK, [A to Z style guide](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/style-guides/a-to-z-style-guide/): "Use UK English spelling and grammar" |
| The active voice, and "you" for the reader | GOV.UK, A to Z style guide, "Active voice" and "Addressing the user" |
| Sentences of 25 words or fewer. A table cell, list item or line counts on its own, and a code span, link or quotation counts as one word | GOV.UK, use clear language: "Try to split up sentences that are over 25 words long". The test holds every page to 25, so a long sentence is split rather than argued over |
| No negative contractions: "cannot", "is not" or "never" instead of "can't", "isn't" or "don't", and no "should've", "could've", "would've" or "they've". Reword so it still reads naturally ("the pipeline never applies for you"), rather than expanding every "don't" to a stiff "do not". Positive contractions such as "it's" and "you'll" are fine. A quotation keeps its source's words | GOV.UK, use clear language, "Be careful with contractions": "Use contractions like 'you'll', but avoid negative contractions like 'can't' or 'don't'", because "Many users find negative contractions hard to read, or misread them as the opposite of what they say". Also the A to Z style guide, "Contractions" |
| Sentence case for headings | GOV.UK, A to Z style guide, "Capitalisation": "Always use sentence case, even in page titles" |
| Numbered steps for a task, bullets for the rest | GOV.UK, A to Z style guide, "Bullet points and steps" |
| Code font for commands, file names, paths, settings and values | Google, [code in text](https://developers.google.com/style/code-in-text.md.txt) |
| A command that a reader types goes in a block marked `sh`. The test of example commands reads only those | Project rule |
| A placeholder as `<name>` in angle brackets, the same way everywhere, explained where it's used | Google, [placeholders](https://developers.google.com/style/placeholders.md.txt), which prefers `UPPER_CASE` but allows another form if it is "internally consistent". The docs use `<date>` and `<Company>` |
| No em dashes. Use a colon, a comma, brackets or a new sentence | Project rule. GOV.UK only rules them out in ranges ("use 'to' in date ranges and not hyphens, en rules or em dashes") |
| A table where the content is a table | Project rule |

These rules cover the README, every page in `docs/`, `CONTRIBUTING.md`, `SECURITY.md`, `AGENTS.md`, the skills, the subagents and GitHub's templates. A design note in `development/decisions/` follows them too, and an accepted one may be shortened ([Design notes](workflow.md#design-notes)). The contraction and sentence tests leave the design notes out, so check those by hand. Text the program shows a person follows the contraction rule too. That means messages, `--help`, log lines, alerts, notes it writes in the vault and the templates you fill in. The prompts are instructions to the AI, so these rules leave them alone. The 25-word limit is a guide for messages, not a test. A message's length depends on the paths, names and errors filled into it, which a test cannot count.

<a id="pages-that-people-can-scan"></a>

## 🔎 Pages that people can scan

Someone opens a guide with one question, and looks for the answer without reading the rest. So a guide has only what a person wants to do or to know. [Decision 0062](decisions/0062-guides-that-people-can-scan.md) says why.

| What | At most |
|---|---|
| A page you follow, or learn by | 1,200 words |
| A page that explains | 1,500 words |
| A page to look things up in | As long as it must be, when each part can be found from its top |
| What stands between two headings | 150 words, without the tables of a page to look things up in |
| A paragraph | 3 sentences, and 50 words |
| A list | 7 items, of 25 words each |
| A table cell | 20 words |

A code block does not count, and a code span is one word. The figures are our own. Those we read agree on the direction, and give looser ones or none:

- Nielsen Norman Group: "79 percent of our test users always scanned any new page they came across" ([how users read on the web](https://www.nngroup.com/articles/how-users-read-on-the-web/)).
- GOV.UK: "Paragraphs should have no more than 5 sentences each" ([use clear language](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/clear-language/)).
- The US government's guide: "no more than 150 words in three to eight sentences" ([write short paragraphs](https://raw.githubusercontent.com/GSA/plainlanguage.gov/main/_pages/guidelines/concise/write-short-paragraphs.md)).
- Microsoft: "Long spans of dense text are daunting and unapproachable to readers" ([scannable content](https://raw.githubusercontent.com/MicrosoftDocs/microsoft-style-guide/main/styleguide/scannable-content/index.md)).

No test can judge these:

- **The first sentence of a page, and of a part, gives the answer.** The most common case comes first.
- **A rare case is folded, or on another page.** The line that opens it is the reader's own question.
- **How the program works inside is for contributors.** It goes on a page here in `development/`, or nowhere when the code says it. These pages need only headings that can be found.
- **The AI is "your AI assistant" the first time on a page, then "the AI".** Write "Claude", "Claude Code" or "Anthropic" only where it is true of Claude alone, such as its sign-in or its price. A part about one AI names it in the heading. Where others have an equal, it stands beside it.

A test counts the words of each guide. No page is let off. When one grows past the limits, take something out or give it a page of its own.

<a id="steps-that-stand-on-their-own"></a>

## 👣 Steps that stand on their own

Someone who follows a guide has it open beside the program, and does what it says. Each trip to another page costs them their place. So a guide holds what its steps need, and [decision 0083](decisions/0083-guides-that-stand-on-their-own.md) says why.

| Rule | In a guide |
|---|---|
| **What a task needs stands right before its steps** | What it is, where it is or how to get it, and how to check it. Home Assistant: "Keep that context close to the instruction" ([topic-based authoring](https://raw.githubusercontent.com/home-assistant/developers.home-assistant/master/docs/documenting/topic-based-authoring.md)) |
| **A step says where, then what to do, then what you see** | "In Obsidian, open `Tracker`. The board has your matches under Shortlisted." The last part can go when the next step shows it. Google: "State the action first and the result second" ([procedures](https://developers.google.com/style/procedures.md.txt)) |
| **A file is named with its place** | The first part of a how-to that names `config.toml`, `Evidence.md` or `Master CV.html` says where it is, for each system. A test checks |
| **A place, a need or a check may be repeated** | In the same words each time. A whole procedure is written once, and linked. Write the Docs: "Accept (some) Repetition In Documentation" ([documentation principles](https://raw.githubusercontent.com/writethedocs/www/master/docs/guide/writing/docs-principles.rst)) |
| **A step links away only when the reader has to go there** | Other links come after the steps. Vue: "in most cases, you should avoid such links" ([writing guide](https://raw.githubusercontent.com/vuejs/docs/main/.github/contributing/writing-guide.md)) |
| **A command is typed as `rolecrawl`** | That works with uv and pipx, which most people use. Only a part about a clone says `./rolecrawl`, and so do the pages for contributors. A test checks |
| **The usual term is used, and explained there** | "an applicant tracking system (ATS), the program that many employers sort applications with". Leave out a term that the reader never meets again |

A numbered step keeps three more rules. The first and the last are from [ASD-STE100](https://en.wikipedia.org/wiki/Simplified_Technical_English), which is written for people who maintain aircraft. They are for steps alone, as an explanation needs sentences that lead into each other:

- **One instruction in a sentence,** unless two are done together, such as "Change the words, and save".
- **The place or the condition comes first:** 'On Windows, open PowerShell again.' Google: "State the location of the action before stating the action" ([procedures](https://developers.google.com/style/procedures.md.txt)).
- **One name for one thing,** the same as on the screen.

What nobody has tried, and what rolecrawl cannot do, goes in [Known limits](../known-limits.md). A step never stops to discuss it. It may say in a few words that a system is untested, when that decides whether to go on.

**Try a guide on someone who has never seen it.** Give them the page and nothing else, watch, and write down where they stop. An AI agent that may read only the pages finds the plain gaps first, but it is no newcomer. The quarterly review asks for a person.

<a id="how-the-pages-look"></a>

## 🎨 How the pages look

The pages that people read look like one set, so a reader finds the same thing in the same place. [Decision 0060](decisions/0060-the-look-of-the-readme-and-the-guides.md) says why.

### The README

- **It opens in the centre:** the wordmark, the slogan, a line of links and the recording with its caption. Then it says what rolecrawl is, and gives two ways to go on. Everything after that is at the left.
- **The slogan is "Job hunting made simple",** word for word and with no full stop. No sentence beside it explains it. The link card and the repository's description say the same words.
- **Then its order is the reader's:** try it, what it does for you, what it will not do, what leaves your computer, how it works. Who it is for and what you need come next, right before the quick start.
- **A list starts each item with the reader's own question or worry,** in bold.
- **Use HTML only where Markdown cannot do it:** to centre something, and to give a picture for a dark page. Write relative addresses in it too. `setup.py` gives `href`, `src` and `srcset` the full address that PyPI needs.
- **Leave out what we cannot show to be true, and what only fills space.** That means badges, counts, quotes and logos of others.

PyPI keeps `align`, `<picture>`, `<details>`, `<sub>`, widths and alt text. It removes `<source>`, so it shows the light picture, on its white page ([its cleaner](https://github.com/pypa/readme_renderer/blob/main/readme_renderer/clean.py)).

### The frame of a guide

A guide is a page in `docs/` itself. Each one has the same frame:

```markdown
<!-- Diátaxis: how-to -->
[Guides](README.md) › [Every day](README.md#every-day) · 6 minutes to read

# Daily use

What the page is for.

…

---

[All guides](README.md)
```

- **The first line says where you are:** the group of the page in [the contents](../README.md), which lists every guide. Add a new page there.
- **Then how long it takes to read,** at 200 words a minute. A tutorial says how long it takes to do. From 2,500 words on, nobody reads a page whole, so it says "Go to the part you need".
- **A guide with ten `##` sections or more has a table of them** above the first, sorted by what the reader wants. An explanation has none, as its text gives the order.
- **The last line leads back to the contents,** and to nothing else. A page that the reader needs next is linked in the text, at the step that needs it.

### Pictures

A picture helps where words are slow: what a screen looks like, where to type, or how steps lead into each other.

- **The text says everything that the picture shows.** Google: "Any new information should be conveyed through text and not introduced in a figure or image" ([images](https://developers.google.com/style/images.md.txt)). Someone who cannot see it, or whose program looks a little different, loses nothing.
- **Never show text as a picture.** A command, a message or a list of folders goes in a code block, where it can be copied and searched.
- **Show the part that matters,** and nothing around it. A picture of the whole window is read by nobody.
- **Take it from the demo, with a script.** Then it holds made-up people only, and anyone can take it again ([The pictures of the board](#the-pictures-of-the-board)).

### Folded parts and callouts

- **Fold a rare case** into `<details>`, with the reader's own question as its `<summary>`. Never fold a warning, a step, a cost or a credit. Never fold a heading or an anchor either: a link to it could land on nothing.
- **Use GitHub's callouts for what costs a reader something when they miss it,** two on a page at most: `[!NOTE]`, `[!IMPORTANT]` or `[!WARNING]`. GitHub says to "limit them to one or two per article" ([GitHub](https://docs.github.com/api/article/body?pathname=/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax)). The README has none.

<a id="accessibility"></a>

## 👀 Accessibility

After [WCAG 2.2](https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json):

- **Link text says where it goes:** 'see [Configuration](../configuration.md)', never 'click here'. WCAG 2.4.4 Link Purpose; GOV.UK, [add links](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/add-links/): "make it descriptive and avoid generic text like 'click here' or 'more'".
- **Every image has alt text** that says what the image shows. WCAG 1.1.1 Non-text Content.
- **Headings go in order,** one `#` per page, then `##`, then `###`, with no level skipped, and each heading says what its section is about. WCAG 1.3.1 Info and Relationships, 2.4.6 Headings and Labels.
- **No meaning is carried by colour or an emoji alone.** WCAG 1.4.1 "Use of Color". An emoji in a heading is decoration; the words must make sense without it.

### Emojis in headings

Each `##` heading has one emoji before its words, and no other heading has any. Above it goes an anchor with the address it has without the emoji:

```markdown
<a id="quick-start"></a>

## 🚀 Quick start
```

- **Link to the plain address,** `#quick-start`. GitHub deletes the emoji but keeps the space after it, so the heading's own address is `#-quick-start` ([its filter](https://raw.githubusercontent.com/gjtorikian/html-pipeline/v2.14.3/lib/html/pipeline/toc_filter.rb)).
- **Never remove an anchor.** Released versions print some of these addresses, such as `docs/commands.md`.
- **Use a single character that is drawn as an emoji by default.** Some emojis are several characters, and leave an invisible one in the address. The README may use five of them, because the anchor above each one keeps its links working.
- **One meaning, one emoji,** the same one on every page where it can be.
- **`AGENTS.md` and the design notes have no anchors.** Link to the whole file.
- **These keep their own headings:** `CODE_OF_CONDUCT.md`, `CHANGELOG.md`, GitHub's forms and templates, the prompts and templates in the package, and the notes written in the vault.

A test asks this form of every page. [Decision 0019](decisions/0019-documentation-that-stands-on-its-own.md) says why.

<a id="names"></a>

## 🔤 Names

Give one thing one name: on the board, on the command line, in messages and in the docs. `names.py` holds each name used in more than one place, once. That is its status, property key, label, command, option, result word and alert. A name with one use stays where it is used. Build the tracker file, the help, the messages and [Names](../commands.md#names) in the reference from it, or test them against it.

The tests cover the names in `names.py`. Check other text against this section yourself.

### The words this project uses

| Word | Means | Write |
|---|---|---|
| Advert | The text that describes a job. Its address is its "link" | "advert" in new text that a person reads, not "listing" or "posting". The `listing` key and the `Ad` note keep their names |
| Role | The job itself, and the notes about it | "role" |
| Job board | A site that lists adverts | "job board", never "board" alone |
| The tracker | The whole of it: the file, the folder, the settings and the `tracker` command | "the tracker" |
| The board | The tracker's Pipeline view, and nothing wider | "the board", or "the Pipeline view" beside other views |
| Pipeline | The whole process, from collecting adverts to the tracker | "the pipeline" |
| Card you add | A card you make on the board for an advert you found | "a card you add", never `stub`, the code's word for it |
| Status | The column a card is in | "status". `Status.md` is "the status note": when the last run finished, and what the watcher is doing |
| Review | The AI's reading of an advert, as in `max_reviews_per_run` and `review_model` | "review" for that alone. Bringing in an advert by hand is "add" |
| Draft | Writing a CV and cover letter | "draft" for the command, the option, the label and the statuses |

### Choosing a name

- **Use one verb for one action.** clig.dev: "Be consistent with the verbs you use across different types of objects" ([clig.dev](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md)). The option, command, label and statuses for an action share it.
- **Name a command with a verb.** Heroku: "Generally topics are plural nouns and commands are verbs" ([Heroku](https://devcenter.heroku.com/articles/cli-style-guide)). `tracker` is an exception. So are the names that other tools have taught, such as `status`: `git status` and `systemctl status` say how things stand.
- **Take the verb that other tools use.** `add` is the verb for an advert you bring, because it goes into something that exists. PowerShell: "Use the `Add` to add something to an existing container" ([approved verbs](https://raw.githubusercontent.com/MicrosoftDocs/PowerShell-Docs/main/reference/docs-conceptual/developer/cmdlet/approved-verbs-for-windows-powershell-commands.md)).
- **A status says where a card is.** It never reads as an instruction. "Using a verb might make a user think that clicking on them will do something" ([GOV.UK, tag](https://raw.githubusercontent.com/alphagov/govuk-design-system/main/src/components/tag/index.md)).
- **A column that asks for work is "To" and the verb:** To add, To draft. A card goes into **To draft**, and is in **To draft**. Never write that it moves "to To draft", as the two trip a reader. A test holds the guides that are not in `HARD_TO_SCAN` to this.
- **An action that is over is in the past tense:** Added, Add failed, `skipped`. Atlassian: "Past tense can be used to communicate a completed action" ([language and grammar](https://atlassian.design/foundations/content/language-and-grammar)).
- **Work in progress ends in "-ing":** Adding, Drafting. Atlassian advises against that form in the same guide. These two are kept: they match each other, and Drafting is saved in users' notes.
- **Labels, columns and alerts are in sentence case,** as headings are.
- **A checkbox label is a statement that ticking makes true.** Microsoft: "Word the checkbox label as a statement that the check mark makes true" ([check boxes](https://learn.microsoft.com/en-us/windows/apps/develop/ui/controls/checkbox)). Ours on the board is "Draft when added".
- **Problems that stop different work get different alerts.** At the limit of the model that drafts, only drafting waits. When a check before work fails, only adding waits. So each has its own alert.
- **An option that could be misread says its effect in its help.** `add --draft` could mean "add it as a draft", so its help says what it does.
- **A retired name appears in no page, `--help` or message.** It may stay where the text says that it is deprecated or was replaced, or is about an older version. The design notes and the changelog keep it. The test covers the names in the list `RETIRED`, in `tests/test_documentation.py`.
- **A new property key is specific,** so it cannot clash with one of the user's own. `draft_when_added` leaves a `draft` property alone.

<a id="the-readme-and-contributor-pages"></a>

## 🤝 The README and contributor pages

- **The README** says what the project does, why it's useful, how to get started, where to get help and who maintains it ([GitHub, about READMEs](https://docs.github.com/api/article/body?pathname=/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes)). With the pages it links to, it covers how to install, start and use rolecrawl. It also says how to use it securely (OpenSSF Best Practices `documentation_basics`, [criteria](https://raw.githubusercontent.com/coreinfrastructure/best-practices-badge/main/docs/criteria.md)).
- **Contributor pages** are GitHub's community health files ([GitHub](https://docs.github.com/api/article/body?pathname=/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file)): `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, the issue forms and the pull request template. The contributing guide follows the Good Docs Project's [contributing guide template](https://gitlab.com/tgdp/templates/-/raw/main/contributing-guide/guide_contributing-guide.md) where its sections apply. Those are welcome, ground rules, before you start, environment setup and contribution workflow.
- **A system or a feature is claimed only once CI shows it works.** Until then the README says what is untested.
- **A how-to** follows the Good Docs Project's [how-to template](https://gitlab.com/tgdp/templates/-/raw/main/how-to/guide_how-to.md): what it does, what you need before you begin, numbered steps, and where to read more. Its steps [stand on their own](#steps-that-stand-on-their-own).
- **OpenSSF Best Practices** asks that the contribution process and "the requirements for acceptable contributions" are written down (`contribution`, `contribution_requirements`), and that the test policy is (`test_policy`, `tests_documented_added`). [Workflow](workflow.md) and `CONTRIBUTING.md` are where they are.

<a id="the-mark"></a>

## 🐦 The mark

rolecrawl's mark is a heron: the bird that lets nearly everything pass, and waits for the one worth taking. Its head and neck also draw an r. It is one drawing in one colour, blaze orange `#E04B00` ([decision 0061](decisions/0061-the-mark-is-a-heron.md)). [Decision 0047](decisions/0047-a-mark-for-rolecrawl.md) says where it is shown, and why nowhere else.

| File | What it is | Where it shows |
|---|---|---|
| `docs/images/logo.svg` | The orange heron, with nothing behind it | Nowhere by itself: it holds the drawing for the others |
| `docs/images/wordmark-light.svg` and `wordmark-dark.svg` | The orange heron beside the name, for a light page and a dark one | The top of the README, so also PyPI and the container registry |
| `docs/images/how-it-works-light.svg` and `how-it-works-dark.svg` | The six steps of rolecrawl, with the heron where you choose | The README, How it works |
| `src/rolecrawl/images/icon.svg` | A white heron on an orange square | Desktop alerts on Linux |
| `docs/images/social-preview.svg` | The white heron at the left, and the name above the slogan at its right, on orange | The card for a link to the repository, once it is [uploaded](releases-and-ci.md#what-a-release-publishes) |

- **`logo.svg` holds the drawing,** and the others repeat it. To change it, change its `d` and its orange in all of them. A test names a file that differs. Then upload the card again.
- **The orange heron needs a contrast of 3 to 1 with what is behind it.** Where that is unknown, as in an alert, use the square. The number is WCAG's for graphics, 1.4.11 Non-text Contrast. WCAG leaves logos out of that rule ([Understanding 1.4.11](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html)), so holding the mark to it is a project rule.
- **A picture for the README comes in two files,** `-light` and `-dark`, that differ in their greys alone. Orange and greys are its only colours. Orange marks the heron and what you do yourself, and the words say so too.
- **Its words have a contrast of 4.5 to 1** with what is behind them, on both pages (WCAG 2.2, 1.4.3 Contrast (Minimum)). At the width of a phone, about 326 pixels, they are still 11 pixels high.
- **Every picture made for rolecrawl has the same two fonts:** Bricolage Grotesque for its headings and the name, and Wotfard for everything else. That holds for a new one too. What a picture shows of a program or of someone's CV keeps the fonts it has there.
- **The words in a drawing are saved as outlines,** so every reader sees the same letters and nobody needs the fonts. In How it works each outline says its words in `aria-label`. To change one, give the new words in your pull request, and the maintainer sets them.
- **Only one of the two may be passed on.** The [SIL Open Font License 1.1](https://openfontlicense.org/open-font-license-official-text/) lets anyone use Bricolage Grotesque and pass it on. [Wotfard's licence](https://www.atipofoundry.com/license) allows design work but not passing the font on, so its file never goes in the repository.
- **It never goes in a CV, a letter or the vault.** Those belong to the user.

<a id="the-picture-of-the-board"></a>
<a id="the-pictures-of-the-board"></a>

## 📸 The pictures of the board

`docs/images/board.gif` is what a visitor to the README sees of rolecrawl. Jobs arrive, one is dragged to To draft, and its CV and letter come back. `docs/images/board.png` is the still one, linked under it. A script takes both, so that anyone can take them again when the cards, the columns or their colours change:

```sh
python3 scripts/board_picture.py /usr/bin/obsidian --moving --fonts wotfard-400.woff2 wotfard-500.woff2 Bricolage.ttf
python3 scripts/board_picture.py /usr/bin/obsidian
python3 scripts/board_picture.py /usr/bin/obsidian --note Index
python3 scripts/board_picture.py /usr/bin/obsidian --note Application
```

The last two are for the guides. `note-index.png` shows where to say why you want a job, and `note-application.png` where to read and change a draft. A line in rolecrawl's orange goes round that part.

It needs Obsidian 1.14 or later, at the path you give, and ffmpeg 5.1 or later for the moving one. It runs `./rolecrawl demo` in a temporary folder and opens only that, with settings of its own, so it never touches your vault or your Obsidian.

- **It shows only made-up people and employers,** because it is the board the demo makes. Never use a picture of your own.
- **Look at it before you commit it,** at the width the README gives it, about 830 pixels. The words on the cards have to be readable there.
- **The moving one is a recording, with the wait cut out.** The mouse drags the card, and Obsidian changes its note. Then the script writes the statuses that a draft writes, and lays the demo's CV and letter over the board. In Obsidian you open those two from the `Application` note. The README says that the minutes a draft takes are cut out.
- **The words over the board are in Wotfard, and the name in Bricolage Grotesque,** as on the [link card](#the-mark). `--fonts` takes the files from wherever you keep them. Wotfard's never goes in the repository. Without `--fonts`, the words are in Obsidian's own font.
- **Movement can be stopped on GitHub, and not on PyPI.** GitHub plays no animated image for someone whose system asks for less motion, and gives them [a play button](https://github.blog/changelog/2022-05-19-option-to-prevent-animated-images-from-playing-automatically/). PyPI has no such button, which [WCAG 2.2, 2.2.2](https://www.w3.org/WAI/WCAG22/Understanding/pause-stop-hide) asks for. The still picture, linked under it, is what we offer there ([decision 0058](decisions/0058-a-recording-at-the-top-of-the-readme.md)).
- **Its alt text in the README says what it shows:** where the card goes, what comes back, and what a card says. Change it when the picture changes ([WCAG 2.2, 1.1.1](https://www.w3.org/WAI/WCAG22/Understanding/non-text-content.html)).

<a id="command-help"></a>

## 💻 Command help

Each command's `--help` follows clig.dev's [help](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md) and documentation sections. It gives a one-line description, then examples first among the details. It shows the same commands and options as [Commands](../commands.md), which is the web version. An example that names a file uses a path outside the clone, such as `~/Documents/roles.csv`. A test checks every command and option in `--help` appears on that page, and every one it names exists.

<a id="checks"></a>

## ✅ Checks

| Rule | Checked by |
|---|---|
| Every link reaches a file and a heading that exist | `tests/test_documentation.py`, `Links` |
| Every outside link still answers, and has not moved for good | The monthly links audit ([Scheduled audits](releases-and-ci.md#scheduled-audits)) |
| A quotation of 12 characters or more in the development pages and checklists is in the words of the next outside link on its line. A quotation with an ellipsis is checked in parts, one for each side of it | The monthly links audit |
| British spelling, no em dashes, no negative contractions, and no sentence over 25 words, outside code and quotations | `tests/test_documentation.py`, `Writing` |
| No negative contractions in the package's messages and templates, and no message that types out `./rolecrawl` | `tests/test_documentation.py`, `Messages` |
| The images of the mark have the same drawing and the same orange, and the README opens with the wordmark as its heading. The card's title holds its words, and the card asks for no font | `tests/test_packaging.py`, `TheMark` |
| Each drawing in the README has a light and a dark file that differ in their greys alone. Its words can be read on both | `tests/test_packaging.py`, `ReadmePictures` |
| Every link and picture in the README has a full address on PyPI, in Markdown and in HTML | `tests/test_packaging.py`, `DescriptionOnPyPI` |
| The README is under 1,000 words that a reader sees | `tests/test_documentation.py`, `Writing` |
| Every guide has the frame and is in the contents. Nothing folded holds a heading or an anchor, and no page has more than two callouts | `tests/test_documentation.py`, `Guides` |
| A how-to says where the reader's own file is when it first names it, and only a part about a clone says `./rolecrawl` | `tests/test_documentation.py`, `Guides` |
| Every setting that names a file of the reader's is in Your files | `tests/test_documentation.py`, `YourFiles` |
| A guide keeps to the limits for a page, a part, a paragraph, a list and a table cell | `tests/test_documentation.py`, `Scannable` |
| Each page in `docs/` declares its Diátaxis kind | `tests/test_documentation.py`, `Kinds` |
| Every command and option matches Reference | `tests/test_documentation.py`, `CommandsInReference` |
| Every setting matches Configuration | `tests/test_documentation.py`, `SettingsInConfiguration` |
| The README names every country in `data/places.toml`, and no other | `tests/test_documentation.py`, `CountriesInReadme` |
| Every status and role property is in The board and its notes | `tests/test_documentation.py`, `BoardInReference` |
| `AGENTS.md` is under 200 lines and 32 KiB, and every command and file it names exists | `tests/test_documentation.py`, `AgentInstructions` |
| Every example command in a `sh` block names a command and options that exist, by their full names | `tests/test_documentation.py`, `ExampleCommands` |
| Every option has a full name, and a letter or a reason for none. No letter means two things | `tests/test_documentation.py`, `LongAndShortOptions` |
| Every `module.name` in code font in the threat model, Standards, `SECURITY.md` and the checklists is defined in that module. That means at its top level, or in a class as `module.Class.name`. A name it only imports does not count | `tests/test_documentation.py`, `NamesInTheRules` |
| Each option with a card field uses the word of its label, and an option that starts work uses its command's verb. The Names table is written from `names.py`. The labels of the fields you fill in, the result words and the alerts are in the reference pages | `tests/test_documentation.py`, `OneNameForEachAction` |
| The tracker file, the help, result words and alerts are as pinned, so a changed name shows in the diff | `tests/test_names.py`, `WhatAUserSees` |
| No name in the list `RETIRED` is in a page or a message. The design notes are left out | `tests/test_documentation.py`, `RetiredNames` |
| "Board" alone always means the tracker's, never a job site | `tests/test_documentation.py`, `OneNameForEachAction` |
| The section "Linux, macOS and Windows" of Files and folders is written from `systems.DIFFERENCES`, and each row says what the code does on each system. A change that makes a system behave differently adds its row, with a check in `CHECKS` | `tests/test_systems.py`, `DifferencesBetweenSystems`, and `tests/test_documentation.py` |
| A `feat` changes `docs/` or the README, and a design note alone does not count. A new command, setting or status appears in the docs in the same pull request | `scripts/check_change.py`, in CI |
| Clarity, order, and whether a newcomer can follow the tutorial and the quick start | A person: the maintainer, in the quarterly review that `scripts/audit.py` opens as an issue ([Scheduled audits](releases-and-ci.md#scheduled-audits)) |

The spelling test knows a list of common American spellings, not every word. A prose linter would check more. It would be a new development tool, which is an Ask change.
