<!-- Diátaxis: how-to -->
# Adding an AI

How to let rolecrawl use one more AI. That is a program with a plan of its own, a service reached with a key, or a server on your own network. [Decision 0049](decisions/0049-any-ai-can-do-the-work.md) says why it is built this way. Every change to an AI is Ask tier, and owes the [prompts checklist](checklists/prompts.md).

<a id="check-that-it-can-be-used-at-all"></a>

## 🚧 Check that it can be used at all

An AI reads a stranger's advert beside your evidence. So it has to clear all five of these before any code is written:

1. For a review or a draft it can read no file, run no command and open no page.
2. A person's own instructions, hooks, plugins and servers for that AI do not load.
3. The question never goes in as an argument, which other users of the computer can see. It arrives whole, or is refused before it is sent.
4. An answer that was refused or cut short can be told from a whole one.
5. What the program saved of the question on the disk is deleted after each call.

Test a program against a stand-in for its server that asks it for a shell command. The option that looks right is often not the one that works. For a service, the first two hold when no tool is sent with the question.

It may research companies only if it can be kept off every site in `common.NEVER_READ` and `common.NEVER_READ_NAMES`.

<a id="what-to-write"></a>

## 🧱 What to write

| An AI that | Needs |
|---|---|
| Speaks a protocol that a module here already speaks | [A row](#the-row), and [prices](#the-prices) if it is paid by use |
| Speaks another one, or is a program | The same, and [a module](#the-module) with one function, `ask` |

The row alone puts the AI in the choices of `ai_provider`, `research_provider` and `draft_provider`, and its keys in [the key file](../files.md#the-key-file). It also gives setup and every message the right words. Nothing in `llm.py`, `review.py`, `research.py` or `draft.py` changes. If something there has to, put the difference in the row or the module instead.

`llm.py` does the following for every AI, so no module repeats it:

- the count of the day's calls, the month's budget and the prices
- the choice of the AI and the model
- the message for each fault
- the check of each answer against its form, with one more try
- the refusal of a question that is too long, or of research by an AI that has none

### The row

Add a `Provider` to `PROVIDERS` in `ai.py`. The comment beside each field there says what it holds. These need some thought:

| Field | What to know |
|---|---|
| `name` | What people write in `config.toml`. Lower case with hyphens, and never renamed afterwards |
| `label` | The name in a sentence, such as "Claude is signed out." |
| `keys` | The variables its maker names, best one first. A program's row has none, as no program is given a key |
| `sign_in_short`, `look_short` | What an alert says to do about a refused sign-in or account, each as one short sentence. Leave out the first when a new key is all it takes, and the second when `Status.md` is the place to look |
| `sign_in_server` | `sign_in` for the container, where nobody can sign in to a program. Fill it in for an AI on a plan that takes a token |
| `billed` | True when each call costs money. `monthly_budget` applies then, and it needs prices |
| `pick` | The model used while no setting names one. Leave it empty when there is no sound choice, and the settings ask for one |
| `models_start` | How the names of its models start. It lets rolecrawl notice a model left behind after a switch. Leave it empty for a server that can hold any model |
| `own_server`, `start`, `room` | For a server on a person's own computer. `ai_url` can move it, and its `key_optional` is true. `start` says how to start it, and `room` how to give its model room for a whole question |
| `first_know`, `a_day`, `checked` | What `./rolecrawl init` says of it when it asks which AI to use. `first_know` is what someone could regret not knowing before they choose it, and `a_day` what a full day costs. A test compares the last two with the table in [Choosing an AI](../choosing-an-ai.md#choose-in-a-minute) |
| `web` | True only for an AI that can search and be kept off the sites above. Without it, roles are prepared from the advert and the evidence alone, with no more to do |
| `longest` | The most bytes of a question that arrive whole, when its maker gives a limit or a test found one |

### The prices

An AI paid by use needs a table in `src/rolecrawl/data/models.toml`, named `[prices.<name>]`. Give it a line for each model, and `web_search` if each search costs extra. Say in a comment which page the prices come from, and the day you read it. A model with no line is counted at the dearest price in the table, so a budget never stops too late.

### The module

Name it `ai_<something>.py`, after the program or the protocol. `ai_anthropic.py` is for Anthropic alone, as Anthropic's own package gives it the key and the address. Give it a line in the layer `shared` of `scripts/layers.toml`. A module has one function that others call:

```python
def ask(provider: Provider, question: Ask) -> Answer:
    """The answer, or a Failed that says why there is none."""
```

`Ask`, `Answer`, `Usage` and `Failed` are in `ai.py`, with a comment for each field. The rules that do not show there:

- **One request for each call of `ask`.** Try again inside it only when nothing was used up.
- **`searches` is 0 for a review or a draft.** It then gets no tool of any kind. If the AI tried one all the same, raise `USED_TOOLS`.
- **Give back the text of the answer as it is.** With a `schema` it has to hold the JSON and nothing round it, so take a code fence off. Never read the JSON: `llm.py` does.
- **Pass on a cost that the AI gives.** Set `usd` in `Usage`, and it counts in place of the prices.
- **Count each token once.** `sent` holds neither `stored` nor `cached`. Some services count cached tokens inside the ones sent, so take them out.
- **Get the key from `ai.key(provider)`,** each time. It raises `NO_KEY` when none is set. Keep the key out of every log, message and argument.
- **Send no evidence in an argument,** and put none in an error.

#### When there is no answer

Raise `Failed(fault, detail, usage)`. The names of the faults are in `ai.Fault`, and the words people read are in `llm.WORDS`. `usage` is what was paid for all the same.

- **The fault decides what happens next.** Those in `ai.ONE_QUESTION` fail that question alone. Any other stops the run and pauses the cards. So a fault about one advert must never raise one that stops everything, nor the other way round.
- **`detail` is what the AI said,** and only a file in the logs folder holds it. For `MISSING` and `BLOCKED` it is the message itself, so write it in rolecrawl's own words, with what to do.
- **Read the fields of an error first and its words last.** `ai.fault_in` takes a table of statuses and words, in lower case. Leave out any word with an apostrophe, as some makers write the curly one.

#### A program

Find it with `ai_program.find` and start it with `ai_program.run`, which is the only place that may start one. `run` gives it an empty, private folder, takes every AI's key out of its environment and ends it when it takes too long. Start from `ai_program.environment()`, and take out any other name it must not see.

When the program can say whether you are signed in without a question to its AI, add `signed_in(provider, wait)`. It gives True or False, or None when the program does not say. `status` and `doctor` ask it, and so does a draft before it moves the card. It has to change nothing.

#### A service

The one function that opens a connection has to ask `ai_program.switched_off()` first, and refuse a redirect. A key sent on to another address would be lost.

<a id="test-it"></a>

## 🧪 Test it

No test starts an AI or reaches the network. `ROLECRAWL_NO_AI` is set for every one. A test with a stand-in lifts it with `support.ai_allowed()`. While it is set, code must not look for an AI's program either: your computer may have it, and GitHub's do not.

1. Record what the AI really answers, and keep it in `tests/ai/<name>/`. Take out anything about you or your account. Where you cannot record something, build it from the maker's documentation and say so in the test.
2. Put the tests in `tests/test_ai_<name>.py`. A stand-in for a program is a small script on a `PATH` of the test's own.
3. Cover each of these:
   - a good verdict, and a good piece of writing
   - each fault it can give, and that a failure of one question stops nothing else
   - an answer that is empty, cut short or refused, but arrives as if nothing were wrong
   - a question with a made-up name, key and line of evidence, none of which is in an argument, a log or an error
   - for a program, every switch that keeps its tools and a person's own files away, by name
4. Run `python3 -m unittest tests.test_ai tests.test_llm`. They go through the table, so they check your row as well.

`tests/test_llm.py` also reads the source of every module that can reach an AI, and fails until its lists know yours:

| List | What to add |
|---|---|
| `AI_IMPORTS_OF` | What your module imports that the others do not, such as `http.client` |
| `AI_ALLOWED` | The function that looks for the program, and the one that starts or sends |
| `SENDERS` | The name of the function that sends, for a module that opens connections |

<a id="finish-it"></a>

## ✅ Finish it

1. Run `python3 scripts/build_reference.py`, which puts the new choice in the settings template and its schema.
2. Add the AI to `ai_provider` in [Configuration](../configuration.md#how-the-ai-reviews), and its keys to [Environment variables](../commands.md#environment-variables).
3. Give it a part in [The AIs, one by one](../ais.md), with the same lines as the others. Give it a row in [the table that compares them](../choosing-an-ai.md#choose-in-a-minute) too.
4. Add its limits to the [threat model](threat-model.md).
5. Run the golden cases with it. Until all nine come out right three times in a row, both pages say "no" under "Checked". The result counts for that model alone. Then set `checked` in its row.
