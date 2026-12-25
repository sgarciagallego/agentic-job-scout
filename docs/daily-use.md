<!-- Diátaxis: how-to -->
[Guides](README.md) › [Every day](README.md#every-day) · 5 minutes to read

# Daily use

Look through the new matches on your board, say why you want a job, and move its card. rolecrawl does the work behind each move, and you send every application yourself.

You need a role on the board ([Quick start](../README.md#quick-start)) and the watcher, the part that acts when you move a card. `./rolecrawl schedule` starts it together with the daily run. To have the watcher alone, run `./rolecrawl watch`.

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.

<a id="go-through-new-matches"></a>

## 🚸 Go through new matches

1. **Open the board:** `Tracker.base` in Obsidian, in its **Pipeline** view. New matches are in Shortlisted.
2. **Read a card.** It shows how well the job fits, where it is, what it pays, and when the advert closes.
3. **Open it to read more:**
   - `Index` has the summary, how the job fits you, and what to check before you apply
   - `Ad` is the advert, word for word
   - `Company` says what the employer does and values, and what employees say
4. **Say why you want it.** Type one rough sentence in `motivation`, which [the letter puts before any other reason](applications.md#say-why-you-want-the-job).
5. **Move the card** into **To draft**, or to Not applying, by dragging it or [from the keyboard](#move-a-card-without-dragging).

Linux and macOS show a notification when a run has ended, with how many roles it added. To hear of new roles on your phone, or on Windows, [set `notify_url`](alerts.md).

<a id="what-moving-a-card-does"></a>

## 🃏 What moving a card does

| You move a card | What happens |
|---|---|
| Into **To draft** | Your AI assistant writes a CV and letter. The card moves to Ready to apply or Draft failed |
| To Not applying | Its folder moves to `Archive/`, off the board. `./rolecrawl restore "<Company>"` brings it back |
| To Applied | `applied` gets the day you moved it, unless it has a date |
| Back to Shortlisted | Its CV and letter go to a bin for 30 days |
| Back into **To add** | The same, and its company is researched again |

A draft starts within seconds, usually takes 5 to 15 minutes, and is finished even if you move the card back. Every other move waits a minute, in case of a slip.

- [Statuses](board-reference.md#statuses) says what each column means, and [Moving a card back](undo.md) what stays.
- Say why in `dealbreaker` before you turn a job down, to [compare the AI's ratings](look-back.md#calibration) later.
- Without the watcher, `./rolecrawl draft "<Company>"` drafts one role.

### Move a card without dragging

A card's column is its `status`, so you can move it in a table, from the keyboard or with single clicks.

1. Open the tracker's **Open roles** view, or **Applied** for a role you applied for. "Switch view" in the command palette (`Ctrl+P` or `Cmd+P`) does it.
2. Press `Tab` until a cell has an outline. The arrow keys then take you to the role's **Status (edit)** cell.
3. Press `Enter`, select the old status with `Ctrl+A` or `Cmd+A`, and type the start of the new one.
4. Choose it in the list with the arrow keys, and press `Enter`.

It worked when the cell shows the new status, or the role has left the view. `Ctrl+Z` or `Cmd+Z` takes it back. Obsidian's help has [every key for a table](https://obsidian.md/help/bases/views/table).

If your table has no **Status (edit)** column, [get the newer tracker views](upgrading.md#get-the-newer-tracker-views).

### Move a card that no table shows

[A card you add](add-an-advert.md#from-the-board) is in no table, so change `status` in its own note.

1. On the board, press `Tab` until you are at the card, and `Enter` to open its note.
2. From the first line, press the up arrow to go into the properties.
3. Change `status`, and take the new one from the list. A card with a misspelt status is on no column.

<a id="apply"></a>

## 📮 Apply

1. **Read both drafts** of a role in Ready to apply. Its `Application` note links them, and says what to check first.
2. **Send them** on the company's own site.
3. **Move the card to Applied.** The **Applied** view lists these roles, the latest first.

[Drafting and checking an application](applications.md) says how to read a draft, change it, or have it written again.

<a id="add-an-advert-the-runs-missed"></a>

## 📥 Add an advert the runs missed

On the board, click the plus on the **To add** column, type the company as the title, and paste the advert's link into "Advert link". Or run `./rolecrawl add <link>`. Either way the job is rated, priced and researched, and is then in Shortlisted.

[Adding an advert](add-an-advert.md#from-the-board) has the steps, and what to do for a page that rolecrawl cannot read, such as LinkedIn's.

<a id="see-that-it-still-runs"></a>

## 💓 See that it still runs

`./rolecrawl status` says what needs you, when the last and the next run are, and whether the watcher is at work. On another device, open `Status.md`, beside the tracker.

A next run that is in the past means that the runs have stopped. [Find out why](troubleshooting.md#the-daily-run-did-not-happen).

<a id="the-run-note"></a>

## 📝 The run note

Each run writes a note in `Runs/`, beside the tracker, named after the time it started, such as `2026-12-23-1830.md`. These parts of it are for you to act on:

| Part | What to do |
|---|---|
| Check the rules | See whether a rule dropped a job you would want. Each line names the setting to change |
| Borderline, not added | Add one yourself if you like it. It fits less well than `tracker_min_fit` asks |
| Only on job boards | Look for the advert on the employer's own site before you apply |
| Tracked adverts that changed | Read the advert again before you apply |
| Check by hand | Open these careers pages yourself, as rolecrawl cannot read them |

Look at **Check the rules** now and then, even when all is well. The other parts say what the run did, and [the reference has each one](board-reference.md#the-run-note).

<a id="more-things-to-do"></a>

## 📚 More things to do

- [See every role in a spreadsheet](look-back.md#export-your-roles-to-a-spreadsheet)
- [Have a role reviewed again](add-an-advert.md#review-a-role-again), after its advert or your evidence changed
- [See how the AI's ratings compare with your decisions](look-back.md#calibration), once you have turned some roles down

---

**Next:** [Drafting and checking an application](applications.md) · [All guides](README.md)
