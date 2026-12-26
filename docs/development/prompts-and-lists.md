<!-- Diátaxis: reference -->
# Prompts and lists

For contributors, and for anyone with a copy of their own. It says what each prompt must keep, what an older copy can lack, and how to check a change. [Customising](../customising.md) is the short version, for users.

<a id="what-a-prompt-file-holds"></a>

## 🤖 What a prompt file holds

A prompt file starts with front matter between `+++` lines, written in TOML. It says what the prompt is for and lists its placeholders. The prompt itself follows, in Markdown:

```markdown
+++
description = "The rules for all company research, light and deep: which sources to use and how to cite them. The web step of the deep research adds prompts/research-web.md after this. Both can read the web, so name and candidate are filled with neutral words, never with your settings. Write nothing about yourself here."
used_by = "research.py, for the light research on each new role and for ./rolecrawl research"

[placeholders]
name = "neutral words, never your name: a candidate"
candidate = "neutral words, never your settings: someone"
+++

You research an employer for {{name}}, {{candidate}} deciding whether to apply.
```

A placeholder in double braces, such as `{{language}}`, is filled in when the prompt is sent, mostly from your settings. In a prompt that can read the web, `{{name}}` and `{{candidate}}` get neutral words instead. The AI never sees the front matter.

<a id="change-a-prompt"></a>

## 🔧 Change a prompt

