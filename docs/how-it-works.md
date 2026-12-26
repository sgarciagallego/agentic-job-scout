<!-- Diátaxis: explanation -->
[Guides](README.md) › [Look it up](README.md#look-it-up) · 7 minutes to read

# How it works

rolecrawl reads job adverts for you, and puts the few that fit on your board. It then writes a CV and a letter for each one you choose, and you send them.

<a id="the-stages-at-a-glance"></a>
<a id="the-steps"></a>

## 🧭 The steps

| Step | Who does it | When |
|---|---|---|
| [Find adverts](#where-the-adverts-come-from) | rolecrawl | On the days and at the time you set |
| [Drop those that break your rules](#your-rules-go-first) | rolecrawl | Straight after |
| [Compare the rest with your experience](#then-the-ai-reads-the-rest) | Your AI assistant | Straight after |
| Choose a role | You | Whenever you like |
| [Write a CV and a letter](#drafting) | The AI | When you move the card into **To draft** |
| Read them, and apply | You | When you are happy with them |

Each step costs more than the one before, so each one passes on fewer adverts. Your rules cost nothing and can drop thousands, so the AI is asked only about what is left.

<a id="1-collect"></a>
<a id="where-the-adverts-come-from"></a>

## 📥 Where the adverts come from

- **Company job boards:** over 1,200 to start with. rolecrawl adds others with jobs like yours, from a public list of 35,000.
- **Job feeds:** eight sites that let programs read their adverts, such as Remotive and Hacker News.
- **Your own list:** the companies you name in `watchlist`.

When a job feed has an advert, rolecrawl looks for the same one on the employer's own site. That copy is complete, and it is where you apply.

It never reads LinkedIn, Indeed, Glassdoor or Levels.fyi, whose terms ban bots. You can [add an advert from there](add-an-advert.md#from-the-board) yourself. [Data sources and terms](data-sources.md) names every source.

<a id="2-filter"></a>
<a id="your-rules-go-first"></a>

## 🚧 Your rules go first

No AI takes part here. An advert is dropped when it plainly breaks one of the rules you gave at setup:

- its title is not one of yours
- you could not do the job from where you live
- it is on site or hybrid, and you want remote work, or the other way round
- it is another kind of employment, such as a contract
- it states pay under your lowest

An advert with no salary is kept, and so is one with little text, but one that names no place at all is dropped. When a rule cannot tell, the advert is kept and the AI is told of the doubt.

**A rule can be too strict.** Look at "Kept out by your rules" in the [run note](daily-use.md#the-run-note) now and then. It names jobs with titles like yours that were dropped, and the setting that did it.

[The rules in order](development/pipeline.md#2-filter) has every detail.

<a id="3-review"></a>
<a id="when-a-review-fails"></a>
<a id="then-the-ai-reads-the-rest"></a>

## 🤖 Then the AI reads the rest

The AI reads each advert beside `Evidence.md`, the file that says what you have done. It answers two questions:

1. **Do your skills fit?** High, Medium or Low.
2. **Can you take the job?** That covers where you live, the office days and the kind of employment.

A role goes on your board when the answer to the second is yes, and the first is High or Medium. An advert that does not say where it hires is kept, and its card asks you to check.

An advert is judged once, and again only if its text changes. If the AI could not judge it, the next run tries again.

<a id="skills-fit-on-skills-alone"></a>
<a id="what-the-ratings-mean"></a>

## 🎯 What the ratings mean

| Skills | Means |
|---|---|
| High | The core of the job is what you do best. Any gap is small |
| Medium | It is your field, with some gaps that you could close |
| Low | It asks for something you do not have, such as years in a language you never used |

- **A small gap** is a tool close to one you know, or up to a year less experience than asked.
- **When the AI is unsure,** it calls the gap small. You then see the role, and "Check before you apply" says what to ask.

The rating looks at skills alone. How well the company matches your values is rated beside it, and never hides a role.

The ratings were checked on adverts for web jobs, so read them with more care in other fields. [Compare them with your own decisions](look-back.md#calibration) once you have turned some roles down.

<a id="what-you-get-on-the-board"></a>

## 📋 What you get on the board

Each role that fits becomes a card, with a folder of notes behind it. The notes say why it fits, what to check, and what it pays.

- **Pay** is what the advert says. Otherwise it is an estimate, from the company's other adverts or from UK salary data. The note says which.
- **The company** is looked up on the web: what it does, its values, what employees say, and any warning signs. Every point has a source.

Some AIs cannot be kept off the sites that ban bots. With one of those, [no company is looked up](choosing-an-ai.md#an-ai-that-researches-no-companies).

A role stays on your board when you change a rule or your evidence, with the ratings it has. Later runs look again at its advert. A card says so when one was edited or, on most job boards, taken down.

<a id="drafting"></a>
<a id="what-happens-to-your-cv"></a>

## 📝 What happens to your CV

Nothing happens to it until you move a card into **To draft**. This then takes 5 to 15 minutes:

1. The AI works out what the employer wants most, and finds your best evidence for each point.
2. It writes a letter that makes one case, from the work of yours that is closest to the job.
3. It makes a copy of your master CV, with what matters for this job first. The master itself is never changed.
4. rolecrawl prints both as PDFs, in the look of your CV.
5. Both are checked. One that fails is written again, up to three times in all.

[Drafting and checking an application](applications.md) says how to read, change and send them.

<a id="how-it-is-kept-true"></a>

## ✅ How it is kept true

An AI can make things up, so a draft is not trusted:

- **Numbers and tools** must be in `Evidence.md` or in your master CV. A program compares them, but lets [plain counts under 100](checks.md#the-claim-check) pass.
- **The limits you gave** are held against both documents, by a second reading that had no part in writing them.
- **What you lack** is left out of the letter, unless the advert asks. The role's notes tell you, with an answer to have ready.

A claim in plain words can still get through, so read both before you send them. [What the checks look for](checks.md) lists every one.

<a id="what-the-ai-is-sent"></a>

## 📤 What the AI is sent

| For | It gets |
|---|---|
| Rating an advert | The advert, `Evidence.md` and what your settings say about you |
| Looking up a company | The advert, your country, your values and your language. Never your name or your experience |
| Writing an [older role's](older-roles.md#what-the-ai-gets) notes again | The company, the job title and two of its notes, your first name, your language and your `candidate` line |
| Writing a draft | All of the first row, with your master CV, your name and your own notes |

A web page could try to trick the AI into passing on what it knows. So the request that reads the web knows almost nothing about you. Only Claude Code adds something: [your account's email address](ais.md#what-the-programs-are-given), when you signed in at claude.ai.

With a model on your own computer, nothing is sent to an AI elsewhere. [What stays and what is sent](privacy.md) has every case.

<a id="spend"></a>
<a id="when-the-ai-is-out-of-reach"></a>
<a id="what-it-costs"></a>

## 💰 What it costs

rolecrawl is free, but the AI may cost something:

- **With a plan** you have, such as Claude's or ChatGPT's, the work counts towards that plan's limits.
- **With a key,** you pay for what is used. A full day costs from $0.30 to about $5, and a later day less.
- **With a model on your own computer,** it costs nothing.

[Choosing an AI](choosing-an-ai.md#choose-in-a-minute) compares them.

Two settings stop it from running away. `max_calls_per_day` ends the day's work at 400 questions to the AI, whichever one you use. `monthly_budget` stops an AI you pay by use at an amount you choose.

When a limit is reached, rolecrawl keeps what was done, tells you, and goes on when it can. The next run also goes on from the finished reviews of one that was stopped. `rolecrawl status` shows this month's cost.

---

[All guides](README.md)
