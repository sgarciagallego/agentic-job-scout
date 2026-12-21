# Security

## Supported versions

Only the latest release gets security fixes.

## Reporting a vulnerability

Please don't open a public issue. Report it privately from the repository's **Security** tab, with **Report a vulnerability**, and include the steps to reproduce it and what an attacker could do.

| What happens | When |
|---|---|
| You get a reply saying the report was received | Within 7 days |
| You hear whether it's accepted, and the plan | Within 14 days |
| A fix is released for an accepted report | Within 30 days for a serious one, or sooner; the report says if it needs longer |
| The advisory is published, crediting you if you'd like | When the fix is released |

## What's in scope

rolecrawl runs on your own machine or server. The parts worth a report are where it handles text it doesn't control, or secrets and files that are yours.

| Area | What protects it | In scope |
|---|---|---|
| Advert text and web pages | Passed to Claude marked as data, not instructions. Only `http` and `https` addresses are fetched | A way for an advert or a page to change what the pipeline does, or read or write files it shouldn't |
| Drafted CVs and cover letters | A draft is shaped by advert text, so it's treated as untrusted (`render.py`). Scripts, frames, objects, forms, event attributes and `javascript:` links are removed from a tailored CV when it's saved, and again from any draft when it's printed. When printed, its fonts and images are embedded in the page, and a Content Security Policy lets it run nothing and load nothing at all. The documents server sends a policy with each draft's HTML that lets it run no script, send no form and load nothing from another site. The page with your private values filled in exists only in a temporary folder readable by you alone, for one print, and is never served or put on a command line | A draft that runs a script, or gets a local file or a secret into a PDF; a private value readable by another user while a PDF is made |
| Company research | Claude may search and read the web, and reads pages as data. LinkedIn, Indeed and Glassdoor are blocked | A page that gets research to send your data somewhere, or to fetch a blocked site |
| Secrets | The API key or subscription token is read from the environment or `~/.config/rolecrawl/env`. Private values for PDFs are in `secrets_file`. Both should be readable by you alone (`chmod 600`) and are never written to notes, logs or alerts | A secret that reaches a note, a log, an alert, a PDF it wasn't meant for, or a command line |
| Your notes | The pipeline writes only to the tracker's folder in your vault, writes each new note once, and changes one property at a time | A write outside the tracker's folder, or one that loses what you wrote |
| Your files | Settings, data and logs are created readable only by you (0700) | Files created readable by others |
| Outside programs | `claude`, `git`, `pdfinfo`, `node`, `systemctl`, `notify-send` and the browser are run with fixed arguments, never through a shell | Text from an advert reaching one of their command lines |
| The documents server | It ships bound to this machine only (`127.0.0.1`), read-only, with no listing outside its folder | Anything it serves beyond the documents folder |

Out of scope: what Claude writes, judged as writing; and a site's own robots.txt or terms changing, which is a bug, not a vulnerability.
