<!-- Diátaxis: how-to -->
# Choosing an AI

One AI reads the adverts, researches the companies and writes your letters. This page helps you choose it, and says how to use one with a key. You name it in `ai_provider` in `config.toml`, and [Configuration](configuration.md) describes that and every other setting.

<a id="choose-in-a-minute"></a>

## 🧭 Choose in a minute

- **You pay for a plan with an AI already?** Use its program: [Claude Code](#claude-code) for Claude, [Codex](#codex) for ChatGPT. The work counts towards your plan.
- **Your plan is ChatGPT Pro or Business, or Google AI Pro or Ultra?** It can also give you credit for a key each month ([OpenAI](#openai), [Gemini](#gemini)).
- **You have no plan?** Use a key. You pay for what is used, and `monthly_budget` stops it at an amount you choose.
- **You want the one that was checked?** Use Claude, by either way. Every other AI is marked in the last column.

| AI | `ai_provider` | You need | A full day costs | Researches companies | Trains on what you send | Checked on our test adverts |
|---|---|---|---|---|---|---|
| [Anthropic](#anthropic) | `anthropic` | A key | About $5 | Yes | No | Yes |
| [Claude Code](#claude-code) | `claude-code` | A Claude plan | Nothing more | Yes | You choose | Yes |
| [Codex](#codex) | `codex` | A ChatGPT plan: Plus or above | Nothing more, unless you hold credits | [No](#an-ai-that-researches-no-companies) | You choose | Not yet |
| [Gemini](#gemini) | `gemini` | A key, with billing on | About $2, without research | [No](#an-ai-that-researches-no-companies) | No, with billing on | Not yet |
| [OpenAI](#openai) | `openai` | A key | About $5, or $1 with a smaller model | Yes | No | Not yet |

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

A key never chooses the AI: only `ai_provider` does. Each AI is given its own key and no other's.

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
- **Your data:** your own privacy settings at claude.ai decide whether it can be used to improve Anthropic's models ([data usage](https://code.claude.com/docs/en/data-usage)). It is kept for 30 days when it cannot, and for five years when it can. On a Team plan it is not used, and is kept for 30 days. [What Claude sees](../README.md#data-sources-and-terms) says what is sent.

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

### Gemini

Google's models, paid by use. **Not yet checked against rolecrawl's own test adverts.** Nobody has yet run it with a real key either: it was built from Google's documentation.

- **Key:** `GEMINI_API_KEY`, from [Google AI Studio](https://aistudio.google.com/apikey). A new key can take a minute to work.
- **With a Google AI plan:** Pro comes with $10 of [credit for the API](https://developers.google.com/profile/help/benefits) each month, and Ultra with $40 or $100. Claim it [in AI Studio](https://blog.google/innovation-and-ai/technology/developers-tools/google-cloud-credits-gdp-ai-studio/). You have to put in $5 of your own first, and keep some of it there.
- **Turn billing on first.** On the free tier, Google uses what you send to improve its products, and people may read it. It asks you not to send personal information, and your evidence is that. In the European Economic Area, Switzerland and the UK, the paid rules cover the free tier too ([terms](https://aistudio.google.com/docs/terms)).
- **Cost:** about $2 for a full day with `gemini-helium`, the model rolecrawl picks, and with no research in it ([prices](https://aistudio.google.com/docs/pricing)). Gemini thinks at length unless told otherwise, and thinking is paid for. `review_effort = "medium"` makes it think less. rolecrawl cannot tell the free tier from the paid one, so it counts the cost of both.
- **Research:** no. Google's search cannot be kept off the sites that rolecrawl never reads, and its terms do not let the results be kept.
- **Your data:** with billing on, Google does not use what you send to improve its products. It keeps it for a limited time, to look for abuse ([terms](https://aistudio.google.com/docs/terms#data-use-paid)). rolecrawl asks it to store nothing beyond that.

### OpenAI

The GPT models, paid by use. **Not yet checked against rolecrawl's own test adverts.** Nobody has yet run it with a real key either: it was built from OpenAI's documentation.

- **Key:** `OPENAI_API_KEY`, from the [API keys page](https://platform.openai.com/settings/organization/api-keys). A ChatGPT plan does not pay for the API. But Pro and Business plans can claim [free API credit each month](https://developers.openai.com/api/docs/guides/chatgpt-api-credits), which can cover all of this.
- **Cost:** about $5 for a full day with `gpt-6.2-sol`, the model rolecrawl picks. With `gpt-6-luna` it is about $1. It is a smaller model, so read its verdicts with more care. To use that one for reviews alone, set `review_model = "gpt-6-luna"`, and `gpt-6.2-sol` as `draft_model` and `research_model` ([prices](https://developers.openai.com/api/docs/pricing)).
- **Research:** yes. OpenAI is told which sites rolecrawl never reads. Each address it reports is then checked, and research that names one of those sites is thrown away. So a company may be left without research, and still be paid for.
- **Your data:** OpenAI does not train on what you send through its API, unless you opt in. It may keep it for up to 30 days to look for abuse ([your data](https://developers.openai.com/api/docs/guides/your-data)). rolecrawl asks it to store nothing beyond that.
