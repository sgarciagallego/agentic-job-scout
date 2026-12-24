<!-- Diátaxis: how-to -->
# Choosing an AI

One AI reads the adverts, researches the companies and writes your letters. This page helps you choose it, and says how to use one with a key. You name it in `ai_provider` in `config.toml`, and [Configuration](configuration.md) describes that and every other setting.

<a id="choose-in-a-minute"></a>

## 🧭 Choose in a minute

- **You pay for a plan with an AI already?** Use its program. The work counts towards your plan, and there is no other bill.
- **You have no plan?** Use a key. You pay for what is used, and `monthly_budget` stops it at an amount you choose.
- **You want the one that was checked?** Use Claude, by either way. Every other AI is marked in the last column.

| AI | `ai_provider` | You need | A full day costs | Researches companies | Trains on what you send | Checked on our test adverts |
|---|---|---|---|---|---|---|
| [Anthropic](#anthropic) | `anthropic` | A key | About $5 | Yes | No | Yes |
| [Claude Code](#claude-code) | `claude-code` | A Claude plan | Nothing more | Yes | You choose | Yes |
| [OpenAI](#openai) | `openai` | A key | About $5, or $1 with a smaller model | Yes | No | Not yet |

**A full day** is 100 adverts reviewed, 10 companies researched and 2 applications drafted. Your first days can be like that. A later day has far fewer new adverts, so it costs less.

These are estimates in US dollars, from each maker's prices on 24 December 2026. How long the AI thinks is the biggest unknown, and could double any of them. [Spend](how-it-works.md#spend) says how rolecrawl counts it.

**Not yet checked** means that nobody has yet run this AI on the adverts we test the review with. Read its first verdicts with care, and tell us how it did.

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

### OpenAI

The GPT models, paid by use. **Not yet checked against rolecrawl's own test adverts.** Nobody has yet run it with a real key either: it was built from OpenAI's documentation.

- **Key:** `OPENAI_API_KEY`, from the [API keys page](https://platform.openai.com/settings/organization/api-keys). A ChatGPT plan does not pay for the API. But Pro and Business plans can claim [free API credit each month](https://developers.openai.com/api/docs/guides/chatgpt-api-credits), which can cover all of this.
- **Cost:** about $5 for a full day with `gpt-6.2-sol`, the model rolecrawl picks. With `gpt-6-luna` it is about $1. It is a smaller model, so read its verdicts with more care. To use that one for reviews alone, set `review_model = "gpt-6-luna"`, and `gpt-6.2-sol` as `draft_model` and `research_model` ([prices](https://developers.openai.com/api/docs/pricing)).
- **Research:** yes. OpenAI is told which sites rolecrawl never reads. Each address it reports is then checked, and research that names one of those sites is thrown away. So a company may be left without research, and still be paid for.
- **Your data:** OpenAI does not train on what you send through its API, unless you opt in. It may keep it for up to 30 days to look for abuse ([your data](https://developers.openai.com/api/docs/guides/your-data)). rolecrawl asks it to store nothing beyond that.
