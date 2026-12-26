<!-- Diátaxis: reference -->
[Guides](README.md) › [Look it up](README.md#look-it-up) · 4 minutes to read

# What stays and what is sent

rolecrawl runs on your own computer, and collects nothing about how you use it. Your files stay there. What leaves is what an AI needs to read, and requests for adverts.

<a id="what-is-sent"></a>

## 📤 What is sent

| Sent to | What | When |
|---|---|---|
| Your AI assistant | The advert, `Evidence.md`, and what your settings say about you | It rates an advert |
| The AI, for a draft | The same, with your master CV, your name, your writing guides, and what you wrote on the role | It writes your CV and letter |
| The AI, with web search | The advert, its link, the job title and the employer. Of you: your country, your values and your language | It looks up a company |
| Your AI assistant | An [older role's](older-roles.md#what-the-ai-gets) company, job title and two of its notes. Of you: your first name, `candidate` and your language | You let `init` move older roles |
| Job boards, job feeds and other [sources](data-sources.md) | A request that names rolecrawl. Some also get your `search_terms` and your country | It collects adverts, or you add one |
| Addresses you set yourself | Alerts, to `notify_url` and `heartbeat_url` | Only if you [set them](alerts.md) |

The AI that searches the web never gets your name or your evidence, as a web page could try to get them out of it.

> [!IMPORTANT]
> Leave anything about yourself out of an advert that you paste. The AI that searches the web gets all of it when you ask for a draft.

If you sync your vault, such as with iCloud Drive, OneDrive or Obsidian Sync, your notes go there too.

<a id="what-the-ais-maker-does-with-it"></a>

## 🤖 What the AI's maker does with it

It depends on the maker. [The AIs, one by one](ais.md) says for each how long it keeps what you send, and whether it trains on it. With [a model on your own computer](choosing-an-ai.md#use-a-model-on-your-own-computer), nothing is sent to an AI elsewhere.

Three sources, RemoteOK, Workable and Teamtailor, mark their adverts as not for training an AI. If that matters to you, turn training off with your AI's maker.

<a id="with-claude-code"></a>
<a id="with-codex"></a>

### With Claude Code and Codex

rolecrawl gives neither program your own setup of it. Claude Code still sends your account's email address with each call, and reports on its own use, which [you can turn off](ais.md#what-claude-code-sends-about-itself). [What the programs are given](ais.md#what-the-programs-are-given) has the rest.

<a id="what-stays-on-your-computer"></a>

## 🏠 What stays on your computer

Your settings, keys, CV, notes, drafts and logs are plain files in [folders of your own](files.md). When setup starts `Evidence.md` from your CV, it reads the CV there, without an AI.

- **Role notes can name other people,** such as a recruiter whom the advert gave. Keep them for your own job search.
- **The PDFs can hold something private,** such as your home address or a password. Send them only with the application itself.
- **An earlier draft waits 30 days in [the bin](undo.md#the-bin),** a hidden folder, unless you applied with it. Then it is deleted for good.

To remove everything, see [Uninstall](operations.md#uninstall).

<a id="keep-it-safe"></a>

## 🔒 Keep it safe

- **Read what the AI writes before you rely on it.** An advert is a stranger's text, though it is passed on marked as data.
- **Let nobody else read your keys.** They are in `config.toml`, in the file `env` beside it, and in your `secrets_file`.
- **Keep your vault to yourself,** for the names in it.
- **Keep the documents server behind your VPN,** never on the public internet, if you [run one](server-extras.md#keep-your-documents-on-the-server).
- **Update when a release fixes a security problem,** as only the latest one gets fixes ([Upgrade](upgrading.md)).

### Who can read your keys

On Linux and macOS, only you can read the folders that rolecrawl makes for your settings and its own data. Your vault and your documents have your system's usual rights, so other users of the computer may be able to read them.

For settings that you made yourself, or that an older version made, run this once:

```sh
chmod 700 ~/.config/rolecrawl
chmod 600 ~/.config/rolecrawl/config.toml ~/.config/rolecrawl/env
```

Do the same for your `secrets_file`. On Windows, keep all three in `%APPDATA%\rolecrawl\`, and never share or sync that folder.

[SECURITY.md](../SECURITY.md) says how rolecrawl protects itself from what it reads.

---

[All guides](README.md)
