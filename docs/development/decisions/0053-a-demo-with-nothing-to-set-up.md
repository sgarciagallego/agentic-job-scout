<!-- Diátaxis: explanation -->
# 0053. A demo with nothing to set up

## 🚦 Status

Accepted, 2026-12-24. Changed in part by [0058](0058-a-recording-at-the-top-of-the-readme.md), which puts a recording in the README where a still picture was.

## 🧩 Context

Someone deciding whether to use rolecrawl has nothing to look at. The tutorial is the nearest thing. It needs a clone, seven steps and about fifteen minutes, works on Linux and macOS only, and stops before any advert is rated. Its adverts are in `tests/`, so an installed rolecrawl does not have them.

Nielsen Norman Group praises a product whose empty screen offers "populating demo data into the application to use for safe exploration" ([empty states](https://www.nngroup.com/articles/empty-state-interface-design/)). It also warns that "Tutorials interrupt users, don't necessarily improve task performance, and are quickly forgotten" ([onboarding tutorials](https://www.nngroup.com/articles/onboarding-tutorials/)). A demo that shows a result, and teaches nothing, fits both.

## 🎯 Decision

**We will add `demo`, which takes an invented person and a handful of invented adverts through the whole pipeline.** It prints each step, leaves a board and a drafted application in `~/rolecrawl-demo`, and ends with the two commands that set up the real thing. With uv, `uvx rolecrawl demo` runs it with nothing installed.

- **It is the real code.** The rules, the notes and the board come from the same functions as in a run. Only the ratings, the research and the drafts are saved ones, and it says so.
- **It downloads nothing, asks no AI** and never reads your settings or data. So it works before a setup, and beside one.
- **It writes to one folder.** Obsidian has to open that folder, so it is neither temporary nor hidden. When it exists already, `demo` stops and says so. `--folder` names another.
- **The CV and the letter are printed as PDFs when there is a browser to print them.** Without one, the pages are there as HTML, and it says what is missing.
- **Every person, company and address in it is invented,** at `.example` addresses. A rating of a real employer's advert has no place in a demo.

The [tutorial](../../tutorial.md) stays a tutorial, and is rewritten around the demo. The reader runs it, opens the board, moves a card and reads why each advert was kept or left out.

We rejected a recorded video or an animated picture as the main route. It goes out of date in silence, a screen reader cannot read it, and nobody can click on it. A still picture of the board in the README does the first part of the job.

This was checked against the [terminal output](../checklists/terminal-output.md), [vault writes](../checklists/vault-writes.md), [CVs and cover letters](../checklists/applications.md), [personal data](../checklists/personal-data.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- A test runs the demo, so a change to the pipeline that breaks it fails.
- The package grows by the adverts, verdicts and one application. A change to a verdict's shape has to change the saved ones too.
- The demo shows a good day. Its last lines say that real ratings depend on your evidence and on the AI you choose.
- The tutorial works on Windows too, and no longer needs a clone.
- Nobody has to do anything, so it is not a breaking change.
