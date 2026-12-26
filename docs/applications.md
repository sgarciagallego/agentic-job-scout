<!-- Diátaxis: how-to -->
[Guides](README.md) › [Every day](README.md#every-day) · 6 minutes to read

# Drafting and checking an application

Move a card into **To draft**, and your AI assistant writes a CV and a cover letter for that job. You read both, change what you like, and send them yourself.

<a id="its-fonts-images-and-layout"></a>
<a id="before-you-begin"></a>

## 📦 Before you begin

You need a job on the board ([Quick start](../README.md#quick-start)), and these:

| What | Where it is, or how to get it |
|---|---|
| `Evidence.md`, with what you have done | In `Career` in your home folder. [Fill it in](evidence-and-master-cv.md#your-evidence) if you have not |
| `Master CV.html`, with your whole CV | Beside it. A draft stops while this is [still the template](evidence-and-master-cv.md#your-master-cv) |
| Chrome, Chromium or Edge, which prints the PDFs | Windows has Edge. Elsewhere, [install one](install.md) |
| The watcher, which acts when you move a card | `rolecrawl schedule` starts it |

To check them all at once, run `rolecrawl doctor`. It names each one that is missing, and says how to put that right.

<a id="say-why-you-want-the-job"></a>

## 💡 Say why you want the job

One rough sentence of your own does more for a letter than anything the AI can infer.

1. On the board, click the title of the card. Its `Index` note opens.
2. Near the top, click beside `motivation`, and type your reason. Spelling and style do not matter.

![The top of a job's Index note in Obsidian. Under Properties are lines for status, motivation, dealbreaker, applied and website. An orange line marks motivation, the second, where it says Empty.](images/note-index.png)

It can be as plain as "My sister uses a braille display, and theirs is the only one she likes." Back on the board, the card shows your sentence in place of "Add motivation".

You can leave it empty. The letter then gives a reason that the AI inferred, and the `Application` note says so.

<a id="drafting"></a>
<a id="draft-it"></a>

## 📝 Draft it

1. On the board, drag the card into **To draft**, or [move it from the keyboard](daily-use.md#move-a-card-without-dragging). Within seconds, it moves to Drafting.
2. Wait 5 to 15 minutes, or longer the first time. You can close Obsidian meanwhile, but leave the computer on.
3. When the card is in **Ready to apply**, click its title, and then **Application** at the top of the note.

You can move several cards at once. Without the watcher, `rolecrawl draft "<Company>"` drafts one job. [How it works](how-it-works.md#drafting) says what the AI does with them.

<a id="read-what-it-wrote"></a>

## 🔍 Read what it wrote

What you send is your own statement, so read both documents. In the `Application` note, **PDF** opens each one:

![The top of a job's Application note. Under Reread before you send it says None. An orange line marks the table under Documents. The CV and the cover letter each have two links there, PDF and Edit.](images/note-application.png)

"Reread before you send" says where to look first. Tick each point once you have looked at it:

- **"comes only from the advert"** marks a number that is the employer's, so check that its sentence claims nothing for you.
- **"may go beyond your evidence"** quotes a limit you gave. Reword the sentence if a reader would believe more than is true.
- **"The reason for wanting the job is the AI's, not yours"** is there when you gave none. Keep that reason only if it is true.

Before an interview, read the `Preparation` note. "If they ask about a gap" has an answer for what the letter leaves out about you.

<a id="changing-a-draft"></a>
<a id="change-it"></a>

## 📄 Change it

Correct the wording yourself, or have it written again.

### Correct the wording yourself

Change the HTML file, and rolecrawl makes the PDF from it again. You need a text editor that shows code, such as [Visual Studio Code](https://code.visualstudio.com), which is free. A click on **Edit** may open your browser, which can only show it.

1. In the `Application` note, right-click **Edit** and choose **Show in system explorer**, or **Reveal in Finder** on a Mac. The job's folder opens.
2. Right-click the HTML file, choose **Open with**, and pick your text editor. The letter's has "Cover letter" in its name.
3. Change the words, leave the marks in angle brackets as they are, and save.
4. Wait a few seconds, and open the PDF again. The `Application` note says what the checks found.

The card is then in Ready to apply when every check passes, and in Draft failed when one does not. Without the watcher, print the page to PDF from your browser, and run `rolecrawl check "<Company>"`.

### Have it written again

1. In the job's `Index` note, under "My notes", write what to say or to leave out.
2. On the board, drag the card back into **To draft**.

The new draft starts from scratch and never reads the one before, which goes to [the bin](undo.md#the-bin) once the new one is written.

<a id="when-a-draft-stops"></a>

## 🚧 When a draft stops

- **The card is in Draft failed.** Its `Application` note says why at the top. [Change the draft](#change-it), which was kept, or [look the message up](troubleshooting.md#drafts-and-their-checks).
- **The card is back in To draft.** The AI is out of reach, and an [alert](alerts.md) says why. The draft starts once it is back.

<a id="after-you-apply"></a>

## 📮 After you apply

1. Open the advert from its link on the card, and send both PDFs on the company's own site. Right-click **PDF** to see where they are.
2. On the board, drag the card to **Applied**. After a minute, `applied` in its `Index` note gets the day you moved it.

If you applied on another day, type the date there yourself. To keep your answers to an application form, save them as `Form answers.md` in the job's folder.

- **If you move the card back,** the date stays, as the employer may have your documents. If you never applied, [take it out](undo.md#what-is-deleted-and-what-never-is).
- **If the date is wrong or missing,** see [which day it writes](board-reference.md#which-day-it-writes).

<a id="moving-a-card-back"></a>

## 🔙 Moving a card back

Move a card back into Shortlisted, and its CV and letter go to a bin for 30 days. What you typed stays, and so do the documents of a job you applied for. [Moving a card back, and the bin](undo.md) says how to get something back.

<a id="rules-for-every-application"></a>
<a id="sound-like-you"></a>

## 💬 Sound like you

A letter can fit the job and still sound like nobody. Two files let you put that right for every draft.

**In `config.toml`,** which is in `~/.config/rolecrawl/`, or `%APPDATA%\rolecrawl\` on Windows ([how to open it](your-files.md#open-your-settings)):

- **Your own words:** write `elevator_pitch`, `personal_values` and `personal_interests`. The AI uses them to find what you share with a company.
- **Your voice and your rules:** list files in `writing_guides`, such as samples of your writing, or how to sign off.
- **Words you never want:** put them in `doc_bans`, and [a check](configuration.md#checks-on-your-cv-and-cover-letter) enforces it.

**In `Evidence.md`:**

- **What each project changed,** even without a number: "the monthly report now takes an hour, not two days".
- **What limits it,** in the same line: not in use yet, shared with others, or your own estimate.

[The rules for CVs and cover letters](application-rules.md) say what each document holds.

---

[All guides](README.md)
