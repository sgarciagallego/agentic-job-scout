<!-- Diátaxis: how-to -->
[Guides](README.md) › [Keep it running](README.md#keep-it-running) · Go to the part you need

# Fixing problems

Most of rolecrawl's messages say what to do. This page is for when that was not enough, or when there was no message at all.

Search the page for two or three words of what you see: `Ctrl+F`, or `Cmd+F` on a Mac. A "…" here stands for a name, a number or a file.

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.

| It is about | Go to |
|---|---|
| You cannot tell | [Start here](#start-here) · [The likeliest problems](#the-likeliest-problems) |
| Setup, settings or the AI | [Settings and files](#settings-and-files) · [The AI](#the-ai) |
| A card, an advert or a draft | [Cards and the board](#cards-and-the-board) · [Adding an advert](#adding-an-advert) · [Drafts and their checks](#drafts-and-their-checks) |
| Runs and logs | [The schedule](#the-schedule) · [Lines in the log that need nothing](#lines-in-the-log-that-need-nothing) · [Read a crash report](#read-a-crash-report) |
| None of these | [Report a problem](#report-a-problem) |

<a id="start-here"></a>

## 🧭 Start here

1. **Read the last message to its end.** It names the setting, the file or the command.
2. **No message? Run `./rolecrawl status`.** It says what needs you and how to put it right, when the last run finished, and whether the watcher is at work. `Status.md`, beside the tracker in your vault, says the same on your phone.
3. **Still nothing? Read the end of the logs.** `pipeline.log` is about runs, and `watch.log` about cards you moved.

   ```sh
   tail -50 ~/.local/state/rolecrawl/logs/pipeline.log
   tail -50 ~/.local/state/rolecrawl/logs/watch.log
   ```

   On Windows, type `Get-Content -Tail 50 $env:LOCALAPPDATA\rolecrawl\state\logs\pipeline.log` in PowerShell, and the same for `watch.log`.
4. **Check your setup.** `./rolecrawl init` checks your settings, tools and folders again. It asks before it changes anything.

An advert, a role or a draft is not lost when something stops. What was not finished is done again by the next run, or once you move the card again.

<a id="the-likeliest-problems"></a>

## 🚑 The likeliest problems

In the order you would meet them:

1. [Your terminal cannot find rolecrawl](#your-terminal-cannot-find-rolecrawl)
2. [Setup keeps asking the same question](#setup-keeps-asking-the-same-question)
3. [The AI is signed out, or cannot be reached](#the-ai-is-signed-out-or-cannot-be-reached)
4. [No advert came in](#no-advert-came-in)
5. [A run added no roles, or not the one you expected](#a-run-added-no-roles-or-not-the-one-you-expected)
6. [The board is empty](#the-board-is-empty)
7. [You moved a card, and nothing happened](#you-moved-a-card-and-nothing-happened)
8. [No PDF was made](#no-pdf-was-made)
9. [A card is in Draft failed](#a-card-is-in-draft-failed)
10. [The daily run did not happen](#the-daily-run-did-not-happen)

### Your terminal cannot find rolecrawl

The message is "command not found", or on Windows "not recognized".

1. Run `uv tool update-shell`. With pipx, run `pipx ensurepath`.
2. Close the terminal and open a new one.

In a clone, type `./rolecrawl` in its folder. On Windows, that is `python rolecrawl`. If `python` opens the Microsoft Store there, type `py rolecrawl`.

### Setup keeps asking the same question

It could not read all of your answer. The line above the question says why, with an example.

- **A salary** is for a year, such as `60000`, `60k` or `3.5 LPA`. The lowest figure of a range counts.
- **A folder** is a full path, or one already in your home folder, such as `Documents/Notes`.

You can stop with `Ctrl+C`: your answers are kept, and `./rolecrawl init` goes on from there. To start afresh instead, delete `init_answers.json` in [your state folder](reference.md#where-your-files-live) first.

### The AI is signed out, or cannot be reached

The message names the AI and says how to sign in, or where to look. On a plan, sign in again in a terminal, on the computer where rolecrawl runs. For Claude Code that is `claude`, and for Codex `codex login`.

- **It works in your terminal, and not in a scheduled run?** A scheduled run sees only the keys in [the key file](reference.md#the-key-file), never those your shell sets. It also has a shorter `PATH`: `./rolecrawl init` says whether it finds the AI's program.
- **A usage limit?** Wait. Nothing needs starting again.
- **"today's limit of … calls to the AI is reached"?** Calls start again at midnight. On an ordinary day, that points to a fault or a flood of cards, so look at the To add and To draft columns first. If your days are busier than that, raise `max_calls_per_day` in `config.toml`.

Meanwhile, cards wait in To add and To draft. An alert says "Drafting is waiting" or "Adding is waiting", with the reason. rolecrawl asks the AI a short question every 30 minutes, and goes on by itself once it answers. The next run covers the same adverts.

### No advert came in

The message starts "No network", "No advert came in" or "Only … adverts came in". Nothing was changed.

1. Open any web page. If it does not load, your computer is offline.
2. If it does, a firewall, a VPN or a DNS filter may block the job boards. Turn it off for a moment, or try another network.
3. Run it again, or leave it to the next run.

If the message says that every job board and feed answered, your network is fine. Try again later, or look for more companies with `./rolecrawl discover`.

### A run added no roles, or not the one you expected

Open the newest note in the folder `Runs`, beside the tracker. It says what became of the adverts. Look in this order:

1. **Adverts that were not reviewed:** the review failed. The next run tries them again.
2. **Check the rules:** your rules dropped a role with a title like yours. Each line names the settings to change, and your entry that matched.
3. **Borderline** and **Reviewed but left out:** the AI read it, and says why it was left out.

For a role in none of them, search `~/.cache/rolecrawl/listings/<date>_discards.jsonl` for the company. `matched` has the setting behind the first rule it broke. The AI's reasons are in `~/.local/share/rolecrawl/reviews/<date>_reviewed.json`.

If a role is not there at all, its employer may not be read yet. [Add the company](operations.md#add-a-company-or-a-careers-page), or [add the advert](operations.md#add-an-advert-from-the-command-line). To have one judged again, see [Review a role again](operations.md#review-a-role-again).

### The board is empty

- **You see a list of files, not the board.** Open `Tracker.base`, in the folder `Job search`, and choose its **Pipeline** view. It needs Obsidian 1.14 or later.
- **You renamed the tracker's folder, or one above it.** See [Rename or move the tracker folder](operations.md#rename-or-move-the-tracker-folder).
- **Obsidian has another folder open.** Open the vault that `vault` names in `config.toml`.
- **The vault's drive was away during a run.** An older version of rolecrawl then made a new tracker folder in its place. Disconnect the drive, and look in the folder it is mounted on. Move each role's folder into your vault's `Roles/`, then delete the tracker folder left there.
- **The cards are there without colours.** Turn the `job-tracker` CSS snippet off and on, in Obsidian's Appearance settings.

### You moved a card, and nothing happened

Something has to watch the board. `./rolecrawl schedule --show` says whether it does, and `./rolecrawl schedule` starts it.

- **"The watcher is not answering":** it has stopped, or it cannot read a note, reach the vault or write to the disk. The end of `watch.log` says which. A full disk can keep that line out, so look at the free space too.
- **The card went back by itself:** the AI [cannot be reached](#the-ai-is-signed-out-or-cannot-be-reached), or the vault was away for a moment.
- **It is a card you added:** the watcher waits until it has been unchanged for 30 seconds. If the plus on To add makes a card that never appears, run `./rolecrawl tracker`, and open the tracker again.
- **You moved it on another device:** let that device sync first.

### No PDF was made

The message is "no Chromium or Chrome found", or "no Chrome, Chromium or Edge found". Install the browser it names, with the command it gives. Then move the card back to To draft.

If you have a browser that rolecrawl does not see, set `CHROME_PATH` to it ([Finding the browser](#finding-the-browser)). On Ubuntu, [use Google Chrome](install.md#a-browser-on-ubuntu).

### Finding the browser

rolecrawl prints with the first browser it finds, in this order. Edge comes last of the installed browsers:

| System | Where it looks, in order |
|---|---|
| Linux | `CHROME_PATH`, then `chromium`, `chromium-browser`, `google-chrome`, `google-chrome-stable` and `chrome` on `PATH`, then Playwright's Chromium |
| macOS | `CHROME_PATH`, then the same names on `PATH`, then Google Chrome, Chromium and Microsoft Edge in `/Applications`, then Playwright's Chromium |
| Windows | `CHROME_PATH`, then `Google\Chrome`, `Chromium` and `Microsoft\Edge` under `%LOCALAPPDATA%`, `%PROGRAMFILES%` and `%PROGRAMFILES(X86)%`, then Playwright's Chromium |

Playwright's Chromium is the copy `npx playwright install chromium` downloads. It is found in Playwright's own cache, or in `PLAYWRIGHT_BROWSERS_PATH` when that is set. On Linux that cache is the `ms-playwright` folder in `XDG_CACHE_HOME`, when that is set, or in `~/.cache`.

On Ubuntu, `chromium` is a snap, which should not be able to read the page rolecrawl prints. Install Google Chrome there ([A browser on Ubuntu](install.md#a-browser-on-ubuntu)).

Edge prints with the options Chromium uses. Microsoft does not document them for Edge, so Chrome is tried before it.

### Using a browser it cannot find

`CHROME_PATH` names the browser's program. Lighthouse and other tools built on [chrome-launcher](https://github.com/GoogleChrome/chrome-launcher) read the same variable, so one you set for them already works here. A command reads it from its own environment, so set it where the command runs:

1. For commands you type, set it in your shell. On Linux and macOS, add it to your shell's startup file, such as `~/.bashrc` or `~/.zshrc`:

   ```sh
   export CHROME_PATH="/opt/google/chrome/chrome"
   ```

   On Windows, set it for your account in PowerShell, then open a new terminal:

   ```powershell
   setx CHROME_PATH "C:\Apps\Chrome\chrome.exe"
   ```

2. For the watcher and scheduled runs on Linux, give the systemd services the same value. On macOS, the LaunchAgent passes no `CHROME_PATH` to the watcher, so install the browser where the table above says rolecrawl looks. On Windows, `setx` keeps it for your account. Whether the task sees it after you log on again is still to be tried. On Linux, run `systemctl --user edit rolecrawl-watch.service`, and add these lines:

   ```ini
   [Service]
   Environment=CHROME_PATH=/opt/google/chrome/chrome
   ```

   Do the same for `rolecrawl.service`, then run `systemctl --user restart rolecrawl-watch.service`.
3. Run `./rolecrawl init`. Its check of the tools shows the browser as found, or says what is wrong with `CHROME_PATH`.

Commands ignore a `CHROME_PATH` line in the `env` file in your settings folder, which is for the API keys only.

### A card is in Draft failed

Open the role's `Application` note. The end of its Log says which check failed, and quotes the sentence. Each document was already tried up to three times. So do one of these:

- **Correct it yourself.** Edit the HTML that the note links, and save it. It is printed and checked again, and the card moves when it passes.
- **Ask for another draft.** Say what you want under "My notes" in the role's `Index`, and move the card back to To draft.

[Drafts and their checks](#drafts-and-their-checks) has the lines that need more than that.

### The daily run did not happen

1. Run `./rolecrawl status`. If the last run stopped, it says why.
2. Run `./rolecrawl schedule --show`. If nothing is scheduled, run `./rolecrawl schedule`.
3. Was the computer off or asleep? The run starts once it wakes. On macOS and Windows, that is on the same day only.
4. If neither says why, the run was cut off. Read the end of `pipeline.log`.

A run that added no role sends nothing to `notify_url`, so silence can be good news. [The schedule](#the-schedule) has the rest.

<a id="settings-and-files"></a>

## 🔧 Settings and files

| What you see | What to do |
|---|---|
| "config.toml needs fixing", in a log | A log names the settings only, never your values. Run `./rolecrawl init` at a terminal to see what is wrong with each. A watcher that is running keeps the settings from before until then |
| "…: not a setting", for one you never misspelt | A newer version wrote your `config.toml`. [Upgrade rolecrawl](operations.md#upgrade), or see [Go back to an older version](operations.md#go-back-to-an-older-version) |
| "… cannot be written to, so rolecrawl cannot save there" | An earlier command run with `sudo` can cause it. `ls -ld` on the folder shows who owns it |
| "…/env: rolecrawl skipped line …" | That line of [the key file](reference.md#the-key-file) is not in the form `OPENAI_API_KEY=<your key>`, or names something rolecrawl does not take. Leave out `export`. The message gives the line's number, never its text |
| "…/env could not be read as UTF-8 text" | Save the key file again as UTF-8, readable by you alone |
| "… uses …, which are missing from [placeholders]", or "lists …, which the code never fills in" | Your own copy of a prompt has a mistake. See [Prompts](customising.md#prompts) |
| "Left out …: its Index note could not be read", or "left … out of the CSV copy" | That role's note is not UTF-8 text, or could not be opened. The other roles were exported. Open the note in Obsidian and save it again |
| "… is not UTF-8 text, so links in it were left as they are", in `init` | The links in every other note were corrected. Save that note again as UTF-8, then correct its links to renamed roles by hand |
| "A note could not be finished", in an alert | rolecrawl was stopped while it wrote that note, and you have changed or moved it since. Its whole text is in the folder the alert names, in a file with the role's name, the date and the time. Copy what your note is missing, then delete that file |

<a id="the-ai"></a>

## 🤖 The AI

| What you see | What to do |
|---|---|
| "… declined to answer this one", "stopped before it finished", "took too long to answer", "did not have the form rolecrawl asked for", or its connection was lost | Only that one question failed, and the rest went on. The next run reviews that advert again, unless the AI [declined it twice](development/pipeline.md#when-a-review-fails). For a draft, move the card back to To draft |
| "… reported an error that rolecrawl does not know" | What it said is in `ai-error.log`, in the [logs folder](reference.md#where-your-files-live). It can quote what the AI was sent, so read it before you show it to anyone. If it goes on, [report it](#report-a-problem) with the words that name the fault |
| "None of the … adverts could be reviewed" | The message says why. The error behind it is in the day's file in `reviews/`, in your [data folder](reference.md#where-your-files-live) |
| "Your Claude plan does not include this model without usage credits" | If the model's name in `config.toml` ends in `[1m]`, it asks for the long context, which some plans leave out. Take that off, or do what the message says |
| "… never said what a question cost", in the log | The AI may have billed a question whose answer was lost, so the month's total can be too low. The AI's own page shows the true amount |
| Something else about a key, a plan, a model or an AI's program | The message has the fix. [Choosing an AI](choosing-an-ai.md) has the set-up of each one |

<a id="cards-and-the-board"></a>

## 🃏 Cards and the board

| What you see | What to do |
|---|---|
| A card is in Add failed | `why_failed` on the card says why. Put that right, then move the card back to To add |
| A card stays in Adding, or in To draft soon after you moved it to To add | Its company is being researched, which takes a few minutes. If its notes cannot be written, an alert says "New research is waiting" after 10 minutes |
| A card stays in Not applying, or the alert says "A card cannot be archived" | On Windows, another program has a file in the role's folder open, such as a PDF viewer. Close it: the watcher keeps trying. If that does not help, look at the folder's permissions. Restarting the computer closes every file |
| You moved a card to Not applying by mistake | `./rolecrawl restore "<Company>"` brings it back from `Archive/` |
| You moved a card back by mistake, and its CV and cover letter are gone | They are in the bin for 30 days: see [Putting something back](undo.md#putting-something-back). Then move the card to Ready to apply |
| You moved a card back to Shortlisted, and its CV and cover letter are still there | See [When a card moves back and nothing goes](undo.md#when-a-card-moves-back-and-nothing-goes) |
| The Log says "….html changed after you moved the card back" | You saved the draft after you moved its card, so it stays. To have it taken away, move the card to Ready to apply, wait ten seconds, and move it back |
| "A company was not researched again … its advert may have closed" | Open the advert's page. If the advert is there, try again later. If that does not help, set `source` to `pasted` in the role's `Ad` note. rolecrawl then goes by the text in that note. If the link is wrong, correct `advert` in the role's `Index` |
| "… was moved or archived while …" | The role left `Roles/` before the work ended, so its notes were left as they are. Restore it with `./rolecrawl restore "<Company>"`, and run the command again |
| A card in Applied has no date | See [When the date stays empty](reference.md#when-the-date-stays-empty), or type it in `applied` yourself |
| A role's `Application` note lists none of its documents | Run `./rolecrawl check "<Company>"`, which lists them again. If you set `documents_dir`, check that it names the right folder. The folder in it must have the same name as the role's folder in the vault |
| A Shortlisted card shows neither "Add motivation" nor what you typed | [Get the newer tracker views](operations.md#get-the-newer-tracker-views) |
| An older role has no `motivation` line | Type in its Motivation cell in the **Open roles** table. Or run "Add file property" from the command palette, and name it `motivation` |
| Cards set to Added stay in `Roles/` | An older version left them there, or [you changed the card](development/board-and-watcher.md#a-card-once-its-role-is-there). Delete them whenever you like |
| Obsidian does not offer every status when you type one | Run `./rolecrawl init`, and say yes to adding [`Status values.md`](reference.md#in-your-vault). That note shows a warning beside its own `status`, which is meant to be there |
| `status` shows as a list, a card has no column, or a table says `Cannot find function "lower" on type List` | That device does not sync the `.obsidian` folder. [Make `status` text](vault-sync.md#a-device-that-gets-no-obsidian-folder) on it, and choose **Update** if Obsidian asks "Display as text?". A card with two statuses has no column: open its `Index`, and remove the one you do not mean |
| A card shows under Generate, outside the columns | A device with the board from before version 5.0.0 moved it. The watcher renames it within seconds. Let that device sync |

<a id="adding-an-advert"></a>

## 📥 Adding an advert

| What you see | What to do |
|---|---|
| rolecrawl cannot read the page, for whatever reason | Open it in your browser. If the advert is there, save its text to a file, with the title on the first line. Give that with `--text`. On a card, paste the text below its properties instead, and move the card back to To add |
| "to a site rolecrawl never reads" | The same. LinkedIn, Indeed, Glassdoor and Levels.fyi ban automated reading |
| "The tracker has a role with this link already", and yours is another advert on that page | Give the advert its own link. If it has none, put `#` and a word after the page's link, such as `https://example.com/careers#designer` |
| "a run would have left … out" | The role was added anyway, unless you used `--dry-run`. To have runs keep roles like it, change the settings the message names |

<a id="drafts-and-their-checks"></a>

## 📝 Drafts and their checks

Edit the HTML and save it, and it is printed and checked again. A line that only warns leaves the card in Ready to apply.

| What the Log says | What to do |
|---|---|
| "number … is in none of Evidence.md, the master CV or the advert" | Remove the number. If it is true, add it to `Evidence.md` with its proof, written as the draft writes it. If your evidence has it in another form, such as "1,000" for "1.000", check the language. That is the `lang` in your master CV's `<html>` tag, and `locale` for a letter ([The claim check](application-rules.md#the-claim-check)) |
| "goes against a limit in your evidence" | Reword the sentence. If the evidence is out of date, correct `Evidence.md` and move the card back to To draft ([The limits your evidence gives](application-rules.md#the-limits-your-evidence-gives)) |
| "Motivation could not be read" | Write it on one line, between double quotes, and move the card back to To draft |
| "the reason for applying would fit another company" | Write one rough sentence of your own in `motivation`, then move the card back to To draft ([Say why you want the job](applications.md#say-why-you-want-the-job)) |
| "… pages, expected at most …" | Cut some of the HTML. Or raise `cv_pages` or `letter_pages` in `config.toml` |
| "Coverage check: …" | A second reading of the letter gave no answer. The letter may be fine. Read it yourself against what the employer wants most, then save its HTML to have the other checks run again |
| `"Swift" is a tool your evidence never mentions, or an ordinary word here`, a warning | If you meant the ordinary word, there is nothing to do. If it claims the tool, rewrite it, or add the tool to `Evidence.md` with its proof |
| "gives React … years, and your evidence …", a warning | If the years are true, there is nothing to do. To stop the warning, give the skill a line of its own in `Evidence.md`, such as `- React: nine years` |
| "may leave out your right to work", a warning | Look for it on the CV. To stop the warning, copy that line into `right_to_work` word for word. If it is missing, add it to the contact details in your master CV, and to this CV's HTML |
| A file "is open in another program", or "The files stayed where they were" | Close the file, or do what the message says. If you were drafting, move the card back to To draft. For a card you moved back or added, rolecrawl tries again by itself every minute |

<a id="the-schedule"></a>

## 📅 The schedule

| What you see | What to do |
|---|---|
| "systemd did not answer", or "Failed to connect to … bus" | There is no login session to ask, as under `su`, `sudo` or cron. Run the command from a terminal you logged in to as yourself |
| The timer is installed but not started | Nothing runs until it is. Run `./rolecrawl schedule` again, and read what systemd answers |
| "Scheduled runs are paused", on macOS or Windows | A watcher that you started yourself is running, and it starts no runs. Stop it, then run `./rolecrawl schedule`. In a container, see [Pause the daily runs](deployment.md#pause-the-daily-runs) |
| "Task Scheduler did not register rolecrawl\watch" | Nothing was changed. Run `rolecrawl schedule` again from your own account, at a terminal you opened yourself |
| "A run started at … is still going, so no other run can start" | If `pipeline.log` still grows, wait. If not, end the process the message names. In a container, restart the container |
| "Another part of rolecrawl … kept its shared files busy" | If it keeps happening, look for a run that has hung, with `pgrep -af rolecrawl`, or `Get-Process python*` in PowerShell. Keep the state folder on a local disk, never a network drive |

<a id="lines-in-the-log-that-need-nothing"></a>

## 📜 Lines in the log that need nothing

rolecrawl carries on by itself after each of these:

- "asked for fewer requests, so it is left alone for now": a site was busy. The next run reads it.
- "Refused to connect to …", "Refused a redirect from …" or "A redirect from … leads to …": a site led somewhere rolecrawl does not go, such as a private address. Nothing was fetched. A careers page on your own network cannot go on your watchlist.
- "Stopped reading …": an answer was too large or too slow. If every site is slow, check your own connection.
- "could not be deleted from the bin today", "stays in the bin until it is downloaded" or "the bin was not emptied today": it is tried again the next day.
- "cannot write watch.alive", "cannot write Status.md", "cannot fill in the day you applied" or "cannot mark the documents": the reason ends the line, and is often a full disk. Free some space.

Two are worth a look when they last for days:

- "left out … advert from …" or "could not read …: its answer was in a form rolecrawl does not know". [Report it](#report-a-problem) with that line.
- A source that keeps returning nothing, under "Sources" in the run note. The company may have [moved to another job board](operations.md#add-a-company-or-a-careers-page).

<a id="read-a-crash-report"></a>

## 💥 Read a crash report

When a command stops with "That's a bug, not something you did", it has written a crash report. The message names the file, `~/.local/state/rolecrawl/logs/crash-<date>-<time>.log`.

1. Open the file. The first line is the command and the version. The rest is the traceback: the chain of calls that led to the fault, with the last line naming it.
2. Check it for anything personal, such as a file path with your name, and replace that with `<removed>`.
3. [Report it](#report-a-problem), and paste what is left.

To see the traceback on screen instead of in a file, run the command again with `ROLECRAWL_DEBUG=1` in front: `ROLECRAWL_DEBUG=1 ./rolecrawl run`.

<a id="report-a-problem"></a>

## 🛟 Report a problem

If nothing here helps, open an issue with the bug report form on the [issues page](https://github.com/sgarciagallego/rolecrawl/issues). Say what you typed, what you expected and what the message said. Leave out your settings, your CV and anything else personal. Report a security problem privately, as [SECURITY.md](../SECURITY.md) says.

---

**Next:** [Running rolecrawl](operations.md) · [All guides](README.md)
