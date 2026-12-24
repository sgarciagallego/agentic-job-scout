<!-- Diátaxis: explanation -->
# 0055. The look of a CV from a few settings

## 🚦 Status

Accepted, 2026-12-24. It changes one part of [0029](0029-drafts-are-printed-from-a-list-of-what-is-allowed.md): an image or a font may be named in the settings too, and not only in the master CV.

## 🧩 Context

A CV and its letter take their look from the CSS in `Master CV.html`. Someone who wants their own font, colour or logo has to write CSS, and only a comment in the template says so. No command prints the result: that takes a draft, or the browser's own print preview. A new user in the United States or Canada gets A4 paper. The container has other fonts than a desktop, so the same CV comes out differently there.

Tools that do this well offer few choices. [Reactive Resume](https://github.com/reactive-resume/reactive-resume) has font pairings, density, margins, text size, paper and one accent colour. [RenderCV](https://docs.rendercv.com/user_guide/yaml_input_structure/design/) shows more than 80 in one example. We looked at 179 design files that its users have published on GitHub, and 58 change the theme and nothing else. Of the 95 that set all four accent colours, 72 set the four the same.

## 🎯 Decision

**We will add ten settings, each with a default that works:** `theme`, `accent`, `heading_font`, `body_font`, `text_size`, `spacing`, `paper`, `logo`, `photo` and `letter_parts`. They are flat, as every other setting is, and shape the CV and the letter together. `init` asks for none of them, and its last line names `preview`.

**There are three themes:** `clear`, `classic` and `banner`. Each is one column with real headings, and is there only because its PDF reads back in the right order in several programs. A fourth, with the headings in a side column, looked best and failed that test.

**A master CV with styles of its own prints as it did, and so does its letter.** While none of the ten is in `config.toml`, nothing changes. When one is, the person's own CSS still wins. It is given the accent and the fonts as CSS variables that it can use, and `preview` says which settings do nothing.

**A master CV without styles takes its look from the theme.** The new template has none. An older template whose styles nobody changed counts as having none once a setting is given.

**The package ships two open fonts,** Public Sans and Newsreader, so a CV looks the same on every computer. A font you name is looked for in `fonts/` beside the master CV, then among those that are shipped, then on the computer. A logo or a photo is a file in the master CV's folder. So that one folder is all it takes to print the same CV elsewhere.

**A colour too pale to read as text is made darker for text,** and kept as it is for lines and the banner. WCAG 2.2 asks for a contrast of [4.5 to 1](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html).

**`preview` prints the CV and a sample letter,** without the AI or the network. It can show all three themes, and print again each time a file changes. It works before setup is done: until the master CV is filled in, it uses an invented person's. The rule that "A preview is called `--dry-run`" is about an option that shows what would change, and is reworded to say so.

**With a theme, the letter gets the date, the company's name and your full name at the end.** Code writes them, never the AI. `letter_parts` says which appear.

**`paper` follows the country:** US Letter in the United States and Canada, and A4 elsewhere.

**The container's image gains `fonts-liberation`,** the lookalikes of Arial and Times that a desktop has.

We rejected:

- **A `[look]` table in `config.toml`.** In TOML, any setting that someone adds below a table's heading belongs to that table, and nothing would say so.
- **A file in the [brand.yml](https://posit-dev.github.io/brand-yml/) format.** The standard library cannot read YAML.
- **Layouts with a sidebar.** Employers use systems that read a CV into a form. [Greenhouse](https://support.greenhouse.io/hc/en-us/articles/200989175-Unsuccessful-resume-parse) lists columns among the causes of a failed reading, and [Workable](https://resources.workable.com/stories-and-insights/how-ATS-reads-resumes) advises against them.
- **Downloading fonts.** Putting the files in a folder is three steps, and rolecrawl prints offline.
- **Suggesting a photo.** The EEOC says that ["employers should not ask for a photograph of an applicant"](https://www.eeoc.gov/prohibited-employment-policiespractices). Someone who wants one can set it, and is warned when their country is the United States or Canada.

This was checked against the [CVs and cover letters](../checklists/applications.md), [settings](../checklists/settings.md), [terminal output](../checklists/terminal-output.md), [dependencies and releases](../checklists/dependencies-and-releases.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Someone who writes no CSS can have a CV in their own colours and fonts, and see it in a second.
- Nobody who is set up has to do anything, so it is not a breaking change. Outside the container, a master CV that has styles prints as it did. One with no styles at all takes the default theme, and the release says so. In it, a CV that asks for Arial or Times prints in a closer font, which can move a line to another page. The release tells people with a container to look at their next draft.
- The package grows by 158 KB. Each font comes with its [licence](https://openfontlicense.org/), which allows this. The package's licence expression gains `OFL-1.1`, as [0024](0024-what-the-container-may-do-and-how-licences-are-stated.md) asks. The fonts get an area in `scripts/areas.toml`, whose standard is [WOFF 2.0](https://www.w3.org/TR/WOFF2/).
- The [threat model](../threat-model.md) gains the settings as a place where an image or a font can be named.
- A theme may be improved later. A change that can move words to another page is named in its release.
- How the themes read in an employer's own system is not known. Four programs that read PDFs stand in for them.
- Configuration gains a section for the ten settings, Reference gains `preview`, and a page about your CV shows the themes.
