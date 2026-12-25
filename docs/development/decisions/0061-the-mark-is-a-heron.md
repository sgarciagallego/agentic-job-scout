<!-- Diátaxis: explanation -->
# 0061. The mark is a heron

## 🚦 Status

Accepted, 2026-12-25

## 🧩 Context

[Decision 0047](0047-a-mark-for-rolecrawl.md) gave rolecrawl a mark, a pointer dog with one paw raised, and said where it shows. The maintainer prefers a heron drawn for the same purpose, in the same orange.

- **It tells the same story.** A heron lets nearly everything pass, and waits for the one worth taking. rolecrawl reads the adverts, and leaves the choice to you.
- **It ties the mark to the name.** The head and neck also draw a lower case r.
- **It is simpler.** It is one outline with a round eye, where the dog has a tail, three legs and a raised paw.

## 🎯 Decision

**We will use the heron's head and neck as the mark, in blaze orange `#E04B00`.** It takes the dog's place in the README, in Linux desktop alerts and on the link card. Everything else in 0047 stands: where the mark shows, where it never does, and how it is drawn once and checked.

We rejected keeping the dog in some places. Two marks would make one tool look like two.

This is an Ask change, as it changes a file the package ships. It was checked against these checklists: [code](../checklists/code.md), [board](../checklists/board.md), [documentation](../checklists/documentation.md) and [contributing](../checklists/contributing.md).

## 📈 Consequences

- Nothing breaks, and a user has nothing to do. The files keep their names, so alerts already installed show the heron after an update.
- The maintainer uploads the link card again ([What a release publishes](../releases-and-ci.md#what-a-release-publishes)).
- The contrast is the same as before, as the orange is.
- Pages of versions already on PyPI keep the picture they were published with.
