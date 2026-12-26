<!-- Diátaxis: reference -->
# Calls to an AI

For contributors: how a call to the AI is counted, paused and stopped, and what a program such as Claude Code is given. [How it works](../how-it-works.md) is the short version, for users. [Adding an AI](adding-an-ai.md) says how to add one.

<a id="spend"></a>

## 💰 Spend

Each call to an AI counts towards the day's limit, `max_calls_per_day`, whichever AI it is. A review, a light research, each of the two steps of a deep research, a letter and a CV each count one. A letter or CV sent back for [a tool's years](decisions/0068-a-new-draft-is-asked-again-for-a-tools-years.md) counts one more. So does [the separate reading of a letter](drafting.md#what-only-a-new-draft-is-checked-for). So does the [short question](#when-the-ai-is-out-of-reach) that ends a pause, once for each model that answers. A call counts once, however many requests it makes inside. Only [a second try](pipeline.md#when-a-review-fails), after an answer without the form that was asked for, counts as one more. A call is counted just before it is sent, in `usage.json` in your state folder. A call refused first, by `monthly_budget` or a missing key, is not counted. Nor is a question that is too long for the AI. The same goes for a call the AI refuses before doing any work: signed out, your plan's limit, no credit, or no `claude` command. So an outage never uses up the day.

A day is the local calendar day. Once the day's count reaches the limit, every further call is refused until midnight. The limit is there to stop a fault, a loop or a flood of cards from using up your plan. On a plan, such as Claude's or ChatGPT's, nothing else stops calls but the plan's own limits. You share those with everything else you use that AI for.

There is one count for everything. So a flood of cards can use up the day, and then your own drafts and the next run stop until midnight too.

- A run that reaches it while reviewing keeps what was reviewed, then stops with the message, as below.
- A run that reaches it during company research has already reviewed every advert. It finishes, and writes the new roles without research. The run note and `Status.md` say why the research stopped. Each role is researched in depth when you draft it.
- The watcher puts the card back and pauses drafting and adding until midnight, with one alert. A watcher started at the limit waits until midnight too, with no alert. Raise the limit, and it starts again at its next look.
- `rolecrawl add` lists the remaining links as `skipped`.

A full run makes about 110 calls and a draft at most 20, without second tries. So the default of 400 leaves room for an ordinary day. `usage.json` keeps the days of the current month only.

If the state lock stays busy, a call goes ahead uncounted and is added to the next count. After three such calls, calls stop until one can be counted.

On Claude Code, each research call also stops after 50 turns. That is a brake on a call that loops, well above what a research needs. A research that reaches it fails on its own, like any failed call.

<a id="what-the-api-costs"></a>

**What Claude costs with a key.** These are estimates, not bills. They use Sonnet 5.5, the model rolecrawl picks, and [Anthropic's prices](https://platform.claude.com/docs/en/about-claude/pricing) of 22 December 2026. The amounts of text come from the prompts rolecrawl ships. An advert was taken as 5,000 to 14,000 characters, and the evidence as about 8,000. The biggest unknown is how much Claude thinks before it answers.

| Work | About, in US dollars |
|---|---|
| One review | 0.01 to 0.05 |
| Light research on one new role, up to 10 web searches | 0.10 to 0.40 |
| A first full run: 100 reviews and 10 roles researched | 2 to 9 |
| One draft, with its research | 0.50 to 2 |

For another AI, see [Choosing an AI](../choosing-an-ai.md). A later run reviews only new adverts, so it costs less. Start with `monthly_budget = 20`. That covers a first run and some days after it, and a wrong estimate costs you no more than about that. Then set it from what `./rolecrawl status` shows. [Spend on a server](../server-extras.md#what-it-costs) has the steps to measure your own cost.

With an AI paid by use, every answer's token counts are also priced from `data/models.toml`. They're added to `usage.json`, by month. A model that is not in that file is counted at the price of its maker's dearest one. When a call fails and the AI never says what it cost, its question is counted, as the least it can have cost. The log then says that the month's total may be short. Three things about money or use stop a run cleanly, instead of failing one advert at a time:

- The day's count of calls reaches `max_calls_per_day`, whichever AI does the work. Every further call is refused until midnight.
- The month's total reaches `monthly_budget`. Every further call is refused until next month.
- The AI answers that the account is out of credit, or that a limit on use or spending is reached.

So does anything else that would fail every advert, such as a sign-in that ran out or a computer that is offline. A mistake in your own copy of the prices stops a run before it asks the AI anything.

A run stopped this way while reviewing starts no other review, and waits for those under way. It adds the roles found so far and remembers only the adverts it reviewed. Then it stops, says how many were reviewed, and sends the alert. The next run reviews the rest.

A run that is killed, or stopped with Ctrl+C, keeps the reviews it has finished. Each is saved as it comes, in `rated.jsonl` in your state folder. The next run uses one again only where it would ask the very same question: the same rules, evidence, advert, AI and model. A run that ends removes the ones it used, and any other goes after 14 days.

Reviews still under way when a run is killed are paid for again. So is company research for roles that were not on the board yet.

`./rolecrawl status` shows what this month has cost so far. `Status.md` shows it too, as it was when the note was last written.

The total is this program's own count. Set a spend limit on the site of your AI's maker as well, such as the Claude Console. That also covers anything else using the key. The prices in `data/models.toml` are a copy, dated in the file. A model with no price there is counted at the price of the dearest one, so a budget stops early and never late. The log says so once. Put a price that moved in your own copy ([Customising](../customising.md#your-own-prices)).

When Claude declines a question asked with a key, another Claude model can answer it in the same call. Both are paid for, and each is counted at its own price.

<a id="when-claude-is-out-of-reach"></a>
<a id="when-the-ai-is-out-of-reach"></a>

## 📵 When the AI is out of reach

The AI is out of reach when no call would work, whatever it asked. You are signed out, a limit is reached, the account has no credit, the model does not exist or the computer is offline. A usage limit can last for days, and an account that is signed out stays so until you sign in. The first card that meets such a stop goes back to its column, and one alert says why. That kind of work then pauses for 30 minutes. For the day's limit of calls, all of it pauses until midnight.

Drafting, adding and researching a company again pause apart, as each asks its own models. A plan can have a limit for one family of models, as Claude's do. So with Opus at its limit, a card you add is still reviewed by Sonnet.

| Work | The settings that name its models |
|---|---|
| Drafting | `draft_model` and, to check the letter, `review_model`. With another AI in `draft_provider`, that AI's model does both |
| The research before a draft, for a role that has none | `research_model`. While it is out of reach, roles that are researched already are still drafted |
| Adding a card | `review_model` |
| Researching a company again | `research_model` |

If a card needs the AI after the pause, the watcher first asks each of those models one short question, which holds nothing of yours. A long draft does not hold up the question for adding. The card moves once they have all answered. If one refuses, there is another pause. No note changes meanwhile, but for `Status.md`, which gives the reason. You get another alert only if the reason changes, if the AI has worked in between, or if the watcher was started again.

<a id="what-claude-code-is-given"></a>

## 🤖 What Claude Code is given

Left alone, `claude -p` adds your own Claude Code setup to every request. That would include your CLAUDE.md files and Claude's memory of you. Giving it a system prompt of rolecrawl's own does not stop that. rolecrawl turns that off for every call it makes, the review, research and drafts alike:

| Left out | How |
|---|---|
| The folder rolecrawl started in, and every folder above it, as Claude Code reads instruction files from all of them | Each call starts in a new, empty folder in the system's temporary folder, readable by you alone. The folder is removed when the call ends. On Windows, and wherever `TMPDIR` is inside your home folder, your home folder is above it. The next row still keeps your instruction files there out |
| Your CLAUDE.md, AGENTS.md and rule files, and Claude's memory of you | `CLAUDE_CODE_DISABLE_CLAUDE_MDS` and `CLAUDE_CODE_DISABLE_AUTO_MEMORY`, and only managed instruction files allowed |
| Your Claude Code settings, with their hooks, plugins, output style and synced skills | `--setting-sources project`, where the project is the empty folder |
| The state of a git repository, and Claude Code's instructions for using git | `CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS`, and a folder outside any repository |
| A file named with `@` in the prompt, such as in an advert | `CLAUDE_CODE_DISABLE_ATTACHMENTS`: the `@` and the path stay plain text |
| Hooks, skills, MCP servers and claude.ai connectors | `--settings` with hooks and connectors off, `--disable-slash-commands` and `--strict-mcp-config` |

Your sign-in is unchanged: your login, or `CLAUDE_CODE_OAUTH_TOKEN` in the environment. rolecrawl never passes it `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN`, whatever set them, nor a gateway address while either is set ([The key file](../files.md#the-key-file)). A cloud provider set up in your environment still applies. A credential kept in your Claude Code user settings (`~/.claude/settings.json`) is not read. Settings your organisation manages still apply. A personal plan has none.

Claude Code still adds its own instructions, its tool descriptions, the empty folder's path, and your platform, shell and OS version. On a claude.ai sign-in, it also adds your account's email address to every call, research that reads the web included. No documented setting removes it without signing you out. The Anthropic API is sent only the request rolecrawl builds, with no such block. [Decision 0011](decisions/0011-claude-code-carries-only-what-rolecrawl-sends.md) gives the sources.

### The folder that each call gets

With Claude Code or Codex, each call also gets a folder of its own for as long as it runs. It is `rolecrawl-ai-<random>` in the system's temporary folder (`TMPDIR`, or `/tmp`), readable by you alone. rolecrawl puts nothing in it, but for an empty file named `in-use` on Windows. It removes the folder when the call ends, even when it ran out of time. One that a killed rolecrawl left is removed by the next command. On Windows the temporary folder is `%TEMP%`, which is inside your profile. Python 3.12.4 and later make the folder readable by you alone there too.

For Codex, it also holds the call's instructions and what Codex saves while it works, until the call ends.

### How the key file is read

| Rule | What it means |
|---|---|
| One `NAME=value` a line | Blank lines and lines starting with `#` are skipped. One pair of matching quotes around a value is removed. When a name is there twice, the later line wins. Save it as UTF-8 |
| Keep values plain | The format is part of systemd's `EnvironmentFile`, and the systemd services read the file by systemd's own rules. systemd also joins quotes inside a value, reads a backslash as an escape and continues a line that ends in one. rolecrawl does none of these, so a value with a quote or a backslash inside can differ between the two |
| These names only | The keys of the AIs in [Choosing an AI](../choosing-an-ai.md#the-ais-one-by-one), `ANTHROPIC_AUTH_TOKEN` and `CLAUDE_CODE_OAUTH_TOKEN`. rolecrawl skips any other name, with a warning that gives the line's number. So the file cannot change `PATH` or a proxy for a command. The systemd services read the file themselves, and still load every name in it |
| Your environment wins | A variable you exported is never replaced by the file. One that systemd loaded from the file is, in the watcher, once you change the file |
| Read at the start | A command that is running keeps the key it started with. The watcher reads the file again a few seconds after you save it, once the drafts in progress end |
| The services name one file | `./rolecrawl schedule` writes the key file's path into the systemd services. After moving your settings folder, run it again |
| Read as data | No shell reads it, so `$(...)`, `$VAR` and `export` mean nothing there |
| Kept private | On Linux and macOS, a file other users can read gives a warning: run `chmod 600` on it. Windows has no such mode: keep the file in your own settings folder, never in a shared or synced one |

### Which account Claude Code uses

rolecrawl never passes `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` to Claude Code, whatever set them. Claude Code would use either ahead of your plan, and bill that account: "In non-interactive mode (`-p`), the key is always used when present" ([Claude Code](https://code.claude.com/docs/en/authentication.md#authentication-precedence)). While either is set, rolecrawl also leaves out `ANTHROPIC_BASE_URL` and `ANTHROPIC_CUSTOM_HEADERS`. Without the token, Claude Code would send your own sign-in to that gateway ([Claude Code](https://code.claude.com/docs/en/llm-gateway.md)). The Anthropic API gets all of them. So do the browser, `git` and the other programs rolecrawl starts that are no AI, except the prose check, which is given no key.

| What is set | What Claude Code gets |
|---|---|
| `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN`, from the key file, a systemd service, your shell, a container's `.env` or another rolecrawl command | Neither |
| `ANTHROPIC_BASE_URL` or `ANTHROPIC_CUSTOM_HEADERS`, while one of those two is set | Neither |
| `ANTHROPIC_BASE_URL` or `ANTHROPIC_CUSTOM_HEADERS`, with neither of those two set | Each, as set |
| `CLAUDE_CODE_OAUTH_TOKEN` | It, always |

This does not cover every way Claude Code can be billed:

- A cloud provider set up in your environment, such as `CLAUDE_CODE_USE_BEDROCK` with its credentials, is passed on. Claude Code then bills that provider. One that signs in through `ANTHROPIC_AUTH_TOKEN` would stop working, as rolecrawl withholds the token. That case is untested.
- Settings your organisation manages still apply, an `apiKeyHelper` there included.
- Your own Claude Code user settings are never read, with any `apiKeyHelper` or `env` block in them. So a provider such as Amazon Bedrock set in that `env` block has no effect: set it in your environment instead.

With a key but no Claude login, calls through Claude Code stop with "Claude is signed out". To use the key, [switch to `anthropic`](../choosing-an-ai.md), or run `claude` once and sign in to use your plan. `anthropic` is supported against Anthropic's own API. With a gateway token it is untested: the key file ignores `ANTHROPIC_BASE_URL`, and rolecrawl's requests use beta features a gateway may refuse. A gateway user can sign in to Claude Code instead, or try `anthropic` with `ANTHROPIC_BASE_URL` exported in their shell. A shell export reaches only the commands typed in that shell. The systemd services, the macOS LaunchAgent and the Windows task never see it.

When the AI is `claude-code`, `./rolecrawl doctor` says when the key file holds either: "You have an API key or token set, which Claude Code is not given. To use it with the Anthropic API, set ai_provider = "anthropic" in config.toml." The "Claude is signed out" stop adds the same line.
