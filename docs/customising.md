<!-- Diátaxis: how-to -->
[Guides](README.md) › [Make it yours](README.md#make-it-yours) · 6 minutes to read

# Customising

What your AI assistant is asked, and the lists that the checks rely on, are plain files that you can change. Most people never need to: [your settings](configuration.md) cover more, and `writing_guides` there is the first thing to try for how your letters sound.

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.

<a id="what-you-can-change"></a>

## 🎨 What you can change

### Prompts: what the AI is asked

| File | What it shapes |
|---|---|
| `prompts/review.md` | How an advert is rated |
| `prompts/research.md` | How a company is looked up |
| `prompts/research-web.md` | What is found out about an employer before a draft |
| `prompts/research-writing.md` | The notes for an application, from your evidence |
| `prompts/draft-letter.md` | How a cover letter is written |
| `prompts/draft-cv.md` | How your master CV is tailored to a role |
| `prompts/draft-check.md` | What the second reading of a draft looks for |

### Lists

| File | What is in it |
|---|---|
| `data/places.toml` | Countries, towns, regions, currencies and languages |
| `data/tools.toml` | The technologies that the claim check knows |
| `data/gap-labels.toml` | The gaps that `./rolecrawl calibrate` counts |
| `data/market-pay.toml` | Which salary page fits which job titles |
| `data/models.toml` | What each model costs, for `monthly_budget` |
| `data/hosts.toml` | How long to wait between requests to a site, and how often the job feeds are read |

### Templates and looks

| File | What it gives you |
|---|---|
| `templates/Evidence.md` | The `Evidence.md` that setup makes |
| `templates/master-cv.html` | The master CV that setup makes |
| `templates/themes/*.css` | How each theme looks. [The settings](your-cv.md) are easier |
| `templates/job-tracker.css` | The colours of the statuses on the board |

In `job-tracker.css`, the class of a status is `jt-s-` and its name in lower case with hyphens, such as `jt-s-to-add`.

<a id="change-a-file-for-yourself"></a>

## 🔧 Change a file for yourself

You change a copy, and rolecrawl uses that in place of its own from the next run. An update never touches it.

1. Find the file [on GitHub](https://github.com/sgarciagallego/rolecrawl/tree/main/src/rolecrawl), and pick the tag of your version: `v` and what `./rolecrawl --version` prints. In a clone, it is in `src/rolecrawl/`.
2. Save it at the same path in your settings folder: `~/.config/rolecrawl/`, or `%APPDATA%\rolecrawl\` on Windows. For example, from a clone:

   ```sh
   mkdir -p ~/.config/rolecrawl/prompts
   cp src/rolecrawl/prompts/draft-letter.md ~/.config/rolecrawl/prompts/
   ```

3. Edit your copy.
4. Check it:

   ```sh
   ./rolecrawl init
   ```

To go back to the shipped file, delete your copy.

### After an update

Your copy misses what is new in the shipped file. Compare the two, and bring over what you want. On Windows, `fc.exe` does the same:

```sh
diff ~/.config/rolecrawl/prompts/draft-letter.md src/rolecrawl/prompts/draft-letter.md
```

For a prompt, [What an older copy can lack](development/prompts-and-lists.md#what-an-older-copy-can-lack) lists what matters most, and what happens without it.

<a id="prompts"></a>
<a id="change-a-prompt"></a>

## 🤖 Change a prompt

Reword what you like, and leave these as they are:

- **The part between the `+++` lines** at the top. It lists the placeholders, and the AI never sees it.
- **Placeholders,** such as `{{language}}`, which your settings fill in. You can move one, or take it out.
- **The names of the fields** that `review.md` and the drafting prompts ask for, such as `skills_fit`. The answer is read by them.
- **The `##` headings** in `research-web.md` and `research-writing.md`. The answer is filed under them.

A mistake in a placeholder stops the run with a message, so the AI never gets a broken prompt.

> [!WARNING]
> Write nothing about yourself in `research.md` or `research-web.md`. They go to an AI that can open any web page. Put it in `Evidence.md` instead.

An example that you add to `draft-letter.md` should be about an invented person, and [Prompts and lists](development/prompts-and-lists.md) has more on each prompt.

<a id="the-deep-research-prompts"></a>

### If you have a copy of research-deep.md

It is from an older version and no longer read. [Move your changes](development/prompts-and-lists.md#a-copy-of-research-deepmd) to the two prompts that took its place, then delete it.

<a id="reference-lists"></a>
<a id="change-a-list"></a>

## 📇 Change a list

Start from a copy of the whole file, except for the prices. A comment above each part says what its fields mean.

Keep every part, even one that you leave empty, and every line of a country or a currency. When rolecrawl cannot read your copy without one, it stops and names it.

### Add a country

1. In your copy of `data/places.toml`, copy an entry under `[countries]`, and change every field.
2. Make its `currency` a code under `[currencies]`, or add one there.
3. Put the `pattern` of a new currency in single quotes, with a backslash before a `$` or a bracket, such as `'R\$'`.
4. Make its `region` a name under `[regions]`.
5. Make its `locale` a code under `[languages]`, or add one there, such as `en-ZA = "South African English"`.
6. If people also type another name for it, such as Schweiz for Switzerland, add that under `[also_called]`.
7. Run `./rolecrawl init`, which now lists the country.

To add a town, put it in the `places` of its country. A job there then passes without a doubt.

### Add a tool

Add it to `tools` in `data/tools.toml`, spelt as adverts spell it, so that the claim check looks for it in your CV and letters.

If its name is also an everyday word, as "Swift" is, add it to `also_words` too. In a letter, the check then asks you to reread such a sentence, unless the advert names the tool or the sentence is about you.

<a id="your-own-prices"></a>

### Change a price

Your copy of `data/models.toml` needs only what differs. This is a whole file, for one price that moved and one new model:

```toml
[prices.anthropic]
"claude-sonnet-5-5" = { input = 2.0, output = 10.0, cache_write = 2.5, cache_read = 0.1 }
"claude-name-of-the-model" = { input = 4.0, output = 20.0, cache_write = 5.0, cache_read = 0.2 }
```

Some models cost more for a long question. Theirs also need `over`, the tokens from which it counts as long, and `times`, how much more it then costs. Without them, long questions count as short ones.

Write each price as a number, without quotes. With a mistake in your copy, rolecrawl asks the AI nothing until you correct it, as it could not count what an answer cost.

<a id="check-a-change"></a>

## ✅ Check a change

`./rolecrawl doctor` names your copies, and finds a list with a mistake or a placeholder that nothing fills in. It cannot tell whether a new prompt gives better answers, so read the next few reviews or drafts with care.

For lists alone, `./rolecrawl status` is quicker. It names every one that rolecrawl cannot read.

<a id="for-contributors"></a>
<a id="change-it-for-everyone"></a>

## 🤝 Change it for everyone

If your change would help others, edit the shipped file in a clone and open a pull request. [Prompts and lists](development/prompts-and-lists.md#check-the-shipped-files) says how to test it.

---

[All guides](README.md)
