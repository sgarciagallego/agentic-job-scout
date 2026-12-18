# Drafting and checking an application

For setup and daily use, see the [README](../README.md).

## Drafting

Drafting is started by hand, so each application gets read properly. The advert is already saved in the role's `Ad` note in the vault. In Claude Code, from this project's folder:

1. Run `./scout research "<Company>"`. It adds an "In depth" section to the role's `Research` note.
2. Read it, and say which of the "possible reasons to want this job" are true for you. Only those go in the letter.
3. Ask Claude: "Draft the CV and cover letter for <Company, Role>". It saves `<applicant_name> - <Company>.html` and `<applicant_name> - Cover letter (<Company>).html` in the role's folder in `documents_dir` (named exactly like the role's folder in the vault). It works from your `Evidence.md`, your master CV (`master_cv`), the research's must-have table and the company's own words.
4. Turn them into PDFs next to the HTML, by printing to PDF from your browser, or with your own script.
5. `./scout check "<Company>"` must say OK. It also refreshes the role's `Application Documents` note, so the new files are linked from the vault.
6. Set the role's status to **Ready to apply**.

Form answers can go in `Form answers.md` in the same documents folder; it's linked from `Application Documents` too. Without `documents_dir`, the pipeline still finds and tracks roles, and the steps from 3 on are yours to do however you like.

## Rules for every application

Write your own rules down before the first draft, and give them to Claude with each request. Typical ones:

- Tools you've only tried, which must never be listed as experience.
- How to word a skill you used on one project but not another.
- Your weakest area, and the exact evidence you'll cite for it.
- Spelling, punctuation and sign-off preferences.

Put the ones a pattern can catch in `claim_rules` and `doc_bans` in `config.json`, so the checks enforce them.

## What `check_docs.py` checks

- The CV and cover letter have `cv_pages` and `letter_pages` pages (2 and 1 by default).
- None of the `doc_bans` in `config.json`. Use them for anything your own documents must never contain, such as a template placeholder left unfilled (`\[password\]`) or a punctuation mark you avoid.
- The HTML hasn't changed since the PDF was rendered.
- The cover letter passes the technical-storyteller prose check. Long sentences show as a warning (`~`), not a failure.

Then the claim check, which `./scout claims "<Company>"` also runs on its own:

- **Numbers:** every number must appear in `Evidence.md`, the master CV or the role's `Ad` note.
- **Tools:** every technology named must be in `Evidence.md` or the master CV, outside "Known gaps". Sentences that admit a gap ("I haven't used Express") are fine.
- **Rules** from `claim_rules` in `config.json`. Rules marked `"level": "warn"` are warnings to reread rather than failures.

If the check names something you really have done, add it to `Evidence.md` with its proof rather than loosening the check.

If your PDFs carry anything private, such as a password to your portfolio or your home address, don't upload or share them anywhere except the application itself.
