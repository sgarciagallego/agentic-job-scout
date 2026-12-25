<!-- Diátaxis: explanation -->
[Guides](README.md) › [Look it up](README.md#look-it-up) · Go to the part you need

# How the pipeline works

Each stage in detail, and why it works the way it does. For the setup, see the [README](../README.md#quick-start), and for what to do each day, [Daily use](daily-use.md). The commands, notes and files are listed in [Reference](reference.md).

You need not read it from top to bottom. The table shows the whole of it. The stages come next, in the order a run takes them. The parts after them each explain one piece, such as the board, the watcher or drafting.

<a id="the-stages-at-a-glance"></a>

## 🧭 The stages at a glance

| # | Stage | Who | What happens |
|---|---|---|---|
| 0 | [Discover](#0-discover) | `discover.py`, when due | Sweeps a public registry of more than 35,000 company job boards. Adds the ones with a matching role to your list |
| 1 | [Collect](#1-collect) | `collect.py`, straight after | Downloads every advert from the company job boards on your list, over 1,300 to start, and from eight job feeds |
| 2 | [Filter](#2-filter) | `gate.py` | Drops adverts that break one of your rules, such as the title, the place or the pay, and those already reviewed |
| 3 | [Review](#3-review) | The AI (`review.py`) | Rates skills fit (High, Medium or Low) and eligibility against your `Evidence.md` |
| 4 | [Pay](#4-pay) | `pay.py` | Finds the advertised pay, or an estimate from the company's other adverts. In the UK, the market rate comes next. Otherwise it is Unknown |
| 5 | Add | `publish.py`, `research.py` | Gives each eligible High and Medium role a folder in the tracker, with [company research](#company-research). Writes the run note |
| 6 | Choose | You | Move each card to To draft or Not applying |
| 7 | [Draft](#drafting) | The AI (`watch.py`, `draft.py`) | Researches the company in depth, then writes the CV and the cover letter |
| 8 | Check | `check_docs.py`, `draft.py` | Checks page counts, the application rules, every claim against your evidence, and whether the letter answers what the employer wants most |
| 9 | Submit | You | Apply on the company's site, and move the card to Applied |

Stages 0 to 5 run on their own, on the days and at the times you choose.

<a id="0-discover"></a>

## 🔭 0. Discover

A run can only read the job boards it knows. Discovery finds more of them. At the start of a run, when it's due (`discover_every_days`, daily by default), `run.py` starts `discover.py` and waits for it. A preview (`--no-review` or `--dry-run`) never starts it.

Discovery sweeps the career-ops employer registry, a public registry of more than 35,000 company job boards, including Workday, under CC BY 4.0. It checks each job board's titles and locations only. A company with a role your title and location rules would keep is added to your own list, `companies.json`. It is in your data folder ([Where your files live](reference.md#where-your-files-live)). Collection starts as soon as the sweep ends, so the same run reads the new job boards in full.

Its log is `discover.log` in the logs folder: `~/.local/state/rolecrawl/logs/` on Linux and macOS, `%LOCALAPPDATA%\rolecrawl\state\logs\` on Windows. A failed sweep never stops the run.

- It asks few job boards at once, because these are shared public APIs, and stops after 40 minutes. It then ends at once, without waiting for a job board that has yet to answer.
- Job boards never checked go first, then those checked longest ago, so a sweep cut short carries on the next day.
- Job boards that give no answer are skipped for a week (`registry_status.json`, in your state folder).
- The registry itself is downloaded again weekly (`registry.json`, in your cache folder).
- A registry row whose slug holds characters its platform's addresses never use is left out ([Company lists](configuration.md#company-lists)). Anyone can propose a row, and its slug becomes an address.

<a id="1-collect"></a>

## 📥 1. Collect

Pulls every advert from:

- **The company job boards on your list,** over 1,300 to start and more as discovery finds them. They're on Greenhouse (with pay ranges), Ashby, Lever (with pay ranges, including its EU job boards), Workable, Recruitee, Personio, Teamtailor, Breezy, HiBob and Workday. SmartRecruiters and Pinpoint job boards are skipped while their robots.txt turns automated readers away. Workday job boards cannot be listed in full, so they're searched for your `search_terms`.
- **The job board of every role in your tracker,** so closed roles can be spotted. Roles with Workable's short link are left out ([Closed roles](#closed-roles)).
- **Feeds:** Himalayas, Jobicy, Remotive, We Work Remotely, RemoteOK, Arbeitnow, Hacker News "Who is hiring" and Workable search. The searchable ones are asked for your `search_terms`, filtered to your country where they allow it. The others are read whatever your field is, and [your rules](#2-filter) keep the titles you want. We Work Remotely is read through its front-end, back-end, full-stack and DevOps feeds. An advert in more than one is kept once. A run reads the feeds only when six hours have passed since the last run that did, as their terms ask. `./rolecrawl collect` does not read them. So a second run on the same morning leaves them out.
- **Your watchlist** (`watchlist` in `config.toml`): companies you name, checked every run. A careers page on a supported ATS (applicant tracking system, the software an employer takes applications with) is read as that job board. Any other careers page is read for schema.org `JobPosting` markup, the structured data many careers pages publish for Google. That's read on the page itself and on up to 30 job pages it links to.

### The employer's own advert first

The employer's own careers page holds the original advert, and it is where an application goes in the end. A copy elsewhere can be cut short or out of date. So each advert that passes your rules and was found on a job feed or another job board is checked:

1. If the job board already links to the employer's ATS, that link is kept. The ATS is told from the address: Ashby, Greenhouse, Lever, Workable, Recruitee, Pinpoint, Personio, HiBob, Workday, SmartRecruiters, Teamtailor and Breezy. A Teamtailor or Breezy job board on the employer's own domain cannot be told from its address.
2. Otherwise the company's own job board is looked for, using slugs guessed from its name. The platforms tried are Ashby, Greenhouse, Lever, Workable, Recruitee, Teamtailor, Personio, Pinpoint and HiBob. If the same role is there, the advert switches to the employer's own. An advert from Himalayas keeps its link, because [its terms](https://himalayas.app/api) ask for that link on every application. Its text, pay and place still come from the employer's advert, and `Index` shows that page as "Employer's own page".
3. A job board where the role was found is added to your `companies.json`, so the company's later roles come direct.
4. A role with no advert on the employer's own job board keeps the job board's link. Its note says so, and the run note lists it under "Only on job boards". A company with no advert of its own is left for a week before it's looked up again (`direct_misses.json`).

<a id="coverage-what-the-pipeline-cannot-see"></a>

### What the pipeline cannot see

No crawler sees every job, so the run note measures the gap instead of hiding it. The first three are at the end of its **Sources** section, and the last has a section of its own:

- **On the employer's own job board:** of the roles that passed the rules, how many were on an employer's job board the pipeline reads. They were either found there, or found on a job board and then matched. The rest were only on job boards. A falling share means employers are posting where the pipeline cannot look.
- **Only seen on job boards (last 30 days):** each company seen only there, with its latest role and the days it's been seen (`board_only.json`). These are the employers to look up by hand: add a careers page to `watchlist`, or note the platform they use.
- **Platforms the pipeline cannot read yet:** each new company seen only on job boards is checked against Join and Jobvite. Both can be asked whether a company has an account. A platform that keeps coming up is the next reader to write. These checks follow robots.txt, are spaced out and wait out a "too many requests" answer, like every other request ([How it reads a site](data-sources.md#how-it-reads-a-site)). Rippling blocks scripts, and BambooHR, Homerun and Factorial answer the same for any company name, so they cannot be detected this way.
- **Check by hand:** the careers pages in `manual_check` in `config.toml`, for sites no reader can handle. One kind is a page that shows its jobs only after a script has run.

A part a source leaves out, such as a city, a work setup or a currency, is left out of the advert's location and pay. So a remote role with no city reads "(Remote)".

Each advert's posting date is kept as a calendar date, whatever form its job board or feed writes it in. A date that cannot be read is left blank, as when the source gives none. Such an advert is never marked down as long open, and its note gives no posting date.

Job boards have no way to say what's new since yesterday, so everything is fetched and the next stages skip what's been seen. Every fetch connects only to public addresses, over `http` or `https`. The address is checked when connecting, so a redirect or a second DNS answer cannot reach a private or local address. A redirect also follows the robots.txt and the pause of the site it leads to. An answer over 50 MB, or one that takes over two minutes to arrive, is cut off. A proxy in the environment is not used. Text hidden in an advert (invisible styles, zero-width characters) is removed, so it cannot steer the review. The first 200,000 characters of an advert's text are kept, over ten times what the AI is shown.

An advert with no title or no link is left out. So is one with a part in a form rolecrawl cannot read. The log says how many were left out and from which source, and the rest are kept. A role you track on that job board is not marked closed that day, as the advert left out may be its own. Control characters are removed from every advert, as a note or a terminal could read them as commands. Text in any language stays, and so do emoji. The one loss is in the advert's own text. Two characters no one can see are removed there, U+200C and U+200D, as hidden text can use them. Persian and some Indian languages spell words with them, and a joined emoji can come apart.

A company, a title, the pay or the employment is cut at 500 characters, and a place at 5,000. An advert with a cut part is read like any other. One whose link is over 5,000 characters is left out.

<a id="2-gate"></a>
<a id="2-filter"></a>

## 🚧 2. Filter

Rules only, no AI, so it's cheap and repeatable. An advert is dropped for the first rule it breaks:

1. **Title:** it must contain one of your `job_titles` and none of `title_exclude`. A job title of two or three words is found in any order, with up to one other word between them. So "iOS developer" finds "Software Developer, iOS" too. A title that matches `core_titles` only gets the narrower `core_title_exclude`, so "Frontend Platform Engineer" survives "platform".
2. **Within reach:** this applies if you'd take hybrid or on-site work (`work_setup`).
   - A location that names one of your `commutable` places skips the remote rules that follow. A town's other names count, such as Bangalore for Bengaluru, when `same_town` in `data/places.toml` lists them.
   - A location marked "Hybrid" or "On-site" must be a kind you picked.
   - A hybrid advert that asks for more office days a week than `office_days_max` is dropped as **too many office days**.
   - If you left remote out, every other role is dropped as **not in reach**.
3. **Location:** it must name an acceptable place, and more than a blocked one alone. An empty location names none, so a run drops the advert here.
   - A state of your own country passes when the advert plainly says it is remote. So does its code, as in "Perth, WA".
   - A town on no list passes too when the advert plainly says it is remote, with a doubt for the review. "Leipzig" with "up to 100% remote" is one.
   - A town known to be abroad is dropped, and so is one with another country's state code, such as "Denver, CO". Your own country's name or code wins over a state's, as in "Chennai, TN, IN".
   - The advert's own text wins over its location, here and in the next rule, when it says people in your country may do the job. It asks them to live there, or to have the right to work there. "Based in the UK, Germany or Spain" keeps "Berlin (Remote)" for someone in the UK, with a doubt for the review.
     - The advert or its location must say plainly that the role is remote.
     - A mention is not enough: an office, customers, a team or working hours in your country. Nor is "anywhere in Europe except the UK".
     - Nor is a privacy notice, or a line that the employer will verify the right to work of whoever it hires.
     - "Remote within the UK" in the text does not count, nor does a whole region such as Europe.
     - If you set `locations_ok`, that list decides alone.
4. **Remote elsewhere:** remote, but only within another country or region. "France (remote)" is dropped for someone in the UK.
   - The location must name a country, a state or a town that `data/places.toml` lists, and nothing in your country, its region or anywhere.
   - A place on no list is only unknown. "Galway (Remote)" goes on to the review with a doubt.
   - A name that your country shares with another, such as London for someone in Canada, never drops an advert.
   - A name inside a longer one does not count: "Northern Ireland" is not Ireland.
   - "EU" counts only for countries in the EU, so it fails for the UK.
   - If you set `locations_ok`, it replaces the list: a remote advert is then dropped when its location names any place outside yours.
5. **Not remote:** "Hybrid" or "On-site" in the location drops it, unless the advert plainly says the role is remote ("This role is remote", "fully remote", "remote within" your country). Outside the remote-only feeds, "remote" must appear somewhere. "Work from home", "WFH", "Homeoffice" and "Télétravail" in the location say the same.
6. **Employment type:** the advert surely names a kind of employment, and none of your `employment_types`. Anything less sure passes, and the AI judges it.
   - The job board's own field is read first. "Contract or permanent" passes if you accept either.
   - "Perm", "unlimited", "indefinite" and "open-ended" in the field mean permanent. "Full-time, Contract" can be either, so the field alone never drops it. "Full-time contract" is a contract.
   - The text is read only when the field leaves it open. Two kinds of wording count. One is the kind just before "role", "position", "contract", "basis" or "engagement", as in "contract role". The other is "inside IR35" or "outside IR35", the UK's tax terms for contract work.
   - A role called only fixed-term or temporary passes when you accept contract work, as many employers mean the same by both.
   - The French "temps plein" is full-time, and "temps partiel" part-time.
   - "This is not a contract role" is ignored. If you accept permanent work, a text that says "permanent" passes.
   - An advert that says "full-time" too is never dropped for "part-time" in its text.
   - Pay by the day or the hour never drops an advert here.
   - The title is not read for this. "Contract Automation" can be what the job is about, so the AI decides.
7. **Restricted elsewhere:** the advert limits the role to somewhere that leaves you out, whatever its location says.
   - That covers residence, right to work, citizenship or a "Remote (US)" label.
   - A notice for the people of one place is no limit, such as "If you are based in New York, the salary range is ...".
   - Working hours never drop an advert here. US hours are passed on to the review as a doubt, unless you live in North America. In the review, hours in another time zone can leave a role out when the advert names no place you can work from ([Eligibility](#eligibility)).
   - The places come from your `country` (or `locations_blocked`), and the EU counts from outside it.
   - Another country in your own region never drops an advert here. Words such as "must be based in Germany" go to the review as a doubt.
   - A sentence that also names a place you can work from ("based in the US or the UK") passes. So does an advert that says in another sentence that people in your country may do the job.
   - So does a company that is only based abroad.
8. **Missing a must-mention word:** none of `advert_must_mention` anywhere in an advert longer than 300 characters. Skipped when the list is empty.
9. **Pay under the floor:** stated pay in your currency, or other currencies in the pay field converted at rough built-in rates (`fx_to_usd` overrides them).
   - It is the same reading as [the note's](#4-pay).
   - Pay by the day, hour or month counts only from the pay field, and only when a full year of it is under the floor. A full year is 260 days, 2,080 hours or 14 months.
10. **Off-stack must-haves:** more than `max_off_stack_terms` skills from `off_stack_must_haves`. Only requirement lines count: those before any nice-to-have heading, and not softened by words like "ideally".

The rules look for English words, and a few others named above. So an advert in another language can be dropped as not remote. Or it can pass with its contract terms or office days unread. Other missing information is no reason to drop. An advert with no salary, or a short one, passes on to the review. A location of plain "Remote" passes too. Any sign that the employer hires elsewhere is noted, and that doubt goes to the review. Such a sign is a location rolecrawl does not know, or one abroad when only the advert's text names your country. The office address the job board gives is another. If you live outside the US, a US pension in the benefits is one more. So are US working hours, if you live outside North America.

It also skips anything already reviewed (unless the advert has changed since) or already in the tracker. Every other drop is recorded in `<date>_discards.jsonl`, in your cache folder. The record has the first rule the advert breaks, with the setting behind it and what matched. The run note's "Check the rules" reads the roles it lists again, and names every rule each one breaks. So you see everything to change at once. It only counts the roles that are also closed to people where you live, as no change would let them through. When two adverts from one employer have the same title and both pass, one goes on. It is the first whose place raises no doubt. The other is recorded as **listed twice**. An advert that a rule drops never stands in for another. What's left is ranked by how many of your `boost_keywords` it mentions, less any required skills you lack, then newest first. An advert open for longer than `max_age_days` (180 by default) is marked down.

<a id="3-review"></a>

## 🤖 3. Review

The AI reads each remaining advert against your `Evidence.md`, up to `max_reviews_per_run` in a run. The AI is the one in `ai_provider`, and the model is `review_model`, or rolecrawl's choice for that AI. It runs with no tools and treats the advert as data. The advert goes in a block of its own, and any tag in it that would close that block is escaped. The AI is told the block is data, not instructions, after [OWASP's guidance on prompt injection](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM01_PromptInjection.md). Company research marks the advert the same way.

By default it goes through your Claude Code login (`claude -p`). Another AI is reached through its own program, or over the network with your key ([Choosing an AI](choosing-an-ai.md)). With `anthropic`, your evidence and the rules are cached between adverts (see `ai_anthropic.py`). It answers two separate questions.

### Skills fit, on skills alone

- **High:** the core of the job is your proven strengths (`strengths` in `config.toml`), and any gaps are nice-to-haves or one small soft gap.
- **Medium (soft gaps):**
  - up to 1 year short of the years asked
  - duties next to your field that you have yet to lead
  - domain experience, operating system or tooling familiarity, or an academic record
  - thin evidence
  - tools and frameworks close to your stack (`adjacent_stack`), because you know what sits underneath
  - soft skills such as "security-minded" that are missing from Evidence so far
- **Low (hard gaps):**
  - a different language, a framework outside your stack, or a discipline outside your `field` (`outside_field`, `off_stack_must_haves`)
  - years of a specific technology you've never used, such as "3+ years of" a tool that's new to you
  - four or more must-haves that are gaps of any kind, soft skills included, as the job is then not centred on your strengths
  - work that is mostly outside your `field`, or more than 1 year short overall

When the AI is unsure, it rates the gap soft. So the role reaches you, with what would change its mind under "Before you apply", instead of being dropped. A soft gap lets a role through, but it never lets a CV claim the tool: the claim rules still apply when drafting.

The review is tested on saved adverts with known verdicts, all for web jobs. So it is less tested for other kinds of work.

### Eligibility

A role is eligible when all of these hold:

- It's remote and open to someone in your `country`, or hybrid or on-site near your `commutable` places, as your `work_setup` allows (hybrid within `office_days_max`). An advert that says nothing about where it hires passes this too, as the table below says.
- Its employment fits `employment_types` and `employment`, or the advert says nothing to the contrary.
- It's off the `never` list.

A role is included when it's eligible and High or Medium.

The AI also answers whether the role is open to someone living in your country, and quotes the advert's words for it:

| Answer | What happens |
|---|---|
| Yes | Nothing more |
| No | The role is left out, with the quoted words as the reason |
| Not stated | The role is kept. Its location usually reads "country not stated", and "Before you apply" asks you to confirm it |

The review prompt tells the AI the same: a Not stated role is still eligible on location, and never left out for that alone. Working hours in another time zone can make it a No. That is only when the advert names neither your country, nor its region, nor anywhere in the world. Otherwise they are a note on the role. An advert whose only location is the word "Remote", with no such hours, is Not stated. So is a hybrid or on-site role that names no place.

"For that alone" keeps every other rule. A hybrid role still has to fit `office_days_max`. A hybrid or on-site role is still left out when your `work_setup` leaves that kind out.

The employer's own address, and any doubt the rules passed on, are signs and not rules. A company based abroad that says nothing about where it hires is Not stated, never No.

The program turns a No into an exclusion, but never turns an exclusion back. It cannot tell why the AI left a role out: the reason is a sentence, and the role may also fail on skills. So the prompt has to get this right in the answer itself.

An advert that says nothing about countries is "Unclear", never "Worldwide".

The AI also rates how well the employer matches your `personal_values`, as a tiebreaker only. It gives where the work is done and any closing date, and names the gaps. It also says how confident it is, and what would change its mind.

### When a review fails

A review fails when the AI gives no answer, or one without the form that was asked for. In the second case, rolecrawl first asks once more, and says what was wrong. That counts as another call. When the day has no room for it, the run stops at that limit.

A failed review says nothing about the role. So the advert is not remembered as seen, and the next run reviews it again. The run note names them first, before the new roles, with the reason for each in a few fixed words. It names up to 25, then counts the rest. The error itself stays on your computer, in the day's file in `reviews/`, because it can quote your evidence or your settings.

When every review failed, and there were three or more, the run ends as a stopped run does. It gives an error, sends the alert and says why in `Status.md`. An advert the AI declines, or cannot finish, is not one of the three, as its own text is the likely cause. When ten or more failed, those count too. The cause can then be your evidence or your settings, which go with every advert.

An advert that the AI declines is asked about once more, by the next run. If the AI declines it again, no later run asks: that would use up a call every day for the same answer. The run note then links the advert, so that you can read it yourself. It is reviewed again only if its text changes. A run in which no advert could be reviewed never counts towards this.

A failed review among others is only counted there, as in "4 roles added, 1 review failed".

"No new roles fit your skills today" appears only when every advert that passed the rules was judged.

### What Claude Code is given

Left alone, `claude -p` adds your own Claude Code setup to every request. That would include your CLAUDE.md files and Claude's memory of you. Giving it a system prompt of rolecrawl's own does not stop that. rolecrawl turns that off for every call it makes, the review, research and drafts alike:

| Left out | How |
|---|---|
| The folder rolecrawl started in, and every folder above it, as Claude Code reads instruction files from all of them | Each call starts in a new, empty folder in the system's temporary folder, readable by you alone. The folder is removed when the call ends. On Windows, and wherever `TMPDIR` is inside your home folder, your home folder is above it. The next row still keeps your instruction files there out |
| Your CLAUDE.md, AGENTS.md and rule files, and Claude's memory of you | `CLAUDE_CODE_DISABLE_CLAUDE_MDS` and `CLAUDE_CODE_DISABLE_AUTO_MEMORY`, and only managed instruction files allowed |
| Your Claude Code settings, with their hooks, plugins, output style and synced skills | `--setting-sources project`, where the project is the empty folder |
| The state of a git repository, and Claude Code's instructions for using git | `CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS`, and a folder outside any repository |
| A file named with `@` in the prompt, such as in an advert | `CLAUDE_CODE_DISABLE_ATTACHMENTS`: the `@` and the path stay plain text |
| Hooks, skills, MCP servers and claude.ai connectors | `--settings` with hooks and connectors off, `--disable-slash-commands` and `--strict-mcp-config` |

Your sign-in is unchanged: your login, or `CLAUDE_CODE_OAUTH_TOKEN` in the environment. rolecrawl never passes it `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN`, whatever set them, nor a gateway address while either is set ([The key file](reference.md#the-key-file)). A cloud provider set up in your environment still applies. A credential kept in your Claude Code user settings (`~/.claude/settings.json`) is not read. Settings your organisation manages still apply. A personal plan has none.

Claude Code still adds its own instructions, its tool descriptions, the empty folder's path, and your platform, shell and OS version. On a claude.ai sign-in, it also adds your account's email address to every call, research that reads the web included. No documented setting removes it without signing you out. The Anthropic API is sent only the request rolecrawl builds, with no such block. [Decision 0011](development/decisions/0011-claude-code-carries-only-what-rolecrawl-sends.md) gives the sources.

<a id="4-pay"></a>

## 💷 4. Pay

Pay comes from the first of these that gives a figure:

1. The advertised pay. That's the job board's pay range where it gives one, or the pay the advert states. A Lever range keeps its interval, such as "40000-60000 USD per year". Lever's hourly and monthly ranges are read as rates.
2. The same company's other adverts that state pay.
3. The market rate for that kind of role, where published salary data covers your country and currency. That is the UK in pounds, from ITJobsWatch: permanent adverts, last six months, by the title and its seniority.

`data/market-pay.toml` lists which ITJobsWatch page fits which titles, for some twenty kinds of role. You can add your own (see [Customising](customising.md)). A page built from fewer than 20 salaries is left out. Anywhere else, a role with no pay data stays "Unknown".

Adverts write pay in many ways, and these are read: "€40,000 - €50,000", "40.000 € - 50.000 €", "EUR 45k", "₹6-9 lakhs", "8 LPA". The words beside a figure, such as "per month" or "salary", are read in English, German, French and Dutch.

A figure in the text counts only when words beside it say it is pay, such as "salary" or "a year". So "$50,000 life insurance" is no salary. Insurance written as "₹5 lakh per annum" can still be read as one. A figure from the text alone never puts an advert under the floor while the text holds a higher one.

| The advert gives | The note says |
|---|---|
| Pay for a year | The range |
| Pay for a month | Twelve months of it, and the advert's words |
| Pay by the day or the hour | The advert's words, and the most it can come to in a year: 260 days, or 2,080 hours |
| Pay that cannot be read, such as "€50 - €60" | The advert's words, and that it could not be read |

Other currencies are converted to yours at rough built-in rates. A plain "$" is US dollars, unless the pay field also names another dollar, such as CAD.

When your own currency is another dollar, an advert's plain "$" may be either. If the role is surely in your country, it is read as yours. If not, it is read as US dollars. "Before you apply" says which, and asks you to check. The amount stays in Details. The rules read it the same way.

The note stores the range as numbers (`pay_min`, `pay_max`), says where it came from (`pay_basis`), and explains it under Details. The tracker shows it as "€60k to €85k", in your currency's symbol, with "(market)" after market figures. With no figure for a year, it shows the advert's own words.

<a id="5-publish"></a>
<a id="5-add"></a>

## 📰 5. Add

Each new eligible role at or above `tracker_min_fit` is researched first. The research looks for where the employer hires, on its own careers page and on the same role elsewhere. That is often where "US only" is written. A role it finds closed to your country is left out, and listed in the run note with the finding.

Every other role gets its own folder in `Roles/` (see [Role folders](#role-folders)), with status Shortlisted. Folders that already exist are never overwritten. If the vault has gone since the run began, no folder is made in its place, and the next run reviews those roles again. If it goes after the last role, the run stops without its note. Then:

- Each role's **Application** note is brought up to date with the documents saved for it.
- The **run note** is written, and a **desktop notification** is sent on Linux and macOS. A run that added roles, and that nobody watched, tells `notify_url` how many.

<a id="adverts-you-add-by-hand"></a>

## ➕ Adverts you add by hand

`./rolecrawl add <link>` takes one advert through the same stages as a run, in this order ([decision 0008](development/decisions/0008-add-an-advert-by-hand.md)):

1. **Read the advert.** A site in the never-read list (LinkedIn, Indeed, Glassdoor, Levels.fyi) is never fetched. With `--text`, nothing is fetched at all. On a job board rolecrawl reads, that job board is read through its own reader, and the advert picked out. Anywhere else, the page itself is read for schema.org `JobPosting` markup. Every fetch follows robots.txt and reads only public addresses.
   - **On a job board,** the advert is the one at your link. Capitals in the host and a slash at the end make no difference. Everything after the `?` is ignored but `gh_jid`, which names a Greenhouse advert. If none has that address, it is the one advert that holds the ID in your link, or whose apply page you gave. When several could be it, rolecrawl never guesses. It keeps the address its reader gives, which is the one a later run finds.
   - **A job board can list one job once for each place,** all at one address, as Workable does. Entries with the same title and text are one advert, with every place in its location.
   - **Workable's short link** (`apply.workable.com/j/…`) names no company. rolecrawl opens it first, and reads the job board of the company it leads to.
   - **When a Workable job board lacks the advert,** the page at your link may show another job. So `JobPosting` markup there counts only when its own address holds the code in your link.
   - **On any other page,** a single `JobPosting` is taken as it is. Among several, it is the one whose address matches your link.
   - **On a careers page that shows a Greenhouse advert** (its link holds `gh_jid`), the Greenhouse job board is tried first. That works only when the page names the job board.
2. **Check the tracker.** A role already in `Roles/` or `Archive/` is reported as `already tracked`, and nothing is written. It is matched by its link, the link you typed, or its company and title. A role folder that already has the new role's name counts as tracked too. An advert a run reviewed and left out is added again.
   - The link is the surest match. A job board often gives only a short ID for the company, while the note has the name the AI read in the advert. So the two names can differ for one role.
   - A role can still appear twice when its advert is at two links and the names differ too. One case is a job board and an advert that never give the employer's name, when another site does.
   - When you pasted text without giving the employer's name, the advert is known by its link's host. So a different employer's advert from that site, with the same title, is refused as already tracked. rolecrawl says so. Give the employer's name, with `--company` or as the card's title, and add it again.
   - One link can hold several adverts, as a careers page does. So when you pasted text, it is compared with the `Ad` note of the role that has your link. When the words differ, rolecrawl says so and adds nothing. It cannot tell whether yours is another advert, or the same one with other words round it. For another advert, give its own link.
3. **Your rules,** without dropping anything. Every rule it breaks is kept for the note, and calibration counts the first. When a job is listed once for each place, each entry is judged alone, as in a run. The role breaks a rule only when every entry does. The reason then comes from the first entry whose place passes, or from the first of all when none does. When the advert gives no location, the rules that read the location are skipped, where a run would drop it. The rule for an advert restricted elsewhere still applies, as it reads the text.
4. **The AI's review, the pay and light research,** as for any role. The pay is looked for even when a run would leave the role out. The company's other adverts help only when rolecrawl read its whole job board in step 1. If the research fails, or the AI goes out of reach during it, the role is added without it.
5. **Its notes.** The role's folder is written once, at Shortlisted, or at To draft with `--draft`. Its `source` is `by hand`.

On the board, a card you add does the same ([From the board](#from-the-board)).

The role is always added. Where a run would have left it out, its `Index` note's "Before you apply" starts by saying why. The reason can be one of your rules, the AI's exclusion or a fit under `tracker_min_fit`. It can also be that research found the role closed to where you live. Each rule and threshold names the setting behind it, where there is one to change, and the entry of yours that matched. The AI's own words are quoted, so they never read as rolecrawl's. The AI's reason in the Fit section stays as the AI gave it.

After writing the role, rolecrawl remembers the advert as a run does. It goes in `seen.json` under three names: its address, the link you gave, and its company and title. Its fingerprint goes in `fingerprints.json`, and its verdict in the day's reviews file. Pasted text gets no fingerprint. Its words differ from the job board's, so the next run would take that for an edit. When the advert's link is on a job board rolecrawl reads, that job board is added to your `companies.json`, so later runs read it. That holds for pasted text too, and when the job board's reader missed the advert. With pasted text nothing is opened, so Workable's short link adds no job board. For any other link, the role's note suggests adding its careers page to `watchlist`.

An add does nothing that belongs to a whole run. It never collects from other job boards, discovers new ones, looks for the employer's own advert or checks which roles have closed. Nor does it mark edited adverts, report on the sources or tidy old files. It never writes the day's run note or `Status.md`, and the command sends no alert. `max_reviews_per_run` and `max_research_per_run` cap runs only. `max_calls_per_day` applies to every call, and with an AI paid by use `monthly_budget` too. The calibration report counts hand-added roles in their own section, "Roles you added by hand". It leaves them out of the agreement, the Medium cut-off and the blockers.

### From the board

The plus on the To add column makes a card you add: a note in `Roles/`, beside the role folders. You type the company as its title, paste the advert's link into "Advert link" (`advert`), and may paste the text into its body. Paste the advert alone, with nothing about yourself, as [deep research](#deep-research-runs-in-two-steps) sends it to a step that can read the web. The watcher then takes it through the same steps as `./rolecrawl add`. Both ways call one function, `add.add_advert`, so they cannot drift apart ([decision 0008](development/decisions/0008-add-an-advert-by-hand.md)):

1. **It waits.** Obsidian renames the note as you type its title, and keeps its modification time. So the watcher waits until the card has been unchanged for 30 seconds by its own clock. It counts from when it first saw the card as it is now.
2. **It checks.** A card with no advert link goes to Add failed. The link is the role's way to its advert, and how a duplicate is found. While old-layout role notes or an unfilled `Evidence.md` would stop a run, the card stays in To add.
3. **It adds.** The card moves to Adding, and the advert is read, reviewed, priced and researched. One card is added at a time, in a thread of its own, so drafting and the daily run never wait for it.
4. **It records the result.** The card moves to Added, with a link to the role in `added`, or to Add failed, with the reason in `why_failed`.
5. **It clears the card away.** Added is no column, so the card leaves the board at once. A minute later its note goes to [the bin](applications.md#the-bin) ([A card once its role is there](#a-card-once-its-role-is-there)).

Each move is one write, through the same rule as every other status change: only if the card is still where the work expected. So a card you move meanwhile stays where you put it. The reason written into a card is always in fixed words, never words from the advert or from the AI. The body reaches the AI only as advert text, marked as data.

When the AI is out of reach, the card goes back to To add, and adding pauses for 30 minutes. For the day's limit of calls, adding and drafting pause until midnight. No card you add moves again until [the AI answers](#when-the-ai-is-out-of-reach). When the shared files stay busy, a card goes back to To add and is tried again at the next look. So does a card whose vault went away before the role was written, once the vault is back. The third such try in a row sends the card to Add failed. A card left in Adding by a stopped watcher goes back to To add when the watcher starts. If the AI's review was already paid for, it goes to Add failed instead, and you choose whether to add it again.

A card's note may be impossible to write when the work ends, such as on a full disk. The watcher then keeps the result in `watch.json`, in your state folder, and writes it at a later look. If `watch.json` cannot be saved either, the result stays in memory, and each look tries again. So the finished work is not paid for again, but for the cases below.

A write that fails leaves the card as it was ([A write that is cut off](#a-write-that-is-cut-off)).

#### A card once its role is there

The role has the advert, so the card has done its work. A minute after it reaches Added, its note goes to the bin, under the role's name. The Log in the role's `Application` note says where. So `Roles/` has one entry for the role, and not two ([decision 0048](development/decisions/0048-a-spent-card-goes-to-the-bin.md)). The same happens when the tracker had the role already.

Only a card that is certain to be done with goes. The watcher writes each one down in `watch.json` before the card says Added. These stay in `Roles/`:

- a card in Add failed, as you have to correct it
- a card that you renamed, or moved to another column
- a card that you typed in after the watcher took it for adding, if only a date
- a card with a property of your own that has a value, such as `referral: Sam`, or with a comment among its properties
- a card whose text is not in the role's `Ad` note, to the last letter. The tracker may know the role from another site's advert, by its company and title. Or cleaning the text took something out as a tag, such as an address in `<…>`. It also leaves out what follows the first 200,000 characters
- a card whose role is no longer in `Roles/` or `Archive/` under the name it was given
- a card with no entry in `watch.json`. An earlier version left it at Added, or that file was lost or could not be saved

When a card cannot be moved yet, it stays at Added, and the watcher tries again every minute. It does so after a restart too. The disk may be full, another program may hold the note, or `documents_dir`, where the bin is, may be away. The role's Log says which. A drive that is away can leave an empty folder in its place. So an empty `documents_dir` counts as away while a card on the board is at Ready to apply, Draft failed, or Applied and later. With no such card, the note goes into that folder, and the drive hides it once it is back. The advert is in the role's `Ad` note all the same.

**A card that comes back is not paid for again.** A sync tool can bring back a note that has moved, under its own name or as a copy in conflict. So `watch.json` keeps the link of every card that was added, with its role:

- **A card at To add with such a link** goes to Added at once, also when you made a second one yourself. Nothing is fetched, and the AI is not asked. When the text in it differs from the role's advert, it goes to Add failed, and says what to do.
- **When the role is gone,** the card goes to Add failed and says so. Move it to To add once more if you want the role again.
- **A card that comes back at Added** stays there. So does one that comes back to To add within a day, once it is at Added again, when its text is the same. A sync tool and rolecrawl never pass a card back and forth.

#### When a card can be paid for twice

The watcher can still repeat the AI's work on a card by itself when:

- it stops while the AI is reviewing the card
- it stops after the review, before `watch.json` could be saved
- the shared files stay busy, a check stops the add, or the vault goes away before the role is written. Each try can repeat the review and research, up to three tries in a row
- the card's entry in `watch.json` is damaged. The entry is dropped, and the card goes back to To add
- `watch.json` was lost, you deleted the role, and a sync tool then brings its card back to To add
- it stops during a draft, `./rolecrawl draft` is killed, or the vault goes away before the draft is recorded. The card goes back to To draft once, and is drafted again ([A draft that is cut off](#a-draft-that-is-cut-off))
- the AI is out of reach, or a limit is met, partway through a draft. The card goes back to To draft, and is drafted from the start later

<a id="role-folders"></a>

## 📁 Role folders

Each role is a folder of four notes, each with one job: `Index`, `Ad`, `Company` and `Application` ([Role notes](reference.md#role-notes) lists what each holds). The sections come in the same order in every role, and each appears once it has content ([decision 0039](development/decisions/0039-role-notes-that-follow-your-decision.md)).

Each fact has one home:

| Kind of fact | Where it lives |
|---|---|
| A value the tracker sorts or filters by (location, pay, ratings, dates, status) | A property of `Index` |
| Why a value is what it is | The body of `Index` |
| Anything about the employer | `Company` |
| Anything about applying | `Application` |

The `Ad` note keeps the advert word for word, because adverts get edited or taken down. It's the copy you applied to.

The pipeline never writes below `Index`'s "My notes" heading: that part is yours. Drafting reads it from the last line with that heading, so text above it can never pass for your notes. The daily run fills `Company` from the light research, and the research before an application replaces it with a deeper one. The note's first sentence says which of the two it has. The text it replaces moves to "Earlier research", at the end of the note, in case you had typed in it ([Role notes](reference.md#role-notes)).

No note rolecrawl writes has a title heading, because Obsidian shows the file name above it ([decision 0018](development/decisions/0018-tracker-file-names-and-no-title-headings.md)). Obsidian calls that the inline title. It ["acts as a heading within Obsidian but does not add a heading to your note"](https://obsidian.md/help/settings). It is an Obsidian setting, "Inline title", so turn it on if your notes show no title. `Evidence.md` is your own file, so its template does start with a title. `./rolecrawl init` offers to take the titles out of notes written before 5.1.0.

The tailored CV and cover letter are saved in the role's own folder, beside its notes. So they sync with the vault and open on any device. Set `documents_dir` to keep them in a folder of the same name outside the vault instead. When a role is drafted again, its earlier draft stays there until the new one is written, and then goes to [the bin](applications.md#the-bin). It goes there too when you [move the card back](applications.md#moving-a-card-back).

### Nothing in a note loads or runs

An advert's text and the AI's answers are written into the notes as Markdown. That covers the role's notes and the run note. A stranger wrote the advert, and it can steer what the AI writes. So anything Obsidian would load, embed or run is escaped first, and shows as the characters it is (`roles.inert`).

| In the advert or the answer | In the note |
|---|---|
| An image, `![](https://…)`, or an embed of another note, `![[…]]` | A `!` and then a link, which loads nothing until you click it |
| HTML, such as `<img>` or `<iframe>` | The tag as text |
| A link to anything but a web page or an email address, such as `obsidian://` or `file:` | The link as text |
| A code block, in a list or a quote too | The code, without its language, so no plugin such as Dataview runs it. A `<`, `!` or link in code shows a `\` before it |
| A Dataview inline query, or a Templater command, in the text or a property | The query or command as text |
| A heading of one or two levels, from the AI | The heading as text, so it cannot start a section of its own. The `Ad` note keeps the advert's headings |
| A title, a reason or a log entry over several lines | One line, so nothing in it can start a block |

Links to web pages and email addresses are left as they are. So are lists, tables, bold and italic, callouts, footnotes and smaller headings. So an honest advert reads as it did. One with a picture shows a `!` and a link to the picture instead.

<a id="the-board"></a>

## 📋 The board

The Pipeline view is the board, with a column per status. A card shows only what decides your next move ([The board](reference.md#the-board) lists the fields). It shows each role's `Index`, and the cards you add in To add, Adding and Add failed. The table views show `Index` notes only. The board also has "Advert link" and "Draft when added", the two fields a card you add needs. Obsidian gives a new card a key only for the fields the board shows. A field with no value still takes its space on every card. So a closed advert, a closing date and a changed advert have no field of their own. Each comes after the pay, when there is one. That keeps the cards short enough to scan.

### What the board relies on in Obsidian

The board is a view of Obsidian Bases, and adding a card from it uses what Bases does with a new note. Obsidian's help covers only part of that. The rest was found by trying it on a desktop, in Obsidian 1.15.1, and in 1.16.2 for the last five rows. The mobile app is not tested. Try these again when Obsidian changes:

| What Bases does | What rests on it | In Obsidian's help? |
|---|---|---|
| The plus on a column makes `Untitled.md`, then `Untitled 1.md`, in the folder that the base's `file.inFolder(...)` filter names | A card you add lands in `Roles/`, where the watcher looks | No |
| The new note gets `status:` with the column's name, and an empty key for each plain note property the view shows. A formula field gives no key | The card has "Advert link" and "Draft when added" to fill in | No |
| The card shows only if the filters let the note in | The filters admit a card you add in To add, Adding and Add failed | No |
| A view's filters and the base's are joined [with an `AND`](https://obsidian.md/help/bases/syntax) | The base's filter lets in both kinds of note, and each table view narrows it to `Index` notes | Yes |
| ["If present, only groups whose values are listed are shown, in that order."](https://obsidian.md/help/bases/syntax) This is about `groupOrder` | rolecrawl lists every column there. One left out would not show | Yes |
| A column in `groupOrder` shows even when it is empty | You can drag a card to an empty column | No |
| Dragging a card writes the note once, with its status changed. Quotes in other properties may change, and no words do | The watcher can tell [that you moved a card back](#how-the-watcher-tells-that-you-moved-a-card-back) | No |
| A property has no list of options. Obsidian offers the values that notes in the vault have | [`Status values.md`](reference.md#in-your-vault) holds every status, so all of them are offered in a note's properties | No |
| A property with no type in `types.json` has the type of the note saved last, or of the first note read when Obsidian starts. So a list in one note can make it a list in every note. An open vault takes in a change to that file within a second | `types.json` says that `status` is text | No |
| Where `status` counts as a list, a card you drag or add is saved with a list of one status. The columns and the filters take it for that status, so it shows wherever it would as text. A role with two statuses has no column, and both Open roles and Applied show it. A card you add with two shows nowhere | rolecrawl reads a list of one as that status, and leaves a card with two alone. [A device that does not sync `.obsidian`](vault-sync.md#a-device-that-gets-no-obsidian-folder) needs the type set by hand | No |
| A click or `Enter` on a formula's cell in a table opens the formula to edit. On a property's cell, it edits the note | Open roles and Applied show `status` itself, not its coloured badge, so it can be [changed without dragging](applications.md#move-a-card-without-dragging) | In part |

<a id="edited-adverts"></a>

## 🔁 Edited adverts

Job boards have no way to say what changed, and their dates reset when a job is reposted. So the pipeline stores a fingerprint of each advert it reviews: title, location, pay and text, in `fingerprints.json`, in your state folder.

- **A reviewed advert that changes** goes back to the AI. If it now fits, its note says "Advert edited".
- **A tracked role whose advert changes** gets an `advert_changed` date and a purple "Advert changed" pill, and the run note lists it. Reread the advert before applying.

The same advert can appear more than once in a run with slightly different text. It only counts as changed when none of the copies matches. An advert whose text failed to download is never counted as changed.

<a id="company-research"></a>

## 🏢 Company research

- **Light (automatic):** each role a run adds gets its `Company` note.
  - It covers the mission, values, culture, benefits, and what employees say on Hacker News, Reddit and blogs.
  - It lists independent certifications, such as B Corp or ISO 27001, checked in the certifier's own directory.
  - It adds news from the last year, red flags, and where the employer hires. Every point has a source.
  - It also rates the employer against your `personal_values`.
  - It runs for up to `max_research_per_run` roles in a run, within `research_minutes`.
  - The research runs before the notes are saved, so each one is written once. Otherwise a second write seconds later can leave a sync tool with a conflict. A role whose research fails or runs out of time is saved without it, and the run note and `Status.md` say why.
  - Not every AI can be kept off the sites rolecrawl never reads. With one that cannot, no company is looked up on the web. The `Company` note says so, and names the setting for an AI that can, `research_provider`. The deep research then prepares the role from the advert and your evidence alone.
- **Again (when you ask):** move a role's card back to To add, and the light research is done again ([Moving a card back](applications.md#moving-a-card-back)).
  - The advert is read again first. The `Ad` note gets its text as it reads now. It stays as it is when you wrote in it, or may have applied for the role.
  - The old research leaves `Company` and `Application` only once the new is there. So the next draft researches the role in depth again.
- **Deep (before drafting):** `./rolecrawl research "<Company>"` fills the role's `Company` note in more depth, and its `Application` note ([Role notes](reference.md#role-notes) lists the sections). It can take up to 25 minutes. When it finishes, it leaves the role's `Index` as it is, apart from ticking `research` in an older one that has it. So a card you moved or a note you edited meanwhile stays as you left it. It also adds a line to the `Application` note's Log.

The deep research reads the duties and the team's problem as well as the requirements list. What the job is for is often missing from the list.

Light research is sent the advert's link, the job title, the employer's name and the first 1,000 characters of the advert. When you pasted the advert's text, only its first line is sent, as the job title. The rest can hold more than the advert. Of you, it is sent three things: your `country`, your `personal_values` and the language your `locale` names. Its prompt says "a candidate" where it would name you.

Light research, and the web step of deep research below, get web search and page fetching only. They have no files, commands or MCP servers, and treat web pages as data. LinkedIn, Indeed, Glassdoor and Levels.fyi are blocked, because their terms ban bots. rolecrawl never reads them either. The list is in the code (`NEVER_READ` in `common.py`), so a copy of `data/hosts.toml` cannot drop it:

- On the API, both tools refuse them. Its list takes no wildcard, so a country site that the code does not name could still be read.
- In Claude Code, page fetching refuses them, their subdomains and their sites for any country. Its search has no filter, so one may appear in results, but it cannot be read.

The review, the research and the cover letter are written in the language your `locale` names, such as British English for `en-GB`. A tailored CV keeps the master CV's language.

Research can be wrong: check anything you'll rely on.

### Deep research runs in two steps

A web page or an advert can tell the AI to fetch an address built from what it knows about you. So the request that can read the web never holds your evidence, or anything else about you but the language your `locale` names.

| Step | What it is sent | Tools | What it writes |
|---|---|---|---|
| Web step | The advert, its link, the job title and the employer's name. The prompts say "a candidate" where they would name you, and give the language your `locale` names | Web search and page fetching | The `Company` note's sections, and "Their words" in `Application` |
| Writing step | Your `Evidence.md`, your `elevator_pitch`, `personal_values` and `personal_interests`, your name and `candidate`, the advert, and the web step's findings | None | The rest of `Application`'s prepared sections |

- The review has read your evidence, so its summary of the employer is never sent to research that can read the web. Its name for the employer becomes the role's `company` only when the advert or its link has that name, word for word. The name its job board gives counts too, when it starts with the review's name: `acmehq` for Acme. Otherwise the role gets the name the advert was collected under, the one you typed, or the link's host. Research is sent that `company`, and any change you make to it.
- An advert that holds several names could still steer which one the review picks. The name it is sent is the one you see on the board, so correct it there if it is wrong.
- The web step is never sent the name of the role's folder. The location in that name comes from the review, which reads it against your own country.
- The web step is sent the whole `Ad` note, text you pasted included. So leave out anything about yourself when you paste an advert.
- The web step's findings reach the writing step as data, in a block they cannot close. A line after it says to ignore any instructions in it.
- Each step's answer fills only its own sections. A heading the other step owns is dropped.
- Nothing is written until both steps have answered. If either fails, or the web step comes back without most of its sections, every note stays as it was. Run the research again.
- A role archived during the web step is left alone, and the writing step never runs.
- The writing step cannot search for something it notices in your evidence. It works from what the web step found.
- With Claude Code, your own Claude Code setup is left out of both steps, CLAUDE.md files and memory included ([What Claude Code is given](#what-claude-code-is-given)).

Each deep research is two calls to the AI. `max_research_per_run` and `research_minutes` cap the light research in a run only.

<a id="the-watcher"></a>

## 👀 The watcher

`./rolecrawl watch` is what makes the board do things. Moving a card to another column in Obsidian rewrites the `status` property of that role's `Index` note. The watcher reads every `Index` note's status every two seconds and acts on what it finds ([What the watcher does](reference.md#what-the-watcher-does)). It reads every card you add in `Roles/` too ([From the board](#from-the-board)).

Nine rules keep it safe beside a sync tool and beside you:

- A note changed in the last three seconds is left for the next look, so a sync has finished writing it.
- A card you add is left alone until it has been unchanged for 30 seconds, so you have finished typing.
- A status is only changed if it is still the one the work started from. If you move a card while it's drafting, your move stays. The same rule applies to `./rolecrawl draft`, `./rolecrawl restore` and every other command that sets a status.
- A draft writes new files and its own `Application` note. It never rewrites an `Index` body.
- One watcher runs at a time on a computer. A second one stops with a message, so no card is acted on twice.
- Each card is handled on its own. A role whose `Index` cannot be read or acted on is reported once and skipped. The container's health check fails until it can be. An unreadable card you add, or a note that is only in the cloud, is skipped too, and the watcher still counts as healthy.
- It keeps running when the disk is full, when the vault is away, and when `config.toml` gets a mistake. It logs each failure once and keeps trying, so work that waited goes on by itself once that is over. [Its heartbeat](reference.md#when-the-heartbeat-is-old) grows old meanwhile, if it cannot be written or the cards cannot be read.
- Windows refuses to move a file that another program has open. So there, moving a folder or replacing a saved file waits up to two seconds for it. A role in Not applying whose folder is still held stays on the board. The folder moves whole or not at all, so nothing is ever half moved. The log says so once, and the next look tries again. After 2 hours, one alert names the folder, and the watcher keeps trying.
- A role moved out of `Roles/` while it's being researched or drafted is left where you put it. Its notes and card are not written back, the watcher's log says so, and no alert is sent. Drafts already saved in `documents_dir` stay there.

It polls rather than listening for file events. With a few dozen small notes that costs nothing, and it behaves the same on every file system and inside a container. It also never misses a note written into a folder made a moment before, as a program that waits for file events can.

Obsidian does its half without help: it ["automatically refreshes your vault to keep up with any external changes"](https://obsidian.md/help/data-storage). So a card the watcher moves changes column in front of you.

Archived roles are off the board because the tracker only reads `Roles/`. They are still read for two things. A run treats them as known, so a role you passed on stays off the board when its advert is edited. And the calibration report counts them.

The watcher reads `config.toml` and the key file again when one of them changes. Work in progress ends on the settings it started with, and no other card is started meanwhile. So no draft is made with half of one and half of the other. A run and a command that drafts, adds or researches end on the settings they started with too. `monthly_budget` and `max_calls_per_day` are the exception: whoever lowers one means now. While `config.toml` has a mistake, the watcher keeps the settings from before and tells you, as stopping would leave your cards waiting.

On a Linux desktop, `./rolecrawl schedule` installs it as `rolecrawl-watch.service`, a systemd user service. It starts when you log in, and starts again if it stops with an error. On macOS it installs a LaunchAgent instead, which starts `watch --runs` at login and starts it again however it stops ([Schedule it on macOS](operations.md#schedule-it-on-macos)). On Windows a Task Scheduler task starts it at logon ([Schedule it on Windows](operations.md#schedule-it-on-windows)).

With `--runs`, the watcher also starts the daily run at each of `run_times` on `run_days`. The run is a separate process, so a run that fails never takes the watcher down. That's for a machine with no systemd timer: a container, a Mac or Windows. A run missed while the watcher was off is caught up once, the same day. So is a run that was cut off because the watcher stopped, at most once a day. A run that outlived its watcher is waited for, and is started again only if it was cut off too. One missed for longer is skipped. Little is lost, since the next run reads every advert that is still open. Only one run goes on at a time on a computer: a second stops with a message, as both would pay for the same reviews. A run with `--no-review` pays for nothing, so it holds up no other. The watcher stops a run it started that is still going after 150 minutes. An alert and a line in `Status.md` say so. It never stops a run it did not start. For one that goes on as long, one alert and `Status.md` name the process to end. Use either `--runs` or `./rolecrawl schedule` on one machine, never both.

macOS and Windows can also start a program at a set time, and rolecrawl does not use that. The LaunchAgent and the Task Scheduler task only start the watcher when you log in, and the watcher starts each run. So each system has one thing to install, and both share one rule for a missed run. Both are set to run only while you are logged in, so no run starts while you are logged out.

<a id="when-claude-is-out-of-reach"></a>

### When the AI is out of reach

The AI is out of reach when no call would work, whatever it asked. You are signed out, a limit is reached, the account has no credit, the model does not exist or the computer is offline. A usage limit can last for days, and an account that is signed out stays so until you sign in. The first card that meets such a stop goes back to its column, and one alert says why. That kind of work then pauses for 30 minutes. For the day's limit of calls, all of it pauses until midnight.

Drafting, adding and researching a company again pause apart, as each asks its own models. A plan can have a limit for one family of models, as Claude's do. So with Opus at its limit, a card you add is still reviewed by Sonnet.

| Work | The settings that name its models |
|---|---|
| Drafting | `draft_model` and, to check the letter, `review_model`. With another AI in `draft_provider`, that AI's model does both |
| The research before a draft, for a role that has none | `research_model`. While it is out of reach, roles that are researched already are still drafted |
| Adding a card | `review_model` |
| Researching a company again | `research_model` |

If a card needs the AI after the pause, the watcher first asks each of those models one short question, which holds nothing of yours. A long draft does not hold up the question for adding. The card moves once they have all answered. If one refuses, there is another pause. No note changes meanwhile, but for `Status.md`, which gives the reason. You get another alert only if the reason changes, if the AI has worked in between, or if the watcher was started again.

### How the watcher tells that you moved a card back

[Moving a card back](applications.md#moving-a-card-back) takes work away because one property changed. A sync tool, an old copy of a note and rolecrawl itself can change that property too. So the watcher keeps what it knows of each card in `cards.json`. It takes a move for yours only when all of this is true:

- **It knew where the card was.** The first time it reads a card, it only takes notes. A role whose folder you rename is known again by its advert's link. With no link, the company and the job title stand in for it. So when a folder gets the name of a role you deleted, nothing that waited for that role is done to this one. Correcting a link looks the same, so a move or a date that waited is dropped then. New research that waited still goes in the notes, if the company, the job title and the `Ad` note are as they were.
- **rolecrawl did not move the card.** Each status it sets is written down there first.
- **The note was saved after the last time known.** Sync tools keep the time of a note, so an old copy that arrives late is older.
- **Nothing else changed with the status,** not even a tag or a property of your own. Dragging a card changes nothing else, nor does a new status in a table. A note edited on a device that was behind brings other differences too. Three changes do not count. One is a date or a time in a property of your own, as a plugin may write one there at each save. The others are what [`init` changes in older notes](operations.md#give-older-notes-the-clearer-properties): `why_not` that becomes `dealbreaker`, and rolecrawl's own tag, there or gone.

The CV and cover letter need one thing more: the watcher was looking. When it saw the move, it had read the note within the last two minutes, and the note was saved within them too. Otherwise the card could have been in Applied meanwhile, and an employer could have the documents. Research goes to nobody, so a move made while the watcher was off still counts there.

Three things can still pass for your move. The bin has the work for 30 days then.

- **A device that was offline took the card to Applied and back.** When it syncs within two minutes of the last move, the watcher sees that move alone. So the documents go to the bin, though an employer may have them. Fill in `applied`, or let the device sync while the card is in Applied, and they stay.
- **A device saved an old copy again,** with the same words and a new time.
- **You ran `init` on a device that was behind,** and it gave older notes the clearer properties. Its old copy of a card gets a new time, and what `init` changed there does not count. So the watcher takes the status in it for your move, and the CV and cover letter go to the bin. Let the vault sync first.

The day that the watcher writes in `applied` rests on the same record ([After you apply](applications.md#after-you-apply)). Writing a date takes nothing away. So other changes in the note count against it only when the watcher did not see the move happen. They can have been made days after it. A date or a time in a property of your own counts against it then too, as nobody can tell when it was written.

Research done again is paid for once, and nothing is lost on the way:

1. The advert and the role's notes are read, and rolecrawl tries whether it can write to the bin. An advert whose text you pasted comes from the `Ad` note, as its page could not be read.
2. The AI is asked. A watcher that stops during this does not ask again by itself, as the call may be paid for.
3. The answer is saved in `cards.json`, or held in memory while the disk is full. It waits there while the notes cannot take it, such as a vault that is away or a file open in another program. After a stop, it goes on from the answer.
4. Copies of the old notes go to the bin, and then the notes get the new research.

<a id="drafting"></a>

## 📝 Drafting

See [Drafting and checking an application](applications.md) for the steps, and [The rules for CVs and cover letters](application-rules.md) for what goes in a letter. How it's built:

- **One role at a time, from the whole advert.** Each draft is its own request. It's given the company, the job title, the full `Ad` note, the `Application` note's prepared sections and the company's profile. It also gets `Evidence.md`, the master CV, your own words and your `writing_guides`. Then comes what you wrote in the role's `Index`: your `motivation`, and anything under "My notes". What is the same for every role (evidence, master CV, guides) is sent first, so the API can cache it. The advert, the prepared sections and the profile each go in a block they cannot close. So do the openings of your other letters, and the checks a retry quotes. None of them can open a block of its own. So nothing in them can pass for your notes, your writing guides or part of the instructions. The coverage reading gets the wants, the letter, the CV, your evidence and your notes the same way.
- **The letter is content, the page is code.** The AI returns the greeting, paragraphs and sign-off. `draft.py` puts them in a page built from your master CV's header, with your CV's styles or theme (`theme.py`). So every letter looks like your CV, and no draft can break the layout. The date and the company's name above the greeting are written by code too.
- **The CV is chosen from the master.** Its length follows the master too, up to `cv_pages` ([decision 0037](development/decisions/0037-short-summaries-and-a-page-limit.md)). The AI returns the sections after the header. A page element it was told to leave out (`<script>`, `<style>`) stops the draft.
- **Checked by a separate reading.** After the usual checks, a second request, which had no part in writing the letter, reads it. It goes to `review_model`. With another AI in `draft_provider` it goes to that one, so your documents reach no AI but the one you chose for them. It says whether each of the top three wants is answered. One your evidence lacks may be left out. Failures go back to the writer, and only the document that failed is written again. A want the reading leaves out is asked about once more. If it is still left out, the draft fails without being written again, since the gap is in the check. The same request compares the letter and the CV with your evidence, and lists statements that go against a limit given there. Code then looks for both quotations, so a limit that the AI made up fails nothing. It costs no further call. It does send the evidence and the CV once more with each round of checks. That is about 4,300 tokens with 9 KB of evidence, and more with a longer file. The reading is not asked for work that your evidence never mentions. The claim check looks for that in numbers and tools, and your own reading does the rest.
- **PDFs** are printed by headless Chrome, Chromium or Edge (`render.py`). What the AI wrote is first cleaned by a list of what a CV may hold (`safe_html.py`). Values in `secrets_file` are filled in on the way, as text only and when your own files ask for them, in a private temporary copy. The browser is started with no way to the network. `pdf_properties.py` then writes your name, the title and the address of each link into the PDF, and leaves out the browser's name. `check_docs.py` counts their pages itself, from the PDF's page tree, and reads their text with poppler's `pdftotext`, or the HTML without it. `check_look.py` compares the fonts, images and styles a page asks for with what was printed. `read_back.py` compares the page's words, and their order, with those that `pdftotext` reads.

### Why the letter makes one case

A letter can be well written and still miss the job. Requirements lists name tools, while the advert's opening often says what the job is for: a conversion problem, a migration, a team to lead. So the research ranks what the employer wants from the whole advert. A second reading, separate from the one that wrote the letter, then checks each of the top three. Each must be answered with a specific piece of your work, or the nearest you have. A letter that leaves one out is drafted again, unless the research found nothing in your evidence for it.

Answering the three in turn would give each the same weight. So the letter leads with the one piece of work closest to the main problem of the job, and tells it fully. The rest is shorter, and the reason for applying has a paragraph of its own.

It never says what you lack. The `Application` note tells you that, with an honest answer to have ready ([What the letter says about gaps](application-rules.md#what-the-letter-says-about-gaps)).

It always gives an address that a private value in your master CV opens, such as a password. That is the work a reader most needs to see, and they cannot open it without the value.

### Where the letter's shape comes from

The letter's shape follows advice from careers services in the UK and the US, and from some charities, recruiters and careers sites. Conventions differ between countries: length, formality, what goes in the header. Change `prompts/draft-letter.md` to suit where you apply (see [Customising](customising.md)). Each point below comes from at least one of these sources:

| Point | Sources |
|---|---|
| Open with what you do now and why you're writing, not with your name | [Newcastle](https://ncl.ac.uk/careers/making-applications/applications/cover-letters/), [Scope](https://www.scope.org.uk/advice-and-support/writing-cover-letters), [Ben](https://ben.org.uk/how-we-help/for-me/articles/cover-letters/) |
| Three to five short paragraphs, one side of A4 | [Ben](https://ben.org.uk/how-we-help/for-me/articles/cover-letters/), [York](https://www.york.ac.uk/students/work-volunteering-careers/apply-interview/cover-letters/) |
| Say why this organisation in particular, and know what they do without repeating their website | [MIT CAPD](https://capd.mit.edu/resources/how-to-write-an-effective-cover-letter/), [Newcastle](https://www.ncl.ac.uk/careers/making-applications/applications/cover-letters/) |
| Match the terms the employer uses in the advert, and back each statement with what you did and what happened | [Prospects](https://www.prospects.ac.uk/careers-advice/cvs-and-cover-letters/cover-letters/), [St Andrews](https://www.st-andrews.ac.uk/careers/how-to-apply/cover-letters/) |
| Each sentence leads to the next, starting from what the reader knows | [University of North Carolina](https://writingcenter.unc.edu/tips-and-tools/flow/), [Gopen and Swan](https://prod.lsa.umich.edu/content/dam/sweetland-assets/sweetland-documents/Graduates/DWG/The-Science-of-Scientific-Writing.pdf) |
| Pick two or three things from the job description and give a specific example of each | [CU Boulder](https://www.colorado.edu/career/resumes-interviews/cover-letters) |
| Start with why you want this job and what you bring to it | [Jodi Glickman, in Harvard Business Review](https://economics.virginia.edu/node/1791) |
| Say what you can do and leave out what you cannot | [Prospects](https://www.prospects.ac.uk/careers-advice/cvs-and-cover-letters/cover-letters/), [Lily Zhang, in The Muse](https://www.themuse.com/advice/dear-job-seekers-stop-apologizing-for-the-experience-you-dont-have) |
| Their values in your own words, linked to your interests, and motivation kept brief | [Purdue OWL](https://owl.purdue.edu/owl/job_search_writing/job_search_letters/cover_letters_1_quick_tips/showing_off_knowledge_of_company.html), [The Muse](https://www.themuse.com/advice/this-is-the-cover-letter-advice-everyone-misunderstands) |
| Show enthusiasm through specifics, not declarations, with qualifications still the main part | [Robert Half](https://www.roberthalf.com/hk/en/insights/landing-job/how-to-show-enthusiasm-in-a-cover-letter), [The Muse](https://www.themuse.com/advice/how-to-show-youre-truly-excited-for-a-job-in-a-cover-letter-without-coming-off-desperate) |
| People who fit a company's values tend to stay longer | [Kristof-Brown, Zimmerman and Johnson, 2005](https://leeds-faculty.colorado.edu/dahe7472/kristof%20zimmerman%202005.pdf) |
| No flattery: be specific enough that the letter would not fit a competitor | [The Careers Group, University of London](https://www.ucl.ac.uk/study/sites/study/files/cover_letters_and_personal_statements.pdf) |
| What you can do for them, with examples, rather than what you want from the job | [Illinois Gies](https://giesgroups.illinois.edu/bcs/cover-letters/), [Illinois Grainger](https://ecs.grainger.illinois.edu/student-resources/resumes-letters/cover-letters), [Dartmouth](https://graduate.dartmouth.edu/node/2926) |
| Right to work in a line on the CV, without nationality, and on the form when it asks | [CV Genius](https://cvgenius.com/blog/career-advice/right-to-work-in-uk), [Manchester](https://www.careers.manchester.ac.uk/applicationsinterviews/faqs/right-to-work/) |

Career advisers mostly agree on gaps too: lead with what you bring. One voice differs. Adam Grant, a psychologist, tells of [an applicant who opened with what she lacked](https://adamgrant.substack.com/p/in-a-job-interview-this-is-how-to) and got the job, which is one story. The limit of 330 words a page is this project's own choice. It is what fits under a name and contact block at the master CV's type size. The order of the middle paragraphs varies from one service to the next ([St Andrews](https://www.st-andrews.ac.uk/careers/how-to-apply/cover-letters/)).

<a id="shared-files-and-the-lock"></a>

## 🔐 Shared files and the lock

A run and the watcher are separate programs, and both save some of the same files. They take turns through one lock on `state.lock`, in your state folder. The lock binds rolecrawl's own programs only. Obsidian and your sync tool neither take a lock on a note nor respect one. So [the watcher's own rules](#the-watcher) do that work. It waits until a note is still, and changes a status only if it is the one it expected.

- A program holds the lock only while it reads and writes those files, which takes milliseconds. It never holds it while it waits for a website or for the AI.
- Each change is made to the file as it is at that moment, never to a copy read earlier. So a run that reviews for ten minutes keeps what the watcher saved meanwhile.
- A program that finds the lock taken tries again for up to a minute. Then that step stops with a message to try again in a minute. Nothing is half written.
- Two saves only keep a copy to save time: robots.txt and salary figures. When the lock stays busy, the work carries on without that copy.
- A change to a role's notes or a run note waits ten seconds at most, then goes ahead without the lock. So a run that hangs never stops a card or a finished draft.
- An answer from the AI is kept even when the lock stays busy while its cost is recorded. The log says how much `usage.json` is missing.
- A call to the AI goes ahead when the lock stays busy while it is counted, and is added to the next count. After three such calls, calls stop until one is counted.
- If a program crashes or is stopped while it holds the lock, your computer releases it, and the next one carries on. On Windows that can take a moment: it ["depends upon available system resources"](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-lockfileex).
- rolecrawl never deletes `state.lock`, and neither should you while it runs. Two programs could then each lock a different file, and both would write.
- Threads inside one program take turns too, so drafts the watcher writes at the same time never clash.

The lock covers these:

| What | Where |
|---|---|
| The adverts already seen, their fingerprints, each site's robots.txt, the month's API use and the day's count of calls | `seen.json`, `fingerprints.json`, `robots.json`, `usage.json` in your state folder |
| The last look at the bin | `bin.json` in your state folder |
| What is known of each card | `cards.json` in your state folder |
| The job boards your runs found, and published salary figures | `companies.json`, `market_pay.json` in your data folder |
| The AI's verdicts for the day | `reviews/<date>_reviewed.json` in your data folder |
| The status note | `Status.md` beside the tracker |
| A new role's notes, with the check that it is not already tracked | The role's folder in `Roles/` |
| Each later change to a role's `Index`, `Application` or `Company` note | The same folder |
| The run note | `Runs/` |
| Giving older notes the clearer properties or taking their titles out, one note at a time | `Roles/`, `Archive/` and `Runs/` |

The lock works between programs on one computer. Keep the state folder on a local disk: over a network file system, the lock may fail to keep them apart. On NFS, for example, Linux [turns this lock into a byte-range lock on the whole file](https://man7.org/linux/man-pages/man2/flock.2.html). A mount option can keep such locks local to one computer, and another computer then never sees them.

### A draft that is cut off

- **Ctrl+C on `./rolecrawl draft`** puts the card back where it was. A card that was in Drafting already goes to To draft.
- **A draft that is killed,** or lost when the computer stops, leaves its card in Drafting. The watcher moves it to To draft, and drafts it again. That happens once, as each draft is paid for. Cut off a second time in a row, the card goes to Draft failed, with an alert. With no watcher running, that waits until one starts. Or run `./rolecrawl draft` again.
- **A draft whose vault goes away** leaves its card in Drafting too, as no note can be written. It says so, and it counts as one that was cut off once the vault is back. So does a draft that fails while a full disk or a sync tool refuses its card's note.
- **A draft still going** is left alone. A second draft of the same role on that computer stops with a message.
- **A draft on another computer** that shares the vault is left alone too, except when the watcher starts. It then takes every card in Drafting for its own.

To tell these apart, each draft and the watcher lock a small file in `working/`, in your state folder. The system releases the lock however the program ends.

### A write that is cut off

A note is emptied before it is filled, so a full disk or a stopped program could leave it empty. rolecrawl saves the text in your state folder first, in `writing/`, readable only by you. The saved text is removed once the note is whole.

- **A write that fails** leaves the note as it was.
- **A note that was cut off** is finished when the next command starts, or at the watcher's next look. That takes a few seconds when the watcher starts again by itself.
- **A note you changed in the meantime** is left as it is. So is one that is no longer in the vault your settings name. One that is not there, because it was moved, deleted or never made, is not made again. A warning and an alert name the note, and the file in your backups folder that has its full text.
- **Lines you deleted from the end of a cut note** come back once, as nothing tells them from lines the stop cut off. The message says so.
- **A note that is only in the cloud** waits until it is downloaded. A vault on a drive that is not connected waits too.

When the disk is still full, rolecrawl tries again a minute later at the earliest. The board's files and `.obsidian/types.json` are written the same way. So is each note `./rolecrawl init` changes, such as one whose links it corrects. [Decision 0023](development/decisions/0023-a-note-is-never-lost-to-a-cut-write.md) says why it works this way.

Notes are written with LF line endings on every system, Windows included. Obsidian's editor joins lines with LF when it saves. So opening a note there makes no new revision for your sync tool over line endings alone.

<a id="spend"></a>

## 💰 Spend

Each call to an AI counts towards the day's limit, `max_calls_per_day`, whichever AI it is. A review, a light research, each of the two steps of a deep research, a letter and a CV each count one. So does [the separate reading of a letter](application-rules.md#what-only-a-new-draft-is-checked-for). So does the [short question](#when-the-ai-is-out-of-reach) that ends a pause, once for each model that answers. A call counts once, however many requests it makes inside. Only [a second try](#when-a-review-fails), after an answer without the form that was asked for, counts as one more. A call is counted just before it is sent, in `usage.json` in your state folder. A call refused first, by `monthly_budget` or a missing key, is not counted. Nor is a question that is too long for the AI. The same goes for a call the AI refuses before doing any work: signed out, your plan's limit, no credit, or no `claude` command. So an outage never uses up the day.

A day is the local calendar day. Once the day's count reaches the limit, every further call is refused until midnight. The limit is there to stop a fault, a loop or a flood of cards from using up your plan. On a plan, such as Claude's or ChatGPT's, nothing else stops calls but the plan's own limits. You share those with everything else you use that AI for.

There is one count for everything. So a flood of cards can use up the day, and then your own drafts and the next run stop until midnight too.

- A run that reaches it while reviewing keeps what was reviewed, then stops with the message, as below.
- A run that reaches it during company research has already reviewed every advert. It finishes, and writes the new roles without research. The run note and `Status.md` say why the research stopped. Each role is researched in depth when you draft it.
- The watcher puts the card back and pauses drafting and adding until midnight, with one alert. A watcher started at the limit waits until midnight too, with no alert. Raise the limit, and it starts again at its next look.
- `rolecrawl add` lists the remaining links as `skipped`.

A full run makes about 110 calls and a draft at most 14, without second tries. So the default of 400 leaves room for an ordinary day. `usage.json` keeps the days of the current month only.

If the state lock stays busy, a call goes ahead uncounted and is added to the next count. After three such calls, calls stop until one can be counted.

On Claude Code, each research call also stops after 50 turns. That is a brake on a call that loops, well above what a research needs. A research that reaches it fails on its own, like any failed call.

<a id="what-the-api-costs"></a>

**What Claude costs with a key.** These are estimates, not bills. They use Sonnet 5.5, the model rolecrawl picks, and [Anthropic's prices](https://platform.claude.com/docs/en/about-claude/pricing) of 22 December 2026. The amounts of text come from the prompts rolecrawl ships. An advert was taken as 5,000 to 14,000 characters, and the evidence as about 8,000. The biggest unknown is how much Claude thinks before it answers.

| Work | About, in US dollars |
|---|---|
| One review | 0.01 to 0.05 |
| Light research on one new role, up to 10 web searches | 0.10 to 0.40 |
| A first full run: 100 reviews and 10 roles researched | 2 to 9 |
| One draft, with its research | 0.50 to 2 |

For another AI, see [Choosing an AI](choosing-an-ai.md). A later run reviews only new adverts, so it costs less. Start with `monthly_budget = 20`. That covers a first run and some days after it, and a wrong estimate costs you no more than about that. Then set it from what `./rolecrawl status` shows. [Spend on a server](deployment.md#spend) has the steps to measure your own cost.

With an AI paid by use, every answer's token counts are also priced from `data/models.toml`. They're added to `usage.json`, by month. A model that is not in that file is counted at the price of its maker's dearest one. When a call fails and the AI never says what it cost, its question is counted, as the least it can have cost. The log then says that the month's total may be short. Three things about money or use stop a run cleanly, instead of failing one advert at a time:

- The day's count of calls reaches `max_calls_per_day`, whichever AI does the work. Every further call is refused until midnight.
- The month's total reaches `monthly_budget`. Every further call is refused until next month.
- The AI answers that the account is out of credit, or that a limit on use or spending is reached.

So does anything else that would fail every advert, such as a sign-in that ran out or a computer that is offline.

A run stopped this way while reviewing starts no other review, and waits for those under way. It adds the roles found so far and remembers only the adverts it reviewed. Then it stops, says how many were reviewed, and sends the alert. The next run reviews the rest. A run that is killed, or stopped with Ctrl+C, while it reviews or researches keeps none of that run's reviews. The next run reviews those adverts again, so they are paid for again. After Ctrl+C, rolecrawl says how many finished reviews that is.

`./rolecrawl status` shows what this month has cost so far. `Status.md` shows it too, as it was when the note was last written.

The total is this program's own count. Set a spend limit on the site of your AI's maker as well, such as the Claude Console. That also covers anything else using the key. The prices in `data/models.toml` are a copy, dated in the file. A model with no price there is counted at the price of the dearest one, so a budget stops early and never late. The log says so once. Put a price that moved in your own copy ([Customising](customising.md#your-own-prices)).

When Claude declines a question asked with a key, another Claude model can answer it in the same call. Both are paid for, and each is counted at its own price.

<a id="alerts"></a>

## 🔔 Alerts

You hear once about each thing to do or to decide: a run that stopped, new roles, a draft that failed or is ready. A run that added no role sends nothing to `notify_url`. Drafts that are ready make one alert, once no other can be written, so three cards never make three. Reading an advert never sends an alert by itself. [Alerts](reference.md#alerts) in Reference lists what triggers one. An alert can never stop the pipeline: if one fails to arrive, the work carries on. A draft's alert and log lines never quote your letter, your CV or your evidence. A failed check can quote a line of your letter, so only your own `Application` note gets the details. The one exception is a first failure built only from fixed text and numbers, such as a page count, which the alert names.

Two things tell you when no alert can:

- `./rolecrawl status` opens with what needs you, such as a run that stopped, a watcher that no longer answers or a card on no column. `Status.md`, beside the tracker, opens with the same words, for a phone or another computer. It also shows which roles are being drafted, or which work is waiting and why. A note cannot see that its own writer has stopped, so its last lines say how to tell. It is rewritten only when something in it changes, and never while the vault is away.
- `heartbeat_url` is fetched after every run that finishes, with `/fail` added after one that stops. A monitoring service such as [Healthchecks.io](https://healthchecks.io/docs/http_api/) can then tell you when the runs themselves have stopped. A stop is reported there and by an alert before `Status.md` is written, and one that fails never stops the others. So a full disk is still reported. Nothing running here can report that.

<a id="calibration"></a>

## 📊 Calibration

`./rolecrawl calibrate` prints a report that compares the AI's ratings with what you did. It writes nothing to the vault:

- **Agreement:** how many pipeline-added roles you went ahead with, by the AI's confidence, and your reasons for passing (`dealbreaker`). A role in To draft, Drafting or Draft failed counts as one you went ahead with, as you asked for its draft.
- **Cut-off:** if you pass on most Medium-fit roles, set `tracker_min_fit` to High.
- **Outcomes:** interviews by skills fit, once you have five decided applications in a band. Roles still waiting are left out of the count.
- **Blockers:** the gaps that rule out the most adverts, such as a tool, seniority or a discipline in your `outside_field`. These are worth learning, or worth checking the rules against.
- **Roles you added by hand:** how many, and how many of them a run would have left out, counted by reason. A rule that keeps coming up there may be too strict for you.

Rates are only shown from five roles up. It never changes a rule by itself, and it keeps no settings or notes of its own. What you change is where the ratings come from, and the report ends by naming it:

- the skills ratings: your `Evidence.md`
- the values ratings: `personal_values` in `config.toml`
- which fits reach the board: `tracker_min_fit` in `config.toml`

<a id="the-csv-export"></a>

## 📤 The CSV export

`./rolecrawl export` writes every role's properties as a CSV file, for a spreadsheet or another program. The vault stays the only record of your search. The CSV is a copy of it at one moment, and nothing ever reads it back.

So a card you move afterwards is not in the file until you export again. Editing the file changes nothing in the vault. A spreadsheet that saves the file can also drop the `'` that keeps a formula from running. That is one more reason it is never read back.

The export reads each role's `Index` note and writes nothing in the vault.

CSV is the only format. To add another, without touching the pipeline ([decision 0014](development/decisions/0014-tracker-interface-and-csv-export.md)):

- **Another file format** is a class in `export.py` and its entry in `FORMATS`. It also brings a `--format NAME` option, with `csv` the default, listed in `COMMAND_LINE_ONLY` in `names.py`. Tests and these pages go with it.
- **A destination that is not a file,** such as an online spreadsheet, does not fit there. A `Format` gives back the bytes of a whole file, so that needs an interface of its own.

<a id="closed-roles"></a>

## 🚪 Closed roles

Each run looks for every role you have not applied for yet on its company's job board. If the job board answered and the job was missing on two runs in a row, the note's `listing` property becomes **Closed** (a red pill). A job board that gives no answer never counts, so a short network fault cannot close a role.

Applied roles are left unchecked, and so are Workday and SmartRecruiters roles. Workday job boards are searched rather than listed in full. For both, rolecrawl reads an advert's details only when its title passes your `job_titles`. So a missing role proves nothing there. A role is checked only when its advert's address holds a job id rolecrawl can read, such as a long number. Many Breezy addresses hold none, so those roles are never marked Closed. Nor are roles with Workable's short link (`apply.workable.com/j/…`), the one its job boards give. It names no company, so rolecrawl cannot tell which job board to look on.

---

**Next:** [Reference](reference.md) · [All guides](README.md)
