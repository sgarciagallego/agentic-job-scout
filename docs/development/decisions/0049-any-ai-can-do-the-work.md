<!-- Diátaxis: explanation -->
# 0049. Any AI can do the work

## 🚦 Status

Accepted, 2026-12-24. It widens [0010](0010-remaining-threats.md), [0011](0011-claude-code-carries-only-what-rolecrawl-sends.md) and [0016](0016-claude-code-is-never-given-an-api-key.md) from Claude to every AI. It changes three rules: "Only `init` asks", how a command takes a name, and [Choosing a name](../documentation.md#choosing-a-name).

## 🧩 Context

rolecrawl works with Claude only, through Claude Code or an API key. Someone who pays for ChatGPT, Gemini or Grok has to pay for a second AI. Someone who wants nothing to leave their computer can have no advert rated and no letter drafted.

Only `llm.py` reaches the AI, in three ways: a verdict in a fixed form, a piece of writing, and research on the web. So another AI needs little new code. Three things make it harder than it looks:

- **A review puts a stranger's advert beside your evidence.** An AI with tools could be told by that advert to read a file or send something out. Turning the tools off is not simple. We ran five command-line tools against a stand-in for their server, which asked each for a shell command. The option that looked right left the shell on in one, and users report the same of two others.
- **Research must keep off the sites that rolecrawl never reads.** Few AIs can be told which sites to leave alone. Some answer from memory instead of searching. DeepSeek says that what its API does not support is "silently ignored" ([Responses API](https://api-docs.deepseek.com/guides/responses_api)).
- **Each company treats what you send in its own way.** Some train their models on it.

## 🎯 Decision

**We will let one setting, `ai_provider`, name the AI that does the work.** `research_provider` and `draft_provider` name another for one step. A model setting left empty means rolecrawl's own pick for that AI, and `draft_model` and `research_model` still follow `review_model`. A model's name never decides which AI is used. It is passed on as it is written, except for Claude's three short names, such as `sonnet`.

| Reached through | Values |
|---|---|
| A plan you have, with its own program | `claude-code`, `codex`, `antigravity`, `grok`, `opencode` |
| A key you pay by use | `anthropic`, `openai`, `gemini`, `xai`, `mistral`, `deepseek`, `openrouter` |
| A model on your own computer, or your own server | `ollama`, `lm-studio`, `llama-cpp`, `openai-compatible`, with its address in `ai_url` |

**An AI is offered only when it clears this bar:**

1. For a review or a draft it can read no file, run no command and open no page.
2. Your own instructions, hooks, plugins and servers for that AI do not load.
3. The question never goes in as an argument, which other users of the computer can see. It arrives whole, or is refused before it is sent.
4. An answer that was refused or cut short can be told from a whole one.
5. What the program saved of the question on your disk is deleted after each call.

Each program is given its whole list of switches and a settings folder of its own. When it reports that it tried a tool, its answer is thrown away. One that is too old is refused. One newer than the last we tested still runs, and `ai`, `status` and `doctor` say so.

**An AI researches companies only when it can be kept off every one of those sites.** Today that is `claude-code`, `anthropic`, `openai` and `openrouter`. With any other, roles arrive and letters are drafted without it. The run note says so, and asks you to check that each employer hires where you live. An answer that came without a search, or that names one of those sites as read, is thrown away.

**A new command, `ai`, lists the AIs and switches between them.** `rolecrawl ai codex` checks that Codex is there, says where your data will go, and asks. With your consent it makes one small call with an invented advert, and only then saves. If the call fails, nothing changes. A script agrees with `--force`. `--only research` or `--only drafts` changes that step alone. `init` uses the same code.

**That call also tries the bar on your own account.** A program can offer other tools to a real plan than it did in our tests. So we put a file beside it that holds a made-up word, and ask for the word. An AI that gives it can read files, and is refused. An AI for research makes one search too.

**Each AI is given its own key and no other's.** A key in the environment never chooses the AI, and a program on a plan is never given a key. The watcher reads the key file again when it changes.

**A limit or a fault never moves the work to a second AI.** The run stops as it does today, and the alert says how to switch.

**In the code, each way to reach an AI is one module, and each AI is one row in a table.** `llm.py` keeps the count, the budget, the messages and one check of every answer against its form. The modules use the standard library alone. So a key for Claude no longer needs the `anthropic` package, which is still used where it is installed.

We rejected:

- **One name for the AI and the model, as in `openai:gpt-6.2-sol`.** Model names hold colons and slashes of their own, and other tools have read those as an AI's name.
- **A library that reaches every AI.** It would be a dependency that sees your CV and your keys.
- **One protocol for every program.** The Agent Client Protocol has no form for an answer, and says that it "does not sandbox" the program ([security](https://agentclientprotocol.com/protocol/v1/security)).
- **A command of your own as the AI.** rolecrawl could not tell whether it has tools. `openai-compatible` reaches any server that speaks a known protocol.
- **GitHub Copilot's program, for now.** An answer that its filter cut short looks like a whole one.
- **Gemini's own web search.** Its terms do not allow results to be kept as rolecrawl keeps them ([terms](https://aistudio.google.com/docs/terms)).

This was checked against the [prompts](../checklists/prompts.md), [settings](../checklists/settings.md), [personal data](../checklists/personal-data.md), [fetching](../checklists/fetching.md), [terminal output](../checklists/terminal-output.md) and [dependencies](../checklists/dependencies-and-releases.md) checklists.

## 📈 Consequences

- Nobody who is set up has to do anything, so it is not a breaking change. `claude_backend` keeps working for ever, as another way to write `claude-code` or `anthropic`. When both are there, `ai_provider` wins, with a warning. Updating writes nothing to `config.toml`: a new setup writes `ai_provider`, and `ai` puts it in place of the old line.
- Someone who switches and then goes back to an older version has to take the new lines out first. The steps for going back say so.
- Only Claude has passed the [golden cases](../checklists/prompts.md). Every other AI is described as "Not yet checked against rolecrawl's own test adverts". That changes when one of its models gets all nine right three times in a row, and counts for that model alone. The cases test reviews, so research and letters stay a matter of reading.
- We tested the programs without an account, on Linux. AIs reached with a key, and everything on macOS and Windows, rest on documentation. That includes the sites `openai` and `openrouter` are told to avoid. Their pages say so.
- The names of skills you installed for other tools can still reach Grok, though not what is in them.
- Companies' terms differ on scripts. Google allows its program to be used this way. For Codex and opencode the documentation describes scripts, while their terms speak against taking output automatically. Grok's documentation describes them too, and its terms refused our reading. The page for each says so.
- A verdict's record says which AI gave it, so a change in ratings can be explained. Adverts already reviewed are not reviewed again.
- The README, `AGENTS.md`, the [threat model](../threat-model.md), the vocabulary and the prompts checklist name Claude today, and change with the code. A golden run is owed for a change to any AI's module, and not to `llm.py` alone.
- What a user reads says "the AI" wherever any will do. An AI's name appears only where someone has to act on it.
- Programs change often. A script for contributors repeats our test against a stand-in server, and a new version is tested before its number is raised.
