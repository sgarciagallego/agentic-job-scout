# Drafting and checking an application

For setup and daily use, see the [README](../README.md).

## Drafting

Drafting is started by hand, so each application gets read properly. The advert is already saved in the role's `Ad` note in the vault. In Claude Code, from this project's folder:

1. Run `./scout research "<Company>"`. It adds an "In depth" section to the role's `Research` note.
2. Read it, and say which of the "possible reasons to want this job" are true for you, and which of the two openings you'd use, if either. Only those go in the letter. Better still, write the opening yourself in a line or two, and let Claude build the letter around it.
3. Ask Claude: "Draft the CV and cover letter for <Company, Role>", following [What goes in the letter](#what-goes-in-the-letter). It saves `<applicant_name> - <Company>.html` and `<applicant_name> - Cover letter (<Company>).html` in the role's folder in `documents_dir` (named exactly like the role's folder in the vault). It works from your `Evidence.md`, your master CV (`master_cv`), the research's must-have table and the company's own words.
4. Turn them into PDFs next to the HTML, by printing to PDF from your browser, or with your own script.
5. `./scout check "<Company>"` must say OK. It also refreshes the role's `Application Documents` note, so the new files are linked from the vault.
6. Set the role's status to **Ready to apply**.

Form answers can go in `Form answers.md` in the same documents folder; it's linked from `Application Documents` too. Without `documents_dir`, the pipeline still finds and tracks roles, and the steps from 3 on are yours to do however you like.

## What goes in the letter

One page, in this order:

1. **Greeting.** The hiring manager by name when the advert names one (the research's "Who to address"); otherwise the team. Match the company's tone, from the research's "Tone": "Hi Priya" and a friendly sign-off for an informal company, "Dear Priya" and "Kind regards" for a formal or regulated one.
2. **Why them.** A short first paragraph on why you're writing to this company in particular: what it does, makes or stands for, from the research's "How the letter could open", and why that matters to you. Use only the reasons you confirmed. Where one matches your `personal_values` or `personal_interests`, say so in your own terms. If no reason is true for you, open with the role instead.
3. **Why you.** One or two stories that match the advert's must-haves, each with a result from your evidence.
4. **Gaps,** only where the research's "Gaps for the letter" says so: a must-have you don't have, in a sentence or two, with the nearest thing you've done and how you're closing it. Leave out the nice-to-haves you lack. Where you have the same kind of experience (another CMS where the advert says "ideally WordPress"), say what you've done, as a strength, rather than what you haven't. No apologies, and no "there are two things I don't have".
5. **Close:** links, availability, your `right_to_work` if you set one, and a thank-you.

Never ask about location, remote work, visas or the office in a letter: those are questions for the interview, and the research lists them under "Questions to ask them". `./scout check` fails a letter that asks.

Career advisers mostly agree on the gaps: lead with what you bring, don't apologise, and name a missing requirement only when it's one the reader will check for, and then with what makes up for it.

### Sounding like you

Employers now see many letters written by AI, and a letter that's only well tailored carries less weight than it did. What still stands out is what only you could have written. So:

- Write `elevator_pitch`, `personal_values` and `personal_interests` in `config.toml` yourself (`./scout init` asks for them). The research uses them to find what you share with a company, and the pitch is the sample of your voice a letter should match: its sentence length, its words, its warmth.
- Mention an interest only where it connects to the company or the work. One true line is plenty.
- Read the draft aloud and change anything you wouldn't say.

## What goes on the CV

- Full web addresses for every link (`github.com/you`, `linkedin.com/in/you`), never just "GitHub": applicant tracking systems and printed copies keep the text but lose the link.
- If your portfolio has a password, give it on the CV as well as the letter, so a CV that's forwarded on its own still opens it.
- Your `right_to_work`, if you set one, near the top.

## Rules for every application

Write your own rules down before the first draft, and give them to Claude with each request. Typical ones:

- Tools you've only tried, which must never be listed as experience.
- How to word a skill you used on one project but not another.
- Your weakest area, and the exact evidence you'll cite for it.
- Spelling, punctuation and sign-off preferences.

Put the ones a pattern can catch in `claim_rules` and `doc_bans` in `config.toml`, so the checks enforce them.

## What `check_docs.py` checks

- The CV and cover letter have `cv_pages` and `letter_pages` pages (2 and 1 by default).
- None of the `doc_bans` in `config.toml`. Use them for anything your own documents must never contain, such as a template placeholder left unfilled (`\[password\]`) or a punctuation mark you avoid.
- The HTML hasn't changed since the PDF was rendered.
- The cover letter asks nothing about location, remote work, visas or the office.
- The CV states your `right_to_work`, if you set one (a warning).
- The cover letter passes the technical-storyteller prose check. Long sentences show as a warning (`~`), not a failure.

Then the claim check, which `./scout claims "<Company>"` also runs on its own:

- **Numbers:** every number must appear in `Evidence.md`, the master CV or the role's `Ad` note.
- **Tools:** every technology named must be in `Evidence.md` or the master CV, outside "Known gaps". Sentences that admit a gap ("I haven't used Express") are fine.
- **Rules** from `claim_rules` in `config.toml`. Rules marked `level = "warn"` are warnings to reread rather than failures.

If the check names something you really have done, add it to `Evidence.md` with its proof rather than loosening the check.

If your PDFs carry anything private, such as a password to your portfolio or your home address, don't upload or share them anywhere except the application itself.
