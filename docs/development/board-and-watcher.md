<!-- Diátaxis: reference -->
# The board and the watcher

For contributors: how cards and role notes work, and what the watcher does when a card moves. [How it works](../how-it-works.md) is the short version, for users.

<a id="adverts-you-add-by-hand"></a>

## ➕ Adverts you add by hand

`./rolecrawl add <link>` takes one advert through the same stages as a run, in this order ([decision 0008](decisions/0008-add-an-advert-by-hand.md)):

1. **Read the advert.** A site in the never-read list (LinkedIn, Indeed, Glassdoor, Levels.fyi) is never fetched. With `--text`, nothing is fetched at all. On a job board rolecrawl reads, that job board is read through its own reader, and the advert picked out. Anywhere else, the page itself is read for schema.org `JobPosting` markup. Every fetch follows robots.txt and reads only public addresses.
   - **On a job board,** the advert is the one at your link. Capitals in the host and a slash at the end make no difference. Everything after the `?` is ignored but `gh_jid`, which names a Greenhouse advert. If none has that address, it is the one advert that holds the ID in your link, or whose apply page you gave. When several could be it, rolecrawl never guesses. It keeps the address its reader gives, which is the one a later run finds.
   - **A job board can list one job once for each place,** all at one address, as Workable does. Entries with the same title and text are one advert, with every place in its location.
   - **Workable's short link** (`apply.workable.com/j/…`) names no company. rolecrawl opens it first, and reads the job board of the company it leads to.
   - **When a Workable job board lacks the advert,** the page at your link may show another job. So `JobPosting` markup there counts only when its own address holds the code in your link.
   - **On any other page,** a single `JobPosting` is taken as it is. Among several, it is the one whose address matches your link.
   - **On a careers page that shows a Greenhouse advert** (its link holds `gh_jid`), the Greenhouse job board is tried first. That works only when the page names the job board.
2. **Check the tracker.** A role already in `Roles/` or `Archive/` is reported as `already tracked`, and nothing is written. It is matched by its link, the link you typed, or its company and title. A role folder that already has the new role's name counts as tracked too. An advert a run reviewed and left out is added again.
   - The link is the surest match. A job board often gives only a short ID for the company, while the note has the name the AI read in the advert. So the two names can differ for one role.
   - A role can still appear twice when its advert is at two links and the names differ too. One case is a job board and an advert that never give the employer's name, when another site does.
   - When you pasted text without giving the employer's name, the advert is known by its link's host. So a different employer's advert from that site, with the same title, is refused as already tracked. rolecrawl says so. Give the employer's name, with `--company` or as the card's title, and add it again.
   - One link can hold several adverts, as a careers page does. So when you pasted text, it is compared with the `Ad` note of the role that has your link. When the words differ, rolecrawl says so and adds nothing. It cannot tell whether yours is another advert, or the same one with other words round it. For another advert, give its own link.
3. **Your rules,** without dropping anything. Every rule it breaks is kept for the note, and calibration counts the first. When a job is listed once for each place, each entry is judged alone, as in a run. The role breaks a rule only when every entry does. The reason then comes from the first entry whose place passes, or from the first of all when none does. When the advert gives no location, the rules that read the location are skipped, where a run would drop it. The rule for an advert restricted elsewhere still applies, as it reads the text.
4. **The AI's review, the pay and light research,** as for any role. The pay is looked for even when a run would leave the role out. The company's other adverts help only when rolecrawl read its whole job board in step 1. If the research fails, or the AI goes out of reach during it, the role is added without it.
5. **Its notes.** The role's folder is written once, at Shortlisted, or at To draft with `--draft`. Its `source` is `by hand`.

