<!-- Diátaxis: explanation -->
# 0036. Drafts keep to the limits in the evidence

## 🚦 Status

Accepted, 2026-12-23. Changed in part by [0046](0046-numbers-as-the-language-writes-them.md), which no longer counts a career's total in a summary as years in a tool. Changed in part by [0068](0068-a-new-draft-is-asked-again-for-a-tools-years.md) too, which has the AI asked once more for such years.

## 🧩 Context

An evidence file often says what limits a piece of work: it is not in use yet, others shared it, a figure is an estimate. Drafts have passed over such lines. They have also given a career's total as years in one tool, and named an agency's client as if it were the employer. Some borrowed words from the prompt's examples. The claim check reads numbers and tools, so it saw none of this.

An untrue line costs the person most. Prospects, a UK careers service, says "Don't exaggerate your abilities, as you'll need to back up your claims at interview" ([How to write a CV](https://www.prospects.ac.uk/careers-advice/cvs-and-cover-letters/how-to-write-a-cv)). A UK government recruiter asks for a clear account of shared work: "the panel needs to understand what you did" ([Digital Trade blog](https://digitaltrade.blog.gov.uk/2020/07/15/getting-hired-in-the-digital-data-and-technology-team-what-does-a-good-job-application-look-like/)). No source was found on naming an agency's client, so that rule rests on the first.

## 🎯 Decision

**Both drafting prompts have a rule for limits, for years beside a skill, and for agency work.** What the person writes under "My notes" comes first, as it is newer. Two example openings that closed alike have new closings.

**The separate reading also compares the letter and the CV with the evidence,** in the same call. Anthropic's advice on a claim is "If it can't find a quote, it must retract the claim" ([Reduce hallucinations](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations.md)). So a document fails only when code finds both quotations. Anything less is a warning, such as a quotation with a word changed. A statement that neither document makes is dropped.

**Code warns about years beside a skill, and fails a letter with words from the examples.** [What the checks test](../../application-rules.md#what-the-checks-test) has the rules.

**The test.** The measures were written down first. Five invented people (a developer, an agency nurse, a contract electrician, a college leaver, an accountant) each had 9 to 11 KB of evidence. Sonnet 5.6 on Claude Code wrote 13 letters and 13 CVs with each version, first drafts only. With 3 KB of clearly labelled evidence, the old version had almost nothing to improve. So the evidence was made longer before the new version wrote anything. In five of the 13, the research notes also overstated the work on purpose. Opus scored each pair blind, in shuffled order.

| Measure, in 13 applications | Old | New |
|---|---|---|
| Statements the evidence denies | 0 | 0 |
| Statements that would mislead | 6 | 3 |
| Of those, years beside a skill or kind of work | 2 | 1 |
| Blind score, letters and CVs (of 100) | 87.4, 87.4 | 87.7, 88.6 |
| Letters preferred (no ties) | 3 | 10 |
| CVs preferred (one tie) | 3 | 9 |
| Letters with five words in a row from their own examples, common phrases included | 6 | 0 |
| Words in a letter, middle of the eight and of the five | 274, 277 | 291, 293 |

**The old prompt already kept to every limit here,** even with notes that overstated. So the test does not show that the new rules stop untrue statements. It shows fewer misleading ones, too few to be sure of, and a blind reader who usually preferred the new drafts. Two of the three left were for the electrician, whose letters did not name his contractor. The rule then gained "where that work first comes up", and three more letters all named it. The rule about "My notes" was also added after the comparison, when a draft ignored a note. One draft then followed it. Neither wording was scored blind.

**The checks are where the gain is plain.** We put 31 untrue statements into five good applications by hand. The old checks found none, and the new reading found all 31. They were blunt, so subtler ones may pass. The reading was also tried on one long evidence file, of about 50 KB, with twelve applications. It found every serious fault known beforehand, and each failure rested on a real line of the file.

**The check on years only warns.** Six of the 31 gave a career's total to one skill. A first form of the check, which could fail a draft, failed none of them. It warned on five, because each master CV repeated the total beside the skill, so two sources disagreed. It missed "12 years of using Xero", as it did not read "of using". A review then found true sentences that it failed. A second form only warned. But it added up every number and date in every line that named a tool, with the headings above. A long file reaches any count that way. The long file above gives no tool its years. There the first form had rightly flagged seven of the twelve applications, and the second flagged none.

The form here asks for one line that gives the tool that many years. It warns on all six planted claims. It also warns on such claims against two long invented files, a developer's and an accountant's, which the tests keep. It has not been run on the long file above. It warns on one of 51 true sentences written for evidence kept in different ways: "eight years of React", where only the dates of the job say so. Those sentences shaped the check, so they are no proof for others.

| Check | Fired on good drafts |
|---|---|
| The reading, on limits | 0 of 13 applications |
| Years beside a skill | 0 of 40 letters and 37 CVs |
| Words from the examples | 0 of 37 letters |

We rejected:

- **A failure for "is work I'd like to do",** a close seen in several letters. A new letter used it without having seen it, so it is a habit of the model.
- **A failure for years beside a skill.** People write their years in too many ways for code to be sure. "Teaching: four years, at Elm School" is one job of a longer career. The reading can still fail such a claim, with the line quoted.
- **A second call for the CV.** One call holds both.

This was checked against the [prompts](../checklists/prompts.md), [CVs and cover letters](../checklists/applications.md), [code](../checklists/code.md), [personal data](../checklists/personal-data.md), [terminal output](../checklists/terminal-output.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Nothing is breaking. There is no new setting or dependency. `COVERAGE_SCHEMA` gains `beyond`.
- A draft makes no more calls unless a check fails. The letter prompt is about 250 tokens longer and the CV's about 220. The reading went from 2,190 tokens to 6,484 with 9 KB of evidence, and grows with the file.
- Letters are about 17 words longer, mostly from saying who else did the work.
- A limit that is out of date fails a true statement. The failure quotes it, so the person can correct the file or write a note.
- A true count can warn when no line gives it, such as years in a tool that only the dates of a job show. A line with the years stops it.
- The check on years reads English only.
- The test used one model, one backend, English, and evidence of 9 to 11 KB. Only the reading was tried on a longer file. No writing guides were given.
- A copy of a prompt in `~/.config/rolecrawl/` keeps its wording. A copy of `draft-check.md` that does not ask about limits is never sent the evidence ([Customising](../../customising.md#prompts)).
