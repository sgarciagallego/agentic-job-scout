<!-- Diátaxis: reference -->
# The rules for CVs and cover letters

What a drafted cover letter and CV contain, and what the checks test before a draft reaches **Ready to apply**. To draft one, see [Drafting and checking an application](applications.md). For why the rules are what they are, see [Drafting](how-it-works.md#drafting) in How it works.

The first three sections are the defaults. They come from the prompts `draft-letter.md` and `draft-cv.md`, and you can [change them in your own copies](customising.md). The last section is what the program tests, whatever the prompts say.

<a id="what-goes-in-the-letter"></a>

## 💌 What goes in the letter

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
2. **Who you are and why them.**
   - One plain sentence says who you are at work, and the role you're applying for.
   - Your total experience in the field, once, when your evidence states it or its dates show it. It's given as years in the field, never as years in a tool.
   - Your latest job is named for the work you did there, never for how long it lasted. "For the last two years" makes a longer career look that short.
   - If you're new to the field, on a course or changing career, it says what you do now or have just finished. It then gives no count of years.
   - Leave your name out ("My name is", "I'm Sam"): it's already on the letter.
   - Then the reason: one concrete fact about the company's product, or the problem this team is working on. It's said in your own words, and leads to one piece of your own work or an interest, with what the two have in common. It may end on a modest wish for such work.
   - It makes no promises, and no guess at what the company needs. A small liking of yours is welcome. So is one belief about the work, when it's in your own words and about the people the work is for.
   - Never a quotation from their site, never their own description of themselves, never praise.
   - A value on its own ("I value open communication") fits any company, so it only appears beside the fact that shows it.
   - If no reason holds up, the letter leaves it out and says less.
3. **What you'd bring.** The top three things under "What they want most". Each is answered with what you did, where, and what it changed, in the advert's own terms for skills and duties. It's told at the level of the role and its outcome, not as a list of implementation details. Work done in the same place is told together, where the order allows.
4. **Gaps,** only where the research's "Gaps for the letter" says so.
   - One of the top three that you lack is always answered, once and briefly, with no apology. It's told with the nearest thing you've done, and how you're closing the gap if your evidence says so.
   - A nice-to-have you lack is left out.
   - Where you have the same kind of experience, such as another database where the advert says "ideally PostgreSQL", say what you've done, as a strength.
5. **Close:** where to see your work, availability and a thank-you. Your right to work goes on the CV, not here.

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

The template prints on A4. For the United States and Canada, change `size: A4` to `size: letter` in your master CV. A letter borrows the same styles, so it follows.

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

<a id="what-the-checks-test"></a>

## ✅ What the checks test

`./rolecrawl check "<Company>"` runs these, and so does every draft:

- The CV and cover letter have no more than `cv_pages` and `letter_pages` pages (2 and 1 by default). A shorter one passes. rolecrawl counts them itself, on every system. That works for the PDFs it prints. One you made with another program can be stored in a way it cannot read, or be damaged or over 32 MB. It then asks `pdfinfo`, part of poppler. Without `pdfinfo` the check fails, saying it cannot count the pages, and never guesses.
- The last page is not nearly empty. When its text reaches less than a quarter as far down as on the fullest page, that is a warning, and nothing is drafted again. A footer in the same place on each page is left out, page numbers included. One whose words change from page to page counts as text, so the warning can be missed. This needs the `pdftotext` that comes with poppler. Without it, or with another program of that name, the last page may not be measured, and nothing is said.
- No `[name]` placeholder is left without a value in `secrets_file`. It is one as drafting writes it, `<span class="todo">[name]</span>`; other square brackets pass.
- None of the `doc_bans` in `config.toml`. Use them for anything your own documents must never contain, such as a client's name or a punctuation mark you avoid.
- The PDF is at least as new as its HTML.
- Every private value the document holds is one your own files ask for ([What a draft may hold](applications.md#what-a-draft-may-hold)).
- The PDF has the value, not its placeholder. This needs `pdftotext`.
- No placeholder with a private value, such as `[password]`, is inside a link's address or another attribute. One your master CV has there is fine ([What a draft may hold](applications.md#what-a-draft-may-hold)).
- The cover letter asks nothing about location, remote work, visas or the office. A question that surely asks about your own terms fails, such as "Is the role remote?". Any other question with one of those words is a warning: "may ask about location or logistics: read it again".
- The CV states your `right_to_work`, if you set one (a warning).
- The cover letter passes the prose check, when there is one. That is a script from technical-storyteller, an optional Claude Code plugin by rolecrawl's author. rolecrawl finds the plugin's copy, or uses the one `prose_check` names.

A warning never fails a draft or starts a new one. The card still moves to Ready to apply, and the Log in the role's `Application` note lists what to reread.

### Where the text comes from

The `doc_bans`, the letter's logistics questions and `right_to_work` read each document's text. That text comes from `pdftotext`, part of poppler, when it is installed. Without it, or when it fails, they read the HTML the PDF was printed from. The check then warns once. Two things differ then:

| In the HTML | What it means |
|---|---|
| Text a style hides, such as `display: none` | It is checked too. A failure it causes ends with "(in the HTML)". Remove that text, or install poppler |
| The `[name]` placeholders that `secrets_file` fills in | One with a value is checked as its name, such as `password`, never as the value. One with no value stays `[name]`, and the check reports it |

Install poppler for the PDFs' own text: see [Before you begin](applications.md#before-you-begin).

### What only a new draft is checked for

- **It answers the advert.** A separate reading, by Claude with no part in writing it, asks two things. Is each of the top three things the employer wants answered with a specific piece of your work? It answers Yes, Partly or No, and a gap the letter admits counts as Partly. Would the reason for applying still be true with another company's name swapped in? A want answered No fails the draft, and so does a reason that fits any company. Partly passes.
- **The reading is complete.** A want it gives no answer for is asked about once more, on its own. If the second reading also leaves it out, the draft fails with "Coverage check: the check never said whether it answers". The letter is not written again for that, since the gap is in the check.
- **It keeps to your evidence's limits.** The same reading compares the letter and the CV with `Evidence.md` and with "My notes" in the role's `Index`. It looks for statements that go against [a limit given there](#the-limits-your-evidence-gives), and quotes both the statement and the limit. The document that makes the statement fails when it cannot be true and both quotations are really there, word for word. Anything less sure is a warning, such as a quotation with a word changed: "may go beyond your evidence, so read it again". A statement that neither document makes, even nearly, is dropped. Each statement is listed once, even when it goes against two limits. What your evidence does not mention is left to the claim check.
- **Its words are its own.** The prompt shows Claude a few example openings by invented people. A run of five words or more from one of them fails the letter, and it is written again. Common phrases pass, and so do words that stand in your evidence, your CV or the advert.
- **Its opening is new.** A sentence in the first paragraph that another role's letter already uses fails the draft. A fact, such as your years of experience, may be in every letter. The sentence it stands in and the reason for wanting the job are what must be new.

### The claim check

It runs with every draft, and `./rolecrawl check --claims "<Company>"` runs it on its own. It looks for what each document claims in your evidence. That is your `Evidence.md` without its "Known gaps" section, the master CV, and `elevator_pitch`, `personal_values`, `personal_interests` and `right_to_work` in `config.toml`. "Known gaps" ends at the next heading of its level, so evidence below it counts.

- **Numbers:** every number must appear in your evidence. A number that makes a claim is checked however small it is. That means a percentage ("42%", "42 per cent"), a multiplier ("3x"), money ("£50"), a size ("£40k", "2m users") or a change ("by 12 minutes"). A size matches the same number written in full, so "£40k" matches "£40,000". A plain count of one or two digits ("3 years", "2 teams") is allowed, as are years, dates ("by 12 May") and phone numbers. A decimal is checked too, such as "version 4.1". A number joined to a letter before it, such as "v4.1", is not read, in the draft or the evidence. Web and email addresses are left out, and the words beside them are checked. The numbers on a contact line are not checked. A contact line is under 120 characters and has no words in lower case beside its labels. It holds an email address, an international phone number, or an `http` or `www` address. Tools are read on every line. Numbers written as words ("seven sites") are not checked, apart from years beside a skill, below.
- **Numbers from the advert:** a number found only in the advert is the employer's figure, never yours. The advert is the role's `Ad` note, with the company and job title from its `Index`. A letter that says "I cut costs by 40%" because the advert says 40% claims a result you never had, so it fails. On the CV such a number always fails, since every line there is about you. In the cover letter it fails when its sentence says "I", "me" or "my". In any other sentence of the letter it is a warning to reread, such as "your 300 staff". A warning never fails the draft or starts a new one.
- **Tools:** every technology named must be in your evidence. Sentences that admit a gap ("I haven't used Express") are fine. A letter's greeting is not checked, since a surname can be a tool's name ("Dear Ms Jenkins"). Nor is the employer's full name, so "Grafana Labs" is fine in a letter to them, and "I ran Grafana" is not. Some names are ordinary words too, such as Swift, Go and Express. In a letter, one that opens a sentence is a warning to reread ("Swift replies matter"). It still fails when the advert names the tool, or the sentence says "I", "me", "my", "we", "us" or "our". On the CV it always fails. The names are in `data/tools.toml`, and [you can add your own](customising.md#reference-lists).
- **Years beside a tool or skill:** "nine years in critical care" is a warning when your evidence seems to give that skill fewer years, as in `- Critical care: two years`. So is a count beside a tool when no single line of your evidence gives that tool as many. The tools are those in `data/tools.toml`, and any name your evidence has too, such as "six years' experience in Xero". A total in your summary is not years in a tool, and nor are the dates of a job where you used it. Figures and words both count. It never fails a draft, since people write their years in many ways and a true count must pass. The check adds up every line that lists the skill, such as `- React: two years`. It reads dates on the line too, such as "2018 to 2024". It lets one year more through, as your file may be a year old. Your line for the whole career counts too, such as "Years of professional experience: 9, all in teaching". Years the employer asks for are left out. A looser sentence is left to the separate reading, which can fail it, such as "seven years of building sites in React".
- **The opening of the cover letter:** a first paragraph that says how long one job or stretch lasted, such as "for the last two years I've built sites", fails. It passes when the letter gives a longer count of your years anywhere, such as "six years of experience". It also passes when the count is one your evidence gives as years of experience. A sentence it is unsure of passes, such as one about a course, time away from work or another company. It misses some on purpose: "I've worked at Acme for two years" and "After two years building sites at Acme".
- **Rules** from `claim_rules` in `config.toml`. Rules marked `level = "warn"` are warnings to reread rather than failures.

If the check names something you really have done, add it to `Evidence.md` with its proof rather than loosening the check.
