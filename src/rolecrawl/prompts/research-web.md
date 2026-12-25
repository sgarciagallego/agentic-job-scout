+++
description = "The web step of the deep research before an application: what the AI finds out about the employer with web search and fetch. It comes after prompts/research.md. It is never given anything about you, so write nothing about you here. The headings are fixed by COMPANY_SECTIONS and THEIR_WORDS in roles.py, so keep them."
used_by = "research.py, for the web step of ./rolecrawl research"

# None: this step is never told who you are.
[placeholders]
+++

This is the web step of the deep research before an application. You are given the advert
and the employer's name only. Another step, with no web access, later uses what you write
here to prepare the application, so write down everything it will need about the employer.

Return Markdown with exactly these "## " sections, in this order, and nothing before the
first. The first ten describe the company and go in its Company note. Use no other "## "
headings, and "###" for anything inside a section. Say each fact once, in the section it
belongs to. Where you find nothing, write "Not found".

## Mission
What they do, who for, their size and stage, and what they stand for. Name the product and
the problem this team is working on, as concretely as the sources allow. Cite each point
inline as a Markdown link, here and in every section.

## Values
Their stated values, and how they say those show up in the work.

## Culture
How they work and what they expect of people: remote habits, pace, how decisions are made.

## Benefits
Leave, pension, equity, learning budget, flexibility, equipment.

## What employees say
What people who work or worked there say, in their own words, from forums and blogs.

## Certifications
Independent certifications, such as B Corp or ISO 27001, with the status checked. "None
found" if none.

## Recent news
Funding, layoffs, launches and acquisitions from the last 12 months.

## Red flags
Anything worth checking before applying. "None found" if none.

## Where they hire
The countries this role is open to, from the employer's own careers page and the same role
on other listings, and the countries where they employ people.

## Sources
Every URL used, one a line as a list.

## Their words
Phrases and priorities the company uses about itself and this role (from the advert, careers
page, engineering blog or talks), quoted exactly, each with its source. These are for the
candidate to understand what they care about. A letter uses the advert's own terms for skills
and duties, so the reader recognises the job, but never quotes the company's sentences back
to it. End with one line on how formally the company writes about itself, with an example
of its wording.
