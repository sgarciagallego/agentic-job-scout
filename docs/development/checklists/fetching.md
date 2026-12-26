<!-- Diátaxis: reference -->
# Checklist: fetching and site terms

Use this for a new job source, a change to how a site is read, or any new outbound request. A `feat` in a module that fetches, and any change to `data/hosts.toml`, is Ask tier, as `scripts/check_change.py` works out. A new source is a `feat`, so it is too ([Workflow](../workflow.md)). If a change adds an outbound request under another type, raise it to Ask yourself, with `Tier: Ask` in the body. The sources are listed in [Sources](../sources.md).

<a id="asking-politely"></a>

## 🙏 Asking politely

- [ ] **Every request goes through `web.get()`,** which says who is asking, follows robots.txt and paces requests. `web.fetch()` is the same request, and also says why it failed. Each address a redirect leads to is held to the same rules: robots.txt, then the pause. Two things skip robots.txt. Your own addresses, such as `notify_url`, skip pacing as well. A public API that its operator publishes for others is read under its published terms, still paced (`documented_apis` in `data/hosts.toml`). The shipped entries count beside those in a user's own copy. One is added only with the page that publishes it.
  Source: project rule, the docstring of `web.get()`.
- [ ] **Every request names rolecrawl, its version and where to read about it** (`web.user_agent()`).
  Source: RFC 9309 section 2.2.1, "Crawlers set their own name, which is called a product token" and "The product token SHOULD be a substring of the identification string that the crawler sends to the service" ([RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.txt)).
- [ ] **robots.txt is followed for a page the user asked for too.** The watcher fetches it with nobody there, under the same name as every other request. When the site refuses, ask for the advert's text to be pasted.
  Source: project rule. RFC 9309 covers crawlers and says nothing of a page a person asks for. It says its rules "are not a form of access authorization" ([RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.txt)), so following them is a courtesy this project keeps.
- [ ] **Every request has a time limit.** `web.get()` gives 15 seconds unless told otherwise. That is for connecting and for each read. A whole answer gets 120 seconds, with its headers and the redirects before it (`connections.Limit`). Anything else that waits on a network sets its own, such as `git` in `discover.py`.
  Source: clig.dev, "Allow network timeouts to be configured, and have a reasonable default so it doesn't hang forever" ([clig.dev](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md)).
