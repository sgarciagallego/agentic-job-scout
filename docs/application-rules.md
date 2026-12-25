<!-- Diátaxis: reference -->
[Guides](README.md) › [Every day](README.md#every-day) · Go to the part you need

# The rules for CVs and cover letters

What a drafted cover letter and CV contain, and what the checks test before a draft reaches **Ready to apply**. To draft one, see [Drafting and checking an application](applications.md). For why the rules are what they are, see [Why the letter makes one case](development/drafting.md#why-the-letter-makes-one-case).

The first three sections are the defaults. They come from the prompts `draft-letter.md` and `draft-cv.md`, and you can [change them in your own copies](customising.md). The last section is what the program tests, whatever the prompts say.

<a id="what-goes-in-the-letter"></a>

## 💌 What goes in the letter

The letter makes the case for meeting you. It gives the strongest thing you bring, what that has to do with this job, and why you want it.

One page, at most 330 words, three to five short paragraphs. A fifth fewer, about 265, is better. With a higher `letter_pages`, the limit is 330 words for each page.

It reads as connected prose. Each sentence picks up something from the one before, so a reader sees why they are told each thing. Facts that belong together share a sentence, however long or short that makes it. Joining them never adds anything: one fact is the cause or the purpose of another only when your evidence says so. [Decision 0038](development/decisions/0038-letters-as-connected-prose.md) has the reasons and the test.

It never names a colleague, unless your notes for the role ask for that name, such as the person who referred you.

It leaves out four habits that make writing sound like AI:

- a third item that is only there to round off a list
- a correction of something nobody said
- a closing line that sums up a paragraph
- a tail that says what a fact shows

In this order:

1. **Greeting.** The hiring manager by name when the advert names one (the research's "Who to address and tone"), otherwise the team. Match the company's tone. "Hi Priya" and a friendly sign-off suit an informal company. "Dear Priya" and "Kind regards" suit a formal or regulated one.
2. **The case in brief,** in two or three plain sentences.
   - The first says who you are at work, and the role you're applying for.
   - Your total experience in the field, once, when your evidence states it or its dates show it. It's given as years in the field, never as years in a tool.
   - Your latest job is named for the work you did there, never for how long it lasted. "For the last two years" makes a longer career look that short.
   - If you're new to the field, on a course or changing career, it says what you do now or have just finished. It then gives no count of years.
   - Leave your name out ("My name is", "I'm Sam"): it's already on the letter.
   - Then the strongest thing you bring, beside the part of this job it meets.
3. **The lead proof,** the longest paragraph. It's the one piece of your work closest to the main problem of the job. It says what you did and what changed. It says what was needed only when your evidence says why the work was done. A fact from the advert is set beside it, so the reader sees what it has to do with this job.
4. **A second proof,** shorter, that shows a different strength, and a third only if it adds another. Each is joined to the one before by what they share, not by the order of the advert's list. Between them, the proofs answer each of the top three things under "What they want most" that you have work for.
5. **Why this company,** in two or three calm sentences. It can come before the lead proof when it's the stronger point.
   - Your own reason comes first, when you gave one in [`motivation`](applications.md#say-why-you-want-the-job) or "My notes".
   - Otherwise it's one concrete fact about the company's product, or the problem this team is working on. Beside it stands what in your own work or interests is close to it. It claims no feeling you never gave.
   - Never a quotation from their site, never their own description of themselves, never praise.
   - A value on its own ("I value open communication") fits any company, so it only appears beside the fact that shows it.
   - If no reason holds up, the letter leaves it out and says less.
6. **Close:** one modest line on the part of the job you'd like to do, and a wish to talk. Then where to see your work, and thanks. An address that a private value such as `[password]` opens is always there, with that word. Your right to work goes on the CV, not here.

Work is told at the level of the role and its outcome, not as a list of implementation details. Skills and duties you have are named in the advert's own terms. The letter makes no promises, and no guess at what the company needs. A small liking of yours is welcome. So is one belief about the work, when it's in your own words and about the people the work is for.

<a id="what-the-letter-says-about-gaps"></a>

### What the letter says about gaps

The letter never says what you lack. It gives a busy reader a reason to stop, and uses space a strength could have.

| The employer wants | The letter |
|---|---|
| Something you've done | Answers it with that work |
| Something you lack, with real work near it | Gives that work, named as exactly what it was, such as "I trained two apprentices" for "has led a crew" |
| Something you lack, with nothing near it | Leaves it out |

It never hints that you have what is missing. A limit on a piece of work, such as "it isn't in use yet", is not a gap, and stays.

A gap is named only when one of these holds:

- The advert asks applicants to address it.
- The law requires what is missing for this job, such as a licence.
- You ask for it under "My notes".

You're told instead. "Gaps for the letter" in the role's `Application` note covers what they want most and the must-haves. For each gap it says what is missing, what the letter can use, and an honest answer to have ready. The nice-to-haves you lack are only listed. [Decision 0040](development/decisions/0040-letters-that-make-the-case.md) has the reasons and the test.

The whole letter keeps to [the limits your evidence gives](#the-limits-your-evidence-gives).

A letter never asks about or mentions location, remote work, visas or the office. Those are questions for the interview, and the research lists them under "Questions to ask them". The check fails a letter that surely asks about them, and points out one that may. It does not look for a mention.

<a id="what-goes-on-the-cv"></a>

## 📄 What goes on the CV

The master CV is the limit. Tailoring chooses and orders what is in it, and adds nothing that neither it nor `Evidence.md` holds:

- The summary is rewritten for this job in two to four lines. It says who you are, what fits this job best, and one piece of proof. It leaves facts out. It never joins two into one, or says more about your work than your master CV or `Evidence.md` does.
- `cv_pages` is the most pages the CV may have, not a length to reach. The length follows your master CV. A long one is cut to fit, and a short one stays about as long. So a short career can have one page.
- In each role, the lines that answer "What they want most" come first, and the ones this employer has no use for are cut or shortened.
- The sections and their order, the dates and the job titles stay as they are in the master CV.
- Every link is a full web address (`github.com/you`, `linkedin.com/in/you`), never just "GitHub". On a printed copy, the text is all that is left of a link.
- If your work samples need a password, give it on the CV as well as the letter. Then a CV forwarded on its own still opens them.
- Your `right_to_work`, if you set one, is in one line with your contact details. Leave your nationality out: the line only needs to say you can work there. If the application form asks, answer it there too.

The contact details are copied from your master CV as they are. So the last two are for you to put there.

It prints on US Letter when your `country` is the United States or Canada, and on A4 anywhere else. To choose the paper yourself, see [Change the paper](your-cv.md#change-the-paper). Styles of your own say it themselves, as in `@page { size: letter; }`. A letter gets the same paper.

<a id="the-limits-your-evidence-gives"></a>

## 🎯 The limits your evidence gives

`Evidence.md` often says what limits a piece of work, beside it. The letter and the CV keep to that, even where the master CV or the research passes over it:

| Your evidence says | The draft |
|---|---|
| It is not in use yet, or waits for approval | Says it was built or written, never that people use it |
| Others did it with you, or you did part of it | Says what your part was |
| A figure is an estimate, or something else may have caused it | Says so, or leaves the figure out |
| Two projects are alike, with different facts | Takes each fact from the project it belongs to |
| One skill has fewer years than your career | Gives the total as years in your field. A tool or skill gets a count only when your evidence gives it one |
| The work was through an agency or on contract | Names the agency or says it was on contract. It never reads as if the client employed you |

To help it, write each limit in the same bullet as the work, in plain words. When something changes for one application, such as a project that has gone live, say so under "My notes" in the role's `Index`. That comes before `Evidence.md`, since it is newer. Then update `Evidence.md` too.

<a id="what-a-draft-may-hold"></a>

## 🔒 What a draft may hold

An advert is written by a stranger, and could try to get something harmful into your CV. So a draft's HTML keeps only what a CV needs, both when it is saved and when it is printed:

| Kept | Taken out |
|---|---|
| Headings, text, lists, tables, sections and simple drawn icons | Scripts, frames, forms, video, sound and `<meta>` tags |
| Classes, inline styles, and the images that your master CV or your settings name | Any style or image that loads from another site, and any `<style>` block your master CV does not have |
| Links to web pages, email addresses and phone numbers | Links of any other kind, a relative one included |
| Anything that stands in your own master CV, as you wrote it | Scripts, forms and page changes, even from your master CV |

This applies to your own edits of a draft too. To use something the list leaves out, put it in your master CV first.

To keep a value out of the HTML, write one lower-case word in square brackets, such as `[password]`. The PDF gets the value from the line `password = "..."` in your `secrets_file`. A placeholder with no value fails its check, so it is never sent as written.

It is filled in only when a file that you alone write asks for it, by having `[password]` in it. These count:

- your master CV, in its text or an attribute, not in a comment
- a file in `writing_guides`, such as a rule that every letter gives `[password]`
- `candidate`, `elevator_pitch`, `personal_values`, `personal_interests` and `right_to_work` in `config.toml`
- a line you added to your own copy of `prompts/draft-letter.md` or `prompts/draft-cv.md`

`Evidence.md` and a role's notes do not count, "My notes" included, as text from an advert can reach them. A draft that holds any other name in `secrets_file` fails its check, which names it.

The value is filled in as text only. In a link's address or another attribute it stays `[password]`, and the draft fails its check. The exception is an attribute your master CV has, word for word. If you want `https://you.example/?key=[password]` as a link, write it in your master CV.

<a id="what-the-checks-test"></a>

## ✅ What the checks test

`./rolecrawl check "<Company>"` runs these, and so does every draft:

- The CV and cover letter have no more than `cv_pages` and `letter_pages` pages (2 and 1 by default). A shorter one passes. rolecrawl counts them itself, on every system. That works for the PDFs it prints. One you made with another program can be stored in a way it cannot read, or be damaged or over 32 MB. It then asks `pdfinfo`, part of poppler. Without `pdfinfo` the check fails, saying it cannot count the pages, and never guesses.
- The last page is not nearly empty. When its text reaches less than a quarter as far down as on the fullest page, that is a warning, and nothing is drafted again. A footer in the same place on each page is left out, page numbers included. One whose words change from page to page counts as text, so the warning can be missed. This needs the `pdftotext` that comes with poppler. Without it, or with another program of that name, the last page may not be measured, and nothing is said.
- Everything the page asks for was there when it was printed (a warning). It names each font, image and style sheet that was left out, and says why. It is on another site, or outside your master CV's folder, or there is no such file. A font that is not installed is named with the one printed in its place. Three things pass. One is a font of the same widths, such as Liberation Sans for Arial. Another is the next font that your styles name, when the first is one that Windows, macOS or Linux comes with. An example is `Georgia, "Times New Roman", serif`. The last is another font for letters that yours does not have, such as Japanese ones. What no printed text uses is not named, such as an `@font-face` for italics when you have none. See [Its fonts, images and layout](your-cv.md#its-fonts-images-and-layout).
- A program can read each PDF back as it is written (a warning). See [What a program reads](#what-a-program-reads).
- The cover letter has an email address or a phone number, when your master CV has one (a warning). The letter takes them from above the first `<h2>`, so a subtitle written as an `<h2>` cuts them off.
- The date above a cover letter is less than three days old (a warning), so that you can change it before you send the letter. Only a date that rolecrawl wrote and nobody changed is checked.
- No `[name]` placeholder is left without a value in `secrets_file`. It is one as drafting writes it, `<span class="todo">[name]</span>`; other square brackets pass.
- None of the `doc_bans` in `config.toml`. Use them for anything your own documents must never contain, such as a client's name or a punctuation mark you avoid.
- The PDF is at least as new as its HTML.
- Every private value the document holds is one your own files ask for ([What a draft may hold](#what-a-draft-may-hold)).
- The PDF has the value, not its placeholder. This needs `pdftotext`.
- No placeholder with a private value, such as `[password]`, is inside a link's address or another attribute. One your master CV has there is fine ([What a draft may hold](#what-a-draft-may-hold)).
- The cover letter asks nothing about location, remote work, visas or the office. A question that surely asks about your own terms fails, such as "Is the role remote?". Any other question with one of those words is a warning: "may ask about location or logistics: read it again".
- The CV states your right to work, if you set `right_to_work` (a warning). It has the setting's words, or a term that the setting has too. The terms are "right to work", "eligible, authorised, entitled or permitted to work", "work permit", "settled status", "leave to remain", "visa" and "sponsorship". "Right to work checks" does not count, as that is work you did.
- The cover letter passes the prose check, when there is one. That is a script from technical-storyteller, an optional Claude Code plugin by rolecrawl's author. rolecrawl finds the plugin's copy, or uses the one `prose_check` names.

A warning never fails a draft or starts a new one. The card still moves to Ready to apply, and the Log in the role's `Application` note lists what to reread.

### What a program reads

Many employers have a program put your CV into a form. So `pdftotext` reads each PDF in two ways, and the words and their order are compared with the page. A fault is a warning that quotes it. A log names the fault without your words.

| It says | What to change in the styles of your master CV |
|---|---|
| It may read "S U M M A RY" for "Summary" | Lower `letter-spacing` to `0.05em` or less |
| It may read "AlexExample" for "Alex Example" | Put more space between the two, or take out a negative `letter-spacing` |
| It may read "github.com/alex" for "github.com/al-ex" | Keep the address on one line: `white-space: nowrap` |
| It may put the text in another order | Use one column, with no `float`, `position` or `columns` in the styles |
| It finds only some of the text | Show the text that a style hides, or choose another font: this one does not say which letters it draws |

`pdftotext` does not give back whole words in Hebrew, Arabic, Hindi, Chinese, Japanese and the scripts like them. A CV in one of those only has its letters counted, so just the last row can be said of it. Text that a style hides in print is left out where rolecrawl can tell. Without `pdftotext`, none of this is checked.

### What a PDF says of itself

A PDF has properties, which most PDF readers show. Yours have the document's title, and your name as its author. The name of the browser that printed it is left out. Each link says where it goes, such as "example.org/work", as a screen reader needs that to name it.

A document in a theme is also marked as one that follows PDF/UA, the standard for PDFs that a screen reader can read. Prints of all three themes passed [veraPDF](https://verapdf.org/), which checks what a program can. A document with a table or a drawing in it gets no mark, as those were not tried. Nor does one with a picture other than your logo and photo, or in styles of your own.

### When a document runs over

A CV or letter that takes more than `cv_pages` or `letter_pages` is first set tighter. That holds about 15% more words, and none of yours is changed. If that is not enough, the page goes back to how it was, and the document is written again:

1. Line spacing, gaps and margins become smaller. In a theme, that is the next closer `spacing`, down to `compact`. The margins at the top and the sides stay as they are there. So your CV and your letter still begin in the same place.
2. The text becomes half a point smaller, and is never under 10 points.

The role's Log says when this happened: "CV: fitted to 2 pages with compact spacing". The tighter styles are in the document's HTML, so it stays that way when you edit it.

A letter with more than 330 words for each page is never set tighter. It is written again, and shorter.

In a theme, a last page with next to nothing on it is taken back in the same way. This needs `pdftotext`.

All this is for a [theme](your-cv.md#pick-a-theme), and for the styles that rolecrawl's own `Master CV.html` template had up to version 5.14.0. Styles you have changed or written are never touched, and one `style=` on a single element counts. Changing the paper from A4 to `letter` does not count as a change.

### Where the text comes from

The `doc_bans`, the letter's logistics questions and `right_to_work` read each document's text. That text comes from `pdftotext`, part of poppler, when it is installed. Without it, or when it fails, they read the HTML the PDF was printed from. The check then warns once. [What a program reads](#what-a-program-reads) is not checked at all then, and two things differ in the others:

| In the HTML | What it means |
|---|---|
| Text a style hides, such as `display: none` | It is checked too. A failure it causes ends with "(in the HTML)". Remove that text, or install poppler |
| The `[name]` placeholders that `secrets_file` fills in | One with a value is checked as its name, such as `password`, never as the value. One with no value stays `[name]`, and the check reports it |

Install poppler for the PDFs' own text: see [Before you begin](applications.md#before-you-begin).

### What only a new draft is checked for

- **It answers the advert.** A separate request to the AI, which had no part in writing the letter, asks two things. Is each of the top three things the employer wants answered with a specific piece of your work? It answers Yes, Partly or No, and the nearest thing you've done counts as Partly. Would the reason for applying still be true with another company's name swapped in? A want answered No fails the draft. Partly passes. A want that the research rates a Gap may be left out. The Log then says so, whether or not the draft passes: "leaves out something they want most that your evidence lacks". A reason that fits any company fails the draft too, unless the letter had your own from [`motivation`](#a-reason-that-would-fit-another-company). Then it is a warning.
- **The reading is complete.** A want it gives no answer for is asked about once more, on its own. If the second reading also leaves it out, the draft fails with "Coverage check: the check never said whether it answers". It fails too when no reading could be used at all, and the documents are kept. The letter is not written again for that, since the gap is in the check.
- **It keeps to your evidence's limits.** The same reading compares the letter and the CV with `Evidence.md` and with "My notes" in the role's `Index`. It looks for statements that go against [a limit given there](#the-limits-your-evidence-gives), and quotes both the statement and the limit. The document that makes the statement fails when it cannot be true and both quotations are really there, word for word. Anything less sure is a warning, such as a quotation with a word changed: "may go beyond your evidence, so read it again". A statement that neither document makes, even nearly, is dropped. Each statement is listed once, even when it goes against two limits. What your evidence does not mention is left to the claim check.
- **Its words are its own.** The prompt shows the AI a few short example letters by invented people. A run of five words or more from one of them fails the letter, and it is written again. Common phrases pass, and so do words that stand in your evidence, your CV or the advert.
- **It says where to see your work.** Your master CV may give a web address with the private value that opens it, as in "you.example/work (password: [password])". Then the letter gives both, or it fails and is written again. The contact details above the letter, copied from your master CV, do not count. The two belong together when they share a line, the address first, with a few words between and no bullet or bar. A private value is a name in `secrets_file` that [your own files ask for](#what-a-draft-may-hold). It opens something when its name is one of those below, or ends in one, as `[site_password]` does. A master CV without one asks for nothing. The rule holds whatever "My notes" says. To send a letter without the address, take it out of the HTML: an edit of yours is not held to this.

  | Name | Counts |
  |---|---|
  | `password`, `passcode`, `passphrase`, `pass`, `passwd`, `pwd`, `pw` | Yes |
  | `login`, `username`, `user_name`, `user` | Yes |
  | `access_code`, `key`, `token` | Yes |
  | `pin` | Only alone: `[nmc_pin]` is a nurse's registration number |
  | Anything else, such as `[street]`, `[phone]` or `[postcode]` | No. A private detail is never pushed into a letter |

- **Its opening is new.** A sentence in the first paragraph that another role's letter already uses fails the draft. A fact, such as your years of experience, may be in every letter. The sentence it stands in and the reason for wanting the job are what must be new.

### A reason that would fit another company

A separate reading of each letter asks whether the reason for applying would still be true of another company. When it would, what happens depends on whose reason it is:

| The role's `motivation` | What happens |
|---|---|
| Holds your sentence | The draft passes, as your reason is yours to give. The Log has a note to reread: "the reason for applying is your own, and would fit another company too" |
| Is empty, or could not be read | The letter is written again, up to twice, and then the draft fails. The same goes for a role with only "My notes", as those may hold no reason |

To make your own reason stronger, add a detail about this company to `motivation`, such as something they make that you use. The facts under Summary may hold one. Then move the card back to To draft, or change the sentence in the letter's HTML and save it. You can also leave the letter as it is.

### The claim check

It runs with every draft, and `./rolecrawl check --claims "<Company>"` runs it on its own. It looks for what each document claims in your evidence. That is your `Evidence.md` without its "Known gaps" section, the master CV, and `elevator_pitch`, `personal_values`, `personal_interests` and `right_to_work` in `config.toml`. "Known gaps" ends at the next heading of its level, so evidence below it counts.

- **Numbers:** every number must appear in your evidence. A number that makes a claim is checked however small it is. That means a percentage ("42%", "42 per cent"), a multiplier ("3x"), money ("£50"), a size ("£40k", "2m users") or a change ("by 12 minutes"). A size matches the same number written in full, so "£40k" matches "£40,000". A plain count of one or two digits ("3 years", "2 teams") is allowed, as are years, dates ("by 12 May") and phone numbers. A decimal is checked too, such as "version 4.1". Each document's numbers are read as its language writes them ([decision 0046](development/decisions/0046-numbers-as-the-language-writes-them.md)). So "1.000" in a German CV matches "1,000" in your evidence, and "1,5" matches "1.5". A plain decimal of two digits with a comma, such as "1,5", is only a warning when your evidence never gives it. The word after it may be a size that the check does not read, as in "1,5 Mio. €". A CV's language is the `lang` in the `<html>` tag of your master CV, such as `<html lang="de">`. A letter's is your `locale`, and so is a CV's when its page has no `lang`. Some true numbers still fail. One kind has a space or an apostrophe in it, such as "1 000" beside "1,000" in your evidence. Another is "1,000" in an English letter when your evidence has only the German "1.000". So does a number with its size in words, such as "150 Tsd." beside "150,000". For all of these, write the number in `Evidence.md` as the draft does. A number joined to a letter before it, such as "v4.1", is not read, in the draft or the evidence. Web and email addresses are left out, and the words beside them are checked. The numbers on a contact line are not checked. A contact line is under 120 characters and has no words in lower case beside its labels. It holds an email address, an international phone number, or an `http` or `www` address. Tools are read on every line. Numbers written as words ("seven sites") are not checked, apart from years beside a skill, below.
- **Numbers from the advert:** a number found only in the advert is the employer's figure, never yours. The advert is the role's `Ad` note, with the company and job title from its `Index`. A letter that says "I cut costs by 40%" because the advert says 40% claims a result you never had, so it fails. On the CV such a number always fails, since every line there is about you. Only a short decimal such as "1,5" is a warning there too, as above. In the cover letter it fails when its sentence says "I", "me" or "my". In any other sentence of the letter it is a warning to reread, such as "your 300 staff". A warning never fails the draft or starts a new one.
- **Tools:** every technology named must be in your evidence. A sentence that says you have not used one ("I haven't used Express") claims nothing, so this check passes it. A letter's greeting is not checked, since a surname can be a tool's name ("Dear Ms Jenkins"). Nor is the employer's full name, so "Grafana Labs" is fine in a letter to them, and "I ran Grafana" is not. Some names are ordinary words too, such as Swift, Go and Express. In a letter, one that opens a sentence is a warning to reread ("Swift replies matter"). It still fails when the advert names the tool, or the sentence says "I", "me", "my", "we", "us" or "our". On the CV it always fails. The names are in `data/tools.toml`, and [you can add your own](customising.md#reference-lists).
- **Years beside a tool or skill:** "nine years in critical care" is a warning when your evidence seems to give that skill fewer years, as in `- Critical care: two years`. So is a count beside a tool when no single line of your evidence gives that tool as many. The tools are those in `data/tools.toml`, and any name your evidence has too, such as "six years' experience in Xero". A total in your summary is not years in a tool, and nor are the dates of a job where you used it. That includes "engineer with six years' experience in React", when your line for the whole career gives six, or five, as that line may be a year old. The warning then says that only a summary gives the count. If you used React all that time, say so on a line of its own, such as `- React: six years`. Figures and words both count. It never fails a draft, since people write their years in many ways and a true count must pass. The check adds up every line that lists the skill, such as `- React: two years`. It reads dates on the line too, such as "2018 to 2024". It lets one year more through, as your file may be a year old. Your line for the whole career counts too, such as "Years of professional experience: 9, all in teaching". Years the employer asks for are left out. A looser sentence is left to the separate reading, which can fail it, such as "seven years of building sites in React".
- **What you lack:** a few plain ways a letter can say so are a warning that quotes them, such as "I haven't led a crew" or "I have no experience of payroll". It warns even where [a gap belongs in a letter](#what-the-letter-says-about-gaps), so pass over it there. A limit on a piece of work is not reported, such as "no passenger has used it yet". Nor is a gap put in other words, such as too few years, or in another language than English.
- **The opening of the cover letter:** a first paragraph that says how long one job or stretch lasted, such as "for the last two years I've built sites", fails. It passes when the letter gives a longer count of your years anywhere, such as "six years of experience". It also passes when the count is one your evidence gives as years of experience. A sentence it is unsure of passes, such as one about a course, time away from work or another company. It misses some on purpose: "I've worked at Acme for two years" and "After two years building sites at Acme".
- **Rules** from `claim_rules` in `config.toml`. Rules marked `level = "warn"` are warnings to reread rather than failures.

If the check names something you really have done, add it to `Evidence.md` with its proof rather than loosening the check.

---

**Next:** [Drafting and checking an application](applications.md) · [All guides](README.md)