1. Copy it, as in [Change a file for yourself](../customising.md#change-a-file-for-yourself).
2. Reword anything you like, and move placeholders around.
3. Keep every placeholder you use listed under `[placeholders]`, and list only placeholders the code fills in. Two mistakes stop the run with a message, so the AI never gets a broken prompt:
   - a placeholder in the text that is missing from `[placeholders]`, usually a typo such as `{{nmae}}`
   - a placeholder listed there that the code leaves unfilled
4. In `review.md`, keep the field names the AI is asked for (`skills_fit`, `decision`, `gaps` and the rest). The code reads them from the answer in the shape `SCHEMA` in `review.py` fixes. Light research works the same way, with `LIGHT_SCHEMA` in `research.py`. So do the drafting prompts, with the schemas at the top of `draft.py`.
   In `draft-letter.md`, an example you write should be about an invented person. The prompt tells the AI to use nothing from the examples, and a fact of yours belongs in `Evidence.md`.
5. In `research-web.md` and `research-writing.md`, keep the `##` headings as they are. Each is a section of a role's `Company` or `Preparation` note (`WEB_SECTIONS` and `WRITING_SECTIONS` in `research.py`). "Website" is the exception: its address goes to the property `website` of `Index`. The answer is filed under the heading it comes back with, and code writes every heading and row of the notes themselves (`layout.py`). What a section should contain is yours to change.
6. In `older-notes.md`, keep the names of the fields. `./rolecrawl init` uses it for [older roles](board-and-watcher.md#older-roles-in-the-format-of-today), and its schema is in `reformat.py`.
7. Run `./rolecrawl doctor`, which checks your prompts' placeholders.

The review, research and drafting prompts have a `{{language}}` placeholder. It is filled with the language your `locale` setting names, such as "British English" for `en-GB`.

To use a setting the prompt lacks so far, the code has to pass it in as well. See `review_one` in `review.py` or `ask` in `research.py`.

<a id="what-an-older-copy-can-lack"></a>

## 📜 What an older copy can lack

A copy keeps working after an update, but can lack what the shipped prompt now has. Check yours for these:

| Prompt | What a copy can lack | Without it | To add it |
|---|---|---|---|
| `review.md` and the research prompts | `{{language}}` | The copy keeps the language it names, whatever `locale` says | Put `{{language}}` where the copy names a language, and list it under `[placeholders]` |
| `review.md` | The part that starts "The fields below go into a note that", down to the end | The AI still fills each field, from its name alone. Notes can be longer, or speak about you and not to you | Copy that part in, over what your copy says of `what_they_do` and `would_change` |
| `research-web.md` | The shipped headings, from "At a glance" to "Not found" | What the copy asks for goes where it belongs in `Company`. The parts it lacks say "Not found" | Copy the shipped prompt again and make your changes in it |
| `research-web.md` | "Website" | The research before a draft leaves an empty `website` as it is | Copy the section in, at the end |
| `research-writing.md` | "Your best examples" | `Preparation` gives your evidence for each want in place of an example you can tell | Copy the section in, at the end |
| `draft-letter.md` and `draft-cv.md` | `{{language}}` | A letter's language is left to the AI, whatever `locale` says | Copy the lines that hold `{{language}}` from the shipped prompt, its `[placeholders]` line included |
| `review.md` | The sentence that starts "A role that is Not stated is still eligible on location" | The AI can leave out a role whose advert only says "Remote" | Copy the sentence in, after "A role that is No is not eligible." |
| `review.md` | The sentence that starts "Working hours in another time zone are No only when" | The AI can leave out a role open to your country because of its hours | Copy the sentence in, and take working hours and "PST hours" out of the sentence before it |
| `review.md` | When to give each kind of employment, such as "Contract" or "Part-time" | The AI still gets the kinds you accept, but a note may say "Not stated" | Replace the paragraph that starts `employment:` with the shipped one |
| `draft-letter.md` and `research-writing.md` | The sentences from "Give their total experience" or "It gives their total experience" to "than they are." | A letter can open with how long your last job lasted, and fail its check | Copy them in, in place of what the copy says about what you do now |
| `draft-letter.md` | "A fact, such as years of experience, may be in every letter", and the sentence after it | The AI can leave your total out because your other letters give it | Copy the shipped rule that starts "You are told how other letters" over yours |
| `draft-letter.md` | The `<examples>` part, with three short letters, and the tags around the other parts | Your copy works as before. The AI has your rules, with no examples of how much letters can differ | Copy the `<examples>` part in, above your rules. Or copy the shipped prompt again and make your changes in it |
| `draft-letter.md` and `draft-cv.md` | The three rules that start "Before you use a piece of work", "Give a count of years" and "Work done through an agency" | A draft can pass over a limit your evidence gives, and fail its check | Copy the three rules in |
| `draft-letter.md` | The newer examples: two of the earlier ones closed with nearly the same words | A letter can close its opening with those words too | Copy the shipped `<examples>` part over yours |
| `draft-cv.md` | The summary rule that says "two to four printed lines", and the rule that starts "It may have at most" | The copy still asks for a CV that fills every page, and a longer summary. A CV with fewer pages now passes | Copy both in, over the rules that start "Rewrite the summary" and "It must fill exactly" |
| `draft-letter.md` | The paragraph that starts "Write the letter as connected prose", and the shipped parts 2 to 4 | A letter can read as facts in a row, and give one sentence to each | Copy the shipped `<structure>`, `<examples>` and `<rules>` parts over yours, then make your changes in them |
| `draft-letter.md` | The `<gaps>` part, and the shipped `<task>`, `<structure>` and `<examples>` | A letter answers the advert's wants in turn, and can say what you lack. Each time it does, the check warns | Copy the shipped prompt again and make your changes in it |
| `draft-letter.md` | The last two sentences of the third example, from "If we could meet" to "Thank you for reading." | The older close there holds everyday words. A letter that closes with "be glad to talk about" fails its check for them, and is written again | Copy both sentences in, over the last two of that example in your copy. They start "I would be glad to talk about how your sites" |
| `draft-letter.md` | The two sentences that start "An address that such a word opens" | A letter can leave out the address that a password in your master CV opens. It then fails its check and is written again | Copy the two sentences in, at the end of part 6 |
| `research-writing.md` | The shipped "Gaps for the letter" and "How the letter could open" | The letter's writer is given openings that list facts, and you get no answer to have ready for each gap | Copy both sections over yours |
| `draft-check.md` | "that the writer has not done something", and "a detail or a gap left out" | The reading does not look for a claim to something your evidence says you have not done | Copy the shipped prompt again |
| `draft-check.md` | The part that starts "Last, when there is an `<evidence>` block", and `beyond` in the last paragraph | The reading works as before. It is not sent your evidence, and does not look for limits | Copy both in, or copy the shipped prompt again |

<a id="the-deep-research-prompts"></a>

## 🏢 The deep research prompts

The deep research runs in two steps ([The pipeline](pipeline.md#deep-research-runs-in-two-steps)), each with its own prompt:

| Prompt | Sent with | Web tools | Fills in |
|---|---|---|---|
| `research.md`, then `research-web.md` | The advert, its link, the job title and the employer's name | Yes | `{{name}}` and `{{candidate}}` with "a candidate" and "someone", never from your settings. `{{language}}` from `locale` |
| `research-writing.md` | Your evidence, your own words and the web step's findings | None | `{{name}}`, `{{candidate}}` and `{{language}}` from your settings |

Light research sends `research.md` alone, filled in the same way. With it go the advert's link, title, employer and first 1,000 characters, and your `country` and `personal_values`. When you pasted the advert's text, only its first line goes, as the title.

These two prompts are sent where the AI can read and fetch any public page. So write nothing about yourself into your copies of `research.md` or `research-web.md`. Put it in `research-writing.md`, or in your settings.

### A copy of research-deep.md

A copy of `prompts/research-deep.md`, from an older version, is not read. Every deep research and `./rolecrawl doctor` say so until you delete it. To keep your changes:

1. Copy the shipped `research-web.md` and `research-writing.md`, as in [Change a file for yourself](../customising.md#change-a-file-for-yourself).
2. Move each change to the prompt that now holds its section. The company's sections and "Their words" are in `research-web.md`, and the rest are in `research-writing.md`.
3. Delete `prompts/research-deep.md` in your settings folder: `~/.config/rolecrawl/` on Linux and macOS, `%APPDATA%\rolecrawl\` on Windows.

<a id="the-lists"></a>

## 📇 The lists

The files in `data/` are TOML, with a comment above each part saying what its fields mean.

The gap labels in `data/gap-labels.toml` are word lists, written the same way as the [word lists in your settings](../configuration.md#word-lists). They hold only what counts in any field. For what counts in yours alone, set [`outside_field`](../configuration.md#about-you): the calibration report counts it too.

A full copy made before the prices had a table for each AI still works, with its own prices for the models it lists.

Every list is read through `files.reference`, which names what is missing from a copy, or is in another form there. For a currency, it also names a code or a `pattern` that `figures.py` could not search with. A new list goes in `LISTS` in `files.py`, so that `status` and `doctor` look at a copy of it. One that a card needs goes in `LISTS` in `watch.py` too, so that a change to it reaches a watcher that is running.

A mistake in a copy stops a command when it reads the list, and most lists are read while a module loads. `run`, `watch` and `status` have more to say than that. So `files.leave_out_mistaken_lists` lets them load with the shipped list instead.

A run and the watcher must never work with it, as a run would then pay for reviews by rules that are not yours. When a module took a shipped list in place of yours, `cli.run` ends the command before any work. The command's `cannot_start` tells you first, as [When each alert is sent](board-and-watcher.md#when-each-alert-is-sent) says.

What the code cannot do without is in `NEEDED` and `IN_EACH` in `files.py`. Add to them only what the list has had from its first version, as a copy can be older. A line that is read only of the country in someone's settings stays out of `IN_EACH`. `places.own_line` names it when it is missing.

<a id="check-the-shipped-files"></a>

## ✅ Check the shipped files

To check the shipped files after editing them in a clone, run the tests:

```sh
python3 scripts/run_tests.py
```

They check that every TOML file parses, and that each country points at a real currency and region. They also check that each currency pattern is a valid regular expression, and that every prompt fills in completely. The tests ignore your copies in `~/.config` and check the shipped files.

A prompt that parses can still change what the AI decides. After changing `review.md`, run the golden cases too: real adverts with known verdicts, in `tests/golden.json`. They're judged against the test user's evidence in `tests/evidence.md`, never your own. They cover web jobs only, so they cannot show how a change treats another field. They call Claude, the AI they were judged with, and use your Claude plan. They take about a minute:

```sh
ROLECRAWL_REVIEW=1 python3 -m unittest
```

<a id="add-a-setting-or-a-column"></a>

## 🤝 Add a setting or a column

Each setting is described once, in `SETTINGS` in `src/rolecrawl/settings.py`. The comments in `config.toml`, the template `config.example.toml` and the editor schema `config.schema.json` are all made from it. After adding or changing a setting, rebuild the two shipped files:

```sh
python3 scripts/build_reference.py
```

The tests fail while either file is out of date. A new setting that only the user can answer also needs a place in setup, such as their right to work. See [Which question asks for a setting](terminal-output.md#which-question-asks-for-a-setting).

A column that asks for work, such as To draft, never exists without the watcher acting on it. So add the status and the watcher's part in one change. `STATUSES` and `WATCHED` in `names.py` hold them. The columns are in [Statuses](../board-reference.md#statuses).
