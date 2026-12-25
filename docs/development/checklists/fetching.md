<!-- Diátaxis: reference -->
# Checklist: fetching and site terms

Use this for a new job source, a change to how a site is read, or any new outbound request. A `feat` in a module that fetches, and any change to `data/hosts.toml`, is Ask tier, as `scripts/check_change.py` works out. A new source is a `feat`, so it is too ([Workflow](../workflow.md)). If a change adds an outbound request under another type, raise it to Ask yourself, with `Tier: Ask` in the body. The sources are listed in [Sources](../sources.md).

<a id="asking-politely"></a>

## 🙏 Asking politely

- [ ] **Every request goes through `common.get()`,** which says who is asking, follows robots.txt and paces requests. `common.fetch()` is the same request, and also says why it failed. Each address a redirect leads to is held to the same rules: robots.txt, then the pause. Two things skip robots.txt. Your own addresses, such as `notify_url`, skip pacing as well. A public API that its operator publishes for others is read under its published terms, still paced (`documented_apis` in `data/hosts.toml`). The shipped entries count beside those in a user's own copy. One is added only with the page that publishes it.
  Source: project rule, the docstring of `common.get()`.
- [ ] **Every request names rolecrawl, its version and where to read about it** (`common.user_agent()`).
  Source: RFC 9309 section 2.2.1, "Crawlers set their own name, which is called a product token" and "The product token SHOULD be a substring of the identification string that the crawler sends to the service" ([RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.txt)).
- [ ] **robots.txt is followed for a page the user asked for too.** The watcher fetches it with nobody there, under the same name as every other request. When the site refuses, ask for the advert's text to be pasted.
  Source: project rule. RFC 9309 covers crawlers and says nothing of a page a person asks for. It says its rules "are not a form of access authorization" ([RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.txt)), so following them is a courtesy this project keeps.
- [ ] **Every request has a time limit.** `common.get()` gives 15 seconds unless told otherwise. That is for each read. A whole body gets 120 seconds (`common.in_time`). Anything else that waits on a network sets its own, such as `git` in `discover.py`.
  Source: clig.dev, "Allow network timeouts to be configured, and have a reasonable default so it doesn't hang forever" ([clig.dev](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md)).
- [ ] **When a server or network error keeps robots.txt out of reach, the whole site is off limits for that run.** The same goes for a robots.txt that answers "too many requests", once the wait it names has not helped. None of these is saved, so the next run asks again. So does the watcher, at the next advert it adds.
  Source: RFC 9309 section 2.3.1.4, "the crawler MUST assume complete disallow" ([RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.txt)).
- [ ] **robots.txt is read by `robots.py`, never by `urllib.robotparser`,** whose answers differ from one Python to the next. The first 500 KiB are read. Only the rules for rolecrawl and for `*` are kept, each once, so a hostile file costs little time and memory. Where a rule or an address can be read in two ways, the site's wish wins.
  Source: RFC 9309 sections 2.2 and 2.5, "The most specific match found MUST be used" and "The parsing limit MUST be at least 500 kibibytes" ([RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.txt)); [decision 0022](../decisions/0022-robots-txt-and-the-himalayas-api.md).
- [ ] **A cached robots.txt is used for no more than 24 hours** (`ROBOTS_DAYS` in `common.py`), on disk and in memory.
  Source: RFC 9309 section 2.4, "Crawlers SHOULD NOT use the cached version for more than 24 hours, unless the robots.txt file is unreachable" ([RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.txt)).
