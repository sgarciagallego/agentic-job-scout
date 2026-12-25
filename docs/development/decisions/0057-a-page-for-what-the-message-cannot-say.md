<!-- Diátaxis: explanation -->
# 0057. A page for what the message cannot say

## 🚦 Status

Accepted, 2026-12-25.

## 🧩 Context

Every error message a person can meet had to have an entry in the docs. The entries were rows of one table at the end of the page on running rolecrawl, "Fixing it". It had 296 rows, in no order a reader could see.

- **Most rows repeated the message.** rolecrawl's messages say what to do, as [Terminal output and prompts](../terminal-output.md#errors-and-exit-codes) asks. A row that says so again helps nobody, and has to be kept in step with the code.
- **The rows that help were hard to find.** Someone whose board is empty has no message to search for.
- **A screen reader goes through a table cell by cell.** It cannot jump to a problem, as it can to a heading.
- **Nothing led there.** No command's `--help` named the page. Some messages named a file in `docs/`, which pip, pipx and uv do not install.

Other tools do this:

- clig.dev asks that an error is written for people, and says how to fix it. It also asks for a link to the web docs in the help text ([clig.dev](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md)).
- Diátaxis calls a page that leads the reader through a problem a how-to guide ([Diátaxis](https://diataxis.fr/_sources/how-to-guides.rst.txt)).

## 🎯 Decision

**We will have one page for problems, [Fixing problems](../../troubleshooting.md), ordered by what the person sees.** It opens with four steps that fit any problem. Then come the ten most likely to happen to someone new, each under its own heading. Small tables by area hold the rest.

**An error message says by itself what to do.** It gets an entry on that page only when a person needs more than it can hold, such as steps to find the cause. This replaces the rule that every message has an entry. The rule is in [What every change owes](../documentation.md#what-every-change-owes).

**Every `--help` ends with the page's web address,** between the address of the docs and that of the issues. No message or shipped file names a page of `docs/` by its path alone. A test checks.

**The README stays under 1,000 words without its code blocks.** What a reader needs later is on the page for its area.

We rejected:

- **An entry for every message, in a better order.** The page would still be about 300 entries long, and most would still repeat the program.
- **A code for each error, with a page to look it up.** It suits a tool with thousands of errors. Here, the message has room for the answer.

This was checked against the [documentation](../checklists/documentation.md), [terminal output](../checklists/terminal-output.md), [settings](../checklists/settings.md) and [contributing](../checklists/contributing.md) checklists.

## 📈 Consequences

- A person finds the likeliest problems first, and can go from heading to heading.
- Someone who searches the docs for the words of a message may find nothing. So the message has to be good enough alone, and a review has to ask whether it is.
- The old addresses, `operations.md#fixing-it` and `operations.md#read-a-crash-report`, still open at a line that links to the page.
- `config.toml` gets the web address of each page it names when it is next written. Nobody has to do anything, and nothing breaks.
