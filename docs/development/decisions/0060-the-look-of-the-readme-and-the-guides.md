<!-- Diátaxis: explanation -->
# 0060. The look of the README and the guides

## 🚦 Status

Accepted, 2026-12-25. Changed in part by [0063](0063-no-next-link-at-the-end-of-a-guide.md): the line at the end leads back to the contents, and no longer says where to go next.

## 🧩 Context

The README said everything a newcomer needs, in one column of equal sections. Its mark, its name and its slogan stood at the left, one under the other. A visitor who asked "what will it not do?" or "what leaves my computer?" had to find the answer inside a list about something else. Nothing showed how the parts fit together.

The guides had no common form. No page said where it stood among the eighteen, how long it takes, or what to read next. Configuration has seventeen sections, and had no list of them. Most write each command as `./rolecrawl`, which fails for someone who installed it with uv. Only a few said so.

What the places that show these pages allow:

- **GitHub** centres a paragraph with `align`, and picks a picture for light or dark with `<picture>`. It folds a part with `<details>`, and draws callouts ([basic writing](https://docs.github.com/api/article/body?pathname=/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax), [collapsed sections](https://docs.github.com/api/article/body?pathname=/en/get-started/writing-on-github/working-with-advanced-formatting/organizing-information-with-collapsed-sections)). Markdown alone does none of the first three.
- **PyPI** shows the README. It keeps `align`, `<picture>`, `<details>` and `<sub>`, and removes `<source>` ([its cleaner](https://github.com/pypa/readme_renderer/blob/main/readme_renderer/clean.py)). So it always shows the light picture.
- **A relative address in HTML** opened nothing on PyPI, as `setup.py` read Markdown links only ([decision 0025](0025-readme-links-that-open-on-pypi.md)).

Three READMEs were read for their layout alone: [uv](https://github.com/astral-sh/uv), [Atuin](https://github.com/atuinsh/atuin) and [career-ops](https://github.com/career-ops-hq/career-ops). All three centre their pictures, and give one for light and one for dark. Two open with a centred name, a line and links, before the text begins at the left.

## 🎯 Decision

**We will centre the opening of the README, and put its parts in the order a visitor asks.** The opening is the wordmark, the slogan, links, the recording, what rolecrawl is, and two ways to go on. Then it says how to try it, what it does, what it will not do, what leaves the computer and how it works. The install comes after.

- **The disclaimer moves up** into "What it will not do", where people read it. What the README sent readers to in small lists, the contents page now holds.
- **One picture shows how it works:** three steps that happen by themselves, and three where you decide. It is two rows of three, so its words can be read on a phone.
- **`setup.py` reads `href`, `src` and `srcset` in HTML,** and gives them the same full address as a Markdown link.
- **A Credits section names the lists of companies** that rolecrawl uses, before the licence.

**We will give every guide one light frame.** A line above the title says where it is and how long it takes to read. A line at the end says where to go next. A long guide opens with a table of its sections.

**We will add a contents page, `docs/README.md`,** which GitHub shows to anyone who opens the folder. It sorts every guide by what a person wants to do. The README's own table then needs only the few that most people want next.

[How the pages look](../documentation.md#how-the-pages-look) holds the rules for the next page, and [The mark](../documentation.md#the-mark) those for the pictures.

We rejected:

- **Badges, counts, press and quotes.** They take the room of what a visitor came for, and rolecrawl has no numbers to show.
- **A long README with parts folded away.** It is under 1,000 words, so nothing in it needs folding.
- **One wide row of six steps.** At the width of a phone its words would be half as high, about 6 pixels.
- **A picture for narrow pages as well.** GitHub keeps `media="(max-width: …)"`, but two themes and two widths make four drawings to keep in step.
- **The reader's own system font for the words in that picture.** Anyone could change a word in an editor. But it would look different on each computer, and unlike the wordmark above it and the link card. So its words are outlines, in the same two fonts.
- **The kind of page or a badge for its level in the frame.** Readers do not need it.

This is an Ask change: it changes a convention. It was checked against the [code](../checklists/code.md), [documentation](../checklists/documentation.md), [dependencies and releases](../checklists/dependencies-and-releases.md) and [contributing](../checklists/contributing.md) checklists.

## 📈 Consequences

- A visitor meets the limits and the privacy of rolecrawl before the install.
- Every anchor still works, and a user has nothing to do.
- The first lines of the README are harder to edit, as they are HTML. The tests for links, spelling, sentences and words read that HTML too.
- A change to one of the README's drawings has to be made in two files. A test names a pair that drifts apart.
- A guide that grows or shrinks by more than about 400 words needs a new reading time. A test says which.
- On PyPI the pictures are the light ones, whatever theme a browser asks for.
