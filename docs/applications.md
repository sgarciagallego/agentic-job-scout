<!-- Diátaxis: how-to -->
[Guides](README.md) › [Every day](README.md#every-day) · Go to the part you need

# Drafting and checking an application

How to have a role's CV and cover letter drafted, read them, change them, and keep track of what you sent. For what the drafts contain and what the checks test, see [The rules for CVs and cover letters](application-rules.md). For the days before that, see [Daily use](daily-use.md).

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.

<a id="before-you-begin"></a>

## 📦 Before you begin

You need the tracker set up, with at least one role on the board. The [quick start](../README.md#quick-start) shows how. Then:

| What | Setting | Why |
|---|---|---|
| A master CV as HTML | `master_cv` | The tailored CV is chosen and ordered from it, and the letter borrows its header. Its first `<h2>` marks where the header ends, so your contact details go above it. See [Your CV in your own look](your-cv.md) |
| Chrome, Chromium or Edge | none | Prints the HTML to PDF. `./rolecrawl init` says if it's missing. To use one it cannot find, set `CHROME_PATH` ([Finding the browser](#finding-the-browser)) |
| poppler | none | Optional. Its `pdftotext` gives the checks the PDFs' own text. Without it they read the HTML, and none can tell [what a program would read](application-rules.md#what-a-program-reads) ([Where the text comes from](application-rules.md#where-the-text-comes-from)). Fedora: `sudo dnf install poppler-utils`. Debian: `sudo apt install poppler-utils`. macOS: `brew install poppler`. Windows: `conda install -c conda-forge poppler`, or `scoop install poppler`. poppler itself publishes no Windows program: those two are builds by others |
| Your writing guides | `writing_guides` | A voice profile and samples of your own writing. Without them a letter is correct and sounds like nobody |
| A file of private values | `secrets_file` | Optional. Keeps a value out of the HTML: write one lower-case word in square brackets, such as `[password]`. The PDF gets the value from the file's `password = "..."` line. The value is filled in as text only, never inside a link's address ([What a draft may hold](#what-a-draft-may-hold)). A draft with a placeholder that has no value fails its checks, so it's never sent as written |

### Its fonts, images and layout

A master CV without styles takes its look from your settings, and you need nothing from this section ([Your CV in your own look](your-cv.md)). `./rolecrawl preview` shows either, and names what did not load. One with a `<style>` block keeps its own. A PDF is printed without the internet, from your master CV's own folder. So this is what your master CV can use:

| For | Do this | Not used |
|---|---|---|
| A font | Put its files in `fonts/` beside your master CV, and load them with `@font-face`. A font that is installed on the computer works too, by its name alone. It then prints as another font on a computer without it | A link to Google Fonts or another site, and an `@import` |
| An image, such as a logo | Put the file beside your master CV and name it: `<img src="logo.svg" alt="">` | An image on a website, and a path that starts at the top of your disk, such as `/home/you/logo.svg` |
| Styles | Write them in a `<style>` block in the page | A separate `.css` file |
| The layout | One column. Each tailored CV replaces everything from the first `<h2>` | A side column that opens above the first `<h2>`, as the whole CV would print inside it |

This loads a font, with its files in the `fonts` folder:

```html
<style>
  @font-face { font-family: "Lora"; src: url("fonts/Lora-Regular.woff2"); font-weight: 400; }
  @font-face { font-family: "Lora"; src: url("fonts/Lora-Bold.woff2"); font-weight: 700; }
  body { font-family: "Lora", serif; }
</style>
```

Every draft prints your master CV first, before the AI is asked for anything. What did not load is then named in the log, or in the terminal when you typed `draft`. It is named again under "to reread" when the documents are checked. The draft goes on, as only the look is affected. Two things stop it. One is a `logo` or a `photo` in your settings that is not there. The other is a side column that takes your master CV over `cv_pages`, when it would keep to them without that column. Where the column adds pages in any other way, a tailored CV may still fit, so that is a warning.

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

<a id="move-a-card-without-dragging"></a>

## 🃏 Move a card without dragging

A card's column is its `status`, so a new status moves the card. In the tracker's tables you can change it from the keyboard, or with single clicks. The watcher acts on it as it does on a card you dragged.

1. Open the tracker and switch to its **Open roles** view. Use **Applied** for a role you have applied for. From the keyboard, open the command palette (`Ctrl+P`, or `Cmd+P` on macOS) and choose "Switch view".
2. Press `Tab` until a cell has an outline. The arrow keys then go from cell to cell.
3. Go to the role's **Status (edit)** cell and press `Enter`, or click it.
4. Select the old status with `Ctrl+A` or `Cmd+A`, and type the first letters of the new one. Obsidian lists the statuses that match.
5. Choose one with the arrow keys and press `Enter`, or click it. Take it from the list, as a card with a misspelt status is on no column. The watcher tells you of one after a minute.

It worked when the cell shows the new status. A role that leaves **Open roles** did too: from Applied on, it is in the **Applied** view. At Not applying it goes to `Archive/` after a minute, and `./rolecrawl restore "<Company>"` brings it back. `Ctrl+Z` or `Cmd+Z` takes a change back. Obsidian's help has [every key for a table](https://obsidian.md/help/bases/views/table).

If your table has no **Status (edit)** column, [get the newer tracker views](operations.md#get-the-newer-tracker-views). Or choose it in the view's **Properties** menu.

You can change `status` in a note's properties too. That is the way for [a card you add](operations.md#add-an-advert-from-the-board), which no table shows. On the board, `Tab` goes from card to card and `Enter` opens the note. From its first line, the up arrow goes into the properties.

<a id="say-why-you-want-the-job"></a>

## 💡 Say why you want the job

One rough sentence of your own does more for a letter than anything the AI can infer. It goes in the role's `motivation` property.

1. Open the card. On a phone, tap it.
2. Read the facts under Summary. They are what the research found about the company, for you to react to. A role with none was not researched, or nothing was found.
3. Type a sentence in `motivation`, near the top of the note. Spelling and style do not matter: "My sister uses a braille display, and theirs is the only one she likes."
4. Move the card to To draft when you are ready.

It worked when the card shows your sentence in place of "Add motivation". If the card shows neither, [get the newer tracker views](operations.md#get-the-newer-tracker-views).

A role added before this property existed has no `motivation` line. Add it in one of two ways:

- **In the table.** Open the tracker's Open roles view and type in the role's Motivation cell. Obsidian adds the property.
- **In the note.** Run "Add file property" from the command palette, and name it `motivation`.

Obsidian writes your sentence in a form rolecrawl can read. If you edit the note's source instead, the sentence may wrap when each further line is indented. What cannot be read for certain is never taken for empty: the Log says "Motivation could not be read". Write it on one line, between double quotes, and draft again.

You can leave it empty. The draft goes on, and the role's Log and "Reasons to want this job" say that the reason was the AI's, not yours. A reason you wrote under "My notes" still counts. Keep "My notes" for instructions, such as a point to make or to leave out.

### A reason that would fit another company

A separate reading of each letter asks whether the reason for applying would still be true of another company. When it would, what happens depends on whose reason it is:

| The role's `motivation` | What happens |
|---|---|
| Holds your sentence | The draft passes, as your reason is yours to give. The Log has a note to reread: "the reason for applying is your own, and would fit another company too" |
| Is empty, or could not be read | The letter is written again, up to twice, and then the draft fails. The same goes for a role with only "My notes", as those may hold no reason |

To make your own reason stronger, add a detail about this company to `motivation`, such as something they make that you use. The facts under Summary may hold one. Then move the card back to To draft, or change the sentence in the letter's HTML and save it. You can also leave the letter as it is.

<a id="drafting"></a>

## 📝 Drafting

Move a role's card to **To draft** on the board, or run `./rolecrawl draft "<Company>"`. With the watcher running (`./rolecrawl schedule` starts it), the card is picked up within a few seconds:

| Step | What happens | Card |
|---|---|---|
| 1 | Your master CV is printed once, to find [what does not load](#its-fonts-images-and-layout). The role is researched in depth, if that's not done yet. Its `Application` note gets "What they want most": the four to six things the employer most wants, ranked, with your best evidence for each | Drafting |
| 2 | The cover letter is drafted from the whole advert, that list, the company's profile, your `Evidence.md`, your own words and your `writing_guides` | Drafting |
| 3 | Your master CV (`master_cv`) is tailored to the role | Drafting |
| 4 | Both are saved as HTML in the role's folder and printed to PDF. One that runs a few lines over its pages [may be set tighter](application-rules.md#when-a-document-runs-over) | Drafting |
| 5 | They're checked (see [What the checks test](application-rules.md#what-the-checks-test)). Each document is drafted up to three times, with the failed checks listed each time | Drafting |
| 6 | Passed | Ready to apply |
| 6 | Still failing, or something stopped it | Draft failed |

One role usually takes 5 to 15 minutes, most of it the AI's reading and writing. The first time, with the deep research still to do, it can take longer. Several cards moved together are drafted at the same time, up to `draft_workers`. The others wait at To draft until one of those is done.

Then, with the card in **Ready to apply**:

1. Open the role's `Application` note. Its Documents section links the PDFs, and its Log says what was checked and what to reread.
   A number that "comes only from the advert" is one of the employer's figures in the letter. Check its sentence claims nothing for you.
   A line that "may go beyond your evidence" quotes your own limit beside it. Reword the sentence if a reader would believe more than is true.
2. Read "Used in the letter" at the top of "Reasons to want this job". Its heading says whether the letter had your motivation. Without one, the reasons are the AI's, inferred from your settings and the research. Keep only the ones true for you, and edit the letter's HTML.
3. Read "Gaps for the letter" in the same note. The letter does not say what you lack, so have the answers there ready for an interview.
4. Read both documents and change anything you would never say yourself.

### What a draft may hold

An advert is written by a stranger, and could try to get something harmful into your CV. So a draft's HTML keeps only what a CV needs, both when it is saved and when it is printed:

| Kept | Taken out |
|---|---|
| Headings, text, lists, tables, sections and simple drawn icons | Scripts, frames, forms, video, sound and `<meta>` tags |
| Classes, inline styles, and the images that your master CV or your settings name | Any style or image that loads from another site, and any `<style>` block your master CV does not have |
| Links to web pages, email addresses and phone numbers | Links of any other kind, a relative one included |
| Anything that stands in your own master CV, as you wrote it | Scripts, forms and page changes, even from your master CV |

This applies to your own edits of a draft too. To use something the list leaves out, put it in your master CV first.

A private value such as `[password]` is filled in only when a file that you alone write asks for it, by having `[password]` in it. These count:

- your master CV, in its text or an attribute, not in a comment
- a file in `writing_guides`, such as a rule that every letter gives `[password]`
- `candidate`, `elevator_pitch`, `personal_values`, `personal_interests` and `right_to_work` in `config.toml`
- a line you added to your own copy of `prompts/draft-letter.md` or `prompts/draft-cv.md`

`Evidence.md` and a role's notes do not count, "My notes" included, as text from an advert can reach them. A draft that holds any other name in `secrets_file` fails its check, which names it.

The value is filled in as text only. In a link's address or another attribute it stays `[password]`, and the draft fails its check. The exception is an attribute your master CV has, word for word. If you want `https://you.example/?key=[password]` as a link, write it in your master CV.

### Changing a draft

| You want | Do this | What happens |
|---|---|---|
| To edit the wording yourself | Edit the HTML and save | The watcher sees the HTML is newer than its PDF. It prints it again, runs the checks and writes the result at the end of the `Application` note's Log. Nothing is redrafted: a check that fails is yours to fix. The card follows the result. From Draft failed it moves to Ready to apply when every check passes. From Ready to apply it moves to Draft failed when one does not |
| A different draft | Write what you want under "My notes" in the role's `Index`, then move the card back to To draft. Give points to make or things to leave out. Your reason for wanting the job goes in [`motivation`](#say-why-you-want-the-job) | The new draft is written from scratch with both in front of it |

Without the watcher, print the PDF yourself after an edit, from your browser's print dialogue. Then run `./rolecrawl check "<Company>"`. It lists what to fix and what to reread, and ends with how many of each, or with "Ready to send".

If the AI is out of reach, the card goes back to **To draft** and waits. That happens when the AI is signed out, your plan's usage limit is reached, the month's budget is spent, or the day's `max_calls_per_day` is reached. You get one [alert](alerts.md) saying why, and the role is drafted once that's fixed.

A card in **Draft failed** has the reason at the end of its `Application` note's Log. The drafts are kept. Fix them by hand, as in the table above, or move the card back to To draft to start again.

Every draft starts from scratch. An earlier draft for the role is never read, and goes to [the bin](#the-bin) once the new one is written. So a redraft shows what the research and your settings produce on their own.

You can keep your answers to an application form in `Form answers.md`, in the role's folder. It is listed under Documents too.

<a id="after-you-apply"></a>

## 📮 After you apply

Once you have sent the application, move its card to Applied, by dragging it or [without](#move-a-card-without-dragging). Once the note has been unchanged for a minute, the watcher writes the day of the move in `applied`. The Applied view is sorted by that date. If you move the card back within the minute, `applied` stays empty.

A date that is already there is never changed. So type your own when you moved the card on another day than you applied, before or after the watcher fills it in.

When you move the card back, the date stays, as the employer may have your documents. If you did not apply after all, clear it once the card is back, and [delete `.applied`](#what-is-deleted-and-what-never-is) too. The next time you move the card to Applied, it gets a new date.

### Which day it writes

It writes the day the note was saved with the card in Applied. While the watcher runs, that is the day you moved the card. The same is true when it was off, as long as nothing else in the note has changed.

A move on another device counts from when it was made there, if your sync tool keeps a note's time, as Syncthing and LiveSync do. With a tool that sets a new time, it is the day the note arrived.

The day is that of the computer the watcher runs on, in its time zone. A container is on UTC until you set `TZ` ([Quick start](deployment.md#quick-start), step 2). In another zone than yours, a move late in the evening or early in the morning can get the wrong day.

### When the date stays empty

The watcher leaves `applied` empty when it cannot know the day. You can type the date yourself then.

<details>
<summary>When it cannot know the day</summary>

- the card was already in Applied when the watcher first read it
- the card went straight to Interviewing, Offer or Rejected, or came to Applied from one of those
- the card was in one of these four columns before, for a minute or more, and left with no date
- the watcher knows nothing of the card from before, and [`.applied`](#what-is-deleted-and-what-never-is) says that you may have applied, as it does for a role you restored
- you moved the card on to another column before the minute was over
- other changes in the note came with the move, and the watcher was off or a sync tool brought them minutes later
- the watcher was off, or a sync tool brought the move late, and a property of your own holds a date or a time
- a sync tool brought a copy of the note older than the one the watcher last read
- rolecrawl could not save where the card was, as on a full disk, or when the computer's clock was hours ahead
- you wrote a comment beside it, as in `applied: # ask Sam`

</details>

<a id="moving-a-card-back"></a>

## 🔙 Moving a card back

Move a role's card back on the board, and what moving it forward made is taken away. The watcher does it (`./rolecrawl schedule` starts it), once the card has been there for a minute. So you can put right a slip:

| You move a card | What happens |
|---|---|
| From Ready to apply or Draft failed to Shortlisted | Its CV and cover letter go to [the bin](#the-bin) |
| From Shortlisted to To add | The advert is read again, and the company is researched again. The research from before goes to the bin. The card is in Adding meanwhile, then back in Shortlisted |
| From Ready to apply or Draft failed to To add | Both |

A card you move to To add from any other column has its company researched again too, and goes to Shortlisted.

You can drag the card, or [move it without dragging](#move-a-card-without-dragging). The Log in the role's `Application` note says what was done.

New research is one call to the AI. The role's next draft researches it in depth again too, as its first draft did.

For another draft in place of one you do not like, there is no need to move the card back first. Move it to To draft, as in [Changing a draft](#changing-a-draft).

### What stays when you move a card back

- **What you typed:** "My notes", `motivation`, and any section or file of your own.
- **The rest of `Index`,** as you may have corrected it: the ratings, the pay and the summary. When the new research rates the company's values differently, the Log says so.
- **The documents of a role you applied for,** or may have ([What is deleted, and what never is](#what-is-deleted-and-what-never-is)).
- **A draft you changed after you moved the card.** One you changed before that goes to the bin, with your changes in it.
- **A draft that was still being written when you moved its card.** A card moved out of Drafting stays where you put it. The draft is finished, as it is paid for, and the Log says that it stays.
- **Research that you changed, or that an earlier version of rolecrawl wrote.** It moves to "Earlier research", at the end of the same note, and no draft reads it.
- **The advert you applied to.** The `Ad` note keeps its text when you may have applied, even when the page reads differently now. So does one you wrote in. Any other gets the new text, and the old goes to the bin.
- **The old research, when the new cannot be had.** The advert may have closed, or its page may not be readable. An alert and the Log say why.

Until the notes have the new research, a card you move to To draft waits there, so that no draft uses the old.

### When a card moves back and nothing goes

A sync tool or an old copy of a note can move a card too. So nothing is taken away unless it is certain that you moved it ([How it tells](how-it-works.md#how-the-watcher-tells-that-you-moved-a-card-back)). The Log then says that it was not. That is so for the documents of every card you move while the watcher is off, as the card could have been in Applied meanwhile.

In one case the Log says nothing: rolecrawl did not know where the card was before you moved it to Shortlisted. That happens the first time it reads a card, such as after an update from a version without this. It happens too when [`cards.json`](reference.md#where-your-files-live) was lost, or could not be saved.

To have the documents taken away after all, with the watcher running:

1. Move the card to Ready to apply.
2. Wait ten seconds.
3. Move it back to Shortlisted.

For research, move the card to To add once more.

<a id="the-bin"></a>

## 🚮 The bin

What rolecrawl takes away waits in a bin for 30 days. Then it is deleted for good. The Log in the role's `Application` note says where it is, and after which day it goes. Four things put something there:

- **You have a role drafted again.** Its earlier draft goes to the bin once the AI has written both the new CV and the new letter. If the draft stops before that, the earlier one is still in its place, and the Log says so.
- **You [move a card back](#moving-a-card-back).** Its CV and cover letter go, or its research once the new research is there.
- **You [add an advert from the board](operations.md#add-an-advert-from-the-board).** The card you made goes a minute after its role is there ([which cards stay](how-it-works.md#a-card-once-its-role-is-there)).
- **You say yes when `./rolecrawl init` offers it.** It does after an update from a version without the bin, for the drafts that version had set aside.

The bin is a folder called `.bin`. It is in `documents_dir`, or in the tracker's folder when you have not set that. It has a folder for each role, and one in that for each time something was taken away:

```text
.bin/
  Acme, Frontend Engineer - UK/
    2026-12-23-181000 Card you added/
      About this.txt
      Acme.md
    2026-12-23-193500 CV and cover letter/
      About this.txt
      Alex Example - Acme.html
      Alex Example - Acme.pdf
      Alex Example - Cover letter (Acme).html
      Alex Example - Cover letter (Acme).pdf
    2026-12-23-201500 Research/
      About this.txt
      Application.md
      Company.md
```

A `Research` folder holds copies of the notes that new research took text from, whole, as they were before it. That can be `Company`, `Application` and `Ad`. It is never `Index`, which keeps its text.

`About this.txt` says what the files are, why they are there, when they go and how to put them back. A name that starts with a dot is hidden in Obsidian, and in most file managers on Linux and macOS. To show hidden files there, press Ctrl+H on Linux, or Command+Shift+. on macOS.

### Putting something back

1. In the bin, open the folder that the Log names.
2. If the role's folder has newer files with the same names, move those somewhere else.
3. Move the files you want to the role's folder. Notes go in the one in `Roles/`. A CV and a letter go in the one in `documents_dir`, when you have set that. A card you added goes in `Roles/` itself, beside the role folders, and stays there.

### Keeping something longer, or deleting it sooner

| You want | Do this |
|---|---|
| To keep one thing for good | Move it out of the bin, or rename its folder there |
| To delete something at once | Delete its folder. To empty the whole bin, delete `.bin`: it is made again when it is needed |
| To change how long things wait | Set [`keep_binned_days`](configuration.md#housekeeping) in `config.toml`. It counts for what is in the bin already, though the date in `About this.txt` stays as it was |
| To stop the bin emptying itself | Set `keep_binned_days = 0` |

The setting is read each time the bin is looked at, so there is nothing to start again.

### What is deleted, and what never is

The watcher and each run look at the bin, once a day between them. They delete only files that rolecrawl moved there and that `About this.txt` lists. These stay:

- a file or folder that you added, and a folder that you renamed
- whatever a link in the bin leads to
- a file that is open in another program on Windows, or only in the cloud, until a later day
- what was moved there while the computer's clock was behind, which its `About this.txt` says

A file that you edit in the bin goes with the others, so move it out first.

Something goes only when its last day had passed at the look before as well. So a clock that is wrong for a moment deletes nothing. If rolecrawl runs once a week, that can take a week longer.

**The documents of a role you applied for never go to the bin,** as the employer may have them. When you move its card back, they stay where they are. When you have such a role drafted again, they move to `Earlier documents`, a folder beside the new ones that nothing deletes. rolecrawl takes a role as one you applied for when any of these is true:

- its `Index` has a date in `applied`
- its card is in Applied, Interviewing, Offer or Rejected
- `.applied`, a small hidden text file, is beside its documents or its notes
- `Archive/` has a role with the same folder name, as you may have applied for that one

The watcher writes `.applied` when it sees the card in one of those four columns. `./rolecrawl draft` does too, before it moves such a card. So a card that has moved on still counts, even when you rename the role's folder. When `documents_dir` is out of reach, such as on a network drive, the file goes beside the role's notes instead. Until it can be written somewhere, the role is not drafted again.

`./rolecrawl restore` writes it for every role it brings back, as you may have applied for that one. A folder you move out of `Archive/` by hand has no such file.

The date in `applied` is part of the note, so it goes wherever the note goes, also where a hidden file does not. The watcher [fills it in](#after-you-apply) when you move the card to Applied. Fill it in yourself when no watcher runs, as that date is then what tells rolecrawl. Do so too:

- when you move the card to Applied on a device that is offline. If you then move it back, the watcher [may never see it there](how-it-works.md#how-the-watcher-tells-that-you-moved-a-card-back)
- before you move a role's documents by hand, when it is empty, as a hidden file is easy to leave behind

If you did not apply, move the card back, clear `applied`, and then delete `.applied`.

**Your own files never go to the bin.** Of a role's documents, only a page with [the name a draft gives it](reference.md#in-your-vault) goes, with its PDF. It goes even when you edited it, so [keep a copy](#keeping-something-longer-or-deleting-it-sooner) if you need it. Any other page or PDF stays where it is, such as a short version of your CV that you saved beside the draft. If the new draft needs its name, it moves to `Earlier documents`, and the Log says so. A draft from before you changed `company` has another name too, so it stays beside the new one.

<a id="sound-like-you"></a>

## 💬 Sound like you

A letter that is well tailored and nothing more could have been written for any applicant with a similar CV. To give the drafts what only you could have written:

1. Write `elevator_pitch`, `personal_values` and `personal_interests` in `config.toml` yourself. Setup does not ask for them. The research uses them to find what you share with a company.
2. Point `writing_guides` at a voice profile and samples of your own writing. They are given to the AI with every draft.
3. Give `Evidence.md` a line on what each project changed, even in words ("the monthly report now takes an hour, not two days"). A letter can only give a result your evidence has. Without one, it falls back on describing how the work was done.
   Say what limits it in the same line: not in use yet, shared, your own estimate. The drafts [keep to those limits](application-rules.md#the-limits-your-evidence-gives).
4. Mention an interest only where it connects to the company or the work. One true line is enough.
5. Read each draft aloud and change anything you would never say yourself.

<a id="rules-for-every-application"></a>

## 📏 Rules for every application

Write your own rules down before the first draft, in a file listed in `writing_guides`. Typical ones:

- Tools you've only tried, which must never be listed as experience.
- How to word a skill you used on one project but not another.
- Your weakest area, and the exact evidence you'll cite for it.
- Spelling, punctuation and sign-off preferences.

Put the ones a pattern can catch in `claim_rules` and `doc_bans` in `config.toml`, so the checks enforce them.

If your PDFs carry anything private, such as your home address or a password, share them only with the application itself.

---

**Next:** [Your CV in your own look](your-cv.md) · [All guides](README.md)
