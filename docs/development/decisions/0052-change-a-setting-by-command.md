<!-- Diátaxis: explanation -->
# 0052. Change a setting without opening the file

## 🚦 Status

Accepted, 2026-12-24. It changes one rule in [What an option may do](../terminal-output.md#what-an-option-may-do): "Commands have one level."

## 🧩 Context

rolecrawl has 74 settings, and 26 of them are lists. To change one, you find `config.toml`, find the line, and write TOML with the right quotes and brackets. Someone who has never seen the format can break the file by leaving out one quotation mark. The parts exist to do better: `settings.check` tests a value, `answers.py` reads what people type, and `files.set_toml` changes one line and keeps the comments.

`git config`, `gh config` and `npm config` each have second words, such as `get` and `set`. git first had none, and guessed from the number of arguments whether to read or to write. It gave that up in version 2.46. Its reason was that the old form "makes for a confusing interface" and is "comparatively easy to get wrong" ([the change](https://github.com/git/git/commit/14970509c6)).

[Terminal output and prompts](../terminal-output.md) says that "Commands have one level", as a second "would need its words to match across every command".

## 🎯 Decision

We will add `config`, the one command with second words:

| Command | Does |
|---|---|
| `config` | Shows what you have set, in plain words |
| `config list [<word>]` | Lists the settings whose name or description has the word, or all of them |
| `config get <name>` | Prints one value alone, for a script |
| `config set <name> <value>` | Changes it, and prints the old value with the command that brings it back |
| `config add <name> <value>` | Puts one thing on a list |
| `config remove <name> <value>` | Takes one thing off a list |
| `config unset <name>` | Goes back to the default |

**`config set` reads a value as `init` does,** with the same code, so `65k` means 65000 in both. A change that would bring in a mistake is refused, with a value that works. A mistake that was there before stops nothing, so `config set` can put one right.

**Some settings are only for the file.** These are the lists whose entries have several parts, such as `watchlist`. `config` shows them, and says where they are in the file. The AI is changed with `ai` ([0049](0049-any-ai-can-do-the-work.md)), which tries it first. A setting that every setup needs cannot be unset.

**A secret is never accepted or shown.** A command line stays in the shell's history. So a key is refused, and the message says where keys go. The settings that act as a password, `notify_url` and `heartbeat_url`, are for the file too, and `config` shows them as "set, hidden".

**The rule keeps its reason.** The words match because only `config` has any, and they are the ones git, `gh` and npm use. The page names `config` as the exception.

We rejected:

- **`config <name> <value>`,** the form that git gave up.
- **One option for each setting on `init`.** That is 74 options, and a list still has to be typed again in full.
- **Opening the file in an editor.** Whoever wants the file can open it, and `config` prints its address.

This was checked against the [settings](../checklists/settings.md), [terminal output](../checklists/terminal-output.md), [personal data](../checklists/personal-data.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- A message can end with the exact command that puts something right, such as `rolecrawl config remove title_exclude junior`.
- `config.toml` stays the one place where settings live. Its comments survive, except one inside a list that is changed. Editing it by hand works as before, so nobody has to do anything, and it is not a breaking change.
- `config set` writes to the file the person edits. So it changes a line in place, keeps the last version as a backup, and stops when the file is not valid TOML.
- The watcher reads `config.toml` again when it changes, so nothing has to be restarted. After a change to `run_days` or `run_times`, the message says to run `rolecrawl schedule`, as the system holds its own copy of them.
- Reference gains the command, and Configuration opens with it.
