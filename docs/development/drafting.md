<!-- Diátaxis: reference -->
# How a CV and a letter are drafted

For contributors: how a CV and a letter are written and checked, and where the shape of the letter comes from. [How it works](../how-it-works.md) is the short version, for users.

<a id="drafting"></a>

## 📝 Drafting

[Drafting and checking an application](../applications.md) is for the person who drafts, and [The rules for CVs and cover letters](../application-rules.md) say what goes in a letter.

### The steps

Move a role's card into **To draft** on the board, or run `./rolecrawl draft "<Company>"`. With the watcher running (`./rolecrawl schedule` starts it), the card is picked up within a few seconds:

| Step | What happens | Card |
|---|---|---|
| 1 | Your master CV is printed once, to find [what does not load](../your-own-css.md#its-fonts-images-and-layout). The role is researched in depth, if that's not done yet. Its `Preparation` note gets "What they want most": the four to six things the employer most wants, ranked, with your best evidence for each | Drafting |
| 2 | The cover letter is drafted from the whole advert, that list, the company's profile, your `Evidence.md`, your own words and your `writing_guides` | Drafting |
| 3 | Your master CV (`master_cv`) is tailored to the role | Drafting |
| 4 | Both are saved as HTML in the role's folder and printed to PDF. One that runs a few lines over its pages [may be set tighter](#when-a-document-runs-over) | Drafting |
| 5 | They're checked (see [How each check decides](#how-each-check-decides)). Each document is drafted up to three times, with the failed checks listed each time. Each answer can go back once more for a tool's years | Drafting |
| 6 | Passed | Ready to apply |
| 6 | Still failing, or something stopped it | Draft failed |

One role usually takes 5 to 15 minutes, most of it the AI's reading and writing. The first time, with the deep research still to do, it can take longer. Several cards moved together are drafted at the same time, up to `draft_workers`. The others wait in **To draft** until one of those is done.

### How it is built

- **One role at a time, from the whole advert.** Each draft is its own request. It's given the company, the job title, the full `Ad` note, what is folded under "What the letter was written from" in `Preparation`, and the company's profile. It also gets `Evidence.md`, the master CV, your own words and your `writing_guides`. Then comes what you wrote in the role's `Index`: your `motivation`, and anything under "My notes". What is the same for every role (evidence, master CV, guides) is sent first, so the API can cache it. The advert, the prepared sections and the profile each go in a block they cannot close. So do the openings of your other letters, and the checks a retry quotes. None of them can open a block of its own. So nothing in them can pass for your notes, your writing guides or part of the instructions. The coverage reading gets the wants, the letter, the CV, your evidence and your notes the same way.
- **The letter is content, the page is code.** The AI returns the greeting, paragraphs and sign-off. `draft.py` puts them in a page built from your master CV's header, with your CV's styles or theme (`theme.py`). So every letter looks like your CV, and no draft can break the layout. The date and the company's name above the greeting are written by code too.
- **The CV is chosen from the master.** Its length follows the master too, up to `cv_pages` ([decision 0037](decisions/0037-short-summaries-and-a-page-limit.md)). The AI returns the sections after the header. A page element it was told to leave out (`<script>`, `<style>`) stops the draft.
- **Checked by a separate reading.** After the usual checks, a second request, which had no part in writing the letter, reads it. It goes to `review_model`. With another AI in `draft_provider` it goes to that one, so your documents reach no AI but the one you chose for them. It says whether each of the top three wants is answered. One your evidence lacks may be left out. Failures go back to the writer, and only the document that failed is written again. A want the reading leaves out is asked about once more. If it is still left out, the draft fails without being written again, since the gap is in the check. The same request compares the letter and the CV with your evidence, and lists statements that go against a limit given there. Code then looks for both quotations, so a limit that the AI made up fails nothing. It costs no further call. It does send the evidence and the CV once more with each round of checks. That is about 4,300 tokens with 9 KB of evidence, and more with a longer file. The reading is not asked for work that your evidence never mentions. The claim check looks for that in numbers and tools, and your own reading does the rest.
- **PDFs** are printed by headless Chrome, Chromium or Edge (`render.py`). What the AI wrote is first cleaned by a list of what a CV may hold (`safe_html.py`). Values in `secrets_file` are filled in on the way, as text only and when your own files ask for them, in a private temporary copy. The browser is started with no way to the network. `pdf_properties.py` then writes your name, the title and the address of each link into the PDF, and leaves out the browser's name. `check_docs.py` counts their pages itself, from the PDF's page tree, and reads their text with poppler's `pdftotext`, or the HTML without it. `check_look.py` compares the fonts, images and styles a page asks for with what was printed. `read_back.py` compares the page's words, and their order, with those that `pdftotext` reads.

### Why the letter makes one case

A letter can be well written and still miss the job. Requirements lists name tools, while the advert's opening often says what the job is for: a conversion problem, a migration, a team to lead. So the research ranks what the employer wants from the whole advert. A second reading, separate from the one that wrote the letter, then checks each of the top three. Each must be answered with a specific piece of your work, or the nearest you have. A letter that leaves one out is drafted again, unless the research found nothing in your evidence for it.

Answering the three in turn would give each the same weight. So the letter leads with the one piece of work closest to the main problem of the job, and tells it fully. The rest is shorter, and the reason for applying has a paragraph of its own.

It never says what you lack. The `Preparation` note tells you that, with an honest answer to have ready ([What the letter says about gaps](../application-rules.md#what-the-letter-says-about-gaps)).

It always gives an address that a private value in your master CV opens, such as a password. That is the work a reader most needs to see, and they cannot open it without the value.

### Where the letter's shape comes from

The letter's shape follows advice from careers services in the UK and the US, and from some charities, recruiters and careers sites. Conventions differ between countries: length, formality, what goes in the header. Change `prompts/draft-letter.md` to suit where you apply (see [Customising](../customising.md)). Each point below comes from at least one of these sources:

| Point | Sources |
|---|---|
| Open with what you do now and why you're writing, not with your name | [Newcastle](https://ncl.ac.uk/careers/making-applications/applications/cover-letters/), [Scope](https://www.scope.org.uk/advice-and-support/writing-cover-letters), [Ben](https://ben.org.uk/how-we-help/for-me/articles/cover-letters/) |
| Three to five short paragraphs, one side of A4 | [Ben](https://ben.org.uk/how-we-help/for-me/articles/cover-letters/), [York](https://www.york.ac.uk/students/work-volunteering-careers/apply-interview/cover-letters/) |
| Say why this organisation in particular, and know what they do without repeating their website | [MIT CAPD](https://capd.mit.edu/resources/how-to-write-an-effective-cover-letter/), [Newcastle](https://www.ncl.ac.uk/careers/making-applications/applications/cover-letters/) |
| Match the terms the employer uses in the advert, and back each statement with what you did and what happened | [Prospects](https://www.prospects.ac.uk/careers-advice/cvs-and-cover-letters/cover-letters/), [St Andrews](https://www.st-andrews.ac.uk/careers/how-to-apply/cover-letters/) |
| Each sentence leads to the next, starting from what the reader knows | [University of North Carolina](https://writingcenter.unc.edu/tips-and-tools/flow/), [Gopen and Swan](https://prod.lsa.umich.edu/content/dam/sweetland-assets/sweetland-documents/Graduates/DWG/The-Science-of-Scientific-Writing.pdf) |
| Pick two or three things from the job description and give a specific example of each | [CU Boulder](https://www.colorado.edu/career/resumes-interviews/cover-letters) |
| Start with why you want this job and what you bring to it | [Jodi Glickman, in Harvard Business Review](https://economics.virginia.edu/node/1791) |
| Say what you can do and leave out what you cannot | [Prospects](https://www.prospects.ac.uk/careers-advice/cvs-and-cover-letters/cover-letters/), [Lily Zhang, in The Muse](https://www.themuse.com/advice/dear-job-seekers-stop-apologizing-for-the-experience-you-dont-have) |
| Their values in your own words, linked to your interests, and motivation kept brief | [Purdue OWL](https://owl.purdue.edu/owl/job_search_writing/job_search_letters/cover_letters_1_quick_tips/showing_off_knowledge_of_company.html), [The Muse](https://www.themuse.com/advice/this-is-the-cover-letter-advice-everyone-misunderstands) |
| Show enthusiasm through specifics, not declarations, with qualifications still the main part | [Robert Half](https://www.roberthalf.com/hk/en/insights/landing-job/how-to-show-enthusiasm-in-a-cover-letter), [The Muse](https://www.themuse.com/advice/how-to-show-youre-truly-excited-for-a-job-in-a-cover-letter-without-coming-off-desperate) |
| People who fit a company's values tend to stay longer | [Kristof-Brown, Zimmerman and Johnson, 2005](https://leeds-faculty.colorado.edu/dahe7472/kristof%20zimmerman%202005.pdf) |
| No flattery: be specific enough that the letter would not fit a competitor | [The Careers Group, University of London](https://www.ucl.ac.uk/study/sites/study/files/cover_letters_and_personal_statements.pdf) |
| What you can do for them, with examples, rather than what you want from the job | [Illinois Gies](https://giesgroups.illinois.edu/bcs/cover-letters/), [Illinois Grainger](https://ecs.grainger.illinois.edu/student-resources/resumes-letters/cover-letters), [Dartmouth](https://graduate.dartmouth.edu/node/2926) |
| Right to work in a line on the CV, without nationality, and on the form when it asks | [CV Genius](https://cvgenius.com/blog/career-advice/right-to-work-in-uk), [Manchester](https://www.careers.manchester.ac.uk/applicationsinterviews/faqs/right-to-work/) |

Career advisers mostly agree on gaps too: lead with what you bring. One voice differs. Adam Grant, a psychologist, tells of [an applicant who opened with what she lacked](https://adamgrant.substack.com/p/in-a-job-interview-this-is-how-to) and got the job, which is one story. The limit of 330 words a page is this project's own choice. It is what fits under a name and contact block at the master CV's type size. The order of the middle paragraphs varies from one service to the next ([St Andrews](https://www.st-andrews.ac.uk/careers/how-to-apply/cover-letters/)).

<a id="how-each-check-decides"></a>

## ✅ How each check decides

[What the checks look for](../checks.md) has a row for each check, for the person who drafts. This is the whole of each rule.

`./rolecrawl check "<Company>"` runs these, and so does every draft:

- The CV and cover letter have no more than `cv_pages` and `letter_pages` pages (2 and 1 by default). A shorter one passes. rolecrawl counts them itself, on every system. That works for the PDFs it prints. One you made with another program can be stored in a way it cannot read, or be damaged or over 32 MB. It then asks `pdfinfo`, part of poppler. Without `pdfinfo` the check fails, saying it cannot count the pages, and never guesses.
- The last page is not nearly empty. When its text reaches less than a quarter as far down as on the fullest page, that is a warning, and nothing is drafted again. A footer in the same place on each page is left out, page numbers included. One whose words change from page to page counts as text, so the warning can be missed. This needs the `pdftotext` that comes with poppler. Without it, or with another program of that name, the last page may not be measured, and nothing is said.
- Everything the page asks for was there when it was printed (a warning). It names each font, image and style sheet that was left out, and says why. It is on another site, or outside your master CV's folder, or there is no such file. A font that is not installed is named with the one printed in its place. Three things pass. One is a font of the same widths, such as Liberation Sans for Arial. Another is the next font that your styles name, when the first is one that Windows, macOS or Linux comes with. An example is `Georgia, "Times New Roman", serif`. The last is another font for letters that yours does not have, such as Japanese ones. What no printed text uses is not named, such as an `@font-face` for italics when you have none. See [Its fonts, images and layout](../your-own-css.md#its-fonts-images-and-layout).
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

A warning never fails a draft or starts a new one. The one exception is [a tool's years](decisions/0068-a-new-draft-is-asked-again-for-a-tools-years.md), which the AI is asked to mend before the draft is saved. The card still moves to Ready to apply. "Reread before you send", in the role's `Application` note, lists what to reread, and the Log says how many things there are.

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

The Log in the role's `Application` note says when this happened: "CV: fitted to 2 pages with compact spacing". For two documents, it says that both were set tighter. The tighter styles are in the document's HTML, so it stays that way when you edit it.

A letter with more than 330 words for each page is never set tighter. It is written again, and shorter.

In a theme, a last page with next to nothing on it is taken back in the same way. This needs `pdftotext`.

All this is for a [theme](../your-cv.md#pick-a-theme), and for the styles that rolecrawl's own `Master CV.html` template had up to version 5.14.0. Styles you have changed or written are never touched, and one `style=` on a single element counts. Changing the paper from A4 to `letter` does not count as a change.

### Where the text comes from

The `doc_bans`, the letter's logistics questions and `right_to_work` read each document's text. That text comes from `pdftotext`, part of poppler, when it is installed. Without it, or when it fails, they read the HTML the PDF was printed from. The check then warns once. [What a program reads](#what-a-program-reads) is not checked at all then, and two things differ in the others:

| In the HTML | What it means |
|---|---|
| Text a style hides, such as `display: none` | It is checked too. A failure it causes ends with "(in the HTML)". Remove that text, or install poppler |
| The `[name]` placeholders that `secrets_file` fills in | One with a value is checked as its name, such as `password`, never as the value. One with no value stays `[name]`, and the check reports it |

Install poppler for the PDFs' own text: see [Before you begin](../applications.md#before-you-begin).

### What only a new draft is checked for

- **It answers the advert.** A separate request to the AI, which had no part in writing the letter, asks two things. Is each of the top three things the employer wants answered with a specific piece of your work? It answers Yes, Partly or No, and the nearest thing you've done counts as Partly. Would the reason for applying still be true with another company's name swapped in? A want answered No fails the draft. Partly passes. A want that the research rates a Gap may be left out. "Reread before you send" then says so, whether or not the draft passes: "leaves out something they want most that your evidence lacks". A reason that fits any company fails the draft too, unless the letter had your own from [`motivation`](#a-reason-that-would-fit-another-company). Then it is a warning.
- **The reading is complete.** A want it gives no answer for is asked about once more, on its own. If the second reading also leaves it out, the draft fails with "Coverage check: the check never said whether it answers". It fails too when no reading could be used at all, and the documents are kept. The letter is not written again for that, since the gap is in the check.
- **It keeps to your evidence's limits.** The same reading compares the letter and the CV with `Evidence.md` and with "My notes" in the role's `Index`. It looks for statements that go against [a limit given there](../application-rules.md#the-limits-your-evidence-gives), and quotes both the statement and the limit. The document that makes the statement fails when it cannot be true and both quotations are really there, word for word. Anything less sure is a warning, such as a quotation with a word changed: "may go beyond your evidence, so read it again". A statement that neither document makes, even nearly, is dropped. Each statement is listed once, even when it goes against two limits. What your evidence does not mention is left to the claim check.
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
| Holds your sentence | The draft passes, as your reason is yours to give. "Reread before you send" has a point on it: "the reason for applying is your own, and would fit another company too" |
| Is empty, or could not be read | The letter is written again, up to twice, and then the draft fails. The same goes for a role with only "My notes", as those may hold no reason |

To make your own reason stronger, add a detail about this company to `motivation`, such as something they make that you use. The role's `Company` note may hold one. Then move the card back into **To draft**, or change the sentence in the letter's HTML and save it. You can also leave the letter as it is.

### The claim check

It runs with every draft, and `./rolecrawl check --claims "<Company>"` runs it on its own. It looks for what each document claims in your evidence. That is your `Evidence.md` without its "Known gaps" section, the master CV, and `elevator_pitch`, `personal_values`, `personal_interests` and `right_to_work` in `config.toml`. "Known gaps" ends at the next heading of its level, so evidence below it counts.

- **Numbers:** every number must appear in your evidence. A number that makes a claim is checked however small it is. That means a percentage ("42%", "42 per cent"), a multiplier ("3x"), money ("£50"), a size ("£40k", "2m users") or a change ("by 12 minutes"). A size matches the same number written in full, so "£40k" matches "£40,000". A plain count of one or two digits ("3 years", "2 teams") is allowed, as are years, dates ("by 12 May") and phone numbers. A decimal is checked too, such as "version 4.1". Each document's numbers are read as its language writes them ([decision 0046](decisions/0046-numbers-as-the-language-writes-them.md)). So "1.000" in a German CV matches "1,000" in your evidence, and "1,5" matches "1.5". A plain decimal of two digits with a comma, such as "1,5", is only a warning when your evidence never gives it. The word after it may be a size that the check does not read, as in "1,5 Mio. €". A CV's language is the `lang` in the `<html>` tag of your master CV, such as `<html lang="de">`. A letter's is your `locale`, and so is a CV's when its page has no `lang`. Some true numbers still fail. One kind has a space or an apostrophe in it, such as "1 000" beside "1,000" in your evidence. Another is "1,000" in an English letter when your evidence has only the German "1.000". So does a number with its size in words, such as "150 Tsd." beside "150,000". For all of these, write the number in `Evidence.md` as the draft does. A number joined to a letter before it, such as "v4.1", is not read, in the draft or the evidence. Web and email addresses are left out, and the words beside them are checked. The numbers on a contact line are not checked. A contact line is under 120 characters and has no words in lower case beside its labels. It holds an email address, an international phone number, or an `http` or `www` address. Tools are read on every line. Numbers written as words ("seven sites") are not checked, apart from years beside a skill, below.
- **Numbers from the advert:** a number found only in the advert is the employer's figure, never yours. The advert is the role's `Ad` note, with the company and job title from its `Index`. A letter that says "I cut costs by 40%" because the advert says 40% claims a result you never had, so it fails. On the CV such a number always fails, since every line there is about you. Only a short decimal such as "1,5" is a warning there too, as above. In the cover letter it fails when its sentence says "I", "me" or "my". In any other sentence of the letter it is a warning to reread, such as "your 300 staff". A warning never fails the draft or starts a new one.
- **Tools:** every technology named must be in your evidence. A sentence that says you have not used one ("I haven't used Express") claims nothing, so this check passes it. A letter's greeting is not checked, since a surname can be a tool's name ("Dear Ms Jenkins"). Nor is the employer's full name, so "Grafana Labs" is fine in a letter to them, and "I ran Grafana" is not. Some names are ordinary words too, such as Swift, Go and Express. In a letter, one that opens a sentence is a warning to reread ("Swift replies matter"). It still fails when the advert names the tool, or the sentence says "I", "me", "my", "we", "us" or "our". On the CV it always fails. The names are in `data/tools.toml`, and [you can add your own](../customising.md#reference-lists).
- **Years beside a tool or skill:** "nine years in critical care" is a warning when your evidence seems to give that skill fewer years, as in `- Critical care: two years`. So is a count beside a tool when no single line of your evidence gives that tool as many. The tools are those in `data/tools.toml`, and any name your evidence has too, such as "six years' experience in Xero". A total in your summary is not years in a tool, and nor are the dates of a job where you used it. That includes "engineer with six years' experience in React", when your line for the whole career gives six, or five, as that line may be a year old. The warning then says that only a summary gives the count. If you used React all that time, say so on a line of its own, such as `- React: six years`. Figures and words both count. It never fails a draft, since people write their years in many ways and a true count must pass. The check adds up every line that lists the skill, such as `- React: two years`. It reads dates on the line too, such as "2018 to 2024". It lets one year more through, as your file may be a year old. Your line for the whole career counts too, such as "Years of professional experience: 9, all in teaching". Years the employer asks for are left out. A looser sentence is left to the separate reading, which can fail it, such as "seven years of building sites in React". When a new letter or CV would get this warning, `draft.written` gives the AI its answer and the sentence to change, before anything is saved. The second answer is kept when it is whole and has fewer such sentences ([decision 0068](decisions/0068-a-new-draft-is-asked-again-for-a-tools-years.md)).
- **What you lack:** a few plain ways a letter can say so are a warning that quotes them, such as "I haven't led a crew" or "I have no experience of payroll". It warns even where [a gap belongs in a letter](../application-rules.md#what-the-letter-says-about-gaps), so pass over it there. A limit on a piece of work is not reported, such as "no passenger has used it yet". Nor is a gap put in other words, such as too few years, or in another language than English.
- **The opening of the cover letter:** a first paragraph that says how long one job or stretch lasted, such as "for the last two years I've built sites", fails. It passes when the letter gives a longer count of your years anywhere, such as "six years of experience". It also passes when the count is one your evidence gives as years of experience. A sentence it is unsure of passes, such as one about a course, time away from work or another company. It misses some on purpose: "I've worked at Acme for two years" and "After two years building sites at Acme".
- **Rules** from `claim_rules` in `config.toml`. Rules marked `level = "warn"` are warnings to reread rather than failures.

If the check names something you really have done, add it to `Evidence.md` with its proof rather than loosening the check.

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
