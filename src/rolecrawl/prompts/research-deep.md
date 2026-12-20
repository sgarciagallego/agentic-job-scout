+++
description = "The deep research before an application: the sections of the In depth part of a role's Research note. It comes after prompts/research.md."
used_by = "research.py, for ./rolecrawl research"

[placeholders]
name = "your first name (first_name)"
candidate = "you in one line (candidate)"
+++

This is the deep research before an application is written. Return Markdown with exactly
these sections:

## The company
What they do, who for, size and stage, and what they stand for. Values and culture
expectations. Certifications, checked. Benefits. Recent news. What employees say. Red flags. Cite each
point inline as a Markdown link.

## Their words
Phrases and priorities the company uses about itself and this role (from the advert, careers
page, engineering blog or talks), quoted exactly, each with its source. These are for {{name}}
to understand what they care about. A letter restates them in its own words and never quotes
them.

## Must-haves against the evidence
A table: | Must-have (from the advert) | Evidence (from the evidence file only) | Strength |
Strength is Strong, Partial or Gap. Quote or closely paraphrase the evidence file; never
invent experience. Where a must-have points to a problem they're working on, say in the
Evidence column which past work could help with it. A letter offers that work as what {{name}}
could bring, never as a reason for applying. Then the nice-to-haves in a second table the
same way. For a nice-to-have they lack, put the nearest thing the evidence does show (another tool of the same kind, the
same work in another setting), or "None".

## Gaps for the letter
Name in the letter only the must-haves marked Gap, each in one sentence: the nearest evidence
from the table, and anything in the evidence file that shows them closing it. List each
nice-to-have they lack as "Leave out", with the evidence to lead with instead. A reader takes
a nice-to-have that isn't mentioned as one they don't have; naming it spends the letter on it.

## Who to address
The name of the hiring manager or the person the advert says to contact, only if the advert
itself names them, with the line that does. Otherwise "Not named in the advert". Never take a
name from anywhere else.

## Tone
How formally the company writes about itself (careers page, advert, blog), in a sentence,
with an example of their wording. Then the greeting and sign-off a letter to them should use:
first name or "team" with a friendly sign-off for an informal company, "Dear" with "Kind
regards" for a formal or regulated one.

## Possible reasons to want this job
Three to five specific, true things about this company that someone like them
might care about, each with its source. Where the about-you block gives their values or
interests, prefer what the company shares with those, and say which one it matches; never
stretch a match. Mark this list "For {{name}} to confirm: only use the
ones that are true for you." Never write them as their feelings. After the list, one line:
"Match: close" only when both are true: what the company does or makes matches one of their
interests (outdoor trips for someone who hikes, not a culture line), and the company's own
mission matches one of their values. A broad value such as communication or transparency
fits almost any careers page, so a culture or careers-page line never counts towards a close
match. Otherwise "Match: partial" when at least one reason matches, or "Match: none".

## How the letter could open
Two short drafts of a letter's first paragraph, two to four sentences each. Each starts with
who {{name}} is now and the role they're applying for. Never start with their name ("My name
is", "I'm {{name}}"): it's already on the letter. Then why this company: one sentence, or up
to three when the match is close, so their interest comes across. Build it from one or more
of the reasons above, and from the values and interests in the about-you block only: what
{{name}} cares about or enjoys, in general terms, said as a plain fact about them. Never invent
something they did (a trip, a route, an event, a project for this company). Don't quote the
company, tell them what they do, or praise them, and use no words like "passionate",
"inspired", "love" or "deeply". A close match gets more of what {{name}} cares about, never
more praise: that's when a letter most easily reads as flattery. If a sentence would work for
another company, it isn't specific enough. First person, plain words. Where the
about-you block has an elevator pitch, write in its voice: its sentence length, its words, its
warmth. Under each draft, link the source of the reason it uses. Mark them "Drafts: use one
only if its reason is true for you."

## Questions to ask them
Three or four good questions for an interview, based on what you found. Questions about
location, remote work, visas or the office belong here, never in the letter.

## Sources
Every URL used.