- [ ] **When a server error or "too many requests" keeps robots.txt out of reach, the copy read last holds, for up to 30 days** (`ROBOTS_OLDEST` in `web.py`). The file is asked for again an hour later. With no copy, the whole site is off limits until the second try, and then for the run. A copy never stands in for a site that no connection reaches, or for one at a private address.
  Source: RFC 9309 sections 2.3.1.4 and 2.4, "the crawler MUST assume complete disallow" and "SHOULD NOT use the cached version for more than 24 hours, unless the robots.txt file is unreachable" ([RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.txt)). Google does the same with the last good version, "for up to 30 days", after a 5xx or a 429 ([Google](https://developers.google.com/crawling/docs/robots-txt/robots-txt-spec)).
- [ ] **robots.txt is read by `robots.py`, never by `urllib.robotparser`,** whose answers differ from one Python to the next. The first 500 KiB are read. Only the rules for rolecrawl and for `*` are kept, each once, so a hostile file costs little time and memory. Where a rule or an address can be read in two ways, the site's wish wins.
  Source: RFC 9309 sections 2.2 and 2.5, "The most specific match found MUST be used" and "The parsing limit MUST be at least 500 kibibytes" ([RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.txt)); [decision 0022](../decisions/0022-robots-txt-and-the-himalayas-api.md).
- [ ] **A cached robots.txt is used for no more than 24 hours** (`ROBOTS_DAYS` in `web.py`), on disk and in memory. The one exception is the rule above, for a site that cannot give a new one.
  Source: RFC 9309 section 2.4, "Crawlers SHOULD NOT use the cached version for more than 24 hours, unless the robots.txt file is unreachable" ([RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.txt)).
- [ ] **Requests to one site are spaced out, by the gaps in `data/hosts.toml` or the site's own Crawl-delay, whichever is longer.** A Crawl-delay counts up to `max_gap` seconds, in the same file. A site that answers "too many requests" gets the time it asks for, once, from every thread, whether it gives seconds or a date. Its robots.txt waits for that too. It is left alone after a second such answer. The same goes for one that asks for over a minute, or names no time (`pace.note_refusal`). No program asks it before its time is over, as `rests.json` tells them all. That is five minutes when it named no time, and never more than a day ([decision 0077](../decisions/0077-a-rest-that-both-programs-keep.md)).
  Source: project rule, [Data sources and terms](../../data-sources.md#how-it-reads-a-site).
- [ ] **A job site that gives each company its own address is paced as one site** (`one_site` in `data/hosts.toml`), its robots.txt files included. One company's refusal stops requests to that company alone. Three in a row stop requests to their place, such as `recruitee.com` or one Workday data centre (`pace.place_of`). A new platform of this kind is added to the list with its reader. A test in `tests/test_pace.py` fails without it.
  Source: Crawlee, "each domain gets its own queue, delay, and backoff state" ([Crawlee](https://crawlee.dev/python/docs/guides/request-throttling)); [decision 0065](../decisions/0065-no-job-board-is-lost-to-a-busy-site.md).
- [ ] **An address that writes out its scheme's own port is the same site as without it,** for the pace, a refusal and robots.txt (`sites.without_own_port`). So is one whose host ends with a full stop. One with any other port is a site of its own. One that hides its port, such as `%3A443`, is not fetched (`sites.is_web`).
  Source: RFC 3986 section 3.2.3, "URI producers and normalizers should omit the port component and its ":" delimiter if port is empty or if its value would be the same as that of the scheme's default" ([RFC 3986](https://www.rfc-editor.org/rfc/rfc3986.txt)).
- [ ] **A refusal is never worked around.** No other name, address, proxy or browser is tried. The only answers to it are to wait, to ask less often, and to say in the run note what could not be read.
  Source: RFC 6585 section 4, "how long to wait before making a new request" ([RFC 6585](https://www.rfc-editor.org/rfc/rfc6585.txt)); project rule.
- [ ] **A company job board that could not be read is asked once more in the same run,** whatever its platform (`collect.to_ask_again`). A reader raises `SourceDownError`, never returns an empty list, so that the reason is known. A job board that is gone (404 or 410) or closed by robots.txt is not asked again. Nor is a job feed, which sets how often it may be read.
  Source: [decision 0065](../decisions/0065-no-job-board-is-lost-to-a-busy-site.md).
- [ ] **The daily audit reads a new platform or feed too** (`platforms` in `scripts/audit.py`), from job boards in the registry or in `MORE_BOARDS`. A test fails for a platform that has none. When a site closes or opens again, `CLOSED` there and the guides change together.
  Source: Martin Fowler, "Often running just once a day is plenty" ([Contract test](https://martinfowler.com/bliki/ContractTest.html)); [decision 0066](../decisions/0066-a-daily-check-of-every-job-board-platform.md).
- [ ] **A fetch of another site connects only to public addresses, over `http` or `https`.** `web.OPENER` and `connections.NO_REDIRECT_OPENER` check every address a host resolves to when connecting, and after every redirect. An address of this computer or its IPv6 network counts as private (`connections.is_at_home`). They refuse the ports of other services too, as a browser does (`REFUSED_PORTS`). They use no proxy from the environment. In `src/rolecrawl/`, never open another site with `urllib.request.urlopen` or `build_opener`. Python's own opener also reads local files, FTP and `data:` addresses.
  Source: OWASP, Server-Side Request Forgery Prevention Cheat Sheet, "A second, unchecked DNS lookup between validation and connection can bypass these checks" ([OWASP](https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.md)); [Threat model](../threat-model.md#server-side-request-forgery).

<a id="which-sites"></a>

## 📡 Which sites

- [ ] **Public APIs and feeds only.** LinkedIn, Indeed, Glassdoor and Levels.fyi are never read, because their terms ban bots. They are listed in `sites.NEVER_READ`, with their short links, and every AI that researches takes its blocked sites from it (`ai_claude_code.CC_BLOCKED`, `ai_anthropic.web_tools`, `ai_responses.request`). A country site of LinkedIn, Indeed or Glassdoor is known by its name (`NEVER_READ_NAMES`). The API takes no wildcard, so its list names each Glassdoor site. The list stays in the code. A user's copy of `data/hosts.toml` replaces the shipped one whole, so a list kept there could be lost. Check an address you were given against `sites.never_read()` before fetching it.
  Source: project rule, [Data sources and terms](../../data-sources.md).
- [ ] **Before a new source is added, its terms and robots.txt are read.** [Data sources and terms](../../data-sources.md) then says how it is read, under what licence, and what credit it asks for. A source whose robots.txt turns automated readers away is skipped.
  Source: project rule, [Data sources and terms](../../data-sources.md), which records this for each source.
- [ ] **An address a source never published as an API is named as unofficial in [Data sources and terms](../../data-sources.md#what-it-reads),** because it can change without notice.
  Source: project rule, [Data sources and terms](../../data-sources.md#what-it-reads) (Workday and Workable).

<a id="what-comes-back"></a>

## 📥 What comes back

- [ ] **Everything a site returns is untrusted.** Check its format and size before use, never run it, and never use it as a file path without cleaning it.
  Source: OpenSSF, Security-Focused Guide for AI Code Assistant Instructions, "treat all external inputs as untrusted and to validate them" ([OpenSSF guide](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)).
- [ ] **A body is read a piece at a time, and one over `MAX_BODY` (50 MB) is no answer.** Read it with `connections.read_capped()`, or with a size given to `read()`, never with an unbounded `read()`.
  Source: OWASP LLM10, "inputs do not exceed reasonable size limits" ([LLM10](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM10_UnboundedConsumption.md)); [Threat model](../threat-model.md#unbounded-consumption-llm10).
- [ ] **An address from outside is untrusted input too.** That covers an address from an advert, a page, a feed, a redirect, the registry or a note in the vault. It is fetched only through `web.get()`, `web.fetch()` or `direct.status()`, and never becomes a file path or part of a command.
  Source: OWASP, Server-Side Request Forgery Prevention Cheat Sheet, "verify the value against an allowed list of protocols (`HTTP` or `HTTPS`)" ([OWASP](https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.md)); [Threat model](../threat-model.md#server-side-request-forgery).
- [ ] **Text from a site that reaches the AI is marked as data** (see the [prompts checklist](prompts.md#what-goes-in)).
  Source: OWASP LLM01, indirect prompt injection ([LLM01](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM01_PromptInjection.md)).

<a id="testing-it"></a>

## 🧪 Testing it

- [ ] **No test uses the network.** Fake the other side: a saved response in the test, or a patched `web.get`.
  Source: project rule, AGENTS.md's Never list.
- [ ] **Each way of reading an advert has a test on a saved response.** Each kind of job board address has a test on a saved address.
  Source: project rule, [decision 0008](../decisions/0008-add-an-advert-by-hand.md).
