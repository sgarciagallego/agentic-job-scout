<!-- Diátaxis: how-to -->
[Guides](README.md) › [Every day](README.md#every-day) · 6 minutes to read

# Daily use

What to do with the matches rolecrawl finds, from the first look at a card to the day you apply. You need rolecrawl set up, and at least one role on the board ([Quick start](../README.md#quick-start)).

Most of this needs the watcher, the part that acts when you move a card. `./rolecrawl schedule` starts it with the daily run, and `./rolecrawl watch` starts it on its own.

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.

<a id="go-through-new-matches"></a>

## 🚸 Go through new matches

1. **See that a run has ended.** Linux and macOS show a notification that says how many roles were added. With [`notify_url`](alerts.md) set, a run that adds any tells your phone too. That is the way on Windows.
2. **Open the board:** `Tracker.base` in Obsidian, at its **Pipeline** view. New matches are in Shortlisted. A card shows how well the job fits, the location, the pay and your motivation. A closed advert or a closing date shows after the pay.
3. **Open a card to read more.** The role's notes hold the rest:
   - `Index`: the summary, a few facts about the company, the fit with its gaps, and what to check before applying
   - `Ad`: the advert, word for word
   - `Company`: the employer's mission, values, culture, benefits and what employees say
4. **Say why you want it.** A card with no reason shows "Add motivation". Open it and type one rough sentence in `motivation`. The letter uses it before any reason the AI infers ([Say why you want the job](applications.md#say-why-you-want-the-job)).
5. **Move the card** to To draft or Not applying, by dragging it or [from the keyboard](#move-a-card-without-dragging).

<a id="what-moving-a-card-does"></a>

## 🃏 What moving a card does

| You move a card to | What happens |
|---|---|
| To draft | Within a few seconds, it moves to Drafting. The role is researched in depth, and its CV and cover letter are drafted and checked. Then it moves to Ready to apply. If a document still fails its checks after three tries, the card moves to Draft failed. The reason is in the role's `Application` note. A draft that has begun is finished and kept, even when you move the card back |
| Not applying | After a minute, so that you can put right a slip, the role's folder moves to `Archive/`, off the board. Fill in `dealbreaker` first if you want `./rolecrawl calibrate` to count your reason. `./rolecrawl restore "<Company>"` brings it back |
| Applied | After a minute, `applied` gets that day's date, unless it has one |
| Back to Shortlisted | After a minute, the CV and cover letter go to a bin, for 30 days. What you applied with stays ([Moving a card back](applications.md#moving-a-card-back)) |
| Back to To add | The same, and the company is researched again. Then the card returns to Shortlisted |

A card goes through these statuses, each a column on the board:

> To add → Adding → Shortlisted → To draft → Drafting → Ready to apply → Applied → Interviewing → Offer

Add failed, Draft failed, Rejected and Not applying sit beside them. [Reference](reference.md#statuses) says what each one means.

Without the watcher, nothing is archived, undone or dated for you. `./rolecrawl draft "<Company>"` drafts one role.

### Move a card without dragging

A card's column is its `status`, so a new status moves the card. In the tracker's tables you can change it from the keyboard, or with single clicks. The watcher acts on it as it does on a card you dragged.

1. Open the tracker and switch to its **Open roles** view. Use **Applied** for a role you have applied for. From the keyboard, open the command palette (`Ctrl+P`, or `Cmd+P` on macOS) and choose "Switch view".
2. Press `Tab` until a cell has an outline. The arrow keys then go from cell to cell.
3. Go to the role's **Status (edit)** cell and press `Enter`, or click it.
4. Select the old status with `Ctrl+A` or `Cmd+A`, and type the first letters of the new one. Obsidian lists the statuses that match.
5. Choose one with the arrow keys and press `Enter`, or click it. Take it from the list, as a card with a misspelt status is on no column. The watcher tells you of one after a minute.

It worked when the cell shows the new status. A role that leaves **Open roles** did too: from Applied on, it is in the **Applied** view. At Not applying it goes to `Archive/` after a minute, and `./rolecrawl restore "<Company>"` brings it back. `Ctrl+Z` or `Cmd+Z` takes a change back. Obsidian's help has [every key for a table](https://obsidian.md/help/bases/views/table).

If your table has no **Status (edit)** column, [get the newer tracker views](operations.md#get-the-newer-tracker-views). Or choose it in the view's **Properties** menu.

You can change `status` in a note's properties too. That is the way for [a card you add](operations.md#add-an-advert-from-the-board), which no table shows. On the board, `Tab` goes from card to card and `Enter` opens the note. From its first line, the up arrow goes into the properties.

<a id="apply"></a>

## 📮 Apply

1. **Read the drafts** of a role in Ready to apply. Its `Application` note links them, and lists the reasons the letter relies on, for you to check. See [Drafting and checking an application](applications.md).
2. **Send them** on the company's own site.
3. **Move the card to Applied.** The **Applied** view lists these roles, the latest first ([After you apply](applications.md#after-you-apply)).

<a id="add-an-advert-the-runs-missed"></a>

## 📥 Add an advert the runs missed

On the board, click the plus on the To add column, type the company as the title, and paste the advert's link into "Advert link". Or run `./rolecrawl add <link>`. Either way it is reviewed, priced and researched, then added under Shortlisted. See [Add an advert from the board](operations.md#add-an-advert-from-the-board) and [from the command line](operations.md#add-an-advert-from-the-command-line).

<a id="see-that-it-still-runs"></a>

## 💓 See that it still runs

Run `./rolecrawl status`. It says what needs you, when the last and the next run are, and whether the watcher is at work. `Status.md`, beside the tracker, opens with the same, for when you are at another device. A next run there that is in the past means the runs have stopped. [The daily run did not happen](troubleshooting.md#the-daily-run-did-not-happen) says what to look at.

<a id="the-run-note"></a>

## 📝 The run note

Each run writes a note of its own in the tracker folder, named by when it started, such as `Runs/2026-12-23-1830.md`. Look at **Check the rules** now and then: it shows real fits that a rule dropped.

| Section, in order | What it lists |
|---|---|
| Adverts that were not reviewed | Up to 25 whose review failed, each with why, and how many more there are. Also how many a run that stopped partway left. The next run tries them all again. When this section is missing, every advert the run took was judged |
| Roles that could not be written | The AI chose them, and their notes could not be saved. The next run tries them again |
| New roles | Those added to the tracker |
| Only on job boards | New roles with no advert on the employer's own careers page. Look for one before you apply |
| Roles whose company was not researched | The reasons, and what to do about it |
| Tracked adverts that changed | Roles on the board whose advert the employer edited. Read them again before you apply |
| Tracked roles that closed | Roles that closed before you applied |
| Borderline, not added | Eligible, but below `tracker_min_fit`. Add one by hand if you like it |
| Check the rules | Roles with titles like yours that your rules dropped. Each says why, with the settings behind it and your entries that matched. If a real fit is there, change those in `config.toml`. Those also closed to people where you live are only counted, as no setting changes that. Roles dropped for a place rolecrawl knows are left out, and up to ten places it does not know are shown |
| Check by hand | The careers pages in your `manual_check`, which rolecrawl cannot read |
| Reviewed but left out | Up to 15, each with the reason |
| Reviewed again after an edit | Adverts that changed since their last review, with the new verdict |
| The numbers | From adverts collected to roles added, and what each rule dropped |
| Sources | How many job boards and feeds answered, and how many adverts each gave. A source that had adverts last run and none today is named, and so is any job feed that gave no answer |

A section with nothing to say is left out.

<a id="more-things-to-do"></a>

## 📚 More things to do

- [See every role in a spreadsheet](operations.md#export-your-roles-to-a-spreadsheet), with `./rolecrawl export --output ~/Documents/roles.csv`.
- [Have a role reviewed again](operations.md#review-a-role-again), after its advert or your evidence changed.
- [See how its ratings compare with your decisions](operations.md#calibration), with `./rolecrawl calibrate`, once you have turned some roles down.

---

**Next:** [Drafting and checking an application](applications.md) · [All guides](README.md)
