<!-- Diátaxis: explanation -->
# 0067. One format for every note

## 🚦 Status

Accepted, 2026-12-25

## 🧩 Context

A person reads dozens of role notes, and opens each with a question. Do I want this job? Is it ready to send? What will they ask me? Today the answer is hard to find:

- **It comes late.** We asked 29 such questions of the notes of two real roles and two runs. Half of the answers came after 492 words or more, and the last after 2,420.
- **It moves.** `Index` leaves out a section with nothing to say. Only 23 of the 29 answers were under the same heading in both.
- **One note does three jobs.** `Application` holds the match with the advert, the material for the letter, the documents and the log. The links to the CV come after about 2,000 words.
- **It speaks about its reader.** The AI writes the person's name where the note should say "you".

What the research says:

| Finding | Source |
|---|---|
| Set headings make a summary easier to read and to search. The author warns that many of the studies had weak methods | [Hartley, 2014](https://doi.org/10.3163/1536-5050.102.3.002) |
| A table of facts is understood better than the same facts in text, in a trial with 2,305 adults | [Royal Society Open Science, 2020](https://doi.org/10.1098/rsos.190876) |
| Words such as "because" and "but" help a reader of a difficult text | [Discourse Processes, 2019](https://doi.org/10.1080/0163853x.2019.1605257) |
| The same thing in the same place is easier to learn | [Nielsen Norman Group](https://www.nngroup.com/articles/consistency-and-standards/) |
| What people like and what works best agree about 70% of the time, so a format needs a measure and not only a vote | [Nielsen Norman Group](https://www.nngroup.com/articles/satisfaction-vs-performance-metrics/) |

None of these studies tested notes about jobs. Obsidian shows tables, tick boxes and folded callouts without a plugin ([Obsidian](https://help.obsidian.md/callouts)).

## 🎯 Decision

**We will give every note fixed headings, in a fixed order.** The code writes the headings and the rows of each table. The AI fills them in and never adds one. A heading with nothing under it stays, and says "Not found", "Not given" or "None".

| Note | The question it answers | Headings, in order |
|---|---|---|
| `Index` | Do I want this job? | At a glance, Why it fits, Where you fall short, Check before you apply, What to do next, My notes |
| `Company` | Who are they, and is anything wrong? | At a glance, Red flags, The team, How they interview, Working there, Benefits, What employees say, News and awards, Not found |
| `Application` | Is it ready to send? | Reread before you send, Documents, The reason your letter gives, Log |
| `Preparation`, new | What will they ask me? | What they want most, If they ask about a gap, Your best examples, Questions to ask them, What the letter was written from |
| A run | What did the run find? | Result, Worth knowing, New roles, Turned down by the AI, Kept out by your rules, Numbers and sources |

`Ad` keeps the employer's words, with the headings and lists that the job board gives.

**We will give each kind of content one shape:**

- Facts go in a table of two columns, with the same rows every time.
- Reasons and judgements go in two or three connected sentences.
- What the reader lacks is split into what the advert asks for and what is only nice to have.
- What an employer wants comes in its order of importance, in the advert's words, with the strength beside it.
- Steps are a numbered list, and things to do are tick boxes.
- What most readers never need is folded. Exact figures and full reasons are below their table, and the rest is at the end.
- A coloured box appears only when a draft fails its checks.

**We will keep what the notes promise today.** A fact from the web keeps its link. A doubt keeps its words, such as "one estimate" or "not confirmed". What you typed is never written over: it stays in its note, folded under "Earlier research" if its section is written again. When an older role is moved to this format, the whole older text stays there, word for word.

**We will keep what the letter is written from.** `Preparation` holds it word for word in its folded part, and drafting reads it there. The short text above it comes from the same words.

**We will show five properties in `Index`:** `status`, `motivation`, `dealbreaker` and `applied`, which are yours, and `website`. The stylesheet hides the others there, and they stay on the board. Without the stylesheet they all show, as now.

**We will link each role to the company's own website,** in the new property `website`. A wrong address is worse than none, as you may open it in front of an interviewer. So it stays empty unless one of these is sure:

1. The advert links to one site whose name is the company's.
2. The research on the company names the site, and code finds that it is no job board, directory or private address.

rolecrawl fills an empty `website`, never changes a filled one, and never opens the address. An older role gets it from the links in its notes, without a call to the AI.

**A test will hold every note to this:** the headings, their order, the rows, and a limit of words for each section.

We rejected:

- **Headings written for each job,** such as "Your lessons fit, and the filming is the stretch". One note reads well, but nobody can learn where to look in the next.
- **Short bullets for everything.** They are quick to scan, but lose why one fact matters to another.
- **Coloured boxes for each kind of entry.** Three of the colours we tried had less contrast than the 4.5:1 that WCAG asks for.
- **New names for `Index` and `Ad`.** Many files and older notes use them, and the fixed headings do the work.

This is an Ask change: it changes prompts and the schemas an AI answers in. It was checked against the checklists for [the board](../checklists/board.md), [vault writes](../checklists/vault-writes.md), [prompts](../checklists/prompts.md), [applications](../checklists/applications.md), [code](../checklists/code.md), [personal data](../checklists/personal-data.md) and [documentation](../checklists/documentation.md).

## 📈 Consequences

- With the new format all 29 questions have an answer in both roles. Half of the answers come within 110 words, and the last after 415. These count words, and not the time a person takes.
- The review, research and drafting prompts and their schemas change, so each owes a golden run. Drafting reads what the research prepared, so letters are compared before and after.
- Shorter text can sound too sure. In our first samples, a second reader found several doubts that had been lost. The prompts must ask for the doubt, and the golden cases must check that it is there.
- Small facts go, such as older news and most awards.
- The research before a draft writes more. It still writes the employer's mission, values, culture and news at length for the step that prepares the letter. In two real roles those took about 500 words each, or 1,000 to 1,200 output tokens. `Company` says the same in short. In both letters, the fact about the employer was already among the prepared reasons or in the person's own words. So a letter may not need the long text, and that is worth a test.
- Research that a newer one replaces goes to the bin for 30 days. It no longer stays in `Company`. The research before a draft follows the quick one of a run, and would fill the bin for nearly every role. So the quick one goes there only when it holds your words, or a source that the new notes lack.
- `Ad` gets headings and lists in adverts collected from now on. The rules read the same text as before. An older `Ad` stays as it is, as its headings were never saved.
- New roles get the format at once. For older ones `./rolecrawl init` offers to move them, asks first, and keeps the originals in the bin. Until then rolecrawl reads both.
- A move costs one call to the AI for each role, or two when an answer fails the check. The AI rewrites `Index` and `Company` from the old notes alone, and code moves everything else word for word.
- An entry of an older Log held all that a draft gave to reread, in up to 160 words. A moved Log shows the main point of each entry, and the whole entries are folded below. A new entry only counts what to reread.
- The check compares links, numbers with their units and currencies, and dates. An answer with one that the old notes lack is refused. So is one that names no gap when they name some, or that loses a doubt or a "not". So is one that speaks of the old notes, or gives the rating as the reason.
- The check reads words and not their meaning. It cannot tell when the AI adds a "not", joins two true facts wrongly, or tells a fact wrongly in words of its own. It can miss a lost "not": on the notes of 41 real roles it found four of five that were taken out for a trial. A stricter one refused three of five good answers. The older text is folded below for that.
- No doubt or "not" is looked for in the lists of gaps, what to check and what was not found. They say it in another way. One rule holds for `has_in_part`: it cannot name the very thing that a gap denies. It misses the same thing in other words.
- A moved note is as long as before under its fold, and says some things twice. We first kept only the sentences that the new note lacked. A review found that each rule for this could drop something of the user's, so we took the rules out.
- rolecrawl has recorded what it wrote in a role's notes only since version 5.10.0. In `Company` notes from before, any line may be yours, and nothing shows which. So such a line may be sent to the AI.
- After two refused answers a role keeps its older notes. `./rolecrawl init` says how many did, and offers to move them without the AI.
- `./rolecrawl init --defaults --force` never moves older roles, because servers run it after every update. It would choose for you between the AI and the words the notes have.
- A company whose site has another name than its own gets a `website` from the research alone. A link to one of its subdomains, such as its blog or careers pages, fills nothing. A company with the name of a job board or a directory gets none, also when it runs that site.
- The board reference, the file reference, the guide to applications and the drafting page for contributors change with it.
