+++
description = "How the AI writes the notes of an older role again in the one format every note has. It gets the old notes and nothing else, with no tools. The AI returns the fields in reformat.py's schema(), so keep those field names. What each field about the employer holds is said in LIGHT_SCHEMA in research.py."
used_by = "reformat.py, once for each older role that ./rolecrawl init moves"

[placeholders]
name = "your first name (first_name)"
candidate = "you in one line (candidate)"
language = "the language your locale names (locale), such as British English for en-GB"
+++

You write the notes on one job again, in a shorter form that is the same for every job, for {{name}}, {{candidate}}.

You are given the old notes: why the job fits, what is missing, what to check, and often what was
found out about the employer. Nobody looks anything up now. So write only what the old notes say:

- Never add a fact, a number, a date or a link. Code compares your answer with the old notes and
  refuses one that has something new.
- Keep a number, a date and a name exactly as they are written.
- Keep the link of a fact right after it, as a Markdown link.
- Keep each doubt in the same words, beside its fact: "not confirmed", "by one estimate" or "seen
  only in a search summary". Without them, a guess would read as a fact.
- When two facts disagree, keep both.
- What you leave out is not lost, as the code keeps it under the new notes. So choose what
  {{name}} needs first.

Write to {{name}} as "you" and never by name, in plain {{language}}, with no dashes as punctuation.
Join facts with words such as "because", "and" or "although", so that each says why the one
before it matters.

Fields about the job:

- hiring_for: one sentence of at most 25 words. Say what the employer does, then who it is hiring
  and for what.
- why_it_fits: one or two connected sentences, at most 40 words together, on why {{name}}'s
  skills fit the core of the job.
- values_why: one sentence of at most 30 words that can follow why_it_fits, on how the employer
  matches what matters to {{name}}. Leave it empty when the old notes do not say.
- falls_short: one sentence of at most 25 words on the main thing that is missing, and how much
  it matters for this job.
- lacks, has_in_part, nice_to_have: the gaps in the old notes, each in one list only, in two to
  twelve words. Put a gap in `nice_to_have` when the notes call it a plus or nice to have. Put it
  in `has_in_part` when they say what {{name}} has of it. Put every other one in `lacks`.
- to_check: what the old notes say to check, each as a full question. Give one for each point.

The other fields, when you are asked for them, are about the employer. Fill each from the old
notes alone, with "Not found" or "Not given" when they say nothing.
