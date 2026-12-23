<!-- Diátaxis: explanation -->
# 0037. Short CV summaries, and a limit on pages

## 🚦 Status

Accepted, 2026-12-23. It changes part of [0021](0021-working-hours-and-language-in-the-prompts.md), which asked for exactly `cv_pages` pages.

## 🧩 Context

In a test with invented people, a tailored CV's summary ran to about 106 words. Every CV filled two pages, even for a college leaver whose master CV has one. The prompt asked for exactly `cv_pages` pages, so a short career was told at more length to fill them.

The National Careers Service asks for "a few short lines that sum up who you are and what you hope to do", and for "2 pages or fewer" ([CV sections](https://nationalcareers.service.gov.uk/careers-advice/cv-sections)). Prospects says CVs should be "no longer than two A4 pages" ([How to write a CV](https://www.prospects.ac.uk/careers-advice/cvs-and-cover-letters/how-to-write-a-cv)). Both give a limit, not a length to reach. No source was found on a last page that is nearly empty.

## 🎯 Decision

**The summary has two to four lines:** who the person is, what fits this job best, and one piece of proof. It gets shorter by leaving facts out. It never joins two, or adds a word that says more about the work than the master CV or the evidence does.

**`cv_pages` and `letter_pages` are the most pages allowed.** More fails, and fewer passes. The CV's length follows the master CV. The settings keep their names and defaults.

**A last page under a quarter full is a warning.** `pdftotext` gives the place of each word, so code measures how far down the text goes, against the fullest page. A footer in the same place on each page is left out. On 38 printed CVs of two pages, 17 last pages measured 5% to 23%, with ten lines at most. The rest measured 33% or more. Shortening is the person's choice, so nothing is drafted again.

**The test.** The measures and what would pass were written down first. Five invented people (a nurse, an electrician, an accountant, a college leaver, a developer) each had two CVs from each version. The developer was kept back until the wording was final. Sonnet 5.6 on Claude Code wrote them. The new ones came from the whole drafting step, with its checks, browser and separate reading. Eight of the old ones, and those people's first letters, were kept from earlier rounds. Opus scored each pair blind, in shuffled order.

| Measure, in ten CVs | Old | New |
|---|---|---|
| Statements denied, unsupported, misleading | 0, 1, 0 | 0, 0, 0 |
| Blind score (of 100) | 85.1 | 93.1 |
| CVs preferred | 1 | 9 |
| Summary, by the sheet (0 to 2) | 1.3 | 2.0 |
| Main requirements shown (0 to 2) | 2.0 | 1.9 |
| Words in the summary | 90 to 122 | 45 to 56 |
| CVs of one page, of two | 0, 10 | 6, 4 |

No new CV was sent back by a check. The nurse's last page was 23% full both times, and warned.

**One slip led to the rule on words.** An earlier wording, without it, scored 93.7 to 87.6 on eight pairs. But one summary said "volunteer rota" for the college leaver, where the evidence says "rota". No two facts were joined. The summary reached for a word, which her evidence uses only of other work. The nine other short summaries for her did not. With the rule it did not come back in two CVs.

The rule in that test banned any word the evidence did not use. That went against the rules beside it, which allow the master CV's facts, the advert's terms and another language. So it was reworded, and tested again on eight CVs through the same step. Four were for the college leaver, and one each for the nurse and the accountant. Two were for a warehouse team leader with a German master CV and English evidence. A reading by Opus and one by hand found no statement that was denied, unsupported or misleading. Summaries had 41 to 55 words, and the German CVs stayed in German. Six CVs in all for the college leaver are still too few to prove the slip gone.

**We tried other ways to ask for the length:**

- **Only "at most two pages".** CVs were cut too far, or left two to six lines on page two.
- **A number of words.** Claude cannot count them as it writes, and all eight CVs ended with a nearly empty page. The master CV's own length worked.

**We tried changes to the letter, and took none.** Each was tested on eight letters.

- **"Add to the CV".** The CV was written first, and the letter was given its text. Each example had to give "one thing a CV has no room for: why the work was needed, a choice {{name}} made and the reason for it, or what it was like for the people who used it", from the evidence only. Letters shared fewer runs of five words with the CV, 21.8% against 36.2%. But they scored 85.8 against 86.8, and each was preferred four times. They gave fewer results, 1.38 against 1.88 of 2. Each letter's request grew by about 2,160 tokens. Asking for the result in both places left the old letters preferred 7 to 1.
- **Shorter sentences, and no gap the employer did not ask about.** Sentences went from 21 words to 16, and three letters that named such a gap became none. The old letters were still preferred 7 to 1, and scored 89.0 against 85.6. A gentler wording tied 4 to 4, and called a manager "she" where nothing says so.

We rejected:

- **A failure for a nearly empty last page.** Claude cannot see the page, so a new draft may do no better.
- **A new setting for the least pages.** Nobody has asked for one.

This was checked against the [prompts](../checklists/prompts.md), [settings](../checklists/settings.md), [CVs and cover letters](../checklists/applications.md), [code](../checklists/code.md), [terminal output](../checklists/terminal-output.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- **People will notice.** A short career that had two pages can now get one. Nobody has to do anything, so it is not a breaking change ([Versions](../releases-and-ci.md#versions)).
- A CV under `cv_pages` no longer fails. Someone who wants every page filled can say so in their own copy of the prompt.
- Shorter CVs leave out detail. In the one pair it lost, the new CV was "tighter and quicker to read", but put less of what the advert asks for in its summary.
- A CV's request is about 200 tokens longer, and its answer about 1,400 shorter. A draft makes no more calls.
- Without poppler's `pdftotext`, the last page is not measured. A footer whose words change from page to page can hide a nearly empty one.
- The German CVs met an older fault. The claim check reads "1.000" as a number the evidence does not hold, where it says "1,000". Both were sent back for it. This change leaves that check as it is.
- The test used one model, one backend, English, and evidence of 8 to 11 KB. No writing guides were given.
- A copy of `draft-cv.md` in `~/.config/rolecrawl/` keeps its wording ([Customising](../../customising.md#prompts)).
