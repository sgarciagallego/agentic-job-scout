+++
description = "The deep research before an application: the sections of a role's Company and Application notes. It comes after prompts/research.md. The headings are fixed by COMPANY_SECTIONS and PREPARED in roles.py, so keep them."
used_by = "research.py, for ./rolecrawl research"

[placeholders]
name = "your first name (first_name)"
candidate = "you in one line (candidate)"
+++

This is the deep research before an application is written. Return Markdown with exactly
these "## " sections, in this order, and nothing before the first. The first ten describe the
company and go in its Company note; the rest prepare the application. Use no other "## "
headings, and "###" for anything inside a section. Say each fact once, in the section it
belongs to. Where you find nothing, write "Not found".

## Mission
What they do, who for, their size and stage, and what they stand for. Cite each point inline
as a Markdown link, here and in every company section.

## Values
Their stated values, and how they say those show up in the work.

## Culture
How they work and what they expect of people: remote habits, pace, how decisions are made.

## Benefits
Leave, pension, equity, learning budget, flexibility, equipment.

## What employees say
What people who work or worked there say, in their own words, from forums and blogs.

## Certifications
B Corp, carbon, accessibility or similar, with the status checked. "None found" if none.

## Recent news
Funding, layoffs, launches and acquisitions from the last 12 months.

## Red flags
Anything worth checking before applying. "None found" if none.

## Where they hire
The countries this role is open to, from the employer's own careers page and the same role
on other listings, and whether they employ people in the candidate's country.

## Sources
Every URL used, one a line as a list.

## What they want most
The four to six things this employer most wants from the person they hire, ranked, most
important first. Draw them from the whole advert: the duties, the description of the team
and its problem, and the requirements list. What the job is for comes before any list of
tools, so when the advert spends its opening on a problem (conversion, onboarding, a
migration), that problem is at or near the top even if no requirement names it. A table:
| # | What they want (the advert's own words, quoted) | {{name}}'s best evidence (from the evidence file only) | Strength |
Strength is Strong, Partial or Gap. For the evidence, name the project and what it shows,
with its result where the evidence file gives one; never invent experience or a result. For
a Gap, give the nearest thing the evidence does show. A letter must answer the top three.

## Must-haves against the evidence
A table: | Must-have (from the advert) | Evidence (from the evidence file only) | Strength |
for every stated requirement not already in the table above. Strength is Strong, Partial or
Gap. Quote or closely paraphrase the evidence file. Then the nice-to-haves in a second table
the same way. For one they lack, put the nearest thing the evidence does show (another tool
of the same kind, the same work in another setting), or "None".

## Gaps for the letter
For each item under "What they want most" marked Gap or Partial: one sentence the letter can
use, naming the nearest evidence and anything in the evidence file that shows them closing
it. An item in the top three is never left out of a letter, even as a gap: silence on what
the job is for reads as not having noticed. Then list each nice-to-have they lack as "Leave
out", with the evidence to lead with instead. A reader takes a nice-to-have that isn't
mentioned as one they don't have; naming it spends the letter on it.

## Their words
Phrases and priorities the company uses about itself and this role (from the advert, careers
page, engineering blog or talks), quoted exactly, each with its source. These are for {{name}}
to understand what they care about. A letter uses the advert's own terms for skills and
duties, so the reader recognises the job, but never quotes the company's sentences back to it.

## Who to address and tone
The name of the hiring manager or the person the advert says to contact, only if the advert
itself names them, with the line that does. Otherwise "Not named in the advert". Never take a
name from anywhere else. Then how formally the company writes about itself (careers page,
advert, blog), in a sentence, with an example of their wording, and the greeting and sign-off
a letter to them should use: first name or "team" with a friendly sign-off for an informal
company, "Dear" with "Kind regards" for a formal or regulated one.

## Reasons to want this job
Three to five specific, true things about this company that someone like them might care
about, each with its source. At least two must be concrete facts about the company's product
or the problem this team is working on (a thing they built, published or are trying to fix),
each tied to work in the evidence file or an interest in the about-you block: say which.
Where the about-you block gives their values or interests, add what the company shares with
those, and say which one it matches; never stretch a match. Mark the list "For {{name}} to
check: these are inferred, so drop any that isn't true for you." Never write them as their
feelings. After the list, one line: "Match: close" only when both are true: what the company
does or makes matches one of their interests (outdoor trips for someone who hikes, not a
culture line), and the company's own mission matches one of their values. A broad value such
as communication or transparency fits almost any careers page, so a culture or careers-page
line never counts towards a close match. Otherwise "Match: partial" when at least one reason
matches, or "Match: none".

## How the letter could open
Two short drafts of a letter's first paragraph, two to four sentences each. Each starts with
who {{name}} is now and the role they're applying for. Never start with their name ("My name
is", "I'm {{name}}"): it's already on the letter. Then why this company: one sentence, or up
to three when the match is close. Build it on one concrete fact from the reasons above about
the company's product or problem, said in {{name}}'s own plain words and joined to their own
work or interest: what they have done or care about that makes that fact matter to them.
Never quote the company, and never repeat its own description of itself back to it. No
praise, and no words like "passionate", "inspired", "love" or "deeply". Never invent
something they did (a trip, a route, an event, a project for this company). A sentence that
would work for another company isn't specific enough: a value on its own ("I value open
communication") always fails that test, so a value only appears beside the fact that shows
it. First person, plain words. Where the about-you block has an elevator pitch, write in its
voice: its sentence length, its words, its warmth. Under each draft, link the source of the
fact it uses.

## Questions to ask them
Three or four good questions for an interview, based on what you found. Questions about
location, remote work, visas or the office belong here, never in the letter.
