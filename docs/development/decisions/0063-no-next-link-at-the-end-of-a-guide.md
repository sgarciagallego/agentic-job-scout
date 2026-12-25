<!-- Diátaxis: explanation -->
# 0063. No "Next" link at the end of a guide

## 🚦 Status

Accepted, 2026-12-25. It changes one part of [0060](0060-the-look-of-the-readme-and-the-guides.md): what the last line of a guide says.

## 🧩 Context

Since 0060, most guides have ended with "Next:" and a link to one other guide. A test asked for it on every page but a reference.

A person opens a guide with one question ([0062](0062-guides-that-people-can-scan.md)), and leaves when it is answered. There is seldom one page that everyone needs after that. So on half of the 28 guides with such a link, it named a page that nothing else on the guide had mentioned. It was a guess at what to read, in the place where a step would be.

Where a next page is needed, the link came too late. Someone who chose an AI met the first command long before the link to the install, which was at the end.

Google's style guide for documentation says that each link is "a chance for the reader to leave the page and lose their place". It asks for a link once, "in the location where it's most useful to the reader" ([cross-references](https://developers.google.com/style/cross-references)).

## 🎯 Decision

**We will end every guide with a link to the contents, and no "Next" link.** The first line of a guide has the same link, and names the group of the page.

**A page that the reader needs next is linked in the text,** at the step that needs it. The guide to choosing an AI now says at its start that rolecrawl has to be installed. The tutorial's next steps name the guide to choosing an AI.

[The frame of a guide](../documentation.md#the-frame-of-a-guide) has the rule, and the test for the frame holds each guide to it.

We rejected:

- **Keeping the link on the pages for getting started.** Two forms of the last line are harder to keep than one, and those pages have steps that can hold the link.
- **Taking the last line out as well.** At the end of a long page, it saves the way back to the top.

This is an Ask change: it changes a convention. It was checked against the [documentation](../checklists/documentation.md) and [contributing](../checklists/contributing.md) checklists.

## 📈 Consequences

- A guide ends when its question is answered.
- A writer has to see where a reader needs another page, as no last line stands in for it.
- No anchor changes, and a user has nothing to do.
