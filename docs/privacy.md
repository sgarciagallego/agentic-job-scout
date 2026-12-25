<!-- Diátaxis: reference -->
[Guides](README.md) › [Look it up](README.md#look-it-up) · 4 minutes to read

# What stays and what is sent

rolecrawl runs as you, on your own computer. This page says what it keeps there, what it sends and to whom, and how to keep both safe. [SECURITY.md](../SECURITY.md) covers how rolecrawl protects itself from what it reads.

<a id="what-is-sent"></a>

## 📤 What is sent

rolecrawl collects nothing about how you use it. This is what it sends:

| Sent to | What | When |
|---|---|---|
| The AI you choose | The advert, your `Evidence.md` and what your settings say about you | It rates an advert |
| The AI you choose | The same, with your master CV, your name, your writing guides and what you wrote in the role's `Index`, such as your `motivation` | It prepares and drafts an application |
| The AI you choose, with web search | The advert, its link, the job title and the employer's name. Of you: your `country`, your `personal_values` and your language, never your evidence or your name | It researches a company |
| Job boards, job feeds, careers pages and the other [sources](data-sources.md) | A request that names rolecrawl. Where a source can be searched, your `search_terms` and your country too | A run collects adverts, or you add one |
| Addresses you set yourself | Alerts, to `notify_url` and `heartbeat_url` | Only if you set them ([Alerts](alerts.md)) |

> [!IMPORTANT]
> An advert you paste is sent to the deep research as you pasted it. The light research gets only its first line, the job title. So leave out anything about yourself.

[Choosing an AI](choosing-an-ai.md#the-ais-one-by-one) says for each AI how long its maker keeps what you send, and whether it trains on it. With a model on your own computer, it stays there. RemoteOK, Workable and Teamtailor mark their content in robots.txt as not for AI training. So turn that off with your AI's maker if it matters to you.

If something syncs your vault, such as iCloud Drive, OneDrive or Obsidian Sync, your notes go there too.

<a id="with-claude-code"></a>

## 🤖 With Claude Code

- **What rolecrawl leaves out:** each call starts in an empty folder of its own. It gets none of your CLAUDE.md files, Claude's memory of you, hooks, skills, plugins or MCP servers ([What Claude Code is given](how-it-works.md#what-claude-code-is-given)).
- **What Claude Code adds:** on a claude.ai sign-in, your account's email address goes with every call, the research that reads the web included. The Anthropic API is sent no such block.
- **What Claude Code sends about itself:** usage metrics go to Anthropic and to logging services it uses. On a Pro, Max or Ultra plan, error reports go to such a service too. Its documentation says that metrics never hold your code, prompts or file paths ([Data usage](https://code.claude.com/docs/en/data-usage.md)). Before it reads a web page, it also sends the site's name to Anthropic for a safety check.

To turn the metrics and the error reports off, set `DISABLE_TELEMETRY=1` and `DISABLE_ERROR_REPORTING=1` in the environment rolecrawl starts in. For scheduled runs on Linux that is a file in `~/.config/environment.d/`, and on a server `.env`. rolecrawl's calls never read your own Claude Code settings file, so setting them there does nothing.

<a id="with-codex"></a>

## 💬 With Codex

Codex gets a folder of its own too, and none of your own Codex settings, instruction files, skills, hooks or MCP servers. Its reports on its own use are turned off for rolecrawl's calls. [Its section](choosing-an-ai.md#codex) says what OpenAI does with what you send.

<a id="what-stays-on-your-computer"></a>

## 🏠 What stays on your computer

Your settings, keys, CV, notes, drafts and logs are plain files in folders of your own. [Where your files live](reference.md#where-your-files-live) lists each one. rolecrawl reads your CV there, with no AI, when it starts `Evidence.md`.

- **Role notes can name other people,** such as a recruiter or a hiring manager whom the advert gave. Keep them for your own job search.
- **Application PDFs can hold something private,** such as your home address or a password. Share those only with the application itself.
- **Earlier drafts wait before they go.** One you replaced, or moved a card back from, is in a hidden folder for 30 days, and is then deleted for good. That of a role you applied for is kept ([The bin](applications.md#the-bin)).

To remove all of it, see [Uninstall](operations.md#uninstall).

<a id="keep-it-safe"></a>

## 🔒 Keep it safe

- **Keep your secrets readable by you alone.** They are `config.toml`, which holds `notify_url`, the key file `env` beside it, and your `secrets_file`. On Linux and macOS, run `chmod 600` on each. If an older version made your settings folder, run `chmod 700 ~/.config/rolecrawl` too. Folders and a `config.toml` that rolecrawl makes now are readable only by you already.
- **On Windows,** keep them in your own `%APPDATA%\rolecrawl\` folder, never in a shared or synced one.
- **Treat what the AI writes as a draft.** Advert text is passed to it marked as data, and drafts are printed with scripts removed. Still read every review, research note and document before you rely on it.
- **Keep your vault to yourself,** for the names in it.
- **Keep the documents server private.** On a server, it listens on the machine itself until you open it. Keep it behind your VPN, never on the public internet ([Documents](deployment.md#documents)).
- **Update when a release fixes a security problem.** Only the latest release gets fixes ([Upgrade](operations.md#upgrade)).

---

**Next:** [Data sources and terms](data-sources.md) · [All guides](README.md)
