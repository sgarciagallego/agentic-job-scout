<!-- Diátaxis: how-to -->
[Guides](README.md) › [Get started](README.md#get-started) · Go to the part you need

# Choosing an AI

One AI reads the adverts, researches the companies and writes your letters. This page helps you choose it. It says how to use one with a key, and one that runs on your own computer. You name it in `ai_provider` in `config.toml`, and [Configuration](configuration.md) describes that and every other setting.

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.

<a id="choose-in-a-minute"></a>

## 🧭 Choose in a minute

- **You pay for a plan with an AI already?** Use its program: [Claude Code](#claude-code) for Claude, [Codex](#codex) for ChatGPT. The work counts towards your plan.
- **Your plan is ChatGPT Pro or Business, or Google AI Pro or Ultra?** It can also give you credit for a key each month ([OpenAI](#openai), [Gemini](#gemini)).
- **You have no plan?** Use a key. You pay for what is used, and `monthly_budget` stops it at an amount you choose.
- **You want nothing to leave your computer?** [Run a model on it](#use-a-model-on-your-own-computer). It costs nothing, and it makes more mistakes.
- **You want the one that was checked?** Use Claude, by either way. Every other AI is marked in the last column.

| AI | `ai_provider` | You need | A full day costs | Researches companies | Trains on what you send | Checked on our test adverts |
|---|---|---|---|---|---|---|
| [Anthropic](#anthropic) | `anthropic` | A key | About $5 | Yes | No | Yes |
| [Claude Code](#claude-code) | `claude-code` | A Claude plan | Nothing more | Yes | You choose | Yes |
| [Codex](#codex) | `codex` | A ChatGPT plan: Plus or above | Nothing more, unless you hold credits | [No](#an-ai-that-researches-no-companies) | You choose | Not yet |
| [DeepSeek](#deepseek) | `deepseek` | A key | About $0.30, without research | [No](#an-ai-that-researches-no-companies) | Yes, unless you opt out | Not yet |
| [Gemini](#gemini) | `gemini` | A key, with billing on | About $2, without research | [No](#an-ai-that-researches-no-companies) | No, with billing on | Not yet |
| [Grok](#grok) | `xai` | A key | About $2, without research | [No](#an-ai-that-researches-no-companies) | No | Not yet |
| [llama.cpp](#llamacpp) | `llama-cpp` | A computer that can run a model | Nothing | [No](#an-ai-that-researches-no-companies) | Nothing is sent to anyone | Not yet |
| [LM Studio](#lm-studio) | `lm-studio` | A computer that can run a model | Nothing | [No](#an-ai-that-researches-no-companies) | Nothing is sent to anyone | Not yet |
| [Mistral](#mistral) | `mistral` | A key, with billing on | About $0.70, without research | [No](#an-ai-that-researches-no-companies) | Yes, unless you turn it off | Not yet |
| [Ollama](#ollama) | `ollama` | A computer that can run a model | Nothing | [No](#an-ai-that-researches-no-companies) | Nothing is sent to anyone | Not yet |
| [OpenAI](#openai) | `openai` | A key | About $5, or $1 with a smaller model | Yes | No | Not yet |
| [OpenRouter](#openrouter) | `openrouter` | A key | About $5, with Claude's model | Yes | No | Not yet |
| [Any other server](#any-other-server) | `openai-compatible` | Its address | What that server costs you | [No](#an-ai-that-researches-no-companies) | Ask whoever runs it | Not yet |

**A full day** is 100 adverts reviewed, 10 companies researched and 2 applications drafted. Your first days can be like that. A later day has far fewer new adverts, so it costs less.

These are estimates in US dollars, from each maker's prices on 24 December 2026. How long the AI thinks is the biggest unknown, and could double any of them. [Spend](how-it-works.md#spend) says how rolecrawl counts it.

**Not yet checked** means that nobody has yet run this AI on the adverts we test the review with. Read its first verdicts with care, and tell us how it did.

<a id="use-an-ai-through-its-program"></a>

## 💻 Use an AI through its program

rolecrawl can start the program that an AI's maker gives with a plan, and ask it one thing at a time. The program is made to run commands and change files. rolecrawl turns all of that off, and throws away an answer that came with it.

1. Install the program and sign in to it, as the AI's section below says. Do this on the computer where rolecrawl runs.
2. In `config.toml`, name the AI. Take out `review_model`, `draft_model` and `research_model` if they name another AI's models:

   ```toml
   ai_provider = "codex"
   ```

3. Review a few adverts, and read what it says of them:

   ```sh
   ./rolecrawl run --limit 5 --no-discover
   ```

4. If your runs are scheduled, start them again:

   ```sh
   ./rolecrawl schedule
   ```

Your own setup of the program is left out: its settings, instruction files, skills, hooks and MCP servers. rolecrawl gives it a folder of its own, and uses your sign-in from where it is. Keep the program up to date. rolecrawl says so when yours is too old to turn its tools off.

<a id="use-an-ai-with-a-key"></a>

## 🔑 Use an AI with a key

`./rolecrawl init --only ai` asks which AI to use and for its key, saves both and tries the key at once. It changes nothing else. To do the same by hand:

1. Make a key, at the address in the AI's section below. Set a limit on spending there too, if it offers one.
2. Save it in [the key file](reference.md#the-key-file), under the name in the AI's section. For OpenAI:

   ```sh
   echo 'OPENAI_API_KEY=<your key>' >> ~/.config/rolecrawl/env
   chmod 600 ~/.config/rolecrawl/env
   ```

   On Windows, write it in PowerShell instead:

   ```powershell
   Add-Content -Encoding utf8 "$env:APPDATA\rolecrawl\env" 'OPENAI_API_KEY=<your key>'
   ```

3. In `config.toml`, name the AI and the most you want to spend in a month, in US dollars. Take out `review_model`, `draft_model` and `research_model` if they name another AI's models. Without them, rolecrawl picks one:

   ```toml
   ai_provider = "openai"
   monthly_budget = 20
   ```

4. Review a few adverts, and read what it says of them:

   ```sh
   ./rolecrawl run --limit 5 --no-discover
   ```

5. If your runs are scheduled, start them again with the new key:

   ```sh
   ./rolecrawl schedule
   ```

`./rolecrawl status` then names the AI you chose, and shows what it has cost this month.

A key never chooses the AI: only `ai_provider` does. Each AI is given its own key and no other's.

<a id="use-a-model-on-your-own-computer"></a>

## 🏠 Use a model on your own computer

Adverts, your evidence and your letters then stay on that computer. A smaller model gets more wrong. In [a test of 22 open models](https://arxiv.org/abs/2602.14743), those of 12 and 27 billion parameters got a whole form right about half the time. One of 8 billion did so about a third of the time. So start with at least 12 billion, read its verdicts with care, and have another AI write your letters.

1. Install [Ollama](#ollama), [LM Studio](#lm-studio) or [llama.cpp](#llamacpp), and download a model with it.
2. Give the model room for 32,768 tokens or more, as the AI's section below shows. That is its context: the question and the answer together. Many programs start with less, and rolecrawl stops when it finds that a question was not read whole.
3. In `config.toml`, name the AI and the model. rolecrawl picks none, as it cannot know what you downloaded:

   ```toml
   ai_provider = "ollama"
   review_model = "gemma4:12b"
   ```

4. If it runs on another computer of yours, or has another port, say where. In a container, `localhost` is the container itself, so give the address of the computer:

   ```toml
   ai_url = "http://192.168.1.20:11434/v1"
   ```

5. To have another AI write your letters, name it. It is sent your evidence, and needs its own key or plan:

   ```toml
   draft_provider = "claude-code"
   ```

6. Review a few adverts, and read what it says of them:

   ```sh
   ./rolecrawl run --limit 5 --no-discover
   ```

One review can take minutes. rolecrawl waits up to 20 minutes for each answer, as the first one waits for the model to load.

<a id="an-ai-that-researches-no-companies"></a>

## 🔍 An AI that researches no companies

rolecrawl lets an AI search the web only when it can be kept off LinkedIn, Indeed, Glassdoor and Levels.fyi, whose terms ban bots. An AI marked "No" in the table cannot be, or its terms do not let rolecrawl keep what it finds.

With such an AI, adverts are reviewed and letters are drafted all the same. A role then has no research on its company, and a letter has less to say about why you want to work there. The run note tells you, and asks you to check that each employer hires where you live.

To have the research too, name another AI for that step alone. It needs its own key or plan:

```toml
ai_provider = "gemini"
research_provider = "claude-code"
```

<a id="the-ais-one-by-one"></a>

## 🤖 The AIs, one by one

What each maker does with your data comes from its own pages, read on 24 December 2026. Makers change this, so follow the link before you rely on it.

### Anthropic

Claude, paid by use. This is the way to use Claude without a plan, or on a server.

- **Key:** `ANTHROPIC_API_KEY`, from the [Claude Console](https://platform.claude.com/keys/api-keys). [Switch Claude backend](operations.md#switch-claude-backend) has the steps, as it also needs a package.
- **Cost:** about $5 for a full day with Sonnet, the model rolecrawl picks. With `review_model = "haiku"`, and `sonnet` for the other two model settings, it is under $4 ([prices](https://platform.claude.com/docs/en/about-claude/pricing)).
- **Research:** yes, and it is kept off the sites that rolecrawl never reads.
- **Your data:** "Retained data is never used for model training without your express permission" ([data retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention)). Anthropic deletes what you send, and its answers, within 30 days. What its checks flag as misuse it keeps for up to two years ([how long it is kept](https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data)).

### Claude Code

Claude, on a plan you pay for: Pro, Max or Team. It is what rolecrawl uses unless you say otherwise.

- **You need:** [Claude Code](https://code.claude.com/docs/en/setup), signed in.
- **Cost:** nothing beyond your plan. The work counts towards your plan's limits, and `max_calls_per_day` keeps some of it for you.
- **Research:** yes, and it is kept off the sites that rolecrawl never reads.
- **Your data:** your own privacy settings at claude.ai decide whether it can be used to improve Anthropic's models ([data usage](https://code.claude.com/docs/en/data-usage)). It is kept for 30 days when it cannot, and for five years when it can. On a Team plan it is not used, and is kept for 30 days. [What stays and what is sent](privacy.md#with-claude-code) says what it is sent.

### Codex

The GPT models, on a ChatGPT plan, through OpenAI's own program. **Not yet checked against rolecrawl's own test adverts.** Nobody has yet run it on a real plan either: it was tried with Codex itself, against a stand-in for OpenAI.

- **You need:** a ChatGPT plan of Plus or above, and [Codex](https://learn.chatgpt.com/docs/codex/cli) 0.180.0 or later. On Linux and macOS, install it and sign in:

  ```sh
  curl -fsSL https://chatgpt.com/codex/install.sh | sh
  codex login
  ```

  On Windows, use PowerShell. An npm install gives only `codex.cmd` there, which rolecrawl never starts:

  ```powershell
  irm https://chatgpt.com/codex/install.ps1 | iex
  codex login
  ```

- **Models:** rolecrawl picks `gpt-6.2-sol`. `gpt-6-luna` is smaller and uses far less of your plan, so read its verdicts with more care. On the Free and Go plans, OpenAI lists only `gpt-6-luna`, and only in its desktop app ([plans](https://learn.chatgpt.com/docs/pricing)).
- **Cost:** it counts towards the limits of your plan, which ChatGPT and Codex can share. So a long run can leave you less of ChatGPT that day. On Plus, OpenAI estimates 17 to 180 messages in five hours for `gpt-6.2-sol`. A lower `max_reviews_per_run` keeps some for you.
- **If you have bought ChatGPT credits:** Codex can spend them once the plan's limit is reached, and OpenAI gives no way to stop that ([credits](https://help.openai.com/en/articles/12642688-using-credits-for-flexible-usage-in-chatgpt-freegopluspro)). rolecrawl does not see it, so `monthly_budget` does not count it. `max_calls_per_day` still holds.
- **If you signed in to Codex with an API key:** each call is billed to that key, and `monthly_budget` does not count it either. To pay by use with a budget, choose [OpenAI](#openai) instead.
- **Research:** no. Codex cannot be told which sites to leave alone.
- **Your data:** on Plus and Pro, what you send may be used to improve OpenAI's models. You can turn that off in ChatGPT, under Settings, Data controls. On Business, Enterprise and Edu it is not used, unless your organisation allows it ([your plan and Codex](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan)). Codex's own usage reports are turned off for these calls.
- **OpenAI's terms:** they forbid taking output out "automatically or programmatically" ([terms](https://openai.com/policies/terms-of-use/)). Yet OpenAI documents `codex exec` for scripts, on a ChatGPT account too, and recommends a key for most of them ([Codex in scripts](https://learn.chatgpt.com/docs/auth/ci-cd-auth)). We found no answer from OpenAI on a daily run at home.

### DeepSeek

DeepSeek's models, paid by use, and the cheapest here. **Not yet checked against rolecrawl's own test adverts.** Nobody has yet run it with a real key either: it was built from DeepSeek's documentation.

- **Key:** `DEEPSEEK_API_KEY`, from the [API keys page](https://platform.deepseek.com/api_keys).
- **Cost:** about $0.30 for a full day with `deepseek-flash`, the model rolecrawl picks, and with no research in it. That is at the prices of its busy hours, 01:00 to 04:00 and 06:00 to 10:00 UTC from Monday to Friday. At any other time it costs half, and rolecrawl still counts the full price ([prices](https://api-docs.deepseek.com/quick_start/pricing)).
- **Research:** no. Its search cannot be told which sites to leave alone.
- **Your data:** DeepSeek's policy says that it uses what you send to train its models, and that it stores it in China. It gives you a right to opt out ([privacy policy](https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html)). Your evidence is personal data, so read that policy first.

### Gemini

Google's models, paid by use. **Not yet checked against rolecrawl's own test adverts.** Nobody has yet run it with a real key either: it was built from Google's documentation.

- **Key:** `GEMINI_API_KEY`, from [Google AI Studio](https://aistudio.google.com/apikey). A new key can take a minute to work.
- **With a Google AI plan:** Pro comes with $10 of [credit for the API](https://developers.google.com/profile/help/benefits) each month, and Ultra with $40 or $100. Claim it [in AI Studio](https://blog.google/innovation-and-ai/technology/developers-tools/google-cloud-credits-gdp-ai-studio/). You have to put in $5 of your own first, and keep some of it there.
- **Turn billing on first.** On the free tier, Google uses what you send to improve its products, and people may read it. It asks you not to send personal information, and your evidence is that. In the European Economic Area, Switzerland and the UK, the paid rules cover the free tier too ([terms](https://aistudio.google.com/docs/terms)).
- **Cost:** about $2 for a full day with `gemini-helium`, the model rolecrawl picks, and with no research in it ([prices](https://aistudio.google.com/docs/pricing)). Gemini thinks at length unless told otherwise, and thinking is paid for. `review_effort = "medium"` makes it think less. rolecrawl cannot tell the free tier from the paid one, so it counts the cost of both.
- **Research:** no. Google's search cannot be kept off the sites that rolecrawl never reads, and its terms do not let the results be kept.
- **Your data:** with billing on, Google does not use what you send to improve its products. It keeps it for a limited time, to look for abuse ([terms](https://aistudio.google.com/docs/terms#data-use-paid)). rolecrawl asks it to store nothing beyond that.

### Grok

xAI's models, paid by use. **Not yet checked against rolecrawl's own test adverts.** Nobody has yet run it with a real key either: it was built from xAI's documentation.

- **Key:** `XAI_API_KEY`, from the [xAI console](https://console.x.ai).
- **Cost:** about $2 for a full day with `grok-4.7`, the model rolecrawl picks, and with no research in it. xAI says what each answer cost, and rolecrawl counts that. Grok thinks at length unless told otherwise, and thinking is paid for. `review_effort = "medium"` makes it think less ([prices](https://docs.grok.com/developers/pricing)).
- **Research:** no. Its search can be told to leave out five sites at most ([web search](https://docs.grok.com/developers/tools/web-search)), and rolecrawl's list is longer.
- **Your data:** xAI "never trains on your API inputs or outputs without your explicit permission". It keeps them for 30 days, to look for abuse ([security](https://docs.grok.com/developers/faq/security)).

### llama.cpp

A model on your own computer, run by llama.cpp's `llama-server`. **Not yet checked against rolecrawl's own test adverts.** Nobody has yet run it with rolecrawl either: it was built from llama.cpp's documentation.

- **Start it:** `llama-server --ctx-size 32768 -m <the model's file>`. rolecrawl looks for it at `http://localhost:9931/v1`, its usual port ([its options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)).
- **Model:** `review_model` has to be set. A server that runs one model answers to any name.
- **Key:** none, unless you start the server with one. Then put the same in `LLAMA_API_KEY`.
- **Cost and research:** nothing, and no: it has no web search.
- **Your data:** it stays on the computer that runs the server.

### LM Studio

A model on your own computer, in an app with a window. **Not yet checked against rolecrawl's own test adverts.** Nobody has yet run it with rolecrawl either: it was built from LM Studio's documentation.

- **Start it:** load a model with a context length of 32,768 or more, then start the server in the Developer page. rolecrawl looks for it at `http://localhost:1234/v1` ([its server](https://lmstudio.ai/docs/developer/openai-compat/responses)).
- **Model:** `review_model` is the name LM Studio shows for the model.
- **Key:** none, unless you turn on tokens in its server settings. Then put one in `LM_API_TOKEN` ([tokens](https://lmstudio.ai/docs/developer/core/authentication)).
- **Cost and research:** nothing, and no: rolecrawl gives it no web search.
- **Your data:** it stays on the computer that runs the server.

### Mistral

The models of a French company, paid by use. **Not yet checked against rolecrawl's own test adverts.** Nobody has yet run it with a real key either: it was built from Mistral's documentation.

- **Key:** `MISTRAL_API_KEY`, from the [API keys page](https://console.mistral.ai/api-keys).
- **Turn billing on first.** The free mode has no use of the API in it. Turn on pay-as-you-go and add credit, or take a plan that has API use ([errors](https://docs.mistral.ai/resources/error-glossary)).
- **Cost:** about $0.70 for a full day with `mistral-large-4`, the model rolecrawl picks, and with no research in it ([prices](https://docs.mistral.ai/inference/pricing)).
- **Research:** no. Its search cannot be told which sites to leave alone.
- **Your data:** Mistral can use what you send to improve its models until you turn that off. In its Admin panel, open Privacy, and turn off the switch under "Anonymous improvement data" ([how to opt out](https://help.mistral.ai/en/articles/455207-can-i-opt-out-of-my-input-or-output-data-being-used-for-training)). It keeps what you send for 30 days, to look for abuse ([privacy policy](https://legal.mistral.ai/terms/privacy-policy)).

### Ollama

A model on your own computer, from the command line or an app. **Not yet checked against rolecrawl's own test adverts.** Nobody has yet run it with rolecrawl either: it was built from Ollama's documentation and source.

- **Start it:** download a model, such as with `ollama pull gemma4:12b`. Then set its context length to 32,768 or more, in the settings of its app or with `OLLAMA_CONTEXT_LENGTH=32768 ollama serve`. With under 24 GB of video memory it starts at about 4,000, which is too little for a review ([context length](https://docs.ollama.com/context-length)). rolecrawl looks for it at `http://localhost:11434/v1`.
- **Model:** `review_model` is the name that `ollama list` shows.
- **Key:** none.
- **Cost and research:** nothing, and no: rolecrawl gives it no web search.
- **Your data:** it stays on the computer that runs Ollama. A model whose name ends in `cloud` runs on Ollama's servers instead ([cloud models](https://docs.ollama.com/cloud)), so rolecrawl refuses it.

### OpenAI

The GPT models, paid by use. **Not yet checked against rolecrawl's own test adverts.** Nobody has yet run it with a real key either: it was built from OpenAI's documentation.

- **Key:** `OPENAI_API_KEY`, from the [API keys page](https://platform.openai.com/settings/organization/api-keys). A ChatGPT plan does not pay for the API. But Pro and Business plans can claim [free API credit each month](https://developers.openai.com/api/docs/guides/chatgpt-api-credits), which can cover all of this.
- **Cost:** about $5 for a full day with `gpt-6.2-sol`, the model rolecrawl picks. With `gpt-6-luna` it is about $1. It is a smaller model, so read its verdicts with more care. To use that one for reviews alone, set `review_model = "gpt-6-luna"`, and `gpt-6.2-sol` as `draft_model` and `research_model` ([prices](https://developers.openai.com/api/docs/pricing)).
- **Research:** yes. OpenAI is told which sites rolecrawl never reads. Each address it reports is then checked, and research that names one of those sites is thrown away. So a company may be left without research, and still be paid for.
- **Your data:** OpenAI does not train on what you send through its API, unless you opt in. It may keep it for up to 30 days to look for abuse ([your data](https://developers.openai.com/api/docs/guides/your-data)). rolecrawl asks it to store nothing beyond that.

### OpenRouter

One key for the models of many makers, paid by use. **Not yet checked against rolecrawl's own test adverts.** Nobody has yet run it with a real key either: it was built from OpenRouter's documentation.

- **Key:** `OPENROUTER_API_KEY`, from the [keys page](https://openrouter.ai/settings/keys).
- **Model:** its names have the maker first, such as `anthropic/claude-sonnet-5.6`, the one rolecrawl picks. Set `review_model` for another ([models](https://openrouter.ai/models)).
- **Cost:** about $5 for a full day with that model. OpenRouter says what each answer cost, and rolecrawl counts that. Credit bought by card costs 5.5% more, and $0.80 more at least ([fees](https://openrouter.ai/docs/faq)).
- **Research:** yes, through a search company called Exa, which is told which sites rolecrawl never reads. Each address in the answer is then checked, and research that names one of those sites is thrown away. So a company may be left without research, and still be paid for. OpenRouter calls this search a beta ([web search](https://openrouter.ai/docs/guides/features/server-tools/web-search)).
- **Your data:** OpenRouter passes it to a company that runs the model. rolecrawl asks for only those that do not train on it ([choosing who answers](https://openrouter.ai/docs/guides/routing/provider-selection)). When no such company runs a model, rolecrawl stops and says so. OpenRouter itself keeps what you send only if you opt in ([data collection](https://openrouter.ai/docs/guides/privacy/data-collection)).

### Any other server

Any server that speaks OpenAI's Responses protocol, at an address you give. **Not yet checked against rolecrawl's own test adverts.**

- **Set it up:** use `ai_provider = "openai-compatible"`, its address in `ai_url`, which most often ends in `/v1`, and a model of its own in `review_model`. A server that speaks only the older Chat Completions protocol does not work.
- **Key:** none, unless the server asks for one. Then put it in `ROLECRAWL_AI_KEY`.
- **Cost:** rolecrawl counts none, so `monthly_budget` does not stop it. If somebody bills you for that server, set a limit there.
- **Research:** no. Nobody can say what its search would read.
- **Your data:** it goes to whoever runs the server, so use one that you trust with your evidence.

---

**Next:** [Installing rolecrawl](install.md) · [All guides](README.md)
