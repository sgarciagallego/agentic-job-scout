<!-- Diátaxis: how-to -->
# Customising

The parts of rolecrawl you're most likely to want to change are plain files, not code: what Claude is asked, the lists the checks rely on, and the files copied out for you. This page says where each one is, how to change it for yourself, and how to check the change worked. For your settings, see [Configuration](configuration.md).

## What you can change

Each of these files ships inside the package: in `src/rolecrawl/` in a clone, or in Python's `site-packages` when installed with pip. Paths here are relative to that folder, and they're also the paths your own copies use. The table says what each one controls and what it's written in.

| File | What it controls | Format |
|---|---|---|
| `prompts/review.md` | How Claude rates each advert's skills fit and eligibility | Markdown with front matter |
| `prompts/research.md` | The rules for all company research: sources, citations, tone | Markdown with front matter |
| `prompts/research-deep.md` | The sections of the deep research before an application | Markdown with front matter |
| `prompts/draft-letter.md` | How a cover letter is written, and in what order | Markdown with front matter |
| `prompts/draft-cv.md` | How your master CV is tailored to a role | Markdown with front matter |
| `prompts/draft-check.md` | How a drafted letter is read against what the employer wants | Markdown with front matter |
| `data/places.toml` | Countries, regions, currencies and exchange rates | TOML |
| `data/tools.toml` | The technologies the claim check looks for in your CV and letter | TOML |
| `data/gap-labels.toml` | What `Calibration.md` counts as the gaps that keep ruling roles out | TOML |
| `data/market-pay.toml` | Which published salary page fits which job titles, for market pay estimates | TOML |
| `data/models.toml` | What each Claude model costs on the API, for `monthly_budget` | TOML |
| `templates/Evidence.md` | The `Evidence.md` that `./rolecrawl init` gives you to fill in | Markdown |
| `templates/master-cv.html` | The master CV that `./rolecrawl init` gives you to fill in, when you have none | HTML |
| `templates/job-tracker.css` | The colours of the tracker's status pills in Obsidian | CSS |

