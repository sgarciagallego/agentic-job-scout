<!-- Diátaxis: explanation -->
# 0062. Guides that people can scan

## 🚦 Status

Accepted, 2026-12-25.

## 🧩 Context

A person opens a guide with one question. In ours the answer was hard to find:

- **The pages were long.** How it works had over 16,000 words, which is more than an hour of reading. Reference had 15,000 and Running rolecrawl 8,000.
- **The parts were dense.** In How it works, over a hundred paragraphs and list items were too long to take in at a glance. Many table cells held a paragraph.
- **Two readers shared one page.** What a person does with a card stood beside how the watcher reads a file's time. The first reader had to pass over what was there for the second.
- **They spoke of Claude** where any AI does the work, as they were written when it was the only one.

People scan before they read. Nielsen Norman Group found that "79 percent of our test users always scanned any new page they came across" ([how users read on the web](https://www.nngroup.com/articles/how-users-read-on-the-web/)). Style guides ask for the same cure: the main point first, short paragraphs and headings that say what is under them. GOV.UK, Microsoft and the US government's guide each do, and [Documentation](../documentation.md#pages-that-people-can-scan) quotes them. They differ on the figures, and none has one for a whole page.

## 🎯 Decision

**We will keep in a guide only what a person wants to do or to know.** How the program works inside goes to pages for contributors in `docs/development/`, or nowhere when the code says it already.

**We will hold each guide to counted limits,** for a page, a part, a paragraph, a list and a table cell. [Pages that people can scan](../documentation.md#pages-that-people-can-scan) has them. The figures are ours, and stricter than those we read, since our pages were far over all of them.

**We will call the AI "the AI".** A maker's name stays where something is true of that maker alone.

**We will change the pages one by one.** Two are the sample:

- **How it works** says in 1,300 words what happens to an advert and to a CV. Its old text is in five pages for contributors: [the pipeline](../pipeline.md), [the board and the watcher](../board-and-watcher.md), [drafting](../drafting.md), [calls to an AI](../ai-calls.md) and [shared files](../shared-files.md). It moved word for word, so that no fact was lost.
- **Drafting and checking an application** has the steps in 1,000 words. Undoing a move, and the bin, are [a page of their own](../../undo.md). The rest went to the guide where a reader would look for it.

The guides for every day, for keeping rolecrawl running and for looking something up came next. Running rolecrawl went from 8,600 words to 1,000. Reference became an index of 170, with a page each for the commands, the board and the files.

A test counts the words of every guide. Those still to change are in its list, and come off it one at a time.

We rejected:

- **To fold the long parts and keep the pages.** The reader would still have to guess which fold has the answer, and a link cannot open one.
- **A website with a search box.** It needs a tool and a place to run, and long text stays long. GitHub shows the pages well enough.
- **To rewrite every page at once.** Nobody could check so much, and the sample may show that a limit is wrong.
- **A score for how easy a text is to read.** It counts syllables and sentences, and says nothing about whether the answer is there.

This is an Ask change: it changes a convention. It was checked against the [documentation](../checklists/documentation.md), [contributing](../checklists/contributing.md) and [code](../checklists/code.md) checklists.

## 📈 Consequences

- An answer about a draft or a card takes a few hundred words to reach, where it took thousands.
- Every address that the program prints still works. On Running rolecrawl and Reference, someone else's link to a part that moved opens at the line that links its new page. On How it works, it opens the page at its top.
- A reader who wants every detail follows a link to a page for contributors, whose text is as long as before.
- A change to a stage now owes two looks: at its page for contributors, and at the sentence in How it works.
- A guide that is within the limits cannot grow past them. New text has to replace something, or go to another page.
- A user has nothing to do.
