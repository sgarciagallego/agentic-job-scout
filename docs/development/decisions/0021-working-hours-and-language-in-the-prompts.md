<!-- Diátaxis: explanation -->
# 0021. Working hours and language in the prompts

## 🚦 Status

Accepted, 2026-12-22. Changed in part by [0033](0033-a-letter-gives-the-whole-length-of-experience.md), which says how a letter's opening gives someone's experience, and by [0037](0037-short-summaries-and-a-page-limit.md), which makes `cv_pages` a limit.

## 🧩 Context

An advert may ask for hours on another country's clock. The rules drop such an advert for everyone outside the US, when the hours are "EST", "PST" or "CST". The review prompt gives "PST hours" as a reason to answer No on location. Yet the same prompt answers Yes when the advert names your country. An advert open to Canada that keeps Toronto's hours meets both rules.

Hours are a term of the job. They do not say where someone may live, and people differ on which hours they would keep.

`locale` names the language Claude writes in for the review and the research. The two drafting prompts are given no language. The letter prompt asks for "their spelling", which is only known from samples of writing.

The drafting prompts also leave some points open, or answer them twice. The CV prompt asks for exactly `cv_pages` pages and for the master CV's length, while the master CV may hold everything someone has done. The letter prompt asks how a gap is being closed, whether or not the evidence says so. Some examples suit one hobby or one kind of product.

## 🎯 Decision

**Working hours are a doubt, never a reason to drop an advert on their own.**

- The gate passes an advert that names US hours. It notes the hours as a doubt when the location does not name your country, its region or anywhere.
- In the review prompt, hours elsewhere are No only when the advert names neither your country, nor its region, nor anywhere in the world. Otherwise Claude puts the hours in `eligibility_note`.

**Each drafting prompt is told the language, from `locale`.**

- The letter is written in it.
- The CV keeps the master CV's language, so nothing is translated. New words in an English CV follow the spelling `locale` names.

**Each point has one rule.**

| Point | Rule |
|---|---|
| Length of the CV | Exactly `cv_pages` pages. Cut what this employer has least use for, and never pad |
| A gap in the letter | Say how it is being closed only when the evidence does |
| What someone does | What they do now, or have just finished, such as a course |
| Where to see their work | Only when the master CV gives an address |
| Words and dashes | The letter prompt and the research that suggests its opening leave out the same ones |

Examples come from no one hobby or product, as [decision 0020](0020-defaults-that-suit-every-software-job.md) asks.

We rejected:

- **A table of time zones for each country.** It needs summer time, wide countries and every way of writing a zone. It would still guess at what someone would accept.
- **A setting for the hours you would keep.** `never` already takes such a rule in words.
- **Translating the CV.** A translated claim cannot be checked against the evidence word for word.

This was checked against the [prompts](../checklists/prompts.md), [CVs and cover letters](../checklists/applications.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Nothing is breaking, and nobody has to do anything.
- Adverts with US hours now reach the review, within `max_reviews_per_run`. Someone who wants none of them adds that to `never`.
- An advert that gives only "Remote" and US hours is still a No in the review. So the change mostly helps people in a country that the advert names.
- No schema changes. A copy of a prompt in `~/.config/rolecrawl/` keeps its own wording. [Customising](../../customising.md) says what such a copy lacks.
- The golden cases test the review for one country and one field. They cannot show that a letter got better: a person must read a draft.