- [ ] **Requests to one site are spaced out, by the gaps in `data/hosts.toml` or the site's own Crawl-delay, whichever is longer.** A Crawl-delay counts up to `max_gap` seconds, in the same file. A site that answers "too many requests" gets the time it asks for, once, from every thread, whether it gives seconds or a date. It is left for the rest of the run after a second such answer. The same goes for one that asks for over a minute, or names no time. The watcher leaves it for an hour (`common.note_refusal`).
  Source: project rule, [Data sources and terms](../../data-sources.md#how-it-reads-a-site).
- [ ] **A fetch of another site connects only to public addresses, over `http` or `https`.** `common.OPENER` and `common.NO_REDIRECT_OPENER` check every address a host resolves to when connecting, and after every redirect. They use no proxy from the environment. In `src/rolecrawl/`, never open another site with `urllib.request.urlopen` or `build_opener`. Python's own opener also reads local files, FTP and `data:` addresses.
  Source: OWASP, Server-Side Request Forgery Prevention Cheat Sheet, "A second, unchecked DNS lookup between validation and connection can bypass these checks" ([OWASP](https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.md)); [Threat model](../threat-model.md#server-side-request-forgery).

<a id="which-sites"></a>

## 📡 Which sites

- [ ] **Public APIs and feeds only.** LinkedIn, Indeed, Glassdoor and Levels.fyi are never read, because their terms ban bots. They are listed in `common.NEVER_READ`, with their short links, and every AI that researches takes its blocked sites from it (`ai_claude_code.CC_BLOCKED`, `ai_anthropic.web_tools`, `ai_responses.request`). A country site of LinkedIn, Indeed or Glassdoor is known by its name (`NEVER_READ_NAMES`). The API takes no wildcard, so its list names each Glassdoor site. The list stays in the code. A user's copy of `data/hosts.toml` replaces the shipped one whole, so a list kept there could be lost. Check an address you were given against `common.never_read()` before fetching it.
  Source: project rule, [Data sources and terms](../../data-sources.md).
- [ ] **Before a new source is added, its terms and robots.txt are read.** [Data sources and terms](../../data-sources.md) then says how it is read, under what licence, and what credit it asks for. A source whose robots.txt turns automated readers away is skipped.
  Source: project rule, [Data sources and terms](../../data-sources.md), which records this for each source.
- [ ] **An address a source never published as an API is named as unofficial in [Data sources and terms](../../data-sources.md#what-it-reads),** because it can change without notice.
  Source: project rule, [Data sources and terms](../../data-sources.md#what-it-reads) (Workday and Workable).

<a id="what-comes-back"></a>

## 📥 What comes back

- [ ] **Everything a site returns is untrusted.** Check its format and size before use, never run it, and never use it as a file path without cleaning it.
  Source: OpenSSF, Security-Focused Guide for AI Code Assistant Instructions, "treat all external inputs as untrusted and to validate them" ([OpenSSF guide](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)).
- [ ] **A body is read a piece at a time, and one over `MAX_BODY` (50 MB) is no answer.** Read it with `common.read_capped()`, or with a size given to `read()`, never with an unbounded `read()`.
  Source: OWASP LLM10, "inputs do not exceed reasonable size limits" ([LLM10](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM10_UnboundedConsumption.md)); [Threat model](../threat-model.md#unbounded-consumption-llm10).
- [ ] **An address from outside is untrusted input too.** That covers an address from an advert, a page, a feed, a redirect, the registry or a note in the vault. It is fetched only through `common.get()`, `common.fetch()` or `direct.status()`, and never becomes a file path or part of a command.
  Source: OWASP, Server-Side Request Forgery Prevention Cheat Sheet, "verify the value against an allowed list of protocols (`HTTP` or `HTTPS`)" ([OWASP](https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.md)); [Threat model](../threat-model.md#server-side-request-forgery).
- [ ] **Text from a site that reaches the AI is marked as data** (see the [prompts checklist](prompts.md#what-goes-in)).
  Source: OWASP LLM01, indirect prompt injection ([LLM01](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM01_PromptInjection.md)).

<a id="testing-it"></a>

## 🧪 Testing it

- [ ] **No test uses the network.** Fake the other side: a saved response in the test, or a patched `common.get`.
  Source: project rule, AGENTS.md's Never list.
- [ ] **Each way of reading an advert has a test on a saved response.** Each kind of job board address has a test on a saved address.
  Source: project rule, [decision 0008](../decisions/0008-add-an-advert-by-hand.md).
