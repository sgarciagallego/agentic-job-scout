<!-- Diátaxis: explanation -->
# 0019. Documentation that stands on its own

## 🚦 Status

Accepted, 2026-12-22

## 🧩 Context

A developer who is new to rolecrawl should be able to read any page and act on it. Two habits get in the way. Some pages explain a rule by an event the reader never saw. The design notes also hold rules found nowhere else, and some run to thousands of words.

An accepted note has kept its wording until now, so neither habit could be fixed there. Many projects work that way. Martin Fowler says an accepted record "should never be reopened or changed" ([Fowler](https://martinfowler.com/bliki/ArchitectureDecisionRecord.html)). AWS says that once a team accepts one, "it becomes immutable" ([AWS](https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html)).

Others allow edits. The GDS Way says "updating your existing ADR may be appropriate" for a clarification ([GDS](https://gds-way.digital.cabinet-office.gov.uk/standards/architecture-decisions.html)). Joel Parker Henderson reports that "mutability has worked better for our teams" ([ADR collection](https://raw.githubusercontent.com/joelparkerhenderson/architecture-decision-record/main/README.md)). Michael Nygard, whose format the notes use, asks for one or two pages, because "Large documents are never kept up to date" ([Nygard](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions)).

## 🎯 Decision

We will write every page for a reader who has only the repository. A page states what is true now and why, and names no conversation, private plan or one-off event. A lesson from a failure is written as a general risk. A date or a version stays only where a fact depends on it. Examples suit anyone who might use the tool.

We will keep rules, limits and lasting facts on the official page for their area. A design note gives the problem, the decision, the reasons, what was rejected and the consequences, in one or two pages. It links to the page that holds the rule.

An accepted note may be shortened, or corrected for clarity. That changes none of its number, file name, status, date or decision. A different decision still needs a new note. Only that later note changes the old one's status, to Superseded. We chose this over leaving the notes alone because Git keeps the original wording. We also rejected a short new note for each long one: a reader would then find two notes for one decision.

We will put one emoji before each `##` heading, as the README does, and none in other headings. GitHub deletes the emoji from the heading's address but keeps the space after it ([its filter](https://raw.githubusercontent.com/gjtorikian/html-pipeline/v2.14.3/lib/html/pipeline/toc_filter.rb)). So `## 🚀 Quick start` becomes `#-quick-start`, and older links to `#quick-start` would break. An explicit anchor above the heading, `<a id="quick-start"></a>`, keeps them working. The emoji is a single character, because some longer ones leave an invisible character in the address. The README keeps the ones it has.

`AGENTS.md` and the design notes will have the emoji but no anchor, and links will go to the whole file. Text published by others, generated files and GitHub's forms keep their own headings.

## 📈 Consequences

- A rule will have one home, and a note can be read in a few minutes.
- The original wording of a note takes one more step to find: `git log --follow` on its file.
- An edit could change a decision by accident. A second reader compares each shortened note with the original before it merges.
- Pages change a few at a time, so the tools that read headings accept them with and without an emoji.
- Writers add an anchor with each heading. A check for both covers every page once all of them have the new form.
- Nothing changes for someone who runs rolecrawl.
