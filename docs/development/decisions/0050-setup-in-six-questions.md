<!-- Diátaxis: explanation -->
# 0050. Setup in six questions, starting from your CV

## 🚦 Status

Accepted, 2026-12-24. It changes one row of [0020](0020-defaults-that-suit-every-software-job.md), "First questions in `init`": your job titles stand in for your strengths until you give them. It also changes [Running setup again](../terminal-output.md#running-setup-again).

## 🧩 Context

`init` asks 36 questions. After the last one, `run` still refuses to start until `Evidence.md` has been written by hand, and drafting needs a master CV in HTML. So nobody can have an advert rated before writing one document, or a letter drafted before writing two. `init` refuses the Word or PDF file that most people have.

Most of the answers change nothing on the first day. We took 57,361 real adverts and the settings of two invented people, one in Berlin and one in Toronto. With all 36 answers the rules kept 123 adverts for the first and 106 for the second. Six answers, with the same job titles, kept every one of those, and four more in Berlin. Some questions cannot be answered well so early. Nobody knows which title words to rule out before seeing a list of titles.

Guidance and similar tools agree on both points:

- **Ask only what is needed.** GOV.UK: "make sure you know why you're asking every question and only ask users for information you really need". It also says: "Whenever possible, do not ask a user to re-enter information they've already provided" ([question pages](https://design-system.service.gov.uk/patterns/question-pages/)).
- **Leave the rest for later.** Nielsen Norman Group: "Initially, show users only a few of the most important options" ([progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/)).
- **Start from the CV.** [Resume Matcher](https://github.com/srbhr/Resume-Matcher) says "Upload the resume you already have". [Reactive Resume](https://github.com/reactive-resume/reactive-resume) and [career-ops](https://github.com/career-ops-hq/career-ops) can start from one too.

## 🎯 Decision

**We will ask six questions, then show one page to check.** They are your CV, your country, how you want to work, the kinds of job, the job titles, and where your matches go. A seventh, which AI to use, is asked unless Claude Code is the only one ready. Any other is tried at once, as [0049](0049-any-ai-can-do-the-work.md) says, so the page shows one that works. When none is ready, `init` says how to get one and goes on. Typing `back` returns to the question before. Any line on the page can be changed by its number. The settings are written once the page is accepted. Until then the answers are kept, as they are today, so a setup that was stopped goes on where it was.

**A default needs a reason, and says what it is.** The country comes from the time zone, the titles from the CV and the folder from Obsidian's own list of vaults. When there is no reason, the question has no default, and Enter gets the reply that this one needs an answer. A question that can be skipped still says `(optional)`. Nothing is looked up over the network.

**`Evidence.md` starts as your CV, word for word.** `init` reads a Word, OpenDocument, HTML or text file on your computer. It reads a PDF too when `pdftotext` is there, and otherwise says how to install it or asks for the Word file. It copies the text, and leaves out what looks like your email address, phone number and street. It never writes over an `Evidence.md` that you have filled in. `init --from <file>` does the same on its own, later. When there is one already, it writes a second file beside it.

**The AI never writes or changes `Evidence.md`.** Every later check trusts that file, so an invented fact in it could never be caught.

**The AI may sort your CV into a master CV, by line numbers alone.** `init --only letters` offers it, so you are there to read the result. It reads your CV's file again, and sends its lines to the AI with a number each, without what looks like contact details. The AI answers with numbers. Code builds the page from the original lines, contact details included. Each draft sends the whole master CV to the AI, as it does today, and `init` says so.

**The other questions come when they matter.** `init --only jobs` is offered once you have seen a list, `init --only skills` once you have seen ratings, and `init --only letters` before a draft. Each says why it asks, starts from what rolecrawl knows by then, and can be skipped.

**`init` ends with a first look.** It offers to look for jobs at once and rate ten adverts. After that it offers the daily schedule.

**The sign-in of each AI in use is checked before anything is downloaded,** without a call to it. `run`, `add` and `draft` stop when it is signed out. `init` only says so, and `run --no-review` needs no AI.

We rejected:

- **Setup by talking to the AI.** It spends calls before the first result, and needs the AI to work first.
- **A form in the browser.** It would suit someone who avoids terminals, but it is a large piece of work and useless over SSH.
- **Letting the AI turn the CV into evidence, then checking it.** In a trial with five planted inventions, the checks missed two.
- **Looking through your folders for a CV.** A tool should not search someone's files unasked.

This was checked against the [settings](../checklists/settings.md), [terminal output](../checklists/terminal-output.md), [personal data](../checklists/personal-data.md), [prompts](../checklists/prompts.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Someone with a CV can see their first list of jobs a few minutes after installing.
- Nobody who is set up has to do anything, so it is not a breaking change. A second `init` shows the page to check, with their answers, in place of every setting by name. `init --defaults` and `--no-input` write what they write today. Its exit codes stay as they are, and the new checks add none.
- The first ratings rest on a plain CV and job titles. Whether they are as good as with a written `Evidence.md` is not known. So the golden cases are run both ways before this is released, and `init --only skills` is offered straight after the first ratings.
- A PDF in two columns can come out in an odd order, so the Word file is recommended.
- The sorting step is a new prompt and schema, and goes through the golden run on its own.
- [Terminal output and prompts](../terminal-output.md#questions) gains the rules for `back`, for a question that needs an answer and for the page to check. Each question in `init.py` says which part it belongs to, so [the settings checklist](../checklists/settings.md) and `AGENTS.md` change with it.
- The [threat model](../threat-model.md) gains the CV's file as something rolecrawl reads.
- `strengths` stops being a required setting: when it is empty, the job titles are used.
