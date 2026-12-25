<!-- Diátaxis: reference -->
# Checklist: the board, notes and alerts

Use this for any change to what someone sees outside the terminal. That is the board, a role's notes, `Status.md`, a run note, an alert or the CSV file. How a note is written is in the [vault checklist](vault-writes.md). What a command prints is in the [terminal checklist](terminal-output.md), and a CV's PDF in the [CV checklist](applications.md). The sources are listed in [Sources](../sources.md#usability-and-accessibility).

<a id="easy-to-use"></a>

## 🧭 Easy to use

- [ ] **It shows what is going on.** Work that has started, waits or has failed shows on the card or its note, without opening a log.
  Source: Nielsen, 1: "The design should always keep users informed about what is going on, through appropriate feedback within a reasonable amount of time" ([Nielsen Norman Group](https://www.nngroup.com/articles/ten-usability-heuristics/)).
- [ ] **It uses the words a job seeker uses,** and the same word for a thing everywhere. The name comes from `names.py`.
  Source: Nielsen, 2 and 4: "Users should not have to wonder whether different words, situations, or actions mean the same thing" ([Nielsen Norman Group](https://www.nngroup.com/articles/ten-usability-heuristics/)).
- [ ] **There is a way back.** What a moved card starts can be stopped or undone, and [The board and its notes](../../board-reference.md#statuses) says how.
  Source: Nielsen, 3: 'They need a clearly marked "emergency exit" to leave the unwanted action without having to go through an extended process' ([Nielsen Norman Group](https://www.nngroup.com/articles/ten-usability-heuristics/)).
- [ ] **What is needed to act is there:** the link, the reason or the next step. Nobody has to remember it from another note.
  Source: Nielsen, 6: "The user should not have to remember information from one part of the interface to another" ([Nielsen Norman Group](https://www.nngroup.com/articles/ten-usability-heuristics/)).
- [ ] **Everything shown helps someone decide or act.** A new field, column or line earns its place, or is left out.
  Source: Nielsen, 8: "Interfaces should not contain information that is irrelevant or rarely needed" ([Nielsen Norman Group](https://www.nngroup.com/articles/ten-usability-heuristics/)).
- [ ] **A failure says what went wrong and what to do,** in plain words, where the person is looking.
  Source: Nielsen, 9: "Error messages should be expressed in plain language (no error codes), precisely indicate the problem, and constructively suggest a solution" ([Nielsen Norman Group](https://www.nngroup.com/articles/ten-usability-heuristics/)).
- [ ] **An alert is sent only when someone has something to do or to decide, and fits a phone's lock screen.** Its title says what happened, in 48 characters at most, with "rolecrawl: ". Its message says why, then one next step, in 200 at most. When nothing is needed, it says that rolecrawl goes on by itself. What it leaves out is in a note, `Status.md` or a log. It belongs to one of the kinds in `notify_about`. It holds no personal details ([personal data checklist](personal-data.md#in-the-code)).
  Source: project rule, [Alerts](../../alerts.md) and [decision 0054](../decisions/0054-alerts-for-good-news.md); "The notification should be understandable from the title alone" ([GNOME](https://developer.gnome.org/hig/patterns/feedback/notifications.html)); "no more than 48 characters (in English)" and "no more than 200 characters (in English)" ([Microsoft](https://learn.microsoft.com/en-us/windows/win32/uxguide/mess-notif)); "All error messages must be actionable" ([KDE](https://develop.kde.org/hig/status_changes/)). Apple advises against telling people what to do: [decision 0059](../decisions/0059-short-alerts-with-the-next-step.md) says why this departs from it.

<a id="accessibility"></a>

## 👀 Accessibility

WCAG is written for web pages. W3C's WCAG2ICT says how each rule applies to documents and software ([WCAG2ICT](https://www.w3.org/TR/wcag2ict-22/)).

- [ ] **Colour never carries meaning alone.** A badge has its word, and an emoji or symbol has text beside it.
  Source: WCAG 2.2, 1.4.1: "Color is not used as the only visual means of conveying information" ([WCAG 2.2 data](https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json)).
- [ ] **A new colour in `job-tracker.css` comes from Obsidian's variables,** so it follows the reader's theme. Its text is measured in the default light and dark themes, and has a contrast of 4.5 to 1 or more.
  Source: WCAG 2.2, 1.4.3: "The visual presentation of text and images of text has a contrast ratio of at least 4.5:1" ([WCAG 2.2 data](https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json)).
- [ ] **A note's structure is real Markdown:** `##` headings in order, lists and tables, never bold text that stands in for a heading.
  Source: WCAG 2.2, 1.3.1: "Information, structure, and relationships conveyed through presentation can be programmatically determined or are available in text" ([WCAG 2.2 data](https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json)).
- [ ] **A link's words and a field's label say what they are for.**
  Source: WCAG 2.2, 2.4.4 Link Purpose and 2.4.6: "Headings and labels describe topic or purpose" ([WCAG 2.2 data](https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json)).
