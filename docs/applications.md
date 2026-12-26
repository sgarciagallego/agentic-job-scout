<!-- Diátaxis: how-to -->
[Guides](README.md) › [Every day](README.md#every-day) · 6 minutes to read

# Drafting and checking an application

Move a card into **To draft**, and your AI assistant writes a CV and a cover letter for that job. You read both, change what you like, and send them yourself.

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.

<a id="its-fonts-images-and-layout"></a>
<a id="before-you-begin"></a>

## 📦 Before you begin

You need a role on the board ([Quick start](../README.md#quick-start)), and these:

- **A master CV:** an HTML file that setup makes, for you to fill in. It can have [your own fonts, images and layout](your-own-css.md#its-fonts-images-and-layout).
- **`Evidence.md`, filled in.** A draft may claim only what is there or in your master CV.
- **Chrome, Chromium or Edge,** which prints the PDFs. If rolecrawl cannot see yours, [show it where](install.md#finding-the-browser).
- **The watcher,** which acts when you move a card. `./rolecrawl schedule` starts it.

Add [poppler](install.md#optional-extras) if you can. The checks can then read your PDFs as an employer's program would.

<a id="say-why-you-want-the-job"></a>

## 💡 Say why you want the job

One rough sentence of your own does more for a letter than anything the AI can infer.

1. Open the card, and read what the employer does. Its `Company` note has more.
2. Type your reason in `motivation`, near the top, such as "My sister uses a braille display, and theirs is the only one she likes." Spelling and style do not matter.

The card then shows your sentence in place of "Add motivation". If it shows neither, [put that right](troubleshooting.md#cards-and-the-board).

You can leave it empty. The letter then gives a reason that the AI inferred, and the role's `Application` note says so. Put your reason in `motivation`, as the check [does not count one under "My notes"](checks.md#a-reason-that-would-fit-another-company).

<a id="drafting"></a>
<a id="draft-it"></a>

## 📝 Draft it

1. Move the card into **To draft**, by dragging it or [from the keyboard](daily-use.md#move-a-card-without-dragging). Or run `./rolecrawl draft "<Company>"`.
2. Wait 5 to 15 minutes, or longer the first time. The card is in Drafting meanwhile.
3. When the card is in **Ready to apply**, open the role's `Application` note. The table under Documents links the PDFs.

You can move several cards at once. [How it works](how-it-works.md#drafting) says what the AI does with them.

<a id="read-what-it-wrote"></a>

## 🔍 Read what it wrote

What you send is your own statement, so read both documents. Change anything you would never say yourself.

The `Application` note says where to look first, under "Reread before you send". Tick each point once you have looked at it:

- **"comes only from the advert"** marks a number that is the employer's, so check that its sentence claims nothing for you.
- **"may go beyond your evidence"** quotes a limit you gave. Reword the sentence if a reader would believe more than is true.
- **"The reason for wanting the job is the AI's, not yours"** is there when you gave none. Read it under "The reason your letter gives", and keep it only if it is true.

Before an interview, read the `Preparation` note. "If they ask about a gap" has an answer for what the letter leaves out about you.

[The rules for CVs and cover letters](application-rules.md) say what each document holds, and what is checked.

<a id="changing-a-draft"></a>
<a id="change-it"></a>

## 📄 Change it

Correct the wording yourself, or have it written again.

### Correct the wording yourself

1. Open the HTML file of the CV or the letter in a text editor. It is in the role's folder, beside the PDF.
2. Change the words, and save.

The watcher prints the PDF again, runs the checks, and writes the result in the `Application` note. The card is then in Ready to apply when every check passes, and in Draft failed when one does not.

Without the watcher, print the page to PDF from your browser. Then run `./rolecrawl check "<Company>"`, which lists what to fix or says "Ready to send".

### Have it written again

1. Under "My notes" in the role's `Index`, write what to say or to leave out.
2. Move the card back into **To draft**.

The new draft starts from scratch and never reads the one before, which goes to [the bin](undo.md#the-bin) once the new one is written.

<a id="when-a-draft-stops"></a>

## 🚧 When a draft stops

- **The card is in Draft failed.** The top of its `Application` note says why. [Look it up](troubleshooting.md#drafts-and-their-checks), and [change the draft](#changing-a-draft), which was kept.
- **The card is back in To draft.** The AI is out of reach, and an [alert](alerts.md) says why. The draft starts once it is back.

<a id="after-you-apply"></a>

## 📮 After you apply

1. Send both documents on the company's own site.
2. Move the card to **Applied**. After a minute, `applied` gets the day you moved it. Type the date yourself if you applied on another day.

To keep your answers to an application form, save them as `Form answers.md` in the role's folder.

- **If you move the card back,** the date stays, as the employer may have your documents. If you never applied, [take it out](undo.md#what-is-deleted-and-what-never-is).
- **If the date is wrong or missing,** see [which day it writes](board-reference.md#which-day-it-writes).

<a id="moving-a-card-back"></a>

## 🔙 Moving a card back

Move a card back on the board to undo what moving it forward made:

| You move the card back into | What happens after a minute |
|---|---|
| Shortlisted | Its CV and cover letter go to a bin, for 30 days |
| To add | The same, and its company is researched again |

What you typed stays, and so do the documents of a role you applied for. [Moving a card back, and the bin](undo.md) says how to get something back.

<a id="rules-for-every-application"></a>
<a id="sound-like-you"></a>

## 💬 Sound like you

A letter can fit the job and still sound like nobody. Give the AI what only you can, and it is used in every draft:

- **Your own words:** write `elevator_pitch`, `personal_values` and `personal_interests` in `config.toml`. The AI uses them to find what you share with a company.
- **Your voice:** list a voice profile and samples of your writing in `writing_guides`.
- **What each project changed:** say it in `Evidence.md`, even without a number: "the monthly report now takes an hour, not two days".
- **What limits it:** say in the same line if it is not in use yet, was shared, or is your own estimate.
- **Your own rules:** put them in a file in `writing_guides`. Name the tools you only tried, your weakest area, and how to sign off.
- **Rules that a pattern can catch:** put them in `claim_rules` and `doc_bans`, and [the checks](configuration.md#checks-on-your-cv-and-cover-letter) enforce them.

---

[All guides](README.md)
