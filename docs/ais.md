<!-- Diátaxis: reference -->
[Guides](README.md) › [Look it up](README.md#look-it-up) · Go to the part you need

# The AIs, one by one

What you need for each AI, what it costs, and what its maker does with your data. [Choosing an AI](choosing-an-ai.md) compares them, and has the steps to set one up.

- **On a plan:** [Claude Code](#claude-code) · [Codex](#codex)
- **With a key:** [Anthropic](#anthropic) · [DeepSeek](#deepseek) · [Gemini](#gemini) · [Grok](#grok) · [Mistral](#mistral) · [OpenAI](#openai) · [OpenRouter](#openrouter)
- **On your own computer:** [llama.cpp](#llamacpp) · [LM Studio](#lm-studio) · [Ollama](#ollama) · [Any other server](#any-other-server)

What a maker does with your data comes from its own pages, as they were on 24 December 2026. Makers change this, so follow the link before you rely on it.

The costs are for [a full day](choosing-an-ai.md#what-the-table-says), in US dollars. "Checked" says whether anybody has run the AI on rolecrawl's own test adverts.

<a id="on-a-plan"></a>

## 💳 On a plan

### Claude Code

Claude, on a plan you pay for: Pro, Max or Team. rolecrawl uses it unless you say otherwise.

- **In `config.toml`:** `ai_provider = "claude-code"`
- **You need:** [Claude Code](https://code.claude.com/docs/en/setup). Run `claude` once, and sign in.
- **Model:** Sonnet.
- **Cost:** nothing beyond your plan. The work counts towards its limits, and `max_calls_per_day` keeps some of them for you.
- **Research on companies:** yes.
- **Your data:** your privacy settings at claude.ai decide whether Anthropic may improve its models with it ([data usage](https://code.claude.com/docs/en/data-usage)).
- **Checked:** yes.

Anthropic keeps what you send for 30 days, or for five years when you let it train on that. On a Team plan it never trains on it, and keeps it for 30 days.

### Codex

The GPT models, on a ChatGPT plan, through OpenAI's own program.

- **In `config.toml`:** `ai_provider = "codex"`
- **You need:** a ChatGPT plan of Plus or above, and [Codex](https://learn.chatgpt.com/docs/codex/cli) 0.180.0 or later, signed in.
- **Model:** `gpt-6.2-sol`. `gpt-6-luna` is smaller and uses far less of your plan, so read its verdicts with more care.
- **Cost:** nothing beyond your plan, unless you hold credits or signed in with a key.
- **Research on companies:** no, as Codex cannot be told which sites to leave alone.
- **Your data:** on Plus and Pro, OpenAI may improve its models with it. Turn that off in ChatGPT, under Settings, Data controls.
- **Checked:** no. It was tried with Codex itself, against a stand-in for OpenAI, and never on a real plan.

#### Other ChatGPT plans

On Business, Enterprise and Edu, OpenAI does not use what you send, unless your organisation allows it ([your plan and Codex](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan)). On Free and Go, it lists only `gpt-6-luna`, and only in its desktop app ([plans](https://learn.chatgpt.com/docs/pricing)).

#### Install Codex and sign in

On Linux and macOS:

```sh
curl -fsSL https://chatgpt.com/codex/install.sh | sh
codex login
```

On Windows, use PowerShell. An npm install gives only `codex.cmd` there, which rolecrawl never starts:

```powershell
irm https://chatgpt.com/codex/install.ps1 | iex
codex login
```

#### What Codex can cost you

- **ChatGPT and Codex can share a limit,** so a long run leaves you less of ChatGPT that day. A lower `max_reviews_per_run` helps.
- **On Plus,** OpenAI estimates 17 to 180 messages in five hours for `gpt-6.2-sol`.
- **Credits you have bought** can be spent once the plan's limit is reached, and OpenAI gives [no way to stop that](https://help.openai.com/en/articles/12642688-using-credits-for-flexible-usage-in-chatgpt-freegopluspro).
- **If you signed in to Codex with a key,** each call is billed to that key. To pay by use with a budget, choose [OpenAI](#openai).

`monthly_budget` counts neither the credits nor that key. `max_calls_per_day` still holds.

#### OpenAI's terms

They forbid taking output out "automatically or programmatically" ([terms](https://openai.com/policies/terms-of-use/)). Yet OpenAI documents Codex for scripts, on a ChatGPT account too, and recommends a key for most of them ([Codex in scripts](https://learn.chatgpt.com/docs/auth/ci-cd-auth)). We found no answer from OpenAI on a daily run at home.

### What the programs are given

Each call starts in an empty folder of its own. rolecrawl leaves out your own setup of the program: its settings, instruction files, skills, hooks and MCP servers. It turns the program's tools off, and throws away an answer that used one.

<a id="with-claude-code"></a>

- **Claude Code** gets none of your plugins or Claude's memory of you either ([the whole list](development/ai-calls.md#what-claude-code-is-given)).
- **When you signed in at claude.ai,** Claude Code adds your account's email address to every call, those that read the web included.
- **Codex** also has its reports on its own use turned off.

Keep the program up to date. rolecrawl says so when yours is too old to have its tools turned off.

### What Claude Code sends about itself

- **Usage metrics** go to Anthropic, and to logging services it uses. Its documentation says they never hold your code, prompts or file paths ([data usage](https://code.claude.com/docs/en/data-usage.md)).
- **Error reports** go to such a service too, on a Pro, Max or Ultra plan.
- **The name of a site** goes to Anthropic for a safety check, before Claude Code reads a page there.

To turn the first two off, set `DISABLE_TELEMETRY=1` and `DISABLE_ERROR_REPORTING=1` in the environment rolecrawl starts in:

- **For scheduled runs on Linux,** in a file in `~/.config/environment.d/`
- **On a server,** in `.env`

Your own Claude Code settings file has no effect here, as rolecrawl's calls never read it.

<a id="with-a-key"></a>

## 🔑 With a key

Where a maker offers it, rolecrawl asks that nothing you send is stored. Most still keep it for about 30 days, to look for abuse.

### Anthropic

Claude, paid by use. [Use Claude with a key](#use-claude-with-a-key) has the steps, as it needs one more package.

- **In `config.toml`:** `ai_provider = "anthropic"`
- **Key:** `ANTHROPIC_API_KEY`, from the [Claude Console](https://platform.claude.com/keys/api-keys).
- **Model:** Sonnet. For something cheaper, set `review_model = "haiku"`, and `sonnet` for the other two model settings.
- **Cost:** about $5, or under $4 with Haiku for reviews ([prices](https://platform.claude.com/docs/en/about-claude/pricing)).
- **Research on companies:** yes.
- **Your data:** never used for training "without your express permission" ([data retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention)).
- **Checked:** yes.

Anthropic deletes what you send, and its answers, within 30 days. What its checks flag as misuse it keeps for up to two years ([how long it is kept](https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data)).

### Use Claude with a key

1. Add the `anthropic` package, in the way you installed rolecrawl:

   ```sh
   pipx inject rolecrawl 'anthropic>=2'                # with pipx
   uv tool install rolecrawl --with 'anthropic>=2'     # with uv
   python3 -m venv .venv && .venv/bin/pip install -e '.[api]'   # in a clone
   ```

   On Windows, use pipx or uv.

2. Name the AI and give it your key, from the [Claude Console](https://platform.claude.com/keys/api-keys):

   ```sh
   rolecrawl init --only ai                     # with pipx or uv
   .venv/bin/python rolecrawl init --only ai    # in a clone
   ```

3. In `config.toml`, set `monthly_budget` to the most you want to spend in a month, in US dollars.
4. If your runs are scheduled, start them again with `rolecrawl schedule`.

In a clone, start every command in that way from now on, such as `.venv/bin/python rolecrawl run`.

#### Keep the cost down

- **Add no payment method** in the Claude Console. When your credit runs out, requests stop, and nothing is charged.
- **Claim your plan's credit,** if it has [some each month](https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers), in your Claude account's billing settings. Make the key in the organisation linked to it.
#### Between a plan and a key

- **Any model you named stays,** as both are Claude.
- **To go back to your plan,** run `claude` once and sign in. Then set `ai_provider = "claude-code"`, and run `rolecrawl schedule`.
- **The key can stay where it is.** rolecrawl never passes it to Claude Code.
- **If you use a gateway,** set by `ANTHROPIC_BASE_URL` or `ANTHROPIC_CUSTOM_HEADERS`, remove the key first. With a key there, rolecrawl leaves both out.
- **An older `claude_backend = "api"`** means the same as `ai_provider = "anthropic"`, and still works.

[The key file](files.md#the-key-file) says which account Claude Code then uses.

### DeepSeek

- **In `config.toml`:** `ai_provider = "deepseek"`
- **Key:** `DEEPSEEK_API_KEY`, from the [API keys page](https://platform.deepseek.com/api_keys).
- **Model:** `deepseek-flash`.
- **Cost:** about $0.30, the lowest here ([prices](https://api-docs.deepseek.com/quick_start/pricing)).
- **Research on companies:** no, as its search cannot be told which sites to leave alone.
- **Your data:** DeepSeek trains its models on it unless you opt out, and stores it in China ([privacy policy](https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html)).
- **Checked:** no. It was built from DeepSeek's documentation, and nobody has run it with a real key yet.

Your evidence is personal data, so read that policy first.

The cost is for DeepSeek's busy hours: 01:00 to 04:00 and 06:00 to 10:00 UTC, from Monday to Friday. At other times it costs half, though rolecrawl still counts the full price.

### Gemini

- **In `config.toml`:** `ai_provider = "gemini"`
- **Key:** `GEMINI_API_KEY`, from [Google AI Studio](https://aistudio.google.com/apikey). A new key can take a minute to work.
- **Model:** `gemini-helium`.
- **Cost:** about $2 ([prices](https://aistudio.google.com/docs/pricing)). `review_effort = "medium"` makes it think less, and thinking is paid for.
- **Research on companies:** no. Its search cannot be kept off the banned sites, and Google's terms forbid keeping the results.
- **Your data:** with billing on, Google keeps it for a limited time, to look for abuse ([terms](https://aistudio.google.com/docs/terms#data-use-paid)).
- **Checked:** no. It was built from Google's documentation, and nobody has run it with a real key yet.

#### Turn billing on first

On the free tier, Google uses what you send to improve its products, and people may read it. It asks you not to send personal information, which your evidence is.

In the European Economic Area, Switzerland and the UK, the paid rules cover the free tier too ([terms](https://aistudio.google.com/docs/terms)). rolecrawl cannot tell the two tiers apart, so it counts a cost for both.

#### Credit with a Google AI plan

Pro gives you $10 of [credit for a key](https://developers.google.com/profile/help/benefits) each month, and Ultra $40 or $100. You have to put in $5 of your own first, and keep some of it there. Then claim the credit [in AI Studio](https://blog.google/innovation-and-ai/technology/developers-tools/google-cloud-credits-gdp-ai-studio/).

### Grok

- **In `config.toml`:** `ai_provider = "xai"`
- **Key:** `XAI_API_KEY`, from the [xAI console](https://console.x.ai).
- **Model:** `grok-4.7`.
- **Cost:** about $2 ([prices](https://docs.grok.com/developers/pricing)). `review_effort = "medium"` makes it think less, and thinking is paid for.
- **Research on companies:** no. Its search can leave out [five sites](https://docs.grok.com/developers/tools/web-search), and rolecrawl's list is longer.
- **Your data:** xAI "never trains on your API inputs or outputs without your explicit permission". It keeps them for 30 days ([security](https://docs.grok.com/developers/faq/security)).
- **Checked:** no. It was built from xAI's documentation, and nobody has run it with a real key yet.

### Mistral

- **In `config.toml`:** `ai_provider = "mistral"`
- **Key:** `MISTRAL_API_KEY`, from the [API keys page](https://console.mistral.ai/api-keys).
- **Model:** `mistral-large-4`.
- **Cost:** about $0.70 ([prices](https://docs.mistral.ai/inference/pricing)).
- **Research on companies:** no, as its search cannot be told which sites to leave alone.
- **Your data:** Mistral can improve its models with it until you turn that off. It keeps it for 30 days ([privacy policy](https://legal.mistral.ai/terms/privacy-policy)).
- **Checked:** no. It was built from Mistral's documentation, and nobody has run it with a real key yet.

**Turn billing on first,** as the free mode has no use of the API in it. Turn on pay-as-you-go and add credit, or take a plan that has API use ([errors](https://docs.mistral.ai/resources/error-glossary)).

**To keep your data out of training,** open Privacy in Mistral's Admin panel. Turn off the switch under "Anonymous improvement data" ([how to opt out](https://help.mistral.ai/en/articles/455207-can-i-opt-out-of-my-input-or-output-data-being-used-for-training)).

### OpenAI

- **In `config.toml`:** `ai_provider = "openai"`
- **Key:** `OPENAI_API_KEY`, from the [API keys page](https://platform.openai.com/settings/organization/api-keys).
- **Model:** `gpt-6.2-sol`. `gpt-6-luna` is smaller and cheaper, so read its verdicts with more care.
- **Cost:** about $5, or about $1 with `gpt-6-luna` ([prices](https://developers.openai.com/api/docs/pricing)).
- **Research on companies:** yes.
- **Your data:** OpenAI does not train on it unless you opt in. It may keep it for up to 30 days ([your data](https://developers.openai.com/api/docs/guides/your-data)).
- **Checked:** no. It was built from OpenAI's documentation, and nobody has run it with a real key yet.

#### Before you choose OpenAI

**A ChatGPT plan does not pay for a key.** But with Pro or Business you can claim [free API credit each month](https://developers.openai.com/api/docs/guides/chatgpt-api-credits), which can cover all of this.

**To use the smaller model for reviews alone,** set `review_model = "gpt-6-luna"`, and `gpt-6.2-sol` as `draft_model` and `research_model`.

**Some companies may be left without research.** OpenAI is told which sites rolecrawl never reads, but an answer that names one all the same is thrown away. You pay for it even so.

### OpenRouter

One key for the models of many makers.

- **In `config.toml`:** `ai_provider = "openrouter"`
- **Key:** `OPENROUTER_API_KEY`, from the [keys page](https://openrouter.ai/settings/keys).
- **Model:** `anthropic/claude-sonnet-5.6`. Set `review_model` for another, with its maker's name first ([models](https://openrouter.ai/models)).
- **Cost:** about $5 with that model. Credit bought by card costs 5.5% more, and $0.80 more at least ([fees](https://openrouter.ai/docs/faq)).
- **Research on companies:** yes, by a search company called Exa. OpenRouter calls this [a beta](https://openrouter.ai/docs/guides/features/server-tools/web-search).
- **Your data:** it goes to a company that runs the model. rolecrawl asks for only those that [do not train on it](https://openrouter.ai/docs/guides/routing/provider-selection).
- **Checked:** no. It was built from OpenRouter's documentation, and nobody has run it with a real key yet.

#### Who gets your data, and what can go missing

When no such company runs a model, rolecrawl stops and says so. OpenRouter itself keeps what you send only if you opt in ([data collection](https://openrouter.ai/docs/guides/privacy/data-collection)).

**Some companies may be left without research.** Exa is told which sites rolecrawl never reads, but an answer that names one all the same is thrown away. You pay for it even so.

<a id="on-your-own-computer"></a>

## 🏠 On your own computer

These cost nothing, and what you send stays on the computer that runs the model. [Use a model on your own computer](choosing-an-ai.md#use-a-model-on-your-own-computer) has the steps, and says how large a model to take.

If the model runs on another computer of yours, give its address in `ai_url`. In a container, `localhost` is the container itself, so give the computer's address there too, or `host.docker.internal` for the server it runs on:

```toml
ai_url = "http://192.168.1.20:11434/v1"
```

These programs answer only their own computer until you say otherwise, and a container counts as another one:

| Program | To let it answer other computers |
|---|---|
| llama.cpp | Start it with `--host 0.0.0.0` too |
| LM Studio | Turn on **Serve on Local Network** in its [server settings](https://lmstudio.ai/docs/developer/core/server/serve-on-network) |
| Ollama | Set `OLLAMA_HOST=0.0.0.0` where it starts ([how, on each system](https://docs.ollama.com/faq)) |

Anyone on that network can then use the model, so do this only on a network that you trust.

### llama.cpp

- **In `config.toml`:** `ai_provider = "llama-cpp"`, and `review_model`. A server that runs one model answers to any name.
- **Start it:** `llama-server --ctx-size 32768 -m <the model's file>` ([its options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)).
- **Address:** `http://localhost:9931/v1`, its usual port.
- **Key:** none, unless you start the server with one. Then put the same in `LLAMA_API_KEY`.
- **Research on companies:** no, as it has no web search.
- **Checked:** no. It was built from llama.cpp's documentation, and nobody has run it with rolecrawl yet.

### LM Studio

An app with a window.

- **In `config.toml`:** `ai_provider = "lm-studio"`, and in `review_model` the name LM Studio shows for the model.
- **Start it:** load a model with a context length of 32,768 or more. Then start the server on the Developer page.
- **Address:** `http://localhost:1234/v1` ([its server](https://lmstudio.ai/docs/developer/openai-compat/responses)).
- **Key:** none, unless you turn on tokens in its server settings. Then put one in `LM_API_TOKEN` ([tokens](https://lmstudio.ai/docs/developer/core/authentication)).
- **Research on companies:** no, as rolecrawl gives it no web search.
- **Checked:** no. It was built from LM Studio's documentation, and nobody has run it with rolecrawl yet.

### Ollama

An app, or a program for the command line.

- **In `config.toml`:** `ai_provider = "ollama"`, and in `review_model` the name that `ollama list` shows.
- **Start it:** download a model, such as with `ollama pull gemma4:12b`. Then set its context length to 32,768 or more.
- **Address:** `http://localhost:11434/v1`
- **Key:** none.
- **Research on companies:** no, as rolecrawl gives it no web search.
- **Checked:** no. It was built from Ollama's documentation and source, and nobody has run it with rolecrawl yet.

Set the context length in the settings of its app, or by starting it with `OLLAMA_CONTEXT_LENGTH=32768 ollama serve`. With under 24 GB of video memory it starts at about 4,000, which is too little ([context length](https://docs.ollama.com/context-length)).

A model whose name ends in `cloud` runs on Ollama's servers ([cloud models](https://docs.ollama.com/cloud)), so rolecrawl refuses it.

### Any other server

Any server that speaks OpenAI's Responses protocol. One that speaks only the older Chat Completions protocol does not work.

- **In `config.toml`:** `ai_provider = "openai-compatible"`, a model of its own in `review_model`, and `ai_url`.
- **Address:** whatever its owner says. It most often ends in `/v1`.
- **Key:** none, unless the server asks for one. Then put it in `ROLECRAWL_AI_KEY`.
- **Cost:** rolecrawl counts none, so `monthly_budget` never stops it. If somebody bills you, set a limit there.
- **Research on companies:** no, as nobody can say what its search would read.
- **Your data:** it goes to whoever runs the server, so use one that you trust with your evidence.
- **Checked:** no.

<a id="set-one-up-by-hand"></a>

## 🔧 Set one up by hand

`./rolecrawl init --only ai` does all of this for you. By hand:

1. In `config.toml`, set `ai_provider`. Take out `review_model`, `draft_model` and `research_model` if they name another AI's models.
2. For an AI with a key, save the key in [the key file](files.md#the-key-file), under the name in the AI's part. For OpenAI:

   ```sh
   echo 'OPENAI_API_KEY=<your key>' >> ~/.config/rolecrawl/env
   chmod 600 ~/.config/rolecrawl/env
   ```

   On Windows, write it in PowerShell. The file must be named `env`, with no `.txt` on the end:

   ```powershell
   Add-Content -Encoding utf8 "$env:APPDATA\rolecrawl\env" 'OPENAI_API_KEY=<your key>'
   ```

Each AI is given its own key and no other's, and a key never chooses the AI: only `ai_provider` does.

---

[All guides](README.md)
