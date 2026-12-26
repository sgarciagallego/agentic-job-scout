<!-- Diátaxis: reference -->
[Guides](README.md) › [Make it yours](README.md#make-it-yours) · Go to the part you need

# Configuration

Every setting is in one file, `config.toml`. Setup writes it from your answers, with a comment above each setting. You can change any of them here.

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.

| For | Go to |
|---|---|
| Changing a setting | [Change a setting](#change-a-setting) · [The file format](#the-file-format) · [Mistakes](#mistakes-are-caught-not-ignored) · [Word lists](#word-lists) |
| Your search | [About you](#about-you) · [Where you live](#where-you-live-and-what-youll-take) · [What to search for](#what-to-search-for) · [Extra sources](#extra-sources) · [Company lists](#company-lists) |
| The AI and your applications | [How the AI reviews](#how-the-ai-reviews) · [Company research](#company-research) · [Drafting](#drafting) · [Checks](#checks-on-your-cv-and-cover-letter) · [The look](#how-your-cv-and-letter-look) |
| Files and runs | [Files and folders](#files-and-folders) · [When it runs](#when-it-runs) · [Housekeeping](#housekeeping) · [An older version](#updating-from-an-older-version) |

<a id="change-a-setting"></a>

## 🔧 Change a setting

`config.toml` is in `~/.config/rolecrawl/` on Linux and macOS, and in `%APPDATA%\rolecrawl\` on Windows. An update of rolecrawl never touches it.

- **To go over your answers again,** run `./rolecrawl init`. It shows them on one page, and you change the line you want.
- **For pay, and what to leave out,** run `./rolecrawl init --only jobs`.
- **For how to weigh your skills,** run `./rolecrawl init --only skills`.
- **For another AI,** run `./rolecrawl init --only ai`.
- **For anything else,** edit the file. A setting you never changed is there with a `#` in front: take that out, and change the value.

The watcher uses a change a few seconds after you save. A run or a draft that has started ends with the old settings, except for `monthly_budget` and `max_calls_per_day`, which count at once.

### Without setup

<details>
<summary>Can I write the file by hand?</summary>

Yes. Copy `src/rolecrawl/config.example.toml` into that folder as `config.toml`, and replace everything in [square brackets]. When setup writes the file again, it keeps your comments.

If you set `XDG_CONFIG_HOME`, the folder is `rolecrawl/` in there, on any system.

</details>

<a id="the-file-format"></a>

## 📄 The file format

The file is in [TOML](https://toml.io/en/), a format for settings that people edit:

```toml
# A line starting with # is a comment.
applicant_name = "Alex Example"          # text goes in quotes
salary_floor = 60000                     # numbers have none
job_titles = ["software engineer*", "web developer*"]
doc_bans = [
  { pattern = "—", message = "contains an em dash" },
]
```

In VS Code, the Even Better TOML extension completes the names of settings, and shows what each one does.

<a id="mistakes-are-caught-not-ignored"></a>

## 🚨 Mistakes are caught, not ignored

A misspelt name, a number in quotes or a value that does not exist stops a run before it does anything. It lists what to fix:

```
config.toml needs fixing before the pipeline can run:
  - salary_flor: not a setting; did you mean 'salary_floor'?
  - tracker_min_fit: 'medium' is not an option; did you mean 'Medium'?
Every setting is described in docs/configuration.md.
```

`./rolecrawl init` makes the same check without a run. After you change what to search for, `./rolecrawl why "<company>"` says whether a dropped advert gets through now. "Kept out by your rules" in the next [run note](daily-use.md#the-run-note) lists what your rules dropped.

<a id="word-lists"></a>

## 🔤 Word lists

What you search for is written as plain words, in lists. Capitals never matter:

| You write | It finds | It leaves alone |
|---|---|---|
| `"java"` | Java, java | JavaScript, as only whole words count |
| `"back end"` | back end, back-end, backend | |
| `"next.js"` | Next.js, NextJS | |
| `"engineer*"` | engineer, engineers, engineering | |
| `"kubernetes or k8s"` | either, counted as one entry | |
| `'re:\bgo\b'` | a regular expression, for what the rest cannot say | |

Put a regular expression in 'single quotes'. Inside "double quotes", each backslash has to be written twice.

<a id="about-you"></a>

## 👤 About you

| Key | Default | What it does |
|---|---|---|
| `applicant_name` | required | Your full name, as on your CV. The file names of your documents start with it |
| `first_name` | first word of `applicant_name` | What the AI calls you |
| `candidate` | required | You in one line, for the AI, such as "a data engineer in Lyon" |
| `field` | `software engineering` | The kind of work you do. A job in another field is rated Low |
| `outside_field` | none | Fields near yours that you do not work in. A job that requires one is rated Low |

If you build websites, `outside_field` could hold "embedded". `./rolecrawl calibrate` counts how often each entry comes up in adverts the AI left out. It looks for your exact words, so "backend" finds more than "backend services".

### In your own words

These make your letters sound like you. Setup never asks for them, so write them yourself before your first draft. Any can stay empty.

| Key | Default | What it does |
|---|---|---|
| `elevator_pitch` | empty | Who you are in two or three sentences, as you would say it. Letters open in its voice |
| `personal_values` | none | What matters to you in work, such as "mentoring". Each employer is rated against it, as `values` |
| `personal_interests` | none | What you like outside work. A letter uses it only where the company truly shares it |
| `right_to_work` | empty | One line for your CV, such as "Full right to work in the country, no sponsorship needed" |

Leave your nationality out of `right_to_work`. While it is set, a draft warns you when a CV [does not say it](checks.md#words).

<a id="where-you-live-and-what-youll-take"></a>

## 📍 Where you live and what you'll take

| Key | Default | What it does |
|---|---|---|
| `country` | `United Kingdom` | Where you live. It decides which places you could work from, and the usual currency |
| `home` | empty | Your town or area, such as `"Lyon"`, for hybrid and on-site work |
| `work_setup` | `["remote"]` | What you would take: any of `"remote"`, `"hybrid"` and `"on-site"` |
| `commutable` | none | Places you could reach for office days, such as `["Lyon", "Grenoble"]`. Hybrid and on-site jobs must name one |
| `office_days_max` | `5` | The most office days a week for a hybrid job, 1 to 5. One that asks for more is dropped |
| `currency` | your country's own | The currency for pay, such as `GBP` or `EUR` |
| `salary_floor` | `0` (no floor) | The lowest yearly pay you would take. An advert that states less is dropped |
| `fx_to_usd` | built in | Your own exchange rates, in US dollars for one unit: `{ GBP = 1.27 }` |
| `employment_types` | `["permanent"]` | Any of `"permanent"`, `"fixed-term"`, `"contract"`, `"part-time"` and `"internship"` |
| `employment` | empty | Anything else about your terms, in words for the AI, such as "at least 30 hours a week" |
| `locations_ok` | from `country` | The only places that count as in reach. [Read this first](#your-own-list-of-places) |
| `locations_blocked` | from `country` | Places that rule an advert out when it names no other |

### Your country and your towns

- **Check `country` first.** Setup offers the country of your computer's time zone, and with the wrong one, jobs you could take are dropped.
- **If yours is missing,** [add it](customising.md#reference-lists). For work across a border, see [Look in a second country](what-it-looks-for.md#a-second-country).
- **A country in `commutable`** puts every office in it within reach.
- **A town has several names?** One is enough for those that rolecrawl knows, such as Bengaluru and Bangalore. Add a suburb yourself.

### Pay

- **An advert with no pay is kept.** One with a range is dropped only when the top of it is under your floor.
- **Pay "from £50,000" is kept too,** whatever your floor, as it can be more.
- **Pay by the hour, day or month** counts as [a full year of it](development/pipeline.md#2-filter). A part-time salary "pro rata" is compared as written, for full-time hours.
- **Pay in another currency** is converted at rough rates that are built in.

A figure that names no year is read as yearly pay only when it is worth 15,000 to 750,000 US dollars. In rupees that starts at ₹3 lakh, and in Poland at about PLN 62,000.

### Kinds of employment

An advert is dropped when it plainly names a kind and none of yours. One that names none is kept, and the AI decides.

- **`"contract"`** covers freelance work, and **`"fixed-term"`** covers temporary work. With `"contract"` alone, a fixed-term job is kept for the AI to judge.
- **`"part-time"`** says only the hours, so name a kind of contract beside it.

[Contract, part-time or internship work](what-it-looks-for.md#contract-part-time-or-internship-work) has the steps.

### Your own list of places

`locations_ok` and `locations_blocked` replace the lists that rolecrawl has, and add nothing to them. With `locations_ok = ["Galway", "Remote"]`, "Remote, Ireland" and "Dublin (Remote)" are dropped. So leave both empty, unless you want exactly that.

With no list of yours, a town that rolecrawl does not know is kept, and the AI is told of the doubt.

<a id="what-to-search-for"></a>

## 🔎 What to search for

| Key | Default | What it does |
|---|---|---|
| `job_titles` | required | A title must have one of these. Two or three words are found in any order |
| `title_exclude` | none | A title with any of these is dropped, such as "lead" or "junior" |
| `core_titles` | none | Titles that plainly name your speciality. `title_exclude` does not apply to them |
| `core_title_exclude` | none | What drops one of your `core_titles` instead |
| `search_terms` | required | What job feeds and search sites are asked for. Your job titles are a good start |
| `advert_must_mention` | none | An advert over 300 characters must have one of these, such as your main language |
| `boost_keywords` | none | Adverts with more of these are reviewed first. Each counts once |
| `off_stack_must_haves` | none | Skills you lack, with their capitals, so that "Go" is not found in "go deep" |
| `max_off_stack_terms` | `1` | How many of those an advert may require before it is dropped. Nice-to-haves do not count |
| `max_age_days` | `180` | Adverts open longer than this are reviewed last |
| `never` | none | Kinds of role the AI must always leave out, in words |

- **`job_titles`** may have one other word between yours: "web engineer" finds "Web Platform Engineer".
- **`core_titles`** keeps a "Frontend Platform Engineer" when `title_exclude` has "platform".
- **To take or refuse contract work or internships,** use `employment_types`, not `title_exclude`.

When an entry goes against `employment_types`, such as `contract*` in `title_exclude`, it still drops adverts. Each command then names the setting, and `./rolecrawl init` offers to take the entry out. It also names words in `employment` that disagree with your list.

<a id="how-the-ai-reviews"></a>
<a id="how-claude-reviews"></a>

## 🤖 How the AI reviews

| Key | Default | What it does |
|---|---|---|
| `strengths` | your `job_titles` | What you do best. A job is rated High when its core is these |
| `adjacent_stack` | none | Tools close to yours. A job that requires one is rated Medium, not Low |
| `mission_rule` | mission only breaks ties | How much a company's mission and values count |
| `ai_provider` | `claude-code` | The AI that does the work. [The AIs side by side](choosing-an-ai.md#the-ais-side-by-side) has every name |
| `ai_url` | the AI's own | Where the AI answers, for one that runs on your own computer or network |
| `review_model` | rolecrawl's choice | The model, by its maker's name for it. For Claude also `sonnet`, `opus` or `haiku` |
| `review_effort` | the model's own | How much the AI thinks: `low`, `medium`, `high`, `xhigh` or `max`. More costs more |
| `max_reviews_per_run` | `100` | The most adverts to review in one run, in about 5 minutes. The rest go first next time |
| `tracker_min_fit` | `Medium` | The lowest skills fit that goes on the board: `High` or `Medium` |
| `monthly_budget` | `0` (no limit) | US dollars a month at which an AI you pay by use stops, until next month |
| `max_calls_per_day` | `400` | Questions to any AI in one day, at which all of them stop until midnight. `0` means no limit |
| `claude_backend` | none | The older name of `ai_provider`, where `api` means `anthropic`. `ai_provider` wins when both are there |

- **`./rolecrawl init --only skills`** asks for your strengths.
- **A first `monthly_budget`** to try is `20` ([What it costs](how-it-works.md#spend)).
- **A full run** takes about 110 of the 400 questions, and a draft at most 20. The right limit depends on your plan.
- **`review_effort`** has no effect with Claude Code, and not every model takes every value.
- **`ai_url`** starts with `https://`, so that your evidence never crosses the internet unencrypted. Your own computer or network may have `http://`.

A name of another AI's model stops with a message, and so does an `ai_url` for an AI that takes none.

<a id="company-research"></a>

## 🏢 Company research

| Key | Default | What it does |
|---|---|---|
| `max_research_per_run` | `10` | The most new roles whose company is looked up in one run |
| `research_minutes` | `12` | The time allowed for that |
| `research_provider` | `ai_provider` | The AI that looks up companies on the web. It is never sent your evidence |
| `research_model` | the review's | The model for it. With another AI here, rolecrawl picks one |
| `research_effort` | the review's | How much it thinks, as in `review_effort` |

<a id="drafting"></a>

## 📝 Drafting

| Key | Default | What it does |
|---|---|---|
| `draft_provider` | `ai_provider` | The AI that writes your CVs, letters and notes on a role. It is sent your evidence |
| `draft_model` | the review's | The model for it. With another AI here, rolecrawl picks one |
| `draft_effort` | the review's | How much it thinks, as in `review_effort` |
| `writing_guides` | none | Files that say how you write: a voice profile, samples of your writing, your own rules |
| `draft_workers` | `3` | How many roles are drafted at once. Others wait in **To draft** |

`writing_guides` counts for more than anything else in how a letter sounds, as the AI reads all of them for each draft.

<a id="files-and-folders"></a>

## 📁 Files and folders

A path can start with `~`, for your home folder.

| Key | Default | What it does |
|---|---|---|
| `vault` | required | Your Obsidian vault, or any folder for the notes |
| `tracker_folder` | `Job search` | The folder in the vault for the board and the notes on roles. `/` makes a folder in a folder |
| `evidence_file` | required | `Evidence.md`, which says what you have done. A draft may claim only what is there or in your CV |
| `master_cv` | none | Your full CV as an HTML file. Every draft starts from a copy, so drafting needs it |
| `secrets_file` | none | A TOML file of values that belong in the PDF only, such as `password = "..."` |
| `documents_dir` | none | A folder outside the vault for CVs and letters. Without it, they go in the role's own folder |
| `documents_url` | none | The web address of `documents_dir`, when [a server](server-extras.md#keep-your-documents-on-the-server) offers it. Notes then link there |
| `tracker_csv_file` | none | A CSV copy of every role, such as `~/Documents/roles.csv`, written again after each run |

- **`evidence_file`:** `./rolecrawl init --from <your CV>` starts it for you.
- **`master_cv`:** give its `<html>` tag the language it is in, such as `lang="de"`. [The check](checks.md#the-claim-check) reads numbers by it.
- **`secrets_file`:** each `[password]` in your HTML becomes that value [in the PDF](application-rules.md#what-a-draft-may-hold). Run `chmod 600` on it, so only you can read it.
- **`tracker_folder`:** a vault with a `Job Scout` folder, from an older version, goes on using that until you set this.
- **`tracker_csv_file`:** a full path that ends in `.csv`, outside rolecrawl's own folder ([Export your roles](look-back.md)).

<a id="when-it-runs"></a>

## ⏰ When it runs

| Key | Default | What it does |
|---|---|---|
| `run_days` | `daily` | `daily`, `weekdays`, or a list such as `["Mon", "Thu"]` |
| `run_times` | `["07:00"]` | The times of day, on a 24-hour clock. Each run has [its own note](daily-use.md#the-run-note) |
| `discover_every_days` | `1` | Look for new companies every so many days, at the end of a run. `0` never looks |

**On Linux, run `./rolecrawl schedule`** after you change the days or the times. On macOS, on Windows and in a container the new times are used by themselves.

A new time that has passed today counts from its next day. A run that was due before the change is still made.

<a id="checks-on-your-cv-and-cover-letter"></a>

## ✅ Checks on your CV and cover letter

| Key | Default | What it does |
|---|---|---|
| `cv_pages` | `2` | The most pages a CV may have. A shorter one passes |
| `letter_pages` | `1` | The most pages a letter may have |
| `locale` | `en-GB` | The language and spelling the AI writes in, such as `en-US`. A CV keeps your master CV's language |
| `prose_check` | none | A script that looks for signs of AI writing and wrong spelling in a letter |
| `signature_phrases` | none | Phrases you use on purpose, so that script leaves them alone |
| `doc_bans` | none | What a CV or a letter must never contain, such as a `[TODO` left in |
| `claim_rules` | none | What a CV or a letter must never claim |

- **`locale`:** the languages are in [`places.toml`](customising.md#reference-lists). One that is missing is sent as its code, such as "English (en-ZA)".
- **`prose_check`:** the path to `prose-check.mjs`, from [technical-storyteller](https://github.com/sgarciagallego/agent-skills/tree/main/plugins/technical-storyteller), a plugin by rolecrawl's author. It needs Node.js.
- **Without `prose_check`,** the copy that Claude Code has installed is used, and with no copy this check is left out.

### Write a rule of your own

A rule in `doc_bans` or `claim_rules` has a `message`, and either `words` ([a word list](#word-lists)) or `pattern` (a regular expression):

```toml
claim_rules = [
  { words = ["Kubernetes"], message = "names Kubernetes, which you've only tried", skip_if_gap = true },
  { pattern = "—", message = "contains an em dash" },
]
```

A rule can also have these:

| Add | For |
|---|---|
| `level = "warn"` | A warning to read, in place of a failure |
| `skip_if_gap = true` | Sparing a sentence that admits a gap, such as "I haven't used Kubernetes" |
| `in = "CV"` or `in = "Cover letter"` | One document alone, in `doc_bans` |
| `unless = "..."` | Sparing a sentence that this regular expression finds |

`doc_bans` never reads the company and the job title above a letter's greeting, as the advert chose those words.

<a id="how-your-cv-and-letter-look"></a>

## 🎨 How your CV and letter look

Each has a default that works. [Your CV in your own look](your-cv.md) shows how to use them.

| Key | Default | What it does |
|---|---|---|
| `theme` | `clear` | `clear`, `classic` or `banner` |
| `accent` | the theme's | Your colour for headings and lines, such as `"#1F5673"`. A pale one is made darker for text |
| `heading_font` | the theme's | The font of your name and the headings |
| `body_font` | the theme's | The font of everything else |
| `text_size` | `10.5` | In points: `10`, `10.5`, `11`, `11.5` or `12`. A letter starts at 11 |
| `spacing` | `normal` | How close the lines stand: `compact`, `normal` or `roomy` |
| `paper` | `auto` | `A4` or `letter`. `auto` is US Letter in the United States and Canada, and A4 elsewhere |
| `logo` | none | An image for the top of both documents, in your master CV's folder |
| `photo` | none | A photo of you, in the same place |
| `letter_parts` | `["date", "company"]` | What stands above a letter's greeting: any of `date`, `company` and `subject`, the job's title |

- **A font** can be in `fonts/` beside your master CV, or on the computer. Public Sans and Newsreader come with rolecrawl.
- **A document that runs over** may get text half a point smaller, [to fit its pages](checks.md#when-a-document-runs-over).
- **An image** can be an SVG, PNG, JPEG or WebP file.

A master CV with [styles of its own](your-own-css.md#write-your-own-css) keeps them, and `theme`, `text_size`, `spacing` and `paper` then do nothing. `accent` and the fonts reach its styles as CSS variables.

<a id="extra-sources"></a>

## 📡 Extra sources

| Key | Default | What it does |
|---|---|---|
| `watchlist` | none | Companies whose careers page is checked in every run |
| `manual_check` | none | Pages that rolecrawl cannot read. The run note links them each day, so you can look yourself |

```toml
watchlist = [
  { name = "Example Ltd", careers_url = "https://example.com/careers" },
]
manual_check = [
  { name = "Example Ltd", url = "https://example.com/jobs", note = "search for your title" },
]
```

[Add a company or a careers page](what-it-looks-for.md#a-company-or-a-careers-page) says which pages can be read. A `careers_url` on LinkedIn, Indeed, Glassdoor or Levels.fyi is left out with a warning, as rolecrawl never reads those sites.

<a id="company-lists"></a>

## 📇 Company lists

The companies whose job boards a run reads are in two files, both called `companies.json`. One ships with rolecrawl. The other is yours: rolecrawl adds the companies it finds to it, in `~/.local/share/rolecrawl/`, or in `%LOCALAPPDATA%\rolecrawl\data\` on Windows.

[Add a company or a careers page](what-it-looks-for.md#a-company-or-a-careers-page) says how to add one by hand.

<a id="housekeeping"></a>

## 🧹 Housekeeping

| Key | Default | What it does |
|---|---|---|
| `notify_url` | none | A web address that is sent [each alert](alerts.md). Whoever has it can send there, so keep it private |
| `notify_about` | `["problems", "new roles", "drafts"]` | Which alerts you want, there and on the desktop. `[]` means none at all |
| `heartbeat_url` | none | A monitoring address called after each run, with `/fail` added after one that stops |
| `keep_run_files_days` | `7` | Days to keep the adverts of each run, and what was dropped. The AI's verdicts stay |
| `keep_binned_days` | `30` | Days until [the bin](undo.md#the-bin) deletes something for good. `0` keeps everything |

- **`"problems"`** is a run or a draft that failed, or work that waits.
- **`"new roles"`** is the end of a run, and **`"drafts"`** a draft that you can read.
- **With `[]`,** nothing tells you that a run stopped. On Linux, systemd still shows its own notice when a scheduled run fails.
- **`heartbeat_url`** works with a service such as Healthchecks.io, which tells you when the runs themselves stop.

<a id="updating-from-an-older-version"></a>

## 🔄 Updating from an older version

Version 1 kept its settings in `config.json`. [Upgrading](upgrading.md#upgrading-from-an-older-version) says how `./rolecrawl init` moves them.

---

[All guides](README.md)
