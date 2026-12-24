<!-- Diátaxis: explanation -->
# 0003. The command line follows clig.dev

## 🚦 Status

Accepted, 2026-12-22. Changed in part by [0031](0031-a-short-form-for-each-option.md), which gives every option but the `--no-…` ones a letter, where clig.dev keeps letters for the common ones. Also by [0051](0051-status-doctor-and-why.md), which gives `status` a `--json`.

## 🧩 Context

A command prints two kinds of text: its result, and messages about getting there. When both go to stdout, a script cannot read one without the other. The command line also needs one standard, so that each question about help, options, errors or colour has an answer that users already know.

The [Command Line Interface Guidelines](https://clig.dev/) are such a standard. They say "Send messaging to `stderr`" and keep stdout for "the primary output for your command" ([clig.dev](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md)). Established tools split their streams this way. `git` writes progress to stderr and data to stdout. `docker pull` and `curl` write progress to stderr, and `jq` writes only results to stdout.

What is captured without anyone watching must stay captured. systemd, cron, the watcher and `docker logs` each keep both streams.

## 🎯 Decision

We will follow clig.dev for the whole command line.

- **stdout carries a command's result and nothing else.** stderr carries everything about getting there: progress, questions, warnings and errors.
- **`ui.py` writes to stderr,** except inside `with ui.result():` and through `ui.out`.
- **`-q` or `--quiet` hides progress and hints.** Warnings, errors and results still show.

[Terminal output and prompts](../terminal-output.md) holds the rules, and [Reference](../../reference.md) what each command prints on each stream.

We decided against these parts of clig.dev:

- **Man pages.** A tool that makes them is a dependency, and a copy kept by hand drifts. `--help` and the docs say the same.
- **A pager.** No command prints more than a screen or two for a person to read.
- **`--plain` and `--json`.** Each would be a new option, so it needs its own change. No script is known to need them.
- **`DEBUG`.** Other tools read it in their own ways, so the variable is `ROLECRAWL_DEBUG`.
- **`--dry-run` on `restore`, `draft`, `research` and `schedule`.** Each is a small request that the user made by name.
- **Secrets only from files.** Anthropic's library and Claude Code read the API key from the environment, and a container is set up that way.
- **A single binary.** rolecrawl needs Python anyway.

`run --dry-run` is another exception. It reviews for real and reports on stderr, while `run --no-review` is the preview on stdout.

This was checked against the [terminal output](../checklists/terminal-output.md), [documentation](../checklists/documentation.md) and [settings](../checklists/settings.md) checklists.

## 📈 Consequences

- A result can be piped or saved on its own.
- Moving messages to stderr breaks scripts that read them from stdout, so it needs a major version. A script that wants both streams together uses `2>&1`.
- The logs lose nothing, because everything that runs unattended captures both streams. Lines are also in order there.
- Each new command must decide what its result is, and wrap it in `ui.result()`. The [terminal output checklist](../checklists/terminal-output.md) asks for it.
