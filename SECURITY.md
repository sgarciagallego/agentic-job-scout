# Security

## Supported versions

Only the latest release gets security fixes.

## Reporting a vulnerability

Please report it privately, never in a public issue. Use the repository's **Security** tab, with **Report a vulnerability**. Include the steps to reproduce it and what an attacker could do.

| What happens | When |
|---|---|
| You get a reply saying the report was received | Within 7 days |
| You hear whether it's accepted, and the plan | Within 14 days |
| A fix is released for an accepted report | Within 30 days for a serious one, or sooner; the report says if it needs longer |
| The advisory is published, crediting you if you'd like | When the fix is released |

## What's in scope

rolecrawl runs on your own machine or server. The parts worth a report are where it handles text it does not control, or secrets and files that are yours.

| Area | What protects it | In scope |
|---|---|---|
| Advert text and web pages | Passed to Claude marked as data, not instructions. The review, the research and drafting put an advert in a block it cannot close, by escaping any tag in it that would. Text you give `./rolecrawl add` with `--text` is treated the same way. Only `http` and `https` addresses are fetched, and only from public addresses, checked when connecting and after every redirect. A job board's name from the registry or an advert's address is used only if that platform could have it. So its address stays on the platform's own site. An answer over 50 MB is cut off | A way for an advert or a page to change what the pipeline does, or read or write files outside its own. A fetch that reaches a private, local or other non-public address |
| Drafted CVs and cover letters | A draft is shaped by advert text, so it's treated as untrusted (`render.py`). Scripts, frames, objects, forms, event attributes and `javascript:` links are removed from a tailored CV when it's saved. They're removed again from any draft when it's printed. When printed, its fonts and images are embedded in the page, and a Content Security Policy lets it run nothing and load nothing at all. The documents server sends each draft's HTML with a policy that lets it run no script, send no form and load nothing from another site. The page with your private values filled in exists only for one print. It sits in a temporary folder readable by you alone, and is never served or put on a command line | A draft that runs a script, or gets a local file or a secret into a PDF. A private value readable by another user while a PDF is made |
| Company research | Claude may search and read the web, and reads pages as data. LinkedIn, Indeed, Glassdoor and Levels.fyi are blocked. The research before an application runs in two steps. rolecrawl sends the step that may search and read the web the advert, its link and the employer's name, and nothing about you. On the `claude-code` backend, Claude Code's own context is turned off, as the next row says. The step that reads your evidence and your own words has no tools | A page that gets research to send your data somewhere, or to fetch a blocked site. Anything about you reaching the step with web tools, or any tool reaching the step with your evidence |
| What Claude Code is given | On the `claude-code` backend, each `claude -p` starts in a new, empty folder readable by you alone, removed when the call ends. On Windows that folder is inside your profile, so your home folder is above it. Your instruction files there are kept out all the same. Your CLAUDE.md and AGENTS.md files, Claude's memory, your Claude Code settings, hooks, skills, plugins and MCP servers are turned off for it. So is reading a file an advert names with `@`. Sign-in is unchanged. On a claude.ai sign-in, Claude Code still adds your account's email address to every call, research that reads the web included. The `api` backend sends no such block | A call that carries your own instructions, memory or files to Claude, or that runs your hooks or plugins |
| Secrets | The API key or subscription token is read from the environment. Every command, and the scheduled services, load it from the `env` file in your settings folder. Private values for PDFs are in `secrets_file`. Keep both readable by you alone. On Linux and macOS that is `chmod 600`. On Windows, keep them in your own profile, never in a shared or synced folder. Neither is ever written to notes, logs or alerts | A secret that reaches a note, a log, an alert, a command line, or a PDF it was not meant for |
| Your notes | In your vault, the pipeline writes only to the tracker's folder and two Obsidian files: `.obsidian/snippets/job-tracker.css` and `.obsidian/types.json`. Setup and `./rolecrawl tracker` write those two. Setup also copies its templates to the paths your settings give. `./rolecrawl migrate --apply` and setup's conversion of older role notes also update links to role notes in other notes across the vault. It writes each new note once, and changes one property at a time. Images, embedded notes, HTML, non-web links and plugin code in text from an advert or from Claude are written as plain text. So opening a note loads and runs nothing. A card you add you add on the board starts a fetch and Claude's review. Its advert link follows the same rules as any fetch. Its text is passed to Claude as data. Only fixed words, and a link to the role whose folder name has had unsafe characters removed, are written back into it. With `documents_dir` set, drafts go there instead | A write anywhere else, or one that loses what you wrote. A card you add that gets rolecrawl to fetch a non-public address, or to write text from an advert or from Claude into its properties |
| Your files | The data, state and cache folders, logs included, are created readable only by you (0700). The settings folder and the vault's folders are created with your usual permissions | Data, state or logs created readable by others |
| Outside programs | `claude`, `git`, `pdfinfo`, `pdftotext`, `node`, `systemctl`, `launchctl`, `schtasks`, `notify-send`, `osascript` and the browser are run with fixed arguments, never through a shell. The browser and poppler's tools are started by the full path `shutil.which` finds. On macOS, `osascript` runs a fixed script that reads an alert's title and message from its arguments | Text from an advert reaching one of their command lines |
| The documents server | It ships bound to this machine only (`127.0.0.1`), read-only, with no listing outside its folder | Anything it serves beyond the documents folder |

Out of scope: what Claude writes, judged as writing; and a site's own robots.txt or terms changing, which is a bug, not a vulnerability.
