<!-- Diátaxis: how-to -->
[Guides](README.md) › [Get started](README.md#get-started) · 4 minutes to read

# Your evidence and your master CV

Fill in two files once, and every rating, CV and letter is made from them. Your evidence comes first, as each advert is rated against it, and the master CV can wait until you want a draft.

<a id="before-you-begin"></a>

## 📦 Before you begin

`rolecrawl init` makes both files, in `Career` in your home folder. If setup has not looked for jobs yet, start that search afterwards with `rolecrawl run --no-discover --limit 10`.

| File | What it is | When to fill it in |
|---|---|---|
| `Evidence.md` | What you have done, in plain text. Setup writes it from your CV | Before the first search |
| `Master CV.html` | Your whole CV, as a web page. It starts as an empty template, whatever CV you gave | Before the first draft |

Any text editor opens the first, such as Notepad. For the second, you need one that shows code. [Visual Studio Code](https://code.visualstudio.com) is free, works the same on Linux, macOS and Windows, and opens both.

To see your CV as a PDF, you also need Chrome, Chromium or Edge. Windows has Edge, and [Installing](install.md) has the others.

Your home folder is `C:\Users\<your name>` on Windows, and has your name on Linux and macOS too.

<a id="your-evidence"></a>
<a id="fill-in-your-evidence"></a>

## 🧾 Fill in your evidence

1. Open `Evidence.md` in your text editor. It has the words of your CV, without your contact details.
2. Correct what is wrong, and add the work that your CV leaves out.
3. Give each result its number, and say where the number comes from.
4. At the end is a heading, "Known gaps". Below it, list what adverts ask for and you have never used at work.
5. Save it, and run `rolecrawl doctor`, in a second terminal while setup waits. It names the file if the AI cannot use it yet.

If you gave setup no CV, the file is a form with [square brackets] to replace. To start it from a CV after all, run `rolecrawl init --from <your CV>`. It takes a Word, OpenDocument, PDF, HTML or text file.

### What good evidence looks like

These lines are from the demo, whose person is made up:

```markdown
### The first day, on the scanners

- Turned the one-day classroom induction for new pickers, 90 slides, into 14 lessons of under five minutes.
- New starters now reach the target pick rate in 9 working days, down from 15. Both figures are from the warehouses' own pick records.
- In use at two of the three warehouses. The third has no scanners yet.
- A colleague drew the scanner's screens. The lessons, the words and the tests are Robin's.
```

`###` starts a heading, and `-` a new point. Keep what belongs to one piece of work together, under its own heading. Each kind of line helps a draft in its own way:

- **What was done, and with what,** is what the AI holds against an advert.
- **A number with its source** can go in a letter. Most that are in neither file fail the draft, but check counts under 100 yourself.
- **What limits it,** such as "two of the three", keeps a draft from claiming too much. Best of all, put it in the same point.
- **Who else took part** does the same.

You need no number for everything. "The monthly report now takes an hour, not two days" is proof as well.

<a id="your-master-cv"></a>
<a id="fill-in-your-master-cv"></a>

## 📄 Fill in your master CV

Put in everything that you might ever want on a CV. A draft makes a copy, moves what fits the job to the top, and cuts the rest.

1. Right-click `Master CV.html`, choose **Open with**, and pick your text editor. You see words between marks in angle brackets, such as `<h1>[Your name]</h1>`.
2. Replace the words in [square brackets], and leave the marks as they are. `<h1>[Your name]</h1>` becomes `<h1>Alex Example</h1>`.

   Your name is there twice, in `<title>` and in `<h1>`. So is each address, once inside its mark: `<a href="mailto:alex@example.com">alex@example.com</a>`. Change both.
3. For another job, copy everything from `<div class="role">` to its `</div>`, and paste it below. A bullet is one line, from `<li>` to `</li>`.
4. Delete the notes at the top, from `<!--` to `-->`. To delete a section, take out its `<h2>` line and all before the next one.
5. Search the file for `[`, in case one is left, and save it.

### See the result

```sh
rolecrawl preview
```

It opens your CV and a sample letter as PDFs, with your own name on them. If they show an invented person, the template is not filled in yet.

`<h2>` marks the title of a section, such as "Summary". Keep your name and contact details above the first one, as that part stands at the top of every document. Write each link as a full address, such as `github.com/you`, so that it can be read on paper too.

### If you would rather not touch the marks

Give an AI assistant your CV and the text of `Master CV.html`, and ask it to put the one into the other without changing a fact. Its maker then gets your CV. Read every line afterwards, as you would with a draft.

<a id="how-to-know-that-it-is-enough"></a>

## ✅ How to know that it is enough

- **`rolecrawl doctor`** finds no fault with either file.
- **`rolecrawl preview`** shows your own CV, with no [square brackets] left.
- **The first few ratings make sense to you.** Click a card's title, and read "Why it fits" and "Where you fall short". Add to your evidence what they missed.

An advert is rated once, so a change counts from the next one. To have an advert rated again, run `rolecrawl add <link>` with its link. A job that is on your board keeps its ratings, which you can correct in its `Index` note.

[Your CV in your own look](your-cv.md) changes the colour, the font and the paper. [The limits your evidence gives](application-rules.md#the-limits-your-evidence-gives) has more on what a draft makes of each kind of line.

---

[All guides](README.md)
