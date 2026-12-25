<!-- Diátaxis: explanation -->
# 0020. Defaults that suit every software job

## 🚦 Status

Accepted, 2026-12-22. Changed in part by [0026](0026-a-rule-drops-only-what-it-is-sure-of.md), which counts a rate against the floor, and keeps a fixed-term role for someone who takes contracts. Also by [0050](0050-setup-in-six-questions.md): job titles stand in for strengths until you give them.

## 🧩 Context

rolecrawl is for software jobs of any kind, in any country its sources cover. Some defaults suit one kind better than others. A feed limited to one category hides other jobs. A list of tools from one field misses an invented claim in another. Examples from one field or country fit other people less well. A rule that drops every contract advert hides them from someone who wants one. A search that `init` adds by itself is one the user never chose.

## 🎯 Decision

We will favour no specialism in a default, a list or a prompt. What differs between people is a setting. Each change takes the simplest form that does this.

| Area | Decision | What changes for a user | Test |
|---|---|---|---|
| Old settings files | `init` adds no searches, keywords or fields of its own. It asks for `search_terms`, offering the job titles that are plain words. With `--defaults` it uses those titles, or stops and names the setting | Nothing, unless an old settings file has not been converted | An old file ends with every required setting, or a stop that names `search_terms` |
| We Work Remotely | Read its front-end, back-end, full-stack and DevOps feeds. Keep each advert once, with its contract type | More adverts to filter | Four saved feeds give each advert once; one failed feed loses only its own |
| Remotive | Ask for every active job, and let the rules filter | Nothing, unless the feed adds other kinds of job | The address has no category; a job of another kind is dropped by title |
| `tools.toml` | Keep every entry, group them by field, and add the common tools of the other fields | A draft may be held for a tool that `Evidence.md` does not name | A tool from each group is caught in a letter |
| `gap-labels.toml` | Keep only years of experience and seniority. Count the user's own `outside_field` too | Fewer general labels in the calibration report | A gap in `outside_field` is counted, and "backend" is not when it is absent |
| Drafting prompts | Examples from no one field, such as "cut the monthly report from two days to an hour" and "CI" for "continuous integration" | New drafts only | The prompt tests, and a draft read by a person |
| Review prompt | "Duties next to their field that they have not led", "years of a tool they have never used", and `<town>` in place of a real one | Some borderline verdicts may change | The golden cases |
| Research prompts | "Independent certifications, such as B Corp or ISO 27001", and "the country's company register" | New company notes only | The prompt and its schema still agree |
| First questions in `init` | Your strengths are not asked for. Your job titles stand in until you give them ([0050](0050-setup-in-six-questions.md)) | Nothing | An empty `strengths` rates by your job titles; `--defaults` gives valid settings |
| Employment | A new setting, `employment_types`: any of permanent, fixed-term, contract, part-time and internship. The default is permanent. The rules drop an advert that surely names a type not on the list, and the verdict can name each one | A few adverts change sides, because the job board's own words are now read whole. "Permanent contract" passes, and "freelance" is dropped. The text drops an advert only when it surely names this job's terms. So "day rate" or "we support part-time study" now goes to Claude. Otherwise nothing until they change it | Each type passes when it is listed and drops when it is not |

The tool list needs a source anyone can check. New entries come from two. One is the technology section of the [Stack Overflow Developer Survey](https://survey.stackoverflow.co/2025/technology), for tools that 5% or more of respondents use. The other is the "In Demand" software for software and data occupations in [O*NET](https://www.onetcenter.org/database.html). The file credits O*NET, as its [licence](https://www.onetcenter.org/license_db.html) asks. Names too general to match, such as "C" or "Make", stay out. The two gap labels need no outside source: they are conditions that an advert in any field can set.

The employment types follow Google's list for [job postings](https://developers.google.com/search/docs/appearance/structured-data/job-posting), without volunteer and daily work.

We rejected We Work Remotely's "All Programming" feed, because it holds only the newest 25 adverts. We also rejected a setting for each site's category: `job_titles` already says what a person wants.

## 📈 Consequences

- **None of this is breaking.** Nobody has to do anything after upgrading. Copies of prompts and lists in `~/.config/rolecrawl/` still win, so they keep the older wording.
- **The feeds hold more.** The four together hold many times more adverts than one. Reading them is three more requests.
- **The calls to Claude keep their limits.** The rules still filter first. More adverts pass them than from one feed. `max_reviews_per_run` and `max_calls_per_day` still apply.
- **The first run takes longer.** For each employer it does not know, it tries up to 27 addresses to find the original advert. It remembers a miss for seven days.
- **We Work Remotely is credited** with the other sites in the README, because its [feed page](https://weworkremotely.com/remote-job-rss-feed) asks for a link.
- **Notes need no conversion.** `employment` stays text. The board, its views and the CSV export show the new values, and no filter reads them. A role already tracked keeps its value.
- **Pay stays yearly.** `salary_floor` and the market estimate are for yearly, permanent pay, so a day rate is shown as advertised.
- **The golden cases cover web jobs only.** They can show that the review did not get worse for those. They cannot show that it got better for others.
