<!-- Diátaxis: explanation -->
# 0047. A mark for rolecrawl

## 🚦 Status

Accepted, 2026-12-24. Changed in part by two notes. The README opens with the wordmark, in HTML: [0060](0060-the-look-of-the-readme-and-the-guides.md). The drawing is now a heron: [0061](0061-the-mark-is-a-heron.md).

## 🧩 Context

rolecrawl has a mark: a pointer, the gun dog that finds the bird, then stops and lets you decide. It is one drawing in one colour, blaze orange `#E04B00`. Nothing that people see shows it. A link to the repository shows GitHub's own card, with the owner's photograph. A desktop alert has no picture.

What each place allows limits the choice:

- **GitHub's README** takes a relative Markdown image, and [recommends relative links](https://docs.github.com/api/article/body?pathname=/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax). It wraps the image in a link, so the image needs alt text to give that link a name.
- **PyPI** shows the README. Its [cleaner](https://github.com/pypa/readme_renderer/blob/main/readme_renderer/clean.py) removes `<source>`, so a second picture for dark mode is lost. `setup.py` gives a Markdown image a full address, and leaves an HTML one alone ([decision 0025](0025-readme-links-that-open-on-pypi.md)).
- **The container registry** shows the repository's README too. The [image labels](https://raw.githubusercontent.com/opencontainers/image-spec/main/annotations.md) have no key for a picture.
- **The repository's link card** is a [PNG, JPG or GIF under 1 MB](https://docs.github.com/api/article/body?pathname=/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/customizing-your-repositorys-social-media-preview), best at 1280 by 640 pixels. Only a person can upload it: the API has no field for it.
- **`notify-send`** takes an icon with `-i`. The [notification specification](https://specifications.freedesktop.org/notification/latest/icons-and-images.html) asks for a `file://` address or a name from an icon theme. The code of [Plasma](https://github.com/KDE/plasma-workspace/blob/master/libnotificationmanager/notification.cpp), [GNOME Shell](https://github.com/GNOME/gnome-shell/blob/main/js/ui/notificationDaemon.js), [dunst](https://github.com/dunst-project/dunst/blob/master/src/icon.c) and [mako](https://github.com/emersion/mako/blob/master/icon.c) reads a `file://` address. Only Plasma was tried. `osascript` on macOS has [no such option](https://developer.apple.com/library/archive/documentation/LanguagesUtilities/Conceptual/MacAutomationScriptingGuide/DisplayNotifications.html).

Of 28 established open source tools, most of them written in Python, 19 open their README with a mark. Most use one SVG for both themes and keep it in the docs folder, and `logo.svg` is the commonest name. 13 have their own link card. None of the READMEs states rules for the use of its mark.

The orange has a contrast of 4.1 to 1 on white and 4.7 to 1 on GitHub's dark page. On GNOME's dark alerts it falls to about 2 to 1. WCAG 2.2 asks for 3 to 1 for a graphic, and leaves logos out ([Understanding 1.4.11](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html)). We hold the mark to 3 to 1 all the same.

## 🎯 Decision

We will show the mark where someone meets rolecrawl and has to recognise it:

- **The README** opens with `docs/images/logo.svg`, as a Markdown image with alt text. PyPI and the registry then show it with no work of their own.
- **Desktop alerts on Linux** give `notify-send` the `file://` address of `src/rolecrawl/images/icon.svg`. It is a white dog on an orange square, which stays clear on any theme. The alert from `rolecrawl-failed.service` shows it too.
- **The link card** is `docs/images/social-preview.svg`, with the name as outlines. The maintainer turns it into a PNG with a stated command and uploads it.

The dog is drawn once. A test checks that all three files hold the same path and the same orange. [Documentation](../documentation.md#the-mark) says where the files are and how to change them. [Commits, releases and CI](../releases-and-ci.md#what-a-release-publishes) holds the upload step.

We rejected:

- **A mark in the vault, a CV or a letter.** Those belong to the user.
- **A tab icon for the documents page.** A browser would show it on the tab of the user's own CV.
- **Icons for ntfy and Home Assistant.** Each phone would fetch a picture from a public address, which could then never move.
- **A banner in the terminal.** It would be noise in a script or a log.
- **A PNG in the repository.** It could drift from the SVG, and nothing reads it there.
- **Rules for how others may use the mark.** `LICENCE` covers the files, and other projects manage without.

This is an Ask change: it adds a package data pattern and paths in `scripts/areas.toml`. It was checked against these checklists: [code](../checklists/code.md), [personal data](../checklists/personal-data.md), [board](../checklists/board.md), [dependencies and releases](../checklists/dependencies-and-releases.md), [terminal output](../checklists/terminal-output.md), [documentation](../checklists/documentation.md) and [contributing](../checklists/contributing.md).

## 📈 Consequences

- The README, PyPI, the registry, the link card and Linux alerts look like one tool.
- Nothing breaks, and a user has nothing to do. An installed failure alert gains the icon when `./rolecrawl schedule` is next run.
- If the icon file is missing, the alert shows as it did before.
- Three small SVG files need upkeep. A change to the drawing means changing all three, and uploading the link card again.
- The link card no longer shows the description or the counts of stars and issues. Chat programs show the description beside it. Links to releases, issues and pull requests keep GitHub's card.
- Alerts on macOS stay without the mark.
- [Alerts](../../alerts.md) and the table of differences between systems in [Reference](../../reference.md#linux-macos-and-windows) say where the mark shows. [Sources](../sources.md) and [Standards](../standards.md) gain the notification specification, SVG 1.1 and the contrast rule for graphics.
