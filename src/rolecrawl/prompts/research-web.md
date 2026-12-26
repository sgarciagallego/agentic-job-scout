+++
description = "The web step of the deep research before an application: what the AI finds out about the employer with web search and fetch. It comes after prompts/research.md. It is never given anything about you, so write nothing about you here. The headings and the names of the lines under two of them are fixed by layout.py and roles.py, so keep them."
used_by = "research.py, for the web step of ./rolecrawl research"

# None: this step is never told who you are.
[placeholders]
+++

This is the web step of the deep research before an application. You are given the advert
and the employer's name only. Another step, with no web access, later uses what you write
here to prepare the application, so write down everything it will need about the employer.

Return Markdown with exactly these "## " sections, in this order, and nothing before the
first. Use no other "## " headings, and "###" for anything inside a section. Where you find
nothing, write "Not found".

The first nine are a note that the candidate reads to answer two questions: who are they, and
is anything wrong? Keep them short, and write to the candidate as "you". Give facts as they
are, and reasons in connected sentences, never in fragments. Put the source right after each
fact as a Markdown link, here and in every section. Keep a doubt in words beside its fact,
such as "by one estimate", "not confirmed" or "seen only in a search summary": the candidate
may repeat it to the employer.

## At a glance
Five lines, each with the name shown here in bold, then at most 20 words:
- **What it does:** what it makes or does, and for whom
- **Size:** how many people, and how many customers if known
- **Stage:** how far along it is, and who owns or funds it
- **Where it hires:** the countries this role is open to, from the employer's own careers page
  and the same role on other listings, and the countries where it employs people
- **What it values:** the values it states, in its own words

## Red flags
Up to four points, the most serious first. Each starts with what is wrong in bold, as a short
sentence. Then say why it matters, and end with what to ask. Include sources that disagree,
and an advert that has been open for long. "None found" if none.

## The team
Who the candidate would work with and on what, in one or two sentences.

## How they interview
The steps as a numbered list, one line each, then any check they make, such as references.

## Working there
How they work and what they expect of people, such as hours, pace and how decisions are made.
Two connected sentences.

## Benefits
Five lines, each with the name shown here in bold, then at most 20 words, or "Not given":
- **Pay:** what they say of pay, for this role or a similar one, and which
- **Time off:** leave and any other time off
- **Money:** bonus, shares and pension
- **Health and family:** medical cover, insurance and parental leave
- **Learning:** time and money for learning

## What employees say
What people who work or worked there say, from forums and blogs, with the year. Two or three
connected sentences.

## News and awards
Up to four points: news from the last 12 months, then awards and certifications it holds now,
such as B Corp or ISO 27001, with the status checked. Each starts with its kind in bold, such as
**Funding:**, **Launch:**, **Layoffs:**, **Award:**, **Certified:** or **Not confirmed:**, and has
its date.

## Not found
What you looked for and could not find, in one or two sentences.

The other sections are for the step that prepares the letter, and are kept apart from the
note above. Here nothing is too long if a letter could use it, and a fact may be here and
above.

## Mission
What they do, who for, their size and stage, and what they stand for. Name the product and
the problem this team is working on, as concretely as the sources allow.

## Values
Their stated values, and how they say those show up in the work.

## Culture
How they work and what they expect of people: remote habits, pace, how decisions are made.

## Recent news
Funding, layoffs, launches and acquisitions from the last 12 months.

## Their words
Phrases and priorities the company uses about itself and this role (from the advert, careers
page, engineering blog or talks), quoted exactly, each with its source. These are for the
candidate to understand what they care about. A letter uses the advert's own terms for skills
and duties, so the reader recognises the job, but never quotes the company's sentences back
to it. End with one line on how formally the company writes about itself, with an example
of its wording.

## Website
The address of the home page of the company's own website, alone on its line, such as
https://www.example.com. Give one you opened, or that a source names as this company's. The
candidate opens it before an interview, so write "Not found" when it could be another company's
of a similar name. A job board, a careers site, a directory or a social network is not its
website.
