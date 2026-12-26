<!-- Diátaxis: reference -->
[Guides](README.md) › [Keep it running](README.md#keep-it-running) · Go to the part you need

# Fixing problems

Most messages say what to do, so this page has only what needs more room than a message. Search it for two or three words of what you see, with `Ctrl+F`, or `Cmd+F` on a Mac. A "…" stands for a name, a number or a file.

`config.toml` has your settings, and [Your files](your-files.md#open-your-settings) says how to open it.

| It is about | Go to |
|---|---|
| You cannot tell | [Start here](#start-here) |
| Setup or settings | [Command not found](#your-terminal-cannot-find-rolecrawl) · [Setup asks again](#setup-keeps-asking-the-same-question) · [Settings and files](#settings-and-files) |
| The AI | [Signed out, or no answer](#the-ai-is-signed-out-or-cannot-be-reached) · [Other messages](#other-messages-about-the-ai) |
| A run | [No advert](#no-advert-came-in) · [No new role](#a-run-added-no-roles-or-not-the-one-you-expected) · [No run](#the-daily-run-did-not-happen) · [The schedule](#the-schedule) · [Lines in the log](#lines-in-the-log-that-need-nothing) |
| The board | [It is empty](#the-board-is-empty) · [A card does nothing](#you-moved-a-card-and-nothing-happened) · [Other cards](#other-problems-with-cards) · [Adding an advert](#adding-an-advert) |
| A CV or a letter | [No PDF](#no-pdf-was-made) · [Draft failed](#a-card-is-in-draft-failed) · [What the checks say](#what-the-checks-say) |
| None of these | [Report a problem](#report-a-problem) |

<a id="the-likeliest-problems"></a>
<a id="start-here"></a>

## 🧭 Start here

1. **Read the last message to its end.** It names the setting, the file or the command to look at.
2. **If there was no message, run `rolecrawl status`.** It says what needs you, and how to put it right.
3. **If nothing needs you, read the end of the logs.** `pipeline.log` is about runs, and `watch.log` about cards you moved.
4. **Try each part of your setup with `rolecrawl doctor`.** It changes nothing, and names what puts right each part that does not work.

An advert, a role or a draft is not lost when something stops. The next run does what was left, or the watcher does it once you move the card again. On your phone, `Status.md` beside the tracker says the same as `rolecrawl status`.

### Read the end of a log

On Linux and macOS:

```sh
tail -50 ~/.local/state/rolecrawl/logs/pipeline.log
tail -50 ~/.local/state/rolecrawl/logs/watch.log
```

On Windows, in PowerShell:

```powershell
Get-Content -Tail 50 $env:LOCALAPPDATA\rolecrawl\state\logs\pipeline.log
Get-Content -Tail 50 $env:LOCALAPPDATA\rolecrawl\state\logs\watch.log
```

<a id="setup-and-settings"></a>

## 🔧 Setup and settings

### Your terminal cannot find rolecrawl

The message is "command not found", or on Windows "not recognized".

1. Run `uv tool update-shell`. With pipx, run `pipx ensurepath`.
2. Close the terminal and open a new one.

In a clone, type `./rolecrawl` in its folder, or `python rolecrawl` on Windows. If `python` opens the Microsoft Store there, type `py rolecrawl`.

### Setup keeps asking the same question

It could not read all of your answer, and the line above the question says why.

- **A salary** is for a year, such as `60000`, `60k` or `3.5 LPA`. The lowest figure of a range counts.
- **A folder** is a full path, or one that is already in your home folder, such as `Documents/Notes`.

You can stop with `Ctrl+C`, as your answers are kept and `rolecrawl init` goes on from there. To start afresh, delete `init_answers.json` in [your state folder](files.md#history-and-logs) first.

<a id="settings-and-files"></a>

### Settings and files

| What you see | What to do |
|---|---|
| "config.toml needs fixing", in a log or an alert | Run `rolecrawl init` at a terminal, which says what is wrong. Until then, the watcher keeps your earlier settings |
| "…: not a setting", for one you never misspelt | A newer version wrote the file. [Upgrade rolecrawl](upgrading.md#upgrade), or [go back to an older version](upgrading.md#go-back-to-an-older-version) properly |
| "… cannot be written to, so rolecrawl cannot save there" | A command run with `sudo` may have taken the folder. `ls -ld` on it shows who owns it |
| "…/env: rolecrawl skipped line …" | Write that line of [the key file](files.md#the-key-file) as `OPENAI_API_KEY=<your key>`, with no `export` before it |
| "…/env could not be read as UTF-8 text" | Save the key file again as UTF-8, readable by you alone |
| "… uses …, which are missing from [placeholders]", or "lists …, which the code never fills in" | Your own copy of a prompt has a mistake. See [Prompts](customising.md#prompts) |
| "Left out …: its Index note could not be read", or "left … out of the CSV copy" | Open that role's `Index` in Obsidian and save it again. The other roles were exported |
| "… is not UTF-8 text, so links in it were left as they are" | Save that note again as UTF-8, then correct its links to renamed roles by hand |
| "A note could not be finished", in an alert | You changed the note while rolecrawl was stopped. Copy what is missing from the file that the alert names |

<a id="the-ai"></a>

## 🤖 The AI

### The AI is signed out, or cannot be reached

The message names your AI assistant, and says how to sign in or where to look. On a plan, sign in again on the computer where rolecrawl runs, with `claude` for Claude Code or `codex login` for Codex.

- **At a usage limit,** wait. Nothing needs starting again.
- **When a scheduled run has no key,** put it in [the key file](files.md#the-key-file). A run never sees the keys that your shell sets.
- **When a scheduled run cannot find the AI's program,** put the program in a folder where [your system looks](#where-a-scheduled-run-looks).

Cards wait in To add and To draft meanwhile. rolecrawl asks the AI a short question every 30 minutes and goes on once it answers, and the next run covers the same adverts.

### Where a scheduled run looks

A scheduled run does not read your shell's `PATH`, so it can miss a program that your terminal finds.

- **On Linux,** it looks in the folders that `systemctl --user show-environment` prints after `PATH=`.
- **On macOS,** it looks in [a fixed list of folders](operations.md#schedule-it-on-macos).

### Today's limit of calls is reached

Calls start again at midnight. An ordinary day stays far below the limit, so look in To add and To draft first, for a flood of cards. If your days are that busy, raise `max_calls_per_day` in `config.toml`.

### Other messages about the AI

| What you see | What to do |
|---|---|
| "… declined to answer this one", "stopped before it finished", "took too long to answer" or "did not have the form rolecrawl asked for" | Nothing else failed, and the next run asks again. For a draft, move the card back into **To draft** |
| "… reported an error that rolecrawl does not know" | Read `ai-error.log`, in the [logs folder](files.md#logs). If it goes on, [report it](#report-a-problem) |
| "None of the … adverts could be reviewed" | The message says why. The error itself is in the day's file in `reviews/`, in your [data folder](files.md#what-is-worth-a-backup) |
| "Your Claude plan does not include this model without usage credits" | Take `[1m]` off the model's name in `config.toml`, if it is there. Otherwise do what the message says |
| "… never said what a question cost", in the log | Look at the true amount on the AI's own page. The month's total here can be too low |

An advert that the AI has declined twice is [not asked about again](development/pipeline.md#when-a-review-fails). `ai-error.log` can quote what the AI was sent, so take out what is personal before you show it to anyone. [Choosing an AI](choosing-an-ai.md) has the set-up of each one.

<a id="runs"></a>

## 📅 Runs

### No advert came in

The message starts "No network", "No advert came in" or "Only … adverts came in", and nothing was changed.

1. Open any web page. If it does not load, your computer is offline.
2. If it does load, a firewall, a VPN or a DNS filter may block the job boards. Turn it off, or try another network.
3. Run it again, or leave it to the next run.

When the message says that the job boards and feeds were reached, refused to answer or asked rolecrawl to wait, your network is fine. Try again later, or at the time that it names. You can also look for more companies with `rolecrawl discover`.

### A run added no roles, or not the one you expected

For one role, run `rolecrawl why "<company>"`, or give it the advert's link. It says what left the advert out, whether that was a rule or the AI, and how to let it through.

When it knows nothing of the advert, rolecrawl may not read that employer yet. [Add the company](what-it-looks-for.md#a-company-or-a-careers-page), or [add the advert](add-an-advert.md#from-the-command-line).

For the whole run, open the newest note in `Runs`, beside the tracker, and look in this order:

1. **Worth knowing:** some adverts could not be reviewed, and the next run tries again. Others fit on paper but lean on gaps.
2. **Turned down by the AI:** the AI read it, and says why it was left out.
3. **Kept out by your rules:** your rules dropped a role with a title like yours. Each line names the settings to change.

You can also have [an advert reviewed again](add-an-advert.md#review-a-role-again) that a run left out.

### The daily run did not happen

1. Run `rolecrawl status`. If the last run stopped, it says why.
2. Run `rolecrawl schedule --show`. If nothing is scheduled, run `rolecrawl schedule`.
3. If the computer was off or asleep, the run starts once it wakes. On macOS and Windows, that is on the same day only.
4. If none of these explains it, the run was cut off. Read the end of `pipeline.log`.

A run that added no role sends nothing to your phone, so silence can be good news.

<a id="the-schedule"></a>

### The schedule

| What you see | What to do |
|---|---|
| "systemd did not answer", or "Failed to connect to … bus" | Run the command from a terminal where you logged in as yourself, never under `su`, `sudo` or cron |
| The timer is installed but not started | Run `rolecrawl schedule` again, and read what systemd answers. No run starts until then |
| "Scheduled runs are paused", on macOS or Windows | Stop the watcher that you started yourself, then run `rolecrawl schedule` |
| "Scheduled runs are paused", in a container | [Resume the daily runs](deployment.md#pause-the-daily-runs) |
| "Task Scheduler did not register rolecrawl\watch" | Run `rolecrawl schedule` again, from a terminal you opened in your own account. Nothing was changed |
| "A run started at … is still going, so no other run can start" | Wait while `pipeline.log` grows. If it has stopped, end the process that the message names, or restart the container |
| "Another part of rolecrawl … kept its shared files busy", again and again | Look for a run that hangs, with `pgrep -af rolecrawl`, or `Get-Process python*` in PowerShell. Keep the state folder off network drives |

<a id="lines-in-the-log-that-need-nothing"></a>

### Lines in the log that need nothing

rolecrawl carries on by itself after each of these:

| The line | Why |
|---|---|
| "asked for fewer requests, so it is left alone for now" | A site was busy. It is asked again, in this run or the next, once its time is over |
| "Refused to connect to …", "Refused a redirect from …" or "A redirect from … leads to …" | A site led to a place rolecrawl never goes, such as an address on your own network |
| "Stopped reading …" | An answer was too large or too slow. If every site is slow, check your own connection |
| "could not be deleted from the bin today", "stays in the bin until it is downloaded" or "the bin was not emptied today" | It is tried again the next day |
| "cannot write watch.alive", "cannot write Status.md", "cannot fill in the day you applied" or "cannot mark the documents" | The end of the line says why. When it is a full disk, free some space |

Two others are worth a look when they last for days:

- **"left out … advert from …" or "could not read …":** the site's answers have changed, so [report it](#report-a-problem) with that line.
- **A source that returns nothing,** under "Sources" in the run note: the company may have [moved to another job board](what-it-looks-for.md#a-company-or-a-careers-page).

<a id="cards-and-the-board"></a>

## 🃏 Cards and the board

### The board is empty

- **No run has added a job yet:** find out [why it added none](#a-run-added-no-roles-or-not-the-one-you-expected), or start one with `rolecrawl run`.
- **You see a list of files:** open `Tracker.base`, in the folder `Job search`, and choose its **Pipeline** view. It needs Obsidian 1.14 or later.
- **You renamed the tracker's folder, or one above it:** see [Rename or move the tracker folder](operations.md#rename-or-move-the-tracker-folder).
- **Obsidian has another folder open:** open the vault that `vault` names in `config.toml`.
- **The cards are there without colours:** turn the `job-tracker` CSS snippet off and on, in Obsidian's Appearance settings.

A run that found the vault's drive missing made a new tracker folder in its place, in older versions of rolecrawl. Disconnect the drive, and look in the folder it is mounted on. Move each role's folder into your vault's `Roles/`, then delete the tracker folder left there.

### You moved a card, and nothing happened

The watcher acts on your cards. `rolecrawl schedule --show` says whether it is at work, and `rolecrawl schedule` starts it.

- **"The watcher is not answering":** the end of `watch.log` says why. If it does not, look at the free disk space, which can keep that line out.
- **The card went back by itself:** the AI [cannot be reached](#the-ai-is-signed-out-or-cannot-be-reached), or the vault was away for a moment.
- **You added the card yourself:** the watcher waits until nobody has changed it for 30 seconds.
- **The plus on To add makes a card that never appears:** run `rolecrawl tracker`, and open the tracker again.
- **You moved it on another device:** let that device sync first.

### A company was not researched again

You moved a card into **To add**, and an alert says that its advert may have closed. Open the advert's page in your browser:

- **The advert is gone:** the role keeps the research it had, and there is nothing to do.
- **The advert is there:** try again later. If that fails too, set `source` to `pasted` in the role's `Ad` note, whose text then counts.
- **It is another advert:** correct `advert` in the role's `Index`.

### Other problems with cards

| What you see | What to do |
|---|---|
| A card is in Add failed | Read `why_failed` on the card and put that right. Then move the card back into **To add** |
| A card stays in Adding, or waits in To draft after you moved it into **To add** | Give it a few minutes, as its company is being researched |
| A card stays in Not applying, on Windows | Close the role's open files, such as its PDF. If that fails, check the folder's permissions, or restart the computer |
| You moved a card to Not applying by mistake | Run `rolecrawl restore "<Company>"` |
| You moved a card back by mistake, and its CV and letter are gone | [Take them out of the bin](undo.md#putting-something-back), then move the card to Ready to apply |
| You moved a card back, and its CV and letter are still there | See [When a card moves back and nothing goes](undo.md#when-a-card-moves-back-and-nothing-goes) |
| "….html changed after you moved the card back", in the Log | rolecrawl kept your changes. [Have the draft taken away](undo.md#when-a-card-moves-back-and-nothing-goes) if you do not want it |
| "… was moved or archived while …" | Bring the role back with `rolecrawl restore "<Company>"`, and run the command again |
| A card in Applied has no date | Type it in `applied`. [When the date stays empty](board-reference.md#when-the-date-stays-empty) says why |
| A role's `Application` note lists none of its documents | Run `rolecrawl check "<Company>"`. If you set `documents_dir`, the role's folder there needs its name from the vault |
| A Shortlisted card shows neither "Add motivation" nor what you typed | [Get the newer tracker views](upgrading.md#get-the-newer-tracker-views) |
| An older role has no `motivation` line | Type in its Motivation cell in the **Open roles** table, or add a property called `motivation` to its `Index` |
| Cards set to Added stay in `Roles/` | Delete them. An older version left them there, or [you changed the card](development/board-and-watcher.md#a-card-once-its-role-is-there) |
| Obsidian does not offer every status when you type one | Run `rolecrawl init`, and say yes to adding [`Status values.md`](files.md#in-your-vault) |
| `status` shows as a list, or a table says `Cannot find function "lower" on type List` | On that device, [make `status` text](vault-sync.md#a-device-that-gets-no-obsidian-folder). If Obsidian asks "Display as text?", choose **Update** |
| A card with two statuses is on no column | Open its `Index`, and remove the status you do not mean |
| A card shows under Generate, outside the columns | Let every device sync. One of them has the board from before version 5.0.0 |

<a id="adding-an-advert"></a>

## 📥 Adding an advert

### rolecrawl cannot read the page

Open the page in your browser. If the advert is there, give rolecrawl its text:

- **On a card:** paste the text below its properties, and move the card back into **To add**.
- **On the command line:** save the text to a file, with the job's title on the first line, and give the file with `--text`.

When the message is "to a site rolecrawl never reads", do the same. LinkedIn, Indeed, Glassdoor and Levels.fyi ban automated reading.

### Other messages about an advert

| What you see | What to do |
|---|---|
| "The tracker has a role with this link already", and yours is another advert on that page | Put `#` and a word after the page's link, such as `https://example.com/careers#designer` |
| "a run would have left … out" | The role was added anyway, unless you used `--dry-run`. For runs to keep such roles, change the settings it names |

<a id="drafts-and-their-checks"></a>

## 📝 Drafts and their checks

<a id="finding-the-browser"></a>
<a id="using-a-browser-it-cannot-find"></a>

### No PDF was made

The message is "no Chromium or Chrome found", or "no Chrome, Chromium or Edge found", and it gives a command that installs one. Run it, then move the card back into **To draft**.

If you have Chrome, Chromium or Edge already, set `CHROME_PATH` to it ([Show it another browser](install.md#show-it-another-browser)). On Ubuntu, [use Google Chrome](install.md#a-browser-on-ubuntu).

### A card is in Draft failed

Open the role's `Application` note. The box at its top says which check failed, and quotes the sentence, or why the draft stopped. In [a role from an older version](board-reference.md#roles-from-an-older-version), the end of the Log does.

The AI has already tried three times, so do one of these:

- **Correct it yourself.** Change the HTML that the note links, and save it. It is checked again, and the card moves when it passes.
- **Ask for another draft.** Say what you want under "My notes" in the role's `Index`, and move the card back into **To draft**.

<a id="what-the-log-says"></a>

### What the checks say

A line that only warns leaves the card in Ready to apply. It is under "Reread before you send".

| The line | What to do |
|---|---|
| "number … is in none of Evidence.md, the master CV or the advert" | Remove the number. If it is true, add it to `Evidence.md` with its proof, written as the draft writes it |
| "goes against a limit in your evidence" | Reword the sentence. If [your evidence](application-rules.md#the-limits-your-evidence-gives) is out of date, correct it and ask for another draft |
| "Motivation could not be read" | Write it on one line, between double quotes, and ask for another draft |
| "the reason for applying would fit another company" | Write one rough sentence of your own in [`motivation`](applications.md#say-why-you-want-the-job), and ask for another draft |
| "… pages, expected at most …" | Cut some of the HTML, or raise `cv_pages` or `letter_pages` in `config.toml` |
| "Coverage check: …" | A second reading gave no answer. Read the letter yourself, then save its HTML to run the other checks |
| `"Swift" is a tool your evidence never mentions, or an ordinary word here`, a warning | Do nothing if you meant the word. If it claims the tool, rewrite it, or add the tool to `Evidence.md` |
| "gives React … years, and your evidence …", a warning | If they are true, do nothing, or add `- React: nine years` to `Evidence.md`. If not, reword the sentence |
| "may leave out your right to work", a warning | Look for it on the CV. If it is there, copy that line into `right_to_work` word for word |
| A file "is open in another program", or "The files stayed where they were" | Close the file. After a draft, ask for another. For a card you moved, rolecrawl tries again by itself |

When your right to work is missing, add it to the contact details in your master CV, and to this CV's HTML.

When your evidence has the number in another form, such as "1,000" for "1.000", check the language. That is `lang` in your master CV's `<html>` tag, and `locale` for a letter ([The claim check](checks.md#the-claim-check)).

<a id="read-a-crash-report"></a>
<a id="report-a-problem"></a>

## 🛟 Report a problem

If nothing here helps, open an issue with the bug report form on the [issues page](https://github.com/sgarciagallego/rolecrawl/issues). Say what you typed, what you expected and what the message said, and paste what `rolecrawl doctor --report` prints. Leave out your settings, your CV and anything else personal.

When rolecrawl says "That's a bug, not something you did", it names a crash report. [Read it first](../CONTRIBUTING.md#read-a-crash-report), take out what is personal, and paste the rest in the issue.

Report a security problem privately, as [SECURITY.md](../SECURITY.md) says.

---

[All guides](README.md)
