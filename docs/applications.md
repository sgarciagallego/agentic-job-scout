<!-- Diátaxis: how-to -->
# Drafting and checking an application

For setup and daily use, see the [README](../README.md).

## Drafting

Move a role's card to **Generate** on the board, or run `./rolecrawl draft "<Company>"`. With `./rolecrawl watch` running, the card is picked up within a few seconds:

| Step | What happens | Card |
|---|---|---|
| 1 | The role is researched in depth, if it hasn't been. Its `Application` note gets "What they want most": the four to six things the employer most wants, ranked, with your best evidence for each | Drafting |
| 2 | The cover letter is drafted from the whole advert, that list, the company's profile, your `Evidence.md`, your own words and your `writing_guides` | Drafting |
| 3 | Your master CV (`master_cv`) is tailored to the role | Drafting |
| 4 | Both are saved as HTML in the role's folder and printed to PDF | Drafting |
| 5 | They're checked (see [What the checks test](#what-the-checks-test)). Each document is drafted up to three times, with the failed checks listed each time | Drafting |
| 6 | Passed | Ready to apply |
| 6 | Still failing, or something stopped it | Draft failed |

One role takes a few minutes. Several cards moved together are drafted at the same time, up to `draft_workers`.

Then, with the card in **Ready to apply**:

1. Open the role's `Application` note. Its Documents section links the PDFs, and its Log says what was checked and what to reread.
2. Read "Used in the letter" at the top of "Reasons to want this job". The reasons are inferred from your settings and the research, so drop any that isn't true for you and edit the letter's HTML.
3. Read both documents and change anything you wouldn't say.

### Changing a draft

| You want | Do this | What happens |
|---|---|---|
| To edit the wording yourself | Edit the HTML and save | The watcher sees the HTML is newer than its PDF, prints it again, runs the checks and writes the result at the end of the `Application` note's Log. Nothing is redrafted: a check that fails is yours to fix. A role in Draft failed whose drafts now pass moves to Ready to apply |
| A different draft | Write what you want under "My notes" in the role's `Index` (points to make, things to leave out, your own reason for wanting the job), then move the card back to Generate | The new draft is written from scratch with your notes in front of it. A reason you give there is used before any reason inferred from research |

Without the watcher, run `./rolecrawl check "<Company>"` after an edit to check it; print the PDF yourself first.

If Claude can't be reached (it isn't signed in, your plan's usage limit is reached, or the month's budget is spent), the card goes back to **Generate** and waits. You get one alert saying why, and it's drafted once that's fixed.

A card in **Draft failed** has the reason at the end of its `Application` note's Log. The drafts are kept, so you can fix them by hand and run `./rolecrawl check`, or move the card back to Generate to start again.

Every draft starts from scratch. An earlier draft for the role is moved to `.earlier-drafts/` in the same folder and never read, so a redraft shows what the research and your settings produce on their own.

Form answers can go in `Form answers.md` in the role's folder; it's listed under Documents too.

### What you need

| What | Setting | Why |
|---|---|---|
| A master CV as HTML | `master_cv` | The tailored CV is chosen and ordered from it, and the letter borrows its header and styles. Its `<h2>` headings mark where the header ends |
| Chromium or Chrome | none | Prints the HTML to PDF. `./rolecrawl init` says if it's missing |
| Your writing guides | `writing_guides` | A voice profile and samples of your own writing. Without them a letter is correct and sounds like nobody |
| A file of private values | `secrets_file` | Optional. Keeps a value out of the HTML: write one lower-case word in square brackets, such as `[password]`, and the PDF gets the value from the file's `password = "..."` line. A draft with a placeholder that has no value fails its checks, so it's never sent as written |

## What goes in the letter

One page, three to five short paragraphs, in this order:

