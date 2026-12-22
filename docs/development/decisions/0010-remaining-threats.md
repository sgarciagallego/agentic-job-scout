<!-- Diátaxis: explanation -->
# 0010. The threats still open after the follow-up round

## 🚦 Status

Accepted, 2026-12-21

## 🧩 Context

The [threat model](../threat-model.md) had three gaps that need a prompt, a setting or a new reason for a draft to fail:

- **Deep research could send the user's evidence out.** One request held the evidence, the advert, and the tools to search and fetch. A hostile advert could ask Claude to put that evidence into an address. OWASP describes this attack ([LLM01](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM01_PromptInjection.md)).
- **An advert could vouch for a number in a letter.** The claim check accepted any number found in the advert. An employer's figure could then pass as the user's own. A hostile advert can do this on purpose, and an honest one by accident.
- **Nothing limited calls on Claude Code.** `monthly_budget` applies only to the API. A device that kept writing cards could use up the user's plan.

OWASP says to give a model only the tools its task needs ([LLM06](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM06_ExcessiveAgency.md)). It also asks for rate limits and quotas ([LLM10](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM10_UnboundedConsumption.md)).

## 🎯 Decision

We will close each gap:

- **Deep research runs in two steps.** The web step gets the advert and the employer, with search and fetch, and nothing about the user. The writing step gets those findings, the advert, the evidence and the user's own words, with no tools.
- **A number that only the advert holds fails the claim check when its sentence is about the user:** "I", "my" or "me". In any other sentence, it is a warning.
- **Each call to Claude counts towards `max_calls_per_day`,** 400 unless the user sets another number. Calls then stop until midnight. The count covers both backends.
- **A research call on Claude Code stops after 50 turns.**

We rejected:

- **Search without page fetching.** The research is thinner, and a search can still carry the user's data to the search provider.
- **A list of allowed sites.** The employer's domains are unknown before the research starts, and news and review sites are needed too.
- **A warning for every number from the advert,** because nothing would then stop an invented claim.
- **Refusing every number from the advert.** Every letter that quotes the employer's own figures would fail, which honest letters often do.
- **A budget in dollars on Claude Code.** The figure estimates API prices, not the use of a plan. Claude Code also warns: "Spend can pass the cap" ([CLI reference](https://code.claude.com/docs/en/cli-reference.md)).
- **A second, smaller count for work that the vault starts.** It would keep the run going when cards use up the day. It is also a second setting, so it waits until one count proves too blunt.

A daily count needs no network and no estimate, and it resets by itself.

## 📈 Consequences

- Each deep research costs one more call, about a minute. The writing step cannot search for something it notices in the evidence.
- An honest quote of the employer's figures gets a line to reread. In a sentence about the user, it must be reworded.
- A flood of cards can use up the day, and then stop the user's own drafts and the next run until midnight.
- The advert is a stranger's text, and the writing step still reads it beside the evidence. With no tools, that step cannot send anything out.
- A page that Claude read can still steer a letter, inside its block. The letter draws on the employer's profile, so that remains.
