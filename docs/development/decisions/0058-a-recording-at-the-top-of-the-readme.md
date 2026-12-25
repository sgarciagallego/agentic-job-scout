<!-- Diátaxis: explanation -->
# 0058. A recording at the top of the README

## 🚦 Status

Accepted, 2026-12-25.

## 🧩 Context

The README opened with a still picture of the board. It showed columns and cards, and not what rolecrawl does with them. The words above it said that moving a card brings a CV and a cover letter, and the picture did not.

[Decision 0053](0053-a-demo-with-nothing-to-set-up.md) made a demo the main way to look around, and gave three reasons against a recording in its place. It goes out of date in silence, a screen reader cannot read it, and nobody can click on it. Those still hold. But someone who has not decided to run anything sees only the README.

Some things start to move by themselves, and go on for more than five seconds. They need a way to pause, stop or hide them ([WCAG 2.2, 2.2.2](https://www.w3.org/WAI/WCAG22/Understanding/pause-stop-hide)). GitHub follows the system's setting for less motion, and then gives a play button ([GitHub](https://github.blog/changelog/2022-05-19-option-to-prevent-animated-images-from-playing-automatically/)). PyPI shows the same README and has no such button.

## 🎯 Decision

**We will open the README with a short recording of the demo's board.** Jobs arrive, one is dragged to To draft, and its CV and cover letter come back. A line of words over the board says what happens at each step.

- **The demo stays the main way to look around.** The recording is made from it, so every person and employer in it is invented.
- **A script records it,** so it can be made again when the board changes. `scripts/board_picture.py --moving` drags a real card in a real Obsidian.
- **The wait is cut out, and the README says so.** A draft takes minutes, and nobody would watch that.
- **The still picture stays, linked under the recording.** The alt text tells the whole story in words.

We rejected a recording that plays once and stops within five seconds. It would meet 2.2.2 everywhere, but five seconds are too few to read the words or to see the letter. We also rejected a video. The README takes Markdown pictures only, as `setup.py` gives nothing else the address that PyPI needs.

This was checked against the [code](../checklists/code.md), [documentation](../checklists/documentation.md) and [contributing](../checklists/contributing.md) checklists.

## 📈 Consequences

- A visitor sees in 25 seconds what moving a card gives them.
- On PyPI the recording cannot be paused. Someone who needs that has the still picture and the alt text.
- The README's first picture grows from about 125 KB to about 800 KB.
- When the board or the documents change, two pictures have to be taken again. No test can tell that a recording is out of date.
