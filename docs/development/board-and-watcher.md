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

The role is always added. Where a run would have left it out, its `Index` note's "Before you apply" starts by saying why. The reason can be one of your rules, the AI's exclusion or a fit under `tracker_min_fit`. It can also be that research found the role closed to where you live. Each rule and threshold names the setting behind it, where there is one to change, and the entry of yours that matched. The AI's own words are quoted, so they never read as rolecrawl's. The AI's reason in the Fit section stays as the AI gave it.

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

When the AI is out of reach, the card goes back to To add, and adding pauses for 30 minutes. For the day's limit of calls, adding and drafting pause until midnight. No card you add moves again until [the AI answers](ai-calls.md#when-the-ai-is-out-of-reach). When the shared files stay busy, a card goes back to To add and is tried again at the next look. So does a card whose vault went away before the role was written, once the vault is back. The third such try in a row sends the card to Add failed. A card left in Adding by a stopped watcher goes back to To add when the watcher starts. If the AI's review was already paid for, it goes to Add failed instead, and you choose whether to add it again.

A card's note may be impossible to write when the work ends, such as on a full disk. The watcher then keeps the result in `watch.json`, in your state folder, and writes it at a later look. If `watch.json` cannot be saved either, the result stays in memory, and each look tries again. So the finished work is not paid for again, but for the cases below.

