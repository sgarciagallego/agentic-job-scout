<!-- Diátaxis: how-to -->
[Guides](README.md) › [Get started](README.md#get-started) · 7 minutes to read

# Choosing an AI

Your AI assistant reads the adverts, looks up the companies and writes your letters. You choose which AI that is, and you can change it whenever you like.

[Install rolecrawl](install.md) first, as the commands here need it. Your choice is saved in `config.toml`, in `~/.config/rolecrawl/`, or `%APPDATA%\rolecrawl\` on Windows ([how to open it](your-files.md#open-your-settings)).

<a id="choose-in-a-minute"></a>

## 🧭 Choose in a minute

- **You pay for Claude, or for ChatGPT Plus or above?** Use its program, [Claude Code](ais.md#claude-code) or [Codex](ais.md#codex), and the work counts towards your plan.
- **You have no plan?** [Use a key](#use-an-ai-with-a-key), and pay for what is used. `monthly_budget` stops it at an amount you choose.
- **Your plan is ChatGPT Pro or Business, or Google AI Pro or Ultra?** It can give you credit for a key each month ([OpenAI](ais.md#openai), [Gemini](ais.md#gemini)).
- **You want nothing to leave your computer?** [Run a model on it](#use-a-model-on-your-own-computer). It costs nothing, and it makes more mistakes.
- **You cannot decide?** Take Claude, with a plan or a key. It is the only one that was checked on our test adverts.

### The AIs side by side

| AI | `ai_provider` | A full day costs | Looks up companies | Trains on what you send | Checked |
|---|---|---|---|---|---|
| [Claude Code](ais.md#claude-code)<a id="claude-code"></a> | `claude-code` | Nothing beyond your plan | Yes | You choose | Yes |
| [Codex](ais.md#codex)<a id="codex"></a> | `codex` | Nothing beyond your plan, Plus or above, unless you hold credits | No | You choose | No |
| [Anthropic](ais.md#anthropic)<a id="anthropic"></a> | `anthropic` | About $5 | Yes | No | Yes |
| [DeepSeek](ais.md#deepseek)<a id="deepseek"></a> | `deepseek` | About $0.30 | No | Until you opt out | No |
| [Gemini](ais.md#gemini)<a id="gemini"></a> | `gemini` | About $2 | No | Not with billing on | No |
| [Grok](ais.md#grok)<a id="grok"></a> | `xai` | About $2 | No | No | No |
| [Mistral](ais.md#mistral)<a id="mistral"></a> | `mistral` | About $0.70 | No | Until you opt out | No |
| [OpenAI](ais.md#openai)<a id="openai"></a> | `openai` | About $5 | Yes | No | No |
| [OpenRouter](ais.md#openrouter)<a id="openrouter"></a> | `openrouter` | About $5 | Yes | No | No |
| [llama.cpp](ais.md#llamacpp)<a id="llamacpp"></a> | `llama-cpp` | Nothing | No | No | No |
| [LM Studio](ais.md#lm-studio)<a id="lm-studio"></a> | `lm-studio` | Nothing | No | No | No |
| [Ollama](ais.md#ollama)<a id="ollama"></a> | `ollama` | Nothing | No | No | No |
| [Any other server](ais.md#any-other-server)<a id="any-other-server"></a> | `openai-compatible` | Ask its owner | No | Ask its owner | No |

### What the table says

- **A full day** is 100 adverts rated, 10 companies looked up and 2 drafts. Your first days can be like that, and later ones cheaper.
- **The costs** are estimates in US dollars, from the makers' prices on 24 December 2026. How long the AI thinks could double any of them.
- **"No" under "Looks up companies"** leaves that work out, and its cost too. [Another AI can do it](#an-ai-that-researches-no-companies).
- **"You choose" and "Until you opt out"** mean that you decide. [Each AI's own part](ais.md) says how, or links the maker's policy.
- **"No" under "Checked"** means that nobody has yet run it on the adverts we test with. Read its first verdicts with care.

<a id="use-an-ai-through-its-program"></a>

## 💻 Use an AI through its program

This is for a plan that you pay for already, with Claude or ChatGPT. rolecrawl starts the maker's own program, and asks it one thing at a time.

1. Install the program and sign in to it, on the computer where rolecrawl runs: [Claude Code](ais.md#claude-code) or [Codex](ais.md#codex).
2. Name the AI:

   ```sh
   rolecrawl init --only ai
   ```

3. Have five adverts rated, and read what it says of them:

   ```sh
   rolecrawl run --limit 5 --no-discover
   ```

The program could run commands and change files, but rolecrawl turns all of that off. It also leaves out [your own setup of the program](ais.md#what-the-programs-are-given).

<a id="use-an-ai-with-a-key"></a>

## 🔑 Use an AI with a key

A key lets rolecrawl use an AI without a plan, and its maker bills you for what is used.

1. Make a key at the address in [the AI's part](ais.md). If you can set a limit on spending there, do that too.
2. Give rolecrawl the key. This asks which AI to use, saves the key and tries it at once:

   ```sh
   rolecrawl init --only ai
   ```

3. In `config.toml`, set `monthly_budget` to the most you want to spend in a month, in US dollars. `20` is a good first figure.
4. Have five adverts rated, and read what it says of them:

   ```sh
   rolecrawl run --limit 5 --no-discover
   ```

Claude needs [one more package](ais.md#use-claude-with-a-key) before step 2. `rolecrawl status` shows what the AI has cost this month.

<a id="use-a-model-on-your-own-computer"></a>

## 🏠 Use a model on your own computer

Adverts, your evidence and your letters then stay on that computer.

1. Install [Ollama](ais.md#ollama), [LM Studio](ais.md#lm-studio) or [llama.cpp](ais.md#llamacpp), and download a model of at least 12 billion parameters.
2. Give the model a context of 32,768 tokens or more, as the program's part shows. The context holds the question and the answer together.
3. Name the AI, its address and the model:

   ```sh
   rolecrawl init --only ai
   ```

4. Have five adverts rated, and read what it says of them:

   ```sh
   rolecrawl run --limit 5 --no-discover
   ```

One advert can take minutes, and rolecrawl waits up to 20 for each answer.

### How far to trust a small model

In [a test of 22 open models](https://arxiv.org/abs/2602.14743), those with 12 and 27 billion parameters got a whole form right about half the time. One with 8 billion did so about a third of the time.

So read its verdicts with care, and have another AI write your letters. That one is sent your evidence, and needs its own plan or key:

```toml
draft_provider = "claude-code"
```

<a id="switch-claude-backend"></a>
<a id="switch-to-another-ai"></a>

## 🔄 Switch to another AI

1. Set the new one up as above, by [its program](#use-an-ai-through-its-program), [a key](#use-an-ai-with-a-key) or [your own computer](#use-a-model-on-your-own-computer).
2. If your runs are scheduled, start them again:

   ```sh
   rolecrawl schedule
   ```

- **To go back,** do the same with the AI you had. Its key can stay where it is, as only `ai_provider` chooses the AI.
- **If you named a model yourself,** in `review_model`, `draft_model` or `research_model`, step 1 takes out one that the new AI does not have.
- **To use another AI for one kind of work only,** leave `ai_provider` as it is. Set `draft_provider` for CVs and letters, or `research_provider` for companies.

<a id="an-ai-that-researches-no-companies"></a>

## 🔍 An AI that researches no companies

LinkedIn, Indeed, Glassdoor and Levels.fyi ban bots, so an AI may search the web here only if it can be kept off them. Its maker's terms must also let rolecrawl keep what it finds.

With one marked "No", adverts are still rated and letters written. You do without this:

- A role has no notes on its company, and a letter has less to say about why you want to work there.
- The run note asks you to check that each employer hires where you live.

To have the research too, name an AI that can do it. It needs its own plan or key:

```toml
ai_provider = "gemini"
research_provider = "claude-code"
```

<a id="what-any-ai-can-get-wrong"></a>

## 🤔 What any AI can get wrong

Every AI here makes mistakes, the checked one too. What you send is your own statement, so read it before anyone else does.

| It can | So |
|---|---|
| Rate a job too high or too low | Read the advert yourself. The [run note](board-reference.md#the-run-note) lists jobs it turned down, with the reason |
| Be wrong about a company, or out of date | Look up what matters to you on the company's own site |
| Say more than you have done | Read each sentence of a draft. [The checks](checks.md) find numbers and tools that are not yours, but not every claim |
| Be misled by an advert, which a stranger wrote | Do not act on what an advert tells the AI to say. [What a draft may hold](application-rules.md#what-a-draft-may-hold) has the limits |

[Compare the ratings with your decisions](look-back.md#calibration) once you have turned some jobs down. It shows whether to trust them more, or less.

<a id="the-ais-one-by-one"></a>

## 🤖 The AIs, one by one

[Each AI has its own part](ais.md): what you need, the model rolecrawl picks, its cost, and what its maker does with your data.

---

[All guides](README.md)
