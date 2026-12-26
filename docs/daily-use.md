<!-- Diátaxis: how-to -->
[Guides](README.md) › [Every day](README.md#every-day) · 6 minutes to read

# Daily use

Look through the new matches on your board, say why you want a job, and move its card. rolecrawl does the work behind each move, and you send every application yourself.

![Five columns of the board side by side. Shortlisted has two cards, To draft has one, Drafting and Draft failed are empty, and Ready to apply has one. A card shows the company, how well the job fits, the place, the pay, a link to the advert, and your reason.](images/board.png)

<a id="before-you-begin"></a>

## 📦 Before you begin

You need a job on the board ([Quick start](../README.md#quick-start)), and the watcher, the part of rolecrawl that acts when you move a card. This starts it, together with the daily run:

```sh
rolecrawl schedule
```

To check it at any time, run `rolecrawl status`. Beside "Watcher", it says whether it is at work.

<a id="go-through-new-matches"></a>

## 🚸 Go through new matches

1. In Obsidian, open `Tracker`, in the folder `Job search`. New matches are under **Shortlisted**, which can be off to the right.
2. Read a card. **Skills** says how well you can do the job, and **Values** how well the company suits [what you value](applications.md#sound-like-you).
3. Click its title. The note says why the job fits, where you fall short and what to check.
4. If you want the job, type why in `motivation`, near the top of the note. One rough sentence is enough.
5. Go back to the board, and drag the card into **To draft**. For a job that you do not want, drag it to **Not applying**.

Links at the top of the note lead to the company and the advert. Cards move [from the keyboard](#move-a-card-without-dragging) too.

Linux and macOS show a notification when a run has ended. To hear of new jobs on your phone, or on Windows, [set `notify_url`](alerts.md).

<a id="what-moving-a-card-does"></a>

## 🃏 What moving a card does

| You move a card | What happens |
|---|---|
| Into **To draft** | Your AI assistant writes a CV and letter. The card moves to Ready to apply or Draft failed |
| To Not applying | Its folder moves to `Archive/`, off the board. `rolecrawl restore "<Company>"` brings it back |
| To Applied | `applied` gets the day you moved it, unless it has a date |
| Back to Shortlisted | Its CV and letter go to a bin for 30 days |
| Back into **To add** | The same, and its company is researched again |

A draft starts within seconds and usually takes 5 to 15 minutes. It is finished even if you move the card back. Every other move waits a minute, in case of a slip.

- [Statuses](board-reference.md#statuses) says what each column means, and [Moving a card back](undo.md) what stays.
- Before you turn a job down, say why in `dealbreaker`, below `motivation`. You can then [compare the AI's ratings](look-back.md#calibration) with your own.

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
2. From the first line, press the up arrow to go into the properties, the lines of facts at the top.
3. Change `status`, and take the new one from the list. A card with a misspelt status is on no column.

<a id="apply"></a>

## 📮 Apply

1. On a card in **Ready to apply**, click the title, and then **Application** at the top of the note.
2. Under "Documents", open the CV and the letter, and read both. "Reread before you send" says where to look first.
3. Send them on the company's own site. The advert's link is on the card.
4. Move the card to **Applied**. The **Applied** view lists these roles, the latest first.

[Drafting and checking an application](applications.md) says how to change a draft, or have it written again.

<a id="add-an-advert-the-runs-missed"></a>

## 📥 Add an advert the runs missed

1. On the board, click the plus on the **To add** column.
2. Type the company as the title, and paste the advert's link into **Advert link**.
3. Close the note. After a few minutes, the job is in Shortlisted, with its rating and its notes.

Or run `rolecrawl add <link>`. To see why the runs missed it, run `rolecrawl why "<company>"`.

[Adding an advert](add-an-advert.md#from-the-board) says what to do for a page that rolecrawl cannot read, such as LinkedIn's.

<a id="see-that-it-still-runs"></a>

## 💓 See that it still runs

`rolecrawl status` says what needs you, when the last and the next run are, and whether the watcher is at work. On another device, open `Status`, beside the tracker.

A next run that is in the past means that the runs have stopped. [Find out why](troubleshooting.md#the-daily-run-did-not-happen).

<a id="the-run-note"></a>

## 📝 The run note

Each run writes a note in `Runs/`, beside the tracker, named after the time it started, such as `2026-12-23-1830.md`. These parts of it are for you to act on:

| Part | What to do |
|---|---|
| Worth knowing | Do what each point says, such as reading an advert again that its employer changed |
| New roles | [Go through them](#go-through-new-matches) on the board |
| Turned down by the AI | Add one yourself if you think it was wrong |
| Kept out by your rules | See whether a rule dropped a job you would want. Each line names the setting to change |

Look at **Kept out by your rules** now and then, even when all is well. [The reference](board-reference.md#the-run-note) says what each part and each point means.

<a id="more-things-to-do"></a>

## 📚 More things to do

- [See every role in a spreadsheet](look-back.md#export-your-roles-to-a-spreadsheet)
- [Have an advert reviewed again](add-an-advert.md#review-a-role-again) that a run left out, after you changed your evidence
- [See how the AI's ratings compare with your decisions](look-back.md#calibration), once you have turned some roles down

---

[All guides](README.md)