A write that fails leaves the card as it was ([A write that is cut off](shared-files.md#a-write-that-is-cut-off)).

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
- **When the role is gone,** the card goes to Add failed and says so. Move it to To add once more if you want the role again.
- **A card that comes back at Added** stays there. So does one that comes back to To add within a day, once it is at Added again, when its text is the same. A sync tool and rolecrawl never pass a card back and forth.

#### When a card can be paid for twice

The watcher can still repeat the AI's work on a card by itself when:

- it stops while the AI is reviewing the card
- it stops after the review, before `watch.json` could be saved
- the shared files stay busy, a check stops the add, or the vault goes away before the role is written. Each try can repeat the review and research, up to three tries in a row
- the card's entry in `watch.json` is damaged. The entry is dropped, and the card goes back to To add
- `watch.json` was lost, you deleted the role, and a sync tool then brings its card back to To add
- it stops during a draft, `./rolecrawl draft` is killed, or the vault goes away before the draft is recorded. The card goes back to To draft once, and is drafted again ([A draft that is cut off](shared-files.md#a-draft-that-is-cut-off))
- the AI is out of reach, or a limit is met, partway through a draft. The card goes back to To draft, and is drafted from the start later

<a id="role-folders"></a>

## 📁 Role folders

Each role is a folder of four notes, each with one job: `Index`, `Ad`, `Company` and `Application` ([Role notes](../reference.md#role-notes) lists what each holds). The sections come in the same order in every role, and each appears once it has content ([decision 0039](decisions/0039-role-notes-that-follow-your-decision.md)).

Each fact has one home:

| Kind of fact | Where it lives |
|---|---|
| A value the tracker sorts or filters by (location, pay, ratings, dates, status) | A property of `Index` |
| Why a value is what it is | The body of `Index` |
| Anything about the employer | `Company` |
| Anything about applying | `Application` |

The `Ad` note keeps the advert word for word, because adverts get edited or taken down. It's the copy you applied to.

The pipeline never writes below `Index`'s "My notes" heading: that part is yours. Drafting reads it from the last line with that heading, so text above it can never pass for your notes. The daily run fills `Company` from the light research, and the research before an application replaces it with a deeper one. The note's first sentence says which of the two it has. The text it replaces moves to "Earlier research", at the end of the note, in case you had typed in it ([Role notes](../reference.md#role-notes)).

No note rolecrawl writes has a title heading, because Obsidian shows the file name above it ([decision 0018](decisions/0018-tracker-file-names-and-no-title-headings.md)). Obsidian calls that the inline title. It ["acts as a heading within Obsidian but does not add a heading to your note"](https://obsidian.md/help/settings). It is an Obsidian setting, "Inline title", so turn it on if your notes show no title. `Evidence.md` is your own file, so its template does start with a title. `./rolecrawl init` offers to take the titles out of notes written before 5.1.0.

The tailored CV and cover letter are saved in the role's own folder, beside its notes. So they sync with the vault and open on any device. Set `documents_dir` to keep them in a folder of the same name outside the vault instead. When a role is drafted again, its earlier draft stays there until the new one is written, and then goes to [the bin](../undo.md#the-bin). It goes there too when you [move the card back](../applications.md#moving-a-card-back).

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

The Pipeline view is the board, with a column per status. A card shows only what decides your next move ([The board](../reference.md#the-board) lists the fields). It shows each role's `Index`, and the cards you add in To add, Adding and Add failed. The table views show `Index` notes only. The board also has "Advert link" and "Draft when added", the two fields a card you add needs. Obsidian gives a new card a key only for the fields the board shows. A field with no value still takes its space on every card. So a closed advert, a closing date and a changed advert have no field of their own. Each comes after the pay, when there is one. That keeps the cards short enough to scan.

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
| A property has no list of options. Obsidian offers the values that notes in the vault have | [`Status values.md`](../reference.md#in-your-vault) holds every status, so all of them are offered in a note's properties | No |
| A property with no type in `types.json` has the type of the note saved last, or of the first note read when Obsidian starts. So a list in one note can make it a list in every note. An open vault takes in a change to that file within a second | `types.json` says that `status` is text | No |
| Where `status` counts as a list, a card you drag or add is saved with a list of one status. The columns and the filters take it for that status, so it shows wherever it would as text. A role with two statuses has no column, and both Open roles and Applied show it. A card you add with two shows nowhere | rolecrawl reads a list of one as that status, and leaves a card with two alone. [A device that does not sync `.obsidian`](../vault-sync.md#a-device-that-gets-no-obsidian-folder) needs the type set by hand | No |
| A click or `Enter` on a formula's cell in a table opens the formula to edit. On a property's cell, it edits the note | Open roles and Applied show `status` itself, not its coloured badge, so it can be [changed without dragging](../daily-use.md#move-a-card-without-dragging) | In part |

<a id="the-watcher"></a>

## 👀 The watcher

`./rolecrawl watch` is what makes the board do things. Moving a card to another column in Obsidian rewrites the `status` property of that role's `Index` note. The watcher reads every `Index` note's status every two seconds and acts on what it finds ([What the watcher does](../reference.md#what-the-watcher-does)). It reads every card you add in `Roles/` too ([From the board](#from-the-board)).

Nine rules keep it safe beside a sync tool and beside you:

- A note changed in the last three seconds is left for the next look, so a sync has finished writing it.
- A card you add is left alone until it has been unchanged for 30 seconds, so you have finished typing.
- A status is only changed if it is still the one the work started from. If you move a card while it's drafting, your move stays. The same rule applies to `./rolecrawl draft`, `./rolecrawl restore` and every other command that sets a status.
- A draft writes new files and its own `Application` note. It never rewrites an `Index` body.
- One watcher runs at a time on a computer. A second one stops with a message, so no card is acted on twice.
- Each card is handled on its own. A role whose `Index` cannot be read or acted on is reported once and skipped. The container's health check fails until it can be. An unreadable card you add, or a note that is only in the cloud, is skipped too, and the watcher still counts as healthy.
- It keeps running when the disk is full, when the vault is away, and when `config.toml` gets a mistake. It logs each failure once and keeps trying, so work that waited goes on by itself once that is over. [Its heartbeat](../reference.md#when-the-heartbeat-is-old) grows old meanwhile, if it cannot be written or the cards cannot be read.
- Windows refuses to move a file that another program has open. So there, moving a folder or replacing a saved file waits up to two seconds for it. A role in Not applying whose folder is still held stays on the board. The folder moves whole or not at all, so nothing is ever half moved. The log says so once, and the next look tries again. After 2 hours, one alert names the folder, and the watcher keeps trying.
- A role moved out of `Roles/` while it's being researched or drafted is left where you put it. Its notes and card are not written back, the watcher's log says so, and no alert is sent. Drafts already saved in `documents_dir` stay there.

It polls rather than listening for file events. With a few dozen small notes that costs nothing, and it behaves the same on every file system and inside a container. It also never misses a note written into a folder made a moment before, as a program that waits for file events can.

Obsidian does its half without help: it ["automatically refreshes your vault to keep up with any external changes"](https://obsidian.md/help/data-storage). So a card the watcher moves changes column in front of you.

Archived roles are off the board because the tracker only reads `Roles/`. They are still read for two things. A run treats them as known, so a role you passed on stays off the board when its advert is edited. And the calibration report counts them.

The watcher reads `config.toml` and the key file again when one of them changes. Work in progress ends on the settings it started with, and no other card is started meanwhile. So no draft is made with half of one and half of the other. A run and a command that drafts, adds or researches end on the settings they started with too. `monthly_budget` and `max_calls_per_day` are the exception: whoever lowers one means now. While `config.toml` has a mistake, the watcher keeps the settings from before and tells you, as stopping would leave your cards waiting.

On a Linux desktop, `./rolecrawl schedule` installs it as `rolecrawl-watch.service`, a systemd user service. It starts when you log in, and starts again if it stops with an error. On macOS it installs a LaunchAgent instead, which starts `watch --runs` at login and starts it again however it stops ([Schedule it on macOS](../operations.md#schedule-it-on-macos)). On Windows a Task Scheduler task starts it at logon ([Schedule it on Windows](../operations.md#schedule-it-on-windows)).

With `--runs`, the watcher also starts the daily run at each of `run_times` on `run_days`. The run is a separate process, so a run that fails never takes the watcher down. That's for a machine with no systemd timer: a container, a Mac or Windows. A run missed while the watcher was off is caught up once, the same day. So is a run that was cut off because the watcher stopped, at most once a day. A run that outlived its watcher is waited for, and is started again only if it was cut off too. One missed for longer is skipped. Little is lost, since the next run reads every advert that is still open. Only one run goes on at a time on a computer: a second stops with a message, as both would pay for the same reviews. A run with `--no-review` pays for nothing, so it holds up no other. The watcher stops a run it started that is still going after 150 minutes. An alert and a line in `Status.md` say so. It never stops a run it did not start. For one that goes on as long, one alert and `Status.md` name the process to end. Use either `--runs` or `./rolecrawl schedule` on one machine, never both.

macOS and Windows can also start a program at a set time, and rolecrawl does not use that. The LaunchAgent and the Task Scheduler task only start the watcher when you log in, and the watcher starts each run. So each system has one thing to install, and both share one rule for a missed run. Both are set to run only while you are logged in, so no run starts while you are logged out.

### How the watcher tells that you moved a card back

[Moving a card back](../applications.md#moving-a-card-back) takes work away because one property changed. A sync tool, an old copy of a note and rolecrawl itself can change that property too. So the watcher keeps what it knows of each card in `cards.json`. It takes a move for yours only when all of this is true:

- **It knew where the card was.** The first time it reads a card, it only takes notes. A role whose folder you rename is known again by its advert's link. With no link, the company and the job title stand in for it. So when a folder gets the name of a role you deleted, nothing that waited for that role is done to this one. Correcting a link looks the same, so a move or a date that waited is dropped then. New research that waited still goes in the notes, if the company, the job title and the `Ad` note are as they were.
- **rolecrawl did not move the card.** Each status it sets is written down there first.
- **The note was saved after the last time known.** Sync tools keep the time of a note, so an old copy that arrives late is older.
- **Nothing else changed with the status,** not even a tag or a property of your own. Dragging a card changes nothing else, nor does a new status in a table. A note edited on a device that was behind brings other differences too. Three changes do not count. One is a date or a time in a property of your own, as a plugin may write one there at each save. The others are what [`init` changes in older notes](../operations.md#give-older-notes-the-clearer-properties): `why_not` that becomes `dealbreaker`, and rolecrawl's own tag, there or gone.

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
- **Research that you changed, or that an earlier version of rolecrawl wrote.** It moves to "Earlier research", at the end of the same note, and no draft reads it.
- **The advert you applied to.** The `Ad` note keeps its text when you may have applied, even when the page reads differently now. So does one you wrote in. Any other gets the new text, and the old goes to the bin.
- **The old research, when the new cannot be had.** The advert may have closed, or its page may not be readable. An alert and the Log say why.

Until the notes have the new research, a card you move to To draft waits there, so that no draft uses the old.

In one case the Log says nothing: rolecrawl did not know where the card was before you moved it to Shortlisted. That happens the first time it reads a card, such as after an update from a version without this. It happens too when [`cards.json`](../reference.md#where-your-files-live) was lost, or could not be saved.

A `Research` folder holds copies of the notes that new research took text from, whole, as they were before it. That can be `Company`, `Application` and `Ad`. It is never `Index`, which keeps its text.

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

**Your own files never go to the bin.** Of a role's documents, only a page with [the name a draft gives it](../reference.md#in-your-vault) goes, with its PDF. It goes even when you edited it, so [keep a copy](../undo.md#keeping-something-longer-or-deleting-it-sooner) if you need it. Any other page or PDF stays where it is, such as a short version of your CV that you saved beside the draft. If the new draft needs its name, it moves to `Earlier documents`, and the Log says so. A draft from before you changed `company` has another name too, so it stays beside the new one.

<a id="alerts"></a>

## 🔔 Alerts

You hear once about each thing to do or to decide: a run that stopped, new roles, a draft that failed or is ready. A run that added no role sends nothing to `notify_url`. Drafts that are ready make one alert, once no other can be written, so three cards never make three. Reading an advert never sends an alert by itself. [Alerts](../reference.md#alerts) in Reference lists what triggers one. An alert can never stop the pipeline: if one fails to arrive, the work carries on. A draft's alert and log lines never quote your letter, your CV or your evidence. A failed check can quote a line of your letter, so only your own `Application` note gets the details. The one exception is a first failure built only from fixed text and numbers, such as a page count, which the alert names.

Two things tell you when no alert can:

- `./rolecrawl status` opens with what needs you, such as a run that stopped, a watcher that no longer answers or a card on no column. `Status.md`, beside the tracker, opens with the same words, for a phone or another computer. It also shows which roles are being drafted, or which work is waiting and why. A note cannot see that its own writer has stopped, so its last lines say how to tell. It is rewritten only when something in it changes, and never while the vault is away.
- `heartbeat_url` is fetched after every run that finishes, with `/fail` added after one that stops. A monitoring service such as [Healthchecks.io](https://healthchecks.io/docs/http_api/) can then tell you when the runs themselves have stopped. A stop is reported there and by an alert before `Status.md` is written, and one that fails never stops the others. So a full disk is still reported. Nothing running here can report that.

<a id="the-csv-export"></a>

## 📤 The CSV export

`./rolecrawl export` writes every role's properties as a CSV file, for a spreadsheet or another program. The vault stays the only record of your search. The CSV is a copy of it at one moment, and nothing ever reads it back.

So a card you move afterwards is not in the file until you export again. Editing the file changes nothing in the vault. A spreadsheet that saves the file can also drop the `'` that keeps a formula from running. That is one more reason it is never read back.

The export reads each role's `Index` note and writes nothing in the vault.

CSV is the only format. To add another, without touching the pipeline ([decision 0014](decisions/0014-tracker-interface-and-csv-export.md)):

- **Another file format** is a class in `export.py` and its entry in `FORMATS`. It also brings a `--format NAME` option, with `csv` the default, listed in `COMMAND_LINE_ONLY` in `names.py`. Tests and these pages go with it.
- **A destination that is not a file,** such as an online spreadsheet, does not fit there. A `Format` gives back the bytes of a whole file, so that needs an interface of its own.
