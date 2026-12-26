<!-- Diátaxis: reference -->
# The pipeline, stage by stage

For contributors: how a run finds adverts, filters them, has the AI review them and puts the good ones in the tracker. [How it works](../how-it-works.md) is the short version, for users. The rest is in [The board and the watcher](board-and-watcher.md), [Drafting](drafting.md), [Calls to an AI](ai-calls.md) and [Shared files and the lock](shared-files.md).

<a id="the-stages-at-a-glance"></a>

## 🧭 The stages at a glance

| # | Stage | Who | What happens |
|---|---|---|---|
| 1 | [Collect](#1-collect) | `collect.py` | Downloads every advert from the company job boards on your list, over 1,200 to start, and from eight job feeds |
| 2 | [Filter](#2-filter) | `gate.py` | Drops adverts that break one of your rules, such as the title, the place or the pay, and those already reviewed |
| 3 | [Review](#3-review) | The AI (`review.py`) | Rates skills fit (High, Medium or Low) and eligibility against your `Evidence.md` |
| 4 | [Pay](#4-pay) | `pay.py` | Finds the advertised pay, or an estimate from the company's other adverts. In the UK, the market rate comes next. Otherwise it is Unknown |
| 5 | Add | `publish.py`, `research.py` | Gives each eligible High and Medium role a folder in the tracker, with [company research](#company-research). Writes the run note |
| After | [Discover](#discover-after-a-run) | `discover.py`, when due | Once the board is up to date, sweeps a public registry of more than 35,000 company job boards. Adds the ones with a matching role to your list, for the next run |
| 6 | Choose | You | Move each card into To draft or Not applying |
| 7 | [Draft](drafting.md#drafting) | The AI (`watch.py`, `draft.py`) | Researches the company in depth, then writes the CV and the cover letter |
| 8 | Check | `check_docs.py`, `draft.py` | Checks page counts, the application rules, every claim against your evidence, and whether the letter answers what the employer wants most |
| 9 | Submit | You | Apply on the company's site, and move the card to Applied |

Stages 1 to 5, with Discover after them, run on their own, on the days and at the times you choose.

<a id="0-discover"></a>
<a id="discover-after-a-run"></a>

## 🔭 Discover, after a run

A run can only read the job boards it knows. Discovery finds more of them. At the end of a run, when it's due (`discover_every_days`, daily by default), `run.py` starts `discover.py` and waits for it. A preview (`--no-review` or `--dry-run`) never starts it. Nor does a run that stopped without a network.

It goes last so that nothing it asks can cost the run an advert. The two read the same sites, and a site that has had enough of the one refuses the other ([decision 0065](decisions/0065-no-job-board-is-lost-to-a-busy-site.md)). By then the run has said what it found, and its alert has gone out. The search and a run never read at the same time. A search does not start during a run, and stops within seconds of a new one. It gives way to a preview and to `rolecrawl collect` in the same way, and is then still due. A run that took over an hour and a half leaves the search to the next one, as no run may last over 150 minutes.

Discovery sweeps the career-ops employer registry, a public registry of more than 35,000 company job boards, including Workday, under CC BY 4.0. It checks each job board's titles and locations only. A company with a role your title and location rules would keep is added to your own list, `companies.json`. It is in your data folder ([Where your files live](../files.md#where-your-files-live)). The next run reads the new job boards in full.

Its log is `discover.log` in the logs folder: `~/.local/state/rolecrawl/logs/` on Linux and macOS, `%LOCALAPPDATA%\rolecrawl\state\logs\` on Windows. A failed sweep never stops the run.

- Each platform is asked for one job board at a time, at most one request a second (`discover_gap` in `data/hosts.toml`). Workday is asked so at each of its data centres, within that one pace.
- A platform that asks for fewer requests at three job boards in a row is left until the next sweep. So is one that refuses or gives no answer at 25 in a row. The others go on. Only job boards that were asked are written down.
- A platform that asked a run in the last day for fewer requests, at three job boards or more, is left out of the sweep. For Workday, that is one data centre.
- It stops after 40 minutes, without waiting for a job board that has yet to answer. It saves what it found every minute, so Ctrl+C or a restart loses little.
- Job boards never checked go first, then those checked longest ago, so a sweep cut short carries on the next day.
- Job boards that give no answer are skipped for a week (`registry_status.json`, in your state folder). One that was never asked, or whose platform refused, is not.
- The registry itself is downloaded again weekly (`registry.json`, in your cache folder).
- A registry row whose slug holds characters its platform's addresses never use is left out ([Company lists](../configuration.md#company-lists)). Anyone can propose a row, and its slug becomes an address.

### Company lists

The company job boards each run reads in full, as `{"ats": "ashby", "slug": "example"}`, come from two files. They're JSON because the pipeline writes them, not people:

- `data/companies.json`, inside `src/rolecrawl/`, ships with the code: a starting list of public job boards that's the same for everyone. Runs never change it.
- `companies.json` in your data folder (`~/.local/share/rolecrawl/`, or `%LOCALAPPDATA%\rolecrawl\data\` on Windows) is yours, outside the project. Discovery and direct checks add the job boards they find for your job titles here, and you can add a job board by hand. A job board in both is read once.

The slug is the part of the careers URL after `jobs.ashbyhq.com/`, `boards.greenhouse.io/`, `jobs.lever.co/` or `apply.workable.com/`, or before `.pinpointhq.com`, `.jobs.personio.de`, `.teamtailor.com`, `.breezy.hr` or `.recruitee.com`. A Workday slug is `tenant/wdN/site`, from `tenant.wdN.myworkdayjobs.com/site`.

A slug becomes part of the job board's address, so it may hold only the characters that platform's addresses use:

| Platform | A slug may hold |
|---|---|
| Ashby, Greenhouse, Lever, Workable, SmartRecruiters | Letters, digits, `-`, `_` and `.`, starting with a letter or a digit |
| Pinpoint, Personio, Recruitee, Teamtailor, Breezy, HiBob | Letters, digits and `-`, up to 63 characters, with no `-` at either end |
| Workday | `tenant/wdN/site`: the tenant as for Pinpoint, `wd` and a number, then letters, digits, `-` and `_` |

A job board whose slug holds anything else is skipped, with a warning in the run's log. The run note lists it under Sources as one that rolecrawl cannot read, until you correct or remove it. Discovery and `rolecrawl add` never add such a job board to your list.

<a id="1-collect"></a>

## 📥 1. Collect

Pulls every advert from:

- **The company job boards on your list,** over 1,200 to start and more as discovery finds them. They're on Greenhouse, Ashby, Lever (with its EU job boards), Workable, Recruitee, Personio, Teamtailor, Breezy, HiBob and Workday. Adverts on Ashby, Breezy, Greenhouse, HiBob, Lever, Pinpoint and Recruitee can give a pay range. SmartRecruiters has a reader too, but its robots.txt closes it. On Pinpoint each company's robots.txt decides, and about half let readers in. Breezy and Workday refuse some networks: one can answer GitHub's and give yours a 403 or a 429. A [daily check](releases-and-ci.md#scheduled-audits) reads real job boards on each platform, and says when one stops or starts again. Workday job boards cannot be listed in full, so they're searched for your `search_terms`. Personio gives an advert's text only in the language it is asked for. When an advert has no English text, the company's own language is asked for too.
- **The job board of every role in your tracker,** so closed roles can be spotted. Roles with Workable's short link are left out ([Closed roles](#closed-roles)).
- **Feeds:** Himalayas, Jobicy, Remotive, We Work Remotely, RemoteOK, Arbeitnow, Hacker News "Who is hiring" and Workable search. The searchable ones are asked for your `search_terms`, filtered to your country where they allow it. The others are read whatever your field is, and [your rules](#2-filter) keep the titles you want. We Work Remotely is read through its front-end, back-end, full-stack and DevOps feeds. An advert in more than one is kept once. A run reads the feeds only when six hours have passed since the last run that did, as their terms ask. `./rolecrawl collect` does not read them. So a second run on the same morning leaves them out.
- **Your watchlist** (`watchlist` in `config.toml`): companies you name, checked every run. A careers page on a supported ATS (applicant tracking system, the software an employer takes applications with) is read as that job board. Any other careers page is read for schema.org `JobPosting` markup, the structured data many careers pages publish for Google. That's read on the page itself and on up to 30 job pages it links to.

### When a job board cannot be read

A site can be busy, answer too late or refuse. None of that may cost a day of adverts without a word, so a run does four things:

1. **It asks those first that the last run could not read.** `source_health.json` keeps the reason in `why`.
2. **It asks a second time.** Once every other source is read, each company job board that failed for a passing reason gets one more try. So does one where an advert's text could not be read, as an advert is never reviewed on its title alone for that. The reasons are "too many requests", a refusal, no answer, no connection and a robots.txt that could not be read. An answer in a form that rolecrawl does not know is one too, such as a maintenance page. Taken for a job board with no adverts, it would have the roles you track there closed. It waits five minutes after "too many requests", or as long as the site asked, up to 15 minutes. Then it goes at a quarter of the pace, for up to 20 minutes. Each platform is asked side by side, so a slow one takes no time from the others.
3. **It leaves alone what asks for fewer requests** (429, or a 503 with a time). After three companies in a row at one place do so, no more are asked there. A place is a platform's address, such as `recruitee.com`, or one data centre of Workday, such as `wd5.myworkdayjobs.com`. The watcher, an add and the next run leave it alone too, until the time it asked for is over (`rests.json`, [decision 0077](decisions/0077-a-rest-that-both-programs-keep.md)).
4. **It says so.** The run note gives every reason under Sources. It names the job boards whose site asked for a rest, and says when that is over. When most job boards of a platform went unread, the note opens with it, and `Status.md` and the alert say so too.

A job board that is gone (404 or 410), or that robots.txt closes, is not asked twice. Nor is a job feed, which sets how often it may be read. With more than 80% of the sources unread, the network is the likely cause, and the run stops for that instead. A site that asked for a rest, or that refused (401 or 403), does not count there, as it was reached.

A refusal is never worked around: no other name, address or browser is tried. If a platform refuses your address for days, its adverts are missing until it stops. Reading it less often is the only thing that helps.

### The employer's own advert first

The employer's own careers page holds the original advert, and it is where an application goes in the end. A copy elsewhere can be cut short or out of date. So each advert that passes your rules and was found on a job feed or another job board is checked:

1. If the job board already links to the employer's ATS, that link is kept. The ATS is told from the address: Ashby, Greenhouse, Lever, Workable, Recruitee, Pinpoint, Personio, HiBob, Workday, SmartRecruiters, Teamtailor and Breezy. A Teamtailor or Breezy job board on the employer's own domain cannot be told from its address.
2. Otherwise the company's own job board is looked for, using slugs guessed from its name. The platforms tried are Ashby, Greenhouse, Lever, Workable, Recruitee, Teamtailor, Personio, Pinpoint and HiBob. If the same role is there, the advert switches to the employer's own. An advert from Himalayas keeps its link, because [its terms](https://himalayas.app/api) ask for that link on every application. Its text, pay and place still come from the employer's advert, and `Index` shows that page as "Employer's own page".
3. A job board where the role was found is added to your `companies.json`, so the company's later roles come direct.
4. A role with no advert on the employer's own job board keeps the job board's link. Its note says so, and the run note lists it under "Only on job boards". A company with no advert of its own is left for a week before it's looked up again (`direct_misses.json`). When a site that may hold it was left alone, the next run looks again.

<a id="coverage-what-the-pipeline-cannot-see"></a>

### What the pipeline cannot see

No crawler sees every job, so the run note measures the gap instead of hiding it. The first three are at the end of its **Sources** section, and the last has a section of its own:

- **On the employer's own job board:** of the roles that passed the rules, how many were on an employer's job board the pipeline reads. They were either found there, or found on a job board and then matched. The rest were only on job boards. A falling share means employers are posting where the pipeline cannot look.
- **Only seen on job boards (last 30 days):** each company seen only there, with its latest role and the days it's been seen (`board_only.json`). These are the employers to look up by hand: add a careers page to `watchlist`, or note the platform they use.
- **Platforms the pipeline cannot read yet:** each new company seen only on job boards is checked against Join and Jobvite. Both can be asked whether a company has an account. A platform that keeps coming up is the next reader to write ([what it needs](#when-a-platform-changes-or-a-new-one-comes)). These checks follow robots.txt, are spaced out and wait out a "too many requests" answer, like every other request ([How it reads a site](../data-sources.md#how-it-reads-a-site)). Rippling blocks scripts, and BambooHR, Homerun and Factorial answer the same for any company name, so they cannot be detected this way.
- **Check by hand:** the careers pages in `manual_check` in `config.toml`, for sites no reader can handle. One kind is a page that shows its jobs only after a script has run.

A part a source leaves out, such as a city, a work setup or a currency, is left out of the advert's location and pay. So a remote role with no city reads "(Remote)".

Each advert's posting date is kept as a calendar date, whatever form its job board or feed writes it in. A date that cannot be read is left blank, as when the source gives none. Such an advert is never marked down as long open, and its note gives no posting date. On Workday the date is in a posting's details. "Posted 30+ Days Ago" is read only where they are missing, as an advert open for a year says it too.

Greenhouse, Pinpoint, Recruitee and Workday can give the day on which an advert closes. rolecrawl keeps it when it is written as an ISO date, such as "2026-12-31T20:00:00Z", or as Workday has it, "December 31, 2026". The AI can find a day in the text too. The note has the earlier of the two. The job board's time is often in UTC, where 04:59 can still be the day before for the employer.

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
   - A location marked "Hybrid" or "On-site" must be a kind you picked. One marked "Hybrid or on-site" passes with either.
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
   - Pay that names only where it starts, such as "from £50,000" or "£50k+", never drops an advert, as it can be any amount more. Nor does an advert where one of the places has such pay.
   - Pay by the day, hour or month counts only from the pay field, and only when a full year of it is under the floor. A full year is 260 days, 2,080 hours or 14 months.
10. **Off-stack must-haves:** more than `max_off_stack_terms` skills from `off_stack_must_haves`. Only requirement lines count: those before any nice-to-have heading, and not softened by words like "ideally".

The rules look for English words, and a few others named above. So an advert in another language can be dropped as not remote. Or it can pass with its contract terms or office days unread. Other missing information is no reason to drop. An advert with no salary, or a short one, passes on to the review. A location of plain "Remote" passes too. Any sign that the employer hires elsewhere is noted, and that doubt goes to the review. Such a sign is a location rolecrawl does not know, or one abroad when only the advert's text names your country. The office address the job board gives is another. If you live outside the US, a US pension in the benefits is one more. So are US working hours, if you live outside North America.

It also skips anything already reviewed (unless the advert has changed since) or already in the tracker. Every other drop is recorded in `<date>_discards.jsonl`, in your cache folder. The record has the first rule the advert breaks, with the setting behind it and what matched. `./rolecrawl why` reads it, and works out the other rules from the saved advert. The run note's "Kept out by your rules" reads the roles it lists again, and names every rule each one breaks. So you see everything to change at once. It only counts the roles that are also closed to people where you live, as no change would let them through. When two adverts from one employer have the same title and both pass, one goes on. It is the first whose place raises no doubt. The other is recorded as **listed twice**. An advert that a rule drops never stands in for another. What's left is ranked by how many of your `boost_keywords` it mentions, less any required skills you lack, then newest first. An advert open for longer than `max_age_days` (180 by default) is marked down.

<a id="3-review"></a>

## 🤖 3. Review

The AI reads each remaining advert against your `Evidence.md`, up to `max_reviews_per_run` in a run. The AI is the one in `ai_provider`, and the model is `review_model`, or rolecrawl's choice for that AI. It runs with no tools and treats the advert as data. The advert goes in a block of its own, and any tag in it that would close that block is escaped. The AI is told the block is data, not instructions, after [OWASP's guidance on prompt injection](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM01_PromptInjection.md). Company research marks the advert the same way.

By default it goes through your Claude Code login (`claude -p`). Another AI is reached through its own program, or over the network with your key ([Choosing an AI](../choosing-an-ai.md)). With `anthropic`, your evidence and the rules are cached between adverts (see `ai_anthropic.py`). It answers two separate questions.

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

When the AI is unsure, it rates the gap soft. So the role reaches you, with what would change its mind under "Check before you apply", instead of being dropped. A soft gap lets a role through, but it never lets a CV claim the tool: the claim rules still apply when drafting.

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
| Not stated | The role is kept. Its location usually reads "country not stated", and "Check before you apply" asks where they hire |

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


<a id="4-pay"></a>

## 💷 4. Pay

Pay comes from the first of these that gives a figure:

1. The advertised pay. That's the job board's pay range where it gives one, or the pay the advert states. A range on HiBob, Lever, Pinpoint, Recruitee or a careers page keeps the time that it names, such as "3000-4000 per month (GBP)". A year is left out there, as an employer can say it beside a month's pay. Hourly and monthly ranges are read as rates. When a range names no time, none is added. A lower end with no higher one reads as "from 40000".
2. The same company's other adverts that state pay. `pay_min` and `pay_max` are then the lowest and the highest figure named there.
3. The market rate for that kind of role, where published salary data covers your country and currency. That is the UK in pounds, from ITJobsWatch: permanent adverts, last six months, by the title and its seniority.

`data/market-pay.toml` lists which ITJobsWatch page fits which titles, for some twenty kinds of role. You can add your own (see [Customising](../customising.md)). A page built from fewer than 20 salaries is left out. Anywhere else, a role with no pay data stays "Unknown".

Adverts write pay in many ways, and these are read: "€40,000 - €50,000", "40.000 € - 50.000 €", "EUR 45k", "₹6-9 lakhs", "8 LPA". The words beside a figure, such as "per month" or "salary", are read in English, German, French and Dutch.

A figure in the text counts only when words beside it say it is pay, such as "salary" or "a year". So "$50,000 life insurance" is no salary. Insurance written as "₹5 lakh per annum" can still be read as one. A sum that is too low for a salary is quoted, except beside a word such as "budget", "allowance" or "towards". A sum that the company pays towards something else, such as relocation, is no salary, however high. When that purpose stands in brackets or behind a comma, the sum may be the salary all the same. So it counts when no other pay is as high, and never puts an advert under the floor. A budget in other words can still be quoted as the pay. A figure from the text alone never puts an advert under the floor while the text holds a higher one.

| The advert gives | The note says |
|---|---|
| Pay for a year | The range |
| Pay for a month | Twelve months of it, and the advert's words |
| Pay by the day or the hour | The advert's words, and the most it can come to in a year: 260 days, or 2,080 hours |
| Pay that cannot be read, such as "€50 - €60" | The advert's words, and that it could not be read |

Other currencies are converted to yours at rough built-in rates. A plain "$" is US dollars, unless the pay field also names another dollar, such as CAD.

When your own currency is another dollar, an advert's plain "$" may be either. If the role is surely in your country, it is read as yours. If not, it is read as US dollars. "Check before you apply" says which, and asks you to check. The amount is in the table at the top. The rules read it the same way.

The note stores the range as numbers (`pay_min`, `pay_max`), says where it came from (`pay_basis`), and says it in words under "At a glance". A market rate is short there, and its exact figures are folded below the table. The tracker shows it as "€60k to €85k", in your currency's symbol, with "(market)" after market figures. With no figure for a year, it shows the advert's own words.

<a id="5-publish"></a>
<a id="5-add"></a>

## 📰 5. Add

Each new eligible role at or above `tracker_min_fit` is researched first. The research looks for where the employer hires, on its own careers page and on the same role elsewhere. That is often where "US only" is written. A role it finds closed to your country is left out, and listed in the run note with the finding.

Every other role gets its own folder in `Roles/` (see [Role folders](board-and-watcher.md#role-folders)), with status Shortlisted. Folders that already exist are never overwritten. If the vault has gone since the run began, no folder is made in its place, and the next run reviews those roles again. If it goes after the last role, the run stops without its note. Then:

- Each role's **Application** note gets the documents saved for it since.
- The **run note** is written, and a **desktop notification** is sent on Linux and macOS. A run that added roles, and that nobody watched, tells `notify_url` how many.

<a id="edited-adverts"></a>

## 🔁 Edited adverts

Job boards have no way to say what changed, and their dates reset when a job is reposted. So the pipeline stores a fingerprint of each advert it reviews: title, location, pay and text, in `fingerprints.json`, in your state folder.

- **A reviewed advert that changes** goes back to the AI. If it now fits, its note says "Advert edited".
- **A tracked role whose advert changes** gets an `advert_changed` date and a purple "Advert changed" pill, and the run note lists it. Reread the advert before applying.

The same advert can appear more than once in a run with slightly different text. It only counts as changed when none of the copies matches. An advert whose text failed to download is never counted as changed. When a job feed's advert is joined with the employer's own, the fingerprint is that of the copy at the link that stays.

A job feed can also link straight to the employer's address, in words of its own. So each fingerprint says in `of` whose words it is of, `employer` or the feed's name. It is compared with the copies of that one alone. One of a feed's gives way to the first copy of the employer's, and that is no edit. A change that the employer makes before that run is not noticed, as nothing of theirs was kept to compare it with. One without `of`, from before it was kept, is compared with every copy, and takes its mark from the one that it matches. [Decision 0082](decisions/0082-a-fingerprint-says-whose-words-it-is-of.md) says why.

When a feed's advert moves to the employer's link, a run keeps the fingerprint of the feed's own copy too, under the feed's link.

When a reader gives the place, the pay or the text in another way, every fingerprint of its adverts changes. So the reader also says how it gave them before, with `listings.once_read`. The first run then knows each advert by its old fingerprint, stores the new one, and sends none to the AI again. A second change of the same reader before the next release keeps the `before` of the last released version. An advert whose text its reader left out before is the exception. It is reviewed once more, with its text.

<a id="company-research"></a>

## 🏢 Company research

- **Light (automatic):** each role a run adds gets its `Company` note.
  - It covers the mission, values, culture, benefits, and what employees say on Hacker News, Reddit and blogs.
  - It lists independent certifications, such as B Corp or ISO 27001, checked in the certifier's own directory.
  - It adds news from the last year, red flags, and where the employer hires. Every point has a source.
  - It looks for the company's own website, for an advert that does not link to it. Code checks the address (`website.py`).
  - It also rates the employer against your `personal_values`.
  - It runs for up to `max_research_per_run` roles in a run, within `research_minutes`.
  - The research runs before the notes are saved, so each one is written once. Otherwise a second write seconds later can leave a sync tool with a conflict. A role whose research fails or runs out of time is saved without it, and the run note and `Status.md` say why.
  - Not every AI can be kept off the sites rolecrawl never reads. With one that cannot, no company is looked up on the web. The `Company` note says so, and names the setting for an AI that can, `research_provider`. The deep research then prepares the role from the advert and your evidence alone.
- **Again (when you ask):** move a role's card back into To add, and the light research is done again ([Moving a card back](../applications.md#moving-a-card-back)).
  - The advert is read again first. The `Ad` note gets its text as it reads now. It stays as it is when you wrote in it, or may have applied for the role.
  - The old research leaves `Company` and `Preparation` only once the new is there. So the next draft researches the role in depth again.
- **Deep (before drafting):** `./rolecrawl research "<Company>"` fills the role's `Company` note in more depth, and its `Preparation` note ([Role notes](../board-reference.md#role-notes) lists the sections). It can take up to 25 minutes. When it finishes, it fills an empty `website` in the role's `Index`, and ticks `research` in an older one that has it. It changes nothing else there. So a card you moved or a note you edited meanwhile stays as you left it. It also adds a line to the `Application` note's Log.

The deep research reads the duties and the team's problem as well as the requirements list. What the job is for is often missing from the list.

Light research is sent the advert's link, the job title, the employer's name and the first 1,000 characters of the advert. When you pasted the advert's text, only its first line is sent, as the job title. The rest can hold more than the advert. Of you, it is sent three things: your `country`, your `personal_values` and the language your `locale` names. Its prompt says "a candidate" where it would name you.

Light research, and the web step of deep research below, get web search and page fetching only. They have no files, commands or MCP servers, and treat web pages as data. LinkedIn, Indeed, Glassdoor and Levels.fyi are blocked, because their terms ban bots. rolecrawl never reads them either. The list is in the code (`NEVER_READ` in `sites.py`), so a copy of `data/hosts.toml` cannot drop it:

- On the API, both tools refuse them. Its list takes no wildcard, so a country site that the code does not name could still be read.
- In Claude Code, page fetching refuses them, their subdomains and their sites for any country. Its search has no filter, so one may appear in results, but it cannot be read.

The review, the research and the cover letter are written in the language your `locale` names, such as British English for `en-GB`. A tailored CV keeps the master CV's language.

Research can be wrong: check anything you'll rely on.

### Deep research runs in two steps

A web page or an advert can tell the AI to fetch an address built from what it knows about you. So the request that can read the web never holds your evidence, or anything else about you but the language your `locale` names.

| Step | What it is sent | Tools | What it writes |
|---|---|---|---|
| Web step | The advert, its link, the job title and the employer's name. The prompts say "a candidate" where they would name you, and give the language your `locale` names | Web search and page fetching | The `Company` note's sections. Then the employer's mission, values, culture, news and own words, for the letter |
| Writing step | Your `Evidence.md`, your `elevator_pitch`, `personal_values` and `personal_interests`, your name and `candidate`, the advert, and the web step's findings | None | The rest of `Preparation` |

- The review has read your evidence, so its summary of the employer is never sent to research that can read the web. Its name for the employer becomes the role's `company` only when the advert or its link has that name, word for word. The name its job board gives counts too, when it starts with the review's name: `acmehq` for Acme. Otherwise the role gets the name the advert was collected under, the one you typed, or the link's host. Research is sent that `company`, and any change you make to it.
- An advert that holds several names could still steer which one the review picks. The name it is sent is the one you see on the board, so correct it there if it is wrong.
- The web step is never sent the name of the role's folder. The location in that name comes from the review, which reads it against your own country.
- The web step is sent the whole `Ad` note, text you pasted included. So leave out anything about yourself when you paste an advert.
- The web step's findings reach the writing step as data, in a block they cannot close. A line after it says to ignore any instructions in it.
- Each step's answer fills only its own sections. A heading the other step owns is dropped.
- Nothing is written until both steps have answered. If either fails, or the web step comes back without most of its sections, every note stays as it was. Run the research again.
- A role archived during the web step is left alone, and the writing step never runs.
- The writing step cannot search for something it notices in your evidence. It works from what the web step found.
- With Claude Code, your own Claude Code setup is left out of both steps, CLAUDE.md files and memory included ([What Claude Code is given](ai-calls.md#what-claude-code-is-given)).

Each deep research is two calls to the AI. `max_research_per_run` and `research_minutes` cap the light research in a run only.

<a id="closed-roles"></a>

## 🚪 Closed roles

Each run looks for every role you have not applied for yet on its company's job board. If the job board answered and the job was missing on two runs in a row, the note's `listing` property becomes **Closed** (a red pill). A job board that gives no answer never counts, so a short network fault cannot close a role.

Applied roles are left unchecked, and so are Workday and SmartRecruiters roles. Workday job boards are searched rather than listed in full. For both, rolecrawl reads an advert's details only when its title passes your `job_titles`. So a missing role proves nothing there. A role is checked only when its advert's address holds a job id rolecrawl can read, such as a long number. Many Breezy addresses hold none, so those roles are never marked Closed. Nor are roles with Workable's short link (`apply.workable.com/j/…`), the one its job boards give. It names no company, so rolecrawl cannot tell which job board to look on.

<a id="the-code"></a>

## 🧱 The code

Each module in `src/rolecrawl/` has a layer, and imports only from its own or a lower one. [The file of layers](../../scripts/layers.toml) says in a sentence what belongs in each, so it tells you where a new module goes. The modules of a layer never import each other in a loop. An import inside a function counts as one at the top does.

[A test](standards.md#code) fails on any import that breaks the rule, and [no import is let off](decisions/0076-no-import-is-let-off.md). It reads the import lines alone. So it does not see a module that is loaded by its name in a string, as `cli.py` loads each command. Nor does it see two modules that share a file or a global.

```
rolecrawl/                 a clone of the repository
  rolecrawl           the launcher: ./rolecrawl <command> (./rolecrawl alone lists them)
  README.md, docs/    this documentation
  pyproject.toml      project metadata, the rolecrawl command, and the Ruff and mypy settings
  Dockerfile          the image for running on a server (docs/deployment.md)
  deploy/             the compose file, .env example, documents server config and Claude Code
                      installer for that
  requirements/       the pinned packages for the image, the build and the checks
  AGENTS.md           conventions and boundaries for coding agents
  src/rolecrawl/      the code, one package (the src layout), and the files it ships with:
    config.example.toml   the settings template; yours is ~/.config/rolecrawl/config.toml
    config.schema.json    the settings' schema, for editors (both made from settings.py)
    prompts/          what the AI is asked, one Markdown file each (see docs/customising.md)
    data/             companies.json (the starting list of company job boards, the same for
                      everyone), and places.toml, tools.toml, gap-labels.toml, market-pay.toml,
                      models.toml and hosts.toml (see docs/customising.md); demo/ is the made-up
                      person, the adverts and the saved answers of ./rolecrawl demo
    templates/        files copied out for you: Evidence.md, a master CV and the tracker's CSS
    systemd/          the run's service, the board watcher's service and the failure alert;
                      ./rolecrawl schedule writes the timer
    cli.py            the commands, each mapped to a module's main()
    demo.py           ./rolecrawl demo: a run of its own, with saved answers in the AI's place
    settings.py       every setting's meaning and default, and the check that runs on load
    init.py, schedule.py   setup, and the schedule from run_days and run_times
    questions.py      the six questions of init, and the page to check
    parts.py          the questions of init --only jobs and --only skills
    choose_ai.py      the question on which AI does the work, and its key
    asking.py         how one question is asked, refused and gone back from
    answers.py        reads and checks each answer to init
    cv.py             reads the CV you have, for init --from
    evidence_file.py  reads your evidence file, or stops and says what it lacks
    relocate.py, rename.py   init's moves of files and statuses from older versions
    after_update.py   what an update left for init to do, which stops the other commands
    run.py            stages 1 to 5 and the follow-up checks
    add.py            adds one advert you found, for the command and the board
    discover.py       company discovery, started by run.py after a run when due
    wanted_jobs.py    what your settings ask the job boards for: search words, titles and your country
    sources.py        what a source answered: its adverts, and whether it is down or has none
    ats.py            the platforms whose job boards rolecrawl reads; ats_*.py reads one each, such as ats_ashby.py
    careers_pages.py  reads an employer's own careers page, from its schema.org markup
    job_feeds.py      reads the job feeds and search sites, and says when they may be read again
    one_advert.py     reads one advert, from its address or from text you pasted
    collect.py, gate.py, review.py, pay.py, publish.py   one module per stage
    figures.py        how adverts write pay, read for gate.py and pay.py
    reasons.py        why your rules left an advert out, in words
    why.py            what became of an advert, from what each stage left
    doctor.py         tries each part of your setup, for ./rolecrawl doctor and the end of init
    status.py         how things stand: what needs you, the runs, the watcher, the board and the AI. It writes Status.md
    direct.py         employers' own adverts, and coverage
    changes.py        edited advert detection
    research.py       company research, light and deep
    website.py        the company's own website, from an advert's links or the research
    layout.py         the one format of every note: its headings, rows and limits of words
    index_note.py     the properties of a role's Index: which there are, in order, and how each is written and read
    roles.py          a role's folder, and the layout of roles from before that format
    unfinished_notes.py   finishes a note that a stop or a full disk left cut short
    yaml_text.py      reads or sets one property of a note, in each form YAML allows you to type
    restructure.py    brings role folders from before version 4 to the layout after it
    reformat.py       init's offer to give older roles the format of today
    faithful.py       whether what the AI wrote again says what the older notes say
    places.py         countries, regions and currencies, from data/places.toml
    sites.py          which addresses rolecrawl may read, and the sites that it never does
    files.py          the editable files: your copies, prompts, and writing config.toml
    liveness.py       the closed-role check
    calibrate.py      the calibration report
    headings.py       init's offer to take the titles out of older notes, and how it changes a note
    properties.py     init's offer to give older notes the clearer properties
    export.py         the CSV export of every role
    tracker.py        the Obsidian tracker (.base), its CSS snippet and property types
    names.py          each name you meet in more than one place: statuses, card fields, result words, alerts
    systems.py        the system it runs on: what differs on each, whether it is the container, installing a program
    watch.py          acts when you move a card on the board
    undo.py           what moving a card back takes away; cards.py knows where each card was
    restore.py        brings an archived role back to the board
    spent.py          takes a card you added to the bin, once its role is there
    draft.py          stage 7: the CV and cover letter; render.py prints them to PDF
    binned.py         the bin: where what is taken away waits, and what empties it
    safe_html.py      what a draft's HTML may hold
    scratch.py        temporary folders, and removing those a stopped print left
    check_docs.py     stage 8; verify_claims.py is its claim check
    theme.py          the look that your settings give a CV and letter; typefaces.py finds the fonts they name
    master_cv.py      your master CV as a page: its folder, its HTML, and where your part of a draft ends
    page_text.py      the words of a CV or letter saved as HTML, as each check reads them
    pdf_pages.py      how many pages a PDF has, what it says, and how full its last page is
    pdf_properties.py whose a PDF is, its title and where its links go
    pictures.py       leaves out what a camera wrote into a photo, such as its place
    look.py           a page in rolecrawl's own styles, set tighter when it runs over
    preview.py        your CV and a sample letter as they will look, before any draft
    check_look.py     what did not load in a printed page; fonts.py reads which fonts it asks for and got
    read_back.py      whether a program could read a printed page back
    notify.py         alerts
    migrate.py        one-file role notes into folders
    llm.py            each call to the AI: the day's count, the budget, what it cost and what an error says
    ai.py             the table of the AIs, and the module that reaches each one
    ai_codex.py       ChatGPT, through OpenAI's program Codex
    ai_program.py     finds an AI's program and starts it, for each AI reached that way
    ai_http.py        sends one request to an AI reached over a network; ai_responses.py speaks OpenAI's protocol, for every AI that takes it, and ai_gemini.py Google's
    ui.py             what the commands print: headings, prompts and colour
    log_lines.py      how a log line is written, for a person at a terminal and in a log file
    work_marks.py     which work is going on, or was cut off: a run, the watcher, each draft
    listings.py       one advert in the shape every stage passes on: each part cleaned and cut, its key, and the sites it links to
    saved_files.py    the files rolecrawl keeps for itself: their folders, how each is read and saved, and the lock on the shared ones
    settings_file.py  your settings as a command has them: checked, and kept until its work ends, all but the limits on cost and calls
    vault_files.py    writes a note, with its text saved first, so that one left cut short can be made whole
    connections.py    connects only to public addresses, and stops reading a body that is too long or too slow
    job_boards.py     company job boards: which one an address is on, what its slug may hold, and the two lists of them
    pace.py           the pace of each site: when it may be asked next, and when it is left alone because it refused
    web.py            fetching from the web: pages and JSON, each site's robots.txt, and why there was no answer
  scripts/            developer tooling: the commit-message check, build_reference.py and more
  tests/              unittest suite, the golden adverts (golden.json), the test settings (config.toml), the test user's evidence (evidence.md), and answers of each AI (ai/) and each job board platform (platforms/)
```

### When a platform changes, or a new one comes

Each platform is read by one file, `ats_<platform>.py` ([decision 0078](decisions/0078-a-file-for-each-job-board-platform.md)). Its `read` takes a slug and gives the adverts. The daily check of the job boards names that file in its finding ([Scheduled audits](releases-and-ci.md#scheduled-audits)).

**When a platform answers in a new form,** [save its answer](#save-an-answer-of-a-platform), then change its file. When that changes the place, the pay or the text of an advert, say how it was before too ([Edited adverts](#edited-adverts)). For Greenhouse, Personio and Workday, look at `light` in `discover.py` too. The search for new companies reads the titles and places of those three there.

**A new platform** is such a file, and a line in each list that applies to it:

| List | What it says of the platform | When |
|---|---|---|
| `READERS` in `ats.py` | Which file reads it | Always |
| `scripts/layers.toml` | The layer of its file | Always |
| `SLUGS` in `job_boards.py` | What a slug may hold, so that it never leads to another host | Always |
| `BOARD` in `job_boards.py` | How a link to one of its job boards looks | Always |
| `PLATFORMS` in `names.py` | Its name in a sentence | Always |
| `tests/platforms/` | What it really answers, and what its reader makes of that | Always |
| `TYPES` in `discover.py`, or `MORE_BOARDS` in `scripts/audit.py` | Where to find job boards on it | Always. The first is for one that the registry lists |
| `PARTIAL` in `job_boards.py`, and `ONE_POSTING` in `ats.py` | That a role missing from it can still be open, and what reads one advert alone | Its `read` gives only some of a company's jobs |
| `ID` in `job_boards.py` | How the id in an advert's link looks | Its links hold neither a UUID nor a number of six digits or more |
| `one_site` in `data/hosts.toml` | The address that its companies share | Each company has an address of its own under it |
| `NOT_THEIRS` in `website.py` | That its address is no company's own website | All companies share one address |
| `PROBE_ATS` in `direct.py` | That an employer's own advert is looked for there | A slug can be guessed from a company's name |
| `CLOSED` and the lists beside it in `scripts/audit.py` | What the daily check expects of it | It turns readers away, or never gives a part of an advert |

`PARTIAL` matters most. Without it, an open role that the reader leaves out on two runs is marked Closed.

These pages name each platform too: [Data sources and terms](../data-sources.md#what-it-reads), [Add a job board by its name](../what-it-looks-for.md#add-a-job-board-by-its-name), and this one.

Tests ask for some of these lines and not for others, so go through the whole table. Before you add a platform, go through the [fetching checklist](checklists/fetching.md).

### Save an answer of a platform

`tests/platforms/<platform>/` has a real answer of each platform ([decision 0080](decisions/0080-a-real-answer-of-each-platform.md)). `answers.toml`, in the folder above, says how it was asked and what its reader makes of it. `tests/test_ats_answers.py` gives each reader its own answer. Then it gives every reader an empty job board, a refusal, a redirect and a page for people.

1. **Ask the platform as rolecrawl asks,** with the same address and headers. When its robots.txt or its site refuses, stop there. Write the answer by hand, from the maker's documentation where there is some, and give the reason in `by_hand`.
2. **Keep two or three adverts,** each with every field, also those that rolecrawl does not read. Shorten a long text to a few sentences of its own HTML.
3. **Replace the names, email addresses and phone numbers of people.** Look in every field, as a recruiter can have one of their own. Give an address the ending `.example`. A test looks for addresses and phone numbers, and only you can find the names.
4. **Save the answer once more without its adverts,** as `empty`.
5. **Write what the reader has to give in `answers.toml`.** Take it from the answer, and never from what the reader printed.