1. **Greeting.** The hiring manager by name when the advert names one (the research's "Who to address and tone"); otherwise the team. Match the company's tone: "Hi Priya" and a friendly sign-off for an informal company, "Dear Priya" and "Kind regards" for a formal or regulated one.
2. **Who you are and why them.** A sentence or two on what you do now and the role you're applying for. Leave your name out ("My name is", "I'm Sam"): it's already on the letter. Then the reason: one concrete fact about the company's product or the problem this team is working on, said in your own words and joined to your own work or interest, so it reads as why it matters to you. Never a quotation from their site, never their own description of themselves, never praise. A value on its own ("I value open communication") fits any company, so it only appears beside the fact that shows it. If no reason holds up, the letter says less.
3. **What you'd bring.** The top three things under "What they want most", each answered with what you did, where, and what it changed, in the advert's own terms for skills and duties. Told at the level of the role and its outcome, not as a list of implementation details.
4. **Gaps,** only where the research's "Gaps for the letter" says so. One of the top three that you lack is always answered: the nearest thing you've done and how you're closing it, in a sentence, with no apology. A nice-to-have you lack is left out. Where you have the same kind of experience (another CMS where the advert says "ideally WordPress"), say what you've done, as a strength.
5. **Close:** where to see your work, availability and a thank-you. Your right to work goes on the CV, not here.

Never ask about location, remote work, visas or the office in a letter: those are questions for the interview, and the research lists them under "Questions to ask them". The check fails a letter that asks.

### Why the letter answers the top three

A letter can be well written and still miss the job. Requirements lists name tools, while the advert's opening often says what the job is for: a conversion problem, a migration, a team to lead. So the research ranks what the employer wants from the whole advert, and a second reading, separate from the one that wrote the letter, checks that each of the top three is answered with a specific piece of your work. A letter that leaves one out is drafted again.

### Where this comes from

This is the shape UK careers services mostly agree on, and the defaults follow it. Conventions differ elsewhere (length, formality, what goes in the header): change `prompts/draft-letter.md` to suit where you apply ([customising](customising.md)). Each point below comes from at least one of them:

| Point | Sources |
|---|---|
| Open with what you do now and why you're writing, not with your name | [Newcastle](https://ncl.ac.uk/careers/making-applications/applications/cover-letters/), [Scope](https://www.scope.org.uk/advice-and-support/writing-cover-letters), [Ben](https://ben.org.uk/how-we-help/for-me/articles/cover-letters/) |
| Three to five short paragraphs, one side of A4 | [Ben](https://ben.org.uk/how-we-help/for-me/articles/cover-letters/), [York](https://www.york.ac.uk/students/work-volunteering-careers/apply/coverletters/) |
| Say why this organisation in particular, and know what they do without repeating their website | [MIT CAPD](https://capd.mit.edu/resources/how-to-write-an-effective-cover-letter/), [Newcastle](https://www.ncl.ac.uk/careers/making-applications/applications/cover-letters/) |
| Match the terms the employer uses in the advert, and back each statement with what you did and what happened | [National Careers Service](https://nationalcareers.service.gov.uk/careers-advice/covering-letter) |
| Pick two or three things from the job description and give a specific example of each | [CU Boulder](https://www.colorado.edu/career/resumes-interviews/cover-letters) |
| Their values in your own words, linked to your interests, and motivation in a sentence or two | [Purdue OWL](https://owl.purdue.edu/owl/job_search_writing/job_search_letters/cover_letters_1_quick_tips/showing_off_knowledge_of_company.html), [The Muse](https://www.themuse.com/advice/this-is-the-cover-letter-advice-everyone-misunderstands) |
| Show enthusiasm through specifics, not declarations, with qualifications still the main part | [Robert Half](https://www.roberthalf.com/hk/en/insights/landing-job/how-to-show-enthusiasm-in-a-cover-letter), [The Muse](https://www.themuse.com/advice/how-to-show-youre-truly-excited-for-a-job-in-a-cover-letter-without-coming-off-desperate) |
| People who fit a company's values tend to stay longer | [Kristof-Brown, Zimmerman and Johnson, 2005](https://leeds-faculty.colorado.edu/dahe7472/kristof%20zimmerman%202005.pdf) |
| Don't go overboard with compliments | [Prospects](https://www.prospects.ac.uk/careers-advice/cvs-and-cover-letters/5-things-to-avoid-when-writing-a-cover-letter) |
| What you can do for them, with examples, rather than what you want from the job | [Illinois Gies](https://giesgroups.illinois.edu/bcs/cover-letters/), [Illinois Grainger](https://ecs.grainger.illinois.edu/student-resources/resumes-letters/cover-letters), [Dartmouth](https://graduate.dartmouth.edu/node/2926) |
| Right to work in a line on the CV, without nationality, and on the form when it asks | [CV Genius](https://cvgenius.com/blog/career-advice/right-to-work-in-uk), [Manchester](https://www.careers.manchester.ac.uk/applicationsinterviews/faqs/right-to-work/) |

Career advisers also mostly agree on the gaps: lead with what you bring, don't apologise, and name a missing requirement only when it's one the reader will check for, and then with what makes up for it. The order of the middle paragraphs varies from one service to the next ([St Andrews](https://www.st-andrews.ac.uk/careers/how-to-apply/cover-letters/)).

### Sounding like you

Employers now see many letters written by AI, and a letter that's only well tailored carries less weight than it did. What still stands out is what only you could have written. So:

- Write `elevator_pitch`, `personal_values` and `personal_interests` in `config.toml` yourself (`./rolecrawl init` asks for them). The research uses them to find what you share with a company.
- Point `writing_guides` at a voice profile and samples of your own writing. They are given to Claude with every draft, and nothing else does as much for how a letter sounds.
- Give `Evidence.md` a line on what each project changed, even in words ("editors now publish without a developer"). A letter can only give a result your evidence has, and without one it falls back on describing how the work was done.
- Mention an interest only where it connects to the company or the work. One true line is plenty.
- Read the draft aloud and change anything you wouldn't say.

## What goes on the CV

- Full web addresses for every link (`github.com/you`, `linkedin.com/in/you`), never just "GitHub": applicant tracking systems and printed copies keep the text but lose the link.
- If your portfolio has a password, give it on the CV as well as the letter, so a CV that's forwarded on its own still opens it.
- Your `right_to_work`, if you set one, in one line with your contact details. Leave your nationality out: the line only needs to say you can work there. If the application form asks, answer it there too.

## Rules for every application

Write your own rules down before the first draft, in a file listed in `writing_guides`. Typical ones:

- Tools you've only tried, which must never be listed as experience.
- How to word a skill you used on one project but not another.
- Your weakest area, and the exact evidence you'll cite for it.
- Spelling, punctuation and sign-off preferences.

Put the ones a pattern can catch in `claim_rules` and `doc_bans` in `config.toml`, so the checks enforce them.

## What the checks test

`./rolecrawl check "<Company>"` runs these, and so does every draft:

- The CV and cover letter have `cv_pages` and `letter_pages` pages (2 and 1 by default).
- None of the `doc_bans` in `config.toml`. Use them for anything your own documents must never contain, such as a placeholder left unfilled or a punctuation mark you avoid.
- The HTML hasn't changed since the PDF was rendered.
- The cover letter asks nothing about location, remote work, visas or the office.
- The CV states your `right_to_work`, if you set one (a warning).
- The cover letter passes the technical-storyteller prose check, when the script is there (`prose_check`). Long sentences show as a warning (`~`), not a failure.

A draft is also checked for two things only a new letter needs:

- **It answers the advert.** A separate reading, by Claude with no part in writing it, says whether each of the top three things the employer wants is answered with a specific piece of your work, and whether the reason for applying would still be true with another company's name swapped in. Either fails the draft. So does a want the reading gives no answer for: the log says "the check didn't say whether it answers" it.
- **It doesn't open like another of your letters.** A sentence in the first paragraph that another role's letter already uses fails the draft.

Then the claim check, which `./rolecrawl claims "<Company>"` also runs on its own:

- **Numbers:** every number must appear in `Evidence.md`, the master CV or the role's `Ad` note.
- **Tools:** every technology named must be in `Evidence.md` or the master CV, outside "Known gaps". Sentences that admit a gap ("I haven't used Express") are fine.
- **Rules** from `claim_rules` in `config.toml`. Rules marked `level = "warn"` are warnings to reread rather than failures.

If the check names something you really have done, add it to `Evidence.md` with its proof rather than loosening the check.

If your PDFs carry anything private, such as a password to your portfolio or your home address, don't upload or share them anywhere except the application itself.
