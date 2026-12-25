<!-- Diátaxis: how-to -->
[Guides](README.md) › [Make it yours](README.md#make-it-yours) · Go to the part you need

# Customising

The parts of rolecrawl you're most likely to want to change are plain files, not code. They're what the AI is asked, the lists the checks rely on, and the files copied out for you. This page says how to change each one for yourself, and how to check the change worked. For your settings, see [Configuration](configuration.md).

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.

<a id="what-you-can-change"></a>

## 🎨 What you can change

Each of these files ships inside the package: in `src/rolecrawl/` in a clone, or in Python's `site-packages` when installed. Paths here are relative to that folder, and your own copies use the same paths.

| File | What it controls | Format |
|---|---|---|
| `prompts/review.md` | How the AI rates each advert's skills fit and eligibility | Markdown with front matter |
| `prompts/research.md` | The rules for all company research: sources, citations, tone | Markdown with front matter |
| `prompts/research-web.md` | The web step of the deep research before an application: what it finds out about the employer | Markdown with front matter |
| `prompts/research-writing.md` | The writing step of the deep research: the application's sections, from your evidence | Markdown with front matter |
| `prompts/draft-letter.md` | How a cover letter is written, and in what order | Markdown with front matter |
| `prompts/draft-cv.md` | How your master CV is tailored to a role | Markdown with front matter |
| `prompts/draft-check.md` | How a drafted letter is read against what the employer wants, and both documents against the limits in your evidence | Markdown with front matter |
| `data/places.toml` | Countries, states and their codes, towns with several names, regions, currencies, exchange rates and the names of languages | TOML |
| `data/tools.toml` | The technologies the claim check looks for in your CV and letter | TOML |
| `data/gap-labels.toml` | What `./rolecrawl calibrate` counts as the gaps that keep ruling roles out | TOML |
| `data/market-pay.toml` | Which published salary page fits which job titles, for market pay estimates | TOML |
| `data/models.toml` | What each model costs with an AI paid by use, for `monthly_budget`. Your copy only needs [the lines that differ](#your-own-prices) | TOML |
| `data/hosts.toml` | How long to wait between requests to one site, and how often the job feeds are read. The sites rolecrawl never reads are in the code, so no copy changes them | TOML |
| `templates/Evidence.md` | The `Evidence.md` that `./rolecrawl init` gives you to fill in | Markdown |
| `templates/master-cv.html` | The master CV that `./rolecrawl init` gives you to fill in, when you have none | HTML |
| `templates/themes/*.css` | How each theme looks: `base.css` for what they share, and one file for each. Most people need only [the settings](your-cv.md) | CSS |
| `templates/job-tracker.css` | The colours of the tracker's pills in Obsidian. A status's class is `jt-s-` and the status in lower case with hyphens, such as `jt-s-to-add` for To add | CSS |

Your settings live in `config.toml`, in your settings folder: `~/.config/rolecrawl/` on Linux and macOS, `%APPDATA%\rolecrawl\` on Windows. The files the pipeline writes for you are listed in [Where your files live](reference.md#where-your-files-live). They're JSON because the pipeline writes them, so they're not meant for editing by hand.

<a id="change-a-file-for-yourself"></a>

## 🔧 Change a file for yourself

Leave the shipped file as it is, and change your own copy instead. Your copy replaces the shipped one from the next run, and updating the code never touches it. So a `git pull` can never overwrite your changes or clash with them.

1. Copy the file to the same path under your settings folder (or `$XDG_CONFIG_HOME/rolecrawl/`). In a clone on Linux or macOS, from its folder:

   ```sh
   mkdir -p ~/.config/rolecrawl/prompts
   cp src/rolecrawl/prompts/research-writing.md ~/.config/rolecrawl/prompts/
   ```

   On Windows, copy it into `%APPDATA%\rolecrawl\prompts\` instead. With pipx, download the same file from the repository on GitHub instead, under `src/rolecrawl/`. Pick the tag for your version, `v` and what `rolecrawl --version` prints, so it matches the code you run.

2. Edit your copy. For a prompt, follow [Prompts](#prompts) below.
3. Check it, as [Check a change](#check-a-change) describes.

The catch is that you also miss any improvements to that file. After updating, compare your copy with the shipped one and bring over what you want:

```sh
diff ~/.config/rolecrawl/prompts/research-writing.md src/rolecrawl/prompts/research-writing.md
```

On Windows, `fc.exe` compares two files in the same way.

Delete your copy to go back to the shipped version. For a change that should reach everyone who uses the tool, edit the shipped file instead and open a pull request.

<a id="prompts"></a>

## 🤖 Prompts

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

To change a prompt:

1. Copy it, as in [Change a file for yourself](#change-a-file-for-yourself).
2. Reword anything you like, and move placeholders around.
3. Keep every placeholder you use listed under `[placeholders]`, and list only placeholders the code fills in. Two mistakes stop the run with a message, so the AI never gets a broken prompt:
   - a placeholder in the text that is missing from `[placeholders]`, usually a typo such as `{{nmae}}`
   - a placeholder listed there that the code leaves unfilled
4. In `review.md`, keep the field names the AI is asked for (`skills_fit`, `decision`, `gaps` and the rest). The code reads them from the answer in the shape `SCHEMA` in `review.py` fixes. Light research works the same way, with `LIGHT_SCHEMA` in `research.py`. So do the drafting prompts, with the schemas at the top of `draft.py`.
   In `draft-letter.md`, an example you write should be about an invented person. The prompt tells the AI to use nothing from the examples, and a fact of yours belongs in `Evidence.md`.
5. In `research-web.md` and `research-writing.md`, keep the `##` headings as they are. Each is a section of a role's `Company` or `Application` note (`WEB_SECTIONS` and `WRITING_SECTIONS` in `research.py`). The answer is filed under the heading it comes back with. What a section should contain is yours to change.
6. Run `./rolecrawl init`, which checks your prompts' placeholders.

The review, research and drafting prompts have a `{{language}}` placeholder. It is filled with the language your `locale` setting names, such as "British English" for `en-GB`.

A copy keeps working after an update, but can lack what the shipped prompt now has. Check yours for these:

| Prompt | What a copy can lack | Without it | To add it |
|---|---|---|---|
| `review.md` and the research prompts | `{{language}}` | The copy keeps the language it names, whatever `locale` says | Put `{{language}}` where the copy names a language, and list it under `[placeholders]` |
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

To use a setting the prompt lacks so far, the code has to pass it in as well. See `review_one` in `review.py` or `ask` in `research.py`.

To change how your letters sound, start with `writing_guides` in `config.toml` rather than the drafting prompts. The guides are your voice, and the prompts are the shape of a letter.

### The deep research prompts

The deep research runs in two steps ([How it works](how-it-works.md#deep-research-runs-in-two-steps)), each with its own prompt:

| Prompt | Sent with | Web tools | Fills in |
|---|---|---|---|
| `research.md`, then `research-web.md` | The advert, its link, the job title and the employer's name | Yes | `{{name}}` and `{{candidate}}` with "a candidate" and "someone", never from your settings. `{{language}}` from `locale` |
| `research-writing.md` | Your evidence, your own words and the web step's findings | None | `{{name}}`, `{{candidate}}` and `{{language}}` from your settings |

Light research sends `research.md` alone, filled in the same way. With it go the advert's link, title, employer and first 1,000 characters, and your `country` and `personal_values`. When you pasted the advert's text, only its first line goes, as the title.

These two prompts are sent where the AI can read and fetch any public page. So write nothing about yourself into your copies of `research.md` or `research-web.md`. Put it in `research-writing.md`, or in your settings.

A copy of `prompts/research-deep.md`, from an older version, is not read. Every deep research and `./rolecrawl init` say so until you delete it. To keep your changes:

1. Copy the shipped `research-web.md` and `research-writing.md`, as in [Change a file for yourself](#change-a-file-for-yourself).
2. Move each change to the prompt that now holds its section. The company's sections and "Their words" are in `research-web.md`, and the rest are in `research-writing.md`.
3. Delete `prompts/research-deep.md` in your settings folder: `~/.config/rolecrawl/` on Linux and macOS, `%APPDATA%\rolecrawl\` on Windows.

<a id="reference-lists"></a>

## 📇 Reference lists

The files in `data/` are TOML, with a comment above each part saying what its fields mean.

To add a country:

1. Copy an entry under `[countries]` in your copy of `data/places.toml`, and change every field.
2. Make its `currency` a code under `[currencies]`, and its `region` a name under `[regions]`.
3. Make its `locale` a code under `[languages]`, or add one there with the name of its language, such as `en-ZA = "South African English"`.
4. If people also type another name for it, such as Schweiz for Switzerland, add that under `[also_called]`.
5. Run `./rolecrawl init`, which lists the new country straight away.

To have a town in your country pass without a doubt, add it to your country's `places` in the same copy.

<a id="your-own-prices"></a>

Prices are laid over the shipped ones, so your copy of `data/models.toml` only needs what differs. This is the whole file for one price that moved and one model that is new:

```toml
[prices.anthropic]
"claude-sonnet-5-5" = { input = 2.0, output = 10.0, cache_write = 2.5, cache_read = 0.1 }
"claude-name-of-the-model" = { input = 4.0, output = 20.0, cache_write = 5.0, cache_read = 0.2 }
```

A model that costs more for a long question has two more values. A question of more tokens than `over` costs `times` as much. Put both in your line for such a model, or its long questions count as short ones.

A full copy made before the prices had a table for each AI still works, with its own prices for the models it lists.

To make the claim check aware of a tool your field uses, add it to `tools` in `data/tools.toml`, spelt the way adverts spell it. If the name also opens ordinary sentences, as "Swift" does, add it to `also_words` in the same file. In a letter, the check then asks you to reread such a sentence, unless the advert names the tool or the sentence is about you.

The gap labels in `data/gap-labels.toml` are word lists, written the same way as the [word lists in your settings](configuration.md#word-lists). They hold only what counts in any field. For what counts in yours alone, set [`outside_field`](configuration.md#about-you): the calibration report counts it too.

<a id="check-a-change"></a>

## ✅ Check a change

For your own copies, run `./rolecrawl init`. It lists each copy, loads your reference lists the way a run does, and checks your prompts' placeholders. It also names an old `prompts/research-deep.md`, and leaves it where it is.

To check the shipped files after editing them in a clone, run the tests:

```sh
python3 -m unittest
```

They check that every TOML file parses, and that each country points at a real currency and region. They also check that each currency pattern is a valid regular expression, and that every prompt fills in completely. The tests ignore your copies in `~/.config` and check the shipped files.

A prompt that parses can still change what the AI decides. After changing `review.md`, run the golden cases too: real adverts with known verdicts, in `tests/golden.json`. They're judged against the test user's evidence in `tests/evidence.md`, never your own. They cover web jobs only, so they cannot show how a change treats another field. They call Claude, the AI they were judged with, and use your Claude plan. They take about a minute:

```sh
ROLECRAWL_REVIEW=1 python3 -m unittest
```

<a id="for-contributors"></a>

## 🤝 For contributors

Each setting is described once, in `SETTINGS` in `src/rolecrawl/settings.py`. The comments in `config.toml`, the template `config.example.toml` and the editor schema `config.schema.json` are all made from it. After adding or changing a setting, rebuild the two shipped files:

```sh
python3 scripts/build_reference.py
```

The tests fail while either file is out of date. A new setting that only the user can answer also needs a place in setup, such as their right to work. See [Which question asks for a setting](development/terminal-output.md#which-question-asks-for-a-setting).

A column that asks for work, such as To draft, never exists without the watcher acting on it. So add the status and the watcher's part in one change. `STATUSES` and `WATCHED` in `names.py` hold them. The columns are in [Statuses](reference.md#statuses).

---

**Next:** [How the pipeline works](how-it-works.md) · [All guides](README.md)
