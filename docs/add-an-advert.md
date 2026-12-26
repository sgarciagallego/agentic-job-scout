<!-- Diátaxis: how-to -->
[Guides](README.md) › [Every day](README.md#every-day) · 4 minutes to read

# Adding an advert

When you find a job yourself, give rolecrawl the advert's link, on the board or on the command line. Your AI assistant rates it like any other advert, and it goes on your board even if your rules would have dropped it.

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.

<a id="from-the-board"></a>

## 📋 From the board

This needs the watcher, which `./rolecrawl schedule` starts.

1. In the **Pipeline** view, click the plus at the top of the **To add** column. A new note opens.
2. Type the company's name as the title, such as `Acme`. Never put the link there, as the title is a file name.
3. Paste the advert's link into **Advert link**.
4. To have the CV and letter written as well, tick **Draft when added**.
5. Close the note. The watcher waits until nobody has changed it for 30 seconds.

The card is in Adding for a few minutes, and several cards are added one after the other. Then the role is in Shortlisted, or in To draft if you ticked the box, and the card that you made goes to [the bin](undo.md#the-bin).

A role that your tracker had already is not added twice.

### If the card is in Add failed

`why_failed` on the card says why. Put that right, and move the card back into **To add**.

### If your board has no To add column

Run `./rolecrawl init`, and say yes to [the newer tracker views](upgrading.md#get-the-newer-tracker-views). Adding from the board was tried in Obsidian on a desktop, and never in its mobile app.

<a id="from-the-command-line"></a>

## 💻 From the command line

```sh
./rolecrawl add https://jobs.ashbyhq.com/example/1234
```

It prints `added` and the path of the role's `Index` note, or `already tracked` when your tracker has the role.

| To | Type |
|---|---|
| Have the watcher draft it as well | `./rolecrawl add --draft <link>` |
| See what your rules make of it, without the AI | `./rolecrawl add --dry-run <link>` |
| Add several | `./rolecrawl add <link> <link>` |
| Add every link in a file, one on each line | `./rolecrawl add - < adverts.txt` |

[Every option and result](commands.md#adding-an-advert-by-hand) is in the reference.

<a id="when-the-page-cannot-be-read"></a>

## 📄 When the page cannot be read

Give rolecrawl the advert's text for a page that it could not read, and for these sites:

- LinkedIn, Indeed, Glassdoor and Levels.fyi, which it never reads
- SmartRecruiters, while it turns automated readers away, and the companies on Pinpoint that do the same
- Breezy, when it refuses your network

**On the board,** paste the text into the card's note, below the properties. **On the command line,** save it to a file and give both:

```sh
./rolecrawl add --text advert.txt --company "Example Ltd" https://www.linkedin.com/jobs/view/1234
```

Put the job's title on the first line, and the link in all the same. Leave out anything about you, such as a message that greets you by name. The text goes to a step that can read the web.

<a id="what-you-get"></a>

## 🎯 What you get

The role has the same notes as any other. If a run would have left it out, "Your rules" at the top of its `Index` says for what.

Open the fold below that table for the setting behind each rule. That can show you [a rule that is too strict](what-it-looks-for.md#job-titles-and-words).

Each advert costs one rating and one look at the company. `max_calls_per_day` and `monthly_budget` count these, and the limits for a run do not.

When the AI is out of reach, the card waits in To add, and is tried again by itself. On the command line, run the command again later.

<a id="review-a-role-again"></a>
<a id="have-an-advert-reviewed-again"></a>

## 🔁 Have an advert reviewed again

A run rates each advert once, and again only when its text changes. After you change your evidence, add the advert yourself:

```sh
./rolecrawl add <link>
```

The run note has the link of each one under "Worth knowing" or "Turned down by the AI". For any other, look in `~/.local/share/rolecrawl/reviews/`. The file of the day that it was rated, `<date>_reviewed.json`, has each link with the AI's reasons.

If its page is closed or cannot be read, [give the advert's text](#when-the-page-cannot-be-read) too.

**A role that is on your board** is not rated again. Correct `skills` or `values` in its `Index` yourself.

**A role in `Archive/`** comes back with `./rolecrawl restore "<Company>"`.

---

[All guides](README.md)
