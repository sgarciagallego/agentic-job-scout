<!-- Diátaxis: reference -->
# How a CV and a letter are drafted

For contributors: how a CV and a letter are written and checked, and where the shape of the letter comes from. [How it works](../how-it-works.md) is the short version, for users.

<a id="drafting"></a>

## 📝 Drafting

[Drafting and checking an application](../applications.md) is for the person who drafts, and [The rules for CVs and cover letters](../application-rules.md) say what goes in a letter.

### The steps

Move a role's card to **To draft** on the board, or run `./rolecrawl draft "<Company>"`. With the watcher running (`./rolecrawl schedule` starts it), the card is picked up within a few seconds:

| Step | What happens | Card |
|---|---|---|
| 1 | Your master CV is printed once, to find [what does not load](../your-cv.md#its-fonts-images-and-layout). The role is researched in depth, if that's not done yet. Its `Application` note gets "What they want most": the four to six things the employer most wants, ranked, with your best evidence for each | Drafting |
| 2 | The cover letter is drafted from the whole advert, that list, the company's profile, your `Evidence.md`, your own words and your `writing_guides` | Drafting |
| 3 | Your master CV (`master_cv`) is tailored to the role | Drafting |
| 4 | Both are saved as HTML in the role's folder and printed to PDF. One that runs a few lines over its pages [may be set tighter](../application-rules.md#when-a-document-runs-over) | Drafting |
| 5 | They're checked (see [What the checks test](../application-rules.md#what-the-checks-test)). Each document is drafted up to three times, with the failed checks listed each time | Drafting |
| 6 | Passed | Ready to apply |
| 6 | Still failing, or something stopped it | Draft failed |

One role usually takes 5 to 15 minutes, most of it the AI's reading and writing. The first time, with the deep research still to do, it can take longer. Several cards moved together are drafted at the same time, up to `draft_workers`. The others wait at To draft until one of those is done.

### How it is built

- **One role at a time, from the whole advert.** Each draft is its own request. It's given the company, the job title, the full `Ad` note, the `Application` note's prepared sections and the company's profile. It also gets `Evidence.md`, the master CV, your own words and your `writing_guides`. Then comes what you wrote in the role's `Index`: your `motivation`, and anything under "My notes". What is the same for every role (evidence, master CV, guides) is sent first, so the API can cache it. The advert, the prepared sections and the profile each go in a block they cannot close. So do the openings of your other letters, and the checks a retry quotes. None of them can open a block of its own. So nothing in them can pass for your notes, your writing guides or part of the instructions. The coverage reading gets the wants, the letter, the CV, your evidence and your notes the same way.
- **The letter is content, the page is code.** The AI returns the greeting, paragraphs and sign-off. `draft.py` puts them in a page built from your master CV's header, with your CV's styles or theme (`theme.py`). So every letter looks like your CV, and no draft can break the layout. The date and the company's name above the greeting are written by code too.
- **The CV is chosen from the master.** Its length follows the master too, up to `cv_pages` ([decision 0037](decisions/0037-short-summaries-and-a-page-limit.md)). The AI returns the sections after the header. A page element it was told to leave out (`<script>`, `<style>`) stops the draft.
- **Checked by a separate reading.** After the usual checks, a second request, which had no part in writing the letter, reads it. It goes to `review_model`. With another AI in `draft_provider` it goes to that one, so your documents reach no AI but the one you chose for them. It says whether each of the top three wants is answered. One your evidence lacks may be left out. Failures go back to the writer, and only the document that failed is written again. A want the reading leaves out is asked about once more. If it is still left out, the draft fails without being written again, since the gap is in the check. The same request compares the letter and the CV with your evidence, and lists statements that go against a limit given there. Code then looks for both quotations, so a limit that the AI made up fails nothing. It costs no further call. It does send the evidence and the CV once more with each round of checks. That is about 4,300 tokens with 9 KB of evidence, and more with a longer file. The reading is not asked for work that your evidence never mentions. The claim check looks for that in numbers and tools, and your own reading does the rest.
- **PDFs** are printed by headless Chrome, Chromium or Edge (`render.py`). What the AI wrote is first cleaned by a list of what a CV may hold (`safe_html.py`). Values in `secrets_file` are filled in on the way, as text only and when your own files ask for them, in a private temporary copy. The browser is started with no way to the network. `pdf_properties.py` then writes your name, the title and the address of each link into the PDF, and leaves out the browser's name. `check_docs.py` counts their pages itself, from the PDF's page tree, and reads their text with poppler's `pdftotext`, or the HTML without it. `check_look.py` compares the fonts, images and styles a page asks for with what was printed. `read_back.py` compares the page's words, and their order, with those that `pdftotext` reads.

### Why the letter makes one case

A letter can be well written and still miss the job. Requirements lists name tools, while the advert's opening often says what the job is for: a conversion problem, a migration, a team to lead. So the research ranks what the employer wants from the whole advert. A second reading, separate from the one that wrote the letter, then checks each of the top three. Each must be answered with a specific piece of your work, or the nearest you have. A letter that leaves one out is drafted again, unless the research found nothing in your evidence for it.

Answering the three in turn would give each the same weight. So the letter leads with the one piece of work closest to the main problem of the job, and tells it fully. The rest is shorter, and the reason for applying has a paragraph of its own.

It never says what you lack. The `Application` note tells you that, with an honest answer to have ready ([What the letter says about gaps](../application-rules.md#what-the-letter-says-about-gaps)).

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
