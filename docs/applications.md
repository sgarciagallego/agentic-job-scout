# Drafting and checking an application

For setup and daily use, see the [README](../README.md).

## Drafting

Drafting is started by hand, so each application gets read properly. In Claude Code, from your `career_dir`:

1. Ask: "Research and draft the CV and cover letter for <Company, Role>". Claude saves the advert as `Job advert.md` in `Applications/<Company>, <Role>/` (named exactly like the role's tracker note) and runs `./research.py "<Company>"`.
2. Read `Company research.md`, and say which of the "possible reasons to want this job" are true for you. Only those go in the letter.
3. Claude writes `<applicant_name> - <Company>.html` and `<applicant_name> - Cover letter (<Company>).html` with the technical-storyteller-write skill. It works from `Profile/Evidence.md`, the research's must-have table and the company's own words, starting from the closest earlier CV in `Applications/`.
4. Render them to PDF with your own script (for example `Profile/render.sh`, which isn't part of this repo).
5. `./check_docs.py "<Company>"` must say OK.
6. Claude adds the document links to the role note and sets the status to **Ready to apply**.

Form answers go in `Form answers.md` in the same folder. Soft skills you haven't confirmed yet are in `Profile/Soft skills to confirm.md`; once you tick them, Claude moves them into Evidence.

## Rules for every application

Write your own rules down before the first draft, and give them to Claude with each request. Typical ones:

- Tools you've only tried, which must never be listed as experience.
- How to word a skill you used on one project but not another.
- Your weakest area, and the exact evidence you'll cite for it.
- Spelling, punctuation and sign-off preferences.

Put the ones a pattern can catch in `claim_rules` and `doc_bans` in `config.json`, so the checks enforce them.

## What `check_docs.py` checks

- The CV is 2 pages and the cover letter 1 page.
- None of the `doc_bans` in `config.json`.
- No unrendered `[password]`, and no em dashes.
- The HTML hasn't changed since the PDF was rendered.
- The cover letter passes the technical-storyteller prose check. Long sentences show as a warning (`~`), not a failure.

Then the claim check, which `./verify_claims.py "<Company>"` also runs on its own:

- **Numbers:** every number must appear in `Profile/Evidence.md`, the master CV or the saved advert.
- **Tools:** every technology named must be in `Evidence.md` or the master CV, outside "Known gaps". Sentences that admit a gap ("I haven't used Express") are fine.
- **Rules** from `claim_rules` in `config.json`. Rules marked `"level": "warn"` are warnings to reread rather than failures.

If the check names something you really have done, add it to `Evidence.md` with its proof rather than loosening the check.

If your PDFs carry anything private, such as a portfolio password, don't upload or share them anywhere except the application itself.