On the board, a card you add does the same ([From the board](#from-the-board)).

The role is always added. Where a run would have left it out, "Your rules" at the top of its `Index` names each kind of rule. The full reasons are folded below that table. The reason can be one of your rules, the AI's exclusion or a fit under `tracker_min_fit`. It can also be that research found the role closed to where you live. Each rule and threshold names the setting behind it, where there is one to change, and the entry of yours that matched. The AI's own words are quoted, so they never read as rolecrawl's.

After writing the role, rolecrawl remembers the advert as a run does. It goes in `seen.json` under three names: its address, the link you gave, and its company and title. Its fingerprint goes in `fingerprints.json`, and its verdict in the day's reviews file. Pasted text gets no fingerprint. Its words differ from the job board's, so the next run would take that for an edit. When the advert's link is on a job board rolecrawl reads, that job board is added to your `companies.json`, so later runs read it. That holds for pasted text too, and when the job board's reader missed the advert. With pasted text nothing is opened, so Workable's short link adds no job board. For any other link, the role's note suggests adding its careers page to `watchlist`.

An add does nothing that belongs to a whole run. It never collects from other job boards, discovers new ones, looks for the employer's own advert or checks which roles have closed. Nor does it mark edited adverts, report on the sources or tidy old files. It never writes the day's run note or `Status.md`, and the command sends no alert. `max_reviews_per_run` and `max_research_per_run` cap runs only. `max_calls_per_day` applies to every call, and with an AI paid by use `monthly_budget` too. The calibration report counts hand-added roles in their own section, "Roles you added by hand". It leaves them out of the agreement, the Medium cut-off and the blockers.

### From the board

The plus on the To add column makes a card you add: a note in `Roles/`, beside the role folders. You type the company as its title, paste the advert's link into "Advert link" (`advert`), and may paste the text into its body. Paste the advert alone, with nothing about yourself, as [deep research](pipeline.md#deep-research-runs-in-two-steps) sends it to a step that can read the web. The watcher then takes it through the same steps as `./rolecrawl add`. Both ways call one function, `add.add_advert`, so they cannot drift apart ([decision 0008](decisions/0008-add-an-advert-by-hand.md)):

1. **It waits.** Obsidian renames the note as you type its title, and keeps its modification time. So the watcher waits until the card has been unchanged for 30 seconds by its own clock. It counts from when it first saw the card as it is now.
2. **It checks.** A card with no advert link goes to Add failed. The link is the role's way to its advert, and how a duplicate is found. While old-layout role notes or an unfilled `Evidence.md` would stop a run, the card stays in To add.
3. **It adds.** The card moves to Adding, and the advert is read, reviewed, priced and researched. One card is added at a time, in a thread of its own, so drafting and the daily run never wait for it.
4. **It records the result.** The card moves to Added, with a link to the role in `added`, or to Add failed, with the reason in `why_failed`.
5. **It clears the card away.** Added is no column, so the card leaves the board at once. A minute later its note goes to [the bin](../undo.md#the-bin) ([A card once its role is there](#a-card-once-its-role-is-there)).

Each move is one write, through the same rule as every other status change: only if the card is still where the work expected. So a card you move meanwhile stays where you put it. The reason written into a card is always in fixed words, never words from the advert or from the AI. The body reaches the AI only as advert text, marked as data.

When the AI is out of reach, the card goes back into To add, and adding pauses for 30 minutes. For the day's limit of calls, adding and drafting pause until midnight. No card you add moves again until [the AI answers](ai-calls.md#when-the-ai-is-out-of-reach). When the shared files stay busy, a card goes back into To add and is tried again at the next look. So does a card whose vault went away before the role was written, once the vault is back. The third such try in a row sends the card to Add failed. A card left in Adding by a stopped watcher goes back into To add when the watcher starts. If the AI's review was already paid for, it goes to Add failed instead, and you choose whether to add it again.

A card's note may be impossible to write when the work ends, such as on a full disk. The watcher then keeps the result in `watch.json`, in your state folder, and writes it at a later look. If `watch.json` cannot be saved either, the result stays in memory, and each look tries again. So the finished work is not paid for again, but for the cases below.

A write that fails leaves the card as it was ([A write that is cut off](shared-files.md#a-write-that-is-cut-off)).

rolecrawl writes only the status, `why_failed` and `added` of a card you add. It never treats the card as a role note, even when a view of your own gives it `company` and `role`. So no command stops for one. A note directly in `Roles/` is a card you add while its `status` is To add, Adding, Add failed or Added. The code calls it a `stub`. Obsidian also gives the card an empty `location`, which is ignored. `why_failed` and `added` are emptied when the card is added again.

#### A card once its role is there

The role has the advert, so the card has done its work. A minute after it reaches Added, its note goes to the bin, under the role's name. The Log in the role's `Application` note says where. So `Roles/` has one entry for the role, and not two ([decision 0048](decisions/0048-a-spent-card-goes-to-the-bin.md)). The same happens when the tracker had the role already.

Only a card that is certain to be done with goes. The watcher writes each one down in `watch.json` before the card says Added. These stay in `Roles/`:

- a card in Add failed, as you have to correct it
- a card that you renamed, or moved to another column
- a card that you typed in after the watcher took it for adding, if only a date
- a card with a property of your own that has a value, such as `referral: Sam`, or with a comment among its properties
- a card whose text is not in the role's `Ad` note, to the last letter. The tracker may know the role from another site's advert, by its company and title. Or cleaning the text took something out as a tag, such as an address in `<…>`. It also leaves out what follows the first 200,000 characters
- a card whose role is no longer in `Roles/` or `Archive/` under the name it was given
- a card with no entry in `watch.json`. An earlier version left it at Added, or that file was lost or could not be saved

When a card cannot be moved yet, it stays at Added, and the watcher tries again every minute. It does so after a restart too. The disk may be full, another program may hold the note, or `documents_dir`, where the bin is, may be away. The role's Log says which. A drive that is away can leave an empty folder in its place. So an empty `documents_dir` counts as away while a card on the board is at Ready to apply, Draft failed, or Applied and later. With no such card, the note goes into that folder, and the drive hides it once it is back. The advert is in the role's `Ad` note all the same.

**A card that comes back is not paid for again.** A sync tool can bring back a note that has moved, under its own name or as a copy in conflict. So `watch.json` keeps the link of every card that was added, with its role:

- **A card at To add with such a link** goes to Added at once, also when you made a second one yourself. Nothing is fetched, and the AI is not asked. When the text in it differs from the role's advert, it goes to Add failed, and says what to do.
- **When the role is gone,** the card goes to Add failed and says so. Move it into To add once more if you want the role again.
- **A card that comes back at Added** stays there. So does one that comes back into To add within a day, once it is at Added again, when its text is the same. A sync tool and rolecrawl never pass a card back and forth.

#### When a card can be paid for twice

The watcher can still repeat the AI's work on a card by itself when:

- it stops while the AI is reviewing the card
- it stops after the review, before `watch.json` could be saved
- the shared files stay busy, a check stops the add, or the vault goes away before the role is written. Each try can repeat the review and research, up to three tries in a row
- the card's entry in `watch.json` is damaged. The entry is dropped, and the card goes back into To add
- `watch.json` was lost, you deleted the role, and a sync tool then brings its card back into To add
- it stops during a draft, `./rolecrawl draft` is killed, or the vault goes away before the draft is recorded. The card goes back into To draft once, and is drafted again ([A draft that is cut off](shared-files.md#a-draft-that-is-cut-off))
- the AI is out of reach, or a limit is met, partway through a draft. The card goes back into To draft, and is drafted from the start later

<a id="role-folders"></a>

## 📁 Role folders

Each role is a folder of five notes, and each answers one question: `Index`, `Company`, `Application`, `Preparation` and `Ad` ([Role notes](../board-reference.md#role-notes) lists what each holds). Every role has the same headings and rows in the same order, and one with nothing in it says so ([decision 0067](decisions/0067-one-format-for-every-note.md)).

Each fact has one home:

| Kind of fact | Where it lives |
|---|---|
| A value the tracker sorts or filters by (location, pay, ratings, dates, status) | A property of `Index` |
| Why a value is what it is | The body of `Index` |
| Anything about the employer | `Company` |
| Whether the application is ready, and what was done | `Application` |
| Anything for an interview, and all that the letter is written from | `Preparation` |

The `Ad` note keeps the advert word for word, because adverts get edited or taken down. It's the copy you applied to.

The pipeline never writes below `Index`'s "My notes" heading: that part is yours. Drafting reads it from the last line with that heading, so text above it can never pass for your notes. The daily run fills `Company` from the light research, and the research before an application replaces it with a deeper one. What it replaces and `cards.json` knows as rolecrawl's own goes. A copy is in the bin when the old text has a source that the new one lacks. Any other text may be yours, so it is folded under "Earlier research" at the end of the note ([Role notes](../board-reference.md#role-notes)).

The Log says what was done, in about 20 words for each entry of a draft. What to reread, what failed and why a draft stopped are under "Reread before you send" (`draft.record` and `draft.say_stopped`).

`layout.py` holds every heading, row and limit of words. A role from before decision 0067 has the layout of `roles.py`. Each function that changes a note asks `layout.fixed` which it is, and writes in the layout that is there.

No note rolecrawl writes has a title heading, because Obsidian shows the file name above it ([decision 0018](decisions/0018-tracker-file-names-and-no-title-headings.md)). Obsidian calls that the inline title. It ["acts as a heading within Obsidian but does not add a heading to your note"](https://obsidian.md/help/settings). It is an Obsidian setting, "Inline title", so turn it on if your notes show no title. `Evidence.md` is your own file, so its template does start with a title. `./rolecrawl init` offers to take the titles out of notes written before 5.1.0.

The tailored CV and cover letter are saved in the role's own folder, beside its notes. So they sync with the vault and open on any device. Set `documents_dir` to keep them in a folder of the same name outside the vault instead. When a role is drafted again, its earlier draft stays there until the new one is written, and then goes to [the bin](../undo.md#the-bin). It goes there too when you [move the card back](../applications.md#moving-a-card-back).

Where some of what a note holds comes from:

| What | Where it comes from |
|---|---|
| `company` in `Index` | The name is the one the AI's review gives, when the advert, its link or its job board has it. Otherwise it is the name the advert was collected under, the one you typed, or the link's host |
| `values` in `Index` | The review rates it from the advert. The light research reads the company's own pages, and replaces that rating when it finds enough to say |
| `source` in `Ad` | Where the text was read: the job board or feed, `careers` for a company's own page, or `pasted`. So it differs from `Index`, where a role you added has `by hand` |
| `found_on` in `Ad` | The feed's link, for an advert first found on a job feed. For Himalayas that is the advert's link too, and `Index` shows the employer's own page |
| Summary, Fit, "Before you apply" or Details in `Index`, and "Gaps for the letter" in `Application` | An earlier version. Such a role keeps the sections it has, until [`init` moves it](#what-init-moves-and-changes) |

### The files in the vault, and how they are named

| File | What it is |
|---|---|
| `<tracker_folder>/Tracker.base` | The tracker: Pipeline, Open roles, Applied and All roles. A tracker made before 5.1.0 has `Job search tracker.base`, which is used until you [rename it](../upgrading.md#rename-the-board). With both, `Tracker.base` is used. Only `./rolecrawl tracker` and `./rolecrawl init` write this file: a run and the watcher never do |
| `<tracker_folder>/Status values.md` | A note whose `status` lists every one, so that Obsidian offers them all when you type a status. It is not a role, and no view or count has it. Obsidian warns there that the property has another type, which is expected. `./rolecrawl init` offers to write it when it is missing or lacks a status. `./rolecrawl tracker` writes it too, with everything else of the board, over any view you changed. A note of your own with that name stays |
| `<tracker_folder>/Status.md` | What needs you, as `./rolecrawl status` says it, or that nothing does. Then the last and next run, the watcher, any drafting, and the AI with its cost and calls. A run that stops at a terminal does not write it, and nothing does while the vault is away |
| `<tracker_folder>/Roles/<Company>, <Role> - <Location>/` | A role's notes ([Role notes](../board-reference.md#role-notes)), and its tailored CV and cover letter as HTML and PDF |
| `<tracker_folder>/Roles/<title>.md` | A card you made with the plus on To add ([Cards you add](../board-reference.md#cards-you-add)). It goes to `.bin/` a minute after it is Added |
| `<tracker_folder>/.bin/<role's folder>/<date>-<time> <what>/` | [The bin](../undo.md#the-bin): earlier drafts, cards you added, and what you moved a card back from, for `keep_binned_days`. `About this.txt` in each folder says what is there and when it goes |
| `.../Earlier documents/<date>-<time>/` | Inside a role's folder: the CV and cover letter from before a new draft, for a role you applied for. A file of your own that had the new draft's name goes there too. Nothing deletes them |
| `.../.applied` | Inside a role's folder: a hidden text file that says you may have applied, so its documents [never go to the bin](../undo.md#what-is-deleted-and-what-never-is). It is not listed as a document |
| `<tracker_folder>/Archive/` | The roles you moved to Not applying, in the same layout |
| `<tracker_folder>/Runs/<date>-<time>.md` | One note per run, named by when it started, such as `2026-12-23-1830.md`. If that name is taken, the seconds are added. A note that is there is never replaced. Notes named by the date alone come from earlier versions, and stay as they are |
| `.obsidian/snippets/job-tracker.css` | The colours of the tracker's pills. `./rolecrawl tracker` writes it, and `./rolecrawl init` offers to when it is an earlier version's. One you changed here stays, unless you have [your own copy of the template](../customising.md#change-a-file-for-yourself), which replaces it. The rename of Generate replaces it too. Whatever replaces one you changed first copies it to `~/.local/share/rolecrawl/backups/` |
| `.obsidian/types.json` | Obsidian's property types. `./rolecrawl tracker` adds the role properties and keeps the rest. It makes `draft_when_added` a checkbox and `status` text, in every note of the vault. If you gave `status` a type of your own, that stays. A device that does not sync this folder needs [the type of `status` set by hand](../vault-sync.md#a-device-that-gets-no-obsidian-folder) |

With `documents_dir` set, the tailored documents go in `<documents_dir>/<Company>, <Role> - <Location>/` instead of the role's folder. `Earlier documents` and `.applied` go there with them, and the bin is `<documents_dir>/.bin/`. While the role's folder there is missing or cannot be written to, `.applied` goes in the one in the vault.

The CV is saved as `<Your name> - <Company>.html` and the letter as `<Your name> - Cover letter (<Company>).html`, each with its PDF beside it.

These folder and file names are made from the company, the role, the location and your name. The rules are the same on every system, so a vault that syncs to Windows never holds a name Windows cannot open:

| Rule | What it means |
|---|---|
| Characters left out | Any that a file name cannot hold on Linux, macOS or Windows, Obsidian's `#`, `^`, `[`, `]` and `%%`, and control characters. So are characters no one can see: zero-width spaces and the marks that set a text's direction. Those that join an emoji, or the letters of a word in Persian or Hindi, stay. A tab or line break becomes a space |
| Spaces | Runs of spaces are closed up |
| Length | A role's folder name is cut at 120 characters. Only the first 100 characters of a company go into a document's name. A name of over 255 bytes is cut to 240, as most systems take no more: 85 Chinese characters are 255 bytes |
| The end of a folder's name | Dots and spaces there are dropped, after the cut |
| Names Windows keeps for devices | `CON`, `NUL` and the rest get a `_` after them, before a dot too: `NUL.txt` becomes `NUL_.txt` |
| Nothing left | The name is `Untitled` |

So a company called `Acme / Labs` gives `<Your name> - Acme Labs.html`. A name that breaks none of these rules is used as it is. Documents saved under your name as you typed it are still found.

Names are cut only at those lengths, and never to fit a path. On Windows, a path of 260 characters or more stops the command with a message, unless long paths are on.

### Nothing in a note loads or runs

An advert's text and the AI's answers are written into the notes as Markdown. That covers the role's notes and the run note. A stranger wrote the advert, and it can steer what the AI writes. So anything Obsidian would load, embed or run is escaped first, and shows as the characters it is (`roles.inert`).

| In the advert or the answer | In the note |
|---|---|
| An image, `![](https://…)`, or an embed of another note, `![[…]]` | A `!` and then a link, which loads nothing until you click it |
| HTML, such as `<img>` or `<iframe>` | The tag as text |
| A link to anything but a web page or an email address, such as `obsidian://` or `file:` | The link as text |
| A code block, in a list or a quote too | The code, without its language, so no plugin such as Dataview runs it. A `<`, `!` or link in code shows a `\` before it |
| A Dataview inline query, or a Templater command, in the text or a property | The query or command as text |
| A heading of one or two levels, from the AI | The heading as text, so it cannot start a section of its own. The `Ad` note keeps the advert's headings |
| A title, a reason or a log entry over several lines | One line, so nothing in it can start a block |

Links to web pages and email addresses are left as they are. So are lists, tables, bold and italic, callouts, footnotes and smaller headings. So an honest advert reads as it did. One with a picture shows a `!` and a link to the picture instead.

<a id="the-board"></a>

## 📋 The board

The Pipeline view is the board, with a column per status. A card shows only what decides your next move ([The board](../board-reference.md#the-board) lists the fields). It shows each role's `Index`, and the cards you add in To add, Adding and Add failed. The table views show `Index` notes only. The board also has "Advert link" and "Draft when added", the two fields a card you add needs. Obsidian gives a new card a key only for the fields the board shows. A field with no value still takes its space on every card. So a closed advert, a closing date and a changed advert have no field of their own. Each comes after the pay, when there is one. That keeps the cards short enough to scan.

### What the board relies on in Obsidian

The board is a view of Obsidian Bases, and adding a card from it uses what Bases does with a new note. Obsidian's help covers only part of that. The rest was found by trying it on a desktop, in Obsidian 1.15.1, and in 1.16.2 for the last five rows. The mobile app is not tested. Try these again when Obsidian changes:

| What Bases does | What rests on it | In Obsidian's help? |
|---|---|---|
| The plus on a column makes `Untitled.md`, then `Untitled 1.md`, in the folder that the base's `file.inFolder(...)` filter names | A card you add lands in `Roles/`, where the watcher looks | No |
| The new note gets `status:` with the column's name, and an empty key for each plain note property the view shows. A formula field gives no key | The card has "Advert link" and "Draft when added" to fill in | No |
| The card shows only if the filters let the note in | The filters admit a card you add in To add, Adding and Add failed | No |
| A view's filters and the base's are joined [with an `AND`](https://obsidian.md/help/bases/syntax) | The base's filter lets in both kinds of note, and each table view narrows it to `Index` notes | Yes |
| ["If present, only groups whose values are listed are shown, in that order."](https://obsidian.md/help/bases/syntax) This is about `groupOrder` | rolecrawl lists every column there. One left out would not show | Yes |
| A column in `groupOrder` shows even when it is empty | You can drag a card to an empty column | No |
| Dragging a card writes the note once, with its status changed. Quotes in other properties may change, and no words do | The watcher can tell [that you moved a card back](#how-the-watcher-tells-that-you-moved-a-card-back) | No |
| A property has no list of options. Obsidian offers the values that notes in the vault have | [`Status values.md`](../files.md#in-your-vault) holds every status, so all of them are offered in a note's properties | No |
| A property with no type in `types.json` has the type of the note saved last, or of the first note read when Obsidian starts. So a list in one note can make it a list in every note. An open vault takes in a change to that file within a second | `types.json` says that `status` is text | No |
| Where `status` counts as a list, a card you drag or add is saved with a list of one status. The columns and the filters take it for that status, so it shows wherever it would as text. A role with two statuses has no column, and both Open roles and Applied show it. A card you add with two shows nowhere | rolecrawl reads a list of one as that status, and leaves a card with two alone. [A device that does not sync `.obsidian`](../vault-sync.md#a-device-that-gets-no-obsidian-folder) needs the type set by hand | No |
| A click or `Enter` on a formula's cell in a table opens the formula to edit. On a property's cell, it edits the note | Open roles and Applied show `status` itself, not its coloured badge, so it can be [changed without dragging](../daily-use.md#move-a-card-without-dragging) | In part |

<a id="the-watcher"></a>

## 👀 The watcher

`./rolecrawl watch` is what makes the board do things. Moving a card to another column in Obsidian rewrites the `status` property of that role's `Index` note. The watcher reads every `Index` note's status every two seconds and acts on what it finds ([What the watcher does](../board-reference.md#what-the-watcher-does)). It reads every card you add in `Roles/` too ([From the board](#from-the-board)).

Nine rules keep it safe beside a sync tool and beside you:

- A note changed in the last three seconds is left for the next look, so a sync has finished writing it.
- A card you add is left alone until it has been unchanged for 30 seconds, so you have finished typing.
- A status is only changed if it is still the one the work started from. If you move a card while it's drafting, your move stays. The same rule applies to `./rolecrawl draft`, `./rolecrawl restore` and every other command that sets a status.
- A draft writes new files, and its own `Application` and `Preparation` notes. It never rewrites an `Index` body.
- One watcher runs at a time on a computer. A second one stops with a message, so no card is acted on twice.
- Each card is handled on its own. A role whose `Index` cannot be read or acted on is reported once and skipped. The container's health check fails until it can be. An unreadable card you add, or a note that is only in the cloud, is skipped too, and the watcher still counts as healthy.
- It keeps running when the disk is full, when the vault is away, and when `config.toml` gets a mistake. It logs each failure once and keeps trying, so work that waited goes on by itself once that is over. [Its heartbeat](board-and-watcher.md#when-the-heartbeat-is-old) grows old meanwhile, if it cannot be written or the cards cannot be read.
- Windows refuses to move a file that another program has open. So there, moving a folder or replacing a saved file waits up to two seconds for it. A role in Not applying whose folder is still held stays on the board. The folder moves whole or not at all, so nothing is ever half moved. The log says so once, and the next look tries again. After 2 hours, one alert names the folder, and the watcher keeps trying.
- A role moved out of `Roles/` while it's being researched or drafted is left where you put it. Its notes and card are not written back, the watcher's log says so, and no alert is sent. Drafts already saved in `documents_dir` stay there.

It polls rather than listening for file events. With a few dozen small notes that costs nothing, and it behaves the same on every file system and inside a container. It also never misses a note written into a folder made a moment before, as a program that waits for file events can.

Obsidian does its half without help: it ["automatically refreshes your vault to keep up with any external changes"](https://obsidian.md/help/data-storage). So a card the watcher moves changes column in front of you.

Archived roles are off the board because the tracker only reads `Roles/`. They are still read for two things. A run treats them as known, so a role you passed on stays off the board when its advert is edited. And the calibration report counts them.

The watcher reads `config.toml`, the key file and four [lists of your own](../customising.md#lists) again when one of them changes: `hosts.toml`, `market-pay.toml`, `places.toml` and `tools.toml`. After a mistake it also reads them again every minute, as a file whose rights you put right has the same time and size. Work in progress ends on the settings it started with, and no other card is started meanwhile. So no draft is made with half of one and half of the other. A run and a command that drafts, adds or researches end on the settings they started with too. `monthly_budget` and `max_calls_per_day` are the exception: whoever lowers one means now. While one of these files has a mistake, the watcher keeps what it had before of them all. It tells you at once, as stopping would leave your cards waiting.

On a Linux desktop, `./rolecrawl schedule` installs it as `rolecrawl-watch.service`, a systemd user service. It starts when you log in, and starts again if it stops with an error. On macOS it installs a LaunchAgent instead, which starts `watch --runs` at login and starts it again however it stops ([Schedule it on macOS](../operations.md#schedule-it-on-macos)). On Windows a Task Scheduler task starts it at logon ([Schedule it on Windows](../operations.md#schedule-it-on-windows)).

With `--runs`, the watcher also starts the daily run at each of `run_times` on `run_days`. The run is a separate process, so a run that fails never takes the watcher down. That's for a machine with no systemd timer: a container, a Mac or Windows. A run missed while the watcher was off is caught up once, the same day. So is a run that was cut off because the watcher stopped, at most once a day. A run that outlived its watcher is waited for, and is started again only if it was cut off too. One missed for longer is skipped. Little is lost, since the next run reads every advert that is still open. Only one run goes on at a time on a computer: a second stops with a message, as both would pay for the same reviews. A run with `--no-review` pays for nothing, so it holds up no other. The watcher stops a run it started that is still going after 150 minutes. An alert and a line in `Status.md` say so. It never stops a run it did not start. For one that goes on as long, one alert and `Status.md` name the process to end. Use either `--runs` or `./rolecrawl schedule` on one machine, never both.

macOS and Windows can also start a program at a set time, and rolecrawl does not use that. The LaunchAgent and the Task Scheduler task only start the watcher when you log in, and the watcher starts each run. So each system has one thing to install, and both share one rule for a missed run. Both are set to run only while you are logged in, so no run starts while you are logged out.

### What the watcher does, case by case

`./rolecrawl watch` reads every `Index` note's status every two seconds and acts on what it finds:

| Status it finds | What it does |
|---|---|
| To add, on a card you add unchanged for 30 seconds, with an advert link | Sets Adding and adds the advert, one card at a time, as `./rolecrawl add` does. Then sets Added, with `added` linking to the role, or Add failed, with the reason in `why_failed` |
| To add, on a card you add unchanged for 30 seconds, with no advert link | Sets Add failed, with "Paste the advert's link into Advert link. Paste its text below if the page cannot be read." |
| To add, on a card you add with a link that was added before | Sets Added, with `added` linking to the role it became, and asks the AI nothing. When that role is gone, or the card's text differs from its advert, sets Add failed, and says what to do |
| Added, on a card you add whose role the watcher added or found | After a minute, puts the card's note in [the bin](../undo.md#the-bin), under the role's name, and says so in the role's Log. When it cannot, tries again every minute. A card that is [not certain to be done with](#a-card-once-its-role-is-there) stays |
| To add, while a check before work stops (role notes in an older layout, an unfilled `Evidence.md`) | Leaves the card in To add, and holds adding for 30 minutes, with one alert giving the reason |
| Adding, when the AI is out of reach | Sets To add again, and holds adding for 30 minutes. For the day's limit of calls, it holds drafting too, and until midnight. After that, no card you add moves until the AI has [answered a short question](ai-calls.md#when-the-ai-is-out-of-reach) |
| Adding, when the shared files stay busy for a minute | Sets To add again, and tries it at the next look. The third try in a row that ends this way or at a check sets Add failed instead, with one alert. A success, any other failure or the AI being out of reach starts the count again. So does a restart of the watcher, or renaming the card |
| Adding, when a check stops it | Sets To add again, and holds adding for 30 minutes, with the alert "Adding is waiting". This counts towards the same three tries as busy files. The third in a row sets Add failed, with "A check stopped it three times in a row", and what to do. The log gives the check's message. That third stop sends "An advert could not be added", and does not hold adding |
| Adding, when the vault goes away before the role is written | Once the vault is back, sets To add again and adds it. [The AI's review can be paid for again](#when-a-card-can-be-paid-for-twice). This counts towards the same three tries as busy files. The third in a row sets Add failed, and says to check the vault's drive or sync tool |
| Adding, on Windows, when the role's folder would have a path too long | Sets Add failed, and says to move the vault to a shorter path or turn on long paths |
| Adding, when anything else stops it | Sets Add failed, with "Something in rolecrawl went wrong", and what to do |
| Adding, when the card's note cannot be written once the work ends | Keeps the result, and writes it at a later look, even after a restart or under the card's new name. It is reviewed again only in [these cases](#when-a-card-can-be-paid-for-twice) |
| Adding, when it starts, or once nothing is being added | A stopped watcher, or a rename, left it there. Sets the result it kept for the card. If it kept none, sets To add again |
| Adding, when the watcher stopped after the AI's review | Sets Add failed when it starts again, with "The watcher stopped after the AI's review and before the role was added." You choose whether to pay for another review, but for [these cases](#when-a-card-can-be-paid-for-twice) |
| Shortlisted, on a role that was at Ready to apply or Draft failed | After a minute, puts its CV and cover letter in [the bin](../undo.md#the-bin), and says so in its Log. They stay when an employer may have them, or when you changed them after the move. So they do when it is [not certain that you moved the card](#how-the-watcher-tells-that-you-moved-a-card-back). The Log says which, except when rolecrawl [did not know where the card was](../undo.md#when-a-card-moves-back-and-nothing-goes) |
| To add, on a role | After a minute, does the same with its documents, if it was at Ready to apply or Draft failed. Then sets Adding, reads its advert and researches its company again, in turn with the cards you add. The old research goes to the bin once the new is ready. Then sets Shortlisted. A card you moved meanwhile stays where you put it, and gets the new research |
| To add or Adding, on a role, when it is not certain that you moved the card | Sets Shortlisted, or the column it was in before both when that was Draft failed, Ready to apply or one after it. A role you move to Adding yourself always goes back so. It takes nothing away. The Log and the alert "A company was not researched again" say so |
| Adding, on a role, when its advert has closed or cannot be read, or the AI's research fails | Sets Shortlisted, and keeps the old research. The Log and the same alert give the reason |
| Adding, on a role, when the AI is out of reach | Sets To add again, and holds new research of a company, as adding is held for a card you add |
| Adding, on a role, when it starts | A stopped watcher left it there. With the AI's answer kept, writes that into the notes. When it stopped while the AI was at work, sets Shortlisted, keeps the old research and sends the same alert |
| Any status, on a role whose notes could not take its new research | Keeps the AI's answer, and tries every minute to write it. After 10 minutes, sends the alert "New research is waiting", once. The Log says so too, unless it is in the note that is held. A card at To draft waits for it |
| To draft | Sets Drafting, then drafts the role ([Drafting](../how-it-works.md#drafting)). Up to `draft_workers` roles at once: the other cards wait at To draft |
| Not applying | After a minute, moves the role's folder to `Archive/`, beside `Roles/`. The minute lets you put right a slip. `./rolecrawl restore "<Company>"` brings it back, as Shortlisted. It writes `.applied` first, as you may have applied for the role |
| Applied, on a role you moved there with no date in `applied` | After a minute, writes the day you moved the card in `applied`, and changes nothing else in the note. A note that cannot be written is tried again every minute. [After you apply](../applications.md#after-you-apply) says which day it is, and when the date stays empty |
| Drafting, when it starts | Sets To draft again: a watcher stopped mid-draft left it there. A card that `./rolecrawl draft` is still drafting on this computer stays |
| Drafting, when `./rolecrawl draft` was killed on this computer, or the vault went away before a draft could be recorded | Sets To draft again, so the role is drafted once more |
| Drafting, when its draft was cut off twice in a row | Sets Draft failed, writes why at the top of `Application`, and sends an alert |
| Generate, once `init` has moved the vault to 5.0.0 | Sets To draft, in the status line alone, and logs one line naming the role. It is then drafted once, as a card at To draft. If the old name comes back after that draft ended, it sets the status the card was last at instead. So an echo from that device does not draft it again. It remembers which in `watch.json`, as it does for the cards `init` renamed |
| Any status, while `./rolecrawl init` has role notes to convert or a status to rename | Acts on no card and starts no run. It logs why once, writes it to `Status.md`, and looks again every minute. Once `init` has run, it carries on by itself. It does not stop, so its service never restarts it in a loop. `--once` stops instead, with the same message |
| Any status, while the vault is not there, or cannot be read or written to | Acts on no card and starts no run. It logs why once, looks again every two seconds, and logs once more when the vault is back. A run that was due starts then, if it is still the same day. `--once` stops instead, with the same message |
| A status that is none of the board's, on a role or on a card you add, unchanged for a minute | Changes nothing. Says in its log, in `Status.md` and in one alert that the card is on no column, and which status you may have meant. For a status of your own, one alert covers every card that has it |
| Any other status, with a draft's HTML newer than its PDF | Prints the PDF again, runs the checks and logs the result: you edited the draft |
| Any status, on a note only in the cloud (macOS and Windows) | Leaves the note unread, so it downloads nothing, and logs one line naming it. `Status.md` says how many notes it skips. Once the note is downloaded, it is acted on at the next look but one, as any other note |

Once a day, it also deletes what has been in [the bin](../undo.md#the-bin) for longer than `keep_binned_days`, unless a run did so that day. Each thing it deletes gets one line in its log.

When it sees a card in Applied, Interviewing, Offer or Rejected, it writes `.applied` beside the role's documents. When it cannot write there, the file goes beside the role's notes. So the documents [never go to the bin](../undo.md#what-is-deleted-and-what-never-is), wherever the card goes next.

### When the heartbeat is old

`logs/watch.alive` is the watcher's heartbeat. It is old when the watcher has not read every card for two minutes, or could not write the file. That can mean that the watcher stopped. It can also be running, with a note it cannot read, or a full disk. A vault that is not there, or that it cannot read or write to, makes it old too, as no card is acted on then. So does a `Roles/` folder that has gone. One that is empty, or not made yet, does not.

| What reads it | With an old heartbeat |
|---|---|
| `./rolecrawl schedule --show` | Says that the watcher is not answering, while one is running. With none running, it says so. On macOS and Windows, with a schedule installed, it says "not answering" then too. For a systemd service it asks systemd instead, and says that the board is being watched while the service is active |
| The container's health check | The container is `unhealthy`, and keeps running ([Running on a server](../deployment.md)) |
| The next watcher that starts | It counts a card you moved since then as moved while nobody watched. So the card's documents stay ([Moving a card back](../applications.md#moving-a-card-back)) |
| `./rolecrawl init`, before it changes older notes | The same, for a card you moved that the watcher has not read since |

A second watcher never starts because of it. Whether one is running goes by the lock in `working/`, not by the heartbeat. The daily run has a lock of its own, so it never starts twice either.

### What a scheduled run does

- **Schedule:** on Linux, `./rolecrawl schedule` writes one timer from `run_days` and `run_times` (`Persistent=true`), and one service that watches the board. On macOS and Windows [it works differently](#what-starts-it-on-macos-and-windows). On every system, the schedule names the folder that rolecrawl is in. After moving that folder, run `./rolecrawl schedule` again, or runs and the watcher can no longer start. With cron, put the lines it prints in place of your old ones. A copy that will not last is not scheduled: one started with `uvx` or `pipx run`, or a clone in the system's folder for temporary files. The command says how to keep rolecrawl first. Each run collects, reviews and adds. After that it looks for new companies, when `discover_every_days` says it's due.
- **The watcher:** on Linux, `rolecrawl-watch.service` runs while you're logged in, and starts again if it stops with an error. To keep it running when you're logged out, run `loginctl enable-linger` once.
- **Node:** a scheduled run and the watcher start with a bare `PATH`. So they add the newest Node that nvm installed, from `NVM_DIR` or else `~/.nvm`. That is for a Claude Code installed with npm, and for the cover letter's prose check. Node installed another way is found on the `PATH` as usual. On Windows, nvm's folder is not searched.
- **Off or asleep at those times:** on Linux, the run starts as soon as the computer wakes or you log in. On macOS and Windows, it runs on waking only if that is the same day. It first waits up to 10 minutes for the network, and logs that it's waiting.
- **Waiting for the network:** only a run nobody is watching waits, such as one the timer, cron or the watcher starts. A run you start at a terminal, a `--dry-run` or a `--no-review` run tries once and stops at once if it's offline. So does a run on a machine with no network connection at all, such as a sandbox.
- **Network problems:** if the run collects nothing, or more than 80% of sources give no answer, it stops and changes nothing.
- **Failures:** a run you start at a terminal says there why it stopped, and nowhere else. Any other run says why in `./rolecrawl status`, in `Status.md` beside the tracker, and in a desktop alert on Linux and macOS. It also tells `notify_url` and `heartbeat_url` if you set them ([Alerts](../alerts.md#every-alert)). On Linux, a crash also triggers `rolecrawl-failed.service`. Its alert says so when the run could not start, as when rolecrawl is no longer in the folder the schedule names.
- **Logs:** `pipeline.log`, `watch.log` and `discover.log` in `~/.local/state/rolecrawl/logs/`, with timestamps. Nothing deletes old lines, so they grow until you empty them. A scheduled run and a run the watcher starts keep both stdout and stderr there, so the log has every line. Each run writes `pipeline.log`, however it was started. The watcher writes `watch.log`. On Linux the journal has the same log lines, and warnings about the key file too. A review that failed, or a role research left out, points you to that day's verdicts file for the reason.
- **Disk:** each run's adverts (about 350 MB) and discards are deleted after `keep_run_files_days`. The AI's verdicts (`~/.local/share/rolecrawl/reviews/<date>_reviewed.json`) are kept, because calibration reads them all. What rolecrawl takes away waits in [the bin](../undo.md#the-bin) for `keep_binned_days`, and is deleted after that.
- **Where your files live:** your settings in `~/.config/rolecrawl/`, and what's worth backing up in `~/.local/share/rolecrawl/`. History between runs is in `~/.local/state/rolecrawl/`, and adverts a run can fetch again in `~/.cache/rolecrawl/`. None of it is in the project, so updating or deleting the code leaves it alone. [Files and folders](../files.md#where-your-files-live) has every file.

The systemd units go in `~/.config/systemd/user/` whatever `XDG_CONFIG_HOME` says, as systemd reads that variable from its own environment.

### What starts it on macOS and Windows

| | On macOS |
|---|---|
| When it runs | While you are logged in. The LaunchAgent starts the watcher at login |
| If the watcher stops | launchd starts it again, at most once every 30 seconds, however it stopped. A run it started carries on meanwhile |
| Turning it on after a time in `run_times` | That day's run starts at once, unless the watcher already started it |
| A run missed while the Mac was asleep | Run on waking, the same day only. A Mac asleep until the next day skips it |
| Logs | `~/.local/state/rolecrawl/logs/watch.log` for the watcher, and `pipeline.log` for each run |
| Where it looks for programs | In `/opt/homebrew/bin`, `/usr/local/bin`, `~/.local/bin`, `/usr/bin`, `/bin`, `/usr/sbin` and `/sbin`, in that order. It also looks for `claude` and `node` in the newest Node that nvm installed. It does not read your shell's `PATH`, so `claude`, `node` and `pdftotext` have to be in one of these |
| An older cron line | `schedule` warns when your crontab runs rolecrawl too, as each run would then happen twice. Remove the line with `crontab -e`: rolecrawl never edits your crontab |
| After updating | Run `./rolecrawl schedule` again, so the watcher starts again on the new code. A change to `config.toml` needs nothing |

| | On Windows |
|---|---|
| When it runs | While you are logged on. The task starts at your logon, in your own session |
| What it runs | `pythonw.exe -m rolecrawl watch --runs`, from the same Python folder as `rolecrawl`. The watcher opens no window. A program a run starts, such as Claude Code or Codex, may still show one briefly |
| How long it runs | Until you log off. The task has no time limit: Task Scheduler's default would stop it after 72 hours |
| If the watcher stops | Task Scheduler starts it again every minute, up to 255 times, when it counts the task as failed. Microsoft does not say whether an error exit counts, so check `rolecrawl schedule --show` |
| If it is started twice | Task Scheduler ignores the second start while the watcher runs, so there is never a second watcher from the task |
| On battery | It keeps running |
| Turning it on after a time in `run_times` | That day's run starts at once, unless the watcher already started it |
| A run missed while the computer was asleep | Run on waking, the same day only. A computer asleep until the next day skips it |
| Logs | `%LOCALAPPDATA%\rolecrawl\state\logs\watch.log` for the watcher, and `pipeline.log` for each run |
| After updating | Run `rolecrawl schedule` again. It ends the watcher, registers the task again and starts it on the new code. A change to `config.toml` needs nothing |

### How the watcher tells that you moved a card back

[Moving a card back](../applications.md#moving-a-card-back) takes work away because one property changed. A sync tool, an old copy of a note and rolecrawl itself can change that property too. So the watcher keeps what it knows of each card in `cards.json`. It takes a move for yours only when all of this is true:

- **It knew where the card was.** The first time it reads a card, it only takes notes. A role whose folder you rename is known again by its advert's link. With no link, the company and the job title stand in for it. So when a folder gets the name of a role you deleted, nothing that waited for that role is done to this one. Correcting a link looks the same, so a move or a date that waited is dropped then. New research that waited still goes in the notes, if the company, the job title and the `Ad` note are as they were.
- **rolecrawl did not move the card.** Each status it sets is written down there first.
- **The note was saved after the last time known.** Sync tools keep the time of a note, so an old copy that arrives late is older.
- **Nothing else changed with the status,** not even a tag or a property of your own. Dragging a card changes nothing else, nor does a new status in a table. A note edited on a device that was behind brings other differences too. Three changes do not count. One is a date or a time in a property of your own, as a plugin may write one there at each save. The others are what [`init` changes in older notes](../upgrading.md#give-older-notes-the-clearer-properties): `why_not` that becomes `dealbreaker`, and rolecrawl's own tag, there or gone.

The CV and cover letter need one thing more: the watcher was looking. When it saw the move, it had read the note within the last two minutes, and the note was saved within them too. Otherwise the card could have been in Applied meanwhile, and an employer could have the documents. Research goes to nobody, so a move made while the watcher was off still counts there.

Three things can still pass for your move. The bin has the work for 30 days then.

- **A device that was offline took the card to Applied and back.** When it syncs within two minutes of the last move, the watcher sees that move alone. So the documents go to the bin, though an employer may have them. Fill in `applied`, or let the device sync while the card is in Applied, and they stay.
- **A device saved an old copy again,** with the same words and a new time.
- **You ran `init` on a device that was behind,** and it gave older notes the clearer properties. Its old copy of a card gets a new time, and what `init` changed there does not count. So the watcher takes the status in it for your move, and the CV and cover letter go to the bin. Let the vault sync first.

The day that the watcher writes in `applied` rests on the same record ([After you apply](../applications.md#after-you-apply)). Writing a date takes nothing away. So other changes in the note count against it only when the watcher did not see the move happen. They can have been made days after it. A date or a time in a property of your own counts against it then too, as nobody can tell when it was written.

Research done again is paid for once, and nothing is lost on the way:

1. The advert and the role's notes are read, and rolecrawl tries whether it can write to the bin. An advert whose text you pasted comes from the `Ad` note, as its page could not be read.
2. The AI is asked. A watcher that stops during this does not ask again by itself, as the call may be paid for.
3. The answer is saved in `cards.json`, or held in memory while the disk is full. It waits there while the notes cannot take it, such as a vault that is away or a file open in another program. After a stop, it goes on from the answer.
4. Copies of the old notes go to the bin, and then the notes get the new research.

<a id="the-bin"></a>

## 🚮 The bin

[Moving a card back, and the bin](../undo.md) says what a user sees. This is what holds behind it.

### What new research and a move leave alone

- **What you typed:** "My notes", `motivation`, and any section or file of your own.
- **The rest of `Index`,** as you may have corrected it: the ratings, the pay and the summary. When the new research rates the company's values differently, the Log says so.
- **The documents of a role you applied for,** or may have ([What is deleted, and what never is](../undo.md#what-is-deleted-and-what-never-is)).
- **A draft you changed after you moved the card.** One you changed before that goes to the bin, with your changes in it.
- **A draft that was still being written when you moved its card.** A card moved out of Drafting stays where you put it. The draft is finished, as it is paid for, and the Log says that it stays.
- **Research that you changed, or that an earlier version of rolecrawl wrote.** It is folded under "Earlier research", at the end of the same note, and no draft reads it.
- **The advert you applied to.** The `Ad` note keeps its text when you may have applied, even when the page reads differently now. So does one you wrote in. Any other gets the new text, and the old goes to the bin.
- **The old research, when the new cannot be had.** The advert may have closed, its page may not be readable, or its site may have asked for a rest. An alert and the Log say why.

Until the notes have the new research, a card you move into To draft waits there, so that no draft uses the old.

In one case the Log says nothing: rolecrawl did not know where the card was before you moved it to Shortlisted. That happens the first time it reads a card, such as after an update from a version without this. It happens too when [`cards.json`](../files.md#history-and-logs) was lost, or could not be saved.

A `Research` folder holds copies of the notes that new research took text from, whole, as they were before it. That can be `Company`, `Application`, `Preparation` and `Ad`. It is never `Index`, which keeps its text.

### How the bin empties, and what it spares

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

The date in `applied` is part of the note, so it goes wherever the note goes, also where a hidden file does not. The watcher [fills it in](../applications.md#after-you-apply) when you move the card to Applied. Fill it in yourself when no watcher runs, as that date is then what tells rolecrawl. Do so too:

- when you move the card to Applied on a device that is offline. If you then move it back, the watcher [may never see it there](#how-the-watcher-tells-that-you-moved-a-card-back)
- before you move a role's documents by hand, when it is empty, as a hidden file is easy to leave behind

If you did not apply, move the card back, clear `applied`, and then delete `.applied`.

**Your own files never go to the bin.** Of a role's documents, only a page with [the name a draft gives it](../files.md#how-files-are-named) goes, with its PDF. It goes even when you edited it, so [keep a copy](../undo.md#keeping-something-longer-or-deleting-it-sooner) if you need it. Any other page or PDF stays where it is, such as a short version of your CV that you saved beside the draft. If the new draft needs its name, it moves to `Earlier documents`, and the Log says so. A draft from before you changed `company` has another name too, so it stays beside the new one.

<a id="what-init-moves-and-changes"></a>

## 🧳 What `init` moves and changes

[Upgrading](../upgrading.md) says what a user does. This is what `./rolecrawl init` moves, by the version it came from:

| Older versions | What `./rolecrawl init` does |
|---|---|
| Settings in `config.json`, in the project folder | Moves them into `config.toml`, adds the comments, and keeps the old file as `config.json.<date>-<time>.bak` |
| Data in the project's `state/` and `runs/` folders | Moves each file to the folders in [Where your files live](../files.md#where-your-files-live). A file it would write over stays where it is, for you to sort out |
| Before version 3, folders named `agentic-job-scout`, such as `~/.config/agentic-job-scout/` | Renames them. Where a `rolecrawl` folder already exists, the files move across one by one. Any it already has stay in the old folder for you to sort out. It also replaces the old systemd timer, and keeps your schedule on if it was on. It keeps a copy of any unit file you had edited |
| Before version 4, `Research` and `Application Documents` notes, and the `skills_fit`, `remote` and `mission` properties | Converts each role to `Company` and `Application` notes, and `skills`, `location` and `values`, after copying the Roles folder to `backups/` in your data folder. Anything you wrote in an `Index` under "My notes" is kept. Roles reviewed before `values` existed keep it empty |
| Before version 5, the status Generate | Renames it To draft in each role's `Index` at Generate, and nothing else in the note. It writes the tracker's views again with the new column. It copies the Roles folder and the views to `backups/` in your data folder first. A card you move while it runs stays where you put it |
| Earlier drafts in `.earlier-drafts`, a hidden folder in a role's documents | Offers to move them to [the bin](../undo.md#the-bin), where their 30 days start that day. Those of an archived role, or one you applied for, go to `Earlier documents` in its folder, which nothing deletes. So does any page or PDF that does not have [the name a draft gives](../files.md#how-files-are-named). Until you agree they stay where they are, and no command waits for it |
| Roles from before every note had the same headings | Offers to move those in `Roles/`, and puts copies of their notes in [the bin](../undo.md#the-bin). [Older roles in the format of today](#older-roles-in-the-format-of-today) has the rules. No command waits for it |
| Role notes in the older one-file layout | Offers to move each into a folder of its own, after copying the Roles folder to `backups/` in your data folder |

### The column that was called Generate

Version 5.0.0 renames the board's Generate column to To draft ([decision 0009](decisions/0009-one-vocabulary.md)). To upgrade:

1. Before you update, stop the services with `./rolecrawl schedule --off`. A 4.x watcher still running could set a card back to Generate.
2. Update, then run `./rolecrawl init`. It lists each card at Generate and the tracker's views, backs them up, and asks. Then it renames each card to To draft.
3. Run `./rolecrawl schedule`, so the services start again on the new version.

Until then, every command but `init` and `status` stops and says so. The step is done once the tracker's views name To draft. Without views, it is done once no note is at Generate. `init` still runs `migrate` and `tracker` as its own steps. The watcher waits instead of stopping, so its service never restarts it in a loop. It acts on no card, says why in its log and `Status.md`, and looks again every minute. Once `init` has run, it drafts each card at To draft, once.

After that, another device may set a card to Generate before it has synced the new views of the board. Nothing stops. The watcher renames the card To draft, logs one line naming it, and drafts it once. If that device writes Generate again after the draft, the card goes back to where it was. If that device also changed the board's views, every command stops again until `./rolecrawl init` writes them again.

Until a move is done, every other command stops. That's deliberate: a run from empty folders would review every advert again.

### The tracker's views

This version has no Follow up view, so the question becomes "Rewrite the tracker views, without the Follow up view?". No table shows Follow up on, Contact, Referral, To check, Employment, Years asked, Posted or Found any more. What your notes hold there stays in them. If you follow up from that view, say no and keep the views you have.

### The titles of older notes

It covers `Roles/`, `Archive/` and `Runs/`. In each note it removes the title and one blank line after it. Every other byte stays, My notes and the Log included. Each note is copied to `backups/change-notes-<date>-<time>/` in your data folder first. Each change is a new revision for a sync tool. `--defaults` and `--force` never do it.

| Note | What happens |
|---|---|
| The first line is exactly the title rolecrawl gave that note | It goes. An advert whose own first line is the same words is taken for that title too |
| A title you changed, or one from an older layout | It stays |
| A role whose company, title or folder you renamed | The titles made from the old name stay |
| A note that changed a moment ago, or whose role is being drafted | It is left for the next `init` |
| A card you add | Never touched |
| `Status.md` | It is not part of this. It loses its title the next time rolecrawl writes it |

### Older roles in the format of today

`reformat.py` moves them, as [decision 0067](decisions/0067-one-format-for-every-note.md) says. The AI writes `Index` and `Company` again, in one call without tools. Code moves the rest word for word, and folds the whole older text of each note under "Earlier research" (`reformat.together`). It does not judge what the new note has already. We tried rules for that, and each of them dropped something.

| Case | What happens |
|---|---|
| The answer has a link, a number or a date that the notes lack, or an amount in another currency | It is asked for once more, with what was wrong. After a second time the role stays as it was |
| The notes name a gap, and the answer has none in its lists or in what to check | The same. A sentence on it, or the word "nothing" in a list, does not count |
| The answer says that you have in part the very thing that a gap denies, as "a certificate" for "No certificate" | The same |
| The answer loses a doubt or a "not" | The same (`faithful.turned_round`). It does not look in `lacks`, `has_in_part`, `nice_to_have`, `to_check` and `not_found`, as a gap or a question says it another way |
| The answer speaks of the older notes, or gives the rating as the reason | The same |
| Answers were refused twice | `init` counts those roles at the end, and offers to move them without the AI. The next `init` asks the AI again |
| rolecrawl knows that you changed a section of `Company` | It is not sent, and the new note has your words |
| The answer says nothing for a section of `Company` that found something | The new note has the older words |
| You ticked a point | It stays in "Check before you apply". No line with a tick box is sent |
| You added a section | It stays in the open. One with the name of a new section is folded, and the new one says so |
| You added a line | It is not sent, unless it looks like one of rolecrawl's. It stays in the fold |
| An entry of the Log has over 20 words | Its main point stays, such as "Wrote the drafts, but they failed 2 checks" (`layout.ENTRY`) |
| Several entries of a day in a row say the same but for a number | One stays, with how many there were |
| "Drafting started", and a later entry says how it ended | It stays in the fold alone |
| There are documents, and the Log does not say how their checks went | "Reread before you send" says that this is not known, and how to have them checked again |
| A note has headings of both layouts, as you can use any name | It is an older one, unless it has most of the headings that only the new layout has (`layout.is_fixed`) |
| A role is being drafted, its company is about to be researched again, or a note changed a moment ago | It is left for the next `init` |
| Writing one of its notes fails, or you save one at that moment | The others get their text back, and yours keeps what you saved (`vault_files.write_together`) |
| The answer is there, and the notes cannot be written | The answer waits in `older-notes.json`, so it is paid for once |
| The AI gives no answer or the disk fails for three roles in a row | `init` stops there, and says how many are left. An answer that is refused does not count |
| You say no to the AI | The notes keep their words, under the new headings |
| `init --defaults`, also with `--force` | Moves none, as a server runs that after every update |

An entry that starts with a capital letter may be yours, so it is never shortened.

A move changes `status` in no note, and `headings.is_kept` tells `cards.json` of each write. So the watcher takes none of it for a move of yours.

### The properties of older notes

| In an older note | After the change |
|---|---|
| `why_not` in `Index`, and the board's Why not column | `dealbreaker`, and Dealbreaker. What you wrote there stays as you wrote it |
| rolecrawl's own tag, such as `job-role` | It goes. `tags` goes too, unless it has a tag of yours |
| `depth` in `Company` | It goes. The note's first sentence says "Quick research" or "Full research" instead |

It covers `Roles/`, `Archive/`, `Runs/` and the tracker. Each file is copied to `backups/` in your data folder first. Every other line stays, except in a note with no property but the tag, as most `Application` notes are. That one loses its two `---` lines and the blank line below them too. From a script, `./rolecrawl init --defaults --force` does it without asking.

| Case | What happens |
|---|---|
| You say no, or have not run `init` | A reason in `why_not` still counts in `calibrate` and is in the CSV export. The tracker's Dealbreaker column does not show it. `init` says how many notes that is before it asks about the tracker's views, and `./rolecrawl tracker` says so too |
| A note has both names, as when another device still has the tracker's older views | The two reasons go on one line in `dealbreaker`, with `; ` between them |
| One of the two cannot be read for certain, or has a comment beside it | Both stay, and both are read. When it has other changes to offer, `init` says how many notes that is |
| You changed `Tracker.base` | `why_not` becomes `dealbreaker` wherever the file names it, so a filter or a formula of yours goes on working. The label "Why not" becomes Dealbreaker, and one of your own stays. A file that names both properties stays whole |
| `tags` has a comment at the start of a line, with more of the list below it | That note keeps its tags, rolecrawl's too |
| A note that changed a moment ago, or whose role is being drafted | It is left for the next `init` |
| A card you moved while the watcher was off | `init` keeps when you moved it. So the watcher still undoes the work or fills in `applied`, as it would have without `init` |
| What rolecrawl knows of a card cannot be saved, as on a full disk | Its `Index` note is left for the next `init`. Changed now, it would look like a card you had just moved |
| A card you add, or a note of your own in a role's folder | Never touched |
| `Status.md` | It is not part of this. It loses its tag the next time rolecrawl writes it |

<a id="alerts"></a>

## 🔔 Alerts

You hear once about each thing to do or to decide: a run that stopped, new roles, a draft that failed or is ready. A run that added no role sends nothing to `notify_url`. Drafts that are ready make one alert, once no other can be written, so three cards never make three. Reading an advert never sends an alert by itself. [Every alert](../alerts.md#every-alert) is the list for users, and [When each alert is sent](#when-each-alert-is-sent) has every case. An alert can never stop the pipeline: if one fails to arrive, the work carries on. A draft's alert and log lines never quote your letter, your CV or your evidence. A failed check can quote a line of your letter, so only your own `Application` note gets the details. The one exception is a first failure built only from fixed text and numbers, such as a page count, which the alert names.

Two things tell you when no alert can:

- `./rolecrawl status` opens with what needs you, such as a run that stopped, a watcher that no longer answers or a card on no column. `Status.md`, beside the tracker, opens with the same words, for a phone or another computer. It also shows which roles are being drafted, or which work is waiting and why. A note cannot see that its own writer has stopped, so its last lines say how to tell. It is rewritten only when something in it changes, and never while the vault is away.
- `heartbeat_url` is fetched after every run that finishes, with `/fail` added after one that stops. A monitoring service such as [Healthchecks.io](https://healthchecks.io/docs/http_api/) can then tell you when the runs themselves have stopped. A stop is reported there and by an alert before `Status.md` is written, and one that fails never stops the others. So a full disk is still reported. Nothing running here can report that.

### When each alert is sent

| What happened | Alert | What the pipeline does |
|---|---|---|
| A run stopped (no network or vault, settings to fix, the AI out of reach, or [every review failed](../how-it-works.md#when-a-review-fails)) | "The run stopped", with the reason, and whether the next run makes up for it | An advert that was not reviewed is not remembered as seen, so the next run covers it. Roles found before the AI went out of reach are added first |
| On Linux, systemd could not start a scheduled run: rolecrawl, or the Python it ran on, is no longer where the schedule looks | "The run could not start", with how to schedule it again and how to turn it off. On the desktop only | No run starts until you do one of the two |
| `./rolecrawl watch --runs` stopped a run that was still going after 150 minutes | "The run stopped", with that reason | The next run reads the adverts it did not finish |
| A run is due, and `./rolecrawl watch --runs` has found no vault for 10 minutes | "The run stopped", with what to check. Once for each run that is due | The run starts once the vault is back, if that is the same day. If not, the next run is the next one due |
| A run that the watcher did not start is still going after 150 minutes, and a later run or the watcher finds it | "The run stopped", with when that run started. Once for each such run | No other run starts until it ends. Restart the computer, or end the process that `Status.md` gives the number of |
| A draft still failed its checks after being written three times, or stopped before it finished | "A draft failed", naming the role. When the first failure quotes nothing of yours, such as a page count or a missing PDF, it names that too | The card moves to Draft failed; the role's `Application` note says why. A draft that stopped before writing there has the details in the watcher's log |
| The AI is out of reach while drafting or adding: not signed in, a usage limit, the month's budget, the day's limit of calls | "Drafting is waiting", "Adding is waiting" or, for the day's limit of calls, "Drafting and adding are waiting", once for each reason | The card goes back into To draft or To add. That kind of work pauses for 30 minutes, or until midnight for the day's limit. Then the watcher [asks the AI a short question](../how-it-works.md#when-the-ai-is-out-of-reach), and pauses again until it is answered. `Status.md` says which work is waiting too, with the reason |
| A card you add went to Add failed | "An advert could not be added", naming the card, with the reason and what to do in fixed words. When more than one fails before the last is tried, one alert says how many: "5 adverts could not be added". It gives the reason when they share one. It comes at most 10 minutes after the first failed | The card waits in Add failed until you move it back into To add. Its `why_failed` has the whole reason |
| A role you moved back into To add keeps the research it had. Its advert has closed or cannot be read, a check stopped it, the research failed, or it was not certain that you moved the card | "A company was not researched again", naming the role and the reason in fixed words | The card goes back to Shortlisted, or to where it was when the move was not certain. The Log in the role's `Application` note has the whole reason |
| For 10 minutes, a role's notes could not take what came of researching its company again. Another program has one open, or the disk is full | "New research is waiting", once, naming the role. The Log or the watcher's log says which note | The watcher keeps the AI's answer and tries again every minute, with no second call. The card waits in Adding or To draft meanwhile. A restarted watcher waits 10 minutes afresh |
| A check before work stops adding: role notes in an older layout, an unfilled `Evidence.md` | "Adding is waiting" too, once, with what to put right. For a rarer check, it sends you to the watcher's log | Cards stay in To add, and adding pauses for 30 minutes |
| A role's `Index` is unreadable, or another of its notes is not UTF-8 text | "A card is being skipped", once for that card | Every other card carries on |
| On Windows, a role's folder in Not applying has been refused a move to `Archive/` for 2 hours | "A card cannot be archived", once for that folder, naming it | The watcher tries again at every look. Once the folder moves, or its card leaves Not applying, a later refusal waits 2 hours afresh. So does a restarted watcher |
| A card's status has been none of the board's for a minute, so the Pipeline does not show it | "A card is on no column", naming the card, its status and the one you may have meant. Once for each card, or once for each status of your own | The card stays as it is. `Status.md` lists it until its status is one of the board's |
| `config.toml`, or a list of your own that a card needs, was changed while the watcher runs, and has a mistake | "Your settings need fixing", once, naming the settings to fix, or two of them and how many more. A mistake in a list, or elsewhere in `config.toml`, gives the file's name | The watcher keeps the settings from before, and starts no run. Once the files are right, it uses them by itself, and makes the run that was due. A run that a timer or you start stops, as above |
| A run or the watcher cannot start, as a list of your own that it needs has a mistake | "Your lists need fixing", naming the files. It comes once for each mistake, whichever of the two meets it first, and not at each new start. When it reached nobody, such as with no network yet, each later run tries again. So does the watcher, further and further apart, and then at each 60th start | No advert is fetched and no card is acted on. `Status.md` says what is wrong in the list, and also as the last attempt of a run. For another computer that shares the vault, it says that a watcher cannot start ([decision 0081](decisions/0081-whose-stop-it-is.md)). The heartbeat fails at each run. Once the list is right, the watcher works again from its next start. systemd, macOS and the container start it by themselves. With cron it stays stopped, and Windows tries for about four hours at most, [if it does at all](#what-starts-it-on-macos-and-windows) |
| A note was being written when rolecrawl stopped, and has been changed since, or is not there | "A note could not be finished", naming the note and the folder with its full text | The note stays as it is. Copy what is missing from its file in `backups/unfinished-notes/` |
| A run added roles | "4 new roles, 2 rated High". It names no company. The desktop has it at the end of every run, with what closed and what went wrong, and "No new roles today" when there are none | The cards are in Shortlisted |
| One draft is ready, and no other can be written now | "Draft ready", naming the role | The card is in Ready to apply |
| More than one is ready, and no other can be written now | "3 drafts ready", naming none. A draft that failed has its own alert | The cards are in Ready to apply. One you have moved on is not counted |

`notify_about` in [Configuration](../configuration.md#housekeeping) says which alerts you want. The last three rows are `"new roles"` and `"drafts"`. Every other row is `"problems"`. Nothing tells you of new roles or a ready draft when you see the work end in your terminal. That is so for `./rolecrawl run`, `./rolecrawl draft` and `./rolecrawl watch --once`.

Alerts go to `notify_url`, and to a desktop notification: through `notify-send` on Linux, where it is installed, and through `osascript` on macOS. Windows shows no desktop alerts from rolecrawl, so set `notify_url` there. A scheduled run that was killed cannot send an alert. On Linux, systemd then sends "The run stopped" for it, without the reason. A run you start yourself at a terminal shows its stop on screen instead, and leaves `Status.md` as it was. A run counts as started at a terminal when its stderr is one, even with its input from a file.

On Linux, the unit file that systemd alerts from holds the full address of the mark. So after rolecrawl's folder has moved, `./rolecrawl schedule` puts the address right. A notification program that fails to start, or takes over 10 seconds, is logged by the alert's title.

<a id="the-csv-export"></a>

## 📤 The CSV export

`./rolecrawl export` writes every role's properties as a CSV file, for a spreadsheet or another program. The vault stays the only record of your search. The CSV is a copy of it at one moment, and nothing ever reads it back.

So a card you move afterwards is not in the file until you export again. Editing the file changes nothing in the vault. A spreadsheet that saves the file can also drop the `'` that keeps a formula from running. That is one more reason it is never read back.

The export reads each role's `Index` note and writes nothing in the vault.

The file follows [RFC 4180](https://www.rfc-editor.org/info/rfc4180/), in Python's `excel` dialect. Fields are separated by commas. A field holding a comma, a quote or a line break is put in double quotes, and a quote inside is doubled. Every record ends in CRLF, the last included, on every system. The text is UTF-8.

A file written with `--output` or by `tracker_csv_file` starts with the UTF-8 byte order mark, so Excel reads its accents and symbols right. Stdout never has one, as another program may not expect it.

Advert text and the AI's answers are in the file, and a spreadsheet runs a cell that starts like a formula. So a value that starts with `=`, `+`, `-`, `@`, a tab or a line break gets a `'` in front. So do the full-width `＝`, `＋`, `－` and `＠`. A plain number such as `-5` or `2.5` is left as it is. A title such as `@Home Engineer` is written `'@Home Engineer`: a spreadsheet shows it as text, and a script reading the file sees the `'`.

An item of your own that holds `; ` cannot be told apart from two items. A value that wraps over several lines of the note's properties is joined into one line.

How the file is written:

| Case | What happens |
|---|---|
| The name | It must end in `.csv`, in capitals or not, so a slip cannot replace `config.toml` or a note. It is never inside rolecrawl's own folder |
| A relative path after `--output` | It starts from the folder you are in |
| The file is there already | It is replaced without a question. A file with the same bytes is left alone |
| The path is a symbolic link | The file it points to is replaced, and the link stays. Both names must end in `.csv` |
| While it is written | It goes through a temporary file beside it, so nothing ever reads half a file. A failure removes the temporary file |
| Who can read it | On Linux and macOS, only you, even when others could read the file before, and even when its bytes are unchanged. On Windows it takes its folder's permissions |
| A role's `Index` note cannot be read | That role is left out, with a warning naming its folder. The exit code is still 0 |
| The `Roles/` folder is there, with no roles | The header is written alone, and the exit code is 0 |
| There is no `Roles/` folder, or it cannot be read | It exits with code 1, and nothing is written. Before the first run, it says "No roles folder at" and the path. Later, it says that your vault or the folder of your roles is not there or cannot be read, and what to check |

CSV is the only format. To add another, without touching the pipeline ([decision 0014](decisions/0014-tracker-interface-and-csv-export.md)):

- **Another file format** is a class in `export.py` and its entry in `FORMATS`. It also brings a `--format NAME` option, with `csv` the default, listed in `COMMAND_LINE_ONLY` in `names.py`. Tests and these pages go with it.
- **A destination that is not a file,** such as an online spreadsheet, does not fit there. A `Format` gives back the bytes of a whole file, so that needs an interface of its own.