Your settings live in `config.toml`, in `~/.config/rolecrawl/`. The files the pipeline writes for you are covered in [Where your files live](#where-your-files-live). They're JSON because the pipeline writes them, so they aren't meant for editing by hand.

## Where your files live

The project folder holds only the code and the files that ship with it. Everything that's yours lives in the four folders the [XDG Base Directory specification](https://specifications.freedesktop.org/basedir-spec/latest/) sets out, so updating, re-cloning or deleting the project never touches it.

| Folder | What's in it | Back it up? |
|---|---|---|
| `~/.config/rolecrawl/` | `config.toml`, the API key file, and your copies of shipped files | Yes |
| `~/.local/share/rolecrawl/` | The job boards your runs found (`companies.json`), Claude's verdicts (`reviews/`), pay data and backups | Yes |
| `~/.local/state/rolecrawl/` | History between runs: the adverts already seen, their fingerprints, source health, and the logs (`logs/`) | Worth it: without it, every advert is reviewed again |
| `~/.cache/rolecrawl/` | Each run's raw adverts and the downloaded company registry | No: a run fetches them again |

If you set `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_STATE_HOME` or `XDG_CACHE_HOME`, the matching folder goes there instead. As the specification says, a relative path in one of these is ignored. The folders are created readable only by you. The cache folder holds a `CACHEDIR.TAG` file, which tells backup tools such as Borg, restic and GNU tar to skip it.

Before version 3 the project was called agentic-job-scout, and these four folders had that name: `~/.config/agentic-job-scout/` and so on. `./rolecrawl init` renames them, after showing you which and asking. Where a `rolecrawl` folder already exists, the files move across one by one, and any it already has stay in the old folder for you to sort out. It also replaces the old systemd timer, keeping your schedule on if it was on, and keeps a copy of any unit file you'd edited.

Older versions still kept this data in the project, in `state/` and `runs/`. `./rolecrawl init` shows where each file will go, asks, and moves them. A file it would write over stays where it is, for you to sort out. Until the move is done, every other command stops, so a run can't start again from empty folders.

## Change a file for yourself

Don't edit the shipped file. Copy it to the same path under `~/.config/rolecrawl/` (or `$XDG_CONFIG_HOME/rolecrawl/`) and edit the copy:

```sh
mkdir -p ~/.config/rolecrawl/prompts
cp src/rolecrawl/prompts/research-deep.md ~/.config/rolecrawl/prompts/
```

Your copy replaces the shipped one from the next run. Updating the code never touches it, so a `git pull` can't overwrite your changes or clash with them, even when the shipped file changes in the same places.

The catch is that you also miss any improvements to that file. After updating, compare your copy with the shipped one and bring over what you want:

```sh
diff ~/.config/rolecrawl/prompts/research-deep.md src/rolecrawl/prompts/research-deep.md
```

Delete your copy to go back to the shipped version. For a change that should reach everyone who uses the tool, edit the shipped file instead and open a pull request.

## Prompts

A prompt file starts with front matter between `+++` lines, written in TOML. It says what the prompt is for and lists its placeholders. The prompt itself follows, in Markdown:

```markdown
+++
description = "The rules for all company research, light and deep: which sources to use and how to cite them. The deep research adds prompts/research-deep.md after this."
used_by = "research.py, for the light research on each new role and for ./rolecrawl research"

[placeholders]
name = "your first name (first_name)"
candidate = "you in one line (candidate)"
+++

You research an employer for {{name}}, {{candidate}} deciding whether to apply.
```

A placeholder in double braces, such as `{{name}}`, is filled in from your settings when the prompt is sent. The front matter isn't sent to Claude.

You can reword anything in the prompt and move placeholders around. Two mistakes stop the run with a message, so Claude never gets a broken prompt:

- a placeholder in the text that isn't listed under `[placeholders]`, which is usually a typo such as `{{nmae}}`
- a placeholder listed there that the code doesn't fill in

To use a setting the prompt doesn't have yet, the code has to pass it in as well: see `review_one` in `review.py` or `ask` in `research.py`.

In `review.md`, keep the field names Claude is asked for (`skills_fit`, `decision`, `gaps` and the rest), because the code reads them from the answer in the shape `SCHEMA` in `review.py` fixes. Light research works the same way, with `LIGHT_SCHEMA` in `research.py`, and so do the drafting prompts, with the schemas at the top of `draft.py`.

In `research-deep.md`, keep the `##` headings as they are. Each is a section of a role's `Company` or `Application` note (`COMPANY_SECTIONS` and `PREPARED` in `roles.py`), and the answer is filed under the heading it comes back with. What a section should contain is yours to change.

To change how your letters sound, start with `writing_guides` in `config.toml` rather than the drafting prompts: the guides are your voice, and the prompts are the shape of a letter.

## Reference lists

The files in `data/` are TOML, with a comment above each part saying what its fields mean.

To add a country, copy an entry under `[countries]` in `data/places.toml` and change every field. Its `currency` must be a code under `[currencies]`, and its `region` a name under `[regions]`. `./rolecrawl init` lists the new country straight away.

To make the claim check aware of a tool your field uses, add it to `tools` in `data/tools.toml`, spelt the way adverts spell it.

The gap labels in `data/gap-labels.toml` are word lists, written the same way as the [word lists in your settings](configuration.md#word-lists).

## Check a change

Run the tests after editing any of these files:

```sh
python3 -m unittest
```

They check that every TOML file parses, that each country points at a real currency and region, that each currency pattern is a valid regular expression, and that every prompt fills in completely. The tests ignore your copies in `~/.config` and check the shipped files. For your own copies, run `./rolecrawl init`: it lists each one, loads your reference lists the way a run does, and checks your prompts' placeholders.

A prompt that parses can still change what Claude decides. After changing `review.md`, run the golden cases too: real adverts with known verdicts, in `tests/golden.json`, judged against the test user's evidence in `tests/evidence.md`, never your own. They take about a minute and use your Claude plan or API key:

```sh
ROLECRAWL_REVIEW=1 python3 -m unittest
```

## For contributors

Each setting is described once, in `SETTINGS` in `src/rolecrawl/settings.py`. The comments in `config.toml`, the template `config.example.toml` and the editor schema `config.schema.json` are all made from it. After adding or changing a setting, rebuild the two shipped files:

```sh
python3 scripts/build_reference.py
```

The tests fail while either file is out of date. A new setting that only the user can answer, such as their right to work, also belongs in the questions `./rolecrawl init` asks: `where_you_work`, `OWN_WORDS` or `YOUR_RULES` in `init.py`. Setup asks each of them once, for any config that doesn't have the setting yet.
