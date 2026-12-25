<!-- Diátaxis: reference -->
[Guides](README.md) › [Make it yours](README.md#make-it-yours) · Go to the part you need

# Configuration

Every setting lives in `config.toml`, in `~/.config/rolecrawl/` on Linux and macOS and `%APPDATA%\rolecrawl\` on Windows (or `$XDG_CONFIG_HOME/rolecrawl/` on any system). That's outside the code, so updating the code never touches it.

`./rolecrawl init` writes it for you from six answers, with a comment above every setting. Run it again at any time to see those answers on one page and change a line of it. Two more parts wait until you have seen some jobs. `init --only jobs` asks about pay and what to leave out, and `init --only skills` how to weigh your skills. `init --only ai` changes [the AI](choosing-an-ai.md).

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.

To change any other setting, edit the file. The watcher uses the change a few seconds after you save, once the drafts it is making end, so there is nothing to restart. A run or a draft that has started ends with the settings it started with. Only `monthly_budget` and `max_calls_per_day` count at once, for the work in progress too. Your answers go where each setting belongs in the file, with its comment, and your own comments are kept. Settings you've left alone are there too, commented out at their default: remove the `#` in front of one to change it. To write the file by hand, copy `src/rolecrawl/config.example.toml` there and replace everything in [square brackets].

For the setup, see the [README](../README.md#quick-start), and for what to do each day, [Daily use](daily-use.md). To change prompts and reference lists, see [Customising](customising.md).

| For | Go to |
|---|---|
| Your search | [About you](#about-you) · [Where you live and what you'll take](#where-you-live-and-what-youll-take) · [What to search for](#what-to-search-for) · [Extra sources](#extra-sources) |
| The AI and your applications | [How the AI reviews](#how-the-ai-reviews) · [Company research](#company-research) · [Drafting](#drafting) · [Checks on your CV and cover letter](#checks-on-your-cv-and-cover-letter) · [How your CV and letter look](#how-your-cv-and-letter-look) |
| Files and runs | [Files and folders](#files-and-folders) · [When it runs](#when-it-runs) · [Housekeeping](#housekeeping) · [Updating from an older version](#updating-from-an-older-version) |
| How to write the file | [The file format](#the-file-format) · [Mistakes are caught, not ignored](#mistakes-are-caught-not-ignored) · [Word lists](#word-lists) · [Company lists](#company-lists) |

<a id="the-file-format"></a>

## 📄 The file format

`config.toml` is [TOML](https://toml.io/en/), the format of Python's own `pyproject.toml`:

```toml
# A line starting with # is a comment.
applicant_name = "Alex Example"          # text goes in quotes
salary_floor = 60000                     # numbers don't
job_titles = ["software engineer*", "web developer*"]
doc_bans = [
  { pattern = "—", message = "contains an em dash" },
]
```

In VS Code, the Even Better TOML extension completes setting names and shows each one's help as you type, from `config.schema.json`.

<a id="mistakes-are-caught-not-ignored"></a>

## 🚨 Mistakes are caught, not ignored

Every run checks `config.toml` before it does anything (`settings.py`). A misspelt key, a number in quotes, a broken pattern or a placeholder left in stops the run. It lists what to fix, for example:

```
config.toml needs fixing before the pipeline can run:
  - salary_flor: not a setting; did you mean 'salary_floor'?
  - tracker_min_fit: 'medium' is not an option; did you mean 'Medium'?
Every setting is described in docs/configuration.md.
```

`./rolecrawl init` runs the same check without starting a run. Leave a setting out, or commented out, and it takes the default shown in its table.

After changing a search rule, read the next run note's "Check the rules" list.

<a id="word-lists"></a>

## 🔤 Word lists

The search rules are lists of plain words and phrases, not regular expressions:

| You write | It matches | It never matches |
|---|---|---|
| `"java"` | Java, java | JavaScript (whole words only) |
| `"back end"` | back end, back-end, backend | |
| `"next.js"` | Next.js, NextJS | |
| `"engineer*"` | engineer, engineers, engineering | |
| `"kubernetes or k8s"` | either, counted as one entry | |
| `'re:\bgo\b'` | a regular expression, for anything the rest cannot say | |

Case never matters. Write a regular expression in 'single quotes', so its backslashes are read as typed; inside "double quotes" each backslash is written twice.

<a id="about-you"></a>

## 👤 About you

| Key | Default | What it does |
|---|---|---|
| `applicant_name` | required | Your full name, as on your CV. CV and cover letter file names start with it. |
| `first_name` | first word of `applicant_name` | How the prompts address you. |
| `candidate` | required | You in one line, for the AI: "a data engineer in Lyon". |
| `field` | `software engineering` | The kind of work you do. A job whose core is something else is rated Low. |
| `outside_field` | none | Disciplines outside your field, such as "embedded" if you build websites, or "front end" if you build data pipelines. A must-have in one of them is a hard gap, and `./rolecrawl calibrate` counts how often each comes up in adverts the AI left out. It looks for the words as you wrote them, so a short entry such as "backend" counts more adverts than "backend services". |

### In your own words

These make your cover letters sound like you. Setup does not ask for them, so write them in `config.toml` yourself before your first draft. Any can stay empty.

| Key | Default | What it does |
|---|---|---|
| `elevator_pitch` | empty | Who you are in two or three sentences, as you'd say it to someone you've just met. The deep research writes letter openings in its voice. |
| `personal_values` | none | What matters to you in work, such as "mentoring" or "open source". The review and the research rate each employer against them (the `values` property), and the research looks for what a company shares with them. |
| `personal_interests` | none | Interests outside work you'd happily talk about. Used the same way, and only where there's a true connection. |
| `right_to_work` | empty | Your right to work, as your CV should say it in one line with your contact details, such as "Full right to work in the country, no sponsorship needed". Leave your nationality out. It goes on the CV, not the cover letter. A draft and `./rolecrawl check` warn when a CV has neither [these words nor a term from them](application-rules.md#what-the-checks-test). Empty turns that check off. |

<a id="where-you-live-and-what-youll-take"></a>

## 📍 Where you live and what you'll take

| Key | Default | What it does |
|---|---|---|
| `country` | `United Kingdom` | Where you live. It sets which places count as reachable, the job feeds' country filters and the usual currency. `./rolecrawl init` asks for it, and offers the country of your computer's time zone if it is one of these. The default is a project choice, and applies only with `init --defaults` or when the setting is missing. With the wrong country, adverts you could take are dropped, and ones you could not are kept. The countries known are in `data/places.toml` (inside `src/rolecrawl/`); [Customising](customising.md) says how to add one. |
| `home` | empty | Where you live, as a town or area, such as `"Lyon"`. When you take hybrid or on-site work, setup puts the first of your `commutable` towns here. |
| `work_setup` | `["remote"]` | The kinds of work you'd take: any of `"remote"`, `"hybrid"` and `"on-site"`. |
| `commutable` | none | A word list of places you could reach for office days, such as `["Lyon", "Grenoble"]`. Needed for hybrid or on-site: those roles pass only when their location names one of these. A country puts every office in it within reach. One name of a town stands for the others `data/places.toml` lists, such as Bengaluru for Bangalore. For a suburb or any other name, add it here. |
| `office_days_max` | `5` | For hybrid roles, the most office days a week you'd do, 1 to 5. A hybrid advert that asks for more ("3 days a week in the office") is dropped, and the AI is told the limit. |
| `currency` | your country's own | The currency for pay, such as `GBP` or `EUR`. |
| `salary_floor` | `0` (no floor) | Drops adverts whose stated pay tops out below this, a year, in your currency. Adverts with no pay pass. A figure that names no year is read as one only when it is worth 15,000 to 750,000 US dollars. In rupees that starts at ₹3 lakh. The lower end is about PLN 62,000 in Poland. Pay by the hour, day or month is under the floor only when [a full year of it](how-it-works.md#2-filter) is. A part-time salary given "pro rata" is compared as it is written, for full-time hours. Foreign pay is converted at rough built-in rates. |
| `fx_to_usd` | built in | Overrides for those rates, in US dollars per unit: `{ GBP = 1.27 }`. |
| `employment_types` | `["permanent"]` | The kinds of employment you'd take: any of `"permanent"`, `"fixed-term"`, `"contract"`, `"part-time"` and `"internship"`. An advert whose job board field or text surely names a kind, and none of yours, is dropped. Its title is not read for this. A doubtful one passes, and so does one that names none: the AI decides. `"contract"` covers freelance work, and `"fixed-term"` covers temporary work. With `"contract"` and no `"fixed-term"`, a fixed-term role passes, and the AI decides. `"part-time"` says the hours, so it needs a kind of contract beside it. |
| `employment` | empty | Anything else about employment terms, in words, for the AI, such as "at least 30 hours a week". The AI is given your `employment_types` first, then these words. A file with no `employment_types` sends these words alone. |
| `locations_ok`, `locations_blocked` | worked out from `country` | Places that count as reachable, and places that rule an advert out when they're the only ones named. Each replaces the built-in list; it does not add to it. With `locations_ok = ["Galway", "Remote"]`, "Remote" still passes. "Remote, Ireland" and "Dublin (Remote)" are dropped, and so is every other place you leave out. Leave them empty unless you want exactly that. With no list of yours, a town rolecrawl does not know goes on to the review with a doubt. |

<a id="what-to-search-for"></a>

## 🔎 What to search for

| Key | Default | What it does |
|---|---|---|
| `job_titles` | required | A title must contain one of these to be considered. The words of a two- or three-word entry are found in any order, with up to one other word between them. An entry that starts `re:` is read as written. |
| `title_exclude` | none | A title containing any of these is dropped, such as "lead" or "junior". For contract work, internships and so on, use `employment_types`. |
| `core_titles` | none | Titles that plainly name your speciality. These only get `core_title_exclude`, so "Frontend Platform Engineer" survives "platform". |
| `core_title_exclude` | none | The narrower exclusions for `core_titles`. |
| `search_terms` | required | What job feeds and search sites are asked for. Your job titles are a good start. |
| `advert_must_mention` | none | Every advert over 300 characters must mention one of these, such as your main language. Empty means no check. |
| `boost_keywords` | none | Adverts mentioning more of these are reviewed first. Each entry counts once. |
| `off_stack_must_haves` | none | Skills you lack. These are matched exactly, capitals included, so "Go" is never found in "go deep". |
| `max_off_stack_terms` | `1` | How many of those an advert's requirements may name before it's dropped. Only requirement lines count, not nice-to-haves. |
| `max_age_days` | `180` | Adverts open longer than this go to the back of the review queue. |
| `never` | none | Kinds of role the AI must always leave out, in words. |

An entry in `title_exclude`, `core_title_exclude` or `never` can go against `employment_types`, such as `contract*` when you accept contract work. The entry still applies. Each command says which setting holds it, and `./rolecrawl init` offers to take it out when it says nothing else. Words in `employment` that disagree with the list are named too: "permanent only" when you accept contract work, or "permanent or contract" when the list leaves it out.

<a id="how-the-ai-reviews"></a>
<a id="how-claude-reviews"></a>

## 🤖 How the AI reviews

| Key | Default | What it does |
|---|---|---|
| `strengths` | empty | Your proven strengths. High fit means the core of the job is these. While it is empty, your `job_titles` stand in. `./rolecrawl init --only skills` asks for them. |
| `adjacent_stack` | none | Tools close to your stack. Requiring one is a soft gap (Medium), not a hard one. |
| `mission_rule` | mission only breaks ties | How much the company's mission and values count. |
| `ai_provider` | `claude-code` | The AI that does the work. `claude-code` runs `claude -p` on your Claude plan, with no key. [The key file](reference.md#the-key-file) says when another account can still be billed. `anthropic` is Claude paid by use, with a key: [Switch to another AI](operations.md#switch-to-another-ai). [Choosing an AI](choosing-an-ai.md) has every other name it takes, models on your own computer included. |
| `claude_backend` | none | The older name of `ai_provider`. A file that has only this one works as it always did: `api` here is `anthropic` there. When the two differ, `ai_provider` counts, and each command says so once. |
| `ai_url` | the AI's own | Where the AI answers, for one that runs on your own computer or network. Neither AI above takes one, so a file that sets it stops with a message. It starts with `https://`. `http://` is only for an address on this computer or your own network, as your evidence would cross the internet unencrypted. |
| `review_model` | rolecrawl's choice | The model, by the name its maker gives it, or for Claude also `sonnet`, `opus` or `haiku`. Empty means the one rolecrawl picked for your AI, which is `sonnet` for Claude. A name that belongs to another AI stops with a message, but only once `ai_provider` is set. |
| `review_effort` | model default | How much the AI thinks: `low`, `medium`, `high`, `xhigh` or `max`. More thinking costs more, and not every model takes every one. Claude Code ignores it. |
| `max_reviews_per_run` | `100` | Reviews in one run, about 5 minutes. Adverts over the cap are reviewed first next time. |
| `tracker_min_fit` | `Medium` | The lowest skills fit added to the tracker: `High` or `Medium`. |
| `monthly_budget` | `0` (no limit) | For an AI paid by use, such as `anthropic`: US dollars a month at which every call to it stops. A run that reaches it ends with a message, and calls start again next month. A first figure to try is `20`: see [What the API costs](how-it-works.md#what-the-api-costs). |
| `max_calls_per_day` | `400` | Calls to the AI in one day, whichever it is, at which every call stops until midnight, local time. A review, a light research, each of a deep research's two steps and each part of a draft count one each. A second try, after an answer that cannot be used, counts too. A full run makes about 110, and a draft at most 14. `0` means no limit. `./rolecrawl init` asks for it, as the right number depends on your plan and your other use of it. See [Spend](how-it-works.md#spend). |

<a id="company-research"></a>

## 🏢 Company research

| Key | Default | What it does |
|---|---|---|
| `max_research_per_run` | `10` | New roles that get light company research in one run. |
| `research_minutes` | `12` | Time allowed for that research. |
| `research_provider` | `ai_provider` | The AI that researches companies on the web, by the names `ai_provider` takes. It is never sent your evidence: [the writing step of deep research](how-it-works.md#company-research) goes to the AI that drafts. |
| `research_model`, `research_effort` | review's | The model for research, and how much it thinks, as in `review_effort`. When `research_provider` is another AI than the review's, an empty `research_model` means rolecrawl's choice for that AI. |

<a id="drafting"></a>

## 📝 Drafting

| Key | Default | What it does |
|---|---|---|
| `draft_provider` | `ai_provider` | The AI that writes your CVs, your cover letters and your notes on a role, by the names `ai_provider` takes. It is sent your evidence, and it also does the last reading of what it wrote. |
| `draft_model`, `draft_effort` | review's | The model for drafting CVs and cover letters, and how much it thinks, as in `review_effort`. When `draft_provider` is another AI than the review's, an empty `draft_model` means rolecrawl's choice for that AI. |
| `writing_guides` | none | Files that say how you write: a voice profile, samples of your own writing, your rules. The AI is given all of them with every draft, so they count for more than anything else in how a letter sounds. Paths can start with `~`. |
| `draft_workers` | `3` | Roles drafted at the same time when you move several cards to To draft. The others wait there. |

<a id="files-and-folders"></a>

## 📁 Files and folders

| Key | Default | What it does |
|---|---|---|
| `vault` | required | Your Obsidian vault, or any folder for the notes. |
| `tracker_folder` | `Job search` | The tracker's folder inside the vault. When this is not set and the vault has a `Job Scout` folder, the default of older versions, that one is used. It holds the tracker, `Roles/`, `Archive/` and `Runs/`. Separate folders with `/`, as Obsidian does. On Windows a `\` separates them too; on Linux and macOS it is part of a folder's name. |
| `evidence_file` | required | `Evidence.md`: what the AI checks your skills against, and what the claim check trusts. `./rolecrawl init --from <your CV>` starts it from your CV. |
| `master_cv` | none | Your full master CV as an HTML file, which tailored CVs start from. Drafting needs it. The claim check trusts what's in it. Give its `<html>` tag the language it is in, such as `lang="de"`: [the check reads numbers by it](application-rules.md#the-claim-check). |
| `secrets_file` | none | A private TOML file of values kept out of your HTML, such as `password = "..."`. When a PDF is made, each `[password]` in the HTML becomes that value, in the PDF only. One of your own files must ask for it ([What a draft may hold](applications.md#what-a-draft-may-hold)). Keep it readable by you alone: `chmod 600` on Linux and macOS, your own profile's folders on Windows. |
| `documents_url` | none | The web address `documents_dir` is served at, when it's on a server with a web server in front of it. Each role's `Application` note then links its documents there, so any of your devices can open them. See [Running on a server](deployment.md#documents). |
| `tracker_csv_file` | none | A CSV copy of every role, for a spreadsheet, such as `~/Documents/roles.csv`. Each run rewrites it from the vault, after the run note and the documents lists. It must be a full path to a name ending in `.csv`, outside rolecrawl's own folder. `./rolecrawl init` does not ask for it. See [Export your roles to a spreadsheet](operations.md#export-your-roles-to-a-spreadsheet). |
| `documents_dir` | none | A folder outside the vault for tailored CVs, cover letters and form answers, one folder per role, named like the role's folder in the vault. Leave it empty to keep them in each role's own folder in the vault, where they sync to your other devices. |

Paths can start with `~` for your home folder.

<a id="when-it-runs"></a>

## ⏰ When it runs

| Key | Default | What it does |
|---|---|---|
| `run_days` | `daily` | `daily`, `weekdays`, or a list such as `["Mon", "Thu"]`. With one day in it, rolecrawl says so once, because setup used to read "Monday to Friday" as Monday alone. |
| `run_times` | `["07:00"]` | Times of day, 24-hour. Several mean several runs a day, each with [its own run note](daily-use.md#the-run-note). |
| `discover_every_days` | `1` | Look for new companies at the start of a run every this many days. `0` turns discovery off. |

After changing `run_days` or `run_times` on Linux, run `./rolecrawl schedule`, which gives the timer the new times. On macOS, on Windows and in a container the watcher starts the runs, and uses the new times itself. A new time that has already passed today counts from its next day, so a change never starts a run. A run that was due before the change is still made.

<a id="checks-on-your-cv-and-cover-letter"></a>

## ✅ Checks on your CV and cover letter

| Key | Default | What it does |
|---|---|---|
| `cv_pages`, `letter_pages` | `2`, `1` | The most pages each document may have. A shorter one passes. So a short career can have a CV of one page. |
| `locale` | `en-GB` | Your language and spelling, such as `en-GB` or `en-US`. The review, the company research and the cover letter are written in the language it names, such as British English. A tailored CV keeps the master CV's language. The cover letter prose check uses it too, and the claim check reads a letter's numbers by it. The names are under `[languages]` in `data/places.toml`. A code missing there is sent as its language and the code, such as "English (en-ZA)". |
| `prose_check` | none | Optional: the path to `prose-check.mjs`, a script that looks for signs of AI writing and wrong spelling in the cover letter. It comes with [technical-storyteller](https://github.com/sgarciagallego/agent-skills/tree/main/plugins/technical-storyteller), a plugin by rolecrawl's author. Its page says how to install it, and it needs Node.js. Left empty, the copy Claude Code has installed is used. With no copy, the check is skipped. |
| `signature_phrases` | none | Phrases you use on purpose, so the prose check leaves them alone. |
| `doc_bans` | none | Things a CV or letter must never contain. The company and job title above a letter's greeting are not read, as the advert chose those words. The file `./rolecrawl init` writes for you starts with one: a `[TODO` left in. |
| `claim_rules` | none | Claims a CV or letter must never make. |

Each `doc_bans` or `claim_rules` entry has a `message` and either `words` (a word list) or `pattern` (a regular expression):

```toml
claim_rules = [
  { words = ["Kubernetes"], message = "names Kubernetes, which you've only tried", skip_if_gap = true },
  { pattern = "—", message = "contains an em dash" },
]
```

Optional fields:

- `level = "warn"` makes it a warning to reread instead of a failure.
- `skip_if_gap = true` allows it in a sentence that admits a gap ("I haven't used Kubernetes").
- `in = "CV"` or `in = "Cover letter"` checks one document only (`doc_bans`).
- `unless` is a regular expression that excuses the sentence.

<a id="how-your-cv-and-letter-look"></a>

## 🎨 How your CV and letter look

These shape your CV and your letters together. Each has a default that works, so you can leave them all out. [Your CV in your own look](your-cv.md) shows how to use them.

| Key | Default | What it does |
|---|---|---|
| `theme` | `clear` | `clear`, `classic` or `banner`. |
| `accent` | the theme's | Your colour, for headings and lines, such as `"#1F5673"`. One too pale to read as text is made darker for text alone. |
| `heading_font`, `body_font` | the theme's | The font of your name and the headings, and that of everything else. It is looked for in `fonts/` beside your master CV, then among the two that ship, Public Sans and Newsreader. Then it is looked for on the computer. |
| `text_size` | `10.5` | The size of the text in points: `10`, `10.5`, `11`, `11.5` or `12`. A letter's text starts at 11. Either can become half a point smaller [to fit its pages](application-rules.md#when-a-document-runs-over). |
| `spacing` | `normal` | How close lines and sections stand: `compact`, `normal` or `roomy`. |
| `paper` | `auto` | `A4` or `letter`. `auto` is US Letter when your `country` is the United States or Canada, and A4 anywhere else. |
| `logo`, `photo` | none | An image for the top of both documents: an SVG, PNG, JPEG or WebP file in your master CV's folder. |
| `letter_parts` | `["date", "company"]` | What stands above a letter's greeting: any of `date`, `company` and `subject`, which is the job's title. |

A master CV with styles of its own keeps them:

- While none of these is in `config.toml`, nothing about it changes.
- `theme`, `text_size`, `spacing` and `paper` do nothing for it. A draft names any that you have set.
- `accent` and the fonts reach it as CSS variables, for its styles to use ([Write your own CSS](your-cv.md#write-your-own-css)).
- `logo`, `photo` and `letter_parts` work, each once you set it.

<a id="extra-sources"></a>

## 📡 Extra sources

`watchlist` lists companies to check every run, whatever careers site they use:

```toml
watchlist = [
  { name = "Example Ltd", careers_url = "https://example.com/careers" },
]
```

A `careers_url` on a supported ATS (the software an employer takes applications with) is read as that job board. They are Ashby, Greenhouse, Lever, Workable, Recruitee, Pinpoint, Personio, HiBob, Workday, SmartRecruiters, Teamtailor and Breezy. A SmartRecruiters or Pinpoint job board is skipped while its robots.txt turns readers away. Any other page is read for schema.org `JobPosting` markup. If a company's page has neither, its jobs are out of the pipeline's sight. A `careers_url` on LinkedIn, Indeed, Glassdoor or Levels.fyi is skipped with a warning, as rolecrawl never reads those sites.

`manual_check` lists careers pages the pipeline cannot read. The run note links them every day so they're checked on purpose:

```toml
manual_check = [
  { name = "Example Ltd", url = "https://example.com/jobs", note = "search for your title" },
]
```

<a id="housekeeping"></a>

## 🧹 Housekeeping

| Key | Default | What it does |
|---|---|---|
| `notify_url` | none | A web address that is sent each alert as JSON: `{"title": "...", "message": "...", "text": "..."}`. It works with Home Assistant webhooks, ntfy and chat webhooks in the Slack style: [recipes](alerts.md). The address is the only secret, so keep `config.toml` private. |
| `notify_about` | `["problems", "new roles", "drafts"]` | Which alerts you want, at `notify_url` and on the desktop. `"problems"` is a run or a draft that failed, or work that waits. `"new roles"` is the end of a run, and `"drafts"` a draft that is ready to read. `[]` means no alert at all, so nothing tells you that a run stopped. On Linux, systemd still shows its own notice when a scheduled run fails. `heartbeat_url` is not affected. |
| `heartbeat_url` | none | A monitoring address fetched after each run that finishes, with `/fail` added after one that stops. With a service such as Healthchecks.io, you're told when the runs themselves stop. |
| `keep_run_files_days` | `7` | Days to keep each run's raw adverts and discards. The AI's verdicts are kept for calibration. |
| `keep_binned_days` | `30` | Days that what rolecrawl takes away, such as an earlier draft, waits in [the bin](applications.md#the-bin) before it is deleted for good. `0` keeps everything until you delete it yourself. |

<a id="updating-from-an-older-version"></a>

## 🔄 Updating from an older version

Version 1 kept its settings in `config.json`. A run stops if it finds that file, and `./rolecrawl init` moves them across. [Upgrading from an older version](operations.md#upgrading-from-an-older-version) lists each change.

<a id="company-lists"></a>

## 📇 Company lists

The company job boards each run reads in full, as `{"ats": "ashby", "slug": "example"}`, come from two files. They're JSON because the pipeline writes them, not people:

- `data/companies.json`, inside `src/rolecrawl/`, ships with the code: a starting list of public job boards that's the same for everyone. Runs never change it.
- `companies.json` in your data folder (`~/.local/share/rolecrawl/`, or `%LOCALAPPDATA%\rolecrawl\data\` on Windows) is yours, outside the project. Discovery and direct checks add the job boards they find for your job titles here, and you can add a job board by hand. A job board in both is read once.

The slug is the part of the careers URL after `jobs.ashbyhq.com/`, `boards.greenhouse.io/`, `jobs.lever.co/` or `apply.workable.com/`, or before `.pinpointhq.com`, `.jobs.personio.de`, `.teamtailor.com`, `.breezy.hr` or `.recruitee.com`. A Workday slug is `tenant/wdN/site`, from `tenant.wdN.myworkdayjobs.com/site`.

A slug becomes part of the job board's address, so it may hold only the characters that platform's addresses use:

| Platform | A slug may hold |
|---|---|
| Ashby, Greenhouse, Lever, Workable, SmartRecruiters | Letters, digits, `-`, `_` and `.`, starting with a letter or a digit |
| Pinpoint, Personio, Recruitee, Teamtailor, Breezy, HiBob | Letters, digits and `-`, up to 63 characters, with no `-` at either end |
| Workday | `tenant/wdN/site`: the tenant as for Pinpoint, `wd` and a number, then letters, digits, `-` and `_` |

A job board whose slug holds anything else is skipped, with a warning in the run's log. The run note lists it under Sources as giving no answer, until you correct or remove it. Discovery and `rolecrawl add` never add such a job board to your list.

---

**Next:** [Customising](customising.md) · [All guides](README.md)
