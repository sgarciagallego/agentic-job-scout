# Security

## Supported versions

Only the latest release gets security fixes.

## Reporting a vulnerability

Please don't open a public issue. Report it privately from the repository's **Security** tab, with **Report a vulnerability**, and include the steps to reproduce it and what an attacker could do.

## What's in scope

agentic-job-scout runs on your own machine. The parts worth a report are where it handles text it doesn't control or files that are yours:

- **Advert text and web pages.** Adverts are passed to Claude marked as data, not instructions, and the pipeline only fetches `http` and `https` addresses. A way to make an advert change what the pipeline does, or read or write files it shouldn't, is in scope.
- **Your files.** Settings, data and logs are created readable only by you (0700). The API key file, `~/.config/agentic-job-scout/env`, should be `chmod 600`.
- **Outside programs.** The code runs `claude`, `git`, `pdfinfo`, `node`, `systemctl` and `notify-send` with fixed arguments. A way to get text from an advert into one of their command lines is in scope.
